"""Couche LLM interchangeable.

Un seul contrat : `LLMProvider.complete_json(system, user) -> str` (texte JSON brut).
Changer de fournisseur = changer LLM_PROVIDER dans le .env, sans toucher au reste du code.

- mock      : aucune clé requise, renvoie du contenu plausible (développement et tests)
- openai    : API Chat Completions, mode JSON
- gemini    : API Google Generative Language, sortie application/json
- anthropic : API Messages
Les appels utilisent httpx directement : aucune dépendance SDK spécifique.
"""
import json
import random
from abc import ABC, abstractmethod

import httpx

from app.ai.platforms import PLATFORMS
from app.ai.prompts import GenerationContext
from app.config import Settings, get_settings


class LLMError(Exception):
    """Erreur côté fournisseur (clé invalide, quota, réseau…)."""


class LLMProvider(ABC):
    name: str = "base"
    default_model: str = ""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = settings.llm_model or self.default_model

    @abstractmethod
    def complete_json(self, system: str, user: str, ctx: GenerationContext | None = None) -> str: ...

    def _post(self, url: str, headers: dict, payload: dict) -> dict:
        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=self.settings.llm_timeout_seconds)
        except httpx.HTTPError as exc:
            raise LLMError(f"{self.name} injoignable : {exc}") from exc
        if resp.status_code >= 400:
            raise LLMError(f"{self.name} a répondu {resp.status_code} : {resp.text[:300]}")
        return resp.json()


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o-mini"

    def complete_json(self, system, user, ctx=None):
        if not self.settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY manquante dans le fichier .env")
        data = self._post(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {self.settings.openai_api_key}"},
            {
                "model": self.model,
                "temperature": self.settings.llm_temperature,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        return data["choices"][0]["message"]["content"]


class GeminiProvider(LLMProvider):
    name = "gemini"
    default_model = "gemini-2.5-flash"

    def complete_json(self, system, user, ctx=None):
        if not self.settings.gemini_api_key:
            raise LLMError("GEMINI_API_KEY manquante dans le fichier .env")
        data = self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self.settings.gemini_api_key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "temperature": self.settings.llm_temperature,
                    "responseMimeType": "application/json",
                },
            },
        )
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Réponse Gemini inattendue : {str(data)[:300]}") from exc


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    default_model = "claude-haiku-5-5"

    def complete_json(self, system, user, ctx=None):
        if not self.settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY manquante dans le fichier .env")
        data = self._post(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": self.settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": 4096,
                "temperature": min(self.settings.llm_temperature, 1.0),
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        return "".join(block.get("text", "") for block in data.get("content", []))


class MockProvider(LLMProvider):
    """Générateur local sans IA : permet de développer l'interface sans clé API."""

    name = "mock"
    default_model = "mock-v1"

    HOOKS = {
        "fr": ["✨ Et si {p} changeait votre quotidien ?", "🔥 Nouveau chez {b} : {p} !",
               "Vous l'attendiez… {p} est enfin là 👀", "💡 Le secret de nos clients ? {p}."],
        "en": ["✨ What if {p} changed your day?", "🔥 New at {b}: {p}!",
               "You've been waiting… {p} is here 👀", "💡 Our customers' secret? {p}."],
        "ar": ["✨ اكتشفوا {p} من {b}", "🔥 جديد {b}: {p}!", "💡 سر عملائنا؟ {p}.", "👀 وصل أخيرا {p}"],
        "darija": ["✨ شفتو {p} الجديد ديال {b}؟", "🔥 جديد {b}: {p}!", "👀 وصل {p} أخيرا!", "💡 السر ديالنا؟ {p}"],
        "darija_latin": ["✨ Chefto {p} jdid dyal {b}?", "🔥 Jdid {b}: {p}!", "👀 Wsel {p} akhiran!",
                         "💡 Sser dyalna? {p}"],
    }
    BODIES = {
        "fr": "Chez {b}, on a pensé {p} pour vous simplifier la vie. {f}Qualité, confiance et "
              "proximité : c'est notre promesse depuis le premier jour.",
        "en": "At {b}, we designed {p} to make your life easier. {f}Quality, trust and care: "
              "that's our promise since day one.",
        "ar": "في {b}، صممنا {p} لتسهيل حياتكم. {f}الجودة والثقة والقرب: هذا وعدنا منذ اليوم الأول.",
        "darija": "ف {b}، وجدنا ليكم {p} باش نسهلو عليكم الحياة. {f}الجودة والثقة: هادا هو الوعد ديالنا.",
        "darija_latin": "F {b}, wjjedna likom {p} bach nshlo 3likom l7ayat. {f}Jawda w tiqa: hada "
                        "howa lwa3d dyalna.",
    }
    CTAS = {
        "fr": ["Commandez dès maintenant 👉 lien en bio", "Écrivez-nous en DM pour en savoir plus 💬",
               "Dites-nous en commentaire ce que vous en pensez 👇"],
        "en": ["Order now 👉 link in bio", "DM us to learn more 💬", "Tell us what you think below 👇"],
        "ar": ["اطلبوا الآن 👈 الرابط في البايو", "راسلونا للمزيد 💬", "شاركونا رأيكم في التعليقات 👇"],
        "darija": ["طلبو دابا 👈 اللينك فالبايو", "صيفطو لينا ميساج 💬", "قولو لينا رأيكم فالكومونتير 👇"],
        "darija_latin": ["Tlbo daba 👉 lien f bio", "Sifto lina message 💬", "Goulou lina ra2ykom f commentaire 👇"],
    }

    def complete_json(self, system, user, ctx=None):
        if ctx is None:
            raise LLMError("Le fournisseur mock a besoin du contexte de génération")
        lang = ctx.language if ctx.language in self.HOOKS else "fr"
        rules = PLATFORMS[ctx.platform]
        brand = ctx.brand_name
        product = (ctx.product or {}).get("name") or brand
        feats = (ctx.product or {}).get("features") or []
        feat_txt = (", ".join(feats[:3]) + ". ") if feats else ""
        base_tags = ["#" + brand.replace(" ", ""), "#Maroc", "#Morocco", "#" + (ctx.sector or "Shopping").replace(" ", ""),
                     "#MadeInMorocco", "#Nouveaute", "#Promo", "#ShopLocal", "#Qualite", "#Marrakech",
                     "#Casablanca", "#Tendance", "#Lifestyle", "#Inspiration", "#Business"]
        rng = random.Random(f"{brand}{product}{ctx.platform}{ctx.content_type}{ctx.instructions}")
        variants = []
        for i in range(ctx.variants):
            hook = self.HOOKS[lang][i % len(self.HOOKS[lang])].format(p=product, b=brand)
            body = self.BODIES[lang].format(p=product, b=brand, f=feat_txt)
            cta = self.CTAS[lang][i % len(self.CTAS[lang])]
            if ctx.content_type == "slogan":
                text = f"{product}, {['la qualité qui vous ressemble', 'le choix évident', 'simplement mieux'][i % 3]}."
            elif ctx.content_type == "legende":
                text = hook
            else:
                text = f"{hook}\n\n{body}"
                if ctx.platform == "linkedin":
                    text += "\n\nNous sommes fiers d'accompagner nos clients avec exigence et transparence."
            n_tags = rng.randint(*rules.hashtags) if rules.hashtags[1] else 0
            scenes = []
            if ctx.content_type == "script":
                scenes = [
                    {"duration_s": 3, "visual": f"Gros plan sur {product}", "voiceover": hook},
                    {"duration_s": 8, "visual": "Démonstration en situation réelle", "voiceover": body[:120]},
                    {"duration_s": 4, "visual": f"Logo {brand} + texte à l'écran", "voiceover": cta},
                ]
            variants.append({
                "hook": hook,
                "text": text,
                "cta": cta,
                "hashtags": rng.sample(base_tags, k=min(n_tags, len(base_tags))),
                "image_prompt": f"Professional product photo of {product}, warm natural light, "
                                f"moroccan lifestyle setting, {rules.image_ratio} format",
                "scenes": scenes,
            })
        return json.dumps({"variants": variants}, ensure_ascii=False)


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
