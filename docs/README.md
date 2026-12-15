# P-Type documentation

| you are... | read |
|---|---|
| an AI that must write P-Type now | `AI-PROMPT.md` (paste into context, about 1,000 tokens), then `AI-PLAYBOOK.md` (12 tested recipes) |
| a person learning P-Type | `GUIDE.md`, then `LANGUAGE.md` (complete reference) |
| building a UI | `dP.md` |
| using or publishing packages | `PPM.md`, `STDLIB.md` |
| curious why it is fast, safe, AI-friendly | `SMART-COMPILER.md`, `SECURITY.md`, `BENCHMARKS.md`, `GENOME.md` |
| changing the language or compiler | `EVOLVING.md`, `COMPILER-INTERNALS.md` |
| planning NeOS | `NEOS.md` |

Every code block in these files is compiled, and every `;; expect` line is executed on the VM, the optimised VM and native code, by `tests/test_docs.py`.
