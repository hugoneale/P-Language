# oP: Motion P-Type

oP is the animation sister of P-Type. It exists so that every change on screen, a window opening, a menu sliding in, one
screen handing over to the next, is a *motion* with a start, an end and a curve, instead of a jump. The syntax is a front end
for core P-Type, so the verifier sees ordinary integer code, and the runtime (`lib/op.p`) uses no floating point and no GPU:
it runs from the first instruction of a kernel and builds with the self-hosted compiler.

```text
use motion                                   ; pulls in lib/op.p

spring snappy stiffness 220 damping 26       ; presets, checked at compile time
motion glide ease out_quint 320

anim open_window y0                          ; compiles to: fn anim_open_window now y0
  track win_y from y0 to 0 spring snappy
  track win_a from 0 to 255 ease out_cubic 220
  track icon[4] from 0 to 255 motion glide after 60 stagger 40
endanim

play open_window now 80                      ; start it at time `now`
tick now                                     ; every frame
y = value win_y                              ; the current value as a whole number
busy = moving                                ; 0 when everything has come to rest: stop redrawing
```

## What makes it fluid

* **Retargeting.** A `track` with no `from` starts at the value the slot has *right now*. Start a motion while another one on
  the same slot is still running and the new one takes over from where the old one got to: no jump.
* **Springs keep their velocity.** Retarget a spring in flight and it carries its speed into the new target. A window that is
  dragged, dropped and grabbed again never stops dead and restarts.
* **Time is an argument.** `tick now` is the only thing that moves anything. The same sequence of times gives the same numbers on every
  machine, springs are integrated in fixed 2 ms steps (so a slow frame does not change the path), and a recording is repeatable.
* **Rest is exact.** Every tween and spring ends on exactly its target value, then the slot goes idle.

## Reference

| form | meaning |
|---|---|
| `slot NAME [N]` | name an animated value, or an array of N (tracks create slots on first use; 128 in all) |
| `spring NAME stiffness K damping C` | mass 1. Critical damping is `C = 2*sqrt(K)`; below that it bounces |
| `motion NAME ease KIND MS` | a reusable ease and duration |
| `anim NAME [PARAM ...]` / `endanim` | a choreography, at most 5 parameters besides the time |
| `track NAME[N\|var] [from A] to B ...` | `[N]` animates every entry of an array, `[var]` just one (declare the array with `slot NAME[N]` first); `spring S`, `ease KIND MS` or `motion M`; then `after MS` and `stagger MS` (arrays only) |
| `play NAME NOW [ARG ...]` | start it |
| `tick NOW`, `set NAME V`, `stop NAME` | advance the clock, jump a slot, freeze a slot |
| `x = value NAME[i]`, `x = moving [NAME]` | read back |

Values and times are whole numbers (pixels, 0..255 alpha, milliseconds); `A`, `B`, `MS` may be numbers or variables. Underneath,
values are 16.16 fixed point and `lib/op.p` also offers `mo_lerp`, `mo_rgb` (colour mix) and `mo_ease` for hand-written use.

Easing curves: `linear`, `smooth` (smootherstep), `elastic`, `bounce`, and `in_`, `out_`, `inout_` of `quad`, `cubic`, `quint`,
`sine`, `expo`, `back`. `out_quint` is the default feel for UI: fast start, long soft landing.

## Using it without the Python front end

`bin/p op FILE.p -o OUT.p` writes the expanded core P text. That is what the self-hosted compiler (`bootstrap/pc-x86_64`) reads, so
a kernel can use oP:

```sh
bin/p op shell/motion.p -o build/motion.p && cat build/motion.p kernel.p | bootstrap/pc-x86_64 > kernel.bin
```

## Checked at compile time

Unknown ease or spring, a zero or huge duration, a stiffness of 0, an anim with no track, a stagger on a single slot, running
out of slots, and reading a slot that was never declared are all refused with a message that names the fix. Tests:
`tests/test_motion.py` (53 checks) and the tP tests in `examples/family/op.p`.

## Following a moving target

`mo_follow slot px k c now` is for values that change every frame under your hand, such as a window that is dragged, snapped or
resized. Call it once per frame with the target: nothing happens while the target is the same, and when it changes the slot
springs to the new target from its current position and velocity.
