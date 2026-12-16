"""Localization catalog integrity and canonical settings values."""

from __future__ import annotations

import json
from pathlib import Path
from string import Formatter

import pytest

from core.aeb import warning_sounds
from core.longitudinal.accel_envelope import PROFILE_LABELS
from core.settings import Settings
from shared.i18n import get_language, set_language, tr

_LOCALES = Path(__file__).resolve().parent.parent / "shared" / "locales"


def _catalog(name: str) -> dict[str, str]:
    return json.loads((_LOCALES / f"{name}.json").read_text(encoding="utf-8"))


def _fields(value: str) -> set[str]:
    return {
        name
        for _, name, _, _ in Formatter().parse(value)
        if name is not None
    }


@pytest.fixture(autouse=True)
def _restore_language():
    previous = get_language()
    yield
    set_language(previous)


def test_catalogs_have_identical_nonempty_keys():
    english = _catalog("en")
    chinese = _catalog("zh_CN")
    assert english.keys() == chinese.keys()
    assert all(value.strip() for value in english.values())
    assert all(value.strip() for value in chinese.values())


def test_catalog_placeholders_match_for_every_translation():
    english = _catalog("en")
    chinese = _catalog("zh_CN")
    mismatches = {
        key: (_fields(english[key]), _fields(chinese[key]))
        for key in english
        if _fields(english[key]) != _fields(chinese[key])
    }
    assert not mismatches


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        ("zh-CN", "zh_CN"),
        ("zh_Hans_CN", "zh_CN"),
        ("en-US", "en"),
        ("fr", "zh_CN"),
        (None, "zh_CN"),
    ],
)
def test_language_codes_are_normalized(stored, expected):
    assert Settings._normalize_ui_language(stored) == expected


def test_unknown_translation_falls_back_to_its_key():
    set_language("en")
    assert tr("test.key.that.does.not.exist") == "test.key.that.does.not.exist"


def test_plugin_display_labels_do_not_replace_canonical_values(qapp):
    from PySide6.QtWidgets import QWidget
    from ui.main_window.settings_panel import SettingsPanel

    set_language("en")
    settings = Settings.instance()
    settings.cc_mode = "Cruise control"
    settings.cc_accel_profile = "Normal"
    settings.aeb_sound = warning_sounds.DEFAULT_SOUND
    host = QWidget()
    panel = SettingsPanel(
        host,
        settings,
        on_save=lambda: None,
        on_reset=lambda: None,
        show_confirm=lambda *args, **kwargs: None,
        show_consent=lambda **kwargs: None,
    )

    panel.opt_accel_style.setCurrentText(tr("accent.Sport"))
    assert settings.cc_accel_profile == "Sport"
    panel.opt_aeb_sound.setCurrentText(tr(f"sound.{warning_sounds.TESLA.label}"))
    assert settings.aeb_sound == warning_sounds.TESLA.label

    assert [panel._accent_display(label) for label in PROFILE_LABELS] == [
        tr(f"accent.{label}") for label in PROFILE_LABELS
    ]
    host.deleteLater()


def test_localized_consent_documents_exist():
    assets = Path(__file__).resolve().parent.parent / "ui" / "main_window" / "assets"
    assert (assets / "clip_contribution.md").is_file()
    assert (assets / "clip_contribution.zh_CN.md").is_file()


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])

