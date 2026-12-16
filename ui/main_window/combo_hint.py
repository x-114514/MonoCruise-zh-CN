"""One-time first-run guidance for combination-button recording."""

from __future__ import annotations

from shared.i18n import tr
from ui.popup.popup_window import PopupWindow


def show_combo_hint_once(settings: object) -> bool:
    """Show and persist the hint once; return whether it was emitted."""
    if bool(getattr(settings, "combo_binding_hint_seen", False)):
        return False
    settings.save(values={"combo_binding_hint_seen": True})
    PopupWindow.emit(
        tr("popup.combo_hint_title"),
        tr("popup.combo_hint_body"),
        "n",
        duration_ms=10000,
        priority=3,
    )
    return True


def show_translation_update_hint_once(settings: object) -> bool:
    """Explain once why official automatic updates are disabled."""
    if bool(getattr(settings, "translation_update_hint_seen", False)):
        return False
    settings.save(values={"translation_update_hint_seen": True})
    PopupWindow.emit(
        tr("popup.translation_update_title"),
        tr("popup.translation_update_body"),
        "n",
        duration_ms=10000,
        priority=4,
    )
    return True
