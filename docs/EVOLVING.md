# Evolving P-Type: how to change the language when NeOS teaches you something

P-Type is built so the language can move. The rules that make this cheap:

1. **The semantics live in one small place.** `compiler/pcore.py`: parser, verifier, VM. Backends must agree with the VM; the tests enforce it.
2. **New surface syntax is almost always a translation block.** Add a form to `ppre.py` (line-based, before parsing) or `expand_sugar` in `pcore.py` (after tokenising). It expands to existing IR, so the verifier and backends do not change and no new trust is added. `get`/`put`, `switch`, `table` and `for` were all added this way.
3. **A new core operation touches five places, each with a test.** Checklist:

| step | file | test that must pass |
|---|---|---|
| name in `ALUS` (and `UNARY` if one operand); semantics in `alu()` | `pcore.py` | `tests/test_core.py` |
| encoding: free opcode slots after `ALU0` (currently room for about 2 more ALU ops before `IF0`; widen the table if you need more) | `pcore.py` | encode/decode round trip in `test_core` |
| x86-64 instruction | `px86.py` | VM-vs-native in `test_core`, `test_float` style tests |
| AArch64 instruction | `pa64.py` | `tests/test_a64.py` (QEMU) |
| optimiser: is it pure? can it be folded? | `popt.py` | stress section C |
| JS bridge for dP (if usable from the UI) | `pjs.py` | `tests/test_dp.py` |
| add the op to the random program generator | `tests/test_core.py` `gen_prog` | `tests/stress.py` |

4. **A new type is the expensive change.** Floats avoided it by living in `i64` slots. A real second scalar type (say `i32`) touches the verifier, both backends and the optimiser; do it only if a benchmark or NeOS driver cannot be written without it.
5. **A new back end** is a new file with one function, `compile_module(mod, info, ...)`, plus a test that runs every VM test through it (see how `test_a64.py` reuses the same cases). RISC-V is the next one: copy `pa64.py`, change the encodings.
6. **Never skip the stress run.** `python3 tests/stress.py 60` after any change to the parser, verifier or a backend. It found the double-`else` verifier hole in this release.

## Change process that works
Write the failing test first (a program or a doc snippet with `;; expect`), make the VM do it, then the backends, then the optimiser, then docs. `tests/test_docs.py` runs every code block in `docs/`, so the docs cannot drift from the compiler. Version the language by git tag; `PTH1` binaries carry a magic number (`PTH1`) that changes with any binary-format change.

## Known gaps NeOS will probably hit, in a sensible order
| gap | sketch |
|---|---|
| RISC-V, wasm back ends | new back end file, same tests |
| Heap / allocation | an `arena` standard module over a caller-provided `buf`; no language change |
| Read-only data sections | `table` is a branch tree today; add a data segment to PTH1 and an `ldr` op |
| Pointers to structs, linked data | indices into a `buf` today; a checked "handle" type if that becomes painful |
| Threads, atomics, interrupts | capability-gated primitives; needs a memory-model decision |
| Inline assembly / privileged ops for the kernel | host capabilities (`!cpu.csr`) implemented by the loader, so the verifier still sees only core P-Type |
| SIMD | vector ops in the IR, vectorising pass; biggest speed lever for matmul/sha |
| Proof of the verifier | port the verifier rules to a proof assistant; it is ~250 lines |
| dP: images, animation, text wrapping, grid | extend `dp.py`; HTML output already passes unknown CSS through |
