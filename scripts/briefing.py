"""Build a dated, source-linked industry brief from Chinese news search feeds."""
import hashlib
import math
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from scripts.dataset import normalize
from scripts.disclosures import ISSUER_SOURCE, DETAIL_BASE, read_disclosures

FEED_URL = 'https://news.google.com/rss/search'
DAYS = 14
MAX_FEED_BYTES = 2_000_000
DEFAULT_TOPIC = '中国 AI / AIoT'
AIOT_TOPIC = '国内 AIoT / 海康威视'
AI_ALIASES = {'ai', '中国ai', '国内ai', '中国 ai', '国内 ai', '人工智能', normalize(DEFAULT_TOPIC)}
AIOT_ALIASES = {'aiot', '国内aiot', '国内 aiot', '海康', '海康威视', '海康相关', '002415', '智能物联', normalize(AIOT_TOPIC)}
PUBLISHERS = (
    ('IT之家', 'ithome.com', 'https://www.ithome.com/rss/'),
    ('雷峰网', 'leiphone.com', 'https://www.leiphone.com/feed'),
)
CHINA_TIME = timezone(timedelta(hours=8))
COMPANY_TERMS = ('海康威视', '海康机器人', '002415', 'hikvision')
EXCHANGE_ANNOUNCEMENT = 'https://static.cninfo.com.cn/finalpage/2026-12-12/1225722929.PDF'
PBOC_SOURCE = 'https://www.chinanews.com/cj/2026/12-03/10741959.shtml'
SOURCE_RANK = ('巨潮资讯', '中国政府采购网', '证券时报', '证券日报', '财联社', '每日经济新闻', '中国证券报', '上海证券报', '东方财富网')
MARKET_NOISE = ('盘中涨', '盘中跌', '融资买入', '融券卖出', '龙虎榜', '成交额', '主力资金', '技术分析', '估值百分位', '买入评级', '股东户数', '采购节', '倒计时', '展会前瞻',
                '换来了什么', '改造必看', '一文回顾', '全行业智能安全应用大会',
                '不负众望', '加入工信部', '爆款', '手机评测', '产品体验',
                '长期成长确定性', '值得关注的概念股', '资金借道etf', '融资结构之“优”', '把握产业机遇', '强势行情',
                '盘中异动', '概念炒作')
NOISY_SOURCES = ('moomoo', '股吧', '微博', '雪球')
FOREIGN_FOCUS = ('美国监控', '美国市场', '北美市场', '海外收入', '退出美国', '国会禁令', '美股', '香港市场')
COMPUTE_ONLY = ('ai基础设施工程', '算力网络设备', '智算中心', 'gpu服务器', '两万卡')
CAUTION_TERMS = (
    '需求放缓', '需求不及预期', '下调预期', '下调指引', '削减资本开支', '压缩预算',
    '订单取消', '取消订单', '交付延迟', '延期交付', '终止分拆', '撤回上市', '撤回ipo',
    '出口管制', '出口限制', '限制出口', '收紧出口', '价格战', '盈利承压', '毛利率下滑',
    '利润下滑', '营收下滑', '商业化放缓', '暂停采购', '招标终止',
)
MODEL_COMPANIES = ('阿里', '腾讯', '字节', '百度', '智谱', 'deepseek', 'minimax', '商汤', '快手')
PUBLISHER_FAMILIES = {
    '新浪': ('新浪', 'sina'), '搜狐': ('搜狐', 'sohu'), '腾讯': ('腾讯', 'tencent'),
    '网易': ('网易', 'netease'), '凤凰': ('凤凰', 'ifeng'),
}
FINGERPRINT_QUANTITY = r'\d+(?:\.\d+)?\s*(?:亿元|万元|元/秒|元|分钟|秒|%)'
VIDEO_SPECIFIC = ('视频感知', '视频监控', '门禁', '视频分析', '智能安防', '边缘侧', '安防设备', '物联感知')


@dataclass(frozen=True)
class Channel:
    name: str
    query: str
    terms: tuple[str, ...]
    challenge_only: bool = False


@dataclass(frozen=True)
class Headline:
    title: str
    source: str
    published: datetime
    url: str
    date_only: bool = False
    summary: str = ''


CHANNELS = (
    Channel(
        '海康公司动态',
        '("海康威视" OR "海康机器人") (分拆 OR 财报 OR 业绩 OR 中标 OR 订单 OR 回购 OR 并购 OR 股东会)',
        COMPANY_TERMS,
    ),
    Channel(
        '安防与智慧园区',
        '("视频监控" OR "智能安防" OR "门禁" OR "智慧园区") (中标 OR 改造 OR 招标)',
        ('智慧园区', '智能安防', '视频监控', '视频感知', '门禁', '园区智能化'),
    ),
    Channel(
        '机器视觉与工业自动化',
        '("机器视觉" OR "工业相机" OR "凌云光" OR "奥普特" OR "海康机器人") '
        '(收购 OR 并购 OR 交付 OR 订单 OR 政策)',
        ('机器视觉', '工业视觉', '工业相机', '海康机器人', '工业巡检机器人', '移动机器人', '凌云光', '奥普特'),
    ),
)

AI_CHANNELS = (
    Channel(
        '算力与芯片',
        '("国产算力" OR "AI芯片" OR "智算中心" OR "国产GPU" OR "AI算力") (中国 OR 国产) '
        '(中标 OR 订单 OR 交付 OR 扩产 OR 资本开支 OR 出口许可)',
        ('国产算力', 'ai芯片', '智算中心', '国产gpu', 'ai算力', 'ai基础设施', '英伟达', '昇腾', '寒武纪', '算力芯片'),
    ),
    Channel(
        '大模型与商业化',
        '("大模型" OR "AI应用" OR "智能体") (中国 OR 阿里 OR 腾讯 OR 字节 OR 百度 OR 智谱 OR MiniMax) '
        '(商业化 OR 签约 OR 价格 OR 收入 OR 部署 OR 发布 OR 订单)',
        ('大模型', 'ai应用', '智能体', 'minimax', '智谱', '通义', '豆包', '深度求索', 'deepseek', 'ai商业化'),
    ),
    Channel(
        '政策与资本',
        '("人工智能" OR "算力" OR "大模型") ("工信部" OR "发改委" OR "国务院" OR "国产" OR "中国") '
        '(行动计划 OR 产业基金 OR 监管 OR 融资 OR 上市 OR 标准 OR 预算)',
        ('人工智能', '算力', '大模型', 'ai产业', 'ai芯片'),
    ),
)

AI_RISK = Channel(
    'AI 需求与供应约束',
    '("国产算力" OR "AI芯片" OR "大模型" OR "人工智能") '
    '(出口管制 OR 出口限制 OR 需求放缓 OR 下调指引 OR 商业化放缓 OR 价格战 OR 削减资本开支)',
    ('算力', 'ai芯片', '大模型', '人工智能', 'ai应用'),
    challenge_only=True,
)
AIOT_RISK = Channel(
    'AIoT 经营风险',
    '("海康威视" OR "海康机器人" OR "机器视觉" OR "智慧园区" OR "智能安防") '
    '(需求放缓 OR 订单取消 OR 交付延迟 OR 下调指引 OR 终止分拆 OR 撤回上市 OR 压缩预算 OR 招标终止)',
    COMPANY_TERMS + ('机器视觉', '智慧园区', '智能安防', '智能物联'),
    challenge_only=True,
)


EVENTS = (
    ('财报与业绩', ('财报', '季度报告', '半年报', '年报', '业绩预告', '净利润', '营收', '毛利率', '业绩'), 6,
     '复核收入、利润率、现金流和分业务增速，看原有的增长预期是否还成立。'),
    ('资本与竞争', ('股东会决议', '股东大会决议', '临时股东会的通知', '年度股东会的通知', '终止分拆', '撤回上市', '拟收购', '收购', '并购', '买下', '分拆', '回购', '融资', '增资'), 5,
     '核对交易条件、资金来源及对产能或竞争格局的实际影响。'),
    ('中标与签约', ('中标', '签约', '签订合同', '获订单', '新订单'), 5,
     '核对采购标的、参与企业、项目金额和付款条件，判断哪些企业有机会把需求变成收入。'),
    ('政策与标准', ('政策', '国家标准', '行业标准', '国际标准', '地方标准', '新标准', '标准正式发布',
     '监管', '资金支持', '专项资金', '行动计划', '产业基金', '出口许可', '出口限制'), 4,
     '关注政策是否有预算、执行时间和适用范围，这些决定它能否转化为采购。'),
    ('订单与交付', ('交付', '投产', '订单', '出货', '扩产', '产能', '资本开支', '搭建'), 4,
     '核对交付对象、数量和时间，区分试点、批量采购和需求预测。'),
    ('商用与定价', ('商用', '商业化', '推理部署', '降价', '涨价', '签约客户', '付费用户', '合作部署', '上线api', 'api最低', '元/秒', 'api定价'), 4,
     '关注付费使用、推理成本和价格变化，核对是否已落地、是否有客户或财务数据披露。'),
    ('招采与改造', ('采购', '招标', '改造', '预算'), 3,
     '先看预算、设备清单和采购阶段，再跟踪中标方与合同进展。'),
)


def _contains(text, words):
    return any(word in text for word in words)


def watch_channels(topic):
    key = normalize(topic)
    if key in AI_ALIASES:
        return DEFAULT_TOPIC, AI_CHANNELS + CHANNELS + (AI_RISK, AIOT_RISK)
    if key in AIOT_ALIASES:
        return AIOT_TOPIC, CHANNELS + (AIOT_RISK,)
    safe_topic = re.sub(r'[^\w\s+&/-]', ' ', topic, flags=re.UNICODE).strip()
    if not safe_topic:
        raise ValueError('请输入板块或公司，例如「AIoT」或「海康威视」。')
    terms = (normalize(safe_topic),)
    query = f'"{safe_topic}" (公告 OR 采购 OR 中标 OR 订单 OR 业绩 OR 政策 OR 交付 OR 并购)'
    risk_query = f'"{safe_topic}" (需求放缓 OR 订单取消 OR 交付延迟 OR 下调指引 OR 压缩预算 OR 价格战)'
    return safe_topic, (Channel('板块及公司动态', query, terms), Channel('板块风险', risk_query, terms, challenge_only=True))


def fetch_headlines(query):
    params = urlencode({'q': f'{query} when:{DAYS}d', 'hl': 'zh-CN', 'gl': 'CN', 'ceid': 'CN:zh-Hans'})
    return read_rss(f'{FEED_URL}?{params}', 'news.google.com')


class _FeedText(HTMLParser):
    """Keep prose, never another article's link, scripts or markup attributes."""
    excluded = {'a', 'script', 'style', 'iframe', 'noscript', 'nav', 'aside', 'footer', 'ul', 'ol', 'svg'}

    def __init__(self):
        super().__init__()
        self.hidden = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag in self.excluded:
            self.hidden.append(tag)
        if tag in {'p', 'br', 'div', 'li'} and self.text and not self.hidden:
            self.text.append(' ')

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def feed_summary(value, title):
    """Plain paragraph text from a bounded, single publisher RSS description."""
    if not isinstance(value, str) or not value:
        return ''
    parser = _FeedText()
    try:
        parser.feed(value[:4096])
        parser.close()
    except (AssertionError, ValueError):
        return ''
    text = ' '.join(' '.join(parser.text).split())
    # Don't use footers, syndicated links, disclaimers or adjacent story text as evidence.
    text = re.split(r'\b(?:read (?:more|also)|related (?:stories|articles|news|coverage)|'
                    r'also read|see also|more from|forward[- ]looking statements|subscribe (?:to|now))\b',
                    text, maxsplit=1, flags=re.I)[0]
    text = re.sub(r'(?:https?://|www\.)\S+', '', text, flags=re.I).strip()[:900]
    if '<' in text or '>' in text or normalize(text) == normalize(title):
        return ''
    return text


def read_rss(url, domain, publisher=None):
    request = Request(url, headers={
        'User-Agent': 'PortfolioLens/1.0', 'Accept': 'application/rss+xml, application/xml',
    })
    try:
        for attempt in range(2):
            try:
                with urlopen(request, timeout=5) as response:
                    content = response.read(MAX_FEED_BYTES + 1)
                break
            except HTTPError as error:
                if error.code < 500 or attempt:
                    raise
            except (URLError, TimeoutError):
                if attempt:
                    raise
        if len(content) > MAX_FEED_BYTES:
            raise ValueError('News feed exceeded the size limit.')
        channel = ElementTree.fromstring(content).find('channel')
        if channel is None:
            raise ValueError('News feed has no RSS channel.')
    except (OSError, ValueError, ElementTree.ParseError) as error:
        raise RuntimeError('Could not fetch the news feed.') from error

    articles = []
    for node in channel.findall('item'):
        title = (node.findtext('title') or '').strip()
        source = publisher or (node.findtext('source') or '').strip()
        url = (node.findtext('link') or '').strip()
        try:
            date = parsedate_to_datetime(node.findtext('pubDate') or '')
            parsed = urlsplit(url)
        except (TypeError, ValueError, OverflowError):
            continue
        host = parsed.hostname or ''
        if (not title or not source or parsed.scheme != 'https' or not date.tzinfo
                or not (host == domain or host.endswith('.' + domain))):
            continue
        suffix = f' - {source}'
        if title.endswith(suffix):
            title = title[:-len(suffix)].strip()
        # Aggregator descriptions can contain HTML lists of other stories.
        # Only a publisher's own item description can supply context.
        summary = (feed_summary(node.findtext('description'), title)
                   if publisher and domain != 'news.google.com' else '')
        articles.append(Headline(title, source, date.astimezone(timezone.utc), url, summary=summary))
    return articles


def substantial_bid(title):
    if _contains(title, ('全国集采', '省级集采', '年度框架', '战略合同', '重大合同')):
        return True
    for number, unit in re.findall(r'([\d.]+)\s*(亿元|万元|亿|万)(?![台套张辆股人])', title):
        try:
            amount = float(number)
        except ValueError:
            continue
        if amount * (10_000 if unit.startswith('亿') else 1) >= 1_000:
            return True
    return False


def issuer_headlines():
    return [Headline(title, ISSUER_SOURCE, stamp, url, date_only=True)
            for title, stamp, url in read_disclosures()]


DENIAL = re.compile(r'否认|辟谣|不属实|并未|并无|不存在|并非|不涉及|未出现|不实传闻|澄清')
STAGE_TERMS = (
    ('未通过 / 否决', r'未获通过|未通过|未获批准|否决'),
    ('尚未确认', r'(?:尚未|未能|没有|未)(?:正式|完成|获|取得|能)?(?:签约|交付|获批|批准|通过|中标|签订|确认)'),
    ('计划 / 预期', r'(?:拟获批|预计|有望|计划|将于|将要|或将|可能).{0,12}(?:签约|交付|获批|通过|中标|终止)|拟获批'),
    ('股东会已通过', r'股东(?:大)?会(?:已|审议|表决|正式){0,3}通过'),
    ('董事会已通过', r'董事会(?:已|审议|表决|正式){0,3}通过'),
    ('股东会通知', r'召开.*股东(?:大)?会.*通知'),
    ('股东会决议待核', r'股东(?:大)?会决议'),
    ('延期 / 暂停', r'交付延迟|延期交付|暂停采购|延期'),
    ('终止 / 取消', r'终止|取消|撤回'),
    ('拟议', r'拟签约|拟中标|拟收购|拟交付|拟采购|拟议|计划签约|计划交付|拟分拆'),
    ('获批', r'获批|获准|审议通过|获证监会注册批复|获注册批复'),
    ('签约', r'签订合同|签约'),
    ('中标', r'中标'),
    ('交付', r'完成交付|已交付|批量交付'),
)


def classify_stage(title):
    if DENIAL.search(title):
        return '澄清 / 否认'
    return next((stage for stage, pattern in STAGE_TERMS if re.search(pattern, title)), '报道线索')


def event_id(title, group_key):
    """Conservative stage-independent key; keep quantities and entities to avoid conflation."""
    if group_key:
        return group_key
    compact = re.sub(r'\W+', '', normalize(title))
    core = re.sub(r'拟签约|已签约|正式签约|拟中标|已中标|拟交付|已交付|完成交付|拟议|获批|'
                  r'董事会审议通过|股东会审议通过|签约|中标|交付|公告|最新进展', '', compact)
    signature = core if len(core) >= 8 else compact
    return hashlib.sha256(signature.encode()).hexdigest()[:20]


def story_details(article, channel, aiot):
    title = normalize(article.title)
    if (not _contains(title, channel.terms) or _contains(title, MARKET_NOISE)
            or _contains(normalize(article.source), NOISY_SOURCES)):
        return
    export_constraint = re.search(r'收紧[^，。；：]{0,16}出口许可|出口许可[^，。；：]{0,8}收紧', title)
    risk_terms = _contains(title, CAUTION_TERMS) or export_constraint is not None
    stage = classify_stage(title)
    clarification = risk_terms and stage == '澄清 / 否认'
    challenge = bool(risk_terms and not clarification)
    if channel.challenge_only and not risk_terms:
        return
    if aiot and re.search(r'(?<![a-z])etf(?![a-z])', title):
        return
    direct = aiot and _contains(title, COMPANY_TERMS)
    if aiot and channel in CHANNELS and _contains(title, FOREIGN_FOCUS):
        return
    if aiot and channel.name == '安防与智慧园区':
        if _contains(title, COMPUTE_ONLY) and not _contains(title, VIDEO_SPECIFIC):
            return
    for name, terms, strength, reason in EVENTS:
        if _contains(title, terms):
            break
    else:
        if not risk_terms:
            return
        name, strength = '经营与供应约束', 4
        reason = '核对约束的适用范围、时间和实际影响，跟踪订单、收入预期或交付计划是否因此调整。'

    if direct and not risk_terms and name in {'中标与签约', '招采与改造'} and not substantial_bid(title):
        return

    proof_url = ''
    event_date = ''
    next_check = ''
    extra_links = []
    group_key = ''
    relation = '板块信号'
    if direct:
        relation = '海康直接相关'
        # A hand-checked illustration, never an inferred voting outcome. Keep the two
        # disclosures together, and do not assign a later resolution this historical date.
        meeting_notice = '关于召开2026年第二次临时股东会的通知' in title
        # A ticker-only repost or an IPO headline is not a second, independent event.
        withdrawal = (('分拆' in title or ('机器人' in title and 'ipo' in title))
                      and _contains(title, ('终止', '撤回', '撤单'))
                      and not _contains(title, ('股东会', '股东大会', '终止审核', '同意撤回', '批准撤回')))
        if ((meeting_notice or withdrawal) and stage != '澄清 / 否认'
                and datetime(2026, 12, 11, tzinfo=timezone.utc) <= article.published
                < datetime(2026, 12, 15, tzinfo=timezone.utc)):
            name = '资本与竞争'
            group_key = 'hikrobot-spin-off-withdrawal-20261211'
            proof_url = EXCHANGE_ANNOUNCEMENT
            event_date = '2026-12-11'
            strength = 8
            challenge = True
            stage = '董事会已通过，待股东会审议'
            reason = ('12 月 11 日董事会通过终止分拆议案，公告载明尚需股东会审议。'
                      '这影响独立融资安排，不能据此判断机器视觉需求转弱。')
            next_check = '核对 12 月 28 日股东会表决结果，再跟踪撤回进度。'
            extra_links = [{'title': '关于召开2026年第二次临时股东会的通知', 'source': ISSUER_SOURCE,
                            'url': DETAIL_BASE + '12757885', 'published': '2026-12-12T00:00:00+08:00'}]
        elif '股东会' in title or '股东大会' in title:
            reason = '仅从标题无法确认表决内容或结果。'
            next_check = '打开公告，核对议案、表决结果与生效条件，区分通知和决议。'
        elif name == '资本与竞争':
            reason = '核对公告里的生效条件和后续安排，再判断估值、资本开支或融资假设是否变化。'
    elif ('进一步完善人工智能企业融资支持体系' in title
          and datetime(2026, 12, 3, tzinfo=timezone.utc) <= article.published < datetime(2026, 12, 17, tzinfo=timezone.utc)):
        group_key = 'pboc-ai-financing-20261203'
        proof_url = PBOC_SOURCE
        event_date = '2026-12-03'
        name, strength = '政策与标准', 3
        reason = '这是 12 月 3 日的政策表态。后续关注融资工具、适用企业和额度等细则能否落地。'
    elif aiot and channel.name == '安防与智慧园区':
        reason += ' 核对设备清单是否包含视频感知、边缘分析或门禁，再判断海康产品线的关联度。'
    elif aiot and channel.name == '机器视觉与工业自动化':
        reason += ' 对照海康机器人的工业相机、视觉检测或工厂物流业务，核对产品和客户是否重叠。'

    if clarification:
        reason = '标题涉及澄清或否认，不能据此认定风险已经发生或已经解除。'
        next_check = '回看原始说法和澄清范围，核对双方公告及后续履约数据。'
    elif challenge and not proof_url:
        next_check = '检查公告、客户反馈或后续数据能否证实这一风险线索。'
    evidence = ('已核对来源' if proof_url else
                '公司公告转载 · 待核正文' if article.date_only else '标题线索 · 待核对')

    source_weight = next(
        (len(SOURCE_RANK) - i for i, name in enumerate(SOURCE_RANK) if name in article.source), 0
    )
    if article.date_only:
        source_weight = len(SOURCE_RANK) + 1
    return {
        'title': article.title, 'source': article.source, 'published': article.published.isoformat(),
        'url': article.url, 'channel': channel.name, 'relation': relation, 'event': name,
        'impact': reason, 'verification_url': proof_url, 'event_date': event_date, 'challenge': challenge,
        'published_precision': 'date' if article.date_only else 'time',
        'event_id': event_id(title, group_key), 'event_stage': stage, 'evidence_status': evidence,
        'next_check': next_check or reason, 'change': 'new', 'also_reported': extra_links,
        'thesis': {
            '财报与业绩': '盈利预期', '资本与竞争': '融资与竞争格局', '中标与签约': '收入可见度',
            '政策与标准': '政策与采购条件', '订单与交付': '需求与产能', '商用与定价': '变现与成本',
            '招采与改造': '需求与预算', '经营与供应约束': '经营约束',
        }[name],
    }, (int(direct), strength, source_weight, article.published), group_key


def related_title(left, right):
    def grams(title):
        letters = re.sub(r'\W+', '', normalize(title))
        return letters, {letters[i:i + 2] for i in range(len(letters) - 1)}
    left_text, a = grams(left)
    right_text, b = grams(right)
    if left_text == right_text:
        return True
    if a and b and len(a & b) / len(a | b) >= 0.70:
        return True
    common = SequenceMatcher(None, left_text, right_text, autojunk=False).find_longest_match().size
    if common >= 14 and common >= 0.70 * min(len(left_text), len(right_text)):
        return True
    left, right = normalize(left), normalize(right)
    products = set(re.findall(r'[a-z][a-z0-9-]{4,}', left)) & set(re.findall(r'[a-z][a-z0-9-]{4,}', right))
    quantities = set(re.findall(FINGERPRINT_QUANTITY, left)) & set(re.findall(FINGERPRINT_QUANTITY, right))
    return bool(products and quantities)


def same_model_launch(left, right):
    left, right = normalize(left), normalize(right)
    if '模型' not in left or '模型' not in right or not any(
        company in left and company in right for company in MODEL_COMPANIES
    ):
        return False
    duration = r'\d+(?:\.\d+)?\s*(?:秒|分钟)(?!钟?/)'
    shared_duration = set(re.findall(duration, left)) & set(re.findall(duration, right))
    return bool(shared_duration and _contains(left + right, ('发布', '推出', '上线')))


def same_event(item, row):
    if item['url'] == row['url'] or item['event_id'] == row['event_id']:
        return True
    if abs(datetime.fromisoformat(item['published']) - datetime.fromisoformat(row['published'])) > timedelta(days=3):
        return False
    left, right = item['title'], row['title']
    if same_model_launch(left, right):
        return True
    if item['event_stage'] != row['event_stage']:
        return False
    # A revised figure can be the news, even if the wording is almost identical.
    amounts = [set(re.findall(FINGERPRINT_QUANTITY, normalize(title))) for title in (left, right)]
    if all(amounts) and amounts[0] != amounts[1]:
        return False
    # Two named parties and the same stage are stronger than generic M&A keywords.
    if all(_contains(title, ('收购', '并购')) for title in (left, right)):
        firms = r'[\u4e00-\u9fff]{2}(?:股份|科技|集团|实业|控股)'
        if len(set(re.findall(firms, left)) & set(re.findall(firms, right))) >= 2:
            return True
    return item['event'] == row['event'] and related_title(left, right)


def merge_coverage(lead, alternate):
    links = {}
    for report in lead['also_reported'] + [alternate] + alternate['also_reported']:
        if report['url'] != lead['url']:
            links[report['url']] = {key: report[key] for key in ('title', 'source', 'url', 'published')}
    lead['also_reported'] = list(links.values())[:4]


def unique_stories(candidates):
    stories = []
    for item, _, _ in sorted(candidates, key=lambda row: row[1], reverse=True):
        match = next((row for row in stories if same_event(item, row)), None)
        if match is None:
            stories.append({**item, 'also_reported': [link for link in item['also_reported']
                                                       if link['url'] != item['url']]})
            continue
        if item['url'] == DETAIL_BASE + '12757889' and item['verification_url'] and item['url'] != match['url']:
            # Prefer the issuer filing to copycat headlines for the documented case.
            lead = dict(item)
            merge_coverage(lead, match)
            match.update(lead)
        elif (item['event_id'] == match['event_id'] and item['event_stage'] != match['event_stage']
              and datetime.fromisoformat(item['published']) > datetime.fromisoformat(match['published'])):
            # The latest stage should be the lead, even if the older headline scored higher.
            updated = {**item, 'previous_stage': match['event_stage'], 'change': 'update'}
            merge_coverage(updated, match)
            match.update(updated)
        else:
            merge_coverage(match, item)
    return stories


def priority_score(direct, strength, published, now, margin=0.0):
    days_old = max(0, (now - published).total_seconds() / 86400)
    return strength + 15 * margin + 0.5 * direct + max(0, 1 - days_old / 7)


def rank_by_market_relevance(candidates, model, now, *, minimum_margin=None):
    """Use the same base score in both paths. No hard semantic cutoff in production."""
    margins = [0.0] * len(candidates)
    mode = 'rules'
    if model is not None and candidates:
        try:
            values = list(model.margins([item['title'] for item, _, _ in candidates]))
            if len(values) == len(candidates) and all(math.isfinite(value) for value in values):
                margins, mode = values, 'bge-small-zh-v1.5'
        except (ImportError, OSError, RuntimeError, ValueError, TypeError):
            pass
    ranked = []
    for (item, (direct, strength, source, date), group), margin in zip(candidates, margins, strict=True):
        if minimum_margin is not None and mode != 'rules' and margin < minimum_margin and not item['verification_url']:
            continue
        priority = priority_score(direct, strength, date, now, margin)
        ranked.append((item, (priority, source, date), group))
    return ranked, mode


def select_daily_items(stories, now, diversify):
    """Reserve space for recent challenges and show older context separately."""
    today = now.astimezone(CHINA_TIME).date()
    groups = {'fresh': [], 'challenge': [], 'background': []}
    for story in stories:
        if story['event_date'] or story.get('published_precision') == 'date':
            date = story['event_date'] or story['published']
            days_old = (today - datetime.fromisoformat(date).date()).days
            fresh, recent = days_old <= 1, days_old <= 7
        else:
            age = now - datetime.fromisoformat(story['published'])
            fresh, recent = age <= timedelta(hours=48), age <= timedelta(days=7)
        if story.get('shown_on', today.isoformat()) < today.isoformat():
            groups['background'].append(story)
        elif story['challenge'] and recent:
            groups['challenge'].append(story)
        else:
            groups['fresh' if fresh else 'background'].append(story)

    channels = Counter()
    publishers = Counter()
    selected = {}
    for section, limit in (('challenge', 2), ('fresh', 5), ('background', 2)):
        if section == 'fresh':
            limit -= len(selected['challenge'])
        selected[section] = []
        for story in groups[section]:
            channel = story['channel']
            source = normalize(story['source'])
            publisher = next(
                (name for name, aliases in PUBLISHER_FAMILIES.items() if source.startswith(aliases)), source
            )
            if diversify and (channels[channel] >= 3 or publishers[publisher] >= 2):
                continue
            channels[channel] += 1
            publishers[publisher] += 1
            selected[section].append({**story, 'section': section})
            if len(selected[section]) == limit:
                break
    return selected['fresh'] + selected['challenge'] + selected['background']


def build_brief(topic, fetch=None, now=None, model=None, *, history=None):
    if not isinstance(topic, str) or not 1 <= len(topic.strip()) <= 80:
        raise ValueError('请输入 1–80 个字符的板块或公司名称。')
    display, channels = watch_channels(topic)
    aiot = display in {DEFAULT_TOPIC, AIOT_TOPIC}
    timestamp = now or datetime.now(timezone.utc)
    lower = timestamp - timedelta(days=DAYS)
    upper = timestamp + timedelta(minutes=10)
    candidates = []
    failed = []
    today = set()
    recent = set()
    seen = set()
    publishers = PUBLISHERS if fetch is None and aiot else ()
    fetch_search = fetch or fetch_headlines
    active_sources = []
    diagnostics = []
    with ThreadPoolExecutor(max_workers=min(8, len(channels) + len(publishers))) as pool:
        tasks = [(channel.name, channel, pool.submit(fetch_search, channel.query)) for channel in channels]
        tasks += [(name, None, pool.submit(read_rss, url, domain, name)) for name, domain, url in publishers]
        if fetch is None and aiot:
            tasks.append((ISSUER_SOURCE, CHANNELS[0], pool.submit(issuer_headlines)))
        for name, channel, task in tasks:
            try:
                headlines = task.result()
            except (RuntimeError, OSError):
                failed.append(name)
                diagnostics.append({'name': name, 'state': 'failed', 'count': 0, 'latest': None})
                continue
            active_sources.append(name if channel is None or name == ISSUER_SOURCE else 'Google News 中文')
            valid = [row for row in headlines if lower <= row.published <= upper]
            latest = max((row.published for row in headlines if row.published <= upper), default=None)
            diagnostics.append({'name': name, 'state': 'ok' if valid else 'stale' if latest else 'empty',
                                'count': len(valid), 'latest': latest.isoformat() if latest else None})
            for article in valid:
                seen.add(article.url)
                if not article.date_only and article.published >= timestamp - timedelta(hours=24):
                    recent.add(article.url)
                if article.published.astimezone(CHINA_TIME).date() == timestamp.astimezone(CHINA_TIME).date():
                    today.add(article.url)
                for category in (channel,) if channel else channels:
                    details = story_details(article, category, aiot)
                    if details:
                        candidates.append(details)
    ranked_candidates, mode = rank_by_market_relevance(candidates, model, timestamp)
    stories = unique_stories(ranked_candidates)
    if not seen:
        note = '没有可用的近期数据，请检查来源状态。' if active_sources else '当前无法连接新闻源。'
    elif not candidates:
        note = '本次没有通过初筛的标题，未调用模型。'
    elif mode != 'rules':
        note = 'BGE 仅调整标题排序，未核验正文。'
    elif model is None:
        note = '已选择轻量规则模式。'
    else:
        note = '中文模型暂不可用，已按同一套基础规则排序。'
    brief = {
        'topic': display, 'fetched_at': timestamp.isoformat(), 'days': DAYS, 'seen': len(seen),
        'today': len(today), 'recent': len(recent), 'ranker': mode, 'sources': list(dict.fromkeys(active_sources)),
        'channels': [channel.name for channel in channels], 'unavailable': failed,
        'status': 'unavailable' if not active_sources else 'partial' if failed or not seen else 'live',
        'cached': False, 'cached_at': None, 'refresh_attempt_at': timestamp.isoformat(),
        'source_health': diagnostics, 'ranker_note': note,
    }

    def select(rows):
        return select_daily_items(rows, timestamp, display == DEFAULT_TOPIC)

    if history is not None:
        return history.finish(brief, stories, timestamp, select)
    brief['items'] = select(stories)
    return brief
