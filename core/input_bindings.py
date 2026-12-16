"""Resolve Settings bindings to held state. Formats: see INPUT_BINDINGS.md."""

from __future__ import annotations

import logging
import re

from core.thread_management.registry import registry

logger = logging.getLogger(__name__)

CHORD_SOURCE = "chord"
CHORD_MIN_MEMBERS = 2
CHORD_MAX_MEMBERS = 3
_MODIFIER_KEYS = frozenset(
    {
        "shift", "leftshift", "rightshift",
        "ctrl", "control", "leftctrl", "rightctrl",
        "alt", "leftalt", "rightalt",
    }
)
_UNSUPPORTED_KEYS = frozenset({"win", "windows", "leftwin", "rightwin"})

_keyboard_available = False
_kb = None

try:
    import keyboard as _kb_module
    _kb = _kb_module
    _keyboard_available = True
except Exception:
    pass


def joystick_guid_vid_pid(guid: str) -> str | None:
    """'vvvv:pppp' from an SDL joystick GUID, or None for a name-based GUID."""
    try:
        if len(guid) < 20:
            return None
        vid = int(guid[10:12] + guid[8:10], 16)
        pid = int(guid[18:20] + guid[16:18], 16)
    except (TypeError, ValueError):
        return None
    if not vid and not pid:
        return None
    return f"{vid:04x}:{pid:04x}"


def migrate_binding(raw: object) -> dict | None:
    """Legacy int/str to structured dict; dict with source unchanged."""
    if raw is None:
        return None
    if isinstance(raw, dict) and "source" in raw:
        return raw
    if isinstance(raw, int):
        # Legacy: bare button index on the configured pedal device.
        from core.settings import Settings  # lazy to avoid circular import at module load
        pedal_guid = Settings.device
        return {
            "source": "joystick",
            "device_guid": pedal_guid,
            "device_name": "",
            "code": raw,
        }
    if isinstance(raw, str):
        # Legacy: keyboard key name.
        return {"source": "keyboard", "code": raw}
    return None


def _single_binding(raw: object) -> dict | None:
    binding = migrate_binding(raw)
    if not binding or binding.get("source") == CHORD_SOURCE:
        return None
    if binding.get("source") not in {"joystick", "keyboard", "button_device"}:
        return None
    return binding


def _single_signature(binding: dict) -> tuple | None:
    source = binding.get("source")
    if source == "joystick":
        guid = binding.get("device_guid")
        code = binding.get("code")
        return (source, guid, code) if guid and code is not None else None
    if source == "keyboard":
        code = str(binding.get("code") or "").strip().casefold()
        return (source, code) if code else None
    if source == "button_device":
        vid_pid = binding.get("vid_pid")
        button_id = binding.get("button_id")
        return (
            (source, vid_pid, button_id)
            if vid_pid and button_id is not None
            else None
        )
    return None


def _is_unsupported_binding(binding: dict) -> bool:
    if binding.get("source") != "keyboard":
        return False
    key = re.sub(r"[^a-z0-9]", "", str(binding.get("code") or "").casefold())
    return key in _UNSUPPORTED_KEYS


def is_modifier_binding(raw: object) -> bool:
    binding = _single_binding(raw)
    if not binding or binding.get("source") != "keyboard":
        return False
    key = re.sub(r"[^a-z0-9]", "", str(binding.get("code") or "").casefold())
    return key in _MODIFIER_KEYS


def chord_members(raw: object) -> tuple[dict, ...] | None:
    """Return validated single-input members, or None for an invalid chord."""
    binding = migrate_binding(raw)
    if not binding or binding.get("source") != CHORD_SOURCE:
        return None
    raw_members = binding.get("members")
    if not isinstance(raw_members, (list, tuple)):
        logger.warning("invalid chord binding: members is not a list")
        return None
    if not CHORD_MIN_MEMBERS <= len(raw_members) <= CHORD_MAX_MEMBERS:
        logger.warning("invalid chord binding: member count %d", len(raw_members))
        return None
    members = tuple(_single_binding(member) for member in raw_members)
    if any(member is None for member in members):
        logger.warning("invalid chord binding: nested or unsupported member")
        return None
    if any(_is_unsupported_binding(member) for member in members if member):
        logger.warning("invalid chord binding: unsupported Windows key")
        return None
    signatures = [_single_signature(member) for member in members if member]
    if any(signature is None for signature in signatures) or len(set(signatures)) != len(signatures):
        logger.warning("invalid chord binding: missing or duplicate member")
        return None
    return members  # type: ignore[return-value]


def is_chord_binding(raw: object) -> bool:
    return chord_members(raw) is not None


def make_chord(members: object) -> dict | None:
    normalized = [
        dict(member) for raw in (members or [])
        if (member := _single_binding(raw)) is not None
    ]
    candidate = {"source": CHORD_SOURCE, "members": normalized}
    return candidate if chord_members(candidate) is not None else None


def binding_members(raw: object) -> tuple[dict, ...]:
    """All physical inputs represented by a binding; invalid values yield none."""
    members = chord_members(raw)
    if members is not None:
        return members
    single = _single_binding(raw)
    return (single,) if single is not None else ()


def binding_signature(raw: object) -> tuple | None:
    """Order-independent identity used for display deduplication and conflicts."""
    binding = migrate_binding(raw)
    if not binding:
        return None
    if binding.get("source") == CHORD_SOURCE:
        members = chord_members(binding)
        if members is None:
            return None
        signatures = [_single_signature(member) for member in members]
        return ("chord", *sorted(signatures, key=repr))  # type: ignore[arg-type]
    return _single_signature(binding)


def ordinary_input_signatures(raw: object) -> frozenset[tuple]:
    """Non-modifier inputs that an action exclusively owns inside MonoCruise."""
    return frozenset(
        signature
        for member in binding_members(raw)
        if not is_modifier_binding(member)
        and (signature := _single_signature(member)) is not None
    )


def bindings_conflict(left: object, right: object) -> bool:
    return bool(ordinary_input_signatures(left) & ordinary_input_signatures(right))


def resolve_held(binding: object) -> bool:
    """True if binding is held; False on error or unassigned."""
    b = migrate_binding(binding)
    if b is None:
        return False
    if b.get("source") == CHORD_SOURCE:
        members = chord_members(b)
        return bool(members) and all(
            binding_state(member) is True for member in members
        )
    source = b.get("source")
    if source == "joystick":
        return _resolve_joystick(b)
    if source == "keyboard":
        return _resolve_keyboard(b)
    if source == "button_device":
        return _resolve_button_device(b)
    return False


def binding_state(binding: object) -> bool | None:
    """Like resolve_held but None until the source device has published state."""
    b = migrate_binding(binding)
    if b is None:
        return False
    if b.get("source") == CHORD_SOURCE:
        members = chord_members(b)
        if members is None:
            return False
        states = [binding_state(member) for member in members]
        if any(state is False for state in states):
            return False
        return True if all(state is True for state in states) else None
    source = b.get("source")
    try:
        if source == "joystick":
            guid = b.get("device_guid")
            code = b.get("code")
            if not guid or code is None:
                return False
            pt = registry.get_thread("main_pedal_thread")
            with pt.data._lock:
                states = pt.data.joystick_button_states.get(guid)
            if not states:
                return None
            return bool(states.get(code, False))
        if source == "keyboard":
            key = b.get("code")
            if not key:
                return False
            if not _keyboard_available or _kb is None:
                return None
            return bool(_kb.is_pressed(key))
        if source == "button_device":
            vid_pid = b.get("vid_pid")
            button_id = b.get("button_id")
            if not vid_pid or button_id is None:
                return False
            bt = registry.get_thread("button_device_thread")
            with bt.data._lock:
                states = bt.data.button_states.get(vid_pid)
            if not states:
                return None
            return bool(states.get(button_id, False))
    except Exception:
        return None
    return False


def resolve_press_count(binding: object) -> int | None:
    """Monotonic press count from the source, or None if it does not count edges.

    Sources that see every edge (HID reports, the keyboard OS hook) count them,
    so a consumer polling slower than a tap lasts still sees the press.
    """
    b = migrate_binding(binding)
    if b is None:
        return None
    if b.get("source") == CHORD_SOURCE:
        return None
    source = b.get("source")
    try:
        if source == "button_device":
            vid_pid = b.get("vid_pid")
            button_id = b.get("button_id")
            if not vid_pid or button_id is None:
                return None
            bt = registry.get_thread("button_device_thread")
            with bt.data._lock:
                counts = bt.data.button_press_counts.get(vid_pid) or {}
            return int(counts.get(button_id, 0))
        if source == "keyboard":
            key = b.get("code")
            if not key:
                return None
            kt = registry.get_thread("keyboard_thread")
            with kt.data._lock:
                counts = dict(kt.data.key_press_counts)
            return int(counts.get(str(key).capitalize(), 0))
    except (KeyError, AttributeError):
        return None
    except Exception:
        logger.debug("failed to resolve press count for %s", source, exc_info=True)
        return None
    return None


def binding_display_name(raw: object) -> str:
    """Display label for UI; prefers stored label."""
    b = migrate_binding(raw)
    if b is None:
        return "None"
    if b.get("source") == CHORD_SOURCE:
        members = chord_members(b)
        if members is None:
            return "None"
        return " + ".join(binding_display_name(member) for member in members)
    label = b.get("label")
    if label:
        return str(label)
    source = b.get("source")
    if source == "joystick":
        return f"button {b.get('code')}"
    if source == "keyboard":
        return str(b.get("code") or "None")
    if source == "button_device":
        return f"button {b.get('button_id')}"
    return "None"


def keyboard_is_pressed(key: str) -> bool:
    """Thread-safe wrapper around keyboard.is_pressed(). Returns False if unavailable."""
    if not _keyboard_available or _kb is None:
        return False
    if not key:
        return False
    try:
        return bool(_kb.is_pressed(key))
    except Exception:
        return False


def _resolve_joystick(binding: dict) -> bool:
    guid = binding.get("device_guid")
    code = binding.get("code")
    if not guid or code is None:
        return False
    try:
        pt = registry.get_thread("main_pedal_thread")
        with pt.data._lock:
            states = pt.data.joystick_button_states.get(guid, {})
        return bool(states.get(code, False))
    except (KeyError, AttributeError):
        return False
    except Exception:
        logger.debug("failed to resolve joystick binding %s/%s", guid, code, exc_info=True)
        return False


def _resolve_keyboard(binding: dict) -> bool:
    key = binding.get("code")
    if not key:
        return False
    return keyboard_is_pressed(key)


def _resolve_button_device(binding: dict) -> bool:
    vid_pid = binding.get("vid_pid")
    button_id = binding.get("button_id")
    if not vid_pid or button_id is None:
        return False
    try:
        bt = registry.get_thread("button_device_thread")
        with bt.data._lock:
            states = bt.data.button_states.get(vid_pid, {})
        return bool(states.get(button_id, False))
    except (KeyError, AttributeError):
        return False
    except Exception:
        logger.debug("failed to resolve button_device binding %s/%s", vid_pid, button_id, exc_info=True)
        return False

