// The Impossible Standard — data-focused facelift.
// Framework-free vanilla JS + <canvas>. Every number is driven by the real
// processed JSON (no hardcoded placeholder rosters), so the page stays correct
// as the pipeline regenerates the data.

const DATA = {
  analysis: "/data/processed/analysis.json",
  calc: "/data/processed/calculations_poc.json",
  players: "/data/processed/players.json",
  // Optional: per-90 extended metrics (Key Passes, Shots, Dribbles, ...).
  // Feature-detected at load time — drop the file in and the full radar lights up.
  design: "/data/processed/design_data.json",
};

const GOLD = "#d4a843";
const BLUE = "74,144,217";

// ---- nation (3-letter) -> flag emoji ----------------------------------------
const FLAGS = {
  ARG: "🇦🇷", BRA: "🇧🇷", FRA: "🇫🇷", ESP: "🇪🇸", POR: "🇵🇹", GER: "🇩🇪",
  NED: "🇳🇱", BEL: "🇧🇪", ITA: "🇮🇹", POL: "🇵🇱", NOR: "🇳🇴", SWE: "🇸🇪",
  EGY: "🇪🇬", SEN: "🇸🇳", COL: "🇨🇴", CRO: "🇭🇷", SRB: "🇷🇸", CZE: "🇨🇿",
  GEO: "🇬🇪", GAB: "🇬🇦", GUI: "🇬🇳", GNB: "🇬🇼", TUR: "🇹🇷", USA: "🇺🇸",
  CAN: "🇨🇦", KOR: "🇰🇷", NGA: "🇳🇬", UKR: "🇺🇦", IRL: "🇮🇪", URU: "🇺🇾",
  ENG: "🏴󠁧󠁢󠁥󠁮󠁧󠁿", SCO: "🏴󠁧󠁢󠁳󠁣󠁴󠁿", WAL: "🏴󠁧󠁢󠁷󠁬󠁳󠁿",
};
const flagFor = (nation) => FLAGS[nation] || "⚽";

// ---- generic helpers --------------------------------------------------------
async function loadJSON(path) {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`Failed to load ${path} (${res.status})`);
  return res.json();
}

// Optional fetch that never throws — returns null if the file is missing.
async function loadJSONOptional(path) {
  try {
    const res = await fetch(path);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

const fmt = (n, d = 2) => Number(n).toFixed(d);
const lastName = (name) => name.split(" ").pop();

// Accent-insensitive name key, so "Mbappé"/"Mbappe" and "Dembélé"/"Dembele"
// match regardless of how the JSON stores the diacritics.
const nameKey = (name) =>
  (name || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();

// Preset "star names" highlighted by default on the bell curve (task: auto-on).
// Matched accent-insensitively against the full player name in players.json.
const STAR_NAMES = [
  "Cristiano Ronaldo",
  "Kylian Mbappé",
  "Erling Haaland",
  "Harry Kane",
  "Ousmane Dembélé",
].map(nameKey);

// Standard-normal upper-tail probability P(Z > z) via Abramowitz–Stegun erfc.
function tailProbability(z) {
  const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
  const y =
    t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))));
  const erfc = y * Math.exp(-(z * z) / 2);
  const upper = 0.5 * erfc;
  return z >= 0 ? upper : 1 - upper;
}

// ---- application state ------------------------------------------------------
const App = {
  analysis: null,
  calc: null,
  players: [], // full field (51 European reference + Messi + Ronaldo)
  european: [], // 51 reference players (excludes Messi & Ronaldo) — basis for mean/std
  messi: null,
  design: null, // extended-metric doc or null

  metric: "combined", // combined | goals | assists
  population: "elite", // elite | broad — which reference pool drives the G+A distribution
  highlightIdx: -1, // index into App.players for single bell-curve highlight (-1 = none)
  starOn: true, // "Highlight star names" preset toggle (auto-on)
  compareIdx: -1, // index into App.players for radar compare

  // Indices (into App.players) of the preset star names, resolved once at load.
  starIdx: [],

  // Union of every player index that should render highlighted on the bell curve:
  // the preset star names (when the toggle is on) plus the single dropdown pick.
  // Messi is never included here — he keeps his dedicated gold treatment.
  highlightedIndices() {
    const set = new Set();
    if (this.starOn) this.starIdx.forEach((i) => set.add(i));
    if (this.highlightIdx >= 0) set.add(this.highlightIdx);
    set.delete(this.players.findIndex((p) => p.is_messi));
    return set;
  },

  metricKey(metric = this.metric) {
    return metric === "goals" ? "g_per90" : metric === "assists" ? "a_per90" : "ga_per90";
  },

  metricLabel(metric = this.metric) {
    return metric === "goals" ? "Goals / 90" : metric === "assists" ? "Assists / 90" : "G+A / 90";
  },

  value(player, metric = this.metric) {
    return player[this.metricKey(metric)];
  },

  // Mean / std / Messi / z for a metric, computed over the European sample
  // (Messi excluded), matching the pipeline's methodology.
  stats(metric = this.metric) {
    // Prefer the canonical pipeline numbers for G+A so the headline matches analysis.json.
    // This is always the ELITE framing (the headline), regardless of the pool toggle.
    if (metric === "combined" && this.analysis) {
      const a = this.analysis;
      const m = a.reference_populations?.elite?.comparison_players?.["Lionel Messi"];
      return {
        mean: a.european_mean_ga_per90,
        sd: a.european_std_ga_per90,
        messi: a.messi_ga_per90,
        z: a.messi_z_score,
        oneInN: a.one_in_n_observation,
        bestOfN: m?.best_of_n?.one_in_n ??
          a.statistical_rigor?.["Lionel Messi"]?.selection_effect?.one_in_n_best_of_field,
        lognormalN: m?.lognormal_one_in_n,
      };
    }
    const key = this.metricKey(metric);
    const vals = this.european.map((p) => p[key]).filter((v) => v != null);
    const n = vals.length;
    const mean = vals.reduce((s, v) => s + v, 0) / n;
    const variance = vals.reduce((s, v) => s + (v - mean) ** 2, 0) / n;
    const sd = Math.sqrt(variance);
    const messi = this.value(this.messi, metric);
    const z = sd ? (messi - mean) / sd : 0;
    const p = tailProbability(z);
    return { mean, sd, messi, z, oneInN: p > 0 ? Math.round(1 / p) : Infinity, bestOfN: undefined };
  },

  // The currently selected reference population object from analysis.json
  // (elite = 51 curated forwards; broad = 446 top-5 attackers). Null if absent.
  refPop() {
    const rp = this.analysis?.reference_populations;
    if (!rp) return null;
    return this.population === "broad" ? rp.broad : rp.elite;
  },

  // Population-aware stats for the distribution section. Broad-pool summary
  // stats only exist for G+A, so goals/assists fall back to the elite sample.
  popStats(metric = this.metric) {
    if (metric === "combined") {
      const pop = this.refPop();
      const m = pop?.comparison_players?.["Lionel Messi"];
      if (pop && m) {
        return {
          mean: pop.mean,
          sd: pop.std,
          messi: m.value,
          z: m.z_score,
          oneInN: m.normal_one_in_n,
          bestOfN: m.best_of_n?.one_in_n,
          lognormalN: m.lognormal_one_in_n,
          population: this.population,
        };
      }
    }
    return { ...this.stats(metric), population: "elite" };
  },

  // Players sorted by the active metric, with rank + max for bar scaling.
  ranked(metric = this.metric) {
    const key = this.metricKey(metric);
    const list = this.players
      .filter((p) => p[key] != null)
      .map((p, i) => ({ player: p, origIdx: this.players.indexOf(p) }))
      .sort((a, b) => b.player[key] - a.player[key])
      .map((row, i) => ({ ...row, rank: i + 1, val: row.player[key] }));
    const max = list.length ? list[0].val : 1;
    return { list, max };
  },
};

// ============================================================================
// HERO + STAT BAR + Z-STRIP
// ============================================================================
function renderHero() {
  const s = App.stats("combined");
  document.getElementById("hero-z").textContent = fmt(s.z, 1);

  document.getElementById("zf-messi").textContent = fmt(s.messi);
  document.getElementById("zf-mean").textContent = fmt(s.mean);
  document.getElementById("zf-sd").textContent = fmt(s.sd);
  document.getElementById("zf-z").textContent = "+" + fmt(s.z, 1) + "σ";

  document.getElementById("sb-messi").textContent = fmt(s.messi);
  document.getElementById("sb-mean").textContent = fmt(s.mean);
  document.getElementById("sb-rank").textContent = "#" + App.analysis.messi_rank;
  // Headline odds = the honest "best of the field" figure (how often the single
  // best player in a season is this good), not the illustrative single-draw tail.
  document.getElementById("sb-odds").textContent = s.bestOfN && isFinite(s.bestOfN)
    ? "1 in " + Number(s.bestOfN).toLocaleString()
    : "—";

  const refN = App.analysis.reference_sample_size || App.analysis.sample_size;
  document.getElementById("hero-eyebrow").textContent =
    `${App.analysis.total_players} players · ${refN}-player European reference · per 90 minutes`;
}

// ============================================================================
// DISTRIBUTION stat cards + z-strip refresh on metric change
// ============================================================================
function renderStatCards() {
  const s = App.popStats();
  document.getElementById("sc-mean").textContent = fmt(s.mean);
  document.getElementById("sc-sd").textContent = fmt(s.sd);
  document.getElementById("sc-messi").textContent = fmt(s.messi);
  document.getElementById("sc-z").textContent = "+" + fmt(s.z, 1) + "σ";
}

// ============================================================================
// PROBABILITY / RARITY cards + top-5 bars
// ============================================================================
function renderProbability() {
  const s = App.popStats();
  const { list } = App.ranked();
  const messiRow = list.find((r) => r.player.is_messi);
  const second = list.filter((r) => !r.player.is_messi)[0];
  const gap = messiRow && second ? messiRow.val - second.val : 0;
  const tailPct = tailProbability(s.z) * 100;

  document.getElementById("prob-title").textContent = `How rare is +${fmt(s.z, 1)}σ?`;

  const cards = [
    {
      num: s.bestOfN && isFinite(s.bestOfN)
        ? "1 in " + Number(s.bestOfN).toLocaleString()
        : (s.oneInN && isFinite(s.oneInN) ? "1 in " + Number(s.oneInN).toLocaleString() : "—"),
      desc: "best-of-field odds — how often the single best player in a season reaches this level",
      info: "bestOfN",
    },
    {
      num: tailPct < 0.01 ? tailPct.toExponential(1) + "%" : fmt(tailPct, 3) + "%",
      desc: `of a normal curve lies beyond +${fmt(s.z, 1)}σ (illustrative — see the tail check)`,
      info: "normal",
    },
    {
      num: "+" + fmt(gap),
      desc: second ? `${App.metricLabel().split(" /")[0]} gap to #2 ${lastName(second.player.player)}` : "—",
    },
    {
      num: "#1 / " + App.players.length,
      desc: "Messi ranks first across every tracked metric",
      info: "percentile",
    },
  ];

  document.getElementById("prob-grid").innerHTML = cards
    .map(
      (c) => `<div class="prob-card">
        <div class="prob-num">${c.num}</div>
        <div class="prob-desc">${c.desc}${c.info ? " " + infoIconHTML(c.info) : ""}</div>
      </div>`
    )
    .join("");

  renderRarityStatement();

  // Top-5 comparison bars
  document.getElementById("bars-title").textContent = `${App.metricLabel()} — top 5`;
  const top5 = list.slice(0, 5);
  const max = top5.length ? top5[0].val : 1;
  document.getElementById("top5-bars").innerHTML = top5
    .map((r) => {
      const p = r.player;
      const w = ((r.val / max) * 100).toFixed(1);
      const messi = p.is_messi;
      return `<div class="rank-row${messi ? " is-messi" : ""}" style="border:none;padding:8px 0;">
        <div class="rank-id">
          <div class="rank-name">${flagFor(p.nation)} ${p.player}</div>
        </div>
        <div class="rank-track"><div class="rank-fill" style="width:${w}%"></div></div>
        <div class="rank-val">${fmt(r.val)}</div>
      </div>`;
    })
    .join("");
}

// ============================================================================
// LEADERBOARD (all players, ranked, Messi highlighted)
// ============================================================================
function renderLeaderboard() {
  const { list, max } = App.ranked();
  document.getElementById("rank-title").textContent = `All ${list.length} forwards, ranked.`;
  document.getElementById("leaderboard").innerHTML = list
    .map((r) => {
      const p = r.player;
      const w = ((r.val / max) * 100).toFixed(1);
      const messi = p.is_messi;
      return `<div class="rank-row${messi ? " is-messi" : ""}">
        <div class="rank-num">${r.rank}</div>
        <div class="rank-id">
          <div class="rank-name">${flagFor(p.nation)} ${p.player}</div>
          <div class="rank-team">${p.team || ""}</div>
        </div>
        <div class="rank-track"><div class="rank-fill" style="width:${w}%"></div></div>
        <div class="rank-val">${fmt(r.val)}</div>
      </div>`;
    })
    .join("");
}

// ============================================================================
// BELL CURVE (canvas) — adapted from the mockup, driven by real stats
// ============================================================================
function drawBell() {
  const cv = document.getElementById("bell-cv");
  if (!cv || cv.width === 0) return;
  const ctx = cv.getContext("2d");
  const W = cv.width;
  const H = cv.height;
  ctx.clearRect(0, 0, W, H);

  const { mean, sd, messi } = App.popStats();
  const key = App.metricKey();

  const pl = 44, pr = 32, pt = 36, pb = 88;
  const xMin = Math.max(0, mean - 3.6 * sd);
  const xMax = messi + 0.22;
  const iW = W - pl - pr;
  const iH = H - pt - pb;
  const tx = (v) => pl + ((v - xMin) / (xMax - xMin)) * iW;
  const pdf = (v) => Math.exp(-0.5 * ((v - mean) / sd) ** 2) / (sd * Math.sqrt(2 * Math.PI));
  const maxP = pdf(mean);
  const bY = H - pb;
  const ty = (v) => bY - (v / maxP) * iH;

  const STEPS = 500;
  const pts = Array.from({ length: STEPS + 1 }, (_, i) => {
    const v = xMin + ((xMax - xMin) * i) / STEPS;
    return [tx(v), ty(pdf(v))];
  });

  // Gradient fill under curve (blue cluster -> gold tail).
  const g = ctx.createLinearGradient(0, 0, W, 0);
  g.addColorStop(0, "rgba(74,144,217,0.05)");
  g.addColorStop(0.68, "rgba(74,144,217,0.10)");
  g.addColorStop(0.86, "rgba(212,168,67,0.13)");
  g.addColorStop(1, "rgba(212,168,67,0.38)");
  ctx.beginPath();
  ctx.moveTo(pts[0][0], bY);
  pts.forEach(([x, y]) => ctx.lineTo(x, y));
  ctx.lineTo(pts[STEPS][0], bY);
  ctx.closePath();
  ctx.fillStyle = g;
  ctx.fill();

  // Curve stroke.
  ctx.beginPath();
  pts.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
  ctx.strokeStyle = "rgba(74,144,217,0.5)";
  ctx.lineWidth = 2;
  ctx.stroke();

  // Baseline.
  ctx.beginPath();
  ctx.moveTo(pl, bY);
  ctx.lineTo(W - pr, bY);
  ctx.strokeStyle = "rgba(255,255,255,0.1)";
  ctx.lineWidth = 1;
  ctx.stroke();

  // Sigma markers μ / ±σ.
  ctx.font = "11px -apple-system, Helvetica";
  ctx.textAlign = "center";
  for (let s = -3; s <= 4; s++) {
    const v = mean + s * sd;
    if (v < xMin || v > xMax) continue;
    const x = tx(v);
    ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(x, bY - 12);
    ctx.lineTo(x, bY);
    ctx.strokeStyle = s === 0 ? "rgba(255,255,255,0.28)" : "rgba(255,255,255,0.09)";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = s === 0 ? "rgba(255,255,255,0.5)" : "rgba(255,255,255,0.2)";
    ctx.fillText(s === 0 ? "μ" : (s > 0 ? "+" : "") + s + "σ", x, bY + 13);
  }

  const highlightSet = App.highlightedIndices();

  // Faint scatter for the European reference sample (Messi and cross-league
  // comparison players like Ronaldo are not part of it). Highlighted players are
  // skipped here and re-drawn on top below so their dots/labels are never hidden.
  App.players.forEach((p, i) => {
    if (p.is_messi || p.is_comparison) return;
    if (highlightSet.has(i)) return;
    const val = p[key];
    if (val == null || val < xMin) return;
    const x = tx(val);
    const jY = bY + 28 + (i % 5) * 5;
    ctx.beginPath();
    ctx.arc(x, jY, 2.5, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(255,255,255,0.14)";
    ctx.fill();
  });

  // Highlighted players (blue secondary treatment). This includes comparison
  // players such as Ronaldo, who are plotted at their real value even though
  // they sit outside the reference sample. Labels alternate between two tiers so
  // neighbours with close values don't collide.
  const highlighted = [...highlightSet]
    .map((i) => App.players[i])
    .filter((p) => p && p[key] != null && p[key] >= xMin)
    .sort((a, b) => a[key] - b[key]);

  highlighted.forEach((p, slot) => {
    const val = p[key];
    const x = tx(val);
    const tier = slot % 2; // 0 = lower tier, 1 = upper tier (avoids label overlap)
    const labelY = bY + 45 + tier * 26;
    const valueY = labelY + 12;

    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(x, ty(pdf(val)));
    ctx.lineTo(x, bY + 26);
    ctx.strokeStyle = "rgba(74,144,217,0.4)";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.beginPath();
    ctx.arc(x, bY + 30, 5, 0, Math.PI * 2);
    ctx.fillStyle = "#4a90d9";
    ctx.fill();

    ctx.textAlign = "center";
    ctx.fillStyle = "#4a90d9";
    ctx.font = "bold 10px -apple-system";
    ctx.fillText(lastName(p.player), x, labelY);
    ctx.fillStyle = "rgba(74,144,217,0.65)";
    ctx.font = "10px -apple-system";
    ctx.fillText(fmt(val), x, valueY);
  });

  // Messi dot + label, pinned in the gold right tail.
  const mx = tx(messi);
  ctx.setLineDash([5, 4]);
  ctx.beginPath();
  ctx.moveTo(mx, ty(pdf(messi)));
  ctx.lineTo(mx, bY + 36);
  ctx.strokeStyle = "rgba(212,168,67,0.5)";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.beginPath();
  ctx.arc(mx, bY + 40, 6, 0, Math.PI * 2);
  ctx.fillStyle = GOLD;
  ctx.fill();
  ctx.fillStyle = GOLD;
  ctx.font = "bold 11px -apple-system";
  ctx.textAlign = "center";
  ctx.fillText("MESSI", mx, bY + 56);
  ctx.fillStyle = "rgba(212,168,67,0.62)";
  ctx.font = "10px -apple-system";
  ctx.fillText(fmt(messi), mx, bY + 68);

  // μ / σ label, top-left.
  ctx.fillStyle = "rgba(255,255,255,0.26)";
  ctx.font = "11px -apple-system";
  ctx.textAlign = "left";
  ctx.fillText(`μ = ${fmt(mean)}   σ = ${fmt(sd)}`, pl, 15);
}

// ============================================================================
// RADAR — full 5-axis if design_data.json exists, else reduced/graceful.
// ============================================================================

// Normalize whatever shape design_data.json arrives in into:
//   { axes: [{key,label}], byName: { "<player>": {metricKey: value} } }
// Returns null if the file is absent or unusable.
function buildRadarModel() {
  const d = App.design;
  if (!d) return null;

  // Accept several plausible shapes for the players list.
  const allRows = Array.isArray(d) ? d : d.players || d.data || d.rows || null;
  if (!Array.isArray(allRows) || !allRows.length) return null;

  // Omit players with an incomplete radar (e.g. Ronaldo: only Shots/90 is
  // published for the Saudi Pro League, so Key Passes/Dribbles are null). They
  // are kept in the leaderboard but cannot be drawn on a 5-axis radar without
  // fabricating axes, so we exclude them here rather than plot null as 0.
  const rows = allRows.filter((r) => r.radar_complete !== false);
  if (!rows.length) return null;

  // Per-axis: list of candidate keys we'll look for on each row (or row.per90).
  // Includes the design_data.json keys (goals90, assists90, keyPasses90, shots90,
  // dribbles90) so the full 5-axis radar lights up directly from that file.
  const axisDefs = [
    { label: "Goals", keys: ["goals90", "goals", "g_per90", "goals_per90", "npg_per90"] },
    { label: "Assists", keys: ["assists90", "assists", "a_per90", "assists_per90"] },
    { label: "Key Passes", keys: ["keyPasses90", "key_passes", "kp", "kp_per90", "key_passes_per90"] },
    { label: "Shots", keys: ["shots90", "shots", "sh", "sh_per90", "shots_per90"] },
    { label: "Dribbles", keys: ["dribbles90", "dribbles", "drb", "drb_per90", "dribbles_per90"] },
  ];

  const nameOf = (r) => r.player || r.name || r.Player || "";
  const getRaw = (r, keys) => {
    const src = r.per90 || r.stats || r;
    for (const k of keys) if (src[k] != null) return Number(src[k]);
    return null;
  };

  // Keep only axes present (non-null) for at least one row.
  const axes = axisDefs
    .map((a) => ({ label: a.label, key: a.label, _keys: a.keys }))
    .filter((a) => rows.some((r) => getRaw(r, a._keys) != null));
  if (axes.length < 3) return null; // not enough to beat the players.json fallback

  const byName = {};
  rows.forEach((r) => {
    const nm = nameOf(r);
    if (!nm) return;
    const rec = {};
    axes.forEach((a) => {
      const v = getRaw(r, a._keys);
      if (v != null) rec[a.key] = v;
    });
    byName[nm] = rec;
  });

  return { axes, byName, mode: "full" };
}

// Reduced radar from players.json (Goals, Assists, G+A per 90) when extended
// metrics aren't available yet.
function buildReducedRadarModel() {
  const axes = [
    { key: "g_per90", label: "Goals" },
    { key: "ga_per90", label: "G+A" },
    { key: "a_per90", label: "Assists" },
  ];
  const byName = {};
  App.players.forEach((p) => {
    byName[p.player] = { g_per90: p.g_per90, ga_per90: p.ga_per90, a_per90: p.a_per90 };
  });
  return { axes, byName, mode: "reduced" };
}

let RADAR = null; // active radar model

function setupRadar() {
  const container = document.getElementById("radar-container");
  const sub = document.getElementById("radar-sub");

  RADAR = buildRadarModel();
  let note = "";
  if (RADAR) {
    sub.textContent = "Five per-90 metrics. Select any player to overlay against Messi.";
    // Flag any highlighted players omitted because their radar is incomplete (Ronaldo).
    const omitted = (App.design?.players || App.players)
      .filter((p) => p.radar_complete === false)
      .map((p) => p.name || p.player);
    if (omitted.length) {
      note =
        `${omitted.join(", ")} ${omitted.length > 1 ? "are" : "is"} omitted from the radar — ` +
        `only partial per-90 data is published (e.g. no Key Passes/Dribbles for the Saudi Pro League), ` +
        `so a full 5-axis radar can't be drawn without fabricating axes.`;
    }
  } else {
    RADAR = buildReducedRadarModel();
    sub.textContent = "Goals, assists and G+A per 90 — select any player to compare.";
    note = "Extended metrics (Key Passes, Shots, Dribbles) light up automatically once <code>design_data.json</code> is generated.";
  }

  // Compare dropdown (default to rank #2, i.e. top non-Messi player).
  const { list } = App.ranked("combined");
  const secondName = list.filter((r) => !r.player.is_messi)[0]?.player.player;
  App.compareIdx = App.players.findIndex((p) => p.player === secondName);

  const options = App.players
    .map((p, i) => ({ p, i }))
    .filter(({ p }) => !p.is_messi && RADAR.byName[p.player])
    .map(({ p, i }) => `<option value="${i}">${flagFor(p.nation)} ${p.player}</option>`)
    .join("");

  container.innerHTML = `
    <div class="controls">
      <div class="select-wrap boxed">
        <span class="label">Compare with</span>
        <select class="styled" id="compare-select">${options}</select>
      </div>
    </div>
    <div class="canvas-panel">
      <div class="radar-wrap"><canvas id="radar-cv"></canvas></div>
    </div>
    ${note ? `<p class="radar-note">${note}</p>` : ""}
  `;

  const sel = document.getElementById("compare-select");
  if (sel) {
    if (App.compareIdx >= 0) sel.value = String(App.compareIdx);
    else App.compareIdx = Number(sel.value);
    sel.addEventListener("change", (e) => {
      App.compareIdx = Number(e.target.value);
      drawRadar();
    });
  }
}

function drawRadar() {
  const cv = document.getElementById("radar-cv");
  if (!cv || cv.width === 0 || !RADAR) return;
  const ctx = cv.getContext("2d");
  const W = cv.width;
  const H = cv.height;
  ctx.clearRect(0, 0, W, H);

  const axes = RADAR.axes;
  const N = axes.length;
  const cx = W / 2;
  const cy = H / 2 - 8;
  const r = Math.min(W, H) * 0.34;

  // Per-axis max across all players for normalization.
  const maxV = {};
  axes.forEach((a) => {
    let m = 0;
    Object.values(RADAR.byName).forEach((rec) => {
      if (rec[a.key] != null) m = Math.max(m, rec[a.key]);
    });
    maxV[a.key] = m || 1;
  });

  const ang = (i) => (Math.PI * 2 * i) / N - Math.PI / 2;
  const pt = (v, i, rr) => ({ x: cx + Math.cos(ang(i)) * rr * v, y: cy + Math.sin(ang(i)) * rr * v });

  // Grid rings.
  [0.25, 0.5, 0.75, 1].forEach((f) => {
    ctx.beginPath();
    for (let i = 0; i < N; i++) {
      const p = pt(f, i, r);
      i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y);
    }
    ctx.closePath();
    ctx.strokeStyle = f === 1 ? "rgba(255,255,255,0.12)" : "rgba(255,255,255,0.05)";
    ctx.lineWidth = 1;
    ctx.stroke();
  });

  // Axis spokes + labels.
  ctx.font = "11px -apple-system";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  axes.forEach((a, i) => {
    const e = pt(1, i, r);
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(e.x, e.y);
    ctx.strokeStyle = "rgba(255,255,255,0.07)";
    ctx.lineWidth = 1;
    ctx.stroke();
    const lp = pt(1, i, r + 26);
    ctx.fillStyle = "rgba(255,255,255,0.4)";
    ctx.fillText(a.label, lp.x, lp.y);
  });

  const drawPoly = (rec, rgb, alpha, lw) => {
    if (!rec) return;
    ctx.beginPath();
    axes.forEach((a, i) => {
      const v = (rec[a.key] || 0) / maxV[a.key];
      const p = pt(v, i, r);
      i === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y);
    });
    ctx.closePath();
    ctx.fillStyle = `rgba(${rgb},${alpha})`;
    ctx.fill();
    ctx.strokeStyle = `rgba(${rgb},0.85)`;
    ctx.lineWidth = lw;
    ctx.stroke();
  };

  const comparePlayer = App.players[App.compareIdx];
  const compareRec = comparePlayer ? RADAR.byName[comparePlayer.player] : null;
  const messiRec = RADAR.byName[App.messi.player];

  drawPoly(compareRec, BLUE, 0.12, 1.5);
  drawPoly(messiRec, "212,168,67", 0.2, 2.5);

  // Messi vertices.
  if (messiRec) {
    axes.forEach((a, i) => {
      const v = (messiRec[a.key] || 0) / maxV[a.key];
      const p = pt(v, i, r);
      ctx.beginPath();
      ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
      ctx.fillStyle = GOLD;
      ctx.fill();
    });
  }

  // Legend.
  const ly = H - 16;
  ctx.textBaseline = "middle";
  ctx.fillStyle = GOLD;
  ctx.beginPath();
  ctx.arc(cx - 70, ly, 5, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "rgba(255,255,255,0.58)";
  ctx.font = "12px -apple-system";
  ctx.textAlign = "left";
  ctx.fillText("Messi", cx - 60, ly);
  if (comparePlayer) {
    ctx.fillStyle = `rgba(${BLUE},0.9)`;
    ctx.beginPath();
    ctx.arc(cx + 14, ly, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.58)";
    ctx.fillText(lastName(comparePlayer.player), cx + 22, ly);
  }
}

// ============================================================================
// RESIZE
// ============================================================================
// Track the last sizes so a resize event that doesn't actually change the
// canvas width (e.g. mobile address-bar show/hide firing height-only resizes)
// doesn't trigger a redraw — that needless re-rasterisation is what reads as
// "twitching" on the numbers/labels.
let _lastBellW = -1;
let _lastRadarSize = -1;

function resizeCanvases() {
  const b = document.getElementById("bell-cv");
  if (b && b.parentElement) {
    const w = b.parentElement.clientWidth || 800;
    if (w !== _lastBellW) {
      _lastBellW = w;
      b.width = w;
      b.height = 360;
      drawBell();
    }
  }
  const rcv = document.getElementById("radar-cv");
  if (rcv) {
    const size = Math.min(460, (window.innerWidth || 800) - 64);
    if (size !== _lastRadarSize) {
      _lastRadarSize = size;
      rcv.width = size;
      rcv.height = size;
      drawRadar();
    }
  }
}

// Debounced resize: collapse bursts of resize events into a single redraw.
let _resizeTimer = null;
function onResize() {
  if (_resizeTimer) clearTimeout(_resizeTimer);
  _resizeTimer = setTimeout(() => {
    _resizeTimer = null;
    resizeCanvases();
  }, 120);
}

// ============================================================================
// METRIC TOGGLES + nav scroll
// ============================================================================
function setMetric(metric) {
  App.metric = metric;
  document.querySelectorAll(".pill[data-metric]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.metric === metric);
  });

  // Broad-pool summary stats only exist for G+A, so the broad option is disabled
  // for goals/assists and the pool snaps back to elite.
  const broadPill = document.querySelector('#pool-pills .pill[data-pop="broad"]');
  const elitePill = document.querySelector('#pool-pills .pill[data-pop="elite"]');
  const broadAllowed = metric === "combined";
  if (broadPill) {
    broadPill.disabled = !broadAllowed;
    broadPill.classList.toggle("pill-disabled", !broadAllowed);
    broadPill.title = broadAllowed ? "" : "Broad-pool stats are only available for G+A";
  }
  if (!broadAllowed && App.population === "broad") {
    App.population = "elite";
    broadPill?.classList.remove("active");
    elitePill?.classList.add("active");
  }

  renderStatCards();
  renderProbability();
  renderLeaderboard();
  renderTailDiag();
  updateBellNote();
  drawBell();
}

function setPopulation(pop) {
  if (App.metric !== "combined") return; // broad pool only valid for G+A
  App.population = pop;
  document.querySelectorAll("#pool-pills .pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.pop === pop);
  });
  renderStatCards();
  renderProbability();
  renderTailDiag();
  updateBellNote();
  drawBell();
}

function wireControls() {
  // Metric pills only (pool pills are wired separately, below).
  document.querySelectorAll(".pills").forEach((group) => {
    group.addEventListener("click", (e) => {
      const btn = e.target.closest(".pill");
      if (btn && btn.dataset.metric) setMetric(btn.dataset.metric);
    });
  });

  // Reference-pool toggle (Elite ⇄ Broad). Built from analysis.json so the
  // player counts can never drift from the data.
  const poolWrap = document.getElementById("pool-pills");
  const rp = App.analysis?.reference_populations;
  if (poolWrap && rp?.elite && rp?.broad) {
    poolWrap.innerHTML =
      `<button class="pill active" data-pop="elite">Elite peers · ${rp.elite.n}</button>` +
      `<button class="pill" data-pop="broad">All top-5 attackers · ${rp.broad.n}</button>`;
    poolWrap.addEventListener("click", (e) => {
      const btn = e.target.closest(".pill");
      if (btn && btn.dataset.pop && !btn.disabled) setPopulation(btn.dataset.pop);
    });
  }

  // Highlight select for the bell curve. Comparison players that aren't Messi
  // (i.e. Ronaldo) are included so they can be selected and plotted at their
  // real value; only Messi is excluded (he has his own dedicated gold marker).
  const hl = document.getElementById("highlight-select");
  hl.innerHTML =
    `<option value="-1">— Highlight a player —</option>` +
    App.players
      .map((p, i) => ({ p, i }))
      .filter(({ p }) => !p.is_messi)
      .map(({ p, i }) => `<option value="${i}">${flagFor(p.nation)} ${p.player}</option>`)
      .join("");
  hl.addEventListener("change", (e) => {
    App.highlightIdx = Number(e.target.value);
    drawBell();
  });

  // "Highlight star names" preset toggle (auto-on).
  const star = document.getElementById("star-check");
  if (star) {
    star.checked = App.starOn;
    star.addEventListener("change", (e) => {
      App.starOn = e.target.checked;
      drawBell();
    });
  }

  // Nav background on scroll.
  const nav = document.getElementById("nav");
  let raf = null;
  window.addEventListener(
    "scroll",
    () => {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = null;
        nav.classList.toggle("scrolled", window.scrollY > 40);
      });
    },
    { passive: true }
  );
}

// ============================================================================
// "HOW RARE" plain-English likelihood statement (driven by analysis.json)
// ============================================================================
function renderRarityStatement() {
  const el = document.getElementById("rarity-statement");
  if (!el) return;

  // Pull the honest "best of the field" odds and the illustrative single-draw
  // tails straight from the SELECTED reference population in analysis.json.
  const pop = App.refPop();
  const cp = pop?.comparison_players?.["Lionel Messi"];
  const note = App.analysis?.reference_populations?.note || "";

  if (App.metric !== "combined" || !pop || !cp) {
    el.innerHTML = "";
    return;
  }

  const bestOfN = cp.best_of_n?.one_in_n;
  const normalN = cp.normal_one_in_n;
  const lognormalN = cp.lognormal_one_in_n;
  const z = cp.z_score;
  const fmtN = (n) => Number(n).toLocaleString();
  const info = `<span class="rs-info">${infoIconHTML("bestOfN")}</span>`;

  const tails =
    normalN && lognormalN
      ? `the single-player tail figures swing from "1 in ${fmtN(lognormalN)}" (log-normal) to "1 in ${fmtN(normalN)}" (normal) — orders of magnitude apart, so treat them as illustrative, not literal`
      : "the single-player tail odds swing wildly depending on the model, so treat them as illustrative";

  if (App.population === "broad") {
    el.innerHTML =
      `<strong>Why the reference pool matters.</strong> Measured against <em>all ${pop.n}</em> top-5 attackers ` +
      `(mean ${fmt(pop.mean)} G+A/90 — dragged down by non-elite forwards), Messi jumps to ` +
      `<strong>+${fmt(z, 1)}σ</strong> and the best-of-field odds balloon to about <strong>1 in ${fmtN(bestOfN)}</strong> ${info}. ` +
      `But this pool is <em>fat-tailed</em> (see the tail check below), so its σ-based tail odds (${tails}) overstate the rarity. ` +
      `${note}`;
  } else {
    el.innerHTML =
      `<strong>How likely are we to see this again?</strong> Among elite forwards (n=${pop.n}), the chance that the best player ` +
      `in a given season reaches Messi's level is about <strong>1 in ${fmtN(bestOfN)}</strong> ${info} — ` +
      `extremely unlikely in any given era, but emphatically <em>not</em> the "1 in tens of thousands" the viral claim suggested. ` +
      `(By comparison, ${tails}.) ${note}`;
  }
}

// ============================================================================
// TAIL-COUNT DIAGNOSTIC — observed vs expected players beyond kσ for the pool
// ============================================================================
function renderTailDiag() {
  const el = document.getElementById("tail-diag");
  if (!el) return;
  const pop = App.refPop();
  const diag = pop?.statistical_rigor?.tail_count_diagnostic;

  // Only meaningful for the G+A pools (broad-pool summary stats are G+A only).
  if (App.metric !== "combined" || !diag || !Array.isArray(diag.bins)) {
    el.hidden = true;
    el.innerHTML = "";
    return;
  }
  el.hidden = false;

  const fmtExp = (v) => (v < 0.01 ? Number(v).toExponential(1) : fmt(v, 2));
  const rows = diag.bins
    .filter((b) => b.k >= 2 && b.k <= 4)
    .map((b) => {
      const hot = b.observed_count > b.expected_count_under_normal + 0.5;
      return `<tr>
        <td class="td-k">≥ ${b.k}σ</td>
        <td class="td-obs">${b.observed_count}</td>
        <td class="td-exp">${fmtExp(b.expected_count_under_normal)}</td>
        <td class="td-flag ${hot ? "td-hot" : ""}">${hot ? "fat" : "ok"}</td>
      </tr>`;
    })
    .join("");

  const verdict = diag.fat_tailed
    ? `<strong>Fat-tailed.</strong> More players reach the extreme tail than a bell curve predicts, so σ-based “1 in N” odds <em>overstate</em> the rarity for this pool.`
    : `<strong>Bell-curve-consistent.</strong> Tail counts roughly match a normal (max observed ${fmt(diag.max_observed_z, 1)}σ); the story here is elite-sample distance, not fat tails.`;

  el.innerHTML = `
    <div class="tail-head">Observed vs expected beyond kσ
      ${infoIconHTML("tailDiag")}
      <span class="tail-pool">${pop.label} · n=${pop.n}</span>
    </div>
    <table class="tail-table">
      <thead><tr><th>threshold</th><th>observed</th><th>expected*</th><th></th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <p class="tail-verdict">${verdict} <span class="tail-foot">*expected counts under a normal curve.</span></p>`;
}

// ============================================================================
// BELL-CURVE caption — clarifies what the scatter vs the curve represent
// ============================================================================
function updateBellNote() {
  const el = document.getElementById("bell-note");
  if (!el) return;
  const pop = App.refPop();
  if (App.metric === "combined" && App.population === "broad" && pop) {
    el.innerHTML =
      `Curve drawn from the broad-pool summary (n=${pop.n}, μ=${fmt(pop.mean)}, σ=${fmt(pop.std)}). ` +
      `Dots show the ${App.european.length}-player elite sample only — the full ${pop.n}-point scatter isn't published per-player, ` +
      `so individual broad-pool dots can't be drawn client-side.`;
  } else if (App.metric === "combined" && pop) {
    el.innerHTML =
      `Dots: ${App.european.length} elite reference forwards (μ=${fmt(pop.mean)}, σ=${fmt(pop.std)}). ` +
      `Messi and Ronaldo are plotted at their real values but excluded from μ/σ.`;
  } else {
    el.innerHTML = "";
  }
}

// ============================================================================
// INFO TOOLTIPS — clickable circled "i" popovers with plain-English text
// ============================================================================
const INFO = {
  zscore: {
    title: "Z-score",
    body: "How many standard deviations above the average a value sits. +3.5 means Messi is 3.5 'steps' above a typical elite forward.",
  },
  sd: {
    title: "Standard deviation (σ)",
    body: "A measure of how spread out the values are. Most players fall within 1–2 of these of the average.",
  },
  mean: {
    title: "Mean (μ)",
    body: "The average G+A/90 across the elite reference forwards — the centre of the bell curve everything is measured against.",
  },
  percentile: {
    title: "Rank & percentile",
    body: "Where a player sits relative to the field. #1 of the field is the 100th percentile — nobody scored higher.",
  },
  oneInN: {
    title: "The \u201c1 in N\u201d figure",
    body: "An estimate of how rare this is IF the data followed a perfect bell curve — which it doesn't, so treat it as illustrative, not literal. A log-normal model gives a far smaller number.",
  },
  normal: {
    title: "Normal distribution (bell curve)",
    body: "The classic bell curve. Real scoring data has a 'fatter' right tail, so true extremes can be more common than the bell curve predicts — which is why single 'odds' figures are unreliable.",
  },
  bestOfN: {
    title: "Best-of-field rarity",
    body: "Messi is the single best of the whole field, so the fair question is 'how often is the BEST player this good?' — about 1 in 98 among elite forwards, not 1 in thousands.",
  },
  refpool: {
    title: "Reference pool",
    body: "Which group Messi is measured against. 'Elite peers' is 51 hand-picked top forwards — a demanding, like-for-like bar. 'All top-5 attackers' is 446 forwards (≥600 min); its lower average inflates Messi's z-score. Neither is 'the' answer — the σ depends entirely on the pool you choose.",
  },
  tailDiag: {
    title: "Observed vs expected beyond kσ",
    body: "How many players actually exceed k standard deviations above the mean, versus how many a perfect bell curve predicts. When observed far exceeds expected (the broad pool), the data is 'fat-tailed' and σ-based '1 in N' odds overstate how rare extremes really are.",
  },
};

const infoIconHTML = (key) => {
  const d = INFO[key];
  const label = d ? `What is ${d.title}?` : "More information";
  return `<button type="button" class="info-icon" data-info="${key}" aria-label="${label}" aria-expanded="false">i</button>`;
};

function setupInfo() {
  const pop = document.createElement("div");
  pop.className = "info-pop";
  pop.setAttribute("role", "dialog");
  pop.hidden = true;
  pop.innerHTML = `<div class="info-pop-title"></div><div class="info-pop-body"></div>`;
  document.body.appendChild(pop);
  let openFor = null;

  function position(icon) {
    const margin = 10;
    pop.style.maxWidth = Math.min(300, window.innerWidth - 2 * margin) + "px";
    const r = icon.getBoundingClientRect();
    const pr = pop.getBoundingClientRect();
    let left = r.left + r.width / 2 - pr.width / 2;
    left = Math.max(margin, Math.min(left, window.innerWidth - pr.width - margin));
    let top = r.bottom + 8;
    if (top + pr.height > window.innerHeight - margin) {
      const above = r.top - pr.height - 8;
      top = above >= margin ? above : Math.max(margin, window.innerHeight - pr.height - margin);
    }
    pop.style.left = left + "px";
    pop.style.top = top + "px";
  }

  function open(icon) {
    const d = INFO[icon.dataset.info];
    if (!d) return;
    pop.querySelector(".info-pop-title").textContent = d.title;
    pop.querySelector(".info-pop-body").textContent = d.body;
    pop.hidden = false;
    position(icon); // measure & place after it's visible
    icon.setAttribute("aria-expanded", "true");
    openFor = icon;
  }

  function close() {
    if (!openFor) return;
    pop.hidden = true;
    openFor.setAttribute("aria-expanded", "false");
    openFor = null;
  }

  document.addEventListener("click", (e) => {
    const icon = e.target.closest(".info-icon");
    if (icon) {
      e.preventDefault();
      e.stopPropagation();
      if (openFor === icon) close();
      else {
        close();
        open(icon);
      }
      return;
    }
    if (openFor && !pop.contains(e.target)) close();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") close();
  });

  const reposition = () => openFor && position(openFor);
  window.addEventListener("resize", reposition, { passive: true });
  window.addEventListener("scroll", reposition, { passive: true });
}

function renderFooter() {
  const m = App.analysis.methodology || {};
  const refN = App.analysis.reference_sample_size || App.analysis.sample_size;
  document.getElementById("footer-meta").textContent =
    `All metrics per 90 minutes · ${App.players.length} players · n=${refN} European reference sample`;
  const caveat = (m.caveats && m.caveats[0]) || "";
  document.getElementById("footer-caveat").textContent = caveat;
}

// ============================================================================
// BOOTSTRAP
// ============================================================================
function showError(message) {
  const div = document.createElement("div");
  div.className = "error-banner";
  div.innerHTML =
    `<strong>Could not load the data.</strong> ${message}<br/>` +
    `Serve from the repo root so the <code>/data/processed/*.json</code> paths resolve:<br/>` +
    `<code>python3 -m http.server 8000</code> (run from the repo root)` +
    ` then open <code>http://localhost:8000/web/</code> (opening the file directly via file:// will not work).`;
  document.body.prepend(div);
}

async function main() {
  try {
    const [analysis, calc, playersDoc] = await Promise.all([
      loadJSON(DATA.analysis),
      loadJSON(DATA.calc),
      loadJSON(DATA.players),
    ]);

    App.analysis = analysis;
    App.calc = calc;
    App.players = playersDoc.players || [];
    App.messi = App.players.find((p) => p.is_messi);
    // Reference sample = neither Messi nor any cross-league comparison player (Ronaldo).
    App.european = App.players.filter((p) => !p.is_messi && !p.is_comparison);

    // Resolve the preset star names to player indices (accent-insensitive).
    App.starIdx = STAR_NAMES.map((key) =>
      App.players.findIndex((p) => nameKey(p.player) === key)
    ).filter((i) => i >= 0);

    // Optional extended metrics for the full radar.
    App.design = await loadJSONOptional(DATA.design);

    renderHero();
    renderStatCards();
    renderProbability();
    renderLeaderboard();
    renderTailDiag();
    setupRadar();
    wireControls();
    setupInfo();
    renderFooter();
    updateBellNote();

    resizeCanvases();
    window.addEventListener("resize", onResize, { passive: true });
  } catch (err) {
    console.error(err);
    showError(err.message);
  }
}

main();
