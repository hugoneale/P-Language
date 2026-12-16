# Changelog

## Unreleased

- **oP, Motion P-Type** (the thirteenth sister). Easing curves, springs and choreographies (`anim`, `track`, `play`) that compile to
  integer-only core P on `lib/op.p`. Retargeting a moving value is smooth and springs keep their velocity. `p op FILE` expands the
  sugar for the self-hosted compiler. See [docs/MOTION.md](docs/MOTION.md).

## 1.0.0 (2026-12-16)

The first numbered release of P-Type and its twelve sister languages.

**Language**
- **Compact P-Type.** Infix expressions (`x = a + b * c`), calls (`f(a, b)`), indexing (`s[i]`,
  `s.u32[i]`), typed buffer parameters (`t:buf64`), compound assignment (`+=` and friends),
  compact conditions (`if i * i u> n`, `while i < n`), one-line exits (`if i >= n break`), untyped
  parameters default to i64. Lowered by the preprocessor to the core form, so the verifier and
  every safety rule are unchanged. Old and new forms mix freely.
- The benchmark kernels in compact form are **33 % fewer tokens than C** and 12 % fewer characters
  (`tools/token_count.py`).
- `p version`.

**Sister languages** (from 0.9): tP, sP, xP, qP, dP, mP, nP, aP, cP, wP, uP, gP, each with its own
spectral colour. See [docs/FAMILY.md](docs/FAMILY.md).

**Compiler**
- Call-aware register split is now on by default; the accumulator rewrite assigns parameters
  directly; constant stores go straight to memory.
- New options, measured and left off: loop rotation, loop alignment, 32-byte branch padding.
- Geometric-mean gap to gcc -O2 on the six benchmark kernels: 1.44x in 0.9, **1.39x** now.

**Tests**: new `tests/test_compact.py` (860 randomised checks against an independent model of the
arithmetic). 15 suites in `tests/run_all.sh`.

## 0.9 (merged 2026-12-16)

The P-Type family: tP, sP, qP, xP syntax; mP, nP, aP, cP, wP, uP libraries; spectral marks;
accumulator recursion, fused loop exits, register sharing.

## Unreleased
- `lib/fx.p`: the FXA and FXB scratch buffers grow from 4 MiB to 9 MiB so a panel can cover a full 1920x1080 frame (needed by the NeOS shell, which blurs maximised windows). Golden frame unchanged.
