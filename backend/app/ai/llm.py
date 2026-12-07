"""Couche LLM interchangeable.

Un seul contrat : `LLMProvider.complete_json(system, user, mock=None) -> str` (texte JSON brut).
Changer de fournisseur = changer LLM_PROVIDER dans le .env, sans toucher au reste du code.

- mock      : aucune clé requise ; renvoie la réponse simulée fournie par l'appelant (`mock`)
- openai    : API Chat Completions, mode JSON
- gemini    : API Google Generative Language, sortie application/json
- anthropic : API Messages
Les appels utilisent httpx directement : aucune dépendance SDK spécifique.
"""
import time
from abc import ABC, abstractmethod
from collections.abc import Callable

import httpx

from app.config import Settings, get_settings

MockFn = Callable[[], str]


class LLMError(Exception):
    """Erreur côté fournisseur (clé invalide, quota, réseau…)."""


class LLMProvider(ABC):
    name: str = "base"
    default_model: str = ""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = settings.llm_model or self.default_model

    @property
    def is_mock(self) -> bool:
        return False

    @abstractmethod
    def complete_json(self, system: str, user: str, mock: MockFn | None = None,
                      temperature: float | None = None) -> str: ...

    def complete_json_vision(self, system: str, user: str, image: bytes, mime: str,
                             mock: MockFn | None = None) -> str:
        """Même contrat que complete_json, avec une image jointe (analyse de photo produit)."""
        raise LLMError(f"Le fournisseur {self.name} ne prend pas en charge les images")

    def _temperature(self, temperature: float | None) -> float:
        return self.settings.llm_temperature if temperature is None else temperature

    def _post(self, url: str, headers: dict, payload: dict) -> dict:
        """POST avec 2 nouvelles tentatives sur erreurs temporaires (429, 5xx, réseau)."""
        last_error = ""
        for attempt in range(3):
            try:
                resp = httpx.post(url, headers=headers, json=payload, timeout=self.settings.llm_timeout_seconds)
            except httpx.HTTPError as exc:
                last_error = f"{self.name} injoignable : {exc}"
            else:
                if resp.status_code < 400:
                    return resp.json()
                last_error = f"{self.name} a répondu {resp.status_code} : {resp.text[:300]}"
                if resp.status_code not in (429, 500, 502, 503, 504):
                    break
            time.sleep(1.5 * (attempt + 1))
        raise LLMError(last_error)


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o-mini"

    def complete_json(self, system, user, mock=None, temperature=None):
        if not self.settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY manquante dans le fichier .env")
        data = self._post(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {self.settings.openai_api_key}"},
            {
                "model": self.model,
                "temperature": self._temperature(temperature),
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        return data["choices"][0]["message"]["content"]

    def complete_json_vision(self, system, user, image, mime, mock=None):
        if not self.settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY manquante dans le fichier .env")
        data = self._post(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {self.settings.openai_api_key}"},
            {
                "model": self.model,
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": [
                        {"type": "text", "text": user},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{_b64(image)}"}},
                    ]},
                ],
            },
        )
        return data["choices"][0]["message"]["content"]


def _b64(data: bytes) -> str:
    import base64

    return base64.b64encode(data).decode("ascii")


class GeminiProvider(LLMProvider):
    name = "gemini"
    default_model = "gemini-3.5-flash-lite"

    def complete_json(self, system, user, mock=None, temperature=None):
        if not self.settings.gemini_api_key:
            raise LLMError("GEMINI_API_KEY manquante dans le fichier .env")
        data = self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.settings.gemini_api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "temperature": self._temperature(temperature),
                    "responseMimeType": "application/json",
                },
            },
        )
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Réponse Gemini inattendue : {str(data)[:300]}") from exc

    def complete_json_vision(self, system, user, image, mime, mock=None):
        if not self.settings.gemini_api_key:
            raise LLMError("GEMINI_API_KEY manquante dans le fichier .env")
        data = self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.settings.gemini_api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [
                    {"inlineData": {"mimeType": mime, "data": _b64(image)}},
                    {"text": user},
                ]}],
                "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
            },
        )
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Réponse Gemini inattendue : {str(data)[:300]}") from exc


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    default_model = "claude-haiku-5-5"

    def complete_json(self, system, user, mock=None, temperature=None):
        if not self.settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY manquante dans le fichier .env")
        data = self._post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": 8192,
                "temperature": min(self._temperature(temperature), 1.0),
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        return "".join(block.get("text", "") for block in data.get("content", []))

    def complete_json_vision(self, system, user, image, mime, mock=None):
        if not self.settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY manquante dans le fichier .env")
        data = self._post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": 2048,
                "temperature": 0.3,
                "system": system,
                "messages": [{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": mime, "data": _b64(image)}},
                    {"type": "text", "text": user},
                ]}],
            },
        )
        return "".join(block.get("text", "") for block in data.get("content", []))


class MockProvider(LLMProvider):
    """Fournisseur hors ligne : développement de l'interface et tests sans clé API."""

    name = "mock"
    default_model = "mock-v1"

    @property
    def is_mock(self) -> bool:
        return True

    def complete_json(self, system, user, mock=None, temperature=None):
        if mock is None:
            raise LLMError("Le fournisseur mock n'a pas de réponse simulée pour cette tâche")
        return mock()

    def complete_json_vision(self, system, user, image, mime, mock=None):
        return self.complete_json(system, user, mock)


PROVIDERS: dict[str, type[LLMProvider]] = {
    "mock": MockProvider,
    "openai": OpenAIProvider,
    "gemini": GeminiProvider,
    "anthropic": AnthropicProvider,
}


def get_provider(settings: Settings | None = None) -> LLMProvider:
    settings = settings or get_settings()
    cls = PROVIDERS.get(settings.llm_provider.lower())
    if cls is None:
        raise LLMError(f"Fournisseur LLM inconnu : {settings.llm_provider} ({', '.join(PROVIDERS)})")
    return cls(settings)
