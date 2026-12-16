"""Collect a simultaneous 2–3 input chord from live capture snapshots."""

from __future__ import annotations

from dataclasses import dataclass, field

from core.input_bindings import (
    CHORD_MAX_MEMBERS,
    binding_signature,
    is_chord_binding,
    make_chord,
)


@dataclass(frozen=True)
class CaptureUpdate:
    preview: tuple[dict, ...] = ()
    ready: bool = False
    chord: dict | None = None
    error: str | None = None


@dataclass
class ChordCaptureSession:
    preview_hold_s: float = 0.08
    _baseline: set[tuple] | None = None
    _suppressed: set[tuple] = field(default_factory=set)
    _active: tuple[tuple, ...] = ()
    _started_at: float | None = None
    _releasing: tuple[tuple, ...] = ()
    _captured: dict[tuple, dict] = field(default_factory=dict)
    _invalid: bool = False
    _error: str | None = None

    def update(self, now: float, inputs: dict[tuple, dict]) -> CaptureUpdate:
        current = set(inputs)
        if self._baseline is None:
            self._baseline = set(current)
            self._suppressed = set(current)
            return CaptureUpdate()
        self._suppressed &= current
        eligible = current - self._suppressed

        if self._releasing:
            if not eligible:
                released = self._releasing
                chord = self._chord_from(released)
                self._reset_cycle()
                return CaptureUpdate(chord=chord)
            if eligible <= set(self._releasing):
                return CaptureUpdate(
                    preview=tuple(self._captured[key] for key in self._releasing),
                    ready=True,
                )
            self._invalidate("changed_during_release")

        if self._invalid:
            if not eligible:
                self._invalid = False
                self._error = None
            return CaptureUpdate(error=self._error)
        if len(eligible) > CHORD_MAX_MEMBERS:
            self._invalidate("too_many")
            return CaptureUpdate(error=self._error)

        active = set(self._active)
        if eligible != active:
            if eligible < active:
                if (
                    len(active) >= 2
                    and self._started_at is not None
                    and now - self._started_at + 1e-12 >= self.preview_hold_s
                ):
                    self._releasing = self._active
                    if not eligible:
                        released = self._releasing
                        chord = self._chord_from(released)
                        self._reset_cycle()
                        return CaptureUpdate(chord=chord)
                    return CaptureUpdate(
                        preview=tuple(self._captured[key] for key in self._active),
                        ready=True,
                    )
                active = eligible
            else:
                active = eligible
            self._active = tuple(sorted(active, key=self._sort_key))
            self._started_at = now if active else None
            self._captured.update({key: dict(inputs[key]) for key in active})

        if not active:
            return CaptureUpdate()
        ready = (
            len(active) >= 2
            and self._started_at is not None
            and now - self._started_at + 1e-12 >= self.preview_hold_s
        )
        return CaptureUpdate(
            preview=tuple(self._captured[key] for key in self._active),
            ready=ready,
        )

    def _chord_from(self, keys: tuple[tuple, ...]) -> dict | None:
        return make_chord([self._captured[key] for key in keys])

    @staticmethod
    def _sort_key(signature: tuple) -> tuple:
        priority = {"keyboard": 0, "button_device": 1, "joystick": 2}
        return priority.get(signature[0], 9), repr(signature)

    def _invalidate(self, reason: str) -> None:
        self._invalid = True
        self._error = reason
        self._active = ()
        self._started_at = None
        self._releasing = ()
        self._captured.clear()

    def _reset_cycle(self) -> None:
        self._active = ()
        self._started_at = None
        self._releasing = ()
        self._invalid = False
        self._error = None

    @staticmethod
    def input_map(bindings: object) -> dict[tuple, dict]:
        result: dict[tuple, dict] = {}
        for binding in bindings or ():
            signature = binding_signature(binding)
            if signature is not None and not is_chord_binding(binding):
                result[signature] = dict(binding)
        return result

