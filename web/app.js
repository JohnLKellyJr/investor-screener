/* Investor Screener: static page that reads the pipeline's JSON output. No build step. */
(function () {
  "use strict";

  // Where the data lives: data/ next to the page (GitHub Pages build) or ../data/ (repo checkout).
  const DATA_BASES = ["data/", "../data/"];
  const MODULES = [
    { key: "buffett", name: "Warren Buffett", style: "Wonderful company at a fair price", live: true,
      photoFile: "img/investors/buffett.jpg", color: "#1fd1b2" },
    { key: "young", name: "Young Buffett", style: "1956–69: cheap, small, overlooked", live: true,
      photoFile: "img/investors/buffett.jpg", color: "#3aa0ff", href: "young-buffett" },
    { key: "lynch", name: "Peter Lynch", style: "Growth at a reasonable price", live: true, photoFile: "img/investors/lynch.jpg", color: "#ffb547" },
    { key: "druckenmiller", name: "Stan Druckenmiller", style: "Top-down macro (+ Soros flag)", color: "#ff7a59" },
    { key: "dalio", name: "Ray Dalio", style: "All Weather regimes", color: "#8b7cf6" },
    { key: "camillo", name: "Chris Camillo", style: "Social arbitrage (experimental)", color: "#ff5fa2" },
  ];
  // To use your own photo, put it in web/img/investors/ and set photoFile: "img/investors/<name>.jpg"
  // (and photoCredit: "who took it") on the investor above.
  // Investor portraits: freely licensed photos from Wikimedia Commons where one exists, loaded
  // from Commons with a link to the file page (author and licence). Initials show underneath
  // and stay visible when there is no free photo or it fails to load.
  const COMMONS = (f, w) => "https://commons.wikimedia.org/wiki/Special:FilePath/" + encodeURIComponent(f) + "?width=" + w;
  const COMMONS_PAGE = (f) => "https://commons.wikimedia.org/wiki/File:" + encodeURIComponent(f);
  function avatar(key, big) {
    const m = MODULES.find((x) => x.key === key);
    if (!m) return "";
    const initials = m.name.split(" ").map((w) => w[0]).join("").slice(0, 2);
    const src = m.photoFile ? m.photoFile : m.photo ? COMMONS(m.photo, big ? 160 : 80) : null;
    const img = src ? `<img src="${esc(src)}" alt="" loading="lazy" onerror="this.remove()">` : "";
    return `<span class="avatar${big ? " big" : ""}" style="--accent-bg:${m.color}" aria-hidden="true">${esc(initials)}${img}</span>`;
  }
  function photoCredit(key) {
    const m = MODULES.find((x) => x.key === key);
    if (m && m.photoFile) return m.photoCredit ? `<p class="note">Photo of ${esc(m.name)}: ${esc(m.photoCredit)}.</p>` : "";
    return m && m.photo ? `<p class="note">Photo of ${esc(m.name)}: <a href="${esc(COMMONS_PAGE(m.photo))}" target="_blank" rel="noopener">Wikimedia Commons</a> (author and licence on the file page).</p>` : "";
  }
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
  const state = { base: null, buffett: null, lynch: null, lynchDetails: {}, lynchFilter: null, lynchCat: null, lynchSearch: "", lynchSort: null, details: {}, filter: null, search: "", sort: null, koSearch: "",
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

  async function loadLynch() {
    if (state.lynch === null) state.lynch = (await fetchJSON("lynch.json")) || false;
    const d = state.lynch || null;
    if (d && d.demo) {
      const banner = document.getElementById("banner");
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
    const [d, ly, yb] = await Promise.all([loadBuffett(), loadLynch(), loadYoung()]);
    if (!d && !ly) return emptyState();
    const cols = MODULES.map((m) => {
      const head = `<header class="inv">${avatar(m.key)}<div><a href="#/${m.href || m.key}">${esc(m.name)}</a><div class="style">${esc(m.style)}</div></div></header>`;
      if (m.key === "buffett" && d) {
        const byTicker = Object.fromEntries(d.companies.map((c) => [c.ticker, c]));
        const top = d.companies.filter((c) => c.verdict_rank <= 3 && visible(c)).slice(0, 10).map((c) => c.ticker);
        const items = top.map((t, i) => {
          const c = byTicker[t];
          return `<li><a href="#/buffett/${encodeURIComponent(t)}"><span class="rank">${i + 1}</span>
            ${logo(t)}<span><span class="tk">${esc(t)}</span> ${verdictPill(c.verdict)}<span class="nm">${esc(c.name)}</span></span></a></li>`;
        }).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No wonderful companies passed today.</li>`}</ol></section>`;
      }
      if (m.key === "young" && yb) {
        const top = yb.companies.filter((c) => c.verdict_rank <= 3 && visible(c)).slice(0, 10);
        const items = top.map((c, i) => `<li><a href="#/young-buffett/${encodeURIComponent(c.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(c.ticker)}<span><span class="tk">${esc(c.ticker)}</span> ${youngPill(c.verdict)}<span class="nm">${(c.flags || []).length ? "⚠ " + esc(c.flags[0]) + " · " : c.net_net ? "Net-net · " : ""}P/E ${num(c.pe, 1)} · ${money(c.market_cap)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No bargains without trap flags today.</li>`}</ol></section>`;
      }
      if (m.key === "lynch" && ly) {
        const top = ly.companies.filter((c) => c.verdict_rank <= 2 && !c.too_cheap && visible(c)).slice(0, 10);
        const items = top.map((c, i) => `<li><a href="#/lynch/${encodeURIComponent(c.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(c.ticker)}<span><span class="tk">${esc(c.ticker)}</span> ${lynchPill(c.verdict)}<span class="nm">${esc(c.category)} · PEG ${pegText(c)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No strong stories at a reasonable price today.</li>`}</ol></section>`;
      }
      return `<section class="card col soon"><header class="inv">${avatar(m.key)}<div><span style="font-weight:650">${esc(m.name)}</span><div class="style">${esc(m.style)}</div></div></header>
          <div class="empty">${m.live ? "No data yet" : "Coming soon"}</div></section>`;
    }).join("");
    app.innerHTML = `<h1>Leaderboard</h1>
      <p class="lede">Each column is one investor's rules applied to US stocks over $300M ($50M for Young Buffett). Columns are never blended. Click a column or ticker for the reasoning.</p>
      ${d ? marketCards(d) : ""}
      ${consensus(d, ly)}
      <div class="grid board">${cols}</div>
      <p class="note">Buffett column: Wonderful companies (quality score 80+) that passed every knockout, best price first. Young Buffett column: net-nets, Graham bargains, then cheap stocks with one trap flag (shown), from US stocks over $50M. Lynch column: strong stories (score 80+) that are undervalued or fairly priced, best story first; P/Es under 6 are left out until you check why they are so cheap.${state.hidden.size ? ` Hiding ${state.hidden.size} sector(s); change this on a module page.` : ""}</p>
`;
  }

  // Where the investors agree: stocks that one investor rates a buy and at least one other rates
  // a buy or highly. Each investor's own verdict is shown; nothing is blended into one score.
  function consensus(d, ly) {
    if (!d || !ly) return "";
    const views = {};
    const add = (t, row, key, level, href, pill) => {
      (views[t] = views[t] || { ticker: t, name: row.name, sector_group: row.sector_group, list: [] }).list.push({ key, level, href, pill, rank: row.verdict_rank });
    };
    d.companies.forEach((c) => {
      const level = c.verdict_rank <= 2 ? 2 : c.verdict_rank === 3 ? 1 : 0;
      if (level) add(c.ticker, c, "buffett", level, "#/buffett/" + encodeURIComponent(c.ticker), verdictPill(c.verdict));
    });
    ly.companies.forEach((c) => {
      const level = c.too_cheap ? 0 : c.verdict_rank <= 2 ? 2 : c.verdict_rank <= 4 ? 1 : 0;
      if (level) add(c.ticker, c, "lynch", level, "#/lynch/" + encodeURIComponent(c.ticker), lynchPill(c.verdict));
    });
    const top = Object.values(views)
      .filter((v) => v.list.length >= 2 && v.list.some((x) => x.level === 2) && visible(v))
      .sort((a, b) => b.list.filter((x) => x.level === 2).length - a.list.filter((x) => x.level === 2).length
        || b.list.reduce((s, x) => s + x.level, 0) - a.list.reduce((s, x) => s + x.level, 0)
        || a.list.reduce((s, x) => s + x.rank, 0) - b.list.reduce((s, x) => s + x.rank, 0)
        || a.ticker.localeCompare(b.ticker))
      .slice(0, 5);
    if (!top.length) return "";
    const cards = top.map((v) => `<div class="card agree">
        <div class="co">${logo(v.ticker)}<div><b>${esc(v.ticker)}</b><div class="muted small nm">${esc(v.name)}</div></div></div>
        <ul>${v.list.map((x) => `<li><a href="${x.href}">${avatar(x.key)}<span>${x.pill}</span></a></li>`).join("")}</ul>
      </div>`).join("");
    return `<h2>Where the investors agree</h2>
      <p class="note" style="margin:-6px 0 12px">Stocks one investor rates a buy and another rates a buy or highly (Buffett: Watchlist; Lynch: Watchlist or Cheap, check the story). Each investor's own verdict is shown; nothing is averaged. Stocks rated a buy by more investors come first, then the strongest verdicts.</p>
      <div class="grid agree-row">${cards}</div>`;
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

    app.innerHTML = `<div class="crumbs"><a href="#/">Leaderboard</a> / Warren Buffett</div>${buffettTabs("classic")}
      <h1 class="co">${avatar("buffett", true)}<span>Warren Buffett</span></h1>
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
      </div>
      ${photoCredit("buffett")}`;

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
    await Promise.all([loadBuffett(), loadLynch()]);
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
    const ly = state.lynch && state.lynch.companies.find((x) => x.ticker === c.ticker);

    app.innerHTML = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/buffett">Warren Buffett</a> / ${esc(c.ticker)}</div>
      <div class="head">
        <div><h1 class="co">${logo(c.ticker, true)}<span>${esc(c.name)} <span class="muted" style="font-weight:500">${esc(c.ticker)}</span></span></h1>
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${ly ? ` · <a href="#/lynch/${encodeURIComponent(c.ticker)}">Lynch's view</a> ${lynchPill(ly.verdict)}` : ""}</div></div>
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

  // ------------------------------------------------------------------ Peter Lynch module
  const STORY = ["Strong", "Mixed", "Weak"];
  const LPRICE = ["Undervalued", "Fairly priced", "Overpriced"];
  const LYNCH_VERDICT = {
    "Strong|Undervalued": "Lynch buy candidate", "Strong|Fairly priced": "Good stock, fair price", "Strong|Overpriced": "Watchlist",
    "Mixed|Undervalued": "Cheap, check the story", "Mixed|Fairly priced": "Pass", "Mixed|Overpriced": "Avoid",
    "Weak|Undervalued": "Value trap risk", "Weak|Fairly priced": "Avoid", "Weak|Overpriced": "Avoid",
  };
  const LYNCH_TONE = { "Lynch buy candidate": "good", "Good stock, fair price": "good", "Watchlist": "mid",
    "Cheap, check the story": "mid", "Pass": "neutral", "Avoid": "bad", "Value trap risk": "bad" };
  const LYNCH_CELL = { good: "t-good", mid: "t-watch", bad: "t-bad", neutral: "" };
  const lynchPill = (v, cls = "") => (v ? `<span class="pill ${LYNCH_TONE[v] || "neutral"} ${cls}">${esc(v)}</span>` : `<span class="pill neutral ${cls}">Not priced</span>`);
  const num = (x, d = 2) => (x == null ? "–" : x.toFixed(d));
  const usesPeg = (c) => c.category !== "Turnaround" && c.category !== "Asset play";
  const pegText = (c) => (usesPeg(c) ? num(c.peg_dividend_adjusted) : "n/a");

  async function renderLynch(keepSectorsOpen) {
    const d = await loadLynch();
    if (!d) return emptyState();
    const inCat = (c) => !state.lynchCat || c.category === state.lynchCat;
    const cells = {};
    d.companies.filter((c) => visible(c) && inCat(c)).forEach((c) => {
      const k = c.story_grade + "|" + (c.price_rating || "");
      cells[k] = (cells[k] || 0) + 1;
    });
    let matrix = `<div class="h"></div>` + LPRICE.map((p) => `<div class="h">${p}</div>`).join("");
    STORY.forEach((q) => {
      matrix += `<div class="h rh">${q} story${q === "Strong" ? " (80+)" : q === "Mixed" ? " (55–79)" : " (&lt;55)"}</div>`;
      LPRICE.forEach((p) => {
        const k = q + "|" + p;
        const v = LYNCH_VERDICT[k];
        matrix += `<button class="cell ${LYNCH_CELL[LYNCH_TONE[v]] || ""} ${state.lynchFilter === k ? "sel" : ""}" data-cell="${esc(k)}">
          <div class="v">${esc(v)}</div><div class="n">${cells[k] || 0}</div></button>`;
      });
    });
    const catCounts = {};
    d.companies.filter(visible).forEach((c) => { catCounts[c.category] = (catCounts[c.category] || 0) + 1; });
    const chips = [`<button class="chip ${state.lynchCat ? "" : "sel"}" data-cat="">All <span>${d.companies.filter(visible).length}</span></button>`]
      .concat((d.categories || []).map((c) => `<button class="chip ${state.lynchCat === c ? "sel" : ""}" data-cat="${esc(c)}">${esc(c)} <span>${catCounts[c] || 0}</span></button>`)).join("");
    const blurb = state.lynchCat && d.category_blurbs ? `<p class="note" style="margin:-4px 0 16px">${esc(d.category_blurbs[state.lynchCat])}</p>` : "";
    const c = d.counts || {};

    app.innerHTML = `<div class="crumbs"><a href="#/">Leaderboard</a> / Peter Lynch</div>
      <h1 class="co">${avatar("lynch", true)}<span>Peter Lynch</span></h1>
      <p class="lede">${esc(d.question)} Each stock is sorted into one of Lynch's six categories, checked with the tests he used for that kind of stock, and priced with the PEG ratio. <a href="https://github.com/JohnLKellyJr/investor-screener/blob/main/docs/modules/lynch.md" target="_blank" rel="noopener">Read the rules</a>.</p>
      <div class="grid stats">
        <div class="card stat"><div class="label">Stocks scored</div><div class="value">${d.companies.length}</div><div class="sub">Profitable over the last 12 months, 5+ years of data · ${esc((d.universe || {}).description || "")}</div></div>
        <div class="card stat"><div class="label">Lynch buy candidates</div><div class="value">${(c.verdicts || {})["Lynch buy candidate"] || 0}</div><div class="sub">Strong story (80+) and PEG under 0.75</div></div>
        <div class="card stat"><div class="label">Fast growers</div><div class="value">${(c.categories || {})["Fast grower"] || 0}</div><div class="sub">Earnings up 15%+ a year for 5 years</div></div>
        <div class="card stat"><div class="label">Data updated</div><div class="value" style="font-size:20px">${fmtDate(d.generated_at)}</div><div class="sub">SEC EDGAR filings, end-of-day prices</div></div>
      </div>
      <h2>Categories</h2>
      <div class="chips">${chips}</div>
      ${blurb}
      <h2>Story and price</h2>
      <div class="matrix">${matrix}</div>
      <div class="card section">
        <div class="toolbar">
          <input id="q" type="search" placeholder="Search ticker or name" value="${esc(state.lynchSearch)}">
          ${sectorPicker(d)}
          ${state.lynchFilter ? `<button id="clear" class="pill neutral" style="border:0;cursor:pointer">${esc(LYNCH_VERDICT[state.lynchFilter])} ✕</button>` : ""}
          <span class="muted small" id="count"></span>
        </div>
        <div class="table-wrap"><table id="tbl"><thead><tr>
          <th>#</th><th class="sortable" data-sort="ticker">Company</th><th class="sortable" data-sort="category">Category</th><th>Verdict</th>
          <th class="sortable num" data-sort="story_score">Story</th>
          <th class="sortable num" data-sort="peg_dividend_adjusted" title="P/E ÷ (EPS growth + dividend yield)">PEG</th>
          <th class="sortable num" data-sort="pe">P/E</th>
          <th class="sortable num" data-sort="growth_5y">EPS growth (5y)</th>
          <th class="sortable num" data-sort="dividend_yield">Yield</th>
          <th class="sortable num" data-sort="market_cap">Market cap</th></tr></thead><tbody></tbody></table></div>
        <p class="note">PEG here is dividend-adjusted, Lynch's refinement for dividend payers: P/E ÷ (EPS growth % + dividend yield %). Turnarounds and asset plays are priced on recovery earnings or assets instead, so their PEG shows n/a. Within each verdict the best story comes first, with the lowest PEG breaking ties; stocks flagged "Too cheap?" come last.</p>
      </div>`;

    app.querySelectorAll(".cell").forEach((b) => b.addEventListener("click", () => {
      state.lynchFilter = state.lynchFilter === b.dataset.cell ? null : b.dataset.cell;
      renderLynch();
    }));
    app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
      state.lynchCat = b.dataset.cat || null;
      renderLynch();
    }));
    const clear = document.getElementById("clear");
    if (clear) clear.addEventListener("click", () => { state.lynchFilter = null; renderLynch(); });
    document.getElementById("q").addEventListener("input", (e) => { state.lynchSearch = e.target.value; fillLynch(d); });
    app.querySelectorAll("th.sortable").forEach((th) => th.addEventListener("click", () => {
      const key = th.dataset.sort;
      const asc = key === "ticker" || key === "category" || key === "peg_dividend_adjusted" || key === "pe";
      state.lynchSort = state.lynchSort && state.lynchSort.key === key ? { key, dir: -state.lynchSort.dir } : { key, dir: asc ? 1 : -1 };
      fillLynch(d);
    }));
    wireSectorPicker((open) => { renderLynch(open); });
    if (keepSectorsOpen) { const det = app.querySelector("details.sectors"); if (det) det.open = true; }
    fillLynch(d);
  }

  function fillLynch(d) {
    let rows = d.companies.filter((c) => matches(c, state.lynchSearch) && visible(c) && (!state.lynchCat || c.category === state.lynchCat));
    if (state.lynchFilter) rows = rows.filter((c) => c.story_grade + "|" + (c.price_rating || "") === state.lynchFilter);
    if (state.lynchSort) {
      const { key, dir } = state.lynchSort;
      const val = (c) => (key === "peg_dividend_adjusted" && !usesPeg(c) ? null : c[key]);
      rows = rows.slice().sort((a, b) => {
        const x = val(a), y = val(b);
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
      <td class="small">${esc(c.category)}</td>
      <td>${lynchPill(c.verdict)}${c.too_cheap ? ' <span class="pill bad" title="P/E under 6: Lynch warned a very low P/E usually means the market expects earnings to fall">Too cheap?</span>' : ""}${c.insider_buying ? ' <span class="pill good" title="Officers or directors bought shares on the open market in the last 12 months">Insiders buying</span>' : ""}${c.recent_earnings_falling ? ' <span class="pill mid" title="Net income over the last 12 months is well below the last annual report">Earnings falling</span>' : ""}${c.share_count_changed ? ' <span class="pill mid" title="Share count changed a lot since the last annual report (merger or spin-off?)">Merger/spin-off?</span>' : ""}</td>
      <td class="num">${c.story_score.toFixed(0)}<span class="bar"><i style="width:${Math.max(0, Math.min(100, c.story_score))}%"></i></span></td>
      <td class="num">${pegText(c)}</td>
      <td class="num">${num(c.pe, 1)}</td>
      <td class="num">${pct(c.growth_5y)}</td>
      <td class="num">${pct(c.dividend_yield)}</td>
      <td class="num">${money(c.market_cap)}</td></tr>`).join("") || `<tr><td colspan="10" class="muted">No companies match.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/lynch/" + encodeURIComponent(tr.dataset.t); }));
  }

  async function renderLynchDetail(ticker) {
    await Promise.all([loadLynch(), loadBuffett()]);
    const c = state.lynchDetails[ticker] || (state.lynchDetails[ticker] = await fetchJSON("lynch/" + encodeURIComponent(ticker) + ".json"));
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/lynch">Peter Lynch</a> / ${esc(ticker)}</div>`;
    if (!c) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>${esc(ticker)} is not in today's Lynch results</h2>
        <p class="muted" id="why">It may be under $300M, losing money over the last 12 months, a REIT, or missing price data.</p></div>`;
      const ex = state.lynchExcluded || (state.lynchExcluded = await fetchJSON("lynch_excluded.json"));
      const why = document.getElementById("why");
      if (ex && why) {
        const REASONS = {
          no_10k: "No 10-K annual data in SEC filings (often a foreign company filing 20-F reports, or a fund).",
          excluded_type: "Excluded: REITs and SPACs are not scored (their earnings per share don't mean what they do for other companies).",
          too_short: "Fewer than 5 years of annual data, so there is no growth rate to judge.",
          losing_money: "Lost money over the last 12 months, so there is no P/E or PEG. Lynch's turnarounds are scored once they are profitable again.",
          no_price: "No price data was available today.",
          below_min_cap: "Market cap is under $300M.",
          skipped_time_budget: "Not reached before today's run hit its time limit.",
        };
        const hit = (ex.companies || []).find((x) => x.ticker === ticker);
        why.textContent = hit ? (REASONS[hit.reason] || hit.reason) : "Not listed on NYSE or Nasdaq as common stock in SEC's ticker list.";
      }
      return;
    }
    const groups = [];
    c.metrics.forEach((m) => { if (!groups.includes(m.category)) groups.push(m.category); });
    const metricRows = groups.map((g) => `<tr class="cat"><td colspan="4">${esc(g)}${g === "Price" ? " (sets the price rating, not the story score)" : ""}</td></tr>` +
      c.metrics.filter((m) => m.category === g).map((m) => `<tr>
        <td>${esc(m.label)}${m.note ? `<div class="note">${esc(m.note)}</div>` : ""}</td>
        <td class="num">${esc(m.display)}</td><td>${ratingPill(m.rating)}</td><td class="rule">${esc(m.rule)}</td></tr>`).join("")).join("");
    const hist = c.history.map((h) => `<tr><td>${h.fy}</td><td class="num">${money(h.revenue)}</td><td class="num">${money(h.net_income)}</td>
      <td class="num">${h.eps == null ? "–" : h.eps.toFixed(2)}</td><td class="num">${pct(h.eps_growth, 0)}</td>
      <td class="num">${money(h.inventory)}</td><td class="num">${num(h.debt_to_equity)}</td><td class="num">${money(h.net_cash)}</td><td class="num">${money(h.dividends)}</td></tr>`).join("");
    const manual = c.manual_checklist.map((m) => {
      const no = m.answer === false || String(m.answer).toLowerCase() === "no";
      return `<li><span class="mark ${m.answer == null ? "" : no ? "fail" : "pass"}">${m.answer == null ? "?" : no ? "✕" : "✓"}</span>
        <div>${esc(m.question)}${m.answer != null && m.answer !== true && m.answer !== false ? ` <span class="muted small">(${esc(m.answer)})</span>` : ""}</div></li>`;
    }).join("");
    const edgar = c.latest_10k_url || (c.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=10-K` : null);
    const buff = state.buffett && state.buffett.companies.concat(state.buffett.knocked_out || []).find((x) => x.ticker === c.ticker);
    const peg = usesPeg(c);
    const main = c.metrics[0] || {};

    app.innerHTML = `${crumbs}
      <div class="head">
        <div><h1 class="co">${logo(c.ticker, true)}<span>${esc(c.name)} <span class="muted" style="font-weight:500">${esc(c.ticker)}</span></span></h1>
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${buff ? ` · <a href="#/buffett/${encodeURIComponent(c.ticker)}">Buffett's view</a> ${buff.passed_knockouts ? verdictPill(buff.verdict) : '<span class="pill bad">Knocked out</span>'}` : ""}</div></div>
        <div style="text-align:right">${lynchPill(c.verdict, "verdict")}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${(c.warnings || []).map((w) => `<div class="warn">⚠ ${esc(w)}</div>`).join("")}
      <div class="grid stats">
        <div class="card stat"><div class="label">Lynch category</div><div class="value" style="font-size:22px">${esc(c.category)}</div><div class="sub">${esc(c.category_reason)}</div></div>
        <div class="card stat"><div class="label">Story score</div><div class="value">${c.story_score.toFixed(0)} / 100</div><div class="sub">${esc(c.story_grade)} · 80+ is Strong</div></div>
        <div class="card stat"><div class="label">${peg ? "PEG (dividend-adjusted)" : esc(main.label || "Price")}</div><div class="value">${peg ? num(c.peg_dividend_adjusted) : esc(main.display || "–")}</div>
          <div class="sub">${esc(c.price_rating || "Not priced")} · P/E ${num(c.pe, 1)}${peg ? ` ÷ (growth ${pct(c.growth_used)} + yield ${pct(c.dividend_yield)})` : ""}</div></div>
        <div class="card stat"><div class="label">Lynch fair value</div><div class="value">${money(c.fair_value)}</div>
          <div class="sub">${c.upside == null ? "" : (c.upside >= 0 ? "+" : "") + pct(c.upside, 0) + " vs market value · "}${esc(c.fair_value_rule || "")}</div></div>
      </div>
      <div class="card section"><h2>What kind of stock is it?</h2>
        <p style="margin:0 0 6px"><b>${esc(c.category)}.</b> ${esc(c.category_blurb)}</p>
        <p class="note">Why: ${esc(c.category_reason)} EPS growth per year: ${pct(c.growth_3y)} (3 years), ${pct(c.growth_5y)} (5 years), ${pct(c.growth_10y)} (10 years).</p>
      </div>
      <div class="card section"><h2>Lynch's checks for a ${esc(c.category.toLowerCase())}</h2>
        <div class="table-wrap"><table class="metrics"><thead><tr><th>Check</th><th class="num">Value</th><th>Rating</th><th>Rule</th></tr></thead><tbody>${metricRows}</tbody></table></div>
      </div>
      <div class="card section"><h2>History</h2>
        <div class="table-wrap"><table><thead><tr><th>FY</th><th class="num">Revenue</th><th class="num">Net income</th><th class="num">EPS</th><th class="num">EPS growth</th>
        <th class="num">Inventory</th><th class="num">Debt ÷ equity</th><th class="num">Net cash</th><th class="num">Dividends</th></tr></thead><tbody>${hist}</tbody></table></div>
      </div>
      <div class="grid two section">
        <div class="card"><h2>Manual checklist</h2><p class="note" style="margin-top:-6px">The screen can't judge these. Answer them in <code>config/lynch_overrides.yaml</code>; a "no" lowers the story grade one step.</p><ul class="checks">${manual}</ul></div>
        <div class="card"><h2>Notes</h2>${(c.notes || []).length ? c.notes.map((n) => `<p class="note">${esc(n)}</p>`).join("") : '<p class="muted small">No data warnings.</p>'}
          <p class="note">P/E uses the last 12 months of net income from the latest 10-Q where available. Prices: ${esc(c.price_source || "–")}. Financials: SEC EDGAR XBRL.</p></div>
      </div>`;
  }

  // ------------------------------------------------------------------ Young Buffett (1956–69)
  const YOUNG_TONE = { "Net-net bargain": "good", "Graham bargain": "good", "Cheap, check the traps": "mid",
    "Cheap enough to watch": "neutral", "Likely value trap": "bad", "Not a bargain": "bad" };
  const youngPill = (v, cls = "") => `<span class="pill ${YOUNG_TONE[v] || "neutral"} ${cls}">${esc(v || "–")}</span>`;
  const buffettTabs = (active) => `<div class="tabs">
      <a href="#/buffett" class="${active === "classic" ? "sel" : ""}">Classic Buffett <span>wonderful company, fair price</span></a>
      <a href="#/young-buffett" class="${active === "young" ? "sel" : ""}">Young Buffett (1956–69) <span>cheap, small, overlooked</span></a></div>`;

  async function loadYoung() {
    if (state.young === undefined) state.young = (await fetchJSON("young_buffett.json")) || null;
    return state.young;
  }

  async function renderYoung(keepSectorsOpen) {
    const d = await loadYoung();
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / Young Buffett</div>`;
    if (!d) {
      app.innerHTML = `${crumbs}${buffettTabs("young")}<div class="card empty-state"><h2>No Young Buffett data yet</h2>
        <p class="muted">It appears after the next pipeline run (click "Run workflow" in GitHub Actions).</p></div>`;
      return;
    }
    const counts = {};
    d.companies.filter(visible).forEach((c) => { counts[c.verdict] = (counts[c.verdict] || 0) + 1; });
    const order = d.verdict_order || Object.keys(YOUNG_TONE);
    const chips = [`<button class="chip ${state.youngFilter ? "" : "sel"}" data-v="">All <span>${d.companies.filter(visible).length}</span></button>`]
      .concat(order.map((v) => `<button class="chip ${state.youngFilter === v ? "sel" : ""}" data-v="${esc(v)}">${esc(v)} <span>${counts[v] || 0}</span></button>`)).join("");
    const c = d.counts || {};
    app.innerHTML = `${crumbs}${buffettTabs("young")}
      <h1 class="co">${avatar("young", true)}<span>Young Buffett <span class="muted" style="font-weight:500">1956–69 partnership years</span></span></h1>
      <p class="lede">${esc(d.question)} With small sums, Buffett earned about 30% a year buying stocks Benjamin Graham would call bargains: below the value of their net current assets, cheap on earnings and book, and too small for big funds to notice. This list doesn't ask whether the business is wonderful (that's the classic tab). It asks whether the price is low enough that an ordinary business still pays, and flags the usual value traps. <a href="https://github.com/JohnLKellyJr/investor-screener/blob/main/docs/modules/young_buffett.md" target="_blank" rel="noopener">Read the rules</a>.</p>
      <div class="grid stats">
        <div class="card stat"><div class="label">Stocks scored</div><div class="value">${d.companies.length}</div><div class="sub">${esc((d.universe || {}).description || "")}</div></div>
        <div class="card stat"><div class="label">Net-nets</div><div class="value">${c.net_nets ?? 0}</div><div class="sub">Priced below two-thirds of current assets minus all liabilities</div></div>
        <div class="card stat"><div class="label">Bargains with no trap flags</div><div class="value">${((c.verdicts || {})["Net-net bargain"] || 0) + ((c.verdicts || {})["Graham bargain"] || 0)}</div><div class="sub">Net-net bargains plus Graham bargains</div></div>
        <div class="card stat"><div class="label">Data updated</div><div class="value" style="font-size:20px">${fmtDate(d.generated_at)}</div><div class="sub">SEC EDGAR filings, end-of-day prices</div></div>
      </div>
      <div class="card section playbook"><h2>How young Buffett used a list like this</h2><ul>
        <li><b>Net-nets were bought as a basket.</b> Graham held many at once because some turn out to be traps; the cheap ones as a group still paid.</li>
        <li><b>His best ideas got big bets.</b> He put 25–40% of the partnership into a single stock when he was sure (American Express in 1964).</li>
        <li><b>He looked for a catalyst</b> that would close the gap: a buyback, a sale, a liquidation, or his own push as a shareholder (Dempster Mill).</li>
        <li><b>Smaller stocks trade thinly.</b> Check daily volume before buying, and expect bigger price swings than in the classic list.</li></ul></div>
      <h2>Verdicts</h2>
      <div class="chips">${chips}</div>
      <div class="card section">
        <div class="toolbar">
          <input id="q" type="search" placeholder="Search ticker or name" value="${esc(state.youngSearch || "")}">
          ${sectorPicker(d)}
          <span class="muted small" id="count"></span>
        </div>
        <div class="table-wrap"><table id="tbl"><thead><tr>
          <th>#</th><th class="sortable" data-sort="ticker">Company</th><th>Verdict</th>
          <th class="sortable num" data-sort="score">Bargain score</th>
          <th class="sortable num" data-sort="price_to_ncav" title="Market cap ÷ (current assets − all liabilities)">Price ÷ NCAV</th>
          <th class="sortable num" data-sort="pe">P/E</th>
          <th class="sortable num" data-sort="price_to_tangible_book">Price ÷ tangible book</th>
          <th class="sortable num" data-sort="market_cap">Market cap</th></tr></thead><tbody></tbody></table></div>
        <p class="note">Within each verdict, stocks with the fewest trap flags come first, then the highest bargain score (cheapness 50%, safety 30%, small size 20%). Banks, insurers, REITs and utilities are left out: Graham's balance-sheet tests don't fit them.</p>
      </div>`;
    app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => { state.youngFilter = b.dataset.v || null; renderYoung(); }));
    document.getElementById("q").addEventListener("input", (e) => { state.youngSearch = e.target.value; fillYoung(d); });
    app.querySelectorAll("th.sortable").forEach((th) => th.addEventListener("click", () => {
      const key = th.dataset.sort;
      const asc = ["ticker", "price_to_ncav", "pe", "price_to_tangible_book", "market_cap"].includes(key);
      state.youngSort = state.youngSort && state.youngSort.key === key ? { key, dir: -state.youngSort.dir } : { key, dir: asc ? 1 : -1 };
      fillYoung(d);
    }));
    wireSectorPicker((open) => { renderYoung(open); });
    if (keepSectorsOpen) { const det = app.querySelector("details.sectors"); if (det) det.open = true; }
    fillYoung(d);
  }

  function fillYoung(d) {
    let rows = d.companies.filter((c) => matches(c, state.youngSearch || "") && visible(c) && (!state.youngFilter || c.verdict === state.youngFilter));
    if (state.youngSort) {
      const { key, dir } = state.youngSort;
      rows = rows.slice().sort((a, b) => {
        const x = a[key], y = b[key];
        if (x == null) return 1;
        if (y == null) return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * dir;
      });
    }
    document.getElementById("count").textContent = `${rows.length} of ${d.companies.length} companies`;
    const tb = document.querySelector("#tbl tbody");
    tb.innerHTML = rows.slice(0, 400).map((c, i) => `<tr class="link" data-t="${esc(c.ticker)}">
      <td class="muted small">${i + 1}</td>
      <td><div class="co">${logo(c.ticker)}<div><b>${esc(c.ticker)}</b> <span class="muted small">${esc(c.name)}</span><div class="muted small">${esc(c.sector_group || "")}</div></div></div></td>
      <td>${youngPill(c.verdict)}${c.net_net ? ' <span class="pill good" title="Priced below two-thirds of net current asset value">Net-net</span>' : ""}${(c.flags || []).map((f) => ` <span class="pill mid" title="Value-trap warning">${esc(f)}</span>`).join("")}</td>
      <td class="num">${c.score.toFixed(0)}<span class="bar"><i style="width:${Math.max(0, Math.min(100, c.score))}%"></i></span></td>
      <td class="num">${c.price_to_ncav == null ? "–" : num(c.price_to_ncav) + "×"}</td>
      <td class="num">${num(c.pe, 1)}</td>
      <td class="num">${c.price_to_tangible_book == null ? "–" : num(c.price_to_tangible_book) + "×"}</td>
      <td class="num">${money(c.market_cap)}</td></tr>`).join("") || `<tr><td colspan="8" class="muted">No companies match.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/young-buffett/" + encodeURIComponent(tr.dataset.t); }));
  }

  async function renderYoungDetail(ticker) {
    await Promise.all([loadYoung(), loadBuffett()]);
    state.youngDetails = state.youngDetails || {};
    const c = state.youngDetails[ticker] || (state.youngDetails[ticker] = await fetchJSON("young_buffett/" + encodeURIComponent(ticker) + ".json"));
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/young-buffett">Young Buffett</a> / ${esc(ticker)}</div>`;
    if (!c) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>${esc(ticker)} is not in today's Young Buffett results</h2>
        <p class="muted" id="why">It may be under $50M, a bank, insurer, REIT or utility, have fewer than 5 years of data, or be missing price data.</p></div>`;
      const ex = state.youngExcluded || (state.youngExcluded = await fetchJSON("young_buffett_excluded.json"));
      const why = document.getElementById("why");
      if (ex && why) {
        const REASONS = {
          no_10k: "No 10-K annual data in SEC filings (often a foreign company filing 20-F reports, or a fund).",
          excluded_type: "Excluded: banks, insurers, REITs, utilities and SPACs don't fit Graham's balance-sheet tests.",
          too_short: "Fewer than 5 years of annual data.",
          no_price: "No price data was available today.",
          below_min_cap: "Market cap is under $50M.",
          skipped_time_budget: "Not reached before today's run hit its time limit.",
        };
        const hit = (ex.companies || []).find((x) => x.ticker === ticker);
        why.textContent = hit ? (REASONS[hit.reason] || hit.reason) : "Not listed on NYSE or Nasdaq as common stock in SEC's ticker list.";
      }
      return;
    }
    const groups = [];
    c.metrics.forEach((m) => { if (!groups.includes(m.category)) groups.push(m.category); });
    const metricRows = groups.map((g) => `<tr class="cat"><td colspan="4">${esc(g)}</td></tr>` +
      c.metrics.filter((m) => m.category === g).map((m) => `<tr>
        <td>${esc(m.label)}${m.note ? `<div class="note">${esc(m.note)}</div>` : ""}</td>
        <td class="num">${esc(m.display)}</td><td>${ratingPill(m.rating)}</td><td class="rule">${esc(m.rule)}</td></tr>`).join("")).join("");
    const hist = c.history.map((h) => `<tr><td>${h.fy}</td><td class="num">${money(h.revenue)}</td><td class="num">${money(h.net_income)}</td>
      <td class="num">${money(h.free_cash_flow)}</td><td class="num">${money(h.ncav)}</td><td class="num">${money(h.tangible_book)}</td></tr>`).join("");
    const manual = c.manual_checklist.map((m) => `<li><span class="mark">?</span><div>${esc(m.question)}</div></li>`).join("");
    const edgar = c.latest_10k_url || (c.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=10-K` : null);
    const buff = state.buffett && state.buffett.companies.concat(state.buffett.knocked_out || []).find((x) => x.ticker === c.ticker);
    const flags = (c.flags || []).concat(c.warnings || []);
    app.innerHTML = `${crumbs}
      <div class="head">
        <div><h1 class="co">${logo(c.ticker, true)}<span>${esc(c.name)} <span class="muted" style="font-weight:500">${esc(c.ticker)}</span></span></h1>
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${buff ? ` · <a href="#/buffett/${encodeURIComponent(c.ticker)}">Classic Buffett's view</a> ${buff.passed_knockouts ? verdictPill(buff.verdict) : '<span class="pill bad">Knocked out</span>'}` : ""}</div></div>
        <div style="text-align:right">${youngPill(c.verdict, "verdict")}${c.net_net ? ' <span class="pill good verdict">Net-net</span>' : ""}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${flags.map((w) => `<div class="warn">⚠ ${esc(w)}</div>`).join("")}
      <div class="grid stats">
        <div class="card stat"><div class="label">Bargain score</div><div class="value">${c.score.toFixed(0)} / 100</div><div class="sub">Cheapness 50% · safety 30% · small size 20%</div></div>
        <div class="card stat"><div class="label">Price ÷ net current assets</div><div class="value">${c.price_to_ncav == null ? "–" : num(c.price_to_ncav) + "×"}</div>
          <div class="sub">NCAV ${money(c.ncav)} · net-net below 0.67×</div></div>
        <div class="card stat"><div class="label">P/E on normal earnings</div><div class="value">${num(c.pe, 1)}</div><div class="sub">Earnings ${money(c.normal_earnings)} (lower of 3-year average and last 12 months)</div></div>
        <div class="card stat"><div class="label">Graham number</div><div class="value">${money(c.graham_value)}</div>
          <div class="sub">${c.upside == null ? "Needs positive earnings and tangible book" : (c.upside >= 0 ? "+" : "") + pct(c.upside, 0) + " vs market value · √(22.5 × earnings × tangible book)"}</div></div>
      </div>
      <div class="card section"><h2>Graham's tests</h2>
        <div class="table-wrap"><table class="metrics"><thead><tr><th>Test</th><th class="num">Value</th><th>Rating</th><th>Rule</th></tr></thead><tbody>${metricRows}</tbody></table></div>
      </div>
      <div class="card section"><h2>History</h2>
        <div class="table-wrap"><table><thead><tr><th>FY</th><th class="num">Revenue</th><th class="num">Net income</th><th class="num">Free cash flow</th>
        <th class="num">Net current assets</th><th class="num">Tangible book</th></tr></thead><tbody>${hist}</tbody></table></div>
      </div>
      <div class="grid two section">
        <div class="card"><h2>Before you buy</h2><p class="note" style="margin-top:-6px">Questions young Buffett would answer himself. The screen can't.</p><ul class="checks">${manual}</ul></div>
        <div class="card"><h2>Notes</h2>${(c.notes || []).length ? c.notes.map((n) => `<p class="note">${esc(n)}</p>`).join("") : '<p class="muted small">No data warnings.</p>'}
          <p class="note">Net current asset value = current assets − all liabilities, from the latest 10-K. Prices: ${esc(c.price_source || "–")}. Financials: SEC EDGAR XBRL.</p></div>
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
    if (parts[0] === "lynch" && parts[1]) { return renderLynchDetail(decodeURIComponent(parts[1]).toUpperCase()); }
    if (parts[0] === "lynch") return renderLynch();
    if (parts[0] === "young-buffett" && parts[1]) return renderYoungDetail(decodeURIComponent(parts[1]).toUpperCase());
    if (parts[0] === "young-buffett") return renderYoung();
    return renderLeaderboard();
  }
  window.addEventListener("hashchange", route);
  route();
})();
