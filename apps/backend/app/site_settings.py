"""Site-wide switches the admin controls from the admin dashboard.

Stored under ``site`` in ``data/config.json`` (the one non-secret config file).
API keys and endpoints never live here; they stay in .env.
"""

import copy
from typing import Any, Literal

from app.config import load_config_file, save_config_file, settings
from app.config_cache import invalidate_config_cache, load_config

AiProvider = Literal["gemini", "groq", "omniroute", "freellmapi"]

FEATURES: dict[str, dict[str, Any]] = {
    "signup": {"label": "New customer sign-ups", "default": True},
    "new_jobs": {"label": "Customers can add jobs", "default": True},
    "job_links": {"label": "Read job links (fetch the page)", "default": True},
    "cover_letter": {"label": "Write cover letters", "default": True},
    "resume_maker": {"label": "Resume maker", "default": True},
    "job_finder": {"label": "Job Finder", "default": True},
}

# Customer API areas each switch turns off (the admin is never blocked).
FEATURE_PATHS: dict[str, tuple[str, ...]] = {
    "resume_maker": ("/api/v1/resume-wizard",),
    "job_finder": ("/api/v1/job-finder",),
}

# The AIs the admin can pick. Keys, endpoints and models come from .env
# (<NAME>_API_KEY, <NAME>_API_BASE, <NAME>_MODEL); none is stored here.
PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {"label": "Google Gemini", "llm": "gemini", "model": "gemini-2.5-flash"},
    "groq": {"label": "Groq", "llm": "groq", "model": "openai/gpt-oss-120b"},
    # OpenAI-compatible gateways: they need their endpoint and a model name.
    "omniroute": {"label": "OmniRoute", "llm": "openai_compatible", "model": ""},
    "freellmapi": {"label": "FreeLLMAPI", "llm": "openai_compatible", "model": ""},
}


def _site(config: dict[str, Any]) -> dict[str, Any]:
    site = config.get("site")
    return site if isinstance(site, dict) else {}


def features() -> dict[str, bool]:
    """Every switch with its current value (defaults filled in)."""
    stored = _site(load_config()).get("features", {})
    return {
        key: bool(stored.get(key, meta["default"])) for key, meta in FEATURES.items()
    }


def enabled(feature: str) -> bool:
    return features().get(feature, False)


def _env(provider: str, field: str) -> str:
    return str(getattr(settings, f"{provider}_{field}", "") or "").strip()


def provider_config(provider: str) -> dict[str, str]:
    """The LiteLLM provider, model, key and endpoint for one choice (from .env)."""
    meta = PROVIDERS[provider]
    return {
        "llm": meta["llm"],
        "model": _env(provider, "model") or meta["model"],
        "api_key": _env(provider, "api_key"),
        "api_base": _env(provider, "api_base"),
    }


def is_ready(provider: str) -> bool:
    """Set up enough to call: a key (Gemini, Groq) or an endpoint and model (gateways)."""
    cfg = provider_config(provider)
    if cfg["llm"] == "openai_compatible":
        return bool(cfg["api_base"] and cfg["model"])
    return bool(cfg["api_key"] and cfg["model"])


def ai_choice() -> dict[str, Any]:
    """Which AI the site uses and which ones are set up (never the keys)."""
    chosen = _site(load_config()).get("ai_provider")
    if chosen not in PROVIDERS or not is_ready(chosen):
        chosen = next((p for p in PROVIDERS if is_ready(p)), None)
    return {
        "provider": chosen,
        "providers": [
            {
                "id": p,
                "label": meta["label"],
                "model": provider_config(p)["model"],
                "ready": is_ready(p),
                "env_prefix": p.upper(),
            }
            for p, meta in PROVIDERS.items()
        ],
    }


def save(
    *, feature_values: dict[str, bool] | None = None, ai_provider: str | None = None
) -> None:
    """Persist switches and/or the AI choice, then drop the config cache."""
    config = copy.deepcopy(load_config_file())
    site = dict(_site(config))
    if feature_values is not None:
        current = dict(site.get("features", {}))
        current.update({k: bool(v) for k, v in feature_values.items() if k in FEATURES})
        site["features"] = current
        # The tailoring pipeline reads this existing flag for cover letters.
        if "cover_letter" in feature_values:
            config["enable_cover_letter"] = bool(feature_values["cover_letter"])
    if ai_provider is not None:
        if ai_provider not in PROVIDERS:
            raise ValueError("Unknown AI provider")
        site["ai_provider"] = ai_provider
    config["site"] = site
    save_config_file(config)
    invalidate_config_cache()
