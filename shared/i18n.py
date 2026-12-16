"""Small runtime translation catalog shared by the app and updater."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from threading import RLock

logger = logging.getLogger(__name__)

DEFAULT_LANGUAGE = "zh_CN"
SUPPORTED_LANGUAGES = ("zh_CN", "en")
_LOCALE_DIR = Path(__file__).resolve().parent / "locales"

_lock = RLock()
_language = DEFAULT_LANGUAGE
_catalog: dict[str, str] = {}
_english: dict[str, str] = {}


def normalize_language(value: object, *, default: str = DEFAULT_LANGUAGE) -> str:
    """Return a supported language code, accepting common locale spellings."""
    if not isinstance(value, str):
        return default
    normalized = value.strip().replace("-", "_").lower()
    if normalized in {"zh", "zh_cn", "zh_hans", "zh_hans_cn"}:
        return "zh_CN"
    if normalized in {"en", "en_us", "en_gb"}:
        return "en"
    return default


def _load_catalog(language: str) -> dict[str, str]:
    path = _LOCALE_DIR / f"{language}.json"
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in data.items()
    ):
        raise ValueError(f"invalid translation catalog: {path.name}")
    return data


def set_language(value: object) -> str:
    """Select the active catalog and return the normalized language code."""
    global _language, _catalog, _english
    language = normalize_language(value)
    with _lock:
        if not _english:
            _english = _load_catalog("en")
        _catalog = {} if language == "en" else _load_catalog(language)
        _language = language
    return language


def get_language() -> str:
    return _language


def tr(key: str, /, **values: object) -> str:
    """Translate a semantic key and safely apply ``str.format`` placeholders."""
    with _lock:
        if not _english:
            set_language(_language)
        template = _catalog.get(key)
        if template is None:
            template = _english.get(key)
        if template is None:
            logger.warning("missing translation key: %s", key)
            return key
    try:
        return template.format(**values)
    except (KeyError, ValueError):
        logger.exception("invalid placeholders for translation key %s", key)
        return template


def language_display_name(language: str | None = None) -> str:
    return tr(f"language.{normalize_language(language or get_language())}")


def popup_extra(key: str, **values: object) -> dict[str, object]:
    """Build logging extras for a localized user-facing popup."""
    return {"popup": True, "popup_message": tr(key, **values)}

