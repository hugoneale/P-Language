#!/bin/sh
# Runs every test. The AArch64 tests need qemu-user and gcc-aarch64-linux-gnu; dP browser tests need node and Chrome (skipped if absent).
# The stress test is separate (python3 tests/stress.py 60).
cd "$(dirname "$0")/.." || exit 1
fail=0
for t in test_core test_float test_std test_docs test_dp test_ppm test_report test_std2 test_p7 test_selfhost test_fx test_family test_motion test_opt test_compact; do
for t in test_core test_float test_std test_docs test_dp test_ppm test_report test_std2 test_p7 test_selfhost test_fx test_family test_opt test_compact test_kernel_hw; do
  printf '%-12s ' "$t"; if python3 tests/$t.py > /tmp/$t.log 2>&1; then tail -1 /tmp/$t.log; else echo FAILED; tail -5 /tmp/$t.log; fail=1; fi
done
if command -v qemu-aarch64 >/dev/null 2>&1; then printf '%-12s ' test_a64; if python3 tests/test_a64.py > /tmp/test_a64.log 2>&1; then tail -1 /tmp/test_a64.log; else echo FAILED; tail -5 /tmp/test_a64.log; fail=1; fi; else echo "test_a64     SKIPPED (no qemu-aarch64)"; fi
exit $fail
