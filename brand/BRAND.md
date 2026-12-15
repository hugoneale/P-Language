# P brand

Three colours, one shape.

| Role | Name | Hex | Use |
|---|---|---|---|
| Background | Ink | `#0D1117` | page, app icon, code blocks |
| Primary | Mint | `#3DF2C8` | the P, links, headings, success, primary buttons |
| Secondary | Coral | `#FF6B4A` | the dot, one accent per screen, warnings, the second button |

Text on Ink is `#E6EDF3`, which is Ink lightened by 90 percent, not a fourth brand colour.

## The mark
An open, rounded **P** drawn with one stroke (64 units wide on a 512 grid) and a **coral dot** in the bowl: the pith, the centre of a thing. The dot is always the only coral on the mark. The stem, bowl and dot sit on a square grid so the mark reads at 16 px.

Files: `p-logo.svg` (app icon on Ink), `p-mark.svg` (transparent, for light or dark pages), `p-wordmark.svg` (mark + name + tagline), `favicon.svg`. PNG exports are provided.

## Layout structure (used by the site, docs and dP defaults)
- 8 px spacing grid; paddings are 8, 16, 24.
- One column, max width 720 px for text; cards use radius 16 and background `#161B22` (Ink + 6 percent white).
- One primary action (Mint) and at most one secondary action (Coral) per view.
- Typeface: Inter, falling back to the system sans-serif. Code in the system monospace.
- dP ships these as defaults: `--bg`, `--fg`, `--primary`, `--secondary`.
