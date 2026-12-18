"""Couche LLM interchangeable.

Un seul contrat : `LLMProvider.complete_json(system, user, mock=None) -> str` (texte JSON brut).
Changer de fournisseur = changer LLM_PROVIDER dans le .env, sans toucher au reste du code.

- mock      : aucune clé requise ; renvoie la réponse simulée fournie par l'appelant (`mock`)
- openai    : API Chat Completions, mode JSON
- gemini    : API Google Generative Language, sortie application/json
- anthropic : API Messages
Les appels utilisent httpx directement : aucune dépendance SDK spécifique.
"""
import re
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
        """POST avec nouvelles tentatives sur erreurs temporaires (429, 5xx, réseau).

        Sur un 429 (quota par minute dépassé), on attend le délai indiqué par le fournisseur
        (en-tête Retry-After ou champ « retryDelay » de Gemini), plafonné à 60 s.
        """
        last_error = ""
        for attempt in range(4):
            wait = 2.0 * (attempt + 1)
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
                if resp.status_code == 429:
                    wait = max(wait, _retry_delay(resp))
                elif resp.status_code == 503:  # modèle surchargé : laisser le pic passer
                    wait = 8.0 * (attempt + 1)
            if attempt < 3:
                time.sleep(min(wait, 60.0))
        raise LLMError(last_error)


def _retry_delay(resp: httpx.Response) -> float:
    """Délai d'attente conseillé par le fournisseur après un 429, sinon 20 s."""
    header = resp.headers.get("retry-after", "")
    if header.replace(".", "", 1).isdigit():
        return float(header)
    match = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', resp.text)
    return float(match.group(1)) if match else 20.0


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


def get_provider(settings: Settings | None = None, *, name: str | None = None,
                 model: str | None = None) -> LLMProvider:
    """Fournisseur configuré, ou un autre fournisseur / modèle (juges indépendants)."""
    settings = settings or get_settings()
    key = (name or settings.llm_provider).lower()
    cls = PROVIDERS.get(key)
    if cls is None:
        raise LLMError(f"Fournisseur LLM inconnu : {key} ({', '.join(PROVIDERS)})")
    provider = cls(settings)
    if name and key != settings.llm_provider.lower():
        provider.model = cls.default_model  # LLM_MODEL concerne le fournisseur principal
    if model:
        provider.model = model
    return provider


def get_judge_providers(settings: Settings | None = None) -> list[LLMProvider]:
    """Juges configurés par JUDGE_MODELS ; à défaut, le modèle de génération lui-même."""
    settings = settings or get_settings()
    providers = []
    for entry in (e.strip() for e in settings.judge_models.split(",")):
        if not entry:
            continue
        name, _, model = entry.rpartition(":") if ":" in entry else ("", "", entry)
        providers.append(get_provider(settings, name=name or None, model=model))
    return providers or [get_provider(settings)]


def describe(provider: LLMProvider) -> str:
    return f"{provider.name}:{provider.model}"