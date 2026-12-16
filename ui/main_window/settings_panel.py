"""MonoCruise – Settings panel (left‑side drawer). All five sections: Inputs · Program Settings ·
Cruise Control · One‑Pedal‑Drive · Footer/Credits. Reads and writes the shared
``core.settings.Settings`` instance directly."""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import time
import webbrowser
from typing import TYPE_CHECKING, Any, Callable

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core import checker_status
from core.aeb import warning_sounds
from core.aeb.warning_player import WarningTest
from core.chord_capture import ChordCaptureSession
from core.input_bindings import (
    binding_members,
    binding_signature,
    bindings_conflict,
    is_chord_binding,
    migrate_binding,
    resolve_held,
)
from core.longitudinal.accel_envelope import PROFILE_LABELS, resolve_profile
from core.speed_units import (
    display_from_kmh,
    global_limit_bounds,
    kmh_from_display,
    unit_label,
    uses_mph,
)
from core.thread_management.registry import registry
from shared.i18n import get_language, tr
from ui.main_window.consent_overlay import CONSENT_VERSION
from ui.main_window.maintenance_overlay import show_maintenance
from ui.main_window.constants import (
    FIELD_ROW_HEIGHT,
    PATREON_URL,
    RADIUS_SETTINGS_PANEL,
    SETTINGS_PANEL_WIDTH,
    SUBTEXT_GAP_TOP,
    UPDATE_TINT,
    YOUTUBE_URL,
)
from ui.main_window.widgets import (
    BindButton,
    CheckBox,
    new_beta_pill,
    new_checkbutton,
    new_entry,
    new_label,
    new_optionmenu,
    new_section_header,
    new_spacer,
    new_subtext,
)
from ui.popup.popup_window import PopupWindow

if TYPE_CHECKING:
    from core.settings import Settings
    from ui.main_window.window import MonoCruiseWindow

logger = logging.getLogger(__name__)

# Binding keys (panel buttons + ACC gap keys for duplicate-steal checks).
_BIND_KEYS = (
    "cc_start_button", "cc_inc_button", "cc_dec_button",
    "acc_dist_inc_button", "acc_dist_dec_button",
)

_BIND_BUTTON_SIZE = (150, 30)
_BIND_MAIN_WIDTH = 112
_BIND_COMBO_WIDTH = 48
_BIND_POLL_MS = 33.333

# ACC gap level 1..4 (core/cruise_control_thread/acc_distance.py owns the range).
_GAP_LEVEL_SECONDS = ("0.7", "1.1", "1.5", "2.2")

# Extra breathing room under the Unassign button, before the next setting.
_UNASSIGN_GAP = 10

# Resolve project‑root path for assets (gear.png, patreon.png, youtube.png
# live at the project root in the original repo).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class SettingsPanel(QWidget):
    """Slide‑in settings drawer."""

    def __init__(
        self,
        parent: "MonoCruiseWindow",
        settings: "Settings",
        *,
        on_save: Callable[[], None],
        on_reset: Callable[[], None],
        show_confirm: Callable[..., Any],
        show_consent: Callable[..., Any],
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._on_save = on_save
        self._show_confirm = show_confirm
        self._show_consent = show_consent
        self._on_reset = on_reset
        self._reset_armed = False
        # Row min-heights stashed while a conditional row is hidden (see
        # _set_row_visible).
        self._hidden_row_heights: dict[int, int] = {}

        # Button-binding capture state
        self._bind_buttons: dict[str, BindButton] = {}
        self._combo_buttons: dict[str, QPushButton] = {}
        self._configuring_key: str | None = None
        self._configuring_mode = "single"
        self._chord_capture: ChordCaptureSession | None = None
        self._kb_capture_started = False
        self._unassign_armed = False
        # Keys whose freshly captured input is still held: blue "pressed"
        # highlight stays off until the input is released once.
        self._glow_suppress: set[str] = set()

        # Pedal configuration ("Connect to pedals") state
        self._pedal_configuring = False

        self.setMaximumWidth(SETTINGS_PANEL_WIDTH)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        # #settingsPanel scope only (bare * would override window QSS backgrounds).
        self.setObjectName("settingsPanel")
        self.setStyleSheet("QWidget#settingsPanel { background-color: transparent; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Card: single rounded container for title + scroll + bar
        card = QWidget()
        card.setObjectName("settingsCard")
        card.setStyleSheet(
            f"QWidget#settingsCard {{ background-color: #333333; "
            f"border-radius: {RADIUS_SETTINGS_PANEL}px; }}"
        )
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(6, 6, 6, 6)
        card_lay.setSpacing(4)
        root.addWidget(card, 1)

        # Title row: centred "Settings" plus updater shortcut button on the right.
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(0)

        # Parented now so it inherits STYLESHEET before its styled height is
        # read below (an unparented label measures at its unstyled height).
        title = QLabel(tr("settings.title"), self)
        title.setObjectName("settingsTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._btn_update = QPushButton()
        self._btn_update.setObjectName("updateButton")
        self._btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_update.setToolTip(tr("settings.update_locked_tooltip"))
        # Manual icon+label layout: QPushButton's icon/text gap isn't QSS-
        # settable. Labels ignore mouse events so clicks reach the button.
        btn_lay = QHBoxLayout(self._btn_update)
        btn_lay.setContentsMargins(8, 5, 8, 5)
        btn_lay.setSpacing(4)
        icon_lbl = QLabel()
        icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        update_icon = os.path.join(_PROJECT_ROOT, "ui/main_window/assets/cloud-download.svg")
        if os.path.exists(update_icon):
            icon_lbl.setPixmap(QIcon(update_icon).pixmap(QSize(16, 16)))
        # Kept so set_update_available() can re-tint the icon red when a newer
        # build is waiting (a passive signal alongside the opt-in popup).
        self._update_icon_lbl = icon_lbl
        self._update_available = False
        text_lbl = QLabel(tr("settings.update"))
        text_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        text_lbl.setStyleSheet("color: white; background: transparent; font-size: 12px;")
        # Kept so set_update_available() can green-tint the label alongside the icon.
        self._update_text_lbl = text_lbl
        btn_lay.addWidget(icon_lbl)
        btn_lay.addWidget(text_lbl)
        self._btn_update.clicked.connect(self._launch_updater)

        # A QPushButton ignores its child layout when sizing, so pin it.
        title.ensurePolished()
        text_lbl.ensurePolished()
        self._btn_update.ensurePolished()
        self._btn_update.setFixedSize(btn_lay.sizeHint())

        # Right margin = whitespace above the button; a left spacer mirrors
        # button width + margin so "Settings" stays centred in the card.
        right_margin = max(
            0,
            (title.sizeHint().height() - self._btn_update.height()) // 2,
        )
        left_spacer = QWidget()
        left_spacer.setStyleSheet("background: transparent;")
        left_spacer.setFixedWidth(self._btn_update.width() + right_margin)

        header.addWidget(left_spacer)
        header.addStretch(1)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self._btn_update)
        header.addSpacing(right_margin)
        card_lay.addLayout(header)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # No separate border/radius: the card is the visual container
        scroll.setStyleSheet(
            "QScrollArea { border: none; border-radius: 0px; background-color: transparent; }"
        )
        # Smooth scrolling (replicates yscrollincrement=20)
        scroll.verticalScrollBar().setSingleStep(20)

        inner = QWidget()
        inner.setObjectName("settingsInner")
        # Scoped for the same reason as the panel stylesheet above.
        inner.setStyleSheet("QWidget#settingsInner { background-color: transparent; }")
        self._grid = QGridLayout(inner)
        self._grid.setContentsMargins(10, 8, 10, 10)
        # Small vertical spacing for rows so subtext stays tied to its setting.
        self._grid.setHorizontalSpacing(4)
        self._grid.setVerticalSpacing(4)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnMinimumWidth(1, 120)
        scroll.setWidget(inner)
        card_lay.addWidget(scroll, 1)

        self._row = 0
        self._inner = inner

        # Build each section
        self._build_inputs()
        self._build_program_settings()
        self._build_cruise_control()
        self._build_one_pedal_drive()
        self._build_footer()

        # Bottom button bar (Patreon · YouTube · Hide X)
        bar = QHBoxLayout()
        bar.setContentsMargins(2, 2, 2, 2)
        bar.setSpacing(5)

        self._btn_patreon = QPushButton("  Patreon")
        self._btn_patreon.setObjectName("supportButton")
        patreon_path = os.path.join(_PROJECT_ROOT, "ui/main_window/assets/patreon.png")
        if os.path.exists(patreon_path):
            self._btn_patreon.setIcon(QIcon(QPixmap(patreon_path)))
        self._btn_patreon.clicked.connect(
            lambda: webbrowser.open(PATREON_URL)
        )
        bar.addWidget(self._btn_patreon)

        self._btn_youtube = QPushButton("  YouTube")
        self._btn_youtube.setObjectName("supportButton")
        youtube_path = os.path.join(_PROJECT_ROOT, "ui/main_window/assets/youtube.png")
        if os.path.exists(youtube_path):
            self._btn_youtube.setIcon(QIcon(QPixmap(youtube_path)))
        self._btn_youtube.clicked.connect(
            lambda: webbrowser.open(YOUTUBE_URL)
        )
        bar.addWidget(self._btn_youtube)

        bar.addStretch()

        self._hide_btn = QPushButton("X")
        self._hide_btn.setObjectName("hideButton")
        self._hide_btn.clicked.connect(self._on_hide_links)
        bar.addWidget(self._hide_btn)

        card_lay.addLayout(bar)

        self._btn_maintenance = QPushButton(tr("settings.support_maintenance"))
        self._btn_maintenance.setObjectName("maintenanceButton")
        self._btn_maintenance.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_maintenance.clicked.connect(self._show_maintenance)
        card_lay.addWidget(self._btn_maintenance)

        # Restore hidden state from settings
        if settings.hide_button_action:
            self._btn_patreon.hide()
            self._btn_youtube.hide()
            self._hide_btn.hide()

        # Poll capture results and pressed-state highlights.
        self._bind_timer = QTimer(self)
        self._bind_timer.setInterval(_BIND_POLL_MS)
        self._bind_timer.timeout.connect(self._poll_bindings)
        self._bind_timer.start()

    # Row counter

    def _r(self, advance: int = 1) -> int:
        r = self._row
        self._row += advance
        return r

    def _spacer(self, height: int) -> None:
        """Insert an invisible full-width row to open up vertical breathing
        room beyond the grid's tight base spacing (see __init__)."""
        new_spacer(self._inner, self._r(), height)

    def _field_with_subtext(
        self,
        label_text: str,
        build_field: Callable[[QWidget, int, int], Any],
        subtext_text: str,
    ) -> tuple[Any, QLabel, int]:
        """Label+field row with tight subtext; returns (field, subtext_label, row)."""
        container = QWidget()
        # Scoped #fieldWithSubtext stylesheet (bare * would override nested field backgrounds).
        container.setObjectName("fieldWithSubtext")
        container.setStyleSheet("QWidget#fieldWithSubtext { background: transparent; }")
        inner = QGridLayout(container)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setHorizontalSpacing(4)
        inner.setVerticalSpacing(SUBTEXT_GAP_TOP)
        inner.setColumnStretch(0, 1)
        inner.setColumnMinimumWidth(1, 120)

        new_label(container, 0, 0, label_text)
        field = build_field(container, 0, 1)
        subtext = new_subtext(container, 1, 0, subtext_text, col_span=2)

        row = self._r()
        self._grid.addWidget(container, row, 0, 1, 2)
        return field, subtext, row

    # Section 1 – Inputs

    def _build_inputs(self) -> None:
        s = self._settings
        p = self._inner

        new_section_header(p, self._r(), tr("settings.inputs"))

        new_label(p, self._r(0), 0, tr("settings.connected_pedals"))
        self.lbl_pedals = new_label(
            p, self._r(), 1, tr("common.none"),
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

        new_label(p, self._r(0), 0, tr("settings.gas_axis"))
        self.lbl_gas = new_label(
            p, self._r(), 1, str(s.gasaxis) if s.gasaxis is not None else "—",
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

        new_label(p, self._r(0), 0, tr("settings.brake_axis"))
        self.lbl_brake = new_label(
            p, self._r(), 1, str(s.brakeaxis) if s.brakeaxis is not None else "—",
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )

        self.btn_connect = QPushButton(
            tr("settings.reconnect_pedals")
            if s.device
            else tr("settings.connect_pedals")
        )
        self.btn_connect.clicked.connect(self._on_connect_pedals)
        self._grid.addWidget(self.btn_connect, self._r(), 0, 1, 2)

        self.lbl_conn_error = QLabel("")
        self.lbl_conn_error.setObjectName("errorLabel")
        self._grid.addWidget(self.lbl_conn_error, self._r(), 0, 1, 2)

    # Pedal configuration ("Connect to pedals") flow

    def _on_connect_pedals(self) -> None:
        if self._pedal_configuring:
            self._stop_pedal_config()
            return

        pt = self._get_thread("main_pedal_thread")
        if pt is None or not pt.is_alive() or not hasattr(pt, "start_pedal_config"):
            self.lbl_conn_error.setText(tr("settings.pedal_input_stopped"))
            return

        # One capture flow at a time: a pedal tap must never race a button
        # assignment.
        if self._configuring_key is not None:
            self._stop_configuring()
        if self._unassign_armed:
            self._disarm_unassign()

        try:
            pt.start_pedal_config()
        except Exception:
            logger.debug("failed to start pedal config", exc_info=True)
            self.lbl_conn_error.setText(tr("settings.pedal_start_failed"))
            return

        self._pedal_configuring = True
        self.lbl_conn_error.setText("")
        self.btn_connect.setText(tr("settings.tap_brake"))

    def _stop_pedal_config(self) -> None:
        """Cancel any active pedal configuration and restore the button."""
        self._pedal_configuring = False
        pt = self._get_thread("main_pedal_thread")
        if pt is not None:
            try:
                pt.cancel_pedal_config()
            except Exception:
                logger.debug("failed to cancel pedal config", exc_info=True)
        self._refresh_pedal_widgets()

    def _poll_pedal_config(self) -> None:
        pt = self._get_thread("main_pedal_thread")
        if pt is None:
            self._stop_pedal_config()
            return

        with pt.data._lock:
            active = pt.data.pedal_config_active
            stage = pt.data.pedal_config_stage
            has_result = pt.data.pedal_config_result is not None

        if has_result:
            pt.consume_pedal_config()
            self._pedal_configuring = False
            self._refresh_pedal_widgets()
            self.lbl_conn_error.setText("")
            return

        if not active:
            # Cancelled or restarted underneath us (e.g. watchdog restart).
            self._stop_pedal_config()
            return

        text = (
            tr("settings.tap_gas")
            if stage == "gas"
            else tr("settings.tap_brake")
        )
        if self.btn_connect.text() != text:
            self.btn_connect.setText(text)

    def _poll_pedal_status(self) -> None:
        """Keep the 'Connected pedals' label in sync with the pedal thread."""
        if not self.isVisible() or self.width() < 10:
            return
        name = ""
        pt = self._get_thread("main_pedal_thread")
        if pt is not None:
            try:
                with pt.data._lock:
                    if not pt.data.device_lost:
                        name = pt.data.device_name or ""
            except AttributeError:
                pass
        if len(name) > 20:
            name = name[:20] + "..."
        text = name if name else tr("common.none_connected")
        if self.lbl_pedals.text() != text:
            self.lbl_pedals.setText(text)

    def _refresh_pedal_widgets(self) -> None:
        """Sync the axis labels and connect-button text with settings."""
        s = self._settings
        self.lbl_gas.setText(str(s.gasaxis) if s.gasaxis is not None else "—")
        self.lbl_brake.setText(str(s.brakeaxis) if s.brakeaxis is not None else "—")
        self.btn_connect.setText(
            tr("settings.reconnect_pedals")
            if s.device
            else tr("settings.connect_pedals")
        )

    # Section 2 – Program Settings

    def _build_program_settings(self) -> None:
        s = self._settings
        p = self._inner

        new_label(p, self._r(0), 0, tr("settings.brake_deadzone"))
        self.chk_brakedeadzone = new_checkbutton(
            p, self._r(), 1, s.brakedeadzone_variable,
            callback=lambda v: self._set("brakedeadzone_variable", v),
        )
        new_subtext(
            p, self._r(), 0,
            tr("settings.brake_deadzone_subtext"),
            col_span=2,
        )
        
        new_section_header(p, self._r(), tr("settings.program"))

        self.chk_autostart, self._autostart_subtext, _ = self._field_with_subtext(
            tr("settings.autostart"),
            lambda c, r, col: new_checkbutton(
                c, r, col, s.autostart_variable,
                callback=lambda v: self._set("autostart_variable", v),
            ),
            tr("settings.autostart_limited"),
        )
        self.refresh_autostart_availability()

        self.ent_polling, _, _ = self._field_with_subtext(
            tr("settings.polling_rate"),
            lambda c, r, col: new_entry(
                c, r, col,
                value=s.polling_rate, value_type=int,
                minimum=10, maximum=100,
                callback=lambda v: self._set("polling_rate", v),
            ),
            tr("settings.polling_rate_subtext"),
        )

        new_label(p, self._r(0), 0, tr("settings.hazards"))
        self.chk_hazards = new_checkbutton(
            p, self._r(), 1, s.hazards_variable,
            callback=self._on_hazards_toggled,
        )

        # Autodisable hazards (conditionally visible)
        r_auto = self._r()
        new_label(p, r_auto, 0, tr("settings.autodisable_hazards"))
        self.chk_autodisable = new_checkbutton(
            p, r_auto, 1, s.autodisable_hazards,
            callback=lambda v: self._set("autodisable_hazards", v),
        )
        self._hazard_auto_row = r_auto
        self._set_row_visible(r_auto, s.hazards_variable)

        self.chk_hill_assist, _, _ = self._field_with_subtext(
            tr("settings.hill_assist"),
            lambda c, r, col: new_checkbutton(
                c, r, col, s.hill_assist,
                callback=lambda v: self._set("hill_assist", v),
            ),
            tr("settings.hill_assist_subtext"),
        )

        new_label(p, self._r(0), 0, tr("settings.live_bar"))
        self.chk_live_bar = new_checkbutton(
            p, self._r(), 1, s.bar_variable,
            callback=lambda v: self._set("bar_variable", v),
        )

        self.opt_language, _, self._language_row = self._field_with_subtext(
            tr("settings.language"),
            lambda c, r, col: new_optionmenu(
                c, r, col,
                values=[tr("language.zh_CN"), tr("language.en")],
                default=tr(f"language.{get_language()}"),
                callback=self._on_language_changed,
            ),
            tr("settings.language_subtext"),
        )

        r_notify = self._r(0)
        new_label(p, r_notify, 0, tr("settings.notify_updates"))
        self.chk_notify_updates = new_checkbutton(
            p, self._r(), 1, s.notify_for_updates,
            callback=lambda v: self._set("notify_for_updates", v),
        )

        self.opt_channel, self._preview_subtext, self._channel_row = (
            self._field_with_subtext(
            tr("settings.update_channel"),
            lambda c, r, col: new_optionmenu(
                c, r, col,
                values=["Stable", "Preview"],
                default=s.update_channel.capitalize(),
                callback=self._on_update_channel_changed,
            ),
            tr("settings.preview_subtext"),
            )
        )
        # Only the subtext toggles here -- the dropdown itself always stays
        # visible, unlike the whole-row conditionals (see _set_row_visible).
        self._preview_subtext.setVisible(s.update_channel.lower() == "preview")
        self._locked_update_rows = (r_notify, self._channel_row)
        for row in self._locked_update_rows:
            self._set_row_visible(row, False)

    def _on_language_changed(self, value: str) -> None:
        language = (
            "zh_CN" if value == tr("language.zh_CN") else "en"
        )
        self._set("ui_language", language)
        self._show_confirm(
            tr("settings.language_changed_title"),
            tr("settings.language_changed_body"),
            on_confirm=lambda: None,
        )

    def refresh_autostart_availability(self) -> None:
        """Grey the autostart toggle out while no background checker runs to act on it."""
        available = checker_status.checker_running()
        self.chk_autostart.parentWidget().setEnabled(available)
        self._autostart_subtext.setVisible(not available)
        # Unticked while unavailable, since nothing will start; the stored value is kept.
        with QSignalBlocker(self.chk_autostart):
            self.chk_autostart.setChecked(bool(self._settings.autostart_variable) and available)

    def _on_update_channel_changed(self, value: str) -> None:
        self._set("update_channel", value.lower())
        self._preview_subtext.setVisible(value.lower() == "preview")

    def _on_hazards_toggled(self, checked: bool) -> None:
        self._set("hazards_variable", checked)
        self._set_row_visible(self._hazard_auto_row, checked)

    # Section 3 – Cruise Control

    def _build_cruise_control(self) -> None:
        s = self._settings
        p = self._inner

        self._spacer(8)
        new_section_header(p, self._r(), tr("settings.cruise"))

        # Mode label row
        r_mode = self._r(0)
        new_label(p, r_mode, 0, tr("settings.mode"))

        # Segmented button pair
        seg_frame = QFrame()
        seg_frame.setObjectName("segFrame")
        seg_lay = QHBoxLayout(seg_frame)
        seg_lay.setContentsMargins(2, 2, 2, 2)
        seg_lay.setSpacing(2)

        self._seg_cc = QPushButton(tr("settings.cruise_mode"))
        self._seg_sl = QPushButton(tr("settings.speed_limiter"))
        for btn, mode in ((self._seg_cc, "cc"), (self._seg_sl, "limiter")):
            btn.setObjectName("segButton")
            btn.setProperty("segMode", mode)
            btn.setFixedHeight(22)
        # 22px pills + 2px inset + 2px frame border = 30px, same as the
        # bind buttons.
        seg_frame.setFixedHeight(30)
        self._seg_cc.clicked.connect(lambda: self._set_cruise_mode("Cruise control"))
        self._seg_sl.clicked.connect(lambda: self._set_cruise_mode("Speed limiter"))
        seg_lay.addWidget(self._seg_cc)
        seg_lay.addWidget(self._seg_sl)
        self._grid.addWidget(
            seg_frame, r_mode, 0, 1, 2,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        self._grid.setRowMinimumHeight(r_mode, FIELD_ROW_HEIGHT)
        self._row += 1  # advance past the shared label/segmented-control row
        self._update_seg_style(s.cc_mode)

        # Acceleration style. Shapes the CC/ACC accel ceiling by speed; the
        # limiter never uses it, so the row hides in Speed limiter mode.
        r_style = self._r(0)
        new_label(p, r_style, 0, tr("settings.accel_style"))
        self.opt_accel_style = new_optionmenu(
            p, self._r(), 1,
            values=[self._accent_display(label) for label in PROFILE_LABELS],
            default=self._accent_display(resolve_profile(s.cc_accel_profile).label),
            callback=self._on_accent_style_changed,
        )
        self._accel_style_row = r_style
        self._set_row_visible(r_style, self._is_cruise_mode(s.cc_mode))

        self.chk_autospeedtarget, _, _ = self._field_with_subtext(
            tr("settings.road_limit_follow"),
            lambda c, r, col: new_checkbutton(
                c, r, col, s.autospeedtarget_variable,
                callback=lambda v: self._set("autospeedtarget_variable", v),
            ),
            tr("settings.road_limit_follow_subtext"),
        )

        # Global speed limiter (empty → None disables both CC clamp and
        # always-on limiter: see AGENTS.md global_speed_limit_kmh).
        limit_lo, limit_hi = global_limit_bounds()
        self.ent_global_limit, _, _ = self._field_with_subtext(
            tr("settings.global_limit"),
            lambda c, r, col: new_entry(
                c, r, col,
                value=self._global_limit_field_value(), value_type=int,
                minimum=limit_lo, maximum=limit_hi, optional=True,
                suffix=unit_label(),
                callback=self._on_global_limit,
            ),
            tr("settings.global_limit_subtext"),
        )

        self.chk_autospeedlimit, _, _ = self._field_with_subtext(
            tr("settings.road_limit_cap"),
            lambda c, r, col: new_checkbutton(
                c, r, col, s.autospeedlimit_variable,
                callback=lambda v: self._set("autospeedlimit_variable", v),
            ),
            tr("settings.road_limit_cap_subtext"),
        )

        # Button configure rows
        new_label(p, self._r(0), 0, tr("settings.bind_enable"))
        self._add_bind_button(self._r(), "cc_start_button")

        new_label(p, self._r(0), 0, tr("settings.bind_increase"))
        self._add_bind_button(self._r(), "cc_inc_button")

        new_label(p, self._r(0), 0, tr("settings.bind_decrease"))
        self._add_bind_button(self._r(), "cc_dec_button")

        new_label(p, self._r(0), 0, tr("settings.bind_distance_up"))
        self._add_bind_button(self._r(), "acc_dist_inc_button")

        new_label(p, self._r(0), 0, tr("settings.bind_distance_down"))
        self._add_bind_button(self._r(), "acc_dist_dec_button")

        self._binding_hints = []
        for key in (
            "settings.chord_help_distance",
            "settings.chord_help_record",
            "settings.chord_help_single",
        ):
            hint = new_subtext(p, self._r(), 0, tr(key), col_span=2)
            hint.setWordWrap(False)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setProperty("bindingHint", True)
            self._binding_hints.append(hint)

        # Unassign button: arms unassign mode, or clears the binding
        # currently being configured.
        self._unassign_btn = QPushButton(tr("settings.unassign"))
        self._unassign_btn.setObjectName("unassignButton")
        self._unassign_btn.setFixedSize(*_BIND_BUTTON_SIZE)
        self._unassign_btn.setProperty("armed", False)
        self._unassign_btn.clicked.connect(self._on_unassign_clicked)
        self._grid.addWidget(
            self._unassign_btn, self._r(), 0, 1, 2,
            Qt.AlignmentFlag.AlignRight,
        )
        self._spacer(_UNASSIGN_GAP)

        # Increments
        new_label(p, self._r(0), 0, tr("settings.short_increment"))
        increment_values = self._increment_display_values()
        self.opt_short = new_optionmenu(
            p, self._r(), 1,
            values=increment_values,
            default=self._format_increment_value(s.short_increments),
            callback=lambda v: self._set("short_increments", self._parse_increment_value(v)),
        )

        new_label(p, self._r(0), 0, tr("settings.long_increment"))
        self.opt_long = new_optionmenu(
            p, self._r(), 1,
            values=increment_values,
            default=self._format_increment_value(s.long_increments),
            callback=lambda v: self._set("long_increments", self._parse_increment_value(v)),
        )

        # Checkboxes
        new_label(p, self._r(0), 0, tr("settings.hold_reset"))
        self.chk_hold_reset = new_checkbutton(
            p, self._r(), 1, s.long_press_reset,
            callback=lambda v: self._set("long_press_reset", v),
        )

        self.chk_show_speed, _, _ = self._field_with_subtext(
            tr("settings.show_speed"),
            lambda c, r, col: new_checkbutton(
                c, r, col, s.show_cc_ui,
                callback=lambda v: self._set("show_cc_ui", v),
            ),
            tr("settings.show_speed_subtext"),
        )

        # CC UI scaling
        new_label(p, self._r(0), 0, tr("settings.cc_scaling"))
        self.opt_scaling = new_optionmenu(
            p, self._r(), 1,
            values=["25%", "50%", "75%", "100%", "150%", "200%"],
            default=str(s.cc_panel_scaling) if s.cc_panel_scaling else "100%",
            callback=lambda v: self._set("cc_panel_scaling", v),
        )

        # ACC (BETA)
        r_acc = self._r()
        new_label(p, r_acc, 0, tr("settings.acc"))
        acc_widget = QWidget()
        acc_widget.setObjectName("transparentRow")
        acc_widget.setStyleSheet("QWidget#transparentRow { background: transparent; }")
        acc_lay = QHBoxLayout(acc_widget)
        acc_lay.setContentsMargins(0, 0, 0, 0)
        acc_lay.setSpacing(4)
        acc_pill = new_beta_pill()
        acc_lay.addStretch()
        acc_lay.addWidget(acc_pill)
        self.chk_acc = CheckBox()
        self.chk_acc.setFixedSize(24, 24)
        self.chk_acc.setChecked(bool(s.acc_enabled))
        self.chk_acc.toggled.connect(self._on_acc_toggled)
        acc_lay.addWidget(self.chk_acc)
        self._grid.addWidget(acc_widget, r_acc, 1)
        self._grid.setRowMinimumHeight(r_acc, FIELD_ROW_HEIGHT)

        # Same level the ACC distance buttons step, so _sync_gap_level keeps
        # this dropdown in step with presses made while the drawer is open.
        r_gap = self._r(0)
        new_label(p, r_gap, 0, tr("settings.following_distance"))
        self.opt_acc_gap = new_optionmenu(
            p, self._r(), 1,
            values=self._gap_level_labels(),
            default=self._gap_level_label(s.acc_gap_level),
            callback=self._on_gap_level_changed,
        )
        self._acc_gap_row = r_gap
        self._set_row_visible(r_gap, bool(s.acc_enabled))

        # AEB (BETA)
        r_aeb = self._r()
        new_label(p, r_aeb, 0, tr("settings.aeb"))
        aeb_widget = QWidget()
        aeb_widget.setObjectName("transparentRow")
        aeb_widget.setStyleSheet("QWidget#transparentRow { background: transparent; }")
        aeb_lay = QHBoxLayout(aeb_widget)
        aeb_lay.setContentsMargins(0, 0, 0, 0)
        aeb_lay.setSpacing(4)
        aeb_pill = new_beta_pill()
        aeb_lay.addStretch()
        aeb_lay.addWidget(aeb_pill)
        self.chk_aeb = CheckBox()
        self.chk_aeb.setFixedSize(24, 24)
        self.chk_aeb.setChecked(s.AEB_enabled)
        self.chk_aeb.toggled.connect(self._on_aeb_toggled)
        aeb_lay.addWidget(self.chk_aeb)
        self._grid.addWidget(aeb_widget, r_aeb, 1)
        self._grid.setRowMinimumHeight(r_aeb, FIELD_ROW_HEIGHT)

        # Warning style, volume, and a sound-only test that repeats like a real warning.
        r_sound = self._r(0)
        new_label(p, r_sound, 0, tr("settings.warning_sound"))
        self.opt_aeb_sound = new_optionmenu(
            p, self._r(), 1,
            values=[self._sound_display(label) for label in warning_sounds.SOUND_LABELS],
            default=self._sound_display(warning_sounds.resolve(s.aeb_sound).label),
            callback=self._on_aeb_sound_changed,
        )
        r_volume = self._r(0)
        new_label(p, r_volume, 0, tr("settings.warning_volume"))
        self.ent_aeb_volume = new_entry(
            p, self._r(), 1,
            value=warning_sounds.clamp_volume_pct(s.aeb_sound_volume), value_type=int,
            minimum=warning_sounds.MIN_VOLUME_PCT, maximum=warning_sounds.MAX_VOLUME_PCT,
            suffix="%",
            callback=self._on_aeb_volume_changed,
        )
        r_test = self._r()
        new_label(p, r_test, 0, tr("settings.test_warning"))
        self._btn_aeb_test = QPushButton(tr("common.play"))
        self._btn_aeb_test.setFixedSize(self.opt_aeb_sound.width(), 30)
        self._btn_aeb_test.setToolTip(tr("settings.test_warning_tooltip"))
        self._btn_aeb_test.clicked.connect(self._on_aeb_test_clicked)
        self._grid.addWidget(
            self._btn_aeb_test, r_test, 1,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        self._grid.setRowMinimumHeight(r_test, FIELD_ROW_HEIGHT)
        self._aeb_test = WarningTest()
        self._aeb_sound_rows = (r_sound, r_volume, r_test)
        self._set_aeb_sound_rows_visible(bool(s.AEB_enabled))

        # Clip sharing (opt-in)
        r_share = self._r()
        new_label(p, r_share, 0, tr("settings.clip_sharing"))
        self.chk_contribute = CheckBox()
        self.chk_contribute.setFixedSize(24, 24)
        self.chk_contribute.setChecked(
            bool(s.aeb_contribute)
            and int(s.aeb_contribute_consent_version) >= CONSENT_VERSION
        )
        self.chk_contribute.toggled.connect(self._on_contribute_toggled)
        self._grid.addWidget(self.chk_contribute, r_share, 1, Qt.AlignmentFlag.AlignRight)
        self._grid.setRowMinimumHeight(r_share, FIELD_ROW_HEIGHT)

    # Cruise helpers

    @staticmethod
    def _accent_display(label: str) -> str:
        return tr(f"accent.{label}")

    def _on_accent_style_changed(self, display: str) -> None:
        for label in PROFILE_LABELS:
            if display == self._accent_display(label):
                self._set("cc_accel_profile", label)
                return

    @staticmethod
    def _sound_display(label: str) -> str:
        return tr(f"sound.{label}")

    @staticmethod
    def _gap_level_labels() -> tuple[str, ...]:
        return tuple(
            tr("gap.label", level=index, seconds=seconds)
            for index, seconds in enumerate(_GAP_LEVEL_SECONDS, start=1)
        )

    def _speed_unit(self) -> str:
        # ATS uses mph, ETS2 uses km/h.
        return unit_label()

    def _global_limit_field_value(self):
        kmh = self._settings.global_speed_limit_kmh
        if kmh is None:
            return None
        if uses_mph():
            return display_from_kmh(float(kmh))
        return kmh

    def _on_global_limit(self, value) -> None:
        if value is None:
            self._set("global_speed_limit_kmh", None)
            return
        if uses_mph():
            self._set("global_speed_limit_kmh", kmh_from_display(int(value)))
            return
        self._set("global_speed_limit_kmh", value)

    def _show_global_limit(self) -> None:
        le = self.ent_global_limit
        lo, hi = global_limit_bounds()
        le._mc_minimum = lo
        le._mc_maximum = hi
        unit = getattr(le, "_mc_unit_label", None)
        if unit is not None:
            unit.setText(unit_label())
        shown = self._global_limit_field_value()
        le.blockSignals(True)
        le.setText("" if shown is None else str(shown))
        le.blockSignals(False)
        le._mc_last_good[0] = shown

    def refresh_speed_unit(self) -> None:
        """Repaint increment labels and the global-limit box for the current game."""
        self._show_global_limit()
        s = self._settings
        self.opt_short.blockSignals(True)
        self.opt_long.blockSignals(True)
        self.opt_short.clear()
        self.opt_long.clear()
        increment_values = self._increment_display_values()
        self.opt_short.addItems(increment_values)
        self.opt_long.addItems(increment_values)
        self.opt_short.setCurrentText(self._format_increment_value(s.short_increments))
        self.opt_long.setCurrentText(self._format_increment_value(s.long_increments))
        self.opt_short.blockSignals(False)
        self.opt_long.blockSignals(False)

    def _increment_display_values(self) -> list[str]:
        unit = self._speed_unit()
        return [f"{value} {unit}" for value in (1, 2, 3, 5, 10)]

    def _parse_increment_value(self, value: Any) -> int:
        if isinstance(value, int):
            return value
        match = re.search(r"\d+", str(value))
        if match:
            return int(match.group(0))
        return 1

    def _format_increment_value(self, value: Any) -> str:
        return f"{self._parse_increment_value(value)} {self._speed_unit()}"

    def _gap_level_label(self, level: Any) -> str:
        try:
            n = int(level)
        except (TypeError, ValueError):
            n = 2
        labels = self._gap_level_labels()
        return labels[max(1, min(4, n)) - 1]

    def _on_gap_level_changed(self, value: str) -> None:
        match = re.search(r"\d", str(value))
        if not match:
            return
        self._set("acc_gap_level", max(1, min(4, int(match.group(0)))))

    def _sync_gap_level(self) -> None:
        """The ACC distance buttons write the level from the CC thread, so the
        dropdown has to follow a press instead of only a click."""
        label = self._gap_level_label(getattr(self._settings, "acc_gap_level", 2))
        if self.opt_acc_gap.currentText() == label:
            return
        self.opt_acc_gap.blockSignals(True)
        self.opt_acc_gap.setCurrentText(label)
        self.opt_acc_gap.blockSignals(False)

    def _set_cruise_mode(self, mode: str) -> None:
        self._set("cc_mode", mode)
        self._update_seg_style(mode)
        self._set_row_visible(self._accel_style_row, self._is_cruise_mode(mode))

    @staticmethod
    def _is_cruise_mode(mode: object) -> bool:
        return mode in ("Cruise control", "ACC")

    def _update_seg_style(self, mode: str) -> None:
        cc_active = self._is_cruise_mode(mode)
        for btn, active in ((self._seg_cc, cc_active), (self._seg_sl, not cc_active)):
            btn.setProperty("active", active)
            style = btn.style()
            style.unpolish(btn)
            style.polish(btn)
            btn.update()

    # Button binding: widgets

    def _add_bind_button(self, row: int, key: str) -> BindButton:
        wrapper = QWidget()
        wrapper.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        btn = BindButton()
        btn.setFixedSize(_BIND_MAIN_WIDTH, 30)
        btn.clicked.connect(lambda _=False, k=key: self._on_bind_clicked(k))
        layout.addWidget(btn)
        combo = QPushButton(tr("settings.combo_short"))
        combo.setObjectName("comboButton")
        combo.setFixedSize(_BIND_COMBO_WIDTH, 30)
        combo.setToolTip(tr("settings.combo_record_tooltip"))
        combo.clicked.connect(lambda _=False, k=key: self._on_combo_clicked(k))
        layout.addWidget(combo)
        self._grid.addWidget(
            wrapper, row, 1,
            alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        self._grid.setRowMinimumHeight(row, FIELD_ROW_HEIGHT)
        self._bind_buttons[key] = btn
        self._combo_buttons[key] = combo
        self._refresh_bind_button(key)
        return btn

    def _refresh_bind_button(self, key: str) -> None:
        btn = self._bind_buttons[key]
        raw = getattr(self._settings, key)
        b = migrate_binding(raw)
        if is_chord_binding(raw):
            members = binding_members(raw)
            display = " + ".join(self._single_binding_display(item) for item in members)
        else:
            display = self._single_binding_display(b)
        btn.set_binding_text(display, is_none=b is None)
        btn.setToolTip(self._binding_tooltip(raw))

    @staticmethod
    def _single_binding_display(binding: dict | None) -> str:
        if not binding:
            return tr("common.none")
        source = binding.get("source")
        if source == "keyboard":
            return str(binding.get("code") or tr("common.none"))
        if source == "joystick":
            label = str(binding.get("label") or "")
            if label.startswith("button "):
                label = tr("settings.button_number", number=label[7:])
            elif label.startswith("hat "):
                direction = label.rsplit(" ", 1)[-1]
                label = tr(
                    "settings.hat_input",
                    direction=tr(f"settings.hat_{direction}"),
                )
            return tr("settings.joystick_input", label=label or binding.get("code"))
        if source == "button_device":
            label = tr("settings.button_number", number=binding.get("button_id"))
            return tr("settings.hid_input", label=label)
        return tr("common.none")

    def _binding_tooltip(self, raw: object) -> str:
        members = binding_members(raw)
        parts = []
        for member in members:
            display = self._single_binding_display(member)
            device = str(member.get("device_name") or "").strip()
            parts.append(f"{device}: {display}" if device else display)
        return "\n".join(parts)

    # Button binding: click handling

    def _on_bind_clicked(self, key: str) -> None:
        if self._unassign_armed:
            self._disarm_unassign()
            self._clear_binding(key)
            return
        if self._configuring_key == key:
            self._stop_configuring()
            return
        self._start_configuring(key)

    def _on_combo_clicked(self, key: str) -> None:
        if self._unassign_armed:
            self._disarm_unassign()
            self._clear_binding(key)
            return
        if self._configuring_key == key and self._configuring_mode == "chord":
            self._stop_configuring()
            return
        self._start_configuring(key, mode="chord")

    def _on_unassign_clicked(self) -> None:
        if self._configuring_key is not None:
            key = self._configuring_key
            self._stop_configuring()
            self._clear_binding(key)
            return
        if self._unassign_armed:
            self._disarm_unassign()
            return
        self._unassign_armed = True
        self._set_unassign_armed_style(True)

    def _disarm_unassign(self) -> None:
        self._unassign_armed = False
        self._set_unassign_armed_style(False)

    def _set_unassign_armed_style(self, armed: bool) -> None:
        self._unassign_btn.setProperty("armed", armed)
        style = self._unassign_btn.style()
        style.unpolish(self._unassign_btn)
        style.polish(self._unassign_btn)
        self._unassign_btn.update()

    def _clear_binding(self, key: str) -> None:
        self._set(key, None)
        self._glow_suppress.discard(key)
        self._refresh_bind_button(key)

    # Button binding: capture lifecycle

    def _start_configuring(self, key: str, *, mode: str = "single") -> None:
        if self._configuring_key is not None:
            self._stop_configuring()
        # One capture flow at a time (see _on_connect_pedals).
        if self._pedal_configuring:
            self._stop_pedal_config()
        self._configuring_key = key
        self._configuring_mode = mode
        self._chord_capture = ChordCaptureSession() if mode == "chord" else None
        self._kb_capture_started = False

        for name in ("main_pedal_thread", "button_device_thread"):
            t = self._get_thread(name)
            if t is not None:
                try:
                    starter = getattr(
                        t,
                        "start_chord_capture" if mode == "chord" else "start_capture",
                        None,
                    )
                    if starter is not None:
                        starter()
                except Exception:
                    logger.debug("failed to start capture on %s", name, exc_info=True)

        kb = self._get_thread("keyboard_thread")
        if kb is not None:
            try:
                starter = getattr(
                    kb,
                    "start_chord_capture" if mode == "chord" else "start_capture",
                    None,
                )
                if starter is not None:
                    starter()
                with kb.data._lock:
                    self._kb_capture_started = bool(kb.data.capture_active)
            except Exception:
                logger.debug("failed to start keyboard capture", exc_info=True)

        self._bind_buttons[key].set_configuring(True)
        if mode == "chord":
            self._bind_buttons[key].set_live_text(tr("settings.chord_listening"))

    def _stop_configuring(self) -> None:
        key = self._configuring_key
        self._configuring_key = None
        self._configuring_mode = "single"
        self._chord_capture = None
        self._kb_capture_started = False
        for name in ("main_pedal_thread", "keyboard_thread", "button_device_thread"):
            t = self._get_thread(name)
            if t is not None:
                try:
                    t.cancel_capture()
                except Exception:
                    logger.debug("failed to cancel capture on %s", name, exc_info=True)
        if key is not None and key in self._bind_buttons:
            self._bind_buttons[key].set_configuring(False)

    def cancel_configuring(self) -> None:
        """Abort any active capture / armed unassign (e.g. drawer closed)."""
        if self._configuring_key is not None:
            self._stop_configuring()
        if self._unassign_armed:
            self._disarm_unassign()
        if self._pedal_configuring:
            self._stop_pedal_config()

    # Button binding: polling (QTimer, main thread)

    def _poll_bindings(self) -> None:
        try:
            if self._configuring_key is not None:
                if self._configuring_mode == "chord":
                    self._poll_chord_capture()
                else:
                    self._poll_capture()
            if self._pedal_configuring:
                self._poll_pedal_config()
            self._poll_held_glow()
            self._poll_pedal_status()
            self._sync_gap_level()
        except Exception:
            logger.debug("binding poll failed", exc_info=True)

    def _poll_capture(self) -> None:
        key = self._configuring_key
        binding: dict | None = None

        pt = self._get_thread("main_pedal_thread")
        if pt is not None:
            with pt.data._lock:
                ev = pt.data.capture_event
            if ev is not None:
                ev = pt.consume_capture()
            if isinstance(ev, tuple) and len(ev) >= 3 and ev[0] == "joystick":
                _, guid, code = ev[:3]
                label = ev[3] if len(ev) > 3 else f"button {code}"
                device_name = ev[4] if len(ev) > 4 else ""
                binding = {
                    "source": "joystick",
                    "device_guid": guid,
                    "device_name": device_name,
                    "label": label,
                    "code": code,
                }

        if binding is None:
            bt = self._get_thread("button_device_thread")
            if bt is not None:
                with bt.data._lock:
                    ev = bt.data.capture_event
                if ev is not None:
                    ev = bt.consume_capture()
                if isinstance(ev, tuple) and len(ev) >= 3 and ev[0] == "button_device":
                    _, vid_pid, button_id = ev[:3]
                    label = ev[3] if len(ev) > 3 else f"button {button_id}"
                    device_name = ev[4] if len(ev) > 4 else ""
                    binding = {
                        "source": "button_device",
                        "vid_pid": vid_pid,
                        "device_name": device_name,
                        "label": label,
                        "button_id": button_id,
                    }

        if binding is None:
            kb = self._get_thread("keyboard_thread")
            if kb is not None:
                with kb.data._lock:
                    ev = kb.data.capture_event
                    kb_active = kb.data.capture_active
                if ev is not None:
                    key_name = kb.consume_capture()
                    if key_name:
                        binding = {"source": "keyboard", "code": key_name}
                elif self._kb_capture_started and not kb_active:
                    # Esc pressed: keyboard hook cleared its capture flag.
                    self._stop_configuring()
                    return

        if binding is not None and key is not None:
            self._finish_capture(key, binding)

    def _poll_chord_capture(self) -> None:
        key = self._configuring_key
        session = self._chord_capture
        if key is None or session is None:
            return
        bindings: list[dict] = []
        for name in ("main_pedal_thread", "button_device_thread", "keyboard_thread"):
            t = self._get_thread(name)
            if t is None:
                continue
            with t.data._lock:
                active = bool(getattr(t.data, "capture_active", False))
                bindings.extend(getattr(t.data, "capture_held_bindings", ()))
            if name == "keyboard_thread" and self._kb_capture_started and not active:
                self._stop_configuring()
                return
        update = session.update(
            time.monotonic(), ChordCaptureSession.input_map(bindings)
        )
        button = self._bind_buttons[key]
        if update.chord is not None:
            self._finish_capture(key, update.chord)
            return
        if update.error:
            text = tr(
                "settings.chord_too_many"
                if update.error == "too_many"
                else "settings.chord_changed"
            )
        elif update.preview:
            text = " + ".join(
                self._single_binding_display(member) for member in update.preview
            )
            if update.ready:
                text = tr("settings.chord_release", keys=text)
        else:
            text = tr("settings.chord_listening")
        button.set_live_text(text)
        button.setToolTip(text)

    def _finish_capture(self, key: str, binding: dict) -> None:
        self._stop_configuring()
        self._steal_duplicates(binding, except_key=key)
        self._set(key, binding)
        # Keep the blue highlight off, and CC actions suppressed, until the
        # freshly assigned input is physically released.
        self._glow_suppress.add(key)
        pt = self._get_thread("main_pedal_thread")
        if pt is not None:
            try:
                pt.set_capture_guard(binding)
            except Exception:
                logger.debug("failed to set capture guard", exc_info=True)
        self._refresh_bind_button(key)

    def _steal_duplicates(self, binding: dict, *, except_key: str) -> None:
        """Move the input if it was bound to another action: one input, one action."""
        if not binding_members(binding):
            return
        for other in _BIND_KEYS:
            if other == except_key:
                continue
            existing = getattr(self._settings, other)
            if bindings_conflict(binding, existing):
                setattr(self._settings, other, None)
                logger.info("binding moved: %s unassigned", other)
                if other in self._bind_buttons:
                    self._refresh_bind_button(other)

    @staticmethod
    def _binding_signature(b: dict | None) -> tuple | None:
        return binding_signature(b)

    def _poll_held_glow(self) -> None:
        # Skip while the drawer is collapsed or the window is hidden.
        if not self.isVisible() or self.width() < 10:
            return
        for key, btn in self._bind_buttons.items():
            if key == self._configuring_key:
                continue
            raw = getattr(self._settings, key)
            if migrate_binding(raw) is None:
                btn.set_held(False)
                continue
            held = resolve_held(raw)
            if key in self._glow_suppress:
                if held:
                    btn.set_held(False)
                    continue
                self._glow_suppress.discard(key)
            btn.set_held(held)

    @staticmethod
    def _get_thread(name: str):
        try:
            return registry.get_thread(name)
        except KeyError:
            return None
        except Exception:
            logger.debug("registry lookup failed for %s", name, exc_info=True)
            return None

    def _on_acc_toggled(self, checked: bool) -> None:
        if checked:
            self.chk_acc.blockSignals(True)
            self.chk_acc.setChecked(False)
            self.chk_acc.blockSignals(False)
            self._show_confirm(
                tr("settings.acc_confirm_title"),
                tr("settings.acc_confirm_body"),
                on_confirm=lambda: (
                    self.chk_acc.blockSignals(True),
                    self.chk_acc.setChecked(True),
                    self.chk_acc.blockSignals(False),
                    self._set("acc_enabled", True),
                    # Only on confirm: declining must not leave the gap row behind.
                    self._set_row_visible(self._acc_gap_row, True),
                ),
            )
        else:
            self._set("acc_enabled", False)
            self._set_row_visible(self._acc_gap_row, False)

    def _on_aeb_toggled(self, checked: bool) -> None:
        if checked:
            self.chk_aeb.blockSignals(True)
            self.chk_aeb.setChecked(False)
            self.chk_aeb.blockSignals(False)
            self._show_confirm(
                tr("settings.aeb_confirm_title"),
                tr("settings.aeb_confirm_body"),
                on_confirm=lambda: (
                    self.chk_aeb.blockSignals(True),
                    self.chk_aeb.setChecked(True),
                    self.chk_aeb.blockSignals(False),
                    self._set("AEB_enabled", True),
                    self._set_aeb_sound_rows_visible(True),
                ),
            )
        else:
            self._set("AEB_enabled", False)
            self._set_aeb_sound_rows_visible(False)

    def _set_aeb_sound_rows_visible(self, visible: bool) -> None:
        for row in self._aeb_sound_rows:
            self._set_row_visible(row, visible)

    def _on_aeb_sound_changed(self, label: str) -> None:
        for canonical in warning_sounds.SOUND_LABELS:
            if label == self._sound_display(canonical):
                self._set("aeb_sound", canonical)
                return

    def _on_aeb_volume_changed(self, value) -> None:
        self._set("aeb_sound_volume", warning_sounds.clamp_volume_pct(value))

    def _on_aeb_test_clicked(self) -> None:
        # Commit a volume still being typed, so the test plays what was entered.
        le = self.ent_aeb_volume
        if le.text().strip() != str(le._mc_last_good[0]):
            le.returnPressed.emit()
        self._aeb_test.trigger()

    def _on_contribute_toggled(self, checked: bool) -> None:
        """Ticking opens the consent prompt; the setting only moves on accept."""
        if not checked:
            self._set("aeb_contribute", False)
            return
        self._check_contribute(False)
        self._show_consent(
            on_accept=lambda include_screenshot: (
                self._check_contribute(True),
                self._set("aeb_capture_screenshots", bool(include_screenshot)),
                self._set("aeb_contribute_consent_version", CONSENT_VERSION),
                self._set("aeb_contribute", True),
            ),
        )

    def _check_contribute(self, checked: bool) -> None:
        """Move the box without re-entering the toggle handler."""
        self.chk_contribute.blockSignals(True)
        self.chk_contribute.setChecked(checked)
        self.chk_contribute.blockSignals(False)

    # Section 4 – One‑Pedal‑Drive

    def _build_one_pedal_drive(self) -> None:
        s = self._settings
        p = self._inner

        self._spacer(8)
        new_section_header(p, self._r(), tr("settings.opd"))

        new_label(p, self._r(0), 0, tr("settings.opd_mode"))
        self.chk_opd = new_checkbutton(
            p, self._r(), 1, bool(s.opd_mode_variable),
            callback=self._on_opd_toggled,
        )

        # Conditional rows (visible only when OPD is on) ---
        self._opd_cond_start = self._row

        self.ent_offset, _, _ = self._field_with_subtext(
            tr("settings.offset"),
            lambda c, r, col: new_entry(
                c, r, col,
                value=s.offset_variable, value_type=float,
                minimum=0.0, maximum=0.5,
                callback=lambda v: self._set("offset_variable", v),
            ),
            tr("settings.offset_subtext"),
        )

        self.ent_max_brake, _, _ = self._field_with_subtext(
            tr("settings.max_opd_brake"),
            lambda c, r, col: new_entry(
                c, r, col,
                value=s.max_opd_brake_variable, value_type=float,
                minimum=0.0, maximum=0.5,
                callback=lambda v: self._set("max_opd_brake_variable", v),
            ),
            tr("settings.max_opd_brake_subtext"),
        )

        self._opd_cond_end = self._row

        # Always‑visible rows ---
        new_label(p, self._r(0), 0, tr("settings.gas_exponent"))
        self.ent_gas_exp = new_entry(
            p, self._r(), 1,
            value=s.gas_exponent_variable if s.gas_exponent_variable else 2.0,
            value_type=float, minimum=0.8, maximum=2.5,
            callback=lambda v: self._set("gas_exponent_variable", v),
        )

        new_label(p, self._r(0), 0, tr("settings.brake_exponent"))
        self.ent_brake_exp = new_entry(
            p, self._r(), 1,
            value=s.brake_exponent_variable if s.brake_exponent_variable else 2.0,
            value_type=float, minimum=0.8, maximum=2.5,
            callback=lambda v: self._set("brake_exponent_variable", v),
        )

        new_label(p, self._r(0), 0, tr("settings.weight_brake"))
        self.chk_weight_adj = new_checkbutton(
            p, self._r(), 1, s.weight_adjustment,
            callback=lambda v: self._set("weight_adjustment", v),
        )

        self.chk_auto_neutral, _, _ = self._field_with_subtext(
            tr("settings.auto_neutral"),
            lambda c, r, col: new_checkbutton(
                c, r, col, s.auto_neutral,
                callback=lambda v: self._set("auto_neutral", v),
            ),
            tr("settings.auto_neutral_subtext"),
        )

        # Apply conditional visibility
        for r in range(self._opd_cond_start, self._opd_cond_end):
            self._set_row_visible(r, bool(s.opd_mode_variable))

    def _on_opd_toggled(self, checked: bool) -> None:
        self._set("opd_mode_variable", int(checked))
        for r in range(self._opd_cond_start, self._opd_cond_end):
            self._set_row_visible(r, checked)

    # Section 5 – Footer / Credits

    def _build_footer(self) -> None:
        p = self._inner

        self._spacer(8)

        cred_header = QLabel(tr("settings.libraries"))
        cred_header.setObjectName("creditLabel")
        cred_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._grid.addWidget(cred_header, self._r(), 0, 1, 2)

        for lib in [
            "SCSController - mogaika",
            "pygame - pygame",
            "Truck telemetry - Dreagonmon",
        ]:
            lbl = QLabel(lib)
            lbl.setObjectName("creditLabel")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._grid.addWidget(lbl, self._r(), 0, 1, 2)

        # Reinstall SDK
        btn_sdk = QPushButton(tr("settings.reinstall_sdk"))
        btn_sdk.setObjectName("reinstallButton")
        btn_sdk.clicked.connect(self._reinstall_sdk)
        self._grid.addWidget(btn_sdk, self._r(), 0, 1, 2)

        # Reset row: button + subtext in one container (same tight spacing as _field_with_subtext).
        reset_container = QWidget()
        reset_container.setObjectName("resetContainer")
        reset_container.setStyleSheet("QWidget#resetContainer { background: transparent; }")
        reset_grid = QGridLayout(reset_container)
        reset_grid.setContentsMargins(0, 0, 0, 0)
        reset_grid.setVerticalSpacing(SUBTEXT_GAP_TOP)

        self._reset_btn = QPushButton(tr("settings.reset_all"))
        self._reset_btn.setObjectName("dangerButton")
        self._reset_btn.clicked.connect(self._on_reset_click)
        reset_grid.addWidget(self._reset_btn, 0, 0, 1, 2)

        new_subtext(
            reset_container, 1, 0, tr("settings.reset_restart"), col_span=2
        )

        self._grid.addWidget(reset_container, self._r(), 0, 1, 2)

    def _reinstall_sdk(self) -> None:
        """Confirm, then force a fresh re-download of every SDK DLL."""
        self._show_confirm(
            tr("settings.reinstall_title"),
            tr("settings.reinstall_body"),
            on_confirm=self._do_reinstall_sdk,
        )

    def _do_reinstall_sdk(self) -> None:
        from core.sdk_installer import GameApplyResult, start_reinstall

        # SDK worker callback; PopupWindow.emit is thread-safe onto the GUI thread.
        def _on_done(results: list["GameApplyResult"]) -> None:
            if not results:
                PopupWindow.emit(
                    tr("settings.sdk_reinstall"),
                    tr("settings.sdk_no_game"),
                    "n",
                    duration_ms=5000,
                )
                return
            unsupported = [r for r in results if r.unsupported]
            if unsupported:
                detail = "; ".join(
                    f"{r.game_type.upper()}: {r.unsupported_reason}" for r in unsupported
                )
                PopupWindow.emit(
                    tr("settings.sdk_unsupported"),
                    tr("settings.sdk_unsupported_body", detail=detail),
                    "e",
                    duration_ms=12000,
                )
            # One game can be unsupported while the other installs fine.
            rest = [r for r in results if not r.unsupported]
            if not rest:
                return
            failed = [r for r in rest if not r.success]
            if failed:
                games = ", ".join(r.game_type.upper() for r in failed)
                PopupWindow.emit(
                    tr("settings.sdk_failed"),
                    tr("settings.sdk_failed_games", games=games),
                    "w",
                    duration_ms=7000,
                )
            else:
                games = ", ".join(r.game_type.upper() for r in rest)
                PopupWindow.emit(
                    tr("settings.sdk_reinstalled"),
                    tr("settings.sdk_reinstalled_body", games=games),
                    "c",
                    duration_ms=7000,
                )

        try:
            start_reinstall(_on_done)
        except Exception:
            logger.exception("failed to start SDK reinstall")
            PopupWindow.emit(
                tr("settings.sdk_failed"),
                tr("settings.sdk_start_failed"),
                "e",
                duration_ms=10000,
            )

    def _on_reset_click(self) -> None:
        if self._reset_armed:
            self._reset_armed = False
            self._reset_btn.setText(tr("settings.reset_all"))
            self._on_reset()
        else:
            self._reset_armed = True
            self._reset_btn.setText(tr("settings.reset_confirm"))
            QTimer.singleShot(3000, self._disarm_reset)

    def _disarm_reset(self) -> None:
        self._reset_armed = False
        self._reset_btn.setText(tr("settings.reset_all"))

    # Utilities

    def _on_hide_links(self) -> None:
        """Hide the Patreon/YouTube buttons and persist the preference."""
        self._btn_patreon.hide()
        self._btn_youtube.hide()
        self._hide_btn.hide()
        self._set("hide_button_action", True)

    def _show_maintenance(self) -> None:
        show_maintenance(self.window())

    def _launch_updater(self) -> None:
        """Launch updater.exe beside install root, or updater.py in dev (best-effort)."""
        if getattr(sys, "frozen", False):
            install_root = os.path.dirname(os.path.abspath(sys.executable))
        else:
            install_root = _PROJECT_ROOT
        exe = os.path.join(install_root, "updater", "updater.exe")
        script = os.path.join(install_root, "updater", "updater.py")
        try:
            if os.path.exists(exe):
                subprocess.Popen([exe], cwd=install_root)
            elif os.path.exists(script):
                subprocess.Popen([sys.executable, script], cwd=install_root)
            else:
                logger.warning("updater not found at %s", exe)
        except Exception:
            logger.exception("failed to launch updater")

    def set_update_available(self, available: bool) -> None:
        """Green-tint the update-button icon + label (and update its tooltip) when a newer build is
        available, signalling the update without a popup. Driven by the window poll from the
        cached update check; idempotent, no         network."""
        if self._update_available == available:
            return
        self._update_available = available
        self._render_update_icon(UPDATE_TINT if available else None)
        self._update_text_lbl.setStyleSheet(
            f"color: {UPDATE_TINT if available else 'white'}; "
            "background: transparent; font-size: 12px;"
        )
        self._btn_update.setToolTip(
            tr("settings.update_available")
            if available
            else tr("settings.update_locked_tooltip")
        )

    def _render_update_icon(self, color: str | None) -> None:
        """Repaint the update-button icon. color=None keeps the asset's own
        white stroke; a hex string re-tints the stroke (red when pending)."""
        from PySide6.QtCore import QByteArray
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtSvg import QSvgRenderer

        path = os.path.join(_PROJECT_ROOT, "ui/main_window/assets/cloud-download.svg")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                svg = fh.read()
        except OSError:
            return
        if color:
            svg = svg.replace('stroke="#ffffff"', f'stroke="{color}"')
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pix = QPixmap(QSize(16, 16))
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        renderer.render(painter)
        painter.end()
        self._update_icon_lbl.setPixmap(pix)

    def _set(self, key: str, value: Any) -> None:
        """Update a settings field and persist."""
        setattr(self._settings, key, value)
        self._on_save()

    def _set_row_visible(self, row: int, visible: bool) -> None:
        for col in range(self._grid.columnCount()):
            item = self._grid.itemAtPosition(row, col)
            if item and item.widget():
                item.widget().setVisible(visible)
        # Clear row minimum height when hidden so setRowMinimumHeight does not leave a blank gap.
        if visible:
            if row in self._hidden_row_heights:
                self._grid.setRowMinimumHeight(row, self._hidden_row_heights.pop(row))
        else:
            self._hidden_row_heights.setdefault(row, self._grid.rowMinimumHeight(row))
            self._grid.setRowMinimumHeight(row, 0)

    # Bulk‑load  (called once after config load to sync widgets → values)

    def apply_settings(self, s: "Settings") -> None:
        """Push every settings value into the corresponding widget."""
        self._settings = s

        # Inputs
        if self._pedal_configuring:
            self._stop_pedal_config()
        self._refresh_pedal_widgets()

        # Program settings
        self.chk_brakedeadzone.setChecked(s.brakedeadzone_variable)
        self.refresh_autostart_availability()
        self.ent_polling.setText(str(s.polling_rate))
        self.chk_hazards.setChecked(s.hazards_variable)
        self.chk_autodisable.setChecked(s.autodisable_hazards)
        self._set_row_visible(self._hazard_auto_row, s.hazards_variable)
        self.chk_hill_assist.setChecked(s.hill_assist)
        self.chk_live_bar.setChecked(s.bar_variable)
        self.opt_language.setCurrentText(tr(f"language.{get_language()}"))
        self.chk_notify_updates.setChecked(s.notify_for_updates)
        self.opt_channel.setCurrentText(s.update_channel.capitalize())
        self._preview_subtext.setVisible(s.update_channel.lower() == "preview")

        # Cruise control
        self._update_seg_style(s.cc_mode)
        if self._configuring_key is not None:
            self._stop_configuring()
        self._glow_suppress.clear()
        for key in self._bind_buttons:
            self._refresh_bind_button(key)
        # Keep persisted values numeric; add units only in UI display.
        self.refresh_speed_unit()
        self.chk_autospeedlimit.setChecked(s.autospeedlimit_variable)
        self.chk_autospeedtarget.setChecked(s.autospeedtarget_variable)
        self.chk_hold_reset.setChecked(s.long_press_reset)
        self.chk_show_speed.setChecked(s.show_cc_ui)
        self.opt_scaling.setCurrentText(str(s.cc_panel_scaling) if s.cc_panel_scaling else "100%")

        self.opt_accel_style.blockSignals(True)
        self.opt_accel_style.setCurrentText(
            self._accent_display(resolve_profile(s.cc_accel_profile).label)
        )
        self.opt_accel_style.blockSignals(False)
        self._set_row_visible(self._accel_style_row, self._is_cruise_mode(s.cc_mode))

        self.chk_acc.blockSignals(True)
        self.chk_acc.setChecked(bool(s.acc_enabled))
        self.chk_acc.blockSignals(False)

        self.opt_acc_gap.blockSignals(True)
        self.opt_acc_gap.setCurrentText(self._gap_level_label(s.acc_gap_level))
        self.opt_acc_gap.blockSignals(False)
        self._set_row_visible(self._acc_gap_row, bool(s.acc_enabled))

        self.chk_aeb.blockSignals(True)
        self.chk_aeb.setChecked(s.AEB_enabled)
        self.chk_aeb.blockSignals(False)

        self.opt_aeb_sound.blockSignals(True)
        self.opt_aeb_sound.setCurrentText(
            self._sound_display(warning_sounds.resolve(s.aeb_sound).label)
        )
        self.opt_aeb_sound.blockSignals(False)
        volume = warning_sounds.clamp_volume_pct(s.aeb_sound_volume)
        self.ent_aeb_volume.blockSignals(True)
        self.ent_aeb_volume.setText(str(volume))
        self.ent_aeb_volume.blockSignals(False)
        self.ent_aeb_volume._mc_last_good[0] = volume
        self._set_aeb_sound_rows_visible(bool(s.AEB_enabled))

        # OPD
        self.chk_opd.setChecked(bool(s.opd_mode_variable))
        self.ent_offset.setText(str(s.offset_variable))
        self.ent_max_brake.setText(str(s.max_opd_brake_variable))
        self.ent_gas_exp.setText(str(s.gas_exponent_variable if s.gas_exponent_variable else 2.0))
        self.ent_brake_exp.setText(str(s.brake_exponent_variable if s.brake_exponent_variable else 2.0))
        self.chk_weight_adj.setChecked(s.weight_adjustment)
        self.chk_auto_neutral.setChecked(s.auto_neutral)

        for r in range(self._opd_cond_start, self._opd_cond_end):
            self._set_row_visible(r, bool(s.opd_mode_variable))
