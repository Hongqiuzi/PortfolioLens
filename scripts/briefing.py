"""Build a dated, source-linked industry brief from Chinese news search feeds."""
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from scripts.dataset import normalize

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


CHANNELS = (
    Channel(
        '海康公司动态',
        '("海康威视" OR "海康机器人") (分拆 OR 财报 OR 业绩 OR 中标 OR 订单 OR 回购 OR 并购)',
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
    ('资本与竞争', ('终止分拆', '撤回上市', '拟收购', '收购', '并购', '买下', '分拆', '回购', '融资', '增资'), 5,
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
        articles.append(Headline(title, source, date.astimezone(timezone.utc), url))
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


def story_details(article, channel, aiot):
    title = normalize(article.title)
    if (not _contains(title, channel.terms) or _contains(title, MARKET_NOISE)
            or _contains(normalize(article.source), NOISY_SOURCES)):
        return
    export_constraint = re.search(r'收紧[^，。；：]{0,16}出口许可|出口许可[^，。；：]{0,8}收紧', title)
    challenge = _contains(title, CAUTION_TERMS) or export_constraint is not None
    if channel.challenge_only and not challenge:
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
        if not challenge:
            return
        name, strength = '经营与供应约束', 4
        reason = '核对约束的适用范围、时间和实际影响，跟踪订单、收入预期或交付计划是否因此调整。'

    if direct and name in {'中标与签约', '招采与改造'} and not substantial_bid(title):
        return

    proof_url = ''
    event_date = ''
    group_key = ''
    relation = '板块信号'
    if direct:
        relation = '海康直接相关'
        if ('海康机器人' in title and '分拆' in title and _contains(title, ('终止', '撤回'))
                and datetime(2026, 12, 11, tzinfo=timezone.utc) <= article.published
                < datetime(2026, 12, 15, tzinfo=timezone.utc)):
            group_key = 'hikrobot-spin-off-withdrawal-20261211'
            proof_url = EXCHANGE_ANNOUNCEMENT
            event_date = '2026-12-11'
            strength = 8
            reason = ('12 月 11 日董事会通过终止分拆议案，公告载明尚需股东会审议。'
                      '先调整对独立上市和融资节奏的预期，再用订单、交付和分部业绩判断经营进展。')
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

    if challenge and not proof_url:
        reason += ' 检查是否有公告、客户反馈或后续数据支持这个风险信号。'

    source_weight = next(
        (len(SOURCE_RANK) - i for i, name in enumerate(SOURCE_RANK) if name in article.source), 0
    )
    return {
        'title': article.title, 'source': article.source, 'published': article.published.isoformat(),
        'url': article.url, 'channel': channel.name, 'relation': relation, 'event': name,
        'impact': reason, 'verification_url': proof_url, 'event_date': event_date, 'challenge': challenge,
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


def unique_stories(candidates):
    seen_urls = set()
    seen_groups = set()
    stories = []
    for item, _, group in sorted(candidates, key=lambda row: row[1], reverse=True):
        if item['url'] in seen_urls or (group and group in seen_groups):
            continue
        published = datetime.fromisoformat(item['published'])
        if any(
            abs(published - datetime.fromisoformat(row['published'])) <= timedelta(days=3)
            and ((item['event'] == row['event'] and related_title(item['title'], row['title']))
                 or same_model_launch(item['title'], row['title']))
            for row in stories
        ):
            continue
        seen_urls.add(item['url'])
        if group:
            seen_groups.add(group)
        stories.append(item)
    return stories


def rank_by_market_relevance(candidates, model, now):
    if not candidates or model is None:
        return candidates, 'rules'
    try:
        margins = model.margins([item['title'] for item, _, _ in candidates])
    except (ImportError, OSError, RuntimeError, ValueError):
        return candidates, 'rules'
    ranked = []
    for (item, (direct, strength, source, date), group), margin in zip(candidates, margins, strict=True):
        if margin < -0.065 and not item['verification_url']:
            continue
        days_old = max(0, (now - date).total_seconds() / 86400)
        recency = max(0, 1 - days_old / 7)
        priority = strength + 15 * margin + 0.5 * direct + recency
        ranked.append((item, (priority, source, date), group))
    return ranked, 'bge-small-zh-v1.5'


def select_daily_items(stories, now, diversify):
    """Reserve space for recent challenges and show older context separately."""
    today = now.astimezone(CHINA_TIME).date()
    groups = {'fresh': [], 'challenge': [], 'background': []}
    for story in stories:
        if story['event_date']:
            days_old = (today - datetime.fromisoformat(story['event_date']).date()).days
            fresh, recent = days_old <= 1, days_old <= 7
        else:
            age = now - datetime.fromisoformat(story['published'])
            fresh, recent = age <= timedelta(hours=48), age <= timedelta(days=7)
        if story['challenge'] and recent:
            groups['challenge'].append(story)
        else:
            groups['fresh' if fresh else 'background'].append(story)

    channels = Counter()
    publishers = Counter()
    selected = {}
    for section, limit in (('challenge', 2), ('fresh', 5), ('background', 2)):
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


def build_brief(topic, fetch=None, now=None, model=None):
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
    with ThreadPoolExecutor(max_workers=min(8, len(channels) + len(publishers))) as pool:
        tasks = [(channel.name, channel, pool.submit(fetch_search, channel.query)) for channel in channels]
        tasks += [(name, None, pool.submit(read_rss, url, domain, name)) for name, domain, url in publishers]
        for name, channel, task in tasks:
            try:
                headlines = task.result()
            except RuntimeError:
                failed.append(name)
                continue
            active_sources.append(name if channel is None else 'Google News 中文')
            for article in headlines:
                if not lower <= article.published <= upper:
                    continue
                seen.add(article.url)
                if article.published >= timestamp - timedelta(hours=24):
                    recent.add(article.url)
                if article.published.astimezone(CHINA_TIME).date() == timestamp.astimezone(CHINA_TIME).date():
                    today.add(article.url)
                for category in (channel,) if channel else channels:
                    details = story_details(article, category, aiot)
                    if details:
                        candidates.append(details)
    ranked_candidates, mode = rank_by_market_relevance(candidates, model, timestamp)
    items = select_daily_items(unique_stories(ranked_candidates), timestamp, display == DEFAULT_TOPIC)
    return {
        'topic': display, 'fetched_at': timestamp.isoformat(), 'days': DAYS, 'seen': len(seen),
        'today': len(today), 'recent': len(recent), 'ranker': mode, 'sources': list(dict.fromkeys(active_sources)),
        'channels': [channel.name for channel in channels], 'unavailable': failed,
        'status': 'unavailable' if not active_sources else 'partial' if failed else 'live',
        'items': items,
    }
