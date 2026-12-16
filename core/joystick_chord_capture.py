"""Convert a joystick snapshot into passive chord-capture descriptors."""

from __future__ import annotations

import time

from core.input_bindings import binding_members


def joystick_held_bindings(
    guid: str,
    states: dict[int, bool],
    button_count: int,
    joystick: object,
) -> list[dict]:
    try:
        device_name = joystick.get_name()
    except Exception:
        device_name = ""
    bindings = []
    for code, held in states.items():
        if not held:
            continue
        if code < button_count:
            label = f"button {code}"
        else:
            hat_index, direction_index = divmod(code - button_count, 4)
            direction = ("up", "right", "down", "left")[direction_index]
            label = (
                f"hat {direction}"
                if hat_index == 0
                else f"hat {hat_index} {direction}"
            )
        bindings.append({
            "source": "joystick",
            "device_guid": guid,
            "code": code,
            "label": label,
            "device_name": device_name,
        })
    return bindings


def collect_joystick_button_guids(settings: object, names: tuple[str, ...]) -> set[str]:
    guids: set[str] = set()
    for name in names:
        for member in binding_members(getattr(settings, name, None)):
            if member.get("source") == "joystick" and member.get("device_guid"):
                guids.add(member["device_guid"])
    return guids


class JoystickChordCaptureMixin:
    _CAPTURE_GUARD_TIMEOUT_S = 10.0

    def start_capture(self) -> None:
        """Enable joystick capture mode: next button/hat press publishes an event."""
        self._joy_pool_restart = True
        with self.data._lock:
            self.data.capture_active = True
            self.data.capture_mode = "single"
            self.data.capture_event = None
            self.data.capture_held_bindings = ()
            self.data.joystick_capture_ready = False

    def cancel_capture(self) -> None:
        with self.data._lock:
            self.data.capture_active = False
            self.data.capture_mode = "single"
            self.data.capture_event = None
            self.data.capture_held_bindings = ()
            self.data.joystick_capture_ready = False

    def consume_capture(self) -> tuple | None:
        with self.data._lock:
            event = self.data.capture_event
            self.data.capture_event = None
            self.data.capture_active = False
            self.data.capture_mode = "single"
            self.data.capture_held_bindings = ()
            self.data.joystick_capture_ready = False
            return event

    def set_capture_guard(self, binding: object) -> None:
        self._capture_guard_ts = time.monotonic()
        with self.data._lock:
            self.data.capture_guard = binding

    def start_chord_capture(self) -> None:
        """Continuously publish every connected joystick input for chord recording."""
        self._joy_pool_restart = True
        with self.data._lock:
            self.data.capture_active = True
            self.data.capture_mode = "chord"
            self.data.capture_event = None
            self.data.capture_held_bindings = ()
            self.data.joystick_capture_ready = False

