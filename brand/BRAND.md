# P-Type brand: light refracted through water

![P-Type logo](p-type-logo.png)

**The idea.** On the floor of a pool, moving water bends sunlight into a shifting web of bright
lines, called caustics. Glass splits white light into a rainbow. The P-Type mark is both: a glass
P full of caustic light, throwing spectral rays into the dark. It stands for what the language does:
it takes plain source and focuses it into exact machine code, and through dP it lets NeOS
draw with light.

**The mark is rendered by P-Type itself.** `brand/src/logo.p` is a P-Type program that uses the
same effects library as NeOS (`lib/fx.p`). The self-hosted compiler builds it, and its output
is the PNG. The letter is a signed distance field with a watery wobble. Inside are two caustic
fields, the rim is lit, and the rays are dispersed, with red on one edge and violet on the
other. `python3 brand/src/make_brand.py` rebuilds every brand image, including the animated
mark (`docs/img/p-type-mark.gif`).

## Name

- The language: **P-Type** (wordmark: `/type` under the mark, or `P/type` on one line).
- The design language: **P-Type (dP)**, short form **dP**.
- Files: `.p` for P-Type, `.dp` for dP.

## Colours

| role | colour | use |
|---|---|---|
| Night | `#05060D` | backgrounds; the mark always sits on near-black |
| Glass | `#111832` | cards, panels, terminals (with a 1 px white edge at 8 % to 45 %) |
| Ice | `#EEF2FF` | text |
| Caustic cyan | `#7FDCFF` | the primary accent: links, highlights, P-Type in charts |
| Coral | `#FF6B8B` | errors and bad results only |
| Spectrum | `#FF5C7A → #FFD23F → #5DFF9B → #7FDCFF → #7D6BFF → #D36BFF` | rules, rays, never as flat fills |

## Type

Inter (Display Medium for the wordmark, Regular with wide tracking for "PROGRAMMING LANGUAGE"),
JetBrains Mono for code. Both are open-source (SIL OFL).

## Files

| file | what |
|---|---|
| `p-type-logo.png` | mark, `/type` and PROGRAMMING LANGUAGE, 1024 x 1024 |
| `p-type-mark.png`, `p-type-mark-256.png` | the glass P alone |
| `p-type-glyph.png`, `favicon.png` | small sizes for headers and tabs |
| `../docs/img/p-type-banner.png` | the GitHub banner |
| `reference/caustic-p-concept.png` | the concept image Hugo supplied |
| `src/logo.p`, `src/make_brand.py` | the sources: change the mark by changing the program |

## The family colours

Each sister language takes one colour from the spectrum the P splits light into. Only the small
prefix letter is coloured; the P is always the same glass P. The source of truth is
[`family.json`](family.json), and `python3 brand/src/make_family.py` draws every mark
(`brand/family/<id>.png`, `-128.png`, a swatch) and the family sheet (`docs/img/family.png`).

| | | | |
|---|---|---|---|
| cP `#FF4D6D` | mP `#FF7A45` | sP `#FFA62B` | qP `#FFD23F` |
| uP `#C6F432` | tP `#5DFF9B` | xP `#2EF2C4` | wP `#7FDCFF` |
| nP `#4D9BFF` | gP `#6F6BFF` | aP `#A86BFF` | dP `#E86BFF` |

P-Type Core is ice (`#EEF2FF`). Specialist extensions are shown in grey until they are built.
