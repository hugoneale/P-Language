# P-Type Calculator

A small desktop/mobile-friendly calculator demonstrating a real application built with P-Type and dP.

## Build and run

From the repository root on Linux with Python 3.11+:

```sh
bin/p check examples/calculator.p
bin/p test examples/calculator.p
bin/p dp examples/calculator.p -o calculator.html
```

Open `calculator.html` in a browser. The HTML output is self-contained; it does not need a framework, network access, or a development server.

## What is implemented in P-Type

The numerical operations live in ordinary P-Type functions in `examples/calculator.p`: IEEE-754 double addition, subtraction, multiplication, division, square root, negation, absolute value, percentage, reciprocal and square. The functions ending in `_f64` use dP's documented float bridge, which converts JavaScript numbers to P-Type f64 bit patterns and back. The dP view only handles input, state and presentation.

The tP tests exercise the P-Type functions directly and compare exact IEEE-754 result bits. This makes the demo a useful cross-check of the language's float support as well as an app.

## Current limitations exposed by this application

- **Formatting:** P-Type's standard library currently has unsigned integer decimal parsing/writing, but no general-purpose f64-to-string formatter. The UI currently uses dP's JavaScript `str()` for display. This is a host/UI convenience, not a P-Type formatting implementation.
- **Editing input:** dP's small script language has no string slicing API, so a polished backspace implementation needs a string helper or a dedicated input buffer. The current demo leaves that as a follow-up rather than pretending it works.
- **Scientific functions:** the core float ALU supplies basic arithmetic and square root, but not trigonometric, logarithmic, exponential, power, rounding, or constants as standard functions. Those can be added as a tested P-Type math library; they do not require changing the verifier or binary format.
- **Errors:** IEEE-754 division by zero produces infinity/NaN at the P-Type level, as specified. The UI deliberately guards the common zero-divisor case before calling it. Domain errors such as square root of a negative value produce NaN.
- **Keyboard and accessibility:** dP can emit browser HTML, but its current documentation describes a limited accessibility model and no keyboard event/keypad abstraction beyond basic event hooks. A production app should add keyboard shortcuts, labelled controls, focus management, and screen-reader testing.
- **Native GUI:** dP currently produces HTML and SVG. It does not yet provide a complete cross-platform native widget toolkit. A native desktop shell would need a host integration layer or a separate NeOS GUI runtime.

## Suggested language roadmap from this experiment

1. Add a tested `std.float` module: `to_string`, `parse`, `pow`, `sin`, `cos`, `tan`, `log`, `exp`, `round`, `floor`, `ceil`, and `is_finite`.
2. Add safe string operations for `buf` values: append, slice, compare, trim, and format. Keep allocation caller-owned (arena or output buffer) so the language's memory model stays explicit.
3. Add first-class keyboard events, semantic labels/roles, focus control and accessibility metadata to dP.
4. Add robust clipboard and locale-aware number formatting/parsing behind explicit dP or host capabilities.
5. Add a native GUI backend for dP, or document a stable host ABI for embedding dP/P-Type applications in desktop shells.
6. Add a real app packaging/deployment story (icons, assets, install metadata, signing, update strategy).

## Scope

This is intentionally a compact four-function scientific/basic calculator proof-of-concept, not a full replacement for a mature desktop calculator. It demonstrates the P-to-dP bridge and gives concrete evidence for where the language ecosystem needs work.
