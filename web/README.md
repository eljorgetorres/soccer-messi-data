# The Impossible Standard — Web

Static, framework-free visualization of the Messi G+A/90 outlier analysis.
Dark/gold "scrollytelling" look ported from the design mockup, but restructured
to be **data-focused**: the headline stat and the distribution chart are visible
within the first screen, with the rarity cards, radar and full leaderboard below.

Vanilla HTML/CSS/JS + `<canvas>` — no build step, no libraries.

## Run locally

Browsers block `fetch()` of local files, so serve over HTTP from the **repo root**
(so the root-absolute `/data/processed/*.json` paths resolve):

```bash
# from the repository root
python3 -m http.server 8000
```

Then open: http://localhost:8000/web/

> A server may already be running on `8000`. If so, pick another port, e.g.
> `python3 -m http.server 8001`, then open http://localhost:8001/web/.

Opening `index.html` directly via `file://` will fail to fetch the data — an
on-page banner explains how to start the server.

## Deploy on Vercel

The app deploys as a static site straight from the repo root — no build step.

- **Framework preset:** Other
- **Root directory:** `.` (repo root)
- **Build command:** none
- **Output directory:** repo root (default)

Routing/headers live in [`../vercel.json`](../vercel.json):

- A rewrite maps `/` → `/web/index.html`, so the app loads at the domain root.
- Static assets keep their real paths: `/web/style.css`, `/web/app.js`.
- Data is served from `/data/processed/*.json` (with a 1-hour cache header).

Because the page can be served from either `/` or `/web/`, the HTML references
its assets with absolute paths (`/web/style.css`, `/web/app.js`) and `app.js`
fetches data with absolute paths (`/data/processed/*.json`).

## Files

- `index.html` — compact hero band + distribution / rarity / radar / rankings sections
- `style.css` — dark theme (bg `#06060a`, gold accent `#d4a843`, blue `#4a90d9`)
- `app.js` — vanilla JS: loads the JSON, draws the canvas bell curve + radar,
  renders the stat cards and leaderboard, and wires the metric toggles

## Data (read-only)

Everything is driven from the processed JSON — no hardcoded numbers:

- `data/processed/analysis.json` — mean, std, Messi z-score, rank, empirical headline,
  `statistical_rigor` (bootstrap CI, selection effect, lognormal tail, normality/Grubbs),
  and `comparison_players` (Messi + Ronaldo)
- `data/processed/calculations_poc.json` — histogram bins / distribution + the same rigor block
- `data/processed/players.json` — the full field of 53 players (51 European reference +
  Messi + Ronaldo; per-90 goals, assists, G+A). Cross-league comparison players carry
  `is_comparison: true`; players with partial radars carry `radar_complete: false`.

### Optional: extended radar metrics

The radar feature-detects `data/processed/design_data.json`:

- **Present** → renders the full 5-axis radar (Goals, Assists, Key Passes,
  Shots, Dribbles) from its per-90 values. Players flagged `radar_complete: false`
  (e.g. Ronaldo, who has no published Key Passes/Dribbles for the Saudi Pro League)
  are omitted from the radar — they stay in the leaderboard but are never drawn with
  fabricated axes — and a note lists them below the chart.
- **Absent** → gracefully falls back to a reduced radar (Goals / Assists / G+A
  from `players.json`) with a note that the extended metrics will light up
  automatically once the file is generated.

The parser tolerates a few plausible shapes (`{ players: [...] }`, a bare array,
or `per90`/`stats` sub-objects with keys like `key_passes`/`kp`, `shots`/`sh`,
`dribbles`/`drb`), so dropping the file in requires no code changes.
