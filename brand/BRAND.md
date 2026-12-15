# P brand

Three colours, one shape: a faceted, isometric **P**.

| Role | Name | Hex | Use |
|---|---|---|---|
| Background | Paper | `#F7F8FA` | pages, cards sit on it in `#FFFFFF`, graphics |
| Primary | Orange | `#FF7A1A` | the lit faces of the P, links, primary buttons, P's bars in charts |
| Secondary | Slate | `#1B2230` | the shaded faces, all text, secondary buttons |

The mark uses orange-to-red-to-yellow gradients (`#F2552C`, `#FFB11A`) only as *shading* of the orange faces; they are not extra brand colours. Red `#D9321E` appears in charts only to mark a bad result.

## The mark
An isometric P built from flat facets: a slate stem and bowl frame, orange faces catching the light, a hexagonal counter with an orange triangle in it. The stem, the frame and the lit faces are always in these roles: slate is structure, orange is light. Redrawn as SVG polygons (`p-mark.svg`) from the design Hugo supplied; the exact facet coordinates are in the file.

Files: `p-logo.svg` (mark, P, "PROGRAMMING LANGUAGE" on Paper), `p-mark.svg` (transparent mark), `p-wordmark.svg` (horizontal lockup), `favicon.svg`. PNG exports provided.

## Layout structure (site, docs, dP defaults)
- 8 px grid; paddings 8, 16, 24. Max text width 720 px. Cards: white, radius 16.
- One primary action (orange) and at most one secondary (slate) per view.
- Typeface Inter, falling back to system sans-serif; code in the system monospace.
- dP ships `--bg`, `--fg`, `--primary`, `--secondary` set to these colours.
