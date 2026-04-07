import torch
import numpy as np
from transformers import AutoTokenizer, AutoModel
from sklearn.metrics.pairwise import cosine_similarity

MODEL_NAME = 'microsoft/codebert-base'

class CodeBERTEmbedder:
    def __init__(self):
        print('Loading CodeBERT — first run downloads ~500 MB...')
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        self.model     = AutoModel.from_pretrained(MODEL_NAME)
        self.model.eval()
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        self.model.to(self.device)
        print(f'CodeBERT ready on {self.device}')

    def embed(self, text: str) -> np.ndarray:
        inputs = self.tokenizer(
            text, return_tensors='pt',
            max_length=512, truncation=True, padding=True
        ).to(self.device)
        with torch.no_grad():
            out = self.model(**inputs)
        return out.last_hidden_state[:, 0, :].squeeze().cpu().numpy()

    def similarity(self, text_a: str, text_b: str) -> float:
        va = self.embed(text_a).reshape(1, -1)
        vb = self.embed(text_b).reshape(1, -1)
        return float(cosine_similarity(va, vb)[0][0])
