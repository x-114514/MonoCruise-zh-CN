# Input binding format

Bindings live in `config.json` / `Settings`. `migrate_binding()` upgrades legacy
values; `resolve_held()` / `binding_state()` read live state.

| Form | Meaning |
| --- | --- |
| `null` | Unassigned |
| int (legacy) | Joystick button on configured pedal device |
| str (legacy) | Keyboard key name (e.g. `"A"`) |
| `{"source":"joystick","device_guid", "code", ...}` | Button or hat: hat virtual index = `button_count + hat_idx*4 + dir` (dir 0..3 = up/right/down/left) |
| `{"source":"keyboard","code"}` | Key name |
| `{"source":"button_device","vid_pid","button_id"}` | HID report bit: `button_id = byte_index*8 + bit_index`. Only Button-page bits from the report descriptor count; see `core/button_device_thread/README.md` |
| `{"source":"chord","members":[...]}` | Two or three single-input members that must be held together |

Public helpers: `binding_display_name`, `keyboard_is_pressed`, `resolve_press_count`.

## Chords

Chords contain two or three ordinary single-input structures and may mix keyboard,
joystick button/hat, and HID button members. Nested, duplicate, undersized, and
oversized chords are invalid and behave as unbound. Signatures are order-independent.

Any input may be shared by several MonoCruise bindings. Actions are evaluated
independently: if `A+B` and `A+C` are assigned and all three inputs are held,
both complete chords activate. Ctrl, Shift, and Alt participate in chords but
cannot be bound alone. Inputs remain passive: hooks do not suppress them and no
synthetic key or button is sent, so a game continues to receive the same inputs.

The main pedal thread qualifies a chord after every member has remained held for
80 ms. Qualification publishes one short-press count; holding longer does not
repeat it. Releasing any member or losing its device state resets the gate. The
existing long-press actions start timing when the chord qualifies. Chord actions
do not use member press counts because separate device edges do not prove that
the inputs overlapped.

## Press counts, not levels

`resolve_held()` returns a level. Every consumer of it polls on its own clock,
and at `polling_rate` 10 that clock is 100 ms, which is longer than a tap. The
level alone therefore loses fast presses.

`resolve_press_count(binding)` returns a monotonic count of presses from the
source that actually sees the edges, or `None` for sources that cannot count:

| Source | Counter | Why it is exact |
| --- | --- | --- |
| `button_device` | `ButtonDeviceThread.data.button_press_counts` | Ticks at 100 Hz and drains every HID report; counts debounced press edges |
| `keyboard` | `KeyboardThread.data.key_press_counts` | Counts from the OS hook, so no poll rate is involved. Auto-repeat is ignored, and only keys currently bound to a CC button are watched |
| `joystick` | none (`None`) | pygame exposes a level; edges would need SDL button events, and hats have none |

`main_pedal_thread` consumes these deltas into `cc_button_press_counts`, keyed by
binding name, and falls back to its own edge detection when the source returns
`None`. `cruise_control_thread` fires one short press per counted press. A count
that goes backwards means the source restarted and consumers resync rather than
replay.
