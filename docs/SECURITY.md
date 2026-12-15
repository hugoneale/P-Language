# Security model

## What is guaranteed (and how it was checked)
| property | mechanism | evidence |
|---|---|---|
| No out-of-bounds read or write | every `ld`/`st`/`slice` is checked against the buffer length, in the VM and in native code; elided only when the backend proves it from loop shape | benchmark: P-Type traps where C prints garbage or segfaults, `tests/test_core.py`, stress section D |
| No use of uninitialised or mistyped values | verifier tracks a type per slot at every point; reads of undefined slots are rejected | `tests/test_core.py`, stress A-D |
| No integer-divide faults, no undefined behaviour | divide by zero **traps**; INT_MIN / -1 is defined; shifts mask the count; arithmetic wraps; floats follow IEEE with canonical NaN | VM vs x86 vs AArch64 equality tests |
| No stack overflow crash | native code checks the stack pointer against a limit in every function that calls; exceeding it traps | `forever` test on x86 and AArch64 |
| No ambient authority | host functions need capabilities (`!io.log`). A function may only call functions whose capabilities are a subset of its own; checked by the verifier, re-checked at load | capability tests; `ppm` refuses packages that use more than the project allows |
| Hostile binaries cannot crash the loader | decode+verify turns any malformed input into a rejection | stress B: 48,000 mutated binaries in one run, 0 unclean outcomes |
| Hostile source cannot crash the compiler | parser wrapper turns any internal error into a PError | stress A: 2.4 million random inputs in one run, 0 failures |
| Supply chain | hash-pinned lock file, immutable versions, capability gate at install | `tests/test_ppm.py` |

A *trap* is a clean fault: `ud2` on x86-64, `brk` on AArch64, a `PTrap` in the VM. It is never memory corruption.

## What is not guaranteed
- **Availability.** Programs may loop forever or trap. The VM has a fuel limit; native code does not.
- **Side channels.** Not analysed. `std.mem.eq` has no data-dependent branch, but the compiler gives no constant-time guarantee in general.
- **The host.** The verifier is the only trusted component of the compiler path, but the loader, the host functions you provide and the OS are yours to secure. In particular the native back ends map writable and executable memory, which a hardened loader should split into write-then-protect.
- **The verifier itself.** It is about 250 lines and heavily fuzzed, but not formally proved. One real bug was found and fixed this release by the stress harness: the verifier accepted a block with two `else` lines, which crashed native code generation (it could not have corrupted memory, but it is the kind of bug that matters). A machine-checked proof of the verifier is on the roadmap.
- **dP in a browser** inherits the browser's security model; dP handlers can only call P-Type functions that have no buffers and no capabilities.

## How to report or test
Run `python3 tests/stress.py 60` (60 seconds per section). Any failing input is saved in `/tmp/stress_fail_N.bin` for replay.
