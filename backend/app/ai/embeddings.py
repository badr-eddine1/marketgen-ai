"""Embeddings pour le RAG de marque (IA-3).

- local  : vecteurs « hachés » de n-grammes de caractères (1 024 dimensions). Aucune clé, aucun
           modèle à télécharger, et fonctionne pour toutes les écritures (latin, arabe, arabizi).
           Capture la proximité lexicale, pas la sémantique profonde.
- openai : text-embedding-3-small (sémantique, multilingue)
- gemini : gemini-embedding-001 (sémantique, multilingue)

Chaque vecteur est stocké avec le nom du modèle qui l'a produit : on ne compare jamais des vecteurs
issus de modèles différents (voir `reindex` dans rag.py).
"""
import re
import unicodedata
import zlib
from abc import ABC, abstractmethod

import httpx
import numpy as np

from app.ai.llm import LLMError
from app.config import Settings, get_settings

LOCAL_DIM = 1024
_WORD = re.compile(r"[\w']+", re.UNICODE)
# Diacritiques arabes (harakat) et tatweel : ignorés pour rapprocher les variantes d'écriture
_ARABIC_MARKS = re.compile(r"[ً-ٰٟـ]")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = _ARABIC_MARKS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _l2(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


class Embedder(ABC):
    name: str

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Renvoie une matrice (n, d) de vecteurs normalisés."""


class LocalEmbedder(Embedder):
    name = f"local-hash-{LOCAL_DIM}"

    def _vector(self, text: str) -> np.ndarray:
        vec = np.zeros(LOCAL_DIM, dtype=np.float32)
        words = _WORD.findall(normalize(text))
        for word in words:
            features = [f"w:{word}"]
            padded = f"<{word}>"
            features += [padded[i : i + n] for n in (3, 4) for i in range(len(padded) - n + 1)]
            for feat in features:
                h = zlib.crc32(feat.encode("utf-8"))
                vec[h % LOCAL_DIM] += 1.0 if (h >> 31) & 1 else -1.0
        # Atténue l'effet des n-grammes très fréquents
        return np.sign(vec) * np.log1p(np.abs(vec))

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, LOCAL_DIM), dtype=np.float32)
        return _l2(np.stack([self._vector(t) for t in texts]))


class OpenAIEmbedder(Embedder):
    name = "openai-text-embedding-3-small"

    def __init__(self, settings: Settings):
        if not settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY manquante pour EMBEDDING_PROVIDER=openai")
        self.key = settings.openai_api_key

    def embed(self, texts):
        out: list[list[float]] = []
        for i in range(0, len(texts), 96):
            resp = httpx.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self.key}"},
                json={"model": "text-embedding-3-small", "input": texts[i : i + 96]},
                timeout=60,
            )
            if resp.status_code >= 400:
                raise LLMError(f"Embeddings OpenAI : {resp.status_code} {resp.text[:200]}")
            out += [d["embedding"] for d in resp.json()["data"]]
        return _l2(np.array(out, dtype=np.float32))


class GeminiEmbedder(Embedder):
    name = "gemini-embedding-001"

    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise LLMError("GEMINI_API_KEY manquante pour EMBEDDING_PROVIDER=gemini")
        self.key = settings.gemini_api_key

    def embed(self, texts):
        out: list[list[float]] = []
        model = "models/gemini-embedding-001"
        for i in range(0, len(texts), 90):
            resp = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/{model}:batchEmbedContents",
                headers={"x-goog-api-key": self.key},
                json={"requests": [
                    {"model": model, "content": {"parts": [{"text": t}]}, "outputDimensionality": 768}
                    for t in texts[i : i + 90]
                ]},
                timeout=60,
            )
            if resp.status_code >= 400:
                raise LLMError(f"Embeddings Gemini : {resp.status_code} {resp.text[:200]}")
            out += [e["values"] for e in resp.json()["embeddings"]]
        return _l2(np.array(out, dtype=np.float32))


def get_embedder(settings: Settings | None = None) -> Embedder:
    settings = settings or get_settings()
    kind = settings.embedding_provider.lower()
    if kind == "openai":
        return OpenAIEmbedder(settings)
    if kind == "gemini":
        return GeminiEmbedder(settings)
    return LocalEmbedder()
