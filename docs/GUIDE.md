# P-Type user guide

## 1. Install
P-Type is a Python reference toolchain today (`v4/`): `python3 bin/p`. Native x86-64 runs on Linux; AArch64 output runs under QEMU or on ARM hardware; the VM runs anywhere Python does.

## 2. Hello, compute
```p
fn triangle n:i64 -> i64
  t = 0
  for i 1 n
    t = add t i
  end
  ret t
endfn
;; expect triangle 5 => 10
```
```
p check hello.p
p run hello.p triangle 100
p run hello.p triangle 100 --target x86_64
p build hello.p -o hello.pbin
p load hello.pbin triangle 100
```
Buffers on the command line: `s:text` or `hex:00ff10`.

## 3. The pipeline
`text -> parse -> verify -> optimise -> verify -> PTH1 binary -> decode -> verify -> VM | x86-64 | AArch64`.
Verification is the only gate. A binary is re-verified by whoever loads it, so you do not have to trust the compiler or the sender.

## 4. Data in and out
P-Type has no allocation. The host passes buffers; functions read and write them.

```p
fn fill_ramp out:buf
  n = len out
  for i 0 n
    st8 out i i
  end
endfn

fn sum_buf s:buf -> i64
  t = 0
  n = len s
  for i 0 n
    c = ld8 s i
    t = add t c
  end
  ret t
endfn
;; expect sum_buf s:ab => 195
```
Return several results by writing them into a buf (`st64 out 0 a`, `st64 out 1 b`).

## 5. Calling P-Type from Rust or C (native)
Parameters arrive in the System V registers: `i64` in one register, `buf` in two (pointer, length). A function `fn f s:buf n:i64 -> i64` is `extern "C" fn(*const u8, usize, i64) -> i64`. Load the code into executable memory (`mmap` with PROT_EXEC), patch each function's stack limit (see `compile_module.patches`), and call. On AArch64 the same holds with `x0..x5`.

## 6. Host functions and capabilities
Declare what the host offers with `import`, and what each function may use with `!cap`. The host binds import names to real functions when it links; the loader grants a capability set. Anything not granted makes `verify(mod, grant)` refuse the module. The VM takes a dict of Python callables; native x86-64 takes addresses (`host_addr`).

## 7. Limits and safety knobs
| Limit | Value |
|---|---|
| live values per function | 24 (buf in the first 10) |
| parameter slots | 6 (buf = 2) |
| VM fuel | `run_vm(..., fuel=N)` stops runaway loops |
| VM call depth | `depth_limit` |
| native stack | per-task limit patched into each function that calls |

## 8. Tools
| Command | Purpose |
|---|---|
| `python3 tests/test_core.py` | language tests: VM vs native on hundreds of cases, 600-program fuzz, SHA-256 known answer, rejections, capabilities |
| `python3 test_a64.py` | the same checks for AArch64 under QEMU |
| `python3 tests/test_docs.py` | compiles and runs every example in these docs |
| `python3 tests/stress.py 60` | hyper stress: parser soup, binary mutation, optimiser and verifier soundness |
| `python3 compiler/ptune.py` | self-tuner (genetic search over compiler settings per function) |

## 9. Troubleshooting
- `REJECTED: line N: ...`: the verifier is precise and names the value. Fix that line only.
- A trap with no message in native code means a bounds check, a divide by zero, or the stack limit failed; run the same call in the VM (`p run`) to get the reason.
- Slow loop: put the bound in a variable made from `len`, keep it unchanged in the loop; see the playbook performance rules.
