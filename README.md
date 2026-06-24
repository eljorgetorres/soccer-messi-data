# Soccer GOAT Data

> **Disclaimer:** Independent statistical analysis. Not affiliated with or endorsed
> by any club, league, player, or governing body (incl. FIFA, UEFA, MLS, or any
> data provider). Data via [FBref](https://fbref.com), used for commentary and
> educational purposes.

Replicates the [@snoopydev99 Messi z-score analysis](https://x.com/snoopydev99/status/2069540350801166458): compare **goals + assists per 90 minutes** for a **51-player elite Big 5 European reference sample** against two cross-league highlighted comparison players — **Lionel Messi** (MLS 2025) and **Cristiano Ronaldo** (Saudi Pro League 2024/25). The two comparison players are excluded from the reference mean/std (field = 51 + 2 = **53**).

Everything lives inside this repo — no `~/soccerdata` dependency.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/run_pipeline.py
```

Outputs land in `data/processed/` (`players.json`, `analysis.json`, `players.csv`).

## Web app

The static site lives in `web/` (vanilla HTML/CSS/JS, no build step). Serve from
the repo root and open http://localhost:8000/web/:

```bash
python3 -m http.server 8000
```

It deploys to Vercel as a static site from the repo root (framework preset
**Other**, no build command, output = repo root). Routing lives in `vercel.json`,
which rewrites `/` to the app and keeps `/data/processed/*.json` reachable. See
[`web/README.md`](web/README.md) for details.

## Calculation Layer POC

Reusable stats module that reads processed JSON (no FBref fetch). Core math lives in `src/soccer_goat/calculations.py`; typed models in `models.py`.

```bash
python scripts/run_calculations_poc.py
```

Prints a formatted report to stdout and writes `data/processed/calculations_poc.json` (sample stats, z-score, rank, histogram bins, full comparison dict).

## Project layout

```
soccer-goat-data/
├── config/
│   ├── players.yaml          # 51 European elites + Messi metadata
│   ├── messi_mls_2025.yaml   # Verified Messi MLS fallback (FBref seed)
│   └── settings.yaml         # Cache paths, season key, min minutes
├── src/soccer_goat/
│   ├── fetch_big5.py         # Parse cached FBref Big 5 HTML (no Selenium)
│   ├── fetch_messi.py        # HTTP attempt → YAML fallback for Messi
│   ├── process.py            # Match players, build records
│   ├── analyze.py            # Pipeline analysis (uses calculations.py)
│   ├── calculations.py       # Core stats: z-score, rank, distribution
│   ├── models.py             # Typed Player, SampleStats, MessiComparison
│   └── export.py             # JSON + CSV export
├── scripts/run_pipeline.py   # Single entry point
├── scripts/run_calculations_poc.py  # Calculation layer POC
├── soccerdata_cache/         # FBref cache + MLS league config
├── data/raw/                 # Combined CSV snapshot
└── data/processed/           # Website-ready JSON/CSV
```

## Data sources

| Source | Method | Notes |
|--------|--------|-------|
| Big 5 Europe | Cached FBref HTML in `soccerdata_cache/data/FBref/` | Fast local parse; no browser |
| Messi MLS 2025 | HTTP → `config/messi_mls_2025.yaml` fallback | FBref blocks bots; seed verified from FBref |

`SOCCERDATA_DIR` is always set to `./soccerdata_cache` before any soccerdata import.

## Methodology

1. Load 51 curated elite forwards from Big 5 combined stats (the reference sample).
2. Append the cross-league comparison players: Messi (MLS 2025) and Ronaldo (SPL 2024/25).
3. Compute the reference mean and std of G+A/90 **excluding both comparison players**.
4. Calculate each comparison player's z-score vs that distribution, ranking them only
   on metrics they actually have (Ronaldo's key passes/dribbles/xG are null, not faked).

The **headline result is the empirical rank + empirical percentile** within the observed
field (Messi is **#1 of 53**). The z-score is reported **with a 95% bootstrap CI**; the
raw normal-tail "1 in N" is kept but explicitly **demoted to illustrative**.

### The corrected, honest story

- **#1 of 53; ~3.5–3.6σ** above an **elite-sample** mean (not a population).
- **Best-of-field ≈ ~1 in 100.** Messi is the *selected maximum* of the field, so the
  relevant rarity is `prob_max_exceeds(z, n) = 1 − (1 − Φ̄(z))ⁿ` ≈ 1 in ~100, **not** the
  single-draw tail.
- **~top 1–3% after a league adjustment** (assumption): scaling his MLS rate by ~0.75
  still leaves him around the 98th percentile of the European field.
- **Single "odds" figures are unreliable.** The 95% bootstrap CI on "1 in N" spans roughly
  **~570 to ~550,000**, and swapping a normal tail (~1 in 5,000) for a log-normal fit
  (~1 in 130) moves it by orders of magnitude. These are illustrative only.

### Statistical-rigor functions (`src/soccer_goat/calculations.py`)

| Function | What it adds |
|----------|--------------|
| `prob_max_exceeds(z, n)`, `expected_max_z(n)` | Selection / max-of-N effect (Blom) |
| `bootstrap_z_ci(value, values, n_boot=10000, seed=0)` | 95% CI on z and "1 in N" |
| `tail_prob_lognormal(value, values)` | Model-sensitivity (normal vs log-normal) |
| `normality_tests(values)` | Shapiro-Wilk + Anderson-Darling |
| `grubbs_test`, `generalized_esd_test` | Outlier tests on the sample |
| `league_adjusted_comparison(...)` | League-strength sensitivity row (assumption) |
| `statistical_rigor_report(...)` | Bundles all of the above per comparison player |

### Interpretation caveats

- **Selection bias.** The mean/std are taken over a *curated elite* sample, not a
  representative population. The z-score and "1 in N" describe how far Messi sits from
  this elite group — they are **not** population-level rarity.
- **Normality holds; tail extrapolation is the problem.** The sample actually **passes**
  formal normality (Shapiro-Wilk p ≈ 0.55; no Grubbs/ESD outliers), so the old
  "right-skewed" claim was wrong. The unreliability of "1 in N" comes from **tail
  extrapolation + estimation error** (see the bootstrap CI), not skew — those figures are
  **illustrative only**. Prefer the empirical rank/percentile as the factual statement.
- **Cross-league, unadjusted.** Messi's MLS 2025 and Ronaldo's SPL 2024/25 numbers are
  compared to Big 5 European numbers with **no league-strength adjustment** in the
  headline. A separate, clearly-labelled league-adjusted sensitivity row is provided.
- **npxG+xAG unavailable.** A more stable secondary metric (npxG+xAG/90) could not be
  computed: FBref serves the expected-goals columns blank to scrapers for the cached
  2024/25 standard/shooting tables, and the MLS/SPL seeds have no xG family.

## Refreshing Big 5 cache

The included cache covers FBref season key `2526` (2025/26). To refresh (requires network + Chrome/Selenium):

```bash
SOCCERDATA_DIR=$PWD/soccerdata_cache python -c "
import os; os.environ['SOCCERDATA_DIR']='soccerdata_cache'
import soccerdata as sd
fb = sd.FBref('Big 5 European Leagues Combined', 2025)
fb.read_player_season_stats('standard')
"
```

Copy the resulting HTML into `soccerdata_cache/data/FBref/` if needed.

## Limitations

- **Messi MLS**: Live scrape often fails (403/proxy); pipeline uses verified YAML seed (29 G, 16 A, 2301 min → 1.76 G+A/90).
- **Ronaldo SPL**: Seeded from `config/ronaldo_seed.yaml` (25 G, 3 A, 2620 min → 0.962 G+A/90, verified vs Wikipedia/Sporting News Golden Boot). His radar is **incomplete** — only Shots/90 is published for the Saudi Pro League on FBref, so Key Passes/90, Dribbles/90 and the xG family are **null** (`radar_complete: false`) and he is omitted from the 5-axis radar rather than drawn with fabricated axes.
- **Seeded advanced columns**: Key passes/90 and dribbles/90 are **seeded estimates** for the whole dataset because FBref serves those advanced columns blank to scrapers; npxG/xAG are unavailable for the same reason.
- **Player matching**: Accent/spelling variants handled via `search` fields in `config/players.yaml`.

## License

Data from [FBref](https://fbref.com) — respect their terms of use.
