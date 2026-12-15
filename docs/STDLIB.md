# Standard library (`use std.NAME`)

All functions are ordinary P-Type, verified, bounds-checked, tested against Python on random inputs on both the VM and native x86-64 (`tests/test_std.py`). Only what you call is compiled in.

| module | function | does |
|---|---|---|
| `std.mem` | `fill dst v` | set every byte |
| | `zero dst` | set every byte to 0 |
| | `copy dst src -> n` | copy `min(len dst, len src)` bytes, returns the count |
| | `eq a b -> 0/1` | same length and same bytes (constant time in the data) |
| | `find s v -> i` | index of the first byte equal to `v`, or -1 |
| | `sum s -> n` | sum of bytes |
| `std.math` | `gcd a b` | greatest common divisor (unsigned) |
| | `isqrt n` | floor square root, correct up to 2^64-1 |
| | `powmod b e m` | `b**e mod m`, needs `0 < m < 2^32` |
| | `ilog2 n` | floor log2, traps for 0 |
| | `clamp x lo hi` | signed clamp |
| | `fabs x` | absolute value of an f64 |
| `std.str` | `parse_dec s -> v` | unsigned decimal, -1 for empty or non-digits or overflow |
| | `write_dec dst v -> n` | write decimal digits, returns the count, traps if `dst` is too small |
| `std.hash` | `fnv1a s` | 64-bit FNV-1a |
| | `crc32 s` | CRC-32 (IEEE), equals zlib |
| | `adler32 s` | Adler-32, equals zlib |
| `std.sort` | `sort_u64 a` | in-place unsigned sort of the u64 elements of `a` |
| `std.arena` | `init a`, `alloc a n -> offset`, `used a`, `reset a` | bump allocator inside a buffer; returns a byte offset (take it with `slice a off n`), -28 when full |
| `std.vec` | `init push pop get set find count cap` | fixed-capacity vector of i64; `push` returns 0 or -28; `pop`/`get` trap when empty or out of range |
| `std.hashmap` | `init put get has count` | open addressing, i64 to i64, keeps load under 3/4, `put` returns 0 or -28; no deletion yet |
| `std.ring` | `init push pop count cap` | byte ring buffer; `push` 0 or -28, `pop` byte or -1 |
| `std.bitset` | `set clear test count` | bits in the words of a buffer; out-of-range traps |

Usage is `call alias.name args`, for example `h = call hash.crc32 data`.

## Not in the library yet
SHA-256 (it exists as a benchmark kernel in `examples/bench3.p`, not yet packaged), a heap (arenas and fixed containers replace it), string formatting beyond decimal, time, I/O. I/O is by capability: the host provides `import log.print buf -> i64 !io.log` style functions; NeOS will provide the real ones.
