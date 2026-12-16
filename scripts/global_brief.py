"""English, source-linked market watchlists with local headline and publisher-evidence rules."""
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from scripts import chip_evidence as chip
from scripts.briefing import FEED_URL, Headline, read_rss
from scripts.dataset import normalize

GLOBAL_DEFAULT_TOPIC = 'AI & technology'
DAYS = 14
MAX_ITEMS = 5
FRESH_AGE = timedelta(hours=48)
FUTURE_TOLERANCE = timedelta(minutes=10)
PUBLISHERS = (
    ('CNBC Technology', 'https://www.cnbc.com/id/19854910/device/rss/rss.html', 'cnbc.com', 'CNBC'),
    ('TechCrunch', 'https://techcrunch.com/feed/', 'techcrunch.com', 'TechCrunch'),
    ('BBC Technology', 'https://feeds.bbci.co.uk/news/technology/rss.xml', 'bbc.co.uk', 'BBC News'),
)
GOOGLE = 'Google News (US English)'
BUSINESS = 'Market developments'
RISKS = 'Risk signals'
RULES_NOTE = 'Rules prioritize recent business and risk headlines. They do not verify the full article or predict prices.'
CACHE_NOTE = 'No usable update from this refresh. Showing the last saved brief, which may be out of date.'

AI = ('AI', 'artificial intelligence', 'generative AI', 'OpenAI', 'Anthropic', 'AI agents',
      'AI infrastructure', 'AI models', 'large language models', 'data centers',
      'data centres', 'Nvidia', 'AI chips', 'robotics', 'semiconductors')
CHIPS = ('semiconductor', 'semiconductors', 'AI chip', 'AI chips', 'GPU', 'GPUs', 'Nvidia',
         'NVDA', 'AMD', 'Broadcom', 'AVGO', 'TSMC', 'ASML', 'Intel', 'Micron',
         'memory chips', 'HBM', 'chipmakers', 'chipmaker', 'foundry', 'foundries')
CLOUD = ('cloud', 'enterprise software', 'SaaS', 'hyperscaler', 'hyperscalers', 'Azure',
         'AWS', 'Oracle', 'Salesforce', 'Snowflake', 'ServiceNow', 'data center',
         'data centers', 'data centre', 'data centres', 'Google Cloud', 'Microsoft')
CYBER = ('cybersecurity', 'cyber security', 'security software', 'cloud security', 'endpoint security',
         'CrowdStrike', 'CRWD', 'Palo Alto Networks', 'PANW', 'Fortinet', 'Zscaler', 'SentinelOne')
EV = ('electric vehicle', 'electric vehicles', 'EV', 'EVs', 'Tesla', 'TSLA', 'Rivian',
      'General Motors', 'BYD', 'Waymo', 'robotaxi', 'robotaxis', 'EV batteries',
      'EV charging', 'self-driving', 'autonomous driving', 'electric cars')

# Keep search terms smaller than acceptance terms: aggregation can return loosely related results.
PRESETS = {
    GLOBAL_DEFAULT_TOPIC: (AI, ('artificial intelligence', 'generative AI', 'AI infrastructure',
                               'AI chips', 'OpenAI', 'Anthropic', 'Nvidia')),
    'AI chips': (CHIPS, ('AI chips', 'semiconductors', 'chipmakers', 'Nvidia', 'AMD', 'TSMC', 'ASML')),
    'Cloud & software': (CLOUD, ('cloud computing', 'enterprise software', 'SaaS',
                                 'AWS', 'Azure', 'Google Cloud', 'Oracle', 'Salesforce')),
    'Cybersecurity': (CYBER, ('cybersecurity', 'security software', 'CrowdStrike',
                              'Palo Alto Networks', 'Fortinet', 'Zscaler', 'SentinelOne')),
    'EV & mobility': (EV, ('electric vehicles', 'Tesla', 'Rivian', 'BYD', 'Waymo', 'robotaxi', 'self-driving')),
}
PRESET_ALIASES = {
    'ai': GLOBAL_DEFAULT_TOPIC, 'tech': GLOBAL_DEFAULT_TOPIC, 'technology': GLOBAL_DEFAULT_TOPIC,
    'artificial intelligence': GLOBAL_DEFAULT_TOPIC, 'semiconductors': 'AI chips',
    'semiconductor': 'AI chips', 'chips': 'AI chips', 'cloud': 'Cloud & software',
    'cloud computing': 'Cloud & software', 'cloud and software': 'Cloud & software',
    'cyber security': 'Cybersecurity', 'ev': 'EV & mobility', 'evs': 'EV & mobility',
    'electric vehicles': 'EV & mobility', 'ev and mobility': 'EV & mobility',
    **{normalize(name): name for name in PRESETS},
}
COMPANY_ALIASES = (
    ('Nvidia', 'NVDA'), ('Microsoft', 'MSFT'), ('Apple', 'AAPL'), ('Tesla', 'TSLA'),
    ('Amazon', 'AMZN'), ('Alphabet', 'GOOG', 'GOOGL'), ('Broadcom', 'AVGO'),
    ('Taiwan Semiconductor', 'TSMC', 'TSM'), ('CrowdStrike', 'CRWD'),
    ('Palo Alto Networks', 'PANW'), ('Oracle', 'ORCL'), ('Advanced Micro Devices', 'AMD'),
    ('General Motors', 'GM'), ('Salesforce', 'CRM'),
)
# Named issuers only; a sector keyword alone is not enough for event clustering.
REPORT_ACTORS = COMPANY_ALIASES + tuple((name,) for name in (
    'ASML', 'Intel', 'Micron', 'OpenAI', 'Anthropic', 'ServiceNow', 'Snowflake', 'Fortinet',
    'Zscaler', 'SentinelOne', 'Rivian', 'BYD', 'Waymo', 'Ford', 'Volkswagen', 'Toyota', 'Meta',
))
QUARTER = re.compile(
    r'\bq([1-4])\b|\b(first|second|third|fourth)[ -]quarter\b'
)
EARNINGS_PRINT = re.compile(r'\b(?:earnings|quarterly results|q[1-4]|'
                            r'(?:first|second|third|fourth)[ -]quarter)\b')
REPORTED_ACTION = re.compile(r'\b(?:beat\w*|miss\w*|reports?|reported|post\w*|tops?|'
                             r'jump\w*|surge\w*|fall\w*|fell|rose|ris\w*|record|declin\w*)\b')
DRIVING = re.compile(r'\b(?:full self[- ]driving|self[- ]driving|autonomous driving|assisted driving|'
                     r'hands[- ](?:off|free)|driver[- ]assistance|fsd)\b')
APPROVAL_ACTION = re.compile(
    r'\b(?:approved|cleared|authori[sz](?:ed|es)|'
    r'(?:gets?|gains?|gained|receiv(?:es|ed)|secur(?:es|ed)|wins?|won) (?:[\w-]+ ){0,3}approval)\b'
)
MARKETS = {
    'eu': re.compile(r'\b(?:eu|e\.u\.|europe|european union|european commission)\b'),
    'us': re.compile(r'\b(?:us|u\.s\.|united states|nhtsa)\b'),
    'uk': re.compile(r'\b(?:uk|u\.k\.|united kingdom)\b'),
    'china': re.compile(r'\bchina\b'),
    'germany': re.compile(r'\bgermany\b'),
}
SEARCH_BUSINESS = ('earnings OR revenue OR guidance OR funding OR investment OR acquisition OR approval OR '
                   'contract OR shipment OR spending OR production OR regulation OR pricing OR sales')
SEARCH_RISKS = ('"guidance cut" OR "export restrictions" OR "export controls" OR "demand slows" OR '
                '"production delays" OR "shipment pause" OR "spending cuts" OR layoffs OR tariffs')
SEARCH_CYBER = 'earnings OR revenue OR guidance OR funding OR acquisition OR contract OR customers'

NOISE = re.compile(
    r'\b(?:how to|what is|buyers? guide|shopping guide|price target|stock picks?|stocks to buy|'
    r'market size report|best (?:stocks|deals|tools|apps|laptops|gadgets)|stock market today|live blog|'
    r'earnings preview|earnings date|earnings calendar|sponsored|press roundup|opinion|giveaway|'
    r'(?:stock|share) price (?:forecast|prediction|outlook)|'
    r'morning call sheet|weekly recap|market wrap|stocks (?:climb|fall|rise|slide) as|stock (?:rises|falls|jumps|dips|pops|surges|slides|sinks|'
    r'plunges|rallies))\b|\breview:', re.I,
)
COMMENTARY = re.compile(
    r'\b(?:should|needs? to|has to|ought to) (?:[\w-]+ ){0,12}'
    r'(?:cut|lower|trim|reduce|reset|raise|slash|cancel|delay|halt)\b|'
    r'\banalysts? (?:eye|weigh|debate|predict|expect|urge|suggest|speculate)\b|'
    r"\bwhat(?:'s| is) priced in\b|\btrad(?:es|ing) at .{0,70}\b(?:earnings|revenue|sales|ebitda)\b|"
    r'\b\d+(?:\.\d+)?\s*(?:x|times)\s+(?:[\w’\'“”-]+ ){0,5}(?:earnings|sales|revenue|ebitda)\b', re.I,
)
# The product covers the cybersecurity industry as a business, not incidents or techniques.
TECHNICAL_CYBER = re.compile(
    r'\b(?:exploits?|exploited|exploiting|exploitation|zero[- ]days?|vulnerabilit\w*|CVE-\d+|'
    r'hackers?|hacked|hacking|malware|ransomware|phishing|credential theft|threat actors?|'
    r'data breaches?|remote code execution|proof[- ]of[- ]concept|penetration test\w*)\b', re.I,
)
UNCERTAIN = re.compile(
    r'\b(?:reportedly|sources say|people familiar|according to (?:sources|people)|unconfirmed|rumou?rs?)\b', re.I,
)
DENIAL = re.compile(
    r'\b(?:denies|dismisses|rebuts|disputes)\b|'
    r'\b(?:no plans? to|not (?:pausing|delaying|cancelling|canceling|cutting|halt(?:ing)?|suspending))\b', re.I,
)
PLAN = re.compile(
    r'\b(?:may|could|might|plans? to|proposes?|proposed|proposal|in talks|considering|'
    r'expected to|seeks? (?:approval|to)|would|aims? to)\b', re.I,
)
RISK = re.compile(
    r'\b(?:export (?:controls?|limits?|restrictions?|ban)|tariffs?|'
    r'(?:halt\w*|paus\w*|suspend\w*|stop\w*|delay\w*|cancel\w*|cut\w*) (?:[\w-]+ ){0,7}'
    r'(?:shipments?|deliveries|production|guidance|orders?|investment|spending|spend|launch|expansion)|'
    r'(?:shipments?|deliveries|production|orders?|investment|spending|guidance) (?:[\w-]+ ){0,4}'
    r'(?:halts?|pauses?|delays?|cut|cuts|slows?|falls?|declines?|slumps?|shrinks?)|'
    r'(?:cuts?|lowers?|reduces?|slashes?|trims?) (?:[\w-]+ ){0,4}(?:forecast|outlook|guidance|capex|jobs)|'
    r'(?:weak|weaker|slowing|falling|softening) demand|demand (?:slows?|weakens?|falls?|softens?)|'
    r'(?:misses|missed) (?:[\w-]+ ){0,3}(?:estimates|expectations|forecast)|layoffs?|job cuts?)\b', re.I,
)
CURRENCIES = re.compile(
    r'([$€£])\s*(\d+(?:,\d{3})*(?:\.\d+)?)(?:\s*(trillions?|billions?|millions?|'
    r'thousands?|tn|bn|mn|[tbmk])\b)?', re.I,
)
CURRENCY_CODES = {'$': 'usd', '€': 'eur', '£': 'gbp'}
MONEY_SCALE = {'t': 10**12, 'b': 10**9, 'm': 10**6, 'k': 10**3}
FUNDING = {'funding', 'round', 'financing', 'raise', 'fundraise', 'valuation'}
FUNDING_NOISE = FUNDING | {
    'back', 'backs', 'backing', 'closes', 'reveals', 'startup', 'investment', 'new',
    'fresh', 'company', 'substantial', 'cool', 'million', 'billion', 'ai',
}
SHIPMENT_PAUSE = {'pause', 'shipment'}
SHIPMENT_NOISE = SHIPMENT_PAUSE | {'ai', 'chip', 'product', 'company', 'device', 'orders'}


EVENTS = (
    ('Earnings & guidance', r'\b(?:earnings|revenue|profit(?:s|ability)?|'
     r'guidance|quarterly results|operating margin|sales forecast)\b', 6,
     'Check the earnings release and guidance. Separate reported results from the company’s outlook.'),
    ('Deals & funding', r'\b(?:funding|fundrais\w*|capital raise|raises? \$|'
     r'financing|acquisition|acquires?|buyout|merger|ipo|files? to go public|to acquire|takeover)\b', 6,
     'Check the initial disclosure for the deal size, financing, closing conditions, and timing.'),
    ('Policy & trade', r'\b(?:export (?:controls?|licenses?|limits?|restrictions?|ban)|approved?|approval|'
     r'ban(?:s|ned)?|tariffs?|regulat\w*|antitrust|subsid(?:y|ies))\b', 5,
     'Find the regulator’s original statement. Check whether this is a proposal or final action, and where it applies.'),
    ('Capacity & costs', r'\b(?:capex|capital spending|spending|investment|invest(?:s|ed|ing)?|capacity|'
     r'factory|factories|production|manufacturing|shipments?|layoffs?|job cuts?)\b', 5,
     'Check the capacity or spending figure, timeline, and whether it is incremental or already planned.'),
    ('Contracts & deployment', r'\b(?:contracts?|partnership|deployment|enterprise rollout|'
     r'commercial rollout|commercial launch|orders?|deliver(?:y|ies)|customer wins?|pricing|subscription)\b', 4,
     'Check whether there is a paying customer and a binding commitment, or only a pilot or announcement.'),
    ('Company strategy', r'\b(?:ceo succession|new ceo|appoints? (?:a |new )?ceo|'
     r'strategic review|closes? (?:its )?business|restructur\w*)\b', 4,
     'Check the issuer’s statement for who made the decision, the timeline, and which operations are affected.'),
)

STOP = set('a an and for of or that the this to has have its it on at in is with reportedly say says'
           ' source sources some several will from exclusive news report reports after into about'.split())
EQUIVALENT = {
    'halts': 'pause', 'halt': 'pause', 'halted': 'pause', 'pauses': 'pause', 'paused': 'pause',
    'suspends': 'pause', 'suspended': 'pause', 'stops': 'pause', 'stopped': 'pause', 'stopping': 'pause',
    'shipments': 'shipment', 'shipping': 'shipment', 'raised': 'raise',
    'raises': 'raise', 'chips': 'chip', 'delays': 'delay', 'delayed': 'delay',
}


@dataclass(frozen=True)
class Watch:
    label: str
    terms: tuple[str, ...]
    search_terms: tuple[str, ...]
    preset: str = ''


def watch_topic(topic):
    if not isinstance(topic, str) or not 1 <= len(topic.strip()) <= 80:
        raise ValueError('Enter a company, ticker, or sector of 1–80 characters.')
    label = ' '.join(topic.split())
    key = normalize(label)
    if preset := PRESET_ALIASES.get(key):
        terms, search = PRESETS[preset]
        return Watch(preset, terms, search, preset)
    # No quotes, URLs, query operators, control characters, or other syntax from the user.
    if not re.fullmatch(r"[\w .$&+'’()\-]+", label) or not any(letter.isalnum() for letter in label):
        raise ValueError('Use a company, ticker, or sector name, not a URL or search expression.')
    label = label.strip()
    for name, *aliases in COMPANY_ALIASES:
        if key.lstrip('$') in {normalize(value) for value in (name, *aliases)}:
            return Watch(name, (name, *aliases), (name, *[alias for alias in aliases if len(alias) > 2]))
    term = label.removeprefix('$')
    return Watch(label, (term,), (term,))


def _search(query):
    params = urlencode({'q': f'{query} when:{DAYS}d', 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
    return read_rss(f'{FEED_URL}?{params}', 'news.google.com')


def _queries(watch):
    scope = '(' + ' OR '.join(f'"{term}"' for term in watch.search_terms) + ')'
    cyber = watch.preset == 'Cybersecurity' or any(normalize(term) in {'cybersecurity', 'cyber security'}
                                                 for term in watch.terms)
    business = SEARCH_CYBER if cyber else SEARCH_BUSINESS
    if watch.label in chip.DISCOVERY:
        business = f'{business} OR {chip.ACTIONS}'
    risks = '"guidance cut" OR "revenue decline" OR "spending cuts" OR layoffs' if cyber else SEARCH_RISKS
    return f'{scope} ({business})', f'{scope} ({risks})'


@lru_cache(maxsize=512)
def _phrase(term):
    # For tickers and standalone “AI”, avoid substring matches in ordinary words.
    term = normalize(term).replace('’', "'")
    return re.compile(r'(?<!\w)' + re.escape(term) + r'(?!\w)')


def _url(value):
    try:
        parts = urlsplit(value)
        if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
                or parts.port not in (None, 443) or re.search(r'[\s\\]', value)):
            return ''
        query = [(name, value) for name, value in parse_qsl(parts.query)
                 if not name.startswith('utm_') and name not in {'at_medium', 'at_campaign', 'oc', 'fbclid'}]
        return urlunsplit((parts.scheme, parts.hostname.casefold(), parts.path.rstrip('/'), urlencode(query), ''))
    except (TypeError, ValueError):
        return ''


def _published(article):
    if not isinstance(article, Headline) or not isinstance(article.published, datetime) or not article.published.tzinfo:
        return None
    return article.published.astimezone(timezone.utc)


def _money(match):
    symbol, number, suffix = match.groups()
    suffix = (suffix or '').lower()
    unit = 'k' if suffix.startswith('thousand') else suffix[:1]
    amount = Decimal(number.replace(',', '')) * MONEY_SCALE.get(unit, 1)
    return CURRENCY_CODES[symbol] + format(amount.normalize(), 'f').replace('.', '_')


def _event_tokens(title):
    clean = CURRENCIES.sub(_money, normalize(title))
    clean = re.sub(r"(?<=\w)['’]s\b", '', clean)
    return tuple(EQUIVALENT.get(word, word) for word in re.findall(r'\b\w+\b', clean) if word not in STOP)


def _report_context(title, event, stage):
    # Close-in-time coverage may describe the same release in very different words.
    # Never merge an unconfirmed story or a proposal with a reported decision.
    if stage not in {'Headline signal', 'Approval reported'}:
        return None
    if event == 'Earnings & guidance' and EARNINGS_PRINT.search(title) and REPORTED_ACTION.search(title):
        quarter = QUARTER.search(title)
        period = ''
        if quarter:
            period = quarter[1] or str(('first', 'second', 'third', 'fourth').index(quarter[2]) + 1)
        kind = 'earnings print'
    elif event == 'Policy & trade' and APPROVAL_ACTION.search(title) and DRIVING.search(title):
        # Market suffixes on a listing symbol are not the event's jurisdiction.
        geography = re.sub(r'\([a-z0-9]+\.(?:us|uk|de|cn)\)', '', title)
        markets = [market for market, pattern in MARKETS.items() if pattern.search(geography)]
        if len(markets) != 1:
            return None
        period, kind = markets[0], 'driving approval'
    else:
        return None

    mentions = [(match.start(), name) for name, *aliases in REPORT_ACTORS for alias in (name, *aliases)
                if (match := _phrase(alias).search(title))]
    if not mentions:
        return None
    _, actor = min(mentions)
    return kind, actor, period


def _same_report(left, right):
    if not left or not right or left[:2] != right[:2]:
        return False
    return left[2] == right[2] or left[0] == 'earnings print' and (not left[2] or not right[2])


def _event(text, *, chips):
    events = EVENTS + chip.EXTRA_EVENTS if chips else EVENTS
    return next((event for event in events if re.search(event[1], text, re.I)), None)


def _chip_context(article, watch, title, matched, category, risk_hint):
    """Never treat the publisher, aggregator or the user's watch as issuer evidence."""
    issuer = watch.label == 'Nvidia'
    product = chip.vendor_product(article.title) if not matched else ''
    matched = bool(matched or product or (not issuer and chip.INFRA.search(title)))
    if matched and (category or risk_hint):
        return category, risk_hint, product, ''
    if not article.summary or urlsplit(article.url).hostname == 'news.google.com':
        return None
    for excerpt in chip.excerpts(article):
        text = normalize(excerpt)
        if (TECHNICAL_CYBER.search(text) or NOISE.search(text) or COMMENTARY.search(text)
                or not chip.summary_relevant(text, issuer)):
            continue
        # Require a qualifying event in the headline or in this very excerpt.
        detail = category or _event(text, chips=True)
        if not detail and not risk_hint:
            continue
        product = chip.vendor_product(excerpt) if not chip.NAME.search(text) and not matched else ''
        return detail, risk_hint, product, excerpt
    return None


def _candidate(article, watch, now, direct):
    title = ' '.join(unescape(article.title).split())
    normalized = normalize(title).replace('’', "'")
    source = ' '.join(unescape(article.source).split())
    url = _url(article.url)
    chips = watch.label in chip.DISCOVERY
    if (not title or not source or not url or NOISE.search(normalized) or TECHNICAL_CYBER.search(normalized)
            or COMMENTARY.search(normalized) or (chips and chip.PROMOTION.search(normalized))):
        return None
    matched = any(_phrase(term).search(normalized) for term in watch.terms)
    category = _event(normalized, chips=chips)
    risk_hint = bool(RISK.search(normalized))
    product = excerpt = ''
    if chips:
        signal = _chip_context(article, watch, normalized, matched, category, risk_hint)
        if not signal:
            return None
        category, risk_hint, product, excerpt = signal
    elif not matched or not (category or risk_hint):
        return None
    denied = bool(DENIAL.search(normalized) or (chips and chip.DENIED.search(normalized)))
    challenge = risk_hint and not denied and not title.endswith('?')
    name, _, weight, check = category or (
        'Demand & operating risks', '', 5, 'Check the company’s release and how much demand or capacity is affected.',
    )
    cyber = watch.preset == 'Cybersecurity' or any(
        _phrase(term).search(normalized) for term in CYBER if len(term) > 3
    )
    if cyber and name == 'Policy & trade' and not re.search(r'\b(?:earnings|guidance|investment|funding|contract)\b',
                                                           normalized):
        return None
    if cyber and not category and not re.search(r'\b(?:demand|guidance|forecasts?|revenue|layoffs?|job cuts?)\b',
                                               normalized):
        return None
    if denied:
        stage = 'Denial or clarification reported'
        check = 'Read the original claim and the response. A denial alone does not verify or resolve the risk.'
    elif UNCERTAIN.search(normalized) or title.endswith('?'):
        stage = 'Unconfirmed headline report'
    elif PLAN.search(normalized) or (chips and chip.PLAN.search(normalized)):
        stage = 'Proposal or plan reported'
    elif chips and chip.REQUEST.search(normalized):
        stage = 'Request or review reported'
    elif chips and chip.LEASE.search(normalized) and chip.SIGNED.search(normalized):
        stage = 'Lease signing reported'
    elif APPROVAL_ACTION.search(normalized):
        stage = 'Approval reported'
    else:
        stage = 'Headline signal'
    if challenge:
        check = 'Check the original source for scope, effective date, and whether the risk has materialized.'
    if denied:
        impact = 'A reported clarification is not evidence the risk occurred.'
    elif challenge:
        impact = 'If confirmed, this may change expectations for demand, costs, or timing.'
    else:
        impact = ''
    evidence = 'Headline only'
    if excerpt:
        evidence = 'Headline + publisher feed excerpt'
    if product:
        evidence += f'; inferred from {product} in a compute context'
    if chips and source == 'NVIDIA Newsroom':
        evidence += '; company announcement'
    if chips and not denied and (product or (excerpt and watch.label == 'Nvidia') or chip.LEASE.search(title)):
        impact = 'Equipment use may be planned. A lease or compute-service deal is not a chipmaker sale.'
    tokens = _event_tokens(title)
    if not tokens:
        return None
    published_at = _published(article)
    age_hours = max(0, (now - published_at).total_seconds() / 3600)
    direct_bonus = .25 if direct else 0
    source_bonus = .2 if normalize(source) in {
        'reuters', 'cnbc', 'bbc news', 'associated press', 'bloomberg', 'financial times', 'the wall street journal'
    } else 0
    score = (weight + 2 * max(0, 1 - age_hours / 96) + .35 * bool(CURRENCIES.search(title))
             + .25 * challenge + direct_bonus + source_bonus - .15 * denied
             - .35 * bool(excerpt) - .25 * bool(product))
    published = published_at.isoformat()
    item = {
        'title': title, 'source': source, 'published': published, 'url': url,
        'channel': RISKS if challenge else BUSINESS,
        'relation': 'Sector signal' if watch.preset else 'Watchlist match',
        'event': name, 'impact': impact, 'verification_url': '', 'event_date': '',
        'challenge': challenge, 'published_precision': 'time',
        'event_id': hashlib.sha256(' '.join(tokens).encode()).hexdigest()[:20],
        'event_stage': stage, 'evidence_status': evidence + '; not independently verified',
        'match_basis': 'summary' if excerpt else 'headline', 'evidence_excerpt': excerpt,
        'vendor_product': product,
        'next_check': check, 'change': 'new', 'also_reported': [],
    }
    amounts = {_money(match) for match in CURRENCIES.finditer(normalized)}
    return score, published_at, tokens, amounts, item, _report_context(normalized, name, stage)


def _dedupe(candidates):
    chosen = []
    for candidate in sorted(candidates, key=lambda row: (row[0], row[1], row[4]['title']), reverse=True):
        _, date, tokens, amounts, item, context = candidate
        match = None
        words = set(tokens)
        for index, earlier in enumerate(chosen):
            _, prior_date, prior_tokens, prior_amounts, prior, prior_context = earlier
            if item['url'] == prior['url']:
                match = prior
                break
            if context and prior_context and context[:2] == prior_context[:2]:
                if abs(date - prior_date) <= timedelta(hours=30) and _same_report(context, prior_context):
                    # A lead with unspecified quarter cannot absorb multiple
                    # distinctly dated results: retain the first known quarter.
                    if context[2] and not prior_context[2]:
                        chosen[index] = (*earlier[:-1], context)
                    match = prior
                    break
                if context[2] and prior_context[2] and context[2] != prior_context[2]:
                    continue
            if (abs(date - prior_date) > FRESH_AGE or item['challenge'] != prior['challenge']
                    or (amounts and prior_amounts and amounts != prior_amounts)):
                continue
            if (item['event_stage'] != prior['event_stage']
                    and {item['event_stage'], prior['event_stage']} &
                    {'Proposal or plan reported', 'Denial or clarification reported', 'Request or review reported'}):
                continue  # Do not bury a plan or denial as corroboration of an executed deal.
            prior_words = set(prior_tokens)
            common = words & prior_words
            same_funding = (
                item['event'] == prior['event'] == 'Deals & funding'
                and len(amounts) == 1 and amounts == prior_amounts
                and bool(words & FUNDING) and bool(prior_words & FUNDING)
                and ('valuation' in words) == ('valuation' in prior_words)
                and len(common - FUNDING_NOISE - amounts) >= 2
            )
            # Only cluster paraphrased shipping pauses when the action and two
            # extra terms (typically company and market) agree.
            same_shipment = (
                item['event'] == prior['event'] == 'Capacity & costs'
                and item['challenge'] and SHIPMENT_PAUSE <= common
                and len(common - SHIPMENT_NOISE) >= 2
            )
            if (tokens == prior_tokens or same_funding or same_shipment or
                    (len(common) >= 5 and SequenceMatcher(None, tokens, prior_tokens, autojunk=False).ratio() >= .86)):
                match = prior
                break
        if match is not None:
            other = {field: item[field] for field in ('source', 'title', 'url', 'published')}
            if (other['url'] != match['url'] and len(match['also_reported']) < 3
                    and not any(row['url'] == other['url'] for row in match['also_reported'])):
                match['also_reported'].append(other)
        else:
            chosen.append(candidate)
    return [row[4] for row in chosen]


def _select(items, now):
    fresh, risks, background = [], [], []
    today = now.date().isoformat()
    for item in items:
        age = now - datetime.fromisoformat(item['published'])
        if age > FRESH_AGE or item.get('shown_on', today) < today:
            background.append({**item, 'section': 'background'})
        elif item['challenge']:
            risks.append({**item, 'section': 'challenge'})
        else:
            fresh.append({**item, 'section': 'fresh'})
    risks = risks[:2]
    fresh = fresh[:MAX_ITEMS - len(risks)]
    return fresh + risks + background[:min(2, MAX_ITEMS - len(fresh) - len(risks))]


def build_global_brief(topic, *, history=None, fetch=None, now=None):
    """Build one English watchlist using public RSS; injected search supports offline tests."""
    watch = watch_topic(topic)
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Brief timestamps must have a time zone.')
    now = now.astimezone(timezone.utc)
    lower, upper = now - timedelta(days=DAYS), now + FUTURE_TOLERANCE
    search = fetch or _search
    diagnostics, connected, unavailable, candidates = [], [], [], []
    seen, today, recent = set(), set(), set()
    chips = watch.label in chip.DISCOVERY
    publishers = PUBLISHERS + chip.PUBLISHERS if chips else PUBLISHERS
    with ThreadPoolExecutor(max_workers=2 + len(publishers) + int(chips)) as pool:
        tasks = [(f'{GOOGLE}: {channel}', GOOGLE, False, pool.submit(search, query))
                 for channel, query in zip((BUSINESS, RISKS), _queries(watch), strict=True)]
        if fetch is None:
            if chips:
                tasks.append((f'{GOOGLE}: Supply & deployment', GOOGLE, False,
                              pool.submit(search, chip.DISCOVERY[watch.label])))
            tasks += [(name, name, True, pool.submit(read_rss, url, domain, publisher))
                      for name, url, domain, publisher in publishers]
        for name, provider, direct, task in tasks:
            try:
                headlines = task.result()
            except (OSError, RuntimeError):
                diagnostics.append({'name': name, 'state': 'failed', 'count': 0, 'latest': None})
                unavailable.append(name)
                continue
            connected.append(provider)
            latest = None
            count = 0
            for article in headlines:
                published = _published(article)
                url = _url(article.url) if published else ''
                if not url or published > upper:
                    continue
                latest = published if latest is None else max(latest, published)
                if published < lower:
                    continue
                count += 1
                seen.add(url)
                if published.date() == now.date():
                    today.add(url)
                if published >= now - timedelta(hours=24):
                    recent.add(url)
                match = _candidate(article, watch, now, direct)
                if match:
                    candidates.append(match)
            state = 'ok' if count else 'stale' if latest else 'empty'
            if state == 'stale':
                unavailable.append(name)
            diagnostics.append({'name': name, 'state': state, 'count': count,
                                'latest': latest.isoformat() if latest else None})

    items = _dedupe(candidates)
    stamp = now.isoformat()
    brief = {
        'market': 'global', 'topic': watch.label, 'fetched_at': stamp, 'days': DAYS,
        'seen': len(seen), 'today': len(today), 'recent': len(recent), 'ranker': 'rules',
        'sources': list(dict.fromkeys(connected)), 'channels': [BUSINESS, RISKS], 'unavailable': unavailable,
        'status': 'unavailable' if not connected else 'partial' if unavailable or not seen else 'live',
        'cached': False, 'cached_at': None, 'refresh_attempt_at': stamp, 'source_health': diagnostics,
        'ranker_note': (chip.NOTE if chips else RULES_NOTE) if seen else 'No usable recent headlines returned. Check the source status.',
    }
    if history is not None:
        result = history.finish(brief, items, now, lambda rows: _select(rows, now))
        if result.get('cached'):
            result['ranker_note'] = CACHE_NOTE
        if result.get('history_note'):
            result['history_note'] = 'Local history could not be saved.'
        return result
    brief['items'] = _select(items, now)
    return brief
