"""Rank Chinese headlines by semantic similarity to investment-relevant events."""
from threading import Lock

MODEL = 'BAAI/bge-small-zh-v1.5'
REVISION = '7999e1d3359715c523056ef9478215996d62a620'

SIGNALS = (
    '公司披露业绩预告、收入利润变化、实际订单交付或上调资本开支和收入指引',
    '人工智能行业出现重大采购中标、设备投产、商业合同或获得付费客户',
    '国内监管发布生效政策、出口许可限制、补贴预算或行业准入标准',
    '订单取消、交付延期、盈利指引下调、需求放缓或削减资本开支对经营预期有影响',
    '上市公司重大融资、并购交易、拆分上市或撤回上市申请',
    'AI芯片与算力供应发生变化，模型实现商用部署、降本或商业化',
)
BACKGROUND = (
    '股价盘中上涨下跌、主力资金流入、机构荐股和交易行情复述',
    '产品推广、概念营销、展会倒计时、访谈观点或参数测评',
    '没有订单、投资、监管变化或商业落地的泛科技新闻和历史旧闻盘点',
)


class MarketRanker:
    def __init__(self):
        self.lock = Lock()
        self.encoder = None

    def _encode(self, texts, tokenizer, model, torch):
        vectors = []
        with torch.inference_mode():
            for offset in range(0, len(texts), 24):
                inputs = tokenizer(texts[offset:offset + 24], padding=True, truncation=True,
                                   max_length=128, return_tensors='pt')
                states = model(**inputs).last_hidden_state[:, 0]
                vectors.append(torch.nn.functional.normalize(states, dim=1))
        return torch.cat(vectors)

    def margins(self, titles):
        import torch
        from transformers import AutoModel, AutoTokenizer

        with self.lock:
            if self.encoder is None:
                torch.set_num_threads(4)
                tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
                model = AutoModel.from_pretrained(MODEL, revision=REVISION, use_safetensors=True).eval()
                prototypes = self._encode(list(SIGNALS + BACKGROUND), tokenizer, model, torch)
                self.encoder = tokenizer, model, prototypes
            tokenizer, model, prototypes = self.encoder
            similarity = self._encode(titles, tokenizer, model, torch) @ prototypes.T
            positives = similarity[:, :len(SIGNALS)].amax(dim=1)
            negatives = similarity[:, len(SIGNALS):].amax(dim=1)
            return (positives - negatives).tolist()
