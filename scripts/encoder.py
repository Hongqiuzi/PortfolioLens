"""A shared MiniLM encoder with attention-mask mean pooling."""
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import load_file, save_file
from torch.nn.functional import normalize
from transformers import AutoModel, AutoTokenizer

MODEL_NAME = 'sentence-transformers/all-MiniLM-L6-v2'
MODEL_REVISION = '1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
MAX_LENGTH = 128
TUNED_LAYERS = 2


class Encoder:
    def __init__(self, model=None, device='cpu'):
        source = model or MODEL_NAME
        options = {} if model else {'revision': MODEL_REVISION}
        self.device = torch.device(device)
        self.tokenizer = AutoTokenizer.from_pretrained(source, **options)
        self.model = AutoModel.from_pretrained(source, **options).to(self.device)
        self.model.eval()

    def __call__(self, values):
        batch = self.tokenizer(values, padding=True, truncation=True, max_length=MAX_LENGTH,
                               return_tensors='pt').to(self.device)
        states = self.model(**batch).last_hidden_state
        mask = batch['attention_mask'].unsqueeze(-1).to(states.dtype)
        return normalize((states * mask).sum(1) / mask.sum(1).clamp_min(1), dim=-1)

    def embeddings(self, values, batch_size=32):
        with torch.inference_mode():
            return np.concatenate([
                self(values[start:start + batch_size]).cpu().numpy()
                for start in range(0, len(values), batch_size)
            ])

    def enable_fine_tuning(self):
        self.model.requires_grad_(False)
        for layer in self.model.encoder.layer[-TUNED_LAYERS:]:
            layer.requires_grad_(True)

    def save_fine_tuning(self, path):
        state = {name: weight.detach().contiguous().cpu()
                 for name, weight in self.model.named_parameters() if weight.requires_grad}
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix('.tmp')
        save_file(state, temporary)
        temporary.replace(path)

    def load_fine_tuning(self, path):
        state = load_file(path)
        self.enable_fine_tuning()
        expected = {name for name, weight in self.model.named_parameters() if weight.requires_grad}
        if state.keys() != expected:
            raise ValueError('Checkpoint does not contain the expected fine-tuned MiniLM layers.')
        self.model.load_state_dict(state, strict=False)
        self.model.eval()
