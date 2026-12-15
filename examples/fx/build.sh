#!/bin/sh
# Builds the dP effects demo twice from the same P-Type sources, with nothing but the self-hosted compiler:
#   fx-demo     a Linux program: frame number on stdin, PPM image on stdout
#   fx-boot.bin a bootable kernel that draws the same frame straight onto the screen
# Usage: examples/fx/build.sh && echo 0 | ./fx-demo > frame.ppm
#        qemu-system-x86_64 -kernel fx-boot.bin -m 256 -debugcon stdio
set -e
cd "$(dirname "$0")/../.."
PC=bootstrap/pc-x86_64
cat lib/fx.p examples/fx/texts.p examples/fx/scene.p examples/fx/demo_linux.p | $PC > fx-demo && chmod +x fx-demo
cat examples/fx/bare.p lib/fx.p examples/fx/texts.p examples/fx/scene.p examples/fx/boot_main.p | $PC > fx-boot.bin
echo "built fx-demo ($(wc -c < fx-demo) bytes) and fx-boot.bin ($(wc -c < fx-boot.bin) bytes)"
