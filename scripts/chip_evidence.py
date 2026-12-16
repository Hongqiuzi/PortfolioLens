"""Bounded evidence for the two English semiconductor watches; never fetch article URLs."""
import re

from scripts.briefing import feed_summary
from scripts.dataset import normalize

PUBLISHERS = (
    ('Data Center Knowledge', 'https://www.datacenterknowledge.com/rss.xml',
     'datacenterknowledge.com', 'Data Center Knowledge'),
    ('NVIDIA Newsroom', 'https://nvidianews.nvidia.com/releases.xml', 'nvidia.com', 'NVIDIA Newsroom'),
)
DISCOVERY = {
    'AI chips': '("AI data center" OR "AI data centre" OR "GPU compute" OR "AI infrastructure") '
                '(lease OR agreements OR contract OR deployment OR capacity OR financing)',
    'Nvidia': '("Nvidia" OR "NVDA" OR "Blackwell" OR "Rubin" OR "GB200" OR "GB300") '
              '("lease" OR "compute agreement" OR "deployment" OR "purchase guarantee" OR '
              '"capacity agreement" OR "credit guarantee")',
}
ACTIONS = 'lease OR agreement OR credit OR supply OR legislation OR deployment'
NOTE = ('Rules use headlines and, when needed, short publisher-feed excerpts. '
        'A supplier link is not proof of a sale or a forecast of returns.')

# Activity must concern a real company or infrastructure milestone. Avoid turning
# any occurrence of "AI", any generic data center or any GPU into an Nvidia match.
INFRA = re.compile(r'\b(?:ai|gpu|accelerated computing)[ -](?:data[ -]?cent(?:er|re)s?|'
                   r'compute|infrastructure|accelerators?|clusters?|server farms?)\b', re.I)
PRODUCT = re.compile(r'\b(?:GB[23]00|B[23]00|H[12]00|A100|Blackwell|Vera Rubin)\b', re.I)
HARDWARE = re.compile(r'\b(?:GPU[s]?|AI chips?|accelerators?|AI compute|AI servers?|GPU clusters?|'
                      r'data[ -]?cent(?:er|re)s?|AI infrastructure|NVL\d+)\b', re.I)
NAME = re.compile(r'\b(?:NVIDIA|NVDA)\b', re.I)
# A supplier named only in a summary must be linked to hardware, capacity,
# deployment or a transaction, not a competitor comparison or story footer.
NEXUS = re.compile(r'\b(?:NVIDIA|NVDA)(?:[’\']s)?(?:[ -][\w-]+){0,3}[ -](?:GPUs?|chips?|accelerators?|'
                   r'hardware|servers?|systems?|platforms?|products?|supplies|supplied|deploys?|'
                   r'signs?|ships?|partners?|agrees?|orders?|contracts?|invests?)\b|'
                   r'\b(?:supplied by|powered by|agreements? with|orders? from|purchases? from|'
                   r'partners? with|signed with|ships? to) (?:Nvidia|NVDA)\b', re.I)
UNRELATED = re.compile(
    r'\b(?:separately|unrelated|previously|earlier (?:this|last)|in (?:a |an )?(?:different|other)|'
    r'last (?:year|quarter)|historically|in contrast|competitors?|rivals?|instead of|rather than|'
    r'unlike|not|without|no|none|never|won.t|isn.t|weren.t|hasn.t|haven.t|didn.t|doesn.t|'
    r'unconfirmed|unknown|unidentified|exclud\w*|competes?|competition|competing|compared with|'
    r'company profile|conference demo|benchmark comparison|subscribe|newsletter|roundup)\b|^about\b', re.I,
)
PROMOTION = re.compile(
    r'\b(?:buyers?[’\']? guide|guide to|top picks?|webinars?|giveaway|ask the experts|rumor roundup|'
    r'join us|stocks? to (?:buy|sell)|sell ratings?|buy ratings?|stock forecast|analyst ratings?|'
    r'price predictions?|price targets?|market report|sponsored|stock watch|buy the dip|'
    r'futures? (?:volume|contracts?|trading)|options? (?:volume|trading|flow)|'
    r'(?:before|ahead of|awaits?) (?:\w+ ){0,3}earnings|(?:stock|share) holdings?|'
    r'blasts?|slams?|criticizes?|condemns?|stock to buy|'
    r'what (?:you|investors) (?:should|need to) know)\b', re.I,
)
LEASE = re.compile(r'\bleas(?:e|es|ed|ing)\b', re.I)
SIGNED = re.compile(r'\b(?:signs?|signed|executes?|executed|secures?|secured|enters? into|'
                    r'entered into|closes?|closed|awards?|awarded)\b', re.I)
PLAN = re.compile(r'\b(?:plans?|planned|planning|intends?|intent|non[- ]binding|memorandum of understanding|'
                  r'mou|proposal|proposed|under consideration|explor(?:e|es|ing)|anticipated)\b', re.I)
REQUEST = re.compile(r'\b(?:calls? on|urges?|probes?|investigat\w*|requests?|'
                     r'seeks? (?:an? )?(?:explanation|clarification)|introduc\w* (?:a |new )?(?:bill|legislation))\b', re.I)
DENIED = re.compile(r"\b(?:denied|denying|rules? out|unsigned|(?:not|hasn't|haven't|isn't) (?:yet |been )*signed|"
                    r"no (?:binding |signed )?(?:agreement|deal|orders?)|"
                    r"(?:did not|didn't|does not|doesn't|won't) (?:use|buy|sign|order|deploy|deliver))\b", re.I)

# Match business stages, not generic positive or negative language. These additions
# run only for the sector and issuer watches, and only after the noise screen.
EXTRA_EVENTS = (
    ('Earnings & guidance',
     r'\bsales (?:rose|rise|jump\w*|grew|grow\w*|surge\w*|declin\w*|fell|drop\w*)\b.{0,25}\d+(?:\.\d+)?%',
     6, 'Check the period and product mix against the original reported sales.'),
    ('Pricing & demand',
     r'\b(?:cuts?|lowers?|raises?|reduces?|increases?) (?:its )?(?:GPU|chip|accelerator) prices?\b', 5,
     'Verify the affected product and effective date. A hardware price is not a share price.'),
    ('Contracts & deployment',
     r'\b(?:leas(?:e|es|ed|ing)|(?:compute|capacity|service|purchase|supply|hosting|'
     r'data[ -]?cent(?:er|re)|licensing|distribution|procurement) agreements?|'
     r'(?:signs?|signed|enters? into|secured|wins?|awards?|awarded|announces?)'
     r'.{0,65}\b(?:agreements?|contracts?|deals?)|backlog|deployed|deploys?|rolls? out)\b', 5,
     'Check the counterparty and what is binding. Capacity or service fees are not chipmaker sales.'),
    ('Credit & financing',
     r'\b(?:credit[- ](?:guarantees?|facilit(?:y|ies)|support|lines?)|'
     r'(?:purchase|payment|financing|loan)[- ](?:credit|guarantees?)|letters? of credit)\b', 5,
     'Check approval, term and scope. A credit limit or guarantee is not a purchase or an order cut.'),
    ('Capacity & costs',
     r'\b(?:expands?|expansion|opens?|opens? up|adds?|doubles?|ramps? up|breaks? ground|'
     r'starts? (?:building|construction)|goes live|begins? operating|builds? out)'
     r'.{0,75}\b(?:AI (?:infrastructure|compute)|data[ -]?cent(?:er|re)s?|GPU clusters?|'
     r'accelerators?|fab[s]?|foundr(?:y|ies)|assembly|packaging|supply)\b', 5,
     'Verify the scale and operating date; distinguish planned capacity from production.'),
    ('Policy & trade',
     r'\b(?:legislation|export rules?|export restrictions?|trade restrictions?|'
     r'(?:diversion|smuggling) of (?:\w+ ){0,4}(?:chips?|GPUs?|semiconductors?)|'
     r'(?:chips?|GPUs?|semiconductors?) (?:smuggling|diversion)|sanctions?)\b', 5,
     'Check the official text and date. A request, hearing or proposal is not a final decision.'),
)


def vendor_product(text):
    """Interpret high-specificity vendor SKUs only near an accelerator cue."""
    for model in PRODUCT.finditer(text):
        if HARDWARE.search(text[max(0, model.start() - 55):model.end() + 55]):
            return model.group()
    return ''


def excerpts(article):
    """Return small, inspectable pieces of a publisher description, never page content."""
    summary = feed_summary(article.summary, article.title)
    for sentence in re.split(r'(?<=[.!?;])\s+', summary):
        if UNRELATED.search(sentence) or PROMOTION.search(sentence) or len(sentence.split()) < 4:
            continue
        words = list(re.finditer(r'\S+', sentence))
        # Work only on the text we can actually show. Do not join a supplier
        # from one sentence with an unrelated milestone in another.
        anchor = NAME.search(sentence) or PRODUCT.search(sentence) or HARDWARE.search(sentence)
        if not anchor:
            continue
        i = next(j for j, word in enumerate(words) if word.end() > anchor.start())
        start = max(0, min(i - 7, len(words) - 20))
        window = words[start:start + 20]
        while window and window[-1].end() - window[0].start() > 190:
            if i - start > len(window) // 2:
                window.pop(0)
                start += 1
            else:
                window.pop()
        if window:
            excerpt = sentence[window[0].start():window[-1].end()]
            if normalize(excerpt) not in normalize(article.title):
                yield excerpt


def summary_relevant(text, issuer):
    if issuer:
        return bool(NEXUS.search(text) or vendor_product(text))
    return bool(INFRA.search(text) or
                re.search(r'\b(?:GPUs?|AI chips?|semiconductors?|chipmakers?|'
                          r'foundries|foundry|HBM|memory chips?)\b', text, re.I))
