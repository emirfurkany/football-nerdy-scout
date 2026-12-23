// Oyuncu karşılaştırma: seçilen 2-3 oyuncunun statları ve yüzdelikleri yan yana, radar grafiği.
// app.js'teki yardımcıları (h, $, nf, S, save, setTab, openProfile, attachSuggest) kullanır.
// Veriden gelen yazılar textContent ile basılır.
"use strict";

(() => {
  const MAX = 3;
  const SVGNS = "http://www.w3.org/2000/svg";
  const pctTxt = (v) => (v === null || v === undefined ? "—" : `%${Math.round(v)}`);
  const svg = (tag, attrs, ...kids) => {
    const el = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, v);
    for (const c of kids.flat()) if (c) el.append(c instanceof Node ? c : document.createTextNode(String(c)));
    return el;
  };

  function st() {
    S.cmp = Object.assign({ ids: [], pool: "own", only: false }, S.cmp || {});
    S.cmp.ids = (S.cmp.ids || []).filter((x) => Number.isInteger(x)).slice(0, MAX);
    return S.cmp;
  }
  function updateCount() {
    const n = st().ids.length, el = $("cmp-count");
    if (el) { el.hidden = !n; el.textContent = n; }
  }

  // Dışarıdan: profil ve benzer oyuncu ekranından ekleme
  function add(rowId, go = true) {
    const s = st();
    if (!s.ids.includes(rowId)) {
      if (s.ids.length >= MAX) s.ids.shift();   // en eski seçilen çıkar
      s.ids.push(rowId);
    }
    save(); updateCount();
    if (go) { if ($("profile").open) $("profile").close(); setTab("compare"); }
  }
  function open(ids) {
    st().ids = [...new Set(ids)].slice(0, MAX); save(); updateCount();
    if ($("profile").open) $("profile").close();
    setTab("compare");
  }
  const has = (rowId) => st().ids.includes(rowId);

  // ---------------------------------------------------------------- ekran
  let ready = false;
  function init() {
    if (ready) return;
    ready = true;
    document.querySelectorAll('input[name="cmp-pool"]').forEach((r) => (r.onchange = () => { st().pool = r.value; save(); run(); }));
    $("cmp-only").onchange = (e) => { st().only = e.target.checked; save(); if (LASTD) draw(LASTD); };
  }
  function show() {
    init();
    const s = st();
    document.querySelectorAll('input[name="cmp-pool"]').forEach((r) => (r.checked = r.value === s.pool));
    $("cmp-only").checked = s.only;
    run();
  }

  let req = 0, LASTD = null;
  async function run() {
    const s = st();
    updateCount();
    const my = ++req;
    if (!s.ids.length) { LASTD = null; draw(null); return; }
    let d;
    try {
      const r = await fetch("/api/compare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ row_ids: s.ids, pool: s.pool }) });
      if (!r.ok) throw r;
      d = await r.json();
    } catch {
      if (my !== req) return;
      $("cmp-body").replaceChildren(h("div", { class: "warn", text: "Karşılaştırma yüklenemedi. Site eski sürümle çalışıyorsa site.bat penceresini kapatıp yeniden aç." }));
      return;
    }
    if (my !== req) return;
    if (d.missing.length) { s.ids = s.ids.filter((x) => !d.missing.includes(x)); save(); updateCount(); }
    LASTD = d;
    draw(d);
  }

  function slots(d) {
    const s = st();
    const players = d ? d.players : [];
    const boxes = players.map((p, i) => {
      const seasonSel = p.seasons.length > 1 ? h("select", { class: "cmp-season", "aria-label": `${p.player_name}: sezon / takım`,
        onchange: (e) => { s.ids[i] = +e.target.value; save(); run(); } },
        p.seasons.map((x) => h("option", { value: x.row_id, selected: x.row_id === p.row_id, text: `${x.season_label} · ${x.team_name} (${nf(x.minutes, "minutes") ?? 0} dk)` }))) : null;
      return h("div", { class: `cmp-slot filled p${i}` },
        h("div", { class: "row-between" },
          h("button", { class: "linkbtn big", onclick: () => openProfile(p.row_id), title: "Profili aç" }, p.player_name),
          h("button", { class: "x", type: "button", title: "Karşılaştırmadan çıkar", "aria-label": `${p.player_name}: karşılaştırmadan çıkar`,
            onclick: () => { s.ids = s.ids.filter((x) => x !== p.row_id); save(); run(); } }, "✕")),
        h("div", { class: "muted small", text: [p.position, p.age ? `${p.age} yaş` : null, p.nationality].filter(Boolean).join(" · ") }),
        h("div", { class: "muted small", text: [p.team_name, p.league_name].filter(Boolean).join(" · ") }),
        seasonSel,
        h("div", { class: "cmp-kpis" },
          h("div", { class: "cmp-kpi" }, h("b", { text: p.overall != null ? String(Math.round(p.overall)) : "—" }), h("span", { text: "Overall" })),
          h("div", { class: "cmp-kpi" }, h("b", { text: nf(p.minutes, "minutes") ?? "0" }), h("span", { text: "dakika" })),
          h("div", { class: "cmp-kpi", title: "Lig gücü katsayısı (Premier Lig = 1,00)" }, h("b", { text: p.league_coef != null ? nf(p.league_coef) : "—" }), h("span", { text: "lig katsayısı" })),
          h("div", { class: "cmp-kpi", title: `Yüzdeliği diğerlerinden en az ${d.lead_margin} puan yüksek olduğu stat sayısı` }, h("b", { text: String(p.leads) }), h("span", { text: "statta önde" }))),
        p.minutes_band ? h("span", { class: "band", text: `${p.minutes_band} dk` }) : null);
    });
    if (players.length < MAX) {
      const input = h("input", { type: "search", placeholder: players.length ? "Bir oyuncu daha ekle" : "Oyuncu seç (adını yaz)", "aria-label": "Karşılaştırmaya oyuncu ekle" });
      const lbl = h("label", { class: "namesearch" },
        svg("svg", { width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "aria-hidden": "true" },
          svg("circle", { cx: 11, cy: 11, r: 7 }), svg("path", { d: "M20 20l-4-4" })), input);
      const box = h("div", { class: `cmp-slot add p${players.length}` }, lbl,
        h("p", { class: "muted small", text: players.length ? `En fazla ${MAX} oyuncu. Profil ekranındaki "Karşılaştır" düğmesi de buraya ekler.` : "Adını yaz, listeden seç." }));
      boxes.push(box);
      queueMicrotask(() => attachSuggest(input, (r) => add(r.row_id, false) || run()));
    }
    return h("div", { class: "cmp-slots" }, boxes);
  }

  function radar(d) {
    const n = d.radar.length;
    if (n < 3 || d.players.length < 1) return null;
    const W = 640, H = 440, cx = W / 2, cy = H / 2, R = 155;
    const ang = (i) => -Math.PI / 2 + (2 * Math.PI * i) / n;
    const pt = (i, v) => [cx + Math.cos(ang(i)) * R * v / 100, cy + Math.sin(ang(i)) * R * v / 100];
    const g = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "cmp-radar", role: "img",
      "aria-label": "Radar: " + d.radar.map((r) => `${r.name} ${r.pcts.map(pctTxt).join(" / ")}`).join("; ") });
    for (const lvl of [25, 50, 75, 100]) {
      g.append(svg("polygon", { class: "rg-ring" + (lvl === 50 ? " mid" : ""), points: d.radar.map((_, i) => pt(i, lvl).join(",")).join(" ") }));
    }
    d.radar.forEach((r, i) => {
      const [x, y] = pt(i, 100);
      g.append(svg("line", { class: "rg-axis", x1: cx, y1: cy, x2: x, y2: y }));
      const [lx, ly] = pt(i, 118);
      const anchor = Math.abs(lx - cx) < 8 ? "middle" : lx > cx ? "start" : "end";
      g.append(svg("text", { class: "rg-label", x: lx, y: ly + 4, "text-anchor": anchor }, r.name + (r.per90 ? " /90" : "")));
    });
    d.players.forEach((p, k) => {
      const pts = d.radar.map((r, i) => pt(i, r.pcts[k] ?? 0).join(",")).join(" ");
      g.append(svg("polygon", { class: `rg-area p${k}`, points: pts }));
      d.radar.forEach((r, i) => {
        if (r.pcts[k] === null || r.pcts[k] === undefined) return;
        const [x, y] = pt(i, r.pcts[k]);
        g.append(svg("circle", { class: `rg-dot p${k}`, cx: x, cy: y, r: 3.5 }, svg("title", {}, `${p.player_name} · ${r.name}: ${pctTxt(r.pcts[k])}`)));
      });
    });
    g.append(svg("text", { class: "rg-scale", x: cx + 4, y: cy - R / 2 + 12 }, "50"));
    const legend = h("div", { class: "cmp-legend" }, d.players.map((p, k) => h("span", { class: `lg p${k}` }, h("i"), p.player_name)));
    return h("section", { class: "card cmp-radar-card" },
      h("div", {}, h("h3", { text: "Profil radarı" }),
        h("p", { class: "muted small", text: `${d.players[0].position || ""} için ana statlar. Merkezden dışa: yüzdelik (100 = havuzun en iyisi), kesikli halka 50. Havuz: ${d.pool_name.toLocaleLowerCase("tr")}.` }),
        legend),
      g);
  }

  function valueLine(s, c) {
    if (c.season === null || c.season === undefined) return h("div", { class: "v empty", text: "—" });
    const unit = s.unit === "pct" ? "%" : "";
    if (s.per90 && c.p90 !== null && c.p90 !== undefined) {
      return h("div", { class: "cmp-val" }, h("span", { class: "v", text: nf(c.p90) }), h("span", { class: "u", text: " /90" }),
        h("span", { class: "tot", text: ` · sezon ${nf(c.season, s.unit)}${unit}` }));
    }
    return h("div", { class: "cmp-val" }, h("span", { class: "v", text: nf(c.season, s.unit) + unit }));
  }
  function statCell(s, c, k) {
    const lead = s.leader === k;
    const td = h("td", { class: `cmp-cell p${k}` + (lead ? " lead" : "") });
    td.append(valueLine(s, c));
    if (s.ranked && c.pct !== null && c.pct !== undefined) {
      td.append(h("div", { class: "cmp-bar", title: `${c.pool} içinde ${c.rank}.` + (c.tie_warn ? ` Havuzun %${c.tie}'i aynı değerde.` : "") },
        h("i", { style: `width:${Math.max(2, Math.min(100, c.pct))}%` })),
        h("div", { class: "cmp-pct" }, h("b", { text: pctTxt(c.pct) }), c.tie_warn ? h("span", { class: "tiew", text: " · çoğunluk aynı" }) : null,
          lead ? h("span", { class: "leadtag", text: "önde" }) : null));
    } else if (lead) {
      td.append(h("div", { class: "cmp-pct" }, h("span", { class: "leadtag", text: "en yüksek" })));
    }
    return td;
  }

  function tables(d) {
    const only = st().only;
    const out = [];
    for (const cat of d.categories) {
      const stats = only ? cat.stats.filter((s) => s.leader !== null) : cat.stats;
      if (!stats.length) continue;
      out.push(h("section", { class: "card cmp-cat" }, h("h3", { text: cat.name }),
        h("div", { class: "tablebox" }, h("table", { class: "t cmp-t" },
          h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "İstatistik" }),
            d.players.map((p, k) => h("th", { scope: "col", class: `p${k}` }, h("i", { class: "dot" }), p.player_name)))),
          h("tbody", {}, stats.map((s) => h("tr", {},
            h("th", { scope: "row", title: s.note || null }, s.name, s.lower_better ? h("span", { class: "muted small", text: " (az iyi)" }) : null),
            s.cells.map((c, k) => statCell(s, c, k)))))))));
    }
    return out;
  }

  function draw(d) {
    const body = $("cmp-body");
    $("cmp-slots").replaceChildren(slots(d));
    if (!d || !d.players.length) {
      body.replaceChildren(h("div", { class: "card empty-state" },
        h("strong", { text: "Karşılaştırmak için 2-3 oyuncu seç." }),
        h("p", { class: "muted", text: "Yukarıdaki kutuya adını yaz ya da bir oyuncunun profilinde \"Karşılaştır\"a bas. Statlar ve yüzdelikler yan yana gelir, her statta önde olan işaretlenir." })));
      return;
    }
    const parts = [];
    d.notes.forEach((n) => parts.push(h("div", { class: "warn", text: n })));
    if (d.players.length === 1) parts.push(h("p", { class: "muted", text: "Bir oyuncu daha ekle; şimdilik sadece seçilen oyuncunun statları görünüyor." }));
    const r = radar(d);
    if (r) parts.push(r);
    parts.push(...tables(d));
    parts.push(h("p", { class: "hint", text: `Yüzdelik: oyuncunun havuzdaki oyunculardan kaçından iyi olduğu (100 = en iyi). Havuz en az 900 dk oynayanlardır. "Önde": yüzdeliği diğerlerinden en az ${d.lead_margin} puan yüksek olan; fark küçükse başa baş sayılır. Lig gücü yüzdeliğe girmez, lig katsayısı üstte ayrıca yazar.` }));
    body.replaceChildren(...parts);
  }

  window.FNCompare = { show, add, open, has, updateCount };
  updateCount();
})();
