"""Localized driver feedback helpers for the cruise-control thread."""

from __future__ import annotations

import logging

from shared.i18n import popup_extra, tr


def log_popup(
    logger: logging.Logger,
    level: str,
    message: str,
    key: str,
    **values: object,
) -> None:
    getattr(logger, level)(message, extra=popup_extra(key, **values))


def emit_popup(
    title_key: str,
    body_key: str,
    message_type: str,
    priority: int = 0,
    **body_values: object,
) -> None:
    from ui.popup.popup_window import PopupWindow

    PopupWindow.emit(
        tr(title_key),
        tr(body_key, **body_values),
        message_type,
        priority=priority,
    )

