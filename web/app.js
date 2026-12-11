/* Investor Screener: static page that reads the pipeline's JSON output. No build step. */
(function () {
  "use strict";

  // Where the data lives: data/ next to the page (GitHub Pages build) or ../data/ (repo checkout).
  const DATA_BASES = ["data/", "../data/"];
  const MODULES = [
    { key: "buffett", name: "Warren Buffett", style: "Wonderful company at a fair price", live: true },
    { key: "lynch", name: "Peter Lynch", style: "Growth at a reasonable price" },
    { key: "druckenmiller", name: "Stan Druckenmiller", style: "Top-down macro (+ Soros flag)" },
    { key: "dalio", name: "Ray Dalio", style: "All Weather regimes" },
    { key: "camillo", name: "Chris Camillo", style: "Social arbitrage (experimental)" },
  ];
  const QUALITY = ["Wonderful", "Good/Fair", "Fails"];
  const PRICE = ["Amazing price", "Fair price", "Full price"];
  const CELL_TONE = {
    "Strong buy candidate": "t-good", "Buffett buy zone": "t-good", "Watchlist": "t-watch",
    "Cigar butt": "t-cigar", "Pass": "", "Avoid": "t-bad", "Value trap risk": "t-bad",
  };
  const VERDICT_PILL = {
    "Strong buy candidate": "good", "Buffett buy zone": "good", "Watchlist": "mid",
    "Cigar butt": "mid", "Pass": "neutral", "Avoid": "bad", "Value trap risk": "bad",
  };

  const app = document.getElementById("app");
  const state = { base: null, buffett: null, details: {}, filter: null, search: "", sort: null, koSearch: "",
    hidden: new Set(JSON.parse(localStorage.getItem("hiddenSectors") || "[]")) };
  const visible = (c) => !state.hidden.has(c.sector_group || "Other");
  function saveHidden() { localStorage.setItem("hiddenSectors", JSON.stringify([...state.hidden])); }

  function sectorPicker(d) {
    const sectors = d.sectors || [...new Set(d.companies.map((c) => c.sector_group || "Other"))].sort();
    const counts = {};
    d.companies.forEach((c) => { const g = c.sector_group || "Other"; counts[g] = (counts[g] || 0) + 1; });
    const n = state.hidden.size;
    return `<details class="sectors"><summary>Sectors${n ? ` (${n} hidden)` : ""}</summary>
      <div class="sector-panel"><p class="note" style="margin-top:0">Untick sectors outside your circle of competence. Saved in this browser.</p>
      ${sectors.map((g) => `<label><input type="checkbox" data-sector="${esc(g)}" ${state.hidden.has(g) ? "" : "checked"}> ${esc(g)} <span class="muted small">${counts[g] || 0}</span></label>`).join("")}
      </div></details>`;
  }
  function wireSectorPicker(rerender) {
    app.querySelectorAll("input[data-sector]").forEach((cb) => cb.addEventListener("change", () => {
      if (cb.checked) state.hidden.delete(cb.dataset.sector); else state.hidden.add(cb.dataset.sector);
      saveHidden();
      rerender(true);
    }));
  }

  // ------------------------------------------------------------------ utils
  // Company logo from a free, keyless logo service (by ticker). A letter badge sits underneath
  // and shows when the service has no logo.
  const LOGO_URL = (t) => "https://financialmodelingprep.com/image-stock/" + encodeURIComponent(t.replace(".", "-")) + ".png";
  const logo = (t, big) => `<span class="logo${big ? " big" : ""}" aria-hidden="true">${esc((t || "?")[0])}<img src="${esc(LOGO_URL(t || ""))}" alt="" loading="lazy" onerror="this.remove()"></span>`;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");
  const money = (x) => {
    if (x == null) return "–";
    const s = x < 0 ? "-" : "";
    const a = Math.abs(x);
    if (a >= 1e12) return s + "$" + (a / 1e12).toFixed(2) + "T";
    if (a >= 1e9) return s + "$" + (a / 1e9).toFixed(1) + "B";
    if (a >= 1e6) return s + "$" + (a / 1e6).toFixed(0) + "M";
    return s + "$" + a.toLocaleString();
  };
  const price = (x) => (x == null ? "–" : "$" + x.toFixed(2));
  const ratingPill = (r) => `<span class="pill ${r === "n/a" || !r ? "na" : esc(r)}">${esc(r || "n/a")}</span>`;
  const verdictPill = (v, cls = "") => (v ? `<span class="pill ${VERDICT_PILL[v] || "neutral"} ${cls}">${esc(v)}</span>` : `<span class="pill neutral ${cls}">Not priced</span>`);
  const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "–");

  async function fetchJSON(path) {
    const bases = state.base ? [state.base] : DATA_BASES;
    for (const base of bases) {
      try {
        const res = await fetch(base + path, { cache: "no-cache" });
        if (res.ok) { state.base = base; return await res.json(); }
      } catch (e) { /* try next */ }
    }
    return null;
  }

  async function loadBuffett() {
    if (!state.buffett) state.buffett = await fetchJSON("buffett.json");
    const d = state.buffett;
    const banner = document.getElementById("banner");
    if (d && d.demo) {
      banner.hidden = false;
      banner.textContent = "Demo data: these are fictional companies, made up to preview the page. Real results appear after the daily pipeline runs.";
    }
    return d;
  }

  function emptyState() {
    app.innerHTML = `<div class="card empty-state">
      <h2>No data yet</h2>
      <p class="muted">The page reads <code>data/buffett.json</code>, which the daily pipeline writes.<br>
      Run the “Buffett screener” workflow in GitHub Actions, or locally:<br>
      <code>SEC_USER_AGENT="investor-screener you@example.com" python -m screener.run</code></p></div>`;
  }

  function setNav(route) {
    document.querySelectorAll(".topbar nav a").forEach((a) => {
      const href = a.getAttribute("href");
      a.classList.toggle("active", href === "#/" ? route === "" : route.startsWith(href.slice(2)));
    });
  }

  // ------------------------------------------------------------------ shared blocks
  function marketCards(d) {
    const bi = d.buffett_indicator;
    const t = d.treasury_10y || {};
    const biCard = bi
      ? `<div class="card stat"><div class="label">Buffett Indicator (market value ÷ GDP)</div>
          <div class="value">${(bi.value * 100).toFixed(0)}%</div>
          <div class="gauge" title="Percentile of history since ${esc((bi.series_start || "").slice(0, 4))}"><i style="left:calc(${bi.percentile}% - 1px)"></i></div>
          <div class="sub"><b>${esc(bi.zone)}</b>: at or above ${bi.percentile.toFixed(0)}% of readings since ${esc((bi.series_start || "1945").slice(0, 4))} · avg ${(bi.historical_average * 100).toFixed(0)}% · ${fmtDate(bi.as_of)}</div></div>`
      : `<div class="card stat"><div class="label">Buffett Indicator</div><div class="value">–</div><div class="sub">Not available this run</div></div>`;
    const c = d.counts || {};
    return `<div class="grid stats">
      ${biCard}
      <div class="card stat"><div class="label">10-year Treasury yield</div><div class="value">${pct(t.value, 2)}</div>
        <div class="sub">The hurdle for owner-earnings yield · ${fmtDate(t.as_of)}${t.note ? " · " + esc(t.note) : ""}</div></div>
      <div class="card stat"><div class="label">Passed Buffett's knockouts</div><div class="value">${c.passed_knockouts ?? "–"}</div>
        <div class="sub">${c.knocked_out ?? 0} more were knocked out · ${esc((d.universe || {}).description || "")}</div></div>
      <div class="card stat"><div class="label">Data updated</div><div class="value" style="font-size:20px">${fmtDate(d.generated_at)}</div>
        <div class="sub">SEC EDGAR filings, end-of-day prices, FRED</div></div>
    </div>`;
  }

  // ------------------------------------------------------------------ leaderboard
  async function renderLeaderboard() {
    const d = await loadBuffett();
    if (!d) return emptyState();
    const byTicker = Object.fromEntries(d.companies.map((c) => [c.ticker, c]));
    const cols = MODULES.map((m) => {
      if (!m.live) {
        return `<section class="card col soon"><header><span style="font-weight:650">${esc(m.name)}</span><div class="style">${esc(m.style)}</div></header>
          <div class="empty">Coming soon</div></section>`;
      }
      const top = d.companies.filter((c) => c.verdict_rank <= 3 && visible(c)).slice(0, 10).map((c) => c.ticker);
      const items = top.map((t, i) => {
        const c = byTicker[t];
        return `<li><a href="#/buffett/${encodeURIComponent(t)}"><span class="rank">${i + 1}</span>
          ${logo(t)}<span><span class="tk">${esc(t)}</span> ${verdictPill(c.verdict)}<span class="nm">${esc(c.name)}</span></span></a></li>`;
      }).join("");
      return `<section class="card col"><header><a href="#/buffett">${esc(m.name)}</a><div class="style">${esc(m.style)}</div></header>
        <ol>${items || `<li class="empty muted small" style="padding:16px">No wonderful companies passed today.</li>`}</ol></section>`;
    }).join("");
    app.innerHTML = `<h1>Leaderboard</h1>
      <p class="lede">Each column is one investor's rules applied to US stocks over $300M. Columns are never blended. Click a column or ticker for the reasoning.</p>
      ${marketCards(d)}
      <div class="grid board">${cols}</div>
      <p class="note">Buffett column: Wonderful companies (quality score 80+) that passed every knockout, best price first.${state.hidden.size ? ` Hiding ${state.hidden.size} sector(s); change this on the Buffett page.` : ""}</p>`;
  }

  // ------------------------------------------------------------------ Buffett module view
  async function renderModule(keepSectorsOpen) {
    const d = await loadBuffett();
    if (!d) return emptyState();
    const cells = {};
    d.companies.filter(visible).forEach((c) => {
      const k = c.quality_grade + "|" + (c.price_rating || "");
      cells[k] = (cells[k] || 0) + 1;
    });
    const verdictOf = { "Wonderful|Amazing price": "Strong buy candidate", "Wonderful|Fair price": "Buffett buy zone", "Wonderful|Full price": "Watchlist",
      "Good/Fair|Amazing price": "Cigar butt", "Good/Fair|Fair price": "Pass", "Good/Fair|Full price": "Avoid",
      "Fails|Amazing price": "Value trap risk", "Fails|Fair price": "Avoid", "Fails|Full price": "Avoid" };
    let matrix = `<div class="h"></div>` + PRICE.map((p) => `<div class="h">${p}</div>`).join("");
    QUALITY.forEach((q) => {
      matrix += `<div class="h rh">${q}${q === "Wonderful" ? " (80+)" : q === "Good/Fair" ? " (60–79)" : " (&lt;60)"}</div>`;
      PRICE.forEach((p) => {
        const k = q + "|" + p;
        const v = verdictOf[k];
        matrix += `<button class="cell ${CELL_TONE[v] || ""} ${state.filter === k ? "sel" : ""}" data-cell="${esc(k)}">
          <div class="v">${esc(v)}</div><div class="n">${cells[k] || 0}</div></button>`;
      });
    });

    app.innerHTML = `<div class="crumbs"><a href="#/">Leaderboard</a> / Warren Buffett</div>
      <h1>Warren Buffett</h1>
      <p class="lede">${esc(d.question)} Quality and price are scored separately, then combined in the matrix. The list ranks quality first and price second. <a href="https://github.com/JohnLKellyJr/investor-screener/blob/main/docs/modules/buffett.md" target="_blank" rel="noopener">Read the rules</a>.</p>
      ${marketCards(d)}
      <h2>The Buffett matrix</h2>
      <div class="matrix">${matrix}</div>
      <div class="card section">
        <div class="toolbar">
          <input id="q" type="search" placeholder="Search ticker or name" value="${esc(state.search)}">
          ${sectorPicker(d)}
          ${state.filter ? `<button id="clear" class="pill neutral" style="border:0;cursor:pointer">${esc(verdictOf[state.filter])} ✕</button>` : ""}
          <span class="muted small" id="count"></span>
        </div>
        <div class="table-wrap"><table id="tbl"><thead><tr>
          <th>#</th><th class="sortable" data-sort="ticker">Company</th><th>Verdict</th>
          <th class="sortable num" data-sort="quality_score">Quality</th><th>Price</th>
          <th class="sortable num" data-sort="margin_of_safety">Margin of safety</th>
          <th class="sortable num" data-sort="owner_earnings_yield">Owner-earnings yield</th>
          <th class="sortable num" data-sort="market_cap">Market cap</th></tr></thead><tbody></tbody></table></div>
      </div>
      <div class="card section">
        <h3>Knocked out (${d.knocked_out.length})</h3>
        <p class="note" style="margin-top:-4px">Over $300M and profitable for the last 5 years, but failed a knockout rule. Companies with a loss in the last 5 years, REITs and utilities are not listed.</p>
        <div class="toolbar" style="margin-top:10px"><input id="kq" type="search" placeholder="Search knocked-out companies" value="${esc(state.koSearch)}"></div>
        <div class="table-wrap"><table id="ko"><thead><tr><th>Company</th><th>Failed</th><th class="num">Market cap</th></tr></thead><tbody></tbody></table></div>
      </div>`;

    app.querySelectorAll(".cell").forEach((b) => b.addEventListener("click", () => {
      state.filter = state.filter === b.dataset.cell ? null : b.dataset.cell;
      renderModule();
    }));
    const clear = document.getElementById("clear");
    if (clear) clear.addEventListener("click", () => { state.filter = null; renderModule(); });
    document.getElementById("q").addEventListener("input", (e) => { state.search = e.target.value; fillTable(d); });
    document.getElementById("kq").addEventListener("input", (e) => { state.koSearch = e.target.value; fillKnocked(d); });
    app.querySelectorAll("th.sortable").forEach((th) => th.addEventListener("click", () => {
      const key = th.dataset.sort;
      state.sort = state.sort && state.sort.key === key ? { key, dir: -state.sort.dir } : { key, dir: key === "ticker" ? 1 : -1 };
      fillTable(d);
    }));
    wireSectorPicker((open) => { renderModule(open); });
    if (keepSectorsOpen) { const det = app.querySelector("details.sectors"); if (det) det.open = true; }
    fillTable(d);
    fillKnocked(d);
  }

  function matches(c, q) {
    if (!q) return true;
    q = q.toLowerCase();
    return c.ticker.toLowerCase().includes(q) || (c.name || "").toLowerCase().includes(q);
  }

  function fillTable(d) {
    let rows = d.companies.filter((c) => matches(c, state.search) && visible(c));
    if (state.filter) rows = rows.filter((c) => c.quality_grade + "|" + (c.price_rating || "") === state.filter);
    if (state.sort) {
      const { key, dir } = state.sort;
      rows = rows.slice().sort((a, b) => {
        const x = a[key], y = b[key];
        if (x == null) return 1;
        if (y == null) return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * dir;
      });
    }
    document.getElementById("count").textContent = `${rows.length} of ${d.companies.length} companies`;
    const tb = document.querySelector("#tbl tbody");
    tb.innerHTML = rows.map((c, i) => `<tr class="link" data-t="${esc(c.ticker)}">
      <td class="muted small">${i + 1}</td>
      <td><div class="co">${logo(c.ticker)}<div><b>${esc(c.ticker)}</b> <span class="muted small">${esc(c.name)}</span><div class="muted small">${esc(c.sector_group || "")}</div></div></div></td>
      <td>${verdictPill(c.verdict)}${c.returns_declining ? ' <span class="pill mid" title="Recent returns are well below the 10-year median">Returns declining</span>' : ""}${c.share_count_changed ? ' <span class="pill mid" title="Share count changed a lot since the last annual report (merger or spin-off?)">Merger/spin-off?</span>' : ""}${c.recent_earnings_falling ? ' <span class="pill mid" title="Net income over the last 12 months is well below the last annual report">Earnings falling</span>' : ""}</td>
      <td class="num">${c.quality_score.toFixed(0)}<span class="bar"><i style="width:${Math.max(0, Math.min(100, c.quality_score))}%"></i></span></td>
      <td class="small">${esc(c.price_rating || "–")}</td>
      <td class="num">${pct(c.margin_of_safety, 0)}</td>
      <td class="num">${pct(c.owner_earnings_yield)}</td>
      <td class="num">${money(c.market_cap)}</td></tr>`).join("") || `<tr><td colspan="8" class="muted">No companies match.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/buffett/" + encodeURIComponent(tr.dataset.t); }));
  }

  function fillKnocked(d) {
    const rows = d.knocked_out.filter((c) => matches(c, state.koSearch) && visible(c)).slice(0, state.koSearch ? 200 : 25);
    const tb = document.querySelector("#ko tbody");
    tb.innerHTML = rows.map((c) => `<tr class="link" data-t="${esc(c.ticker)}"><td><div class="co">${logo(c.ticker)}<div><b>${esc(c.ticker)}</b> <span class="muted small">${esc(c.name)}</span></div></div></td>
      <td class="small">${c.failed_knockouts.map(esc).join(", ")}</td><td class="num">${money(c.market_cap)}</td></tr>`).join("")
      || `<tr><td colspan="3" class="muted">None.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/buffett/" + encodeURIComponent(tr.dataset.t); }));
  }

  // ------------------------------------------------------------------ company detail
  async function renderDetail(ticker) {
    await loadBuffett();
    const c = state.details[ticker] || (state.details[ticker] = await fetchJSON("buffett/" + encodeURIComponent(ticker) + ".json"));
    if (!c) {
      app.innerHTML = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/buffett">Warren Buffett</a> / ${esc(ticker)}</div>
        <div class="card empty-state"><h2>${esc(ticker)} is not in today's Buffett results</h2>
        <p class="muted" id="why">It may be under $300M, unprofitable in the last 5 years, a REIT or utility, or missing price data.</p></div>`;
      const ex = state.excluded || (state.excluded = await fetchJSON("buffett_excluded.json"));
      const why = document.getElementById("why");
      if (ex && why) {
        const REASONS = {
          no_10k: "No 10-K annual data in SEC filings (often a foreign company filing 20-F reports, or a fund).",
          excluded_type: "Excluded by the Buffett rules (REITs, utilities and SPACs are not scored).",
          too_short_or_losses: "Fewer than 7 years of annual data, or a loss in one of the last 5 years.",
          no_price: "No price data was available today.",
          below_min_cap: "Market cap is under $300M.",
          skipped_time_budget: "Not reached before today's run hit its time limit.",
        };
        const hit = (ex.companies || []).find((d) => d.ticker === ticker);
        if (hit) why.textContent = REASONS[hit.reason] || hit.reason;
        else if ((ex.pre_filtered_loss_last_year || []).includes(ticker)) why.textContent = "Reported a loss last year, so it fails the “no loss in 5 years” rule.";
        else why.textContent = "Not listed on NYSE or Nasdaq as common stock in SEC's ticker list.";
      }
      return;
    }
    const v = c.valuation || {};
    const cats = [];
    c.metrics.forEach((m) => { if (!cats.includes(m.category)) cats.push(m.category); });
    const metricRows = cats.map((cat) => `<tr class="cat"><td colspan="4">${esc(cat)}</td></tr>` +
      c.metrics.filter((m) => m.category === cat).map((m) => `<tr>
        <td>${esc(m.label)}${m.note ? `<div class="note">${esc(m.note)}</div>` : ""}</td>
        <td class="num">${esc(m.display)}</td><td>${ratingPill(m.rating)}</td><td class="rule">${esc(m.rule)}</td></tr>`).join("")).join("");
    const priceLines = (v.lines || []).map((m) => `<tr><td>${esc(m.label)}</td><td class="num">${esc(m.display)}</td><td>${ratingPill(m.rating)}</td><td class="rule">${esc(m.rule)}</td></tr>`).join("");
    const methods = (v.methods || []).map((m) => `<div class="method"><b>${esc(m.label)}</b><span class="num">${money(m.value)}</span><div class="d">${esc(m.detail)}</div></div>`).join("");
    const knock = c.knockouts.map((k) => `<li><span class="mark ${k.passed ? "pass" : "fail"}">${k.passed ? "✓" : "✕"}</span>
      <div><b>${esc(k.label)}</b> <span class="muted small">${esc(k.detail)}</span><div class="note" style="margin:0">${esc(k.rule)}</div></div></li>`).join("");
    const manual = c.manual_checklist.map((m) => `<li><span class="mark ${m.answer == null ? "" : String(m.answer).toLowerCase() === "no" || m.answer === false ? "fail" : "pass"}">${m.answer == null ? "?" : String(m.answer).toLowerCase() === "no" || m.answer === false ? "✕" : "✓"}</span>
      <div>${esc(m.question)}${m.answer != null && m.answer !== true && m.answer !== false ? ` <span class="muted small">(${esc(m.answer)})</span>` : ""}</div></li>`).join("");
    const isFin = c.kind === "bank" || c.kind === "insurer";
    const hist = c.history.map((h) => `<tr><td>${h.fy}</td><td class="num">${money(h.revenue)}</td><td class="num">${money(h.net_income)}</td>
      <td class="num">${h.eps == null ? "–" : h.eps.toFixed(2)}</td><td class="num">${pct(h.gross_margin, 0)}</td>
      <td class="num">${pct(isFin ? h.roe : h.roic, 0)}</td><td class="num">${money(h.free_cash_flow)}</td><td class="num">${money(h.owner_earnings)}</td></tr>`).join("");
    const edgar = c.latest_10k_url || (c.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=10-K` : null);

    app.innerHTML = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/buffett">Warren Buffett</a> / ${esc(c.ticker)}</div>
      <div class="head">
        <div><h1 class="co">${logo(c.ticker, true)}<span>${esc(c.name)} <span class="muted" style="font-weight:500">${esc(c.ticker)}</span></span></h1>
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}</div></div>
        <div style="text-align:right">${c.passed_knockouts ? verdictPill(c.verdict, "verdict") : `<span class="pill bad verdict">Knocked out</span>`}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${(c.warnings || []).map((w) => `<div class="warn">⚠ ${esc(w)}</div>`).join("")}
      <div class="grid stats">
        <div class="card stat"><div class="label">Quality score</div><div class="value">${c.quality_score.toFixed(0)} / 100</div><div class="sub">${esc(c.quality_grade)} · 80+ is Wonderful</div></div>
        <div class="card stat"><div class="label">Price</div><div class="value" style="font-size:22px">${esc(v.rating || "Not priced")}</div><div class="sub">Margin of safety ${pct(v.margin_of_safety, 0)}</div></div>
        <div class="card stat"><div class="label">Intrinsic value${(v.methods || []).length > 1 ? " (median of methods)" : ""}</div><div class="value">${money(v.intrinsic_value)}</div><div class="sub">${v.value_range ? `Range ${money(v.value_range[0])}–${money(v.value_range[1])} · ` : ""}vs. ${money(c.market_cap)} market value</div></div>
        <div class="card stat"><div class="label">${isFin ? "Earnings yield" : "Owner-earnings yield"}</div><div class="value">${pct(v.owner_earnings_yield)}</div><div class="sub">10-year Treasury ${pct(v.treasury_10y, 2)}</div></div>
      </div>
      <div class="grid two section">
        <div class="card"><h2>Knockout filters</h2><ul class="checks">${knock}</ul></div>
        <div class="card"><h2>Is it cheap?</h2>
          <table class="metrics"><tbody>${priceLines}</tbody></table>
          <div style="margin-top:12px">${methods || '<p class="muted">Not valued.</p>'}</div>
          ${v.range_detail ? `<p class="note">Value range: ${esc(v.range_detail)}.</p>` : v.value_range ? `<p class="note">Value range across the methods: ${money(v.value_range[0])} to ${money(v.value_range[1])}; the median is used.</p>` : ""}
          ${(v.notes || []).map((n) => `<p class="note">${esc(n)}</p>`).join("")}
        </div>
      </div>
      <div class="card section"><h2>Is it a wonderful company?</h2>
        <div class="table-wrap"><table class="metrics"><thead><tr><th>Metric</th><th class="num">Value</th><th>Rating</th><th>Rule</th></tr></thead><tbody>${metricRows}</tbody></table></div>
        ${c.years_of_data < 10 ? `<p class="note">Only ${c.years_of_data} years of data: ${3 * (10 - c.years_of_data)} points deducted.</p>` : ""}
      </div>
      <div class="card section"><h2>10-year history</h2>
        <div class="table-wrap"><table><thead><tr><th>FY</th><th class="num">Revenue</th><th class="num">Net income</th><th class="num">EPS</th>
        <th class="num">Gross margin</th><th class="num">${isFin ? "ROE" : "ROIC"}</th><th class="num">Free cash flow</th><th class="num">Owner earnings</th></tr></thead><tbody>${hist}</tbody></table></div>
      </div>
      <div class="grid two section">
        <div class="card"><h2>Manual checklist</h2><p class="note" style="margin-top:-6px">The screen can't judge these. Answer them in <code>config/buffett_overrides.yaml</code>; a "no" lowers the quality grade one step.</p><ul class="checks">${manual}</ul></div>
        <div class="card"><h2>Notes</h2>${(c.notes || []).length ? c.notes.map((n) => `<p class="note">${esc(n)}</p>`).join("") : '<p class="muted small">No data warnings.</p>'}
          <p class="note">Prices: ${esc(c.price_source || "–")}. Financials: SEC EDGAR XBRL (10-K annual figures).</p></div>
      </div>`;
  }

  // ------------------------------------------------------------------ router
  async function route() {
    const r = (location.hash || "#/").slice(2);
    setNav(r);
    window.scrollTo(0, 0);
    const parts = r.split("/").filter(Boolean);
    if (parts[0] === "buffett" && parts[1]) return renderDetail(decodeURIComponent(parts[1]).toUpperCase());
    if (parts[0] === "buffett") return renderModule();
    return renderLeaderboard();
  }
  window.addEventListener("hashchange", route);
  route();
})();
