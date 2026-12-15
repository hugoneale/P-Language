# dP effects: blur, frost, Aero, liquid glass and caustic light

![dP effects, rendered by P-Type](img/dp-effects.gif)

Every pixel above is computed by [`lib/fx.p`](../lib/fx.p), about 1,000 lines of core P-Type.
It uses no GPU, no floating point and no library. The same source builds two ways:

| build | what it is | result |
|---|---|---|
| `examples/fx/build.sh` makes `fx-demo` | a Linux program: frame number in, PPM image out | 1024x640 frame in about 0.25 s on one core |
| `examples/fx/build.sh` makes `fx-boot.bin` | a bootable kernel: finds the display on PCI, sets the mode, draws | the same frame on screen, pixel for pixel |

![the same frame, drawn by a bare kernel in QEMU](img/dp-boot.png)

*Above: QEMU screenshot of `fx-boot.bin`. No operating system, BIOS calls or drivers are involved.*

Because the renderer needs only integer instructions, it runs from the first instruction after
boot, before the FPU, SSE or any GPU driver has been set up. NeOS can show glass from its very first frame.

`tests/test_fx.py` checks the reference frame bit for bit. It builds the demo with both the
self-hosted compiler and the optimising Python toolchain and requires identical images. It also
boots the kernel in QEMU and compares the screen pixel for pixel with the Linux render.

## The materials

| material | what the renderer does |
|---|---|
| `blur` | separable box blur with running sums. The cost per pixel stays the same whatever the radius. Two or three passes approach a Gaussian. |
| `frost` | strong blur, then a white veil and per-pixel grain from an integer hash, which stays stable from frame to frame |
| `aero` | blur and a coloured tint, a glossy highlight over the top 45 %, faint diagonal streaks and a 1 px light edge |
| `liquid` | a thick-lens model. Within 28 px of the rim the backdrop is bent toward the centre, by an amount that grows with the square of the depth into the rim. Red, green and blue are sampled at 9/8, 8/8 and 7/8 of the bend, which gives dispersion. A specular rim is brighter on the upper edge. |
| `caustic` | the moving web of light on the floor of a pool. Two warped interference fields are summed, and the light peaks where each field crosses zero. Its hue drifts slowly across the spectrum. |
| shadows, glows | soft drop shadows from the rounded-rect distance field, and radial glows |

Shapes are rounded rectangles with an exact signed distance field in 1/16 px. That gives
anti-aliased edges and lets the shadow and the lens use the same geometry.

## Using them

In P-Type (any target, including bare metal):

```text
call fx_init 1024 640
call fx_rect 50 60 430 300 16          ; where, and the corner radius
call fx_shadow fb 10 22 150            ; offset, spread, darkness
call fxset FX_KIND KIND_AERO
call fxset FX_TINT 0x2f6fd8
call fxset FX_ALPHA 92
call fxset FX_BLUR 10
call fx_panel fb 50 60 430 300
```

In dP, as a style property. The browser output maps it to `backdrop-filter`, and the SVG
snapshot draws an approximation:

```dp
.window { material: aero; radius: 16 }
.panel  { material: frost; blur: 24 }
.dock   { material: liquid; radius: 40 }
.page   { material: caustic }
```

![dP materials in a browser](img/dp-browser.png)

## GPU path (design, not built yet)

NeOS has no GPU driver yet, so the software path above is the one that runs today. Once a GPU
driver exists, each material maps directly onto a compute pass. The software renderer stays as
the boot path and the reference that GPU output is tested against.

| material | GPU pass |
|---|---|
| blur, frost, aero | dual-Kawase down/up-sample blur of the backdrop region (about 4 taps per level), tint and gloss in the final up-sample |
| liquid | one fragment pass: rounded-rect distance gives the rim depth, the bend is computed per pixel, and R/G/B are three samples of the blurred backdrop |
| caustic | one fragment pass with the same two interference fields, in half floats |
| compositing | damage-tracked: only regions under glass that changed are re-blurred. Backdrops of static windows are cached as textures. |

The plan is for the compositor to describe a frame as a list of material rectangles, the same
calls as `fx_panel`, so the GPU backend and the software backend take the same input and their
output can be compared in tests.

## Honest limits

- The software renderer is single-threaded and uses no SIMD yet. A full 1024x640 frame with
  five glass panels takes about 0.25 s, which is fine for a boot screen or a static desktop but
  not yet 60 fps. The next steps are damage tracking, threads (P-Type already has them) and the
  SIMD bulk operations.
- The font is a 5x7 bitmap with capitals only. Real text rendering comes with a font rasteriser.
- The boot demo finds QEMU/Bochs display hardware (PCI 1234:1111). Real hardware needs the GOP
  framebuffer from the boot loader instead.
