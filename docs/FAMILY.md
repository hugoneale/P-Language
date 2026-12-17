# The P-Type family

<p align="center"><img src="img/family.png" alt="The thirteen sister languages of P-Type, each with its own spectral colour" width="100%"></p>

P-Type is one language with thirteen sisters. Each sister is a front end for one kind of work, and
all of them compile to the same verified P-Type binary. That means a test written in tP, a driver
written in sP and an AI model written in aP all link together, run under the same verifier and
the same capability rules, and need no glue code between them.

## The colour rule

The caustic P splits light into a spectrum. Each sister language takes one colour from that
spectrum, and **only its small prefix letter carries it**: the `a` in aP is violet, the `t` in tP
is green, and the P is always the same glass P. The marks are drawn by
[`brand/src/make_family.py`](../brand/src/make_family.py) from
[`brand/family.json`](../brand/family.json), which is the single source for every name, colour and
status on this page.

| colour | hex | language |
|---|---|---|
| <img src="../brand/family/swatch-cP.png" width="14" alt=""> red | `#FF4D6D` | cP Compute |
| <img src="../brand/family/swatch-mP.png" width="14" alt=""> orange | `#FF7A45` | mP Media |
| <img src="../brand/family/swatch-sP.png" width="14" alt=""> amber | `#FFA62B` | sP System |
| <img src="../brand/family/swatch-qP.png" width="14" alt=""> gold | `#FFD23F` | qP Query |
| <img src="../brand/family/swatch-uP.png" width="14" alt=""> lime | `#C6F432` | uP User |
| <img src="../brand/family/swatch-tP.png" width="14" alt=""> green | `#5DFF9B` | tP Test |
| <img src="../brand/family/swatch-xP.png" width="14" alt=""> teal | `#2EF2C4` | xP Shell |
| <img src="../brand/family/swatch-wP.png" width="14" alt=""> cyan | `#7FDCFF` | wP Web |
| <img src="../brand/family/swatch-nP.png" width="14" alt=""> blue | `#4D9BFF` | nP Network |
| <img src="../brand/family/swatch-gP.png" width="14" alt=""> indigo | `#6F6BFF` | gP General |
| <img src="../brand/family/swatch-aP.png" width="14" alt=""> violet | `#A86BFF` | aP AI |
| <img src="../brand/family/swatch-dP.png" width="14" alt=""> magenta | `#E86BFF` | dP Design |
| <img src="../brand/family/swatch-oP.png" width="14" alt=""> rose | `#FF6BB5` | oP Motion |

P-Type Core itself is ice white (`#EEF2FF`), the colour of the glass.

## Two kinds of sister

- **Language sisters** add syntax. The preprocessor turns it into plain P-Type before the
  verifier sees it, so they cannot weaken any safety rule. These are tP, sP, qP, xP, dP and oP.
- **Library sisters** are P-Type libraries with a fixed interface: mP, nP, aP, cP, wP, uP and
  gP. Every one is written in core P-Type and builds with the self-hosted compiler, so each runs
  in a kernel as easily as in an app.

Everything on this page is checked by `tests/test_family.py` (45 checks) and the tP tests in
[`examples/family/lib_tests.p`](../examples/family/lib_tests.p).

---

## <img src="../brand/family/tP-128.png" height="44" alt="tP"> Test P-Type

Tests, fuzz targets and benchmarks written next to the code they check.

```text
test gcd_known
  g = call gcd 48 18
  expect eq g 6
endtest

fuzz mix 2000          ; 2,000 inputs, VM and native code must agree on every one
bench mix_1m           ; timed natively, best of 5
  ...
endbench
```

`bin/p test FILE [--bench]` runs every test twice, in the VM and as native code, each in its own
process. A fuzz target is run with edge values and random values, and the VM and the native
code must give the same answer or trap the same way. A trap counts as a failure. The exit code
is 1 if anything failed, so it drops straight into CI. Example:
[`examples/family/tp.p`](../examples/family/tp.p).

## <img src="../brand/family/sP-128.png" height="44" alt="sP"> System P-Type

Describe a device once, and the compiler checks every register access against the map.

```text
device COM1 port 0x3f8
  reg DATA 0 1
  reg LSR 5 1 ro
end

device TIMER mmio 0xfee00000 0x400
  reg INITIAL 0x380 4
  reg EOI 0xb0 4 wo
end

fn uart_put c:i64 !hw
  loop
    s = rd COM1.LSR
    ...
  wr COM1.DATA c
```

The compiler refuses a register that is misaligned, runs past the device, or overlaps another;
a write to a read-only register; a read of a write-only one; and an unknown device or register.
Accesses lower to `mmio` loads and stores or to port I/O, so they still need `!hw`. Example:
[`examples/family/sp.p`](../examples/family/sp.p).

## <img src="../brand/family/xP-128.png" height="44" alt="xP"> Shell P-Type

Scripts without ceremony. Top-level statements run in order, `say` prints text and `print`
prints a number. Declarations work as usual.

```text
say "first ten Fibonacci numbers:"
for i 0 10
  f = call fib i
  print f
end
```

`bin/p x script.xp` wraps the statements in a `main` with `!os`, compiles them natively and
runs them. Example: [`examples/family/xp.xp`](../examples/family/xp.xp).

## <img src="../brand/family/qP-128.png" height="44" alt="qP"> Query P-Type

Queries over arrays of structs, each compiled to one bounds-checked loop.

```text
x = query sum t App.ram_mb where App.cpu ge 50 and App.flags eq 1
x = query count t App where App.ram_mb gt 500
x = query first t App where App.cpu lt 5      ; index, or -1
```

Aggregates are `count`, `sum`, `min`, `max` and `first`. The test in
[`examples/family/qp.p`](../examples/family/qp.p) checks every query against a hand-written loop.

## <img src="../brand/family/dP-128.png" height="44" alt="dP"> Design P-Type

Interfaces, glass, frost, Aero, liquid glass and caustic light. dP pages compile to HTML and CSS
(`bin/p dp`), and the same materials are drawn natively by [`lib/fx.p`](../lib/fx.p), the renderer
written in P-Type, from the first frame of boot. See [dP.md](dP.md) and
[dP-effects.md](dP-effects.md).

## <img src="../brand/family/mP-128.png" height="44" alt="mP"> Media P-Type

Sound synthesis in integer arithmetic, so it runs before the FPU is set up.
[`lib/mp.p`](../lib/mp.p) has a sine table, voices with an attack and an exponential decay, a
saturating mix, a feedback echo and a WAV writer.

<img src="img/mp-chime.png" alt="Waveform of the NeOS boot chime" width="100%">

[`examples/family/chime.p`](../examples/family/chime.p) builds the NeOS boot chime: a rising
major ninth with shimmer partials and an echo tail. Listen:
[neos-boot-chime.wav](img/neos-boot-chime.wav). The two compilers produce the same file, byte for
byte.

## <img src="../brand/family/nP-128.png" height="44" alt="nP"> Network P-Type

Packets at the byte level, with no allocation. [`lib/np.p`](../lib/np.p) has big-endian fields,
the internet checksum (RFC 1071), CRC-32, IPv4 header building and checking, and UDP with the
pseudo-header checksum. A short or corrupted packet is dropped; nothing reads past the buffer.
The test checks the output against Python's `zlib.crc32` and an independent checksum.

## <img src="../brand/family/aP-128.png" height="44" alt="aP"> AI P-Type

Inference with fixed-point tensors (Q16.16) whose shapes are checked on every operation.
[`lib/ap.p`](../lib/ap.p) has `ap_matmul`, `ap_bias`, `ap_relu` and `ap_argmax`. A matrix
multiply with mismatched shapes traps, in the VM and natively, instead of reading the wrong
memory. [`examples/family/xor.p`](../examples/family/xor.p) is a two-layer network that computes
XOR exactly.

## <img src="../brand/family/cP-128.png" height="44" alt="cP"> Compute P-Type

Dense numeric kernels: dot product, axpy, prefix sum, element-wise add and a three-tap stencil,
in [`lib/cp.p`](../lib/cp.p). For more speed, the Python back ends offer the bulk SIMD forms
(`vadd32` and friends) and threads (`spawn`/`join`, see [`examples/p7.p`](../examples/p7.p)).

## <img src="../brand/family/wP-128.png" height="44" alt="wP"> Web P-Type

HTTP/1.1 with no allocation: [`lib/wp.p`](../lib/wp.p) parses a request line and headers in place
and returns offsets into the buffer, so nothing is copied. It reports a complete request, a need
for more bytes, or a malformed request (answer 400). `wp_status` writes the response head.
Pages come from dP.

## <img src="../brand/family/uP-128.png" height="44" alt="uP"> User P-Type

The life of a NeOS app as a checked state machine: NEW, READY, RUNNING, PAUSED, STOPPED.
[`lib/up.p`](../lib/up.p) traps on a transition the lifecycle does not allow, so a bad move shows
up as a crash in testing instead of a half-started app in front of the user. It also counts
launches.

**uW, the widget logic of uP** ([`lib/uw.p`](../lib/uw.p)): everything an app window needs that is not
pixels. Apps register hit regions while they draw (`uw_hit_add`) and a click asks which one is on top
(`uw_hit_at`); a bounds-checked line editor (`uw_edit`); list selection and scroll (`uw_list_key`,
`uw_scroll_to`); decimal and fixed-point number text (`uw_utoa`, `uw_itoa`, `uw_qtoa`, `uw_atoi`); and
byte-string helpers (`uw_eq`, `uw_copy`, `uw_find`). NeOS builds its apps on it
([`docs/APPS.md`](https://github.com/hugoneale/NeOS/blob/main/docs/APPS.md) there).

## <img src="../brand/family/gP-128.png" height="44" alt="gP"> General P-Type

General-purpose apps on the standard library in [`std/`](../std): strings, vectors, hash maps,
sorting, arenas, ring buffers and maths. See [STDLIB.md](STDLIB.md).

---

## Specialist extensions (planned)

hP Hardware, rP Robotics, vP Visual (3D), fP Functional, eP Embedded, pP Physics, kP Crypto and
lP Logic are specified but **not built yet**. They will be optional modules, never part of a
standard install. In the family sheet they are shown in grey until they exist.

## How this relates to the PLS 1.0 draft

Hugo's draft specification ("P-Type Family Specification, Version 1.0") was the input for this
page. Where the repository differs, it is on purpose:

- **gP is General, as in the draft.** The roadmap had used gP for the graphics layer. That layer
  is now part of dP (the renderer in `lib/fx.p`), and 3D will be vP when it is built.
- **One verifier, no separate IR yet.** The draft describes a typed intermediate representation
  shared by every front end. Today the shared form is verified P-Type itself: every sister
  lowers to it, and the verifier is the one gate. A richer IR is only worth adding when a sister
  needs something P-Type cannot express.
- **No GPU back end yet.** The draft lists one. Glass is rendered on the CPU; the GPU design is in
  [dP-effects.md](dP-effects.md).
- **Compatibility levels.** PLS-Core maps to what the verifier enforces now (types, bounds,
  capabilities, defined behaviour). PLS-Extended maps to `!hw`, `!thread` and `!os`.
  PLS-Specialist (tensor shapes, register maps) is enforced by aP and sP as described above.

## <img src="../brand/family/oP-128.png" height="44" alt="oP"> Motion P-Type

Fluid animation: easing curves, springs and choreographies, all integer maths so they run in a kernel.

```text
use motion
spring snappy stiffness 220 damping 26
anim open_window y0
  track win_y from y0 to 0 spring snappy
  track win_a from 0 to 255 ease out_cubic 220
endanim
play open_window now 80
```

A track with no `from` starts from where the value is now, and a spring keeps its velocity when it is retargeted, so a
change of mind turns round smoothly. Time is passed in (`tick now`), so animations are deterministic and testable. Full
reference: [`MOTION.md`](MOTION.md). Example: [`examples/family/op.p`](../examples/family/op.p).

---

## aP-LM and aP-RX (integer models in P-Type)

See [AP-LM.md](AP-LM.md): `lib/lm.p` runs a Qwen2-architecture language model with 4-bit weights, `lib/rx.p` runs the NeOS Reflex Engine's JEPA-style model, both integer-only so the self-hosted compiler builds them.
