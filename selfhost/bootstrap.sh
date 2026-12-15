#!/bin/sh
# Rebuild the P-Type compiler from its own source with nothing but the committed seed binary.
# Needs: an x86-64 Linux kernel and a shell. No C compiler, no assembler, no Python.
set -e
cd "$(dirname "$0")/.."
SEED=bootstrap/pc-x86_64
./$SEED < selfhost/pc.p > /tmp/pc-stage2 && chmod +x /tmp/pc-stage2
/tmp/pc-stage2 < selfhost/pc.p > /tmp/pc-stage3
cmp /tmp/pc-stage2 /tmp/pc-stage3
cmp $SEED /tmp/pc-stage2
echo "fixpoint: seed == stage2 == stage3 ($(wc -c < /tmp/pc-stage3) bytes)"
