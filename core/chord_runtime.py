"""Timing gate for active chords."""

from __future__ import annotations

from dataclasses import dataclass

from core.input_bindings import binding_signature, binding_state, is_chord_binding

CHORD_HOLD_S = 0.08
NO_CHORD = object()


@dataclass(frozen=True)
class ChordSample:
    held: bool = False
    presses: int = 0


class ChordGate:
    """Require every member to stay down before one activation is emitted."""

    def __init__(self, required_hold_s: float = CHORD_HOLD_S) -> None:
        self._required_hold_s = required_hold_s
        self._signature = None
        self._started_at: float | None = None
        self._active = False

    def reset(self) -> None:
        self._signature = None
        self._started_at = None
        self._active = False

    def update(self, now: float, binding: object, state: bool | None) -> ChordSample:
        signature = binding_signature(binding)
        if not is_chord_binding(binding) or signature != self._signature:
            self._signature = signature
            self._started_at = None
            self._active = False
        if state is not True:
            self._started_at = None
            self._active = False
            return ChordSample()
        if self._active:
            return ChordSample(held=True)
        if self._started_at is None:
            self._started_at = now
        if now - self._started_at + 1e-12 < self._required_hold_s:
            return ChordSample()
        self._active = True
        return ChordSample(held=True, presses=1)


def update_chord_button(
    gates: dict[str, ChordGate],
    name: str,
    binding: object,
    now: float,
    press_counts: dict[str, int],
    hold_until: dict[str, float],
    min_hold_s: float,
) -> object:
    """Update an action's chord gate and publish its press latch."""
    if not is_chord_binding(binding):
        return NO_CHORD
    sample = gates.setdefault(name, ChordGate()).update(
        now, binding, binding_state(binding)
    )
    if sample.presses:
        press_counts[name] = press_counts.get(name, 0) + sample.presses
        hold_until[name] = now + min_hold_s
    return sample.held

