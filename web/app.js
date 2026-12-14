/* Investor Screener: static page that reads the pipeline's JSON output. No build step. */
(function () {
  "use strict";

  // Where the data lives: data/ next to the page (GitHub Pages build) or ../data/ (repo checkout).
  const DATA_BASES = ["data/", "../data/"];
  const MODULES = [
    { key: "buffett", name: "Warren Buffett", style: "Wonderful company at a fair price", live: true,
      photoFile: "img/investors/buffett.jpg", color: "#1fd1b2" },
    { key: "young", name: "Young Buffett", style: "1956–69: cheap, small, overlooked", live: true,
      photoFile: "img/investors/young_buffett.jpg", color: "#3aa0ff", href: "young-buffett" },
    { key: "lynch", name: "Peter Lynch", style: "Growth at a reasonable price", live: true, photoFile: "img/investors/lynch.jpg", color: "#ffb547" },
    { key: "compounders", name: "Compounders", style: "Small companies that could 10× in 10–15 years", live: true,
      photoFile: "img/investors/compounders.jpg", initials: "10×", color: "#7bd44a", href: "compounders" },
    { key: "smith", name: "Terry Smith", style: "Good companies, fair price, do nothing", live: true, initials: "TS",
      photoFile: "img/investors/terry_smith.jpg", color: "#4f5bd5", href: "terry-smith" },
    { key: "akre", name: "Chuck Akre", style: "Three-legged stool: business, people, reinvestment", live: true, initials: "CA",
      photoFile: "img/investors/chuck_akre.jpg", color: "#c58b5a", href: "chuck-akre" },
    { key: "sleep", name: "Nick Sleep", style: "Scale economies shared", live: true, initials: "NS",
      photoFile: "img/investors/nick_sleep.jpg", color: "#f2d94e", href: "nick-sleep" },
    { key: "druckenmiller", name: "Stan Druckenmiller", style: "Liquidity and macro trends (+ Soros flag)", live: true, photoFile: "img/investors/druckenmiller.jpg", color: "#ff7a59" },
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
    const initials = m.initials || m.name.split(" ").map((w) => w[0]).join("").slice(0, 2);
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
  const brief = (html) => html.replace(/ candidate</g, "<");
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
  // Featured top 10: at most 3 from one sector, so one cheap sector (often banks and insurers)
  // cannot fill the list. The full tables on each investor's page still show everything.
  const TOP_PER_SECTOR = 3;
  function featured(list, n = 10, perSector = TOP_PER_SECTOR) {
    const per = {}, out = [];
    for (const c of list) {
      const g = c.sector_group || "Other";
      if ((per[g] || 0) >= perSector) continue;
      per[g] = (per[g] || 0) + 1;
      out.push(c);
      if (out.length === n) break;
    }
    return out;
  }

  async function renderLeaderboard() {
    const [d, ly, yb, dr, hb, sm, ak, sl] = await Promise.all([loadBuffett(), loadLynch(), loadYoung(), loadDruck(), loadCompounders(),
      loadQuality("smith"), loadQuality("akre"), loadQuality("sleep")]);
    const qd = { smith: sm, akre: ak, sleep: sl };
    const agree = consensus(d, ly, dr, yb, hb, qd);
    if (!d && !ly && !dr) return emptyState();
    const cols = MODULES.map((m) => {
      const head = `<header class="inv" style="--inv:${m.color}">${avatar(m.key)}<div><a href="#/${m.href || m.key}">${esc(m.name)}</a><div class="style">${esc(m.style)}</div></div></header>`;
      if (m.key === "buffett" && d) {
        const byTicker = Object.fromEntries(d.companies.map((c) => [c.ticker, c]));
        const top = featured(d.companies.filter((c) => c.verdict_rank <= 3 && visible(c))).map((c) => c.ticker);
        const items = top.map((t, i) => {
          const c = byTicker[t];
          return `<li><a href="#/buffett/${encodeURIComponent(t)}"><span class="rank">${i + 1}</span>
            ${logo(t)}<span><span class="tk">${esc(t)}</span> ${brief(verdictPill(c.verdict))}<span class="nm">${esc(c.name)}</span></span></a></li>`;
        }).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No wonderful companies passed today.</li>`}</ol></section>`;
      }
      if (m.key === "young" && yb) {
        const top = featured(yb.companies.filter((c) => c.verdict_rank <= 3 && visible(c)));
        const items = top.map((c, i) => `<li><a href="#/young-buffett/${encodeURIComponent(c.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(c.ticker)}<span><span class="tk">${esc(c.ticker)}</span> ${youngPill(c.verdict)}<span class="nm">${(c.flags || []).length ? "⚠ " + esc(c.flags[0]) + " · " : c.net_net ? "Net-net · " : ""}P/E ${num(c.pe, 1)} · ${money(c.market_cap)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No bargains without trap flags today.</li>`}</ol></section>`;
      }
      if (m.key === "compounders" && hb) {
        const top = featured(hb.companies.filter((c) => c.verdict_rank <= 2 && visible(c)));
        const items = top.map((c, i) => `<li><a href="#/compounders/${encodeURIComponent(c.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(c.ticker)}<span><span class="tk">${esc(c.ticker)}</span> ${compoundersPill(c.verdict, "", true)}<span class="nm">ROIC ${pct(c.roic, 0)} · sales +${pct(c.revenue_growth, 0)} · ${money(c.market_cap)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No small compounders at a sensible price today.</li>`}</ol></section>`;
      }
      if (QMOD[m.key] && qd[m.key]) {
        const q = QMOD[m.key];
        const top = featured(qd[m.key].companies.filter((c) => c.verdict_rank <= 2 && visible(c)));
        const items = top.map((c, i) => `<li><a href="#/${q.href}/${encodeURIComponent(c.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(c.ticker)}<span><span class="tk">${esc(c.ticker)}</span> ${qPill(m.key, c.verdict, "", true)}<span class="nm">${q.line(c)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">${esc(q.empty)}</li>`}</ol></section>`;
      }
      if (m.key === "lynch" && ly) {
        const top = featured(ly.companies.filter((c) => c.verdict_rank <= 2 && !c.too_cheap && visible(c)));
        const items = top.map((c, i) => `<li><a href="#/lynch/${encodeURIComponent(c.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(c.ticker)}<span><span class="tk">${esc(c.ticker)}</span> ${brief(lynchPill(c.verdict))}<span class="nm">${esc(c.category)} · PEG ${pegText(c)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <ol>${items || `<li class="empty muted small" style="padding:16px">No strong stories at a reasonable price today.</li>`}</ol></section>`;
      }
      if (m.key === "druckenmiller" && dr) {
        const top = dr.assets.filter((a) => a.verdict_rank <= 2).slice(0, 10);
        const g = dr.regime || {};
        const items = top.map((a, i) => `<li><a href="#/druckenmiller/${encodeURIComponent(a.ticker)}"><span class="rank">${i + 1}</span>
            ${logo(drName(a.ticker))}<span><span class="tk">${esc(drName(a.ticker))}</span> ${drPill(a.verdict)}<span class="nm">${esc(a.name)} · 6 mo ${signedPct(a.r6)}</span></span></a></li>`).join("");
        return `<section class="card col">${head}
          <div class="regime-line small"><a href="#/druckenmiller">Regime: <b>${esc(g.label || "–")}</b>${g.score != null ? " (" + g.score.toFixed(0) + "/100)" : ""}</a></div>
          <ol>${items || `<li class="empty muted small" style="padding:16px">Nothing has both the macro tailwind and a rising price today. Cash (T-bills) is a position too.</li>`}</ol></section>`;
      }
      return `<section class="card col soon"><header class="inv">${avatar(m.key)}<div><span style="font-weight:650">${esc(m.name)}</span><div class="style">${esc(m.style)}</div></div></header>
          <div class="empty">${m.live ? "No data yet" : "Coming soon"}</div></section>`;
    }).join("");
    app.innerHTML = `<h1>Leaderboard</h1>
      <p class="lede">Each column is one investor's rules applied to US stocks over $300M ($50M for Young Buffett and Compounders), or for Druckenmiller, to whole markets: stocks, bonds, T-bills, gold, currencies and bitcoin. Columns are never blended. Click a column or ticker for the reasoning.</p>
      <div class="lb-layout${agree ? "" : " solo"}">
        <div class="lb-main">${d ? marketCards(d) : ""}<div class="grid board">${cols}</div></div>
        ${agree}
      </div>
      <p class="note">Buffett column: Wonderful companies (quality score 80+) that passed every knockout, best price first. Young Buffett column: net-nets, Graham bargains, then cheap stocks with one trap flag (shown), from US stocks over $50M. Compounders column: small companies ($50M–$10B) with high returns on capital, fast sales and earnings growth and a P/E of 35 or less, candidates first; housing, fashion and cyclical industries are left out. Terry Smith column: good companies (quality score 80+: high returns on capital, high margins, real cash, little debt, growth, better than their industry) at a fair free cash flow yield first, then the pricey ones. Chuck Akre column: companies standing on all three legs (extraordinary business, talented management, reinvestment runway), fair price first. Nick Sleep column: growing companies that keep margins flat and pass savings to customers ("scale economies shared"), fair price first. Lynch column: strong stories (score 80+) that are undervalued or fairly priced, best story first; P/Es under 6 are left out until you check why they are so cheap. Druckenmiller column: markets (ETFs, gold, T-bills, bitcoin) with a macro tailwind and a rising price, then those with a rising price alone. Each stock column shows at most 3 companies from one sector, so cheap banks and insurers can't fill a list; the full tables keep them all.${state.hidden.size ? ` Hiding ${state.hidden.size} sector(s); change this on a module page.` : ""}</p>
`;
  }

  // Where the investors agree: stocks that one investor rates a buy and at least one other rates
  // a buy or highly. Each investor's own verdict is shown; nothing is blended into one score.
  function consensus(d, ly, dr, yb, hb, qd) {
    if (!d || !ly) return "";
    const views = {};
    const add = (t, row, key, level, href, pill) => {
      (views[t] = views[t] || { ticker: t, name: row.name, sector_group: row.sector_group, list: [] }).list.push({ key, level, href, pill, rank: row.verdict_rank });
    };
    d.companies.forEach((c) => {
      const level = c.verdict_rank <= 2 ? 2 : c.verdict_rank === 3 ? 1 : 0;
      if (level) add(c.ticker, c, "buffett", level, "#/buffett/" + encodeURIComponent(c.ticker), brief(verdictPill(c.verdict)));
    });
    ly.companies.forEach((c) => {
      const level = c.too_cheap ? 0 : c.verdict_rank <= 2 ? 2 : c.verdict_rank <= 4 ? 1 : 0;
      if (level) add(c.ticker, c, "lynch", level, "#/lynch/" + encodeURIComponent(c.ticker), brief(lynchPill(c.verdict)));
    });
    ((yb && yb.companies) || []).forEach((c) => {
      const level = c.verdict_rank <= 2 ? 2 : c.verdict_rank === 3 ? 1 : 0;
      if (level) add(c.ticker, c, "young", level, "#/young-buffett/" + encodeURIComponent(c.ticker), youngPill(c.verdict));
    });
    ((hb && hb.companies) || []).forEach((c) => {
      const level = c.verdict_rank <= 2 ? 2 : c.verdict_rank === 3 ? 1 : 0;
      if (level) add(c.ticker, c, "compounders", level, "#/compounders/" + encodeURIComponent(c.ticker), compoundersPill(c.verdict, "", true));
    });
    Object.entries(qd || {}).forEach(([key, data]) => ((data && data.companies) || []).forEach((c) => {
      const level = c.verdict_rank === 1 ? 2 : c.verdict_rank <= 3 ? 1 : 0;
      if (level) add(c.ticker, c, key, level, `#/${QMOD[key].href}/` + encodeURIComponent(c.ticker), qPill(key, c.verdict, "", true));
    }));
    // Druckenmiller rates markets, not stocks; his actual 13F holdings count as a supporting view.
    Object.entries((dr && dr.owned) || {}).forEach(([t, o]) => {
      if (views[t]) views[t].list.push({ key: "druckenmiller", level: 1, href: "#/druckenmiller/holdings", rank: 3,
        pill: `<span class="pill good" title="In Duquesne Family Office's latest 13F">Owns it${o.weight != null ? " · " + pct(o.weight, 1) : ""}</span>` });
    });
    const ranked = Object.values(views)
      .filter((v) => v.list.length >= 2 && v.list.some((x) => x.level === 2) && visible(v))
      .sort((a, b) => b.list.filter((x) => x.level === 2).length - a.list.filter((x) => x.level === 2).length
        || b.list.reduce((s, x) => s + x.level, 0) - a.list.reduce((s, x) => s + x.level, 0)
        || a.list.reduce((s, x) => s + x.rank, 0) - b.list.reduce((s, x) => s + x.rank, 0)
        || a.ticker.localeCompare(b.ticker));
    const top = featured(ranked, 5, 2);   // at most 2 of the 5 from one sector
    const rows = top.map((v, i) => {
      const buys = v.list.filter((x) => x.level === 2).length;
      return `<li>
        <div class="agree-head"><span class="agree-rank">${i + 1}</span>${logo(v.ticker)}
          <div class="agree-name"><b>${esc(v.ticker)}</b><span class="muted small">${esc(v.name)}</span></div>
          <span class="agree-count" title="${buys} rate it a buy, ${v.list.length} rate it highly">${v.list.length}/${MODULES.filter((m) => m.live).length}</span></div>
        <div class="agree-views">${v.list.map((x) => `<a href="${x.href}" title="${esc((MODULES.find((m) => m.key === x.key) || {}).name || "")}">${avatar(x.key)}${x.pill}</a>`).join("")}</div>
      </li>`;
    }).join("");
    return `<aside class="agree-panel" aria-label="Where the investors agree">
        <header><span class="agree-badge">★ Consensus</span><h2>Where the investors agree</h2>
          <p>Top ${top.length} stocks that one investor rates a buy and another rates a buy or highly.</p></header>
        <ol>${rows}</ol>
        <p class="agree-foot">Each investor's own verdict is shown; nothing is averaged. "Highly" means Buffett's Watchlist, Lynch's Watchlist or "Cheap, check the story", Young Buffett's "Cheap, check the traps", Compounders' "Great engine, wait for price", the "Pricey", "Nearly", "Early" or "Two legs" verdicts of Smith, Sleep and Akre, or Druckenmiller owning it (latest 13F). The number is how many investors rate it well. At most 2 of the 5 come from one sector.</p>
      </aside>`;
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
  // Plain-English summary for stocks at least one investor rates good or close to good (built by the pipeline).
  const SUMMARY_LINK = { buffett: "#/buffett/", lynch: "#/lynch/", young: "#/young-buffett/", compounders: "#/compounders/", smith: "#/terry-smith/", sleep: "#/nick-sleep/", akre: "#/chuck-akre/" };
  function summaryBox(c) {
    const s = c.summary;
    if (!s) return "";
    const pill = (v) => v.verdict === "Knocked out" ? '<span class="pill bad">Knocked out</span>'
      : v.module === "buffett" ? verdictPill(v.verdict) : v.module === "lynch" ? lynchPill(v.verdict) : v.module === "compounders" ? compoundersPill(v.verdict) : QMOD[v.module] ? qPill(v.module, v.verdict) : youngPill(v.verdict);
    const views = s.views.map((v) => `<a class="sum-view" href="${SUMMARY_LINK[v.module]}${encodeURIComponent(c.ticker)}">${avatar(v.module)}<span>${esc(v.name)}</span>${pill(v)}</a>`).join("");
    const list = (xs, cls, mark) => `<ul class="sum-list ${cls}">${xs.map((x) => `<li><span class="mark">${mark}</span>${esc(x)}</li>`).join("")}</ul>`;
    return `<section class="card summary-box" aria-label="Summary">
      <div class="sum-top"><span class="sum-badge">In short</span><p class="sum-head">${esc(s.headline)} <b>${esc(s.verdict_line)}</b></p></div>
      <div class="sum-views">${views}</div>
      <div class="sum-cols">
        <div><h3>Why it scores well</h3>${list(s.good, "good", "✓")}</div>
        <div><h3>The catch</h3>${list(s.catch, "catch", "!")}</div>
      </div>
      <p class="muted small sum-foot">A screen, not advice: each investor's verdict is shown as it is, never averaged. Read the latest annual report before buying.</p>
    </section>`;
  }

  // Claude's "investor's take" on a module's top picks: judgment the numbers miss, read from the 10-K (built by the pipeline).
  async function loadTakes() {
    if (state.takes === undefined) state.takes = (await fetchJSON("ai_takes.json")) || null;
  }
  const TAKE_TONE = {
    stance: { "Would buy": "good", "Would watch": "mid", "Would pass": "bad" },
    moat: { Strong: "good", Moderate: "mid", Weak: "bad" },
    concentration: { Low: "good", Medium: "mid", High: "bad" },
    disruption: { Low: "good", Medium: "mid", High: "bad" },
    management: { Good: "good", Mixed: "mid", Poor: "bad", Unclear: "neutral" },
  };
  const TAKE_PARTS = [["moat", "Moat", ""], ["concentration", "Concentration", " risk"], ["disruption", "Disruption", " risk"], ["management", "Management", ""]];
  function aiTakeBox(module, c) {
    const t = state.takes && state.takes.takes && (state.takes.takes[module] || {})[c.ticker];
    if (!t) return "";
    const m = MODULES.find((x) => x.key === module);
    const who = module === "compounders" ? "a compounder investor" : m ? m.name : "this investor";
    const pill = (kind, v, suffix) => `<span class="pill ${TAKE_TONE[kind][v] || "neutral"}">${esc(v)}${suffix || ""}</span>`;
    const tiles = TAKE_PARTS.filter(([k]) => t[k]).map(([k, label, suffix]) => `<div class="take-tile">
        <div class="take-tile-h"><b>${label}</b>${pill(k, t[k].rating, suffix)}</div><p>${esc(t[k].text)}</p></div>`).join("");
    return `<section class="card take-box" aria-label="Investor's take">
      <div class="take-top">${avatar(module)}<div class="take-title"><span class="take-badge">AI take</span>
        <h2>What would ${esc(who)} think?</h2></div>${pill("stance", t.stance)}</div>
      <p class="take-head">“${esc(t.headline)}”</p>
      <div class="take-grid">${tiles}</div>
      ${t.numbers_miss ? `<div class="take-miss"><b>What the numbers miss</b><p>${esc(t.numbers_miss)}</p></div>` : ""}
      ${t.bottom_line ? `<p class="take-bottom"><b>Bottom line.</b> ${esc(t.bottom_line)}</p>` : ""}
      <p class="muted small take-foot">Written by Claude (AI) on ${fmtDate(t.generated_at)} from the company's <a href="${esc(t.source)}" target="_blank" rel="noopener">latest 10-K</a>
        and the screen's numbers${t.screen_verdict ? ` (screen verdict then: ${esc(t.screen_verdict)})` : ""}. An AI's reading in the spirit of ${esc(who)}'s approach, not their own view and not advice. It can be wrong: check the filing.</p>
    </section>`;
  }

  async function renderDetail(ticker) {
    await Promise.all([loadTakes(), loadBuffett(), loadLynch(), loadDruck()]);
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
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${ly ? ` · <a href="#/lynch/${encodeURIComponent(c.ticker)}">Lynch's view</a> ${lynchPill(ly.verdict)}` : ""}${druckOwns(c.ticker)}</div></div>
        <div style="text-align:right">${c.passed_knockouts ? verdictPill(c.verdict, "verdict") : `<span class="pill bad verdict">Knocked out</span>`}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${summaryBox(c)}
      ${aiTakeBox("buffett", c)}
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
    await Promise.all([loadTakes(), loadLynch(), loadBuffett(), loadDruck()]);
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
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${buff ? ` · <a href="#/buffett/${encodeURIComponent(c.ticker)}">Buffett's view</a> ${buff.passed_knockouts ? verdictPill(buff.verdict) : '<span class="pill bad">Knocked out</span>'}` : ""}${druckOwns(c.ticker)}</div></div>
        <div style="text-align:right">${lynchPill(c.verdict, "verdict")}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${summaryBox(c)}
      ${aiTakeBox("lynch", c)}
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
    await Promise.all([loadTakes(), loadYoung(), loadBuffett(), loadDruck()]);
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
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${buff ? ` · <a href="#/buffett/${encodeURIComponent(c.ticker)}">Classic Buffett's view</a> ${buff.passed_knockouts ? verdictPill(buff.verdict) : '<span class="pill bad">Knocked out</span>'}` : ""}${druckOwns(c.ticker)}</div></div>
        <div style="text-align:right">${youngPill(c.verdict, "verdict")}${c.net_net ? ' <span class="pill good verdict">Net-net</span>' : ""}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${summaryBox(c)}
      ${aiTakeBox("young", c)}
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

  // ------------------------------------------------------------------ Compounders (10× in 10–15 years, after Christopher Mayer)
  const COMPOUND_TONE = { "Compounder candidate": "good", "Compounder in the making": "good", "Great engine, wait for price": "mid",
    "Fast grower, returns unproven": "mid", "Off your list": "neutral", "Not a compounder setup": "bad" };
  const COMPOUND_SHORT = { "Compounder candidate": "Candidate", "Compounder in the making": "Compounder" };
  const compoundersPill = (v, cls = "", short = false) => `<span class="pill ${COMPOUND_TONE[v] || "neutral"} ${cls}">${esc((short && COMPOUND_SHORT[v]) || v || "–")}</span>`;

  async function loadCompounders() {
    if (state.compounders === undefined) state.compounders = (await fetchJSON("compounders.json")) || null;
    return state.compounders;
  }

  async function renderCompounders(keepSectorsOpen) {
    const d = await loadCompounders();
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / Compounders</div>`;
    if (!d) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>No Compounders data yet</h2>
        <p class="muted">It appears after the next pipeline run (click "Run workflow" in GitHub Actions).</p></div>`;
      return;
    }
    const counts = {};
    d.companies.filter(visible).forEach((c) => { counts[c.verdict] = (counts[c.verdict] || 0) + 1; });
    const order = d.verdict_order || Object.keys(COMPOUND_TONE);
    const chips = [`<button class="chip ${state.compoundersFilter ? "" : "sel"}" data-v="">All <span>${d.companies.filter(visible).length}</span></button>`]
      .concat(order.map((v) => `<button class="chip ${state.compoundersFilter === v ? "sel" : ""}" data-v="${esc(v)}">${esc(v)} <span>${counts[v] || 0}</span></button>`)).join("");
    const c = d.counts || {};
    const v = c.verdicts || {};
    app.innerHTML = `${crumbs}
      <h1 class="co">${avatar("compounders", true)}<span>Compounders <span class="muted" style="font-weight:500">10× in 10–15 years, after Christopher Mayer</span></span></h1>
      <p class="lede">${esc(d.question)} The rules come from Christopher Mayer's <i>100 Baggers</i>, a study of the 365 US stocks that returned 100-to-1 between 1962 and 2014; the same traits drive smaller multi-baggers, so the target here is 10×. Most winners started small, earned high returns on capital for years, reinvested those profits to grow sales and earnings per share, and were bought at a P/E that left room to rise: earnings growth and a higher multiple, the "twin engines". This is a hunting list, not a buy list. <a href="https://github.com/JohnLKellyJr/investor-screener/blob/main/docs/modules/compounders.md" target="_blank" rel="noopener">Read the rules</a>.</p>
      <div class="grid stats">
        <div class="card stat"><div class="label">Stocks scored</div><div class="value">${d.companies.length}</div><div class="sub">${esc((d.universe || {}).description || "")}</div></div>
        <div class="card stat"><div class="label">Both engines running</div><div class="value">${c.twin_engines ?? 0}</div><div class="sub">ROIC 15%+, sales growth 12%+ and EPS growth 10%+ a year</div></div>
        <div class="card stat"><div class="label">Candidates and compounders</div><div class="value">${(v["Compounder candidate"] || 0) + (v["Compounder in the making"] || 0)}</div><div class="sub">${v["Compounder candidate"] || 0} candidate${(v["Compounder candidate"] || 0) === 1 ? "" : "s"} under $2B with no red flags</div></div>
        <div class="card stat"><div class="label">Data updated</div><div class="value" style="font-size:20px">${fmtDate(d.generated_at)}</div><div class="sub">SEC filings and insider reports, end-of-day prices</div></div>
      </div>
      <div class="card section playbook"><h2>How to use a list like this</h2><ul>
        <li><b>It takes time.</b> 10× in 12 years is about 21% a year; in 15 years, about 17%. "Buy right and hold on."</li>
        <li><b>Expect big drops.</b> Most fell 50% or more at some point along the way. Size positions so you can hold through that.</li>
        <li><b>Look for owner-operators.</b> Founders and managers with a big stake think long term. The screen counts what officers and directors reported owning; check the proxy statement too.</li>
        <li><b>Most won't make it.</b> Own several, add to the ones whose engines keep running, and sell when returns on capital fade, not when the price wobbles.</li></ul></div>
      <h2>Verdicts</h2>
      <div class="chips">${chips}</div>
      <div class="card section">
        <div class="toolbar">
          <input id="q" type="search" placeholder="Search ticker or name" value="${esc(state.compoundersSearch || "")}">
          ${sectorPicker(d)}
          <span class="muted small" id="count"></span>
        </div>
        <div class="table-wrap"><table id="tbl"><thead><tr>
          <th>#</th><th class="sortable" data-sort="ticker">Company</th><th>Verdict</th>
          <th class="sortable num" data-sort="score">Score</th>
          <th class="sortable num" data-sort="roic" title="Return on invested capital, 5-year median">ROIC</th>
          <th class="sortable num" data-sort="revenue_growth" title="Revenue growth per year, last 5 years">Sales growth</th>
          <th class="sortable num" data-sort="eps_growth" title="Earnings per share growth per year, last 5 years">EPS growth</th>
          <th class="sortable num" data-sort="pe">P/E</th>
          <th class="sortable num" data-sort="insider_pct" title="Owned by officers and directors (from their SEC filings in the last year; a lower bound)">Insiders own</th>
          <th class="sortable num" data-sort="market_cap">Market cap</th></tr></thead><tbody></tbody></table></div>
        <p class="note">Within each verdict, stocks with the fewest red flags come first, then the highest score (start small 10%, return on capital 25%, growth 30%, price 15%, owners and balance sheet 20%). Banks, insurers, REITs and utilities are left out because return on capital doesn't fit them. "Off your list" holds housing, fashion and clothing, and cyclical industries (oil, mining, metals, chemicals, autos, airlines and similar), which you said you avoid; semiconductors are kept.</p>
      </div>`;
    app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => { state.compoundersFilter = b.dataset.v || null; renderCompounders(); }));
    document.getElementById("q").addEventListener("input", (e) => { state.compoundersSearch = e.target.value; fillCompounders(d); });
    app.querySelectorAll("th.sortable").forEach((th) => th.addEventListener("click", () => {
      const key = th.dataset.sort;
      const asc = ["ticker", "pe", "market_cap"].includes(key);
      state.compoundersSort = state.compoundersSort && state.compoundersSort.key === key ? { key, dir: -state.compoundersSort.dir } : { key, dir: asc ? 1 : -1 };
      fillCompounders(d);
    }));
    wireSectorPicker((open) => { renderCompounders(open); });
    if (keepSectorsOpen) { const det = app.querySelector("details.sectors"); if (det) det.open = true; }
    fillCompounders(d);
  }

  function fillCompounders(d) {
    let rows = d.companies.filter((c) => matches(c, state.compoundersSearch || "") && visible(c) && (!state.compoundersFilter || c.verdict === state.compoundersFilter));
    if (state.compoundersSort) {
      const { key, dir } = state.compoundersSort;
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
      <td>${compoundersPill(c.verdict)}${c.off_list ? ` <span class="pill neutral">${esc(c.off_list)}</span>` : ""}${(c.flags || []).map((f) => ` <span class="pill mid" title="Red flag">${esc(f)}</span>`).join("")}</td>
      <td class="num">${c.score.toFixed(0)}<span class="bar"><i style="width:${Math.max(0, Math.min(100, c.score))}%"></i></span></td>
      <td class="num">${pct(c.roic, 0)}</td>
      <td class="num">${pct(c.revenue_growth, 0)}</td>
      <td class="num">${pct(c.eps_growth, 0)}</td>
      <td class="num">${num(c.pe, 1)}</td>
      <td class="num">${pct(c.insider_pct, 0)}</td>
      <td class="num">${money(c.market_cap)}</td></tr>`).join("") || `<tr><td colspan="10" class="muted">No companies match.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/compounders/" + encodeURIComponent(tr.dataset.t); }));
  }

  async function renderCompoundersDetail(ticker) {
    await Promise.all([loadTakes(), loadCompounders(), loadBuffett(), loadLynch(), loadDruck()]);
    state.compoundersDetails = state.compoundersDetails || {};
    const c = state.compoundersDetails[ticker] || (state.compoundersDetails[ticker] = await fetchJSON("compounders/" + encodeURIComponent(ticker) + ".json"));
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/compounders">Compounders</a> / ${esc(ticker)}</div>`;
    if (!c) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>${esc(ticker)} is not in today's Compounders results</h2>
        <p class="muted" id="why">It may be under $50M or over $10B, a bank, insurer, REIT or utility, have fewer than 6 years of data, or be missing price data.</p></div>`;
      const ex = state.compoundersExcluded || (state.compoundersExcluded = await fetchJSON("compounders_excluded.json"));
      const why = document.getElementById("why");
      if (ex && why) {
        const REASONS = {
          no_10k: "No 10-K annual data in SEC filings (often a foreign company filing 20-F reports, or a fund).",
          excluded_type: "Excluded: banks, insurers, lenders, funds, REITs, utilities and SPACs, where return on capital doesn't fit.",
          too_short: "Fewer than 6 years of annual data (5 years of growth are needed).",
          too_big: "Market cap is over $10B: the list looks for smaller companies with room to grow 10-fold.",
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
      <td class="num">${h.eps == null ? "–" : "$" + h.eps.toFixed(2)}</td><td class="num">${pct(h.roic, 0)}</td><td class="num">${money(h.invested_capital)}</td></tr>`).join("");
    const manual = c.manual_checklist.map((m) => `<li><span class="mark">?</span><div>${esc(m.question)}</div></li>`).join("");
    const edgar = c.latest_10k_url || (c.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=10-K` : null);
    const proxy = c.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=DEF+14A` : null;
    const buff = state.buffett && state.buffett.companies.concat(state.buffett.knocked_out || []).find((x) => x.ticker === c.ticker);
    const lyn = state.lynch && state.lynch.companies.find((x) => x.ticker === c.ticker);
    const flags = (c.flags || []).concat(c.warnings || []);
    const yrs = c.years_to_10x;
    app.innerHTML = `${crumbs}
      <div class="head">
        <div><h1 class="co">${logo(c.ticker, true)}<span>${esc(c.name)} <span class="muted" style="font-weight:500">${esc(c.ticker)}</span></span></h1>
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${proxy ? ` · <a href="${esc(proxy)}" target="_blank" rel="noopener">Proxy statements (insider ownership)</a>` : ""}${buff ? ` · <a href="#/buffett/${encodeURIComponent(c.ticker)}">Buffett's view</a> ${buff.passed_knockouts ? verdictPill(buff.verdict) : '<span class="pill bad">Knocked out</span>'}` : ""}${lyn ? ` · <a href="#/lynch/${encodeURIComponent(c.ticker)}">Lynch's view</a> ${lynchPill(lyn.verdict)}` : ""}${druckOwns(c.ticker)}</div></div>
        <div style="text-align:right">${compoundersPill(c.verdict, "verdict")}${c.twin_engines ? ' <span class="pill good verdict" title="ROIC 15%+, sales growth 12%+ and EPS growth 10%+ a year">Both engines</span>' : ""}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${summaryBox(c)}
      ${aiTakeBox("compounders", c)}
      ${(c.notes || []).filter((n) => c.off_list && n.startsWith(c.off_list)).map((n) => `<div class="warn">${esc(n)}</div>`).join("")}
      ${flags.map((w) => `<div class="warn">⚠ ${esc(w)}</div>`).join("")}
      <div class="grid stats">
        <div class="card stat"><div class="label">Compounder score</div><div class="value">${c.score.toFixed(0)} / 100</div><div class="sub">Small 10% · returns 25% · growth 30% · price 15% · owners and debt 20%</div></div>
        <div class="card stat"><div class="label">Return on invested capital</div><div class="value">${pct(c.roic, 0)}</div><div class="sub">5-year median · gross margin ${pct(c.gross_margin, 0)}</div></div>
        <div class="card stat"><div class="label">Growth engine</div><div class="value">${pct(c.revenue_growth, 0)}</div><div class="sub">Sales a year over 5 years · EPS ${pct(c.eps_growth, 0)} a year · P/E ${num(c.pe, 1)}</div></div>
        <div class="card stat"><div class="label">Years to 10× at this pace</div><div class="value">${yrs == null ? "–" : Math.round(yrs)}</div>
          <div class="sub">${yrs == null ? "Needs steady growth of 3%+ a year" : `If earnings keep growing ${pct(c.growth_used, 0)} a year and the P/E holds; 10× would be a ${money(c.target_cap)} company`}</div></div>
      </div>
      <div class="card section"><h2>Mayer's tests</h2>
        <div class="table-wrap"><table class="metrics"><thead><tr><th>Test</th><th class="num">Value</th><th>Rating</th><th>Rule</th></tr></thead><tbody>${metricRows}</tbody></table></div>
      </div>
      <div class="card section"><h2>History</h2>
        <div class="table-wrap"><table><thead><tr><th>FY</th><th class="num">Revenue</th><th class="num">Net income</th><th class="num">EPS</th>
        <th class="num">ROIC</th><th class="num">Invested capital</th></tr></thead><tbody>${hist}</tbody></table></div>
      </div>
      <div class="grid two section">
        <div class="card"><h2>Before you buy</h2><p class="note" style="margin-top:-6px">Questions Mayer would want answered. The screen can't.</p><ul class="checks">${manual}</ul></div>
        <div class="card"><h2>Notes</h2>${(c.notes || []).filter((n) => !(c.off_list && n.startsWith(c.off_list))).map((n) => `<p class="note">${esc(n)}</p>`).join("") || '<p class="muted small">No data warnings.</p>'}
          <p class="note">ROIC = after-tax operating profit ÷ (debt + equity − cash). Insider ownership counts shares officers and directors reported in SEC Forms 3, 4 and 5 over the last year, so it can miss people who didn't file. Prices: ${esc(c.price_source || "–")}. Financials: SEC EDGAR XBRL.</p></div>
      </div>`;
  }

  // ------------------------------------------------------------------ Quality investors: Terry Smith, Nick Sleep, Chuck Akre
  // One page layout, configured per investor below. Each keeps its own rules, verdicts and wording.
  const ownedBy = (c) => c.fund_owns || c.fundsmith_owns;
  const QMOD = {
    smith: {
      slug: "terry_smith", href: "terry-smith", title: "Terry Smith", subtitle: "Fundsmith: buy good companies, don't overpay, do nothing",
      fund: "Fundsmith", fundFull: "Fundsmith LLP", doc: "terry_smith.md", who: "Smith", testsTitle: "Smith's tests",
      tone: { "Good company, fair price": "good", "Good company, pricey": "mid", "Nearly Fundsmith quality": "mid",
        "Outside his circle": "neutral", "Not Fundsmith quality": "bad" },
      short: { "Good company, fair price": "Smith buy", "Good company, pricey": "Pricey", "Nearly Fundsmith quality": "Nearly" },
      line: (c) => `ROCE ${pct(c.roce, 0)} · FCF yield ${pct(c.fcf_yield, 1)}`,
      empty: "No Fundsmith-grade companies today.",
      lede: `Terry Smith has run the Fundsmith Equity Fund since 2010. Every year his letter compares the fund's companies with the market on the same few numbers: return on capital, gross and operating margins, cash conversion and interest cover, then free cash flow yield for the price. This screen uses those numbers, adds a check against each company's own industry, and leaves out the industries he avoids.`,
      playbookTitle: "How Smith plays it",
      playbook: `<li><b>Buy good companies.</b> High returns on capital in cash, from businesses that sell many small, repeat items, with a moat and room to reinvest. His fund's companies average about 32% return on capital, 60% gross margins and 27% operating margins, about double the market.</li>
          <li><b>Don't overpay.</b> He looks at free cash flow yield (cash profit ÷ market value). A good company growing 10% a year at a 3–4% yield can beat a cheap, poor one over time. His fund's yield was 3.2% at the end of 2024.</li>
          <li><b>Do nothing.</b> Hold for years and keep trading low. Sell when a company stops being good (returns fade), not when the price wobbles.</li>`,
      stat: (d, v) => `<div class="card stat"><div class="label">Good companies</div><div class="value">${(v["Good company, fair price"] || 0) + (v["Good company, pricey"] || 0)}</div><div class="sub">Quality score 80+ · ${v["Good company, fair price"] || 0} at a fair price with no red flags</div></div>`,
      columns: [["roce", "ROCE", "Return on capital employed, median of up to 10 years", (c) => pct(c.roce, 0)],
        ["gross_margin", "Gross margin", "", (c) => pct(c.gross_margin, 0)],
        ["operating_margin", "Op. margin", "Last 12 months", (c) => pct(c.operating_margin, 0)],
        ["cash_conversion", "Cash conv.", "Free cash flow ÷ net income, 5 years", (c) => pct(c.cash_conversion, 0)],
        ["revenue_growth", "Sales growth", "Revenue growth per year, last 5 years", (c) => pct(c.revenue_growth, 0)],
        ["fcf_yield", "FCF yield", "Free cash flow after stock pay ÷ market cap", (c) => pct(c.fcf_yield, 1)]],
      tableNote: `Quality score (0–100): returns 25%, moat and margins 20%, better than rivals 15%, cash 15%, growth 15%, balance sheet 10%. Price is judged separately: free cash flow yield 2%+ and yield plus growth 8%+ count as a fair price. Within each verdict, stocks with the fewest red flags come first, then the highest quality. A buy needs 8+ years of data; shorter records are capped at "Nearly". Banks, insurers, REITs and utilities are left out; "Outside his circle" holds cyclical industries (oil, metals, chemicals, autos, airlines and similar), construction, housing and mining, which Smith avoids.`,
      extraPill: (c) => (c.outside_circle ? ` <span class="pill neutral">${esc(c.outside_circle)}</span>` : "") + `${c.short_record ? ` <span class="pill neutral" title="Fewer than 8 years of SEC data: capped below a buy">Short record</span>` : ""}`,
      detailStats: (c) => {
        const pm = (c.peers || {}).operating_margin;
        return `<div class="card stat"><div class="label">Return on capital employed</div><div class="value">${pct(c.roce, 0)}</div><div class="sub">Median of ${c.years_of_data} years · Fundsmith's companies 32%, S&P 500 16%</div></div>
        <div class="card stat"><div class="label">Margins</div><div class="value">${pct(c.gross_margin, 0)}</div><div class="sub">Gross · operating ${pct(c.operating_margin, 0)}${pm ? ` (industry median ${pct(pm.median, 0)})` : ""}</div></div>
        <div class="card stat"><div class="label">Free cash flow yield</div><div class="value">${pct(c.fcf_yield, 1)}</div>
          <div class="sub">${c.price_ok ? "A fair price by Smith's test" : "Pricey by Smith's test"} · with growth ${pct(c.implied_return, 1)} a year</div></div>`;
      },
      history: [["Revenue", (h) => money(h.revenue)], ["Gross margin", (h) => pct(h.gross_margin, 0)], ["Op. margin", (h) => pct(h.operating_margin, 0)],
        ["ROCE", (h) => pct(h.roce, 0)], ["Free cash flow", (h) => money(h.free_cash_flow)], ["Stock pay", (h) => money(h.sbc)]],
      notes: "ROCE = operating profit ÷ average (equity + debt − cash), goodwill included. Free cash flow yield = (operating cash flow − capital spending − stock pay) ÷ market cap; Smith counts stock pay as a cost. Industry = other US-listed companies scored here with the same SIC code, so foreign rivals are not counted.",
      warnFirstNote: (c) => !!c.outside_circle,
    },
    sleep: {
      slug: "nick_sleep", href: "nick-sleep", title: "Nick Sleep", subtitle: "Nomad: scale economies shared",
      doc: "nick_sleep.md", who: "Sleep", testsTitle: "Sleep's tests",
      tone: { "Scale economies shared": "good", "Scale story, pricey": "mid", "Early scale story": "mid", "Not a scale-economies business": "bad" },
      short: { "Scale economies shared": "Sleep buy", "Scale story, pricey": "Pricey", "Early scale story": "Early" },
      line: (c) => `Sales +${pct(c.revenue_growth, 0)} · ${num(c.capital_turnover, 1)}× turnover`,
      empty: "No scale-economies businesses today.",
      lede: `Nick Sleep and Qais Zakaria ran the Nomad Investment Partnership from 2001 to 2014 and returned about 921% before fees. Their favourite business model was "scale economies shared": a company grows, uses its size to cut costs, and hands the savings to customers as lower prices, which brings more customers and more scale. Costco, Amazon and Ryanair were the classic examples, and all three looked expensive on reported profits for years. So this screen does not ask for high margins; it asks for growing sales, margins held flat while growing, fast-turning capital and reinvestment, and prices the stock on gross profit.`,
      playbookTitle: "How Sleep played it",
      playbook: `<li><b>Find the flywheel.</b> Lower prices bring more customers; more customers bring scale; scale lowers costs, which funds lower prices again. The company chooses to share its savings rather than keep them.</li>
          <li><b>Judge the destination, not this year's profit.</b> Companies that invest for the long term often show thin profits. Sleep cared about where the business would be in 10–20 years.</li>
          <li><b>Own few, hold long.</b> Nomad ended with most of its money in a handful of companies (Amazon, Costco, Berkshire) held for many years. Nomad closed in 2014, so there is no current holdings list.</li>`,
      stat: (d, v) => `<div class="card stat"><div class="label">Scale-economies businesses</div><div class="value">${(v["Scale economies shared"] || 0) + (v["Scale story, pricey"] || 0)}</div><div class="sub">Score 75+ · ${v["Scale economies shared"] || 0} at a fair price with no red flags</div></div>`,
      columns: [["revenue_growth", "Sales growth", "Revenue growth per year, last 5 years", (c) => pct(c.revenue_growth, 0)],
        ["margin_change", "Margin change", "Gross margin change over 5 years (points)", (c) => (c.margin_change == null ? "–" : (c.margin_change >= 0 ? "+" : "") + (c.margin_change * 100).toFixed(1))],
        ["capital_turnover", "Turnover", "Sales ÷ invested capital", (c) => (c.capital_turnover == null ? "–" : num(c.capital_turnover, 1) + "×")],
        ["roic", "ROIC", "Return on invested capital, 5-year median", (c) => pct(c.roic, 0)],
        ["gross_margin", "Gross margin", "", (c) => pct(c.gross_margin, 0)],
        ["price_to_gross_profit", "Price ÷ gross profit", "Market value ÷ gross profit", (c) => (c.price_to_gross_profit == null ? "–" : num(c.price_to_gross_profit, 1) + "×")]],
      tableNote: `Score (0–100): growing scale 30%, sharing the savings 25%, return on capital 20%, reinvesting 15%, owner-like 10%. Price is judged separately: market value up to 8× gross profit is fair. Drugmakers and companies with gross margins above 50% (premium pricing) can't qualify, and a buy needs 8+ years of data. "Margin change" in points: flat or falling while sales grow means savings are passed on. Banks, insurers, REITs and utilities are left out.`,
      extraPill: (c) => (c.outside_model ? ` <span class="pill neutral">${esc(c.outside_model)}</span>` : "") + `${c.short_record ? ` <span class="pill neutral" title="Fewer than 8 years of SEC data: capped below a buy">Short record</span>` : ""}`,
      warnFirstNote: (c) => !!c.outside_model,
      detailStats: (c) => `<div class="card stat"><div class="label">Sales growth</div><div class="value">${pct(c.revenue_growth, 0)}</div><div class="sub">A year over 5 years</div></div>
        <div class="card stat"><div class="label">Margin while growing</div><div class="value">${c.margin_change == null ? "–" : (c.margin_change >= 0 ? "+" : "") + (c.margin_change * 100).toFixed(1) + " pts"}</div><div class="sub">5-year change · flat or lower means savings shared</div></div>
        <div class="card stat"><div class="label">Price ÷ gross profit</div><div class="value">${c.price_to_gross_profit == null ? "–" : num(c.price_to_gross_profit, 1) + "×"}</div><div class="sub">${c.price_ok ? "A fair price by this test" : "Pricey by this test"} · ROIC ${pct(c.roic, 0)}</div></div>`,
      history: [["Revenue", (h) => money(h.revenue)], ["Gross margin", (h) => pct(h.gross_margin, 0)], ["Op. margin", (h) => pct(h.operating_margin, 0)],
        ["ROIC", (h) => pct(h.roic, 0)], ["Invested capital", (h) => money(h.invested_capital)], ["Net income", (h) => money(h.net_income)]],
      notes: "ROIC = after-tax operating profit ÷ (debt + equity − cash). Turnover = sales ÷ the same capital. A screen can't see prices against rivals, so the questions on the left matter more here than for the other investors.",
    },
    akre: {
      slug: "chuck_akre", href: "chuck-akre", title: "Chuck Akre", subtitle: "The three-legged stool",
      fund: "Akre", fundFull: "Akre Capital Management", doc: "chuck_akre.md", who: "Akre", testsTitle: "Akre's three legs",
      tone: { "Three legs, fair price": "good", "Three legs, pricey": "mid", "Two legs standing": "mid", "Not an Akre business": "bad" },
      short: { "Three legs, fair price": "Akre buy", "Three legs, pricey": "Pricey", "Two legs standing": "Two legs" },
      line: (c) => `ROIC ${pct(c.roic, 0)} · FCF yield ${pct(c.fcf_yield, 1)}`,
      empty: "No three-legged stools today.",
      lede: `Chuck Akre founded Akre Capital Management in 1989; his successors run the Akre Focus Fund the same way. He looks for a "three-legged stool": an extraordinary business (high returns on capital, lots of free cash flow), talented management with integrity who allocate capital well, and a long runway to reinvest at those high returns. A stool with a missing leg falls over, so a buy needs all three, then a price that doesn't spoil the compounding.`,
      playbookTitle: "How Akre plays it",
      playbook: `<li><b>All three legs.</b> Great returns without reinvestment room is a cash cow; room without returns destroys value; both without good managers gets wasted.</li>
          <li><b>Compounding machines.</b> Earnings per share should grow with the return on reinvested capital. Akre held his best ideas (Mastercard, American Tower, Moody's) for well over a decade.</li>
          <li><b>Don't overpay, then wait.</b> He prefers to buy at a reasonable multiple of free cash flow and let the business do the work.</li>`,
      stat: (d, v) => `<div class="card stat"><div class="label">All three legs</div><div class="value">${(d.counts || {}).three_legs ?? 0}</div><div class="sub">${v["Three legs, fair price"] || 0} at a fair price with no red flags</div></div>`,
      columns: [["roic", "ROIC", "Return on invested capital, median of up to 10 years", (c) => pct(c.roic, 0)],
        ["incremental_roic", "Return on new capital", "Extra profit ÷ extra capital, 5 years", (c) => pct(c.incremental_roic, 0)],
        ["reinvestment_rate", "Reinvested", "Share of profit reinvested, 5 years", (c) => pct(c.reinvestment_rate, 0)],
        ["eps_growth", "EPS growth", "Per year, last 5 years", (c) => pct(c.eps_growth, 0)],
        ["share_change", "Shares/yr", "Share count change per year, 5 years", (c) => (c.share_change == null ? "–" : (c.share_change >= 0 ? "+" : "") + (c.share_change * 100).toFixed(1) + "%")],
        ["fcf_yield", "FCF yield", "Free cash flow after stock pay ÷ market cap", (c) => pct(c.fcf_yield, 1)]],
      tableNote: `Score (0–100): extraordinary business 40%, talented management 30%, reinvestment runway 30%. A leg stands when it earns 70% of its points (business) or 60% (management, runway). Price is judged separately: a free cash flow yield of 3%+ (33× or less) is fair. "Two legs standing" needs the business leg; it also holds three-legged companies with fewer than 8 years of data. Banks, insurers, REITs and utilities are left out.`,
      extraPill: (c) => (c.missing_leg && !c.short_record ? ` <span class="pill neutral" title="The leg that doesn't stand">Missing: ${esc(c.missing_leg.toLowerCase())}</span>` : "") + `${c.short_record ? ` <span class="pill neutral" title="Fewer than 8 years of SEC data: capped below a buy">Short record</span>` : ""}`,
      detailStats: (c) => {
        const L = c.legs || {};
        const leg = (k) => `${(c.legs_up || []).includes(k) ? "✓" : "✗"} ${L[k] == null ? "–" : Math.round(L[k] * 100) + "%"}`;
        return `<div class="card stat"><div class="label">The three legs</div><div class="value" style="font-size:18px;line-height:1.5">${leg("Extraordinary business")} business<br>${leg("Talented management")} management<br>${leg("Reinvestment runway")} runway</div></div>
        <div class="card stat"><div class="label">Return on invested capital</div><div class="value">${pct(c.roic, 0)}</div><div class="sub">Median · on new capital ${pct(c.incremental_roic, 0)} · FCF margin ${pct(c.fcf_margin, 0)}</div></div>
        <div class="card stat"><div class="label">Free cash flow yield</div><div class="value">${pct(c.fcf_yield, 1)}</div><div class="sub">${c.price_ok ? "A fair price by this test" : "Pricey by this test"} · EPS ${pct(c.eps_growth, 0)} a year</div></div>`;
      },
      history: [["Revenue", (h) => money(h.revenue)], ["EPS", (h) => (h.eps == null ? "–" : "$" + h.eps.toFixed(2))], ["ROIC", (h) => pct(h.roic, 0)],
        ["Free cash flow", (h) => money(h.free_cash_flow)], ["Invested capital", (h) => money(h.invested_capital)], ["Diluted shares", (h) => (h.shares == null ? "–" : (h.shares / 1e6).toFixed(0) + "M")]],
      notes: "ROIC = after-tax operating profit ÷ (debt + equity − cash). Return on new capital = change in after-tax operating profit ÷ change in invested capital over 5 years. Insider ownership counts shares officers and directors reported in SEC Forms 3, 4 and 5 over the last year, so it can miss people who didn't file.",
    },
  };
  const qPill = (key, v, cls = "", short = false) => { const q = QMOD[key]; return `<span class="pill ${q.tone[v] || "neutral"} ${cls}">${esc((short && q.short[v]) || v || "–")}</span>`; };
  const smithPill = (v, cls, short) => qPill("smith", v, cls, short);
  const fundPill = (key, o) => { const q = QMOD[key]; return `<span class="pill good" title="In ${esc(q.fundFull)}'s latest 13F filing (its US-listed holdings)">${esc(q.fund)} owns it${o && o.weight != null ? " · " + pct(o.weight, 1) : ""}</span>`; };

  async function loadQuality(key) {
    const sk = "q_" + key;
    if (state[sk] === undefined) state[sk] = (await fetchJSON(QMOD[key].slug + ".json")) || null;
    return state[sk];
  }
  const loadSmith = () => loadQuality("smith");

  async function renderQuality(key, keepSectorsOpen) {
    const q = QMOD[key];
    const d = await loadQuality(key);
    const st = state["qs_" + key] || (state["qs_" + key] = { filter: null, search: "", sort: null });
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / ${esc(q.title)}</div>`;
    if (!d) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>No ${esc(q.title)} data yet</h2>
        <p class="muted">It appears after the next pipeline run (click "Run workflow" in GitHub Actions).</p></div>`;
      return;
    }
    const counts = {};
    d.companies.filter(visible).forEach((c) => { counts[c.verdict] = (counts[c.verdict] || 0) + 1; });
    const order = d.verdict_order || Object.keys(q.tone);
    const nOwned = (d.counts || {}).fund_owned ?? (d.counts || {}).fundsmith_owned;
    const chips = [`<button class="chip ${st.filter ? "" : "sel"}" data-v="">All <span>${d.companies.filter(visible).length}</span></button>`]
      .concat(order.map((v) => `<button class="chip ${st.filter === v ? "sel" : ""}" data-v="${esc(v)}">${esc(v)} <span>${counts[v] || 0}</span></button>`))
      .concat(q.fund && nOwned ? [`<button class="chip ${st.filter === "__owned" ? "sel" : ""}" data-v="__owned">${esc(q.fund)} owns <span>${nOwned}</span></button>`] : []).join("");
    const v = (d.counts || {}).verdicts || {};
    const h = d.holdings;
    const held = h ? h.positions.filter((p) => !p.put_call).slice(0, 12).map((p) => {
      const inList = p.ticker && d.companies.some((x) => x.ticker === p.ticker);
      const label = esc(p.ticker || p.issuer);
      return `<li>${inList ? `<a href="#/${q.href}/${encodeURIComponent(p.ticker)}">${label}</a>` : label} <span class="muted small">${pct(p.weight, 1)}${p.change && p.change !== "Unchanged" ? " · " + esc(p.change) : ""}</span></li>`;
    }).join("") : "";
    const fundStat = q.fund ? `<div class="card stat"><div class="label">${esc(q.fund)} owns</div><div class="value">${h ? h.positions.filter((p) => !p.put_call).length : "–"}</div><div class="sub">${h ? `US-listed holdings, 13F for ${esc(h.period)} · <a href="${esc(h.url)}" target="_blank" rel="noopener">filing</a>` : "13F not available this run"}</div></div>` : "";
    const side = q.fund
      ? `<div class="card"><h2>What ${esc(q.fund)} owns now</h2>${held ? `<ul class="holdlist">${held}</ul><p class="note">${esc(q.fundFull)}'s latest 13F (US-listed shares only). Largest first.</p>` : '<p class="muted small">The 13F filing was not available this run.</p>'}</div>`
      : `<div class="card"><h2>Before you buy</h2><p class="note" style="margin-top:-6px">The numbers can only hint at a flywheel. Check these yourself.</p><ul class="checks">${["Are its prices lower than rivals', and falling over time?", "Do customers come back because it is the best deal, not because they are locked in?", "Is it spending on the long term (lower prices, better service) even when it hurts this year's profit?"].map((x) => `<li><span class="mark">?</span><div>${esc(x)}</div></li>`).join("")}</ul></div>`;
    const cols = q.columns.map(([k, label, title]) => `<th class="sortable num" data-sort="${k}"${title ? ` title="${esc(title)}"` : ""}>${esc(label)}</th>`).join("");
    app.innerHTML = `${crumbs}
      <h1 class="co">${avatar(key, true)}<span>${esc(q.title)} <span class="muted" style="font-weight:500">${esc(q.subtitle)}</span></span></h1>
      <p class="lede">${esc(d.question)} ${q.lede} <a href="https://github.com/JohnLKellyJr/investor-screener/blob/main/docs/modules/${q.doc}" target="_blank" rel="noopener">Read the rules</a>.</p>
      <div class="grid stats">
        <div class="card stat"><div class="label">Stocks scored</div><div class="value">${d.companies.length}</div><div class="sub">${esc((d.universe || {}).description || "")}</div></div>
        ${q.stat(d, v)}
        ${fundStat}
        <div class="card stat"><div class="label">Data updated</div><div class="value" style="font-size:20px">${fmtDate(d.generated_at)}</div><div class="sub">SEC filings, end-of-day prices</div></div>
      </div>
      <div class="grid two section">
        <div class="card playbook"><h2>${esc(q.playbookTitle)}</h2><ul>${q.playbook}</ul></div>
        ${side}
      </div>
      <h2>Verdicts</h2>
      <div class="chips">${chips}</div>
      <div class="card section">
        <div class="toolbar">
          <input id="q" type="search" placeholder="Search ticker or name" value="${esc(st.search || "")}">
          ${sectorPicker(d)}
          <span class="muted small" id="count"></span>
        </div>
        <div class="table-wrap"><table id="tbl"><thead><tr>
          <th>#</th><th class="sortable" data-sort="ticker">Company</th><th>Verdict</th>
          <th class="sortable num" data-sort="quality_score">Score</th>${cols}
          <th class="sortable num" data-sort="market_cap">Market cap</th></tr></thead><tbody></tbody></table></div>
        <p class="note">${q.tableNote}</p>
      </div>`;
    app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => { st.filter = b.dataset.v || null; renderQuality(key); }));
    document.getElementById("q").addEventListener("input", (e) => { st.search = e.target.value; fillQuality(key, d); });
    app.querySelectorAll("th.sortable").forEach((th) => th.addEventListener("click", () => {
      const k = th.dataset.sort;
      const asc = ["ticker", "market_cap", "price_to_gross_profit", "share_change"].includes(k);
      st.sort = st.sort && st.sort.key === k ? { key: k, dir: -st.sort.dir } : { key: k, dir: asc ? 1 : -1 };
      fillQuality(key, d);
    }));
    wireSectorPicker((open) => { renderQuality(key, open); });
    if (keepSectorsOpen) { const det = app.querySelector("details.sectors"); if (det) det.open = true; }
    fillQuality(key, d);
  }

  function fillQuality(key, d) {
    const q = QMOD[key];
    const st = state["qs_" + key];
    let rows = d.companies.filter((c) => matches(c, st.search || "") && visible(c)
      && (!st.filter || (st.filter === "__owned" ? ownedBy(c) : c.verdict === st.filter)));
    if (st.sort) {
      const { key: k, dir } = st.sort;
      rows = rows.slice().sort((a, b) => {
        const x = a[k], y = b[k];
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
      <td>${qPill(key, c.verdict)}${ownedBy(c) ? ` ${fundPill(key, (d.owned || {})[c.ticker])}` : ""}${q.extraPill(c)}${(c.flags || []).map((x) => ` <span class="pill mid" title="Red flag">${esc(x)}</span>`).join("")}</td>
      <td class="num">${c.quality_score.toFixed(0)}<span class="bar"><i style="width:${Math.max(0, Math.min(100, c.quality_score))}%"></i></span></td>
      ${q.columns.map(([, , , f]) => `<td class="num">${f(c)}</td>`).join("")}
      <td class="num">${money(c.market_cap)}</td></tr>`).join("") || `<tr><td colspan="${q.columns.length + 5}" class="muted">No companies match.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = `#/${q.href}/` + encodeURIComponent(tr.dataset.t); }));
  }

  async function renderQualityDetail(key, ticker) {
    const q = QMOD[key];
    await Promise.all([loadTakes(), loadQuality(key), loadBuffett(), loadLynch(), loadDruck()]);
    const cache = state["qd_" + key] || (state["qd_" + key] = {});
    const c = cache[ticker] || (cache[ticker] = await fetchJSON(q.slug + "/" + encodeURIComponent(ticker) + ".json"));
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/${q.href}">${esc(q.title)}</a> / ${esc(ticker)}</div>`;
    if (!c) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>${esc(ticker)} is not in today's ${esc(q.title)} results</h2>
        <p class="muted" id="why">It may be under $300M, a bank, insurer, REIT or utility, have fewer than 6 years of data, or be missing price data.</p></div>`;
      const ek = "qx_" + key;
      const ex = state[ek] || (state[ek] = await fetchJSON(q.slug + "_excluded.json"));
      const why = document.getElementById("why");
      if (ex && why) {
        const REASONS = {
          no_10k: "No 10-K annual data in SEC filings (often a foreign company filing 20-F reports, or a fund).",
          excluded_type: "Excluded: banks, insurers, lenders, funds, REITs, utilities and SPACs, where return on capital doesn't fit.",
          too_short: "Fewer than 6 years of annual data.",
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
    const metricRows = groups.map((g) => `<tr class="cat"><td colspan="4">${esc(g)}</td></tr>` +
      c.metrics.filter((m) => m.category === g).map((m) => `<tr>
        <td>${esc(m.label)}${m.note ? `<div class="note">${esc(m.note)}</div>` : ""}</td>
        <td class="num">${esc(m.display)}</td><td>${ratingPill(m.rating)}</td><td class="rule">${esc(m.rule)}</td></tr>`).join("")).join("");
    const hist = c.history.map((h) => `<tr><td>${h.fy}</td>${q.history.map(([, f]) => `<td class="num">${f(h)}</td>`).join("")}</tr>`).join("");
    const manual = c.manual_checklist.map((m) => `<li><span class="mark">?</span><div>${esc(m.question)}</div></li>`).join("");
    const edgar = c.latest_10k_url || (c.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=10-K` : null);
    const buff = state.buffett && state.buffett.companies.concat(state.buffett.knocked_out || []).find((x) => x.ticker === c.ticker);
    const lyn = state.lynch && state.lynch.companies.find((x) => x.ticker === c.ticker);
    const flags = (c.flags || []).concat(c.warnings || []);
    const lead = q.warnFirstNote && q.warnFirstNote(c);
    const owns = ownedBy(c);
    app.innerHTML = `${crumbs}
      <div class="head">
        <div><h1 class="co">${logo(c.ticker, true)}<span>${esc(c.name)} <span class="muted" style="font-weight:500">${esc(c.ticker)}</span></span></h1>
          <div class="muted small">${esc(c.exchange)}${c.sector ? " · " + esc(c.sector) : ""} · ${c.years_of_data} years of SEC data · FY${c.latest_fiscal_year}${edgar ? ` · <a href="${esc(edgar)}" target="_blank" rel="noopener">${c.latest_10k_url ? "Latest 10-K (annual report)" : "10-K filings"}</a>` : ""}${buff ? ` · <a href="#/buffett/${encodeURIComponent(c.ticker)}">Buffett's view</a> ${buff.passed_knockouts ? verdictPill(buff.verdict) : '<span class="pill bad">Knocked out</span>'}` : ""}${lyn ? ` · <a href="#/lynch/${encodeURIComponent(c.ticker)}">Lynch's view</a> ${lynchPill(lyn.verdict)}` : ""}${druckOwns(c.ticker)}</div></div>
        <div style="text-align:right">${qPill(key, c.verdict, "verdict")}${owns ? " " + fundPill(key, owns) : ""}
          <div class="muted small" style="margin-top:6px">${price(c.price)} · ${money(c.market_cap)} market cap · ${fmtDate(c.price_as_of)}</div></div>
      </div>
      ${summaryBox(c)}
      ${aiTakeBox(key, c)}
      ${lead ? `<div class="warn">${esc((c.notes || [])[0] || "")}</div>` : ""}
      ${flags.map((w) => `<div class="warn">⚠ ${esc(w)}</div>`).join("")}
      <div class="grid stats">
        <div class="card stat"><div class="label">Score</div><div class="value">${c.quality_score.toFixed(0)} / 100</div><div class="sub">${esc(q.who)}'s tests, price aside</div></div>
        ${q.detailStats(c)}
      </div>
      <div class="card section"><h2>${esc(q.testsTitle)}</h2>
        <div class="table-wrap"><table class="metrics"><thead><tr><th>Test</th><th class="num">Value</th><th>Rating</th><th>Rule</th></tr></thead><tbody>${metricRows}</tbody></table></div>
      </div>
      <div class="card section"><h2>History</h2>
        <div class="table-wrap"><table><thead><tr><th>FY</th>${q.history.map(([l]) => `<th class="num">${esc(l)}</th>`).join("")}</tr></thead><tbody>${hist}</tbody></table></div>
      </div>
      <div class="grid two section">
        <div class="card"><h2>Before you buy</h2><p class="note" style="margin-top:-6px">Questions ${esc(q.who)} would want answered. The screen can't.</p><ul class="checks">${manual}</ul></div>
        <div class="card"><h2>Notes</h2>${(c.notes || []).slice(lead ? 1 : 0).map((n) => `<p class="note">${esc(n)}</p>`).join("") || '<p class="muted small">No data warnings.</p>'}
          <p class="note">${esc(q.notes)} Prices: ${esc(c.price_source || "–")}. Financials: SEC EDGAR XBRL.</p></div>
      </div>`;
  }

  // ------------------------------------------------------------------ Stanley Druckenmiller (+ Soros flag)
  const DR_TONE = { "Overweight": "good", "Trend only": "mid", "Early: wait for price": "mid", "Fragile rally": "mid",
    "Neutral": "neutral", "Price disagrees": "neutral", "Underweight": "bad", "Avoid": "bad" };
  const DR_MATRIX = {
    "Tailwind|Uptrend": "Overweight", "Tailwind|Flat": "Early: wait for price", "Tailwind|Downtrend": "Price disagrees",
    "Neutral|Uptrend": "Trend only", "Neutral|Flat": "Neutral", "Neutral|Downtrend": "Underweight",
    "Headwind|Uptrend": "Fragile rally", "Headwind|Flat": "Underweight", "Headwind|Downtrend": "Avoid" };
  const drPill = (v, cls = "") => `<span class="pill ${DR_TONE[v] || "neutral"} ${cls}">${esc(v || "–")}</span>`;
  const sorosPill = (s) => (s ? `<span class="pill ${s.startsWith("Boom") ? "mid" : "bad"}" title="Soros reflexivity flag: price stretched far from its 3-year average">Soros: ${esc(s)}</span>` : "");
  const signedPct = (x, d = 0) => (x == null ? "–" : (x >= 0 ? "+" : "") + (x * 100).toFixed(d) + "%");
  const drName = (t) => (t === "BTC-USD" ? "BTC" : t);

  async function loadDruck() {
    if (state.druck === undefined) {
      state.druck = (await fetchJSON("druckenmiller.json")) || null;
      if (state.druck && state.druck.demo) {
        const banner = document.getElementById("banner");
        banner.hidden = false;
        banner.textContent = "Demo data: made-up prices, macro readings and holdings to preview the page. Real results appear after the daily pipeline runs.";
      }
    }
    return state.druck;
  }
  // Druckenmiller's 13F position in a stock, for the stock modules' detail pages.
  function druckOwns(ticker) {
    const o = state.druck && state.druck.owned && state.druck.owned[ticker];
    if (!o) return "";
    return ` · <a href="#/druckenmiller/holdings" title="From Duquesne Family Office's latest 13F filing">Druckenmiller owns it</a> <span class="pill good">${money(o.value)}${o.weight != null ? " · " + pct(o.weight, 1) + " of his US stocks" : ""}${o.change && o.change !== "Unchanged" ? " · " + esc(o.change) : ""}</span>`;
  }

  // Line chart: one series (2px line), optional dashed reference line labelled at its end,
  // crosshair + tooltip on hover. Data: [[isoDate, value], ...].
  function lineChart(data, opts = {}) {
    if (!data || data.length < 2) return "";
    const W = opts.width || 640, H = opts.height || 200, pad = opts.spark ? { l: 2, r: 2, t: 4, b: 4 } : { l: 48, r: 70, t: 12, b: 24 };
    const vals = data.map((d) => d[1]).concat((opts.ref || []).map((d) => d[1]));
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (opts.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    if (hi === lo) { hi += 1; lo -= 1; }
    const x = (i) => pad.l + (i / (data.length - 1)) * (W - pad.l - pad.r);
    const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b);
    const path = (arr, idx) => arr.map((d, i) => (i ? "L" : "M") + x(idx ? idx(d, i) : i).toFixed(1) + " " + y(d[1]).toFixed(1)).join(" ");
    const fmt = opts.fmt || ((v) => v.toFixed(2));
    const id = "c" + Math.random().toString(36).slice(2, 8);
    let axes = "";
    if (!opts.spark) {
      const ticks = [lo, (lo + hi) / 2, hi];
      axes = ticks.map((t) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y(t)}" y2="${y(t)}" stroke="#e3e7ec" stroke-width="1"/>
        <text x="${pad.l - 6}" y="${y(t) + 4}" text-anchor="end" font-size="11" fill="#5b6878">${esc(fmt(t))}</text>`).join("")
        + `<text x="${pad.l}" y="${H - 6}" font-size="11" fill="#5b6878">${esc(data[0][0].slice(0, 7))}</text>
           <text x="${W - pad.r}" y="${H - 6}" font-size="11" fill="#5b6878" text-anchor="end">${esc(data[data.length - 1][0].slice(0, 7))}</text>`;
    }
    const zero = opts.zero && lo < 0 && hi > 0 ? `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y(0)}" y2="${y(0)}" stroke="#9aa5b1" stroke-width="1"/>` : "";
    let ref = "";
    if (opts.ref && opts.ref.length > 1) {
      const off = data.length - opts.ref.length;
      ref = `<path d="${path(opts.ref, (d, i) => i + off)}" fill="none" stroke="#9aa5b1" stroke-width="1.5" stroke-dasharray="4 3"/>`
        + (opts.spark ? "" : `<text x="${W - pad.r + 6}" y="${y(opts.ref[opts.ref.length - 1][1]) + 4}" font-size="11" fill="#5b6878">${esc(opts.refLabel || "")}</text>`);
    }
    const last = data[data.length - 1];
    const endLabel = opts.spark ? "" : `<text x="${W - pad.r + 6}" y="${y(last[1]) + 4}" font-size="11" font-weight="600" fill="#16202c">${esc(fmt(last[1]))}</text>`;
    const pts = encodeURIComponent(JSON.stringify(data.map((d, i) => [d[0], d[1], x(i), y(d[1])])));
    return `<div class="chart${opts.spark ? " spark" : ""}" data-pts="${pts}" data-fmt="${esc(opts.fmtName || "")}" id="${id}">
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || "chart")}">
        ${axes}${zero}${ref}<path d="${path(data)}" fill="none" stroke="${opts.color || "#1f4e79"}" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>
        <circle cx="${x(data.length - 1)}" cy="${y(last[1])}" r="4" fill="${opts.color || "#1f4e79"}" stroke="#fff" stroke-width="2" vector-effect="non-scaling-stroke"/>${endLabel}
        <line class="xh" x1="0" x2="0" y1="${pad.t}" y2="${H - pad.b}" stroke="#16202c" stroke-width="1" vector-effect="non-scaling-stroke" visibility="hidden"/>
      </svg><div class="tip" hidden></div></div>`;
  }
  const CHART_FMT = { pct: (v) => (v * 100).toFixed(1) + "%", pct2: (v) => v.toFixed(2) + "%", money: (v) => "$" + v.toLocaleString(undefined, { maximumFractionDigits: 2 }),
    liq: (v) => "$" + (v / 1000).toFixed(2) + "T", n: (v) => v.toFixed(1) };
  function wireCharts() {
    app.querySelectorAll(".chart").forEach((el) => {
      const pts = JSON.parse(decodeURIComponent(el.dataset.pts));
      const svg = el.querySelector("svg"), tip = el.querySelector(".tip"), xh = el.querySelector(".xh");
      const fmt = CHART_FMT[el.dataset.fmt] || ((v) => v.toFixed(2));
      el.addEventListener("mousemove", (e) => {
        const r = svg.getBoundingClientRect();
        const vb = svg.viewBox.baseVal;
        const mx = ((e.clientX - r.left) / r.width) * vb.width;
        let best = pts[0];
        pts.forEach((p) => { if (Math.abs(p[2] - mx) < Math.abs(best[2] - mx)) best = p; });
        xh.setAttribute("x1", best[2]); xh.setAttribute("x2", best[2]); xh.setAttribute("visibility", "visible");
        tip.hidden = false;
        tip.innerHTML = `<b>${esc(fmt(best[1]))}</b> <span>${esc(fmtDate(best[0]))}</span>`;
        const px = (best[2] / vb.width) * r.width;
        tip.style.left = Math.min(Math.max(px - 50, 0), r.width - 120) + "px";
      });
      el.addEventListener("mouseleave", () => { tip.hidden = true; xh.setAttribute("visibility", "hidden"); });
    });
  }
  const SIGNAL_FMT = { L: "liq", F: "pct2", R: "pct2", Y: "pct2", C: "pct2", D: "n", I: "pct" };

  function regimeCard(d) {
    const g = d.regime || {};
    const tone = g.label === "Risk-on" ? "good" : g.label === "Risk-off" ? "bad" : "mid";
    return `<div class="card stat"><div class="label">Liquidity regime</div>
      <div class="value">${g.score == null ? "–" : g.score.toFixed(0)} <span class="pill ${tone}" style="font-size:14px;vertical-align:middle">${esc(g.label || "–")}</span></div>
      <div class="gauge dr" title="0 = every signal says risk-off, 100 = every signal says risk-on"><i style="left:calc(${g.score || 0}% - 1px)"></i></div>
      <div class="sub">${esc(g.blurb || "")}</div></div>`;
  }

  async function renderDruck(toHoldings) {
    const [d] = await Promise.all([loadDruck(), loadBuffett(), loadLynch()]);
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / Stanley Druckenmiller</div>`;
    if (!d) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>No Druckenmiller data yet</h2>
        <p class="muted">It appears after the next pipeline run (click "Run workflow" in GitHub Actions).</p></div>`;
      return;
    }
    const inClass = (a) => !state.drClass || a.asset_class === state.drClass;
    const cells = {};
    d.assets.filter(inClass).forEach((a) => { const k = a.fit_grade + "|" + a.trend_grade; cells[k] = (cells[k] || 0) + 1; });
    const TRENDS = ["Uptrend", "Flat", "Downtrend"], FITS = ["Tailwind", "Neutral", "Headwind"];
    let matrix = `<div class="h"></div>` + TRENDS.map((t) => `<div class="h">Price: ${t.toLowerCase()}</div>`).join("");
    FITS.forEach((f) => {
      matrix += `<div class="h rh">Macro ${f.toLowerCase()}</div>`;
      TRENDS.forEach((t) => {
        const k = f + "|" + t, v = DR_MATRIX[k];
        matrix += `<button class="cell ${LYNCH_CELL[DR_TONE[v]] || ""} ${state.drFilter === k ? "sel" : ""}" data-cell="${esc(k)}">
          <div class="v">${esc(v)}</div><div class="n">${cells[k] || 0}</div></button>`;
      });
    });
    const classes = [...new Set(d.assets.map((a) => a.asset_class))];
    const classCounts = {};
    d.assets.forEach((a) => { classCounts[a.asset_class] = (classCounts[a.asset_class] || 0) + 1; });
    const chips = [`<button class="chip ${state.drClass ? "" : "sel"}" data-cls="">All <span>${d.assets.length}</span></button>`]
      .concat(classes.map((c) => `<button class="chip ${state.drClass === c ? "sel" : ""}" data-cls="${esc(c)}">${esc(c)} <span>${classCounts[c]}</span></button>`)).join("");
    const sig = (d.signals || []).map((s) => `<tr>
        <td><b>${esc(s.label)}</b><div class="note">${esc(s.detail)}</div></td>
        <td class="num">${esc(s.display)}<div class="muted small">${esc(s.change)}</div></td>
        <td>${ratingPill(s.rating)}</td>
        <td style="width:150px">${lineChart(s.history, { spark: true, width: 150, height: 40, fmtName: SIGNAL_FMT[s.key], label: s.label + " over 3 years", zero: s.key === "Y" })}</td>
        <td class="rule">${esc(s.rule)}${s.as_of ? `<div>FRED ${esc(s.series || "")} · ${fmtDate(s.as_of)}</div>` : ""}</td></tr>`).join("");
    const top = d.assets.filter((a) => a.verdict_rank === 1);
    const flags = d.assets.filter((a) => a.soros);
    const h = d.holdings;
    const c = d.counts || {};

    app.innerHTML = `${crumbs}
      <h1 class="co">${avatar("druckenmiller", true)}<span>Stanley Druckenmiller <span class="muted" style="font-weight:500">+ Soros flag</span></span></h1>
      <p class="lede">${esc(d.question)} Druckenmiller ran Soros's Quantum Fund and his own Duquesne fund for 30 years without a losing year, by reading where central-bank money was flowing and betting big when price confirmed it. This page scores the macro signals he watches, checks how each market (stocks, bonds, T-bills, gold, commodities, currencies, bitcoin) reacts to them, and asks whether the price trend agrees. <a href="https://github.com/JohnLKellyJr/investor-screener/blob/main/docs/modules/druckenmiller.md" target="_blank" rel="noopener">Read the rules</a>.</p>
      <div class="grid stats">
        ${regimeCard(d)}
        <div class="card stat"><div class="label">Best bets</div><div class="value" style="font-size:22px">${top.filter((a) => a.best_bet).map((a) => esc(drName(a.ticker))).join(", ") || "None"}</div><div class="sub">${top.length ? `Top 5 of ${top.length} Overweight markets by score. He concentrates in his best few ideas.` : "Nothing has both the macro tailwind and the trend. Cash is a position too."}</div></div>
        <div class="card stat"><div class="label">3-month T-bill yield</div><div class="value">${d.tbill && d.tbill.yield != null ? d.tbill.yield.toFixed(2) + "%" : "–"}</div><div class="sub">What cash pays while you wait · ${fmtDate(d.tbill && d.tbill.as_of)}</div></div>
        <div class="card stat"><div class="label">Data updated</div><div class="value" style="font-size:20px">${fmtDate(d.generated_at)}</div><div class="sub">FRED, end-of-day prices, SEC 13F</div></div>
      </div>
      <div class="card section"><h2>The macro dashboard</h2>
        <p class="note" style="margin:-6px 0 10px">Ratings are from the point of view of stocks and other risk assets: Ideal means a tailwind. Each market below weighs these signals its own way (a rising dollar is bad for gold but good for the dollar fund). Lines show the last 3 years.</p>
        <div class="table-wrap"><table class="metrics"><thead><tr><th>Signal</th><th class="num">Now</th><th>Rating</th><th>3 years</th><th>Rule</th></tr></thead><tbody>${sig || '<tr><td colspan="5" class="muted">Macro data unavailable this run.</td></tr>'}</tbody></table></div>
        ${(d.missing_series || []).length ? `<p class="note">Not available this run: ${d.missing_series.map(esc).join(", ")}.</p>` : ""}
      </div>
      <h2>Macro and price</h2>
      <div class="chips">${chips}</div>
      <div class="matrix">${matrix}</div>
      <div class="card section">
        <div class="toolbar">
          ${state.drFilter ? `<button id="clear" class="pill neutral" style="border:0;cursor:pointer">${esc(DR_MATRIX[state.drFilter])} ✕</button>` : ""}
          <span class="muted small" id="count"></span>
        </div>
        <div class="table-wrap"><table id="tbl"><thead><tr>
          <th>#</th><th class="sortable" data-sort="ticker">Market</th><th class="sortable" data-sort="asset_class">Class</th><th>Verdict</th>
          <th class="sortable num" data-sort="score" title="Macro fit 45%, trend 35%, strength vs the other markets 20%">Score</th>
          <th class="sortable num" data-sort="fit">Macro fit</th>
          <th class="sortable num" data-sort="r3">3 mo</th><th class="sortable num" data-sort="r6">6 mo</th><th class="sortable num" data-sort="r12">12 mo</th>
          <th>Soros flag</th></tr></thead><tbody></tbody></table></div>
        <p class="note">Macro fit runs from −1 (every signal hurts this market) to +1 (every signal helps); ±0.25 is the line for a tailwind or headwind. Price trend: above its 10-month average and rising over 3, 6 and 12 months (returns include dividends). T-bills don't trend, so their "trend" is whether they pay more than inflation. Within each verdict the highest score comes first.</p>
      </div>
      ${flags.length ? `<div class="card section"><h2>Soros flags: booms and busts</h2>
        <p class="note" style="margin:-6px 0 10px">George Soros's reflexivity: rising prices pull in buyers, which pushes prices higher, until the story breaks. A flag means the price is stretched far from its 3-year average by its own history's standards. Booms can run further than seems sensible; Soros rode them and got out when the trend broke.</p>
        <ul class="checks">${flags.map((a) => `<li><span class="mark ${a.soros.startsWith("Boom") ? "" : "fail"}">${a.soros.startsWith("Boom") ? "↑" : "↓"}</span><div><a href="#/druckenmiller/${encodeURIComponent(a.ticker)}"><b>${esc(drName(a.ticker))}</b> ${esc(a.name)}</a> ${sorosPill(a.soros)}</div></li>`).join("")}</ul></div>` : ""}
      ${holdingsCard(h)}`;

    app.querySelectorAll(".cell").forEach((b) => b.addEventListener("click", () => { state.drFilter = state.drFilter === b.dataset.cell ? null : b.dataset.cell; renderDruck(); }));
    app.querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => { state.drClass = b.dataset.cls || null; renderDruck(); }));
    const clear = document.getElementById("clear");
    if (clear) clear.addEventListener("click", () => { state.drFilter = null; renderDruck(); });
    app.querySelectorAll("th.sortable").forEach((th) => th.addEventListener("click", () => {
      const key = th.dataset.sort, asc = key === "ticker" || key === "asset_class";
      state.drSort = state.drSort && state.drSort.key === key ? { key, dir: -state.drSort.dir } : { key, dir: asc ? 1 : -1 };
      fillDruck(d);
    }));
    fillDruck(d);
    wireCharts();
    if (toHoldings === true) { const el = document.getElementById("holdings"); if (el) el.scrollIntoView(); }
  }

  function holdingsCard(h) {
    if (!h) return `<div class="card section" id="holdings"><h2>What he actually owns</h2><p class="muted small">Duquesne's 13F filing could not be read this run.</p></div>`;
    const rows = h.positions.slice(0, state.drAllHoldings ? 500 : 20).map((p) => {
      const link = p.ticker && !p.put_call ? stockLinks(p.ticker) : "";
      return `<tr><td><b>${esc(p.ticker || "")}</b> <span class="${p.ticker ? "muted small" : ""}">${esc(p.issuer)}</span>${p.put_call ? ` <span class="pill ${p.put_call === "Put" ? "bad" : "good"}">${esc(p.put_call)} options</span>` : ""}${link}</td>
        <td class="num">${money(p.value)}</td><td class="num">${p.weight == null ? "–" : pct(p.weight, 1)}</td>
        <td class="small">${esc(p.change || "–")}</td></tr>`;
    }).join("");
    const sold = (h.sold || []).slice(0, 12).map((s) => esc(s.ticker || s.issuer) + (s.put_call ? " " + esc(s.put_call.toLowerCase()) + "s" : "")).join(", ");
    return `<div class="card section" id="holdings"><h2>What he actually owns</h2>
      <p class="note" style="margin:-6px 0 10px">Duquesne Family Office's 13F for the quarter ending ${fmtDate(h.period)} (filed ${fmtDate(h.filed)}; filings come up to 45 days after the quarter). ${h.positions.filter((p) => !p.put_call).length} US stock and ETF positions worth ${money(h.total_value)}. 13Fs leave out his bonds, currencies, futures and anything held abroad, which is where much of his macro betting happens. <a href="${esc(h.url)}" target="_blank" rel="noopener">The filing</a>.</p>
      <div class="table-wrap"><table><thead><tr><th>Holding</th><th class="num">Value</th><th class="num">Weight</th><th>vs ${h.previous_period ? "previous quarter" : "–"}</th></tr></thead><tbody>${rows}</tbody></table></div>
      ${h.positions.length > 20 && !state.drAllHoldings ? `<p class="note"><a href="#" id="allh">Show all ${h.positions.length}</a></p>` : ""}
      ${sold ? `<p class="note">Sold out last quarter: ${sold}${h.sold.length > 12 ? "…" : ""}.</p>` : ""}</div>`;
  }
  // Links from a 13F holding to the stock modules' views of it.
  function stockLinks(t) {
    const out = [];
    const b = state.buffett && state.buffett.companies.concat(state.buffett.knocked_out || []).find((x) => x.ticker === t);
    if (b) out.push(`<a href="#/buffett/${encodeURIComponent(t)}">Buffett</a> ${b.passed_knockouts ? verdictPill(b.verdict) : '<span class="pill bad">Knocked out</span>'}`);
    const l = state.lynch && state.lynch.companies.find((x) => x.ticker === t);
    if (l) out.push(`<a href="#/lynch/${encodeURIComponent(t)}">Lynch</a> ${lynchPill(l.verdict)}`);
    return out.length ? `<div class="small" style="margin-top:3px">${out.join(" · ")}</div>` : "";
  }

  function fillDruck(d) {
    let rows = d.assets.filter((a) => !state.drClass || a.asset_class === state.drClass);
    if (state.drFilter) rows = rows.filter((a) => a.fit_grade + "|" + a.trend_grade === state.drFilter);
    if (state.drSort) {
      const { key, dir } = state.drSort;
      rows = rows.slice().sort((a, b) => {
        const x = a[key], y = b[key];
        if (x == null) return 1;
        if (y == null) return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * dir;
      });
    }
    document.getElementById("count").textContent = `${rows.length} of ${d.assets.length} markets`;
    const tb = document.querySelector("#tbl tbody");
    tb.innerHTML = rows.map((a, i) => `<tr class="link" data-t="${esc(a.ticker)}">
      <td class="muted small">${i + 1}</td>
      <td><div class="co">${logo(drName(a.ticker))}<div><b>${esc(drName(a.ticker))}</b> <span class="muted small">${esc(a.name)}</span></div></div></td>
      <td class="small">${esc(a.asset_class)}</td>
      <td>${drPill(a.verdict)}${a.best_bet ? ' <span class="pill good" title="One of the 5 highest-scoring Overweights: where he would concentrate">★ Best bet</span>' : ""}</td>
      <td class="num">${a.score.toFixed(0)}<span class="bar"><i style="width:${Math.max(0, Math.min(100, a.score))}%"></i></span></td>
      <td class="num">${a.fit == null ? "–" : (a.fit >= 0 ? "+" : "") + a.fit.toFixed(2)}</td>
      <td class="num">${signedPct(a.r3)}</td><td class="num">${signedPct(a.r6)}</td><td class="num">${signedPct(a.r12)}</td>
      <td>${sorosPill(a.soros)}</td></tr>`).join("") || `<tr><td colspan="10" class="muted">No markets match.</td></tr>`;
    tb.querySelectorAll("tr.link").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/druckenmiller/" + encodeURIComponent(tr.dataset.t); }));
    const all = document.getElementById("allh");
    if (all) all.addEventListener("click", (e) => { e.preventDefault(); state.drAllHoldings = true; renderDruck(); });
  }

  async function renderDruckDetail(ticker) {
    const d = await loadDruck();
    state.drDetails = state.drDetails || {};
    const a = state.drDetails[ticker] || (state.drDetails[ticker] = await fetchJSON("druckenmiller/" + encodeURIComponent(ticker) + ".json"));
    const crumbs = `<div class="crumbs"><a href="#/">Leaderboard</a> / <a href="#/druckenmiller">Stanley Druckenmiller</a> / ${esc(drName(ticker))}</div>`;
    if (!a) {
      app.innerHTML = `${crumbs}<div class="card empty-state"><h2>${esc(ticker)} is not on today's Druckenmiller list</h2>
        <p class="muted">The module covers a fixed list of markets (config/universe.yaml). ${d && (d.missing_assets || []).includes(ticker) ? "No price data was available for it today." : ""}</p></div>`;
      return;
    }
    const t = a.trend || {}, s = a.soros;
    const cash = a.asset_class === "T-bills (cash)";
    const reasons = (a.reasons || []).map((r) => `<tr><td>${esc(r.signal)}</td><td class="small">${esc(r.state)}</td>
      <td><span class="pill ${r.effect === "helps" ? "good" : r.effect === "hurts" ? "bad" : "neutral"}">${esc(r.effect)}</span></td>
      <td class="num">${r.weight > 0 ? "" : "−"}${"●".repeat(Math.max(1, Math.round(Math.abs(r.weight))))}</td></tr>`).join("");
    const hist = a.history || [];
    const ma = hist.map((p, i) => (i >= 9 ? [p[0], hist.slice(i - 9, i + 1).reduce((x, q) => x + q[1], 0) / 10] : null)).filter(Boolean);
    const trendLines = [
      ["Above its 10-month average", t.above_ma10, `${price(t.price)} vs ${price(t.ma10)}`],
      ["Up over 3 months", (t.r3 || 0) > 0, signedPct(t.r3, 1)],
      ["Up over 6 months", (t.r6 || 0) > 0, signedPct(t.r6, 1)],
      ["Up over 12 months", (t.r12 || 0) > 0, signedPct(t.r12, 1)],
    ];
    const trendList = cash
      ? `<ul class="checks"><li><span class="mark ${t.real_yield >= 0.005 ? "pass" : t.real_yield < 0 ? "fail" : ""}">${t.real_yield >= 0.005 ? "✓" : t.real_yield < 0 ? "✕" : "–"}</span><div><b>T-bills pay more than inflation</b> <span class="muted small">${pct(t.tbill_yield, 2)} yield − inflation = ${signedPct(t.real_yield, 1)} real</span><div class="note" style="margin:0">Uptrend if 0.5%+ above inflation, downtrend if below it.</div></div></li></ul>`
      : `<ul class="checks">${trendLines.map(([l, ok, v]) => `<li><span class="mark ${ok ? "pass" : "fail"}">${ok ? "✓" : "✕"}</span><div><b>${esc(l)}</b> <span class="muted small">${esc(v)}</span></div></li>`).join("")}</ul>
         <p class="note">Uptrend: above the 10-month average with at least 3 of the 4 checks. Downtrend: 1 or none.</p>`;
    app.innerHTML = `${crumbs}
      <div class="head">
        <div><h1 class="co">${logo(drName(a.ticker), true)}<span>${esc(a.name)} <span class="muted" style="font-weight:500">${esc(drName(a.ticker))}</span></span></h1>
          <div class="muted small">${esc(a.asset_class)} · ${price(a.price)} · ${fmtDate(a.price_as_of)}${a.how_to_buy ? " · " + esc(a.how_to_buy) : ""}</div></div>
        <div style="text-align:right">${drPill(a.verdict, "verdict")}${a.best_bet ? ' <span class="pill good verdict">★ Best bet</span>' : ""} ${s && s.stage ? sorosPill(s.stage) : ""}
          <div class="muted small" style="margin-top:6px">Score ${a.score.toFixed(0)} / 100 · regime ${esc((a.regime || {}).label || "–")}</div></div>
      </div>
      <div class="warn" style="background:#f3f6fa;color:var(--ink);border-color:var(--line)">${esc(a.verdict_blurb)}</div>
      ${s && s.text ? `<div class="warn">⚠ Soros flag: ${esc(s.text)}</div>` : ""}
      <div class="grid stats">
        <div class="card stat"><div class="label">Macro fit</div><div class="value">${a.fit == null ? "–" : (a.fit >= 0 ? "+" : "") + a.fit.toFixed(2)}</div><div class="sub">${esc(a.fit_grade)} · −1 to +1, ±0.25 is the line</div></div>
        <div class="card stat"><div class="label">Price trend</div><div class="value" style="font-size:22px">${esc(t.grade)}</div><div class="sub">${cash ? "Real T-bill yield " + signedPct(t.real_yield, 1) : t.points + " of 4 trend checks"}</div></div>
        <div class="card stat"><div class="label">12-month return</div><div class="value">${signedPct(t.r12, 1)}</div><div class="sub">3 mo ${signedPct(t.r3, 1)} · 6 mo ${signedPct(t.r6, 1)} · dividends included</div></div>
        <div class="card stat"><div class="label">Strength vs other markets</div><div class="value">${pct(a.relative_strength, 0)}</div><div class="sub">Share of the list it beat on 3/6/12-month momentum</div></div>
      </div>
      <div class="card section"><h2>Price, last ${Math.round(hist.length / 12)} years</h2>
        ${lineChart(hist, { ref: ma, refLabel: "10-mo avg", fmtName: "money", fmt: (v) => "$" + (v >= 1000 ? Math.round(v).toLocaleString() : v.toFixed(v >= 100 ? 0 : 2)), label: a.name + " monthly price", width: 900, height: 240 })}
        <p class="note">Monthly closes with dividends reinvested (so older prices sit below the quoted prices of the time). Dashed line: 10-month average, Druckenmiller-style trend line.${s && s.deviation != null ? ` Now ${signedPct(s.deviation)} from its 3-year average (${s.percentile.toFixed(0)}th percentile of its own history).` : ""}</p>
      </div>
      <div class="grid two section">
        <div class="card"><h2>What the macro signals mean for it</h2>
          <table class="metrics"><thead><tr><th>Signal</th><th>Now</th><th>Effect</th><th class="num" title="How strongly this market reacts">Weight</th></tr></thead><tbody>${reasons || '<tr><td colspan="4" class="muted">No macro data.</td></tr>'}</tbody></table>
          <p class="note">Weight: how strongly this kind of market reacts to the signal (− means it moves the other way).</p></div>
        <div class="card"><h2>Is the price confirming?</h2>${trendList}</div>
      </div>
      <div class="grid two section">
        <div class="card playbook"><h2>How Druckenmiller plays it</h2><p>${esc(a.playbook || "")}</p></div>
        <div class="card"><h2>Before you act</h2><ul class="checks">${(a.manual_checklist || []).map((q) => `<li><span class="mark">?</span><div>${esc(q)}</div></li>`).join("")}</ul></div>
      </div>`;
    wireCharts();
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
    if (parts[0] === "compounders" && parts[1]) return renderCompoundersDetail(decodeURIComponent(parts[1]).toUpperCase());
    if (parts[0] === "compounders") return renderCompounders();
    for (const [key, q] of Object.entries(QMOD)) {
      if (parts[0] === q.href && parts[1]) return renderQualityDetail(key, decodeURIComponent(parts[1]).toUpperCase());
      if (parts[0] === q.href) return renderQuality(key);
    }
    if (parts[0] === "druckenmiller" && parts[1] === "holdings") return renderDruck(true);
    if (parts[0] === "druckenmiller" && parts[1]) return renderDruckDetail(decodeURIComponent(parts[1].split("#")[0]).toUpperCase());
    if (parts[0] === "druckenmiller") return renderDruck();
    return renderLeaderboard();
  }
  window.addEventListener("hashchange", route);
  route();
})();
