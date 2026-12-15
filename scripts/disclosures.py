"""Public issuer announcements: a Sina Finance mirror, not a direct exchange API."""
from datetime import datetime, timezone, timedelta
from html import unescape
import re
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

ISSUER_LIST = 'https://money.finance.sina.com.cn/corp/go.php/vCB_AllBulletin/stockid/002415.phtml'
ISSUER_SOURCE = '海康威视公告（新浪财经转载）'
DETAIL_BASE = 'https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?stockid=002415&id='
ENTRY = re.compile(
    r'(\d{4}-\d\d-\d\d)\s*<a\b[^>]*?\bhref=[\'"]([^\'"]+)[\'"][^>]*>([^<]{1,300})</a>', re.I
)


def parse_disclosures(html):
    # The list provides only a calendar date; do not present local midnight as a real release time.
    for raw_date, link, title in ENTRY.findall(unescape(html)):
        try:
            parsed = urlsplit(link)
            values = parse_qs(parsed.query)
            doc = values.get('id', [''])[0]
            stamp = datetime.strptime(raw_date, '%Y-%m-%d').replace(tzinfo=timezone(timedelta(hours=8)))
        except ValueError:
            continue
        if (parsed.path != '/corp/view/vCB_AllBulletinDetail.php'
                or parsed.netloc not in ('', 'money.finance.sina.com.cn')
                or values.get('stockid') != ['002415'] or not re.fullmatch('[0-9]{1,15}', doc)
                or not title.strip().startswith('海康威视')):
            continue
        yield title.strip(), stamp, DETAIL_BASE + doc


def read_disclosures():
    request = Request(ISSUER_LIST, headers={'User-Agent': 'PortfolioLens/1.0', 'Accept': 'text/html'})
    try:
        with urlopen(request, timeout=6) as response:
            raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ValueError('Issuer list exceeds the size limit.')
            charset = response.headers.get_content_charset() or 'gbk'
            entries = list(parse_disclosures(raw.decode(charset, errors='replace')))
        if not entries:
            raise ValueError('Issuer list format changed.')
        return entries
    except (OSError, ValueError, LookupError) as error:
        raise RuntimeError('Could not retrieve the issuer announcement list.') from error
