// Football Nerdy: Taktik tahtası.
// Saha ölçüleri metre cinsinden (105 x 68). Takım A soldan sağa, Takım B sağdan sola hücum eder.
// Kullanıcının yazdığı isimler textContent ile basılır (HTML olarak yorumlanmaz).
// Tahta bu bilgisayarda hatırlanır (localStorage "fn.tactics.v1").
"use strict";

(() => {
  const KEY = "fn.tactics.v1";
  const SVGNS = "http://www.w3.org/2000/svg";
  const L = 105, W = 68;

  // ------------------------------------------------------------ yardımcılar
  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") e.className = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (k === "text") e.textContent = v;
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
    return e;
  }
  function sv(tag, attrs, ...kids) {
    const e = document.createElementNS(SVGNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "text") e.textContent = v;
      else if (k === "style") e.style.cssText = v;
      else e.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c) e.append(c);
    return e;
  }
  const icon = (d) => {
    const s = sv("svg", { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" });
    s.innerHTML = d; // sabit, koddaki ikon çizimleri
    return s;
  };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const r1 = (v) => Math.round(v * 10) / 10;

  // ------------------------------------------------------------ dizilişler
  // d: derinlik (0 = kendi kalesi, 1 = rakip kale), w: genişlik (0 = sol kanat, 1 = sağ kanat)
  const GK = [0, 0.5, "KL"];
  const back4 = [[0.24, 0.1, "SLB"], [0.2, 0.37, "STP"], [0.2, 0.63, "STP"], [0.24, 0.9, "SĞB"]];
  const FORMATIONS = {
    "4-3-3": [GK, ...back4, [0.42, 0.5, "DOS"], [0.56, 0.3, "MO"], [0.56, 0.7, "MO"], [0.82, 0.14, "SLK"], [0.9, 0.5, "SNT"], [0.82, 0.86, "SĞK"]],
    "4-4-2": [GK, ...back4, [0.52, 0.12, "SLO"], [0.48, 0.38, "MO"], [0.48, 0.62, "MO"], [0.52, 0.88, "SĞO"], [0.88, 0.38, "SNT"], [0.88, 0.62, "SNT"]],
    "4-2-3-1": [GK, ...back4, [0.42, 0.38, "DOS"], [0.42, 0.62, "DOS"], [0.68, 0.14, "SLK"], [0.68, 0.5, "OOS"], [0.68, 0.86, "SĞK"], [0.9, 0.5, "SNT"]],
    "4-1-4-1": [GK, ...back4, [0.4, 0.5, "DOS"], [0.6, 0.13, "SLK"], [0.58, 0.38, "MO"], [0.58, 0.62, "MO"], [0.6, 0.87, "SĞK"], [0.9, 0.5, "SNT"]],
    "4-4-2 elmas": [GK, ...back4, [0.4, 0.5, "DOS"], [0.54, 0.25, "MO"], [0.54, 0.75, "MO"], [0.68, 0.5, "OOS"], [0.88, 0.38, "SNT"], [0.88, 0.62, "SNT"]],
    "3-5-2": [GK, [0.2, 0.25, "STP"], [0.18, 0.5, "STP"], [0.2, 0.75, "STP"], [0.52, 0.08, "SLKB"], [0.4, 0.5, "DOS"], [0.52, 0.32, "MO"], [0.52, 0.68, "MO"], [0.52, 0.92, "SĞKB"], [0.88, 0.38, "SNT"], [0.88, 0.62, "SNT"]],
    "3-4-3": [GK, [0.2, 0.25, "STP"], [0.18, 0.5, "STP"], [0.2, 0.75, "STP"], [0.5, 0.1, "SLKB"], [0.46, 0.38, "MO"], [0.46, 0.62, "MO"], [0.5, 0.9, "SĞKB"], [0.82, 0.16, "SLK"], [0.9, 0.5, "SNT"], [0.82, 0.84, "SĞK"]],
    "5-3-2": [GK, [0.3, 0.07, "SLKB"], [0.2, 0.3, "STP"], [0.18, 0.5, "STP"], [0.2, 0.7, "STP"], [0.3, 0.93, "SĞKB"], [0.5, 0.28, "MO"], [0.46, 0.5, "DOS"], [0.5, 0.72, "MO"], [0.88, 0.38, "SNT"], [0.88, 0.62, "SNT"]],
  };

  const MODES = [
    ["full", "Tam saha · iki takım"],
    ["half1", "Yarı saha · tek takım"],
    ["half2", "Yarı saha · iki takım"],
  ];
  // Dizilişi sahaya yerleştirme: her görünümde iki takımın oturduğu alan
  function place(mode, team, d, w) {
    let x;
    if (mode === "full") x = team === 0 ? 4 + d * 46 : L - (4 + d * 46);
    else if (mode === "half1") x = 55 + d * 40;
    else x = team === 0 ? 53 + d * 37 : 103.5 - d * 26;
    const y = 4 + (team === 0 ? w : 1 - w) * (W - 8);
    return { x: r1(x), y: r1(y) };
  }

  const TOOLS = [
    ["select", "Seç / taşı", "V", '<path d="M5 3l14 8-6 2-3 6z"/>'],
    ["pen", "Serbest çizim", "P", '<path d="M3 21c3-1 4-4 7-7l7-7 3 3-7 7c-3 3-6 4-10 4z"/>'],
    ["line", "Düz çizgi", "L", '<path d="M4 20L20 4"/>'],
    ["arrow", "Ok (koşu)", "A", '<path d="M4 20L19 5"/><path d="M10 5h9v9"/>'],
    ["dash", "Kesik ok (pas)", "D", '<path d="M4 20l3-3M10 14l3-3M16 8l3-3" /><path d="M11 5h8v8"/>'],
    ["curve", "Kavisli kesik ok (serbestçe çiz)", "C", '<path d="M4 20c0-6 3-9 7-10" stroke-dasharray="3 3"/><path d="M11 10c4-1 6-2 8-5" stroke-dasharray="3 3"/><path d="M13 4h6v6"/>'],
    ["rect", "Alan (dikdörtgen)", "R", '<rect x="4" y="6" width="16" height="12" rx="1"/>'],
    ["ellipse", "Alan (elips)", "E", '<ellipse cx="12" cy="12" rx="9" ry="6"/>'],
    ["poly", "Serbest alan (noktalarla; bitirmek için çift tıkla)", "G", '<path d="M4 18L7 5l10 2 3 9-9 4z"/>'],
    ["eraser", "Silgi (çizime tıkla)", "X", '<path d="M16 3l5 5-11 11H5l-2-2z"/><path d="M9 21h12"/>'],
  ];
  const COLORS = [
    ["accent", "Vurgu", "var(--green)"],
    ["ink", "Açık", "var(--ink)"],
    ["red", "Kırmızı", "#EF4444"],
    ["blue", "Mavi", "#3B82F6"],
    ["yellow", "Sarı", "#FACC15"],
  ];
  const colorOf = (k) => (COLORS.find((c) => c[0] === k) || COLORS[0])[2];

  const LAYERS = [
    ["avg", "Ortalama pozisyon"],
    ["heat", "Isı haritası"],
    ["passnet", "Pas ağı"],
    ["shots", "Şut haritası"],
    ["press", "Top kazanma / baskı"],
  ];
  const ZONES = [
    ["grid", "18 bölge ızgarası"],
    ["lanes", "5 koridor (half-space)"],
    ["z14", "Zone 14"],
    ["golden", "Golden zone"],
  ];

  // ------------------------------------------------------------ durum
  function team(name, formation) {
    return {
      name, formation,
      players: FORMATIONS[formation].map((_, i) => ({ n: i + 1, name: "" })),
      bench: Array.from({ length: 11 }, (_, i) => ({ n: i + 12, name: "" })),
      reserves: [],
    };
  }
  // Serbest mod ve Gerçek takımlar ayrı tahtalarda tutulur: biri diğerini bozmaz
  function board(names) {
    return {
      teams: [team(names[0], "4-3-3"), team(names[1], "4-4-2")],
      pos: { full: [null, null], half1: [null, null], half2: [null, null] },
      draw: { full: [], half1: [], half2: [] },
    };
  }
  const FREE_NAMES = ["Takım A", "Takım B"], REAL_NAMES = ["Takım seç", "Takım seç"];
  function defaults() {
    return {
      mode: "full",
      src: "free",
      season: null,
      boards: { free: board(FREE_NAMES), real: board(REAL_NAMES) },
      zones: { on: false, grid: true, lanes: true, z14: true, golden: true },
      layers: {},
      tool: "select",
      color: "accent",
    };
  }
  let T;
  function load() {
    try {
      const raw = JSON.parse(localStorage.getItem(KEY) || "null") || {};
      if (raw.teams && !raw.boards) {   // ilk sürümden kalan kayıt: serbest moda taşınır
        raw.boards = { free: { teams: raw.teams, pos: raw.pos, draw: raw.draw } };
        delete raw.teams; delete raw.pos; delete raw.draw;
      }
      const d = defaults();
      T = Object.assign(d, raw);
      T.zones = Object.assign(defaults().zones, T.zones);
      T.boards = Object.assign({ free: board(FREE_NAMES), real: board(REAL_NAMES) }, T.boards);
      if (T.src !== "real") T.src = "free";
      for (const b of Object.values(T.boards)) {
        for (const m of ["full", "half1", "half2"]) {
          if (!b.pos || !Array.isArray(b.pos[m])) (b.pos = b.pos || {})[m] = [null, null];
          if (!b.draw || !Array.isArray(b.draw[m])) (b.draw = b.draw || {})[m] = [];
        }
        b.teams.forEach((t) => { if (!FORMATIONS[t.formation]) t.formation = "4-3-3"; if (!Array.isArray(t.reserves)) t.reserves = []; });
      }
    } catch { T = defaults(); }
  }
  const save = () => localStorage.setItem(KEY, JSON.stringify(T));
  load();
  const B = () => T.boards[T.src];

  const visibleTeams = () => (T.mode === "half1" ? [0] : [0, 1]);
  function positions(ti) {
    const m = T.mode;
    if (!B().pos[m][ti]) B().pos[m][ti] = FORMATIONS[B().teams[ti].formation].map(([d, w]) => place(m, ti, d, w));
    return B().pos[m][ti];
  }
  const roleOf = (ti, i) => FORMATIONS[B().teams[ti].formation][i][2];
  // Yarı sahada saha dikey çizilir: hücum edilen kale üstte, Takım A'nın sol kanadı solda.
  // Veriler (oyuncu yerleri, çizimler) hep aynı yatay saha ölçüsünde tutulur; sadece görüntü döner.
  const vertical = () => T.mode !== "full";
  const ROT = `matrix(0 -1 1 0 0 ${L})`; // (x, y) -> (y, 105 - x)
  const viewBox = () => (vertical() ? [-4, -4.5, W + 8, L / 2 + 9.5] : [-4, -4, L + 8, W + 8]);
  const bounds = () => (vertical() ? [L / 2 - 5, -4, L + 4.5, W + 4] : [-4, -4, L + 4, W + 4]);
  const upright = () => (vertical() ? " rotate(90) scale(0.78)" : ""); // yazılar dönmesin; yakın görünümde pullar biraz küçülür
  const ztext = (a) => sv("text", { ...a, transform: vertical() ? `rotate(90 ${a.x} ${a.y})` : null });

  let sel = null;      // { team, kind: "players" | "bench", i }
  let selDraw = -1;    // seçili çizim
  let undo = [];       // çizim geçmişi (geri al)
  const snapshot = () => { undo.push(JSON.stringify(B().draw[T.mode])); if (undo.length > 60) undo.shift(); };

  // ------------------------------------------------------------ iskelet
  const root = document.getElementById("tactics");
  const svg = sv("svg", { class: "tac-pitch", role: "img", "aria-label": "Taktik tahtası sahası" });
  const gPitch = sv("g"), gZones = sv("g", { class: "tac-zones" }), gData = sv("g"), gDraw = sv("g", { class: "tac-draw" }), gPrev = sv("g"), gPlayers = sv("g", { class: "tac-players" });
  const gRoot = sv("g");
  gRoot.append(gPitch, gZones, gData, gDraw, gPrev, gPlayers);
  svg.append(gRoot);

  const modeBox = el("div", { class: "seg", role: "radiogroup", "aria-label": "Görünüm" });
  const srcBox = el("div", { class: "seg", role: "radiogroup", "aria-label": "Kadro kaynağı" });
  const teamBox = el("div", { class: "tac-teams" });
  const toolBox = el("div", { class: "tac-tools", role: "toolbar", "aria-label": "Çizim araçları", "aria-orientation": "vertical" });
  const layerBar = el("div", { class: "tac-layers", "aria-label": "Maç verisi katmanları" });
  const notice = el("div", { class: "tac-notice", hidden: true });
  const editor = el("div", { class: "tac-editor" });
  const benchBox = el("div", { class: "tac-bench" });

  root.append(
    el("div", { class: "tac-top" },
      el("div", {}, el("h1", { text: "Taktik tahtası" }), el("p", { class: "muted small", text: "Oyuncuları sürükle, sol menüden çiz. Yedekleri sahadaki oyuncunun üstüne sürükleyince oyuncu değişikliği olur." })),
      el("div", { class: "tac-segs" }, srcBox, modeBox)),
    teamBox,
    el("div", { class: "tac-main" },
      toolBox,
      el("div", { class: "tac-col" },
        el("div", { class: "tac-board" }, layerBar, notice, el("div", { class: "tac-svgwrap" }, svg)),
        editor,
        benchBox)));

  // ------------------------------------------------------------ üst menü
  // ------------------------------------------------------------ gerçek takımlar
  // Rol -> 7 mevki (ilk tercih); o mevkide oyuncu yoksa 4'lü gruptan seçilir
  const DETAIL = { KL: "Kaleci", SLB: "Bek", STP: "Stoper", "SĞB": "Bek", SLKB: "Bek", "SĞKB": "Bek",
    DOS: "Defansif OS", MO: "Merkez OS", OOS: "Merkez OS", SLO: "Kanat", "SĞO": "Kanat",
    SLK: "Kanat", "SĞK": "Kanat", SNT: "Santrafor" };
  const GROUP = { KL: "Kaleci", SLB: "Defans", STP: "Defans", "SĞB": "Defans", SLKB: "Defans", "SĞKB": "Defans",
    DOS: "Orta saha", MO: "Orta saha", OOS: "Orta saha", SLO: "Orta saha", "SĞO": "Orta saha",
    SLK: "Forvet", "SĞK": "Forvet", SNT: "Forvet" };
  let REAL = null, realErr = "";   // sunucudan gelen takım listesi
  async function loadReal(season) {
    try {
      const r = await fetch("/api/tactics/teams" + (season ? `?season=${encodeURIComponent(season)}` : ""));
      REAL = await r.json(); realErr = "";
      T.season = REAL.season; save();
    } catch { REAL = null; realErr = "Takım listesi alınamadı. Site açık mı?"; }
    renderTop();
  }
  const toPlayer = (p, n) => ({ n, name: p.name, pid: p.player_id, pos: p.position, minutes: p.minutes, starts: p.starts, apps: p.appearances, squad: p.squad, age: p.age, rating: p.rating });
  // İlk 11: dizilişin her rolüne o mevkide en çok ilk 11'de başlayan (sunucu bu sırayla gönderir).
  // Yedek: kalanlardan en çok maç kadrosuna yazılan 11 kişi, aralarında en az bir kaleci.
  function autoLineup(t) {
    const pool = [...(t.squad || [])];
    const take = (pred) => { const i = pool.findIndex(pred); return i < 0 ? null : pool.splice(i, 1)[0]; };
    const xi = FORMATIONS[t.formation].map(([, , role]) => {
      const g = GROUP[role];
      return take((p) => p.position === DETAIL[role]) || take((p) => (p.group || p.position) === g) || (role === "KL" ? take(() => true) : take((p) => p.position !== "Kaleci") || take(() => true));
    });
    pool.sort((a, b) => (b.squad || 0) - (a.squad || 0) || (b.minutes || 0) - (a.minutes || 0));
    const gk = take((p) => p.position === "Kaleci");
    const bench = [...(gk ? [gk] : []), ...pool.splice(0, gk ? 10 : 11)];
    t.players = xi.map((p, i) => (p ? toPlayer(p, i + 1) : { n: i + 1, name: "" }));
    t.bench = Array.from({ length: 11 }, (_, i) => (bench[i] ? toPlayer(bench[i], i + 12) : { n: i + 12, name: "" }));
    t.reserves = pool.map((p, i) => toPlayer(p, i + 23));
  }
  // Kadro eksikse uyarı: kaynak oyuncuları 20'şerlik sayfalarla veriyor, ücretsiz plan en fazla 3 sayfa
  function fetchNote(t) {
    const f = t.fetch;
    if (!f || !t.squad) return "";
    const total = f.total || f.planned;
    const parts = [];
    if (f.done < Math.min(total, f.max)) parts.push(`${t.name}: kadronun ${f.done}/${Math.min(total, f.max)} sayfası çekildi, ilk 11 eksik olabilir. Kalan sayfalar günlük görevle gelince "İlk 11'i yeniden seç"e bas.`);
    if (total > f.max) {
      const head = `${t.name} kaynakta ${total} sayfa; ücretsiz plan ${f.max} sayfa verdiği için son ${(total - f.max) * 20} kadar oyuncu sayfalarla gelmiyor.`;
      if (f.fill_planned && !f.fill_pending) parts.push(`${head} Düzenli oynayanlar maç kadrolarından tamamlandı (${f.fill_players} oyuncu eklendi).`);
      else parts.push(`${head} Düzenli oynayanlar maç kadrolarından ayrıca çekilecek (sayfalar bittikten sonra, sırada).`);
    }
    return parts.join(" ");
  }
  async function pickTeam(ti, teamId) {
    const t = B().teams[ti];
    if (!teamId) return;
    try {
      const r = await fetch(`/api/tactics/squad?team_id=${encodeURIComponent(teamId)}&season=${encodeURIComponent(T.season)}`);
      if (!r.ok) throw new Error();
      const sq = await r.json();
      Object.assign(t, { name: sq.team, pick: { team: +teamId, season: T.season, label: `${sq.league} · ${sq.season_label}` }, squad: sq.players, fetch: sq.fetch || null });
      autoLineup(t);
      for (const m of ["full", "half1", "half2"]) B().pos[m][ti] = null;
      sel = null; save(); renderAll();
    } catch { realErr = "Kadro alınamadı."; renderTop(); }
  }

  // ------------------------------------------------------------ üst menü
  function renderTop() {
    const real = T.src === "real";
    srcBox.replaceChildren(...[["free", "Serbest mod"], ["real", "Gerçek takımlar"]].map(([k, label]) => el("button", {
      type: "button", role: "radio", "aria-checked": String(T.src === k), class: T.src === k ? "on" : "",
      text: label, onclick: () => { T.src = k; sel = null; selDraw = -1; undo = []; save(); renderAll(); if (k === "real" && !REAL) loadReal(T.season); },
    })));
    modeBox.replaceChildren(...MODES.map(([k, label]) => el("button", {
      type: "button", role: "radio", "aria-checked": String(T.mode === k), class: T.mode === k ? "on" : "",
      text: label, onclick: () => { T.mode = k; sel = null; selDraw = -1; undo = []; save(); renderAll(); },
    })));
    const formSel = (t, ti) => {
      const form = el("select", { "aria-label": `${t.name} dizilişi` }, Object.keys(FORMATIONS).map((f) => el("option", { value: f, text: f, selected: f === t.formation })));
      form.onchange = () => {
        t.formation = form.value;
        for (const m of ["full", "half1", "half2"]) B().pos[m][ti] = null;
        save(); renderPlayers(); renderEditor();
      };
      return form;
    };
    const placeBtn = (ti) => el("button", { type: "button", class: "linkbtn", text: "Dizilişe göre diz", title: "Oyuncuları seçili dizilişin yerlerine geri koyar", onclick: () => { B().pos[T.mode][ti] = null; save(); renderPlayers(); } });
    const boxes = visibleTeams().map((ti) => {
      const t = B().teams[ti];
      if (!real) {
        const name = el("input", { type: "text", value: t.name, maxlength: 30, "aria-label": `Takım ${ti + 1} adı` });
        name.oninput = () => { t.name = name.value; save(); renderBench(); renderEditor(); };
        return el("div", { class: "tac-team" }, el("span", { class: `dot t${ti}`, "aria-hidden": "true" }), name, formSel(t, ti), placeBtn(ti));
      }
      const leagues = (REAL && REAL.leagues) || [];
      const curLeague = (t.pickLeague && leagues.find((l) => l.code === t.pickLeague)) ||
        leagues.find((l) => l.teams.some((x) => t.pick && x.id === t.pick.team)) || null;
      const lg = el("select", { "aria-label": "Lig" }, el("option", { value: "", text: "Lig seç" }),
        [1, 2].map((tier) => el("optgroup", { label: tier === 1 ? "1. ligler" : "2. ligler" },
          leagues.filter((l) => l.tier === tier).map((l) => el("option", { value: l.code, text: l.name, selected: curLeague && l.code === curLeague.code })))));
      lg.onchange = () => { t.pickLeague = lg.value; save(); renderTop(); };
      const tm = el("select", { "aria-label": "Takım", disabled: !curLeague }, el("option", { value: "", text: curLeague ? "Takım seç" : "Önce lig seç" }),
        (curLeague ? curLeague.teams : []).map((x) => el("option", { value: x.id, text: `${x.name} (${x.players})`, selected: t.pick && t.pick.team === x.id && t.pick.season === T.season })));
      tm.onchange = () => pickTeam(ti, tm.value);
      const redo = el("button", { type: "button", class: "linkbtn", text: "İlk 11'i yeniden seç", hidden: !t.squad, title: "Seçili dizilişe göre en çok ilk 11'de başlayanları sahaya dizer (yaptığın değişiklikler gider)", onclick: () => { autoLineup(t); for (const m of ["full", "half1", "half2"]) B().pos[m][ti] = null; sel = null; save(); renderAll(); } });
      return el("div", { class: "tac-team" }, el("span", { class: `dot t${ti}`, "aria-hidden": "true" }), lg, tm, formSel(t, ti), placeBtn(ti), redo);
    });
    let seasonSel = null;
    if (real && REAL && REAL.seasons.length) {
      seasonSel = el("select", { "aria-label": "Sezon" }, REAL.seasons.map((x) => el("option", { value: x.year, text: x.label, selected: x.year === REAL.season })));
      seasonSel.onchange = () => loadReal(+seasonSel.value);
    }
    const fetchNotes = real ? visibleTeams().map((ti) => fetchNote(B().teams[ti])).filter(Boolean) : [];
    const note = real && (realErr || (REAL && !REAL.leagues.length ? "Henüz takım verisi yok: günlük görev ilk ligleri çekince takımlar burada görünür." : (!REAL ? "Takımlar yükleniyor…" : "")));
    teamBox.replaceChildren(...[...boxes,
      el("div", { class: "tac-team-actions" },
        seasonSel,
        el("button", { type: "button", class: "ghost", text: "Takımları yer değiştir", title: "A ve B takımlarının yerini değiştirir", hidden: T.mode === "half1", onclick: () => { B().teams.reverse(); for (const m of ["full", "half1", "half2"]) B().pos[m] = [null, null]; sel = null; save(); renderAll(); } }),
        el("button", { type: "button", class: "ghost", text: "Tahtayı sıfırla", title: real ? "Gerçek takımlar tahtası boşalır (serbest mod etkilenmez)" : "Serbest mod tahtası başlangıç haline döner", onclick: resetAll })),
      note ? el("p", { class: "tac-note", text: note }) : null,
      ...fetchNotes.map((t) => el("p", { class: "tac-note", text: t }))].filter(Boolean));
  }
  let resetArmed = 0;
  function resetAll(e) {
    // Yanlışlıkla silmeyi önlemek için ikinci tıklama ister (açılır pencere yok)
    const b = e.currentTarget;
    if (Date.now() - resetArmed > 3000) { resetArmed = Date.now(); b.textContent = "Emin misin? Tekrar tıkla"; setTimeout(() => (b.textContent = "Tahtayı sıfırla"), 3000); return; }
    T.boards[T.src] = board(T.src === "real" ? REAL_NAMES : FREE_NAMES);
    sel = null; selDraw = -1; undo = [];
    save(); renderAll();
  }

  // ------------------------------------------------------------ sol menü
  function renderTools() {
    const toolBtns = TOOLS.map(([k, label, key, d]) => el("button", {
      type: "button", class: "tool" + (T.tool === k ? " on" : ""), title: `${label} (${key})`, "aria-label": label, "aria-pressed": String(T.tool === k),
      onclick: () => setTool(k),
    }, icon(d)));
    const colors = el("div", { class: "swatches", role: "radiogroup", "aria-label": "Çizim rengi" }, COLORS.map(([k, label, css]) => {
      const b = el("button", { type: "button", role: "radio", class: "sw" + (T.color === k ? " on" : ""), title: label, "aria-label": label, "aria-checked": String(T.color === k), onclick: () => { T.color = k; save(); renderTools(); } });
      b.style.background = css; return b;
    }));
    const zoneBtn = el("button", {
      type: "button", class: "tool wide" + (T.zones.on ? " on" : ""), title: "Saha bölge çizgilerini aç/kapa (Z)", "aria-pressed": String(T.zones.on),
      onclick: toggleZones,
    }, icon('<rect x="3" y="5" width="18" height="14"/><path d="M9 5v14M15 5v14M3 12h18"/>'), el("span", { text: "Bölgeler" }));
    const zoneOpts = el("div", { class: "zone-opts" }, ZONES.map(([k, label]) => {
      const c = el("input", { type: "checkbox", checked: T.zones[k] });
      c.onchange = () => { T.zones[k] = c.checked; if (c.checked) T.zones.on = true; save(); renderTools(); renderZones(); };
      return el("label", {}, c, label);
    }));
    toolBox.replaceChildren(
      ...toolBtns,
      el("hr"), colors,
      el("button", { type: "button", class: "tool", title: "Geri al (Ctrl+Z)", "aria-label": "Geri al", disabled: !undo.length, onclick: doUndo }, icon('<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 010 12h-3"/>')),
      el("button", { type: "button", class: "tool", title: "Bütün çizimleri sil", "aria-label": "Bütün çizimleri sil", disabled: !B().draw[T.mode].length, onclick: () => { snapshot(); B().draw[T.mode] = []; selDraw = -1; save(); renderDraw(); renderTools(); } }, icon('<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>')),
      el("hr"), zoneBtn, zoneOpts);
    svg.dataset.tool = T.tool;
  }
  function setTool(k) { T.tool = k; poly = null; renderPreview(); if (k !== "select") selDraw = -1; save(); renderTools(); renderDraw(); }
  function toggleZones() { T.zones.on = !T.zones.on; save(); renderTools(); renderZones(); }
  function doUndo() {
    if (!undo.length) return;
    B().draw[T.mode] = JSON.parse(undo.pop()); selDraw = -1; save(); renderDraw(); renderTools();
  }

  // ------------------------------------------------------------ saha
  function renderPitch() {
    const [x, y, w, h] = viewBox();
    svg.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
    if (vertical()) gRoot.setAttribute("transform", ROT); else gRoot.removeAttribute("transform");
    svg.style.setProperty("--ar", String(w / h)); // genişlik, ekran yüksekliğine sığacak şekilde (taktik.css)
    svg.classList.toggle("half", T.mode !== "full");
    const g = [];
    for (let i = 0; i < 10; i++) g.push(sv("rect", { x: i * 10.5, y: 0, width: 10.5, height: W, class: i % 2 ? "stripe b" : "stripe a" }));
    const line = (d) => g.push(sv("path", { d, class: "pl" }));
    line(`M0 0H${L}V${W}H0Z`);
    line(`M${L / 2} 0V${W}`);
    g.push(sv("circle", { cx: L / 2, cy: W / 2, r: 9.15, class: "pl" }));
    g.push(sv("circle", { cx: L / 2, cy: W / 2, r: 0.4, class: "spot" }));
    for (const side of [0, 1]) {
      const X = (v) => (side ? L - v : v);
      line(`M${X(0)} 13.84H${X(16.5)}V54.16H${X(0)}`);
      line(`M${X(0)} 24.84H${X(5.5)}V43.16H${X(0)}`);
      g.push(sv("circle", { cx: X(11), cy: W / 2, r: 0.4, class: "spot" }));
      line(`M${X(16.5)} 26.69A9.15 9.15 0 0 ${side ? 0 : 1} ${X(16.5)} 41.31`);
      g.push(sv("rect", { x: side ? L : -1.8, y: 30.34, width: 1.8, height: 7.32, class: "goal" }));
    }
    line(`M0 1A1 1 0 0 0 1 0M${L - 1} 0A1 1 0 0 0 ${L} 1M${L} ${W - 1}A1 1 0 0 0 ${L - 1} ${W}M1 ${W}A1 1 0 0 0 0 ${W - 1}`);
    gPitch.replaceChildren(...g);
  }

  function renderZones() {
    const z = T.zones, g = [];
    gZones.hidden = !z.on;
    if (z.on) {
      const both = T.mode === "full";
      if (z.z14) {
        g.push(sv("rect", { x: 70, y: W / 3, width: 17.5, height: W / 3, class: "zfill a" }));
        g.push(ztext({ x: 78.75, y: W / 2, class: "zlabel mid a", text: "Zone 14" }));
        if (both) {
          g.push(sv("rect", { x: 17.5, y: W / 3, width: 17.5, height: W / 3, class: "zfill b" }));
          g.push(ztext({ x: 26.25, y: W / 2, class: "zlabel mid b", text: "Zone 14 (B)" }));
        }
      }
      if (z.golden) {
        g.push(sv("rect", { x: 94, y: 24.84, width: 5.5, height: 18.32, class: "zfill gold" }));
        g.push(ztext({ x: 96.75, y: 23.4, class: "zlabel gold", text: "Golden zone" }));
        if (both) {
          g.push(sv("rect", { x: 5.5, y: 24.84, width: 5.5, height: 18.32, class: "zfill gold" }));
          g.push(ztext({ x: 8.25, y: 23.4, class: "zlabel gold", text: "Golden zone" }));
        }
      }
      if (z.grid) {
        for (const x of [17.5, 35, 52.5, 70, 87.5]) g.push(sv("path", { d: `M${x} 0V${W}`, class: "zline" }));
        for (const y of [W / 3, (2 * W) / 3]) g.push(sv("path", { d: `M0 ${y}H${L}`, class: "zline" }));
        // Klasik numaralama: Takım A'nın kalesinden başlar, her dikey şeritte üstten alta
        for (let c = 0; c < 6; c++) for (let r = 0; r < 3; r++) {
          g.push(ztext({ x: c * 17.5 + 1.2, y: r * (W / 3) + 2.6, class: "znum", text: String(c * 3 + r + 1) }));
        }
      }
      if (z.lanes) {
        for (const y of [13.84, 24.84, 43.16, 54.16]) g.push(sv("path", { d: `M0 ${y}H${L}`, class: "zlane" }));
      }
    }
    gZones.replaceChildren(...g);
  }

  // ------------------------------------------------------------ oyuncular
  const pr = () => 2.3;
  function renderPlayers() {
    const g = [], r = pr();
    for (const ti of visibleTeams()) {
      const pos = positions(ti);
      B().teams[ti].players.forEach((p, i) => {
        const isSel = sel && sel.team === ti && sel.kind === "players" && sel.i === i;
        // Uzun isimlerde sahada sadece soyadı yazılır (tam ad üstüne gelince görünür)
        const label = p.name ? (p.name.length > 14 ? p.name.trim().split(/\s+/).pop() : p.name) : roleOf(ti, i);
        g.push(sv("g", { class: `pl-tok t${ti}${isSel ? " sel" : ""}`, transform: `translate(${pos[i].x} ${pos[i].y})${upright()}`, "data-team": ti, "data-i": i },
          p.pid ? sv("title", { text: `${p.name}\n${infoText(p)}` }) : null,
          sv("circle", { r: r + 0.9, class: "ring" }),
          sv("circle", { r, class: "body" }),
          sv("text", { y: 0.7, class: "num", text: String(p.n) }),
          sv("text", { y: r + 2.2, class: "name", text: label })));
      });
    }
    gPlayers.replaceChildren(...g);
  }

  // ------------------------------------------------------------ çizimler
  function arrowHead(a, b, size) {
    const ang = Math.atan2(b.y - a.y, b.x - a.x), s = size;
    const p1 = [b.x - s * Math.cos(ang - 0.45), b.y - s * Math.sin(ang - 0.45)];
    const p2 = [b.x - s * Math.cos(ang + 0.45), b.y - s * Math.sin(ang + 0.45)];
    return `M${b.x} ${b.y}L${p1[0]} ${p1[1]}L${p2[0]} ${p2[1]}Z`;
  }
  function shapeEls(d, idx) {
    const c = colorOf(d.color);
    const st = `stroke:${c};`;
    const fillSt = `fill:${c};stroke:${c};`;
    const out = [];
    const P = d.pts;
    if (d.type === "curve" && P.length >= 2) {
      // Noktalar arasından yumuşak bir eğri geçer; ok başı son parçanın yönüne bakar
      const end = P[P.length - 1];
      const back = P[Math.max(0, P.length - 4)];
      const hs = 1.8, len = Math.hypot(end.x - back.x, end.y - back.y) || 1;
      const tip = { x: end.x - ((end.x - back.x) / len) * hs * 0.8, y: end.y - ((end.y - back.y) / len) * hs * 0.8 };
      const pts = [...P.slice(0, -1), tip];
      let dd = `M${pts[0].x} ${pts[0].y}`;
      for (let i = 1; i < pts.length - 1; i++) {
        const mx = (pts[i].x + pts[i + 1].x) / 2, my = (pts[i].y + pts[i + 1].y) / 2;
        dd += `Q${pts[i].x} ${pts[i].y} ${r1(mx)} ${r1(my)}`;
      }
      dd += `L${tip.x} ${tip.y}`;
      out.push(sv("path", { d: dd, class: "dr line dashed", style: st }));
      out.push(sv("path", { d: arrowHead(back, end, hs), class: "dr head", style: `fill:${c};` }));
    } else if (d.type === "pen") out.push(sv("path", { d: "M" + P.map((p) => `${p.x} ${p.y}`).join("L"), class: "dr line", style: st }));
    else if (d.type === "line" || d.type === "arrow" || d.type === "dash") {
      const [a, b] = P, len = Math.hypot(b.x - a.x, b.y - a.y) || 1, hs = 1.8;
      const end = d.type === "line" ? b : { x: b.x - ((b.x - a.x) / len) * hs * 0.8, y: b.y - ((b.y - a.y) / len) * hs * 0.8 };
      out.push(sv("path", { d: `M${a.x} ${a.y}L${end.x} ${end.y}`, class: "dr line" + (d.type === "dash" ? " dashed" : ""), style: st }));
      if (d.type !== "line") out.push(sv("path", { d: arrowHead(a, b, hs), class: "dr head", style: `fill:${c};` }));
    } else if (d.type === "rect") {
      const [a, b] = P;
      out.push(sv("rect", { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), width: Math.abs(b.x - a.x), height: Math.abs(b.y - a.y), class: "dr area", style: fillSt }));
    } else if (d.type === "ellipse") {
      const [a, b] = P;
      out.push(sv("ellipse", { cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2, rx: Math.abs(b.x - a.x) / 2, ry: Math.abs(b.y - a.y) / 2, class: "dr area", style: fillSt }));
    } else if (d.type === "poly") {
      out.push(sv("path", { d: "M" + P.map((p) => `${p.x} ${p.y}`).join("L") + "Z", class: "dr area", style: fillSt }));
    }
    const g = sv("g", { "data-di": idx, class: idx === selDraw ? "dsel" : "" }, out);
    return g;
  }
  function renderDraw() {
    gDraw.replaceChildren(...B().draw[T.mode].map((d, i) => shapeEls(d, i)));
  }
  let cur = null, poly = null, hover = null;
  function renderPreview() {
    const g = [];
    if (cur) g.push(shapeEls(cur, -1));
    if (poly) {
      const pts = hover ? [...poly.pts, hover] : poly.pts;
      g.push(sv("path", { d: "M" + pts.map((p) => `${p.x} ${p.y}`).join("L"), class: "dr line dashed", style: `stroke:${colorOf(poly.color)};` }));
      poly.pts.forEach((p) => g.push(sv("circle", { cx: p.x, cy: p.y, r: 0.5, style: `fill:${colorOf(poly.color)}` })));
    }
    gPrev.replaceChildren(...g);
  }

  // ------------------------------------------------------------ veri katmanları (yer tutucu)
  function renderLayers() {
    layerBar.replaceChildren(
      el("span", { class: "lbl", text: "Maç verisi" }),
      ...LAYERS.map(([k, label]) => el("button", {
        type: "button", class: "chip" + (T.layers[k] ? " on" : ""), "aria-pressed": String(!!T.layers[k]), text: label,
        onclick: () => { T.layers[k] = !T.layers[k]; save(); renderLayers(); },
      })),
      el("select", { "aria-label": "Maç seç", disabled: true, title: "Canlı ve geçmiş maç verisi sonraki aşamada bağlanacak" }, el("option", { text: "Maç seç (yakında)" })));
    const on = LAYERS.filter(([k]) => T.layers[k]).map(([, l]) => l);
    notice.hidden = !on.length;
    notice.textContent = on.length ? `${on.join(", ")}: maç verisi henüz bağlı değil. Canlı maç ve maç içi istatistikler eklenince bu katman sahanın üstüne çizilecek.` : "";
  }

  // ------------------------------------------------------------ seçili oyuncu
  const KIND = { players: "İlk 11", bench: "Yedek", reserves: "Rezerv" };
  const nf = (v) => new Intl.NumberFormat("tr-TR").format(v);
  function infoText(p) {
    if (!p.pid) return "";
    return [p.pos, p.age ? `${p.age} yaş` : null, `${p.starts ?? 0} ilk 11`, p.squad != null ? `${p.squad} kez maç kadrosunda` : null, `${nf(p.minutes ?? 0)} dk`, p.rating ? `puan ${p.rating}` : null].filter(Boolean).join(" · ");
  }
  function renderEditor() {
    if (!sel) {
      editor.replaceChildren(el("span", { class: "muted small", text: "Bir oyuncuya ya da yedeğe tıkla: forma numarası ve adını buradan yazarsın." }));
      return;
    }
    const p = B().teams[sel.team][sel.kind][sel.i];
    if (!p) { sel = null; renderEditor(); return; }
    const num = el("input", { type: "number", min: 1, max: 99, value: p.n, class: "num", "aria-label": "Forma numarası" });
    const name = el("input", { type: "text", value: p.name, maxlength: 28, placeholder: sel.kind === "players" ? roleOf(sel.team, sel.i) : "Oyuncu adı", "aria-label": "Oyuncu adı" });
    num.oninput = () => { const v = parseInt(num.value, 10); if (v >= 1 && v <= 99) { p.n = v; save(); renderPlayers(); renderBench(); } };
    name.oninput = () => { p.name = name.value; save(); renderPlayers(); renderBench(); };
    editor.replaceChildren(...[
      el("span", { class: `dot t${sel.team}`, "aria-hidden": "true" }),
      el("strong", { text: `${B().teams[sel.team].name} · ${KIND[sel.kind]}` }),
      num, name,
      p.pid ? el("span", { class: "muted small", text: infoText(p) }) : null,
      sel.kind !== "players" ? el("span", { class: "muted small", text: "Sahadaki bir oyuncuya sürükle ya da o oyuncuya tıkla: oyuncu değişikliği." }) : null,
      el("button", { type: "button", class: "linkbtn", text: "Bitti", onclick: () => { sel = null; renderPlayers(); renderBench(); renderEditor(); } })].filter(Boolean));
    if (sel.focus && !p.pid) name.focus();
    sel.focus = false;
  }

  // ------------------------------------------------------------ yedek kulübesi ve rezervler
  function chips(ti, kind) {
    return B().teams[ti][kind].map((p, i) => el("button", {
      type: "button", class: `bench-chip t${ti}` + (sel && sel.team === ti && sel.kind === kind && sel.i === i ? " sel" : ""),
      "data-team": ti, "data-kind": kind, "data-bi": i,
      title: (p.pid ? infoText(p) + "\n" : "") + "Sahadaki oyuncunun üstüne sürükle: oyuncu değişikliği",
    }, el("span", { class: "bn", text: String(p.n) }), el("span", { class: "bname", text: p.name || (kind === "bench" ? "Yedek" : "Rezerv") })));
  }
  function renderBench() {
    benchBox.replaceChildren(...visibleTeams().map((ti) => {
      const t = B().teams[ti];
      return el("div", { class: "bench-team" },
        el("div", { class: "bench-head" }, el("span", { class: `dot t${ti}`, "aria-hidden": "true" }), el("strong", { text: t.name }), el("span", { class: "muted small", text: "Yedekler" })),
        el("div", { class: "bench-row" }, chips(ti, "bench")),
        t.reserves.length ? el("div", { class: "bench-head sub" }, el("span", { class: "muted small", text: `Rezervler (${t.reserves.length})` })) : null,
        t.reserves.length ? el("div", { class: "bench-row reserves" }, chips(ti, "reserves")) : null);
    }));
  }
  // İki yerdeki oyuncuyu değiştirir (ilk 11, yedek, rezerv arasında)
  function swap(ti, kindA, iA, kindB, iB) {
    const t = B().teams[ti];
    [t[kindA][iA], t[kindB][iB]] = [t[kindB][iB], t[kindA][iA]];
    sel = { team: ti, kind: kindB, i: iB };
    save(); renderPlayers(); renderBench(); renderEditor();
  }

  // ------------------------------------------------------------ fare / dokunma
  function pt(e) {
    const p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
    const q = p.matrixTransform(gRoot.getScreenCTM().inverse());
    return { x: r1(q.x), y: r1(q.y) };
  }
  const inView = (p) => {
    const [x1, y1, x2, y2] = bounds();
    return { x: r1(clamp(p.x, x1 + 1, x2 - 1)), y: r1(clamp(p.y, y1 + 1, y2 - 1)) };
  };
  let drag = null;

  svg.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    const p = pt(e);
    const tok = e.target.closest(".pl-tok");
    const dr = e.target.closest("[data-di]");
    if (T.tool === "select" || T.tool === "eraser") {
      if (T.tool === "eraser") {
        if (dr) { snapshot(); B().draw[T.mode].splice(+dr.dataset.di, 1); save(); renderDraw(); renderTools(); }
        return;
      }
      if (tok) {
        const ti = +tok.dataset.team, i = +tok.dataset.i;
        if (sel && sel.kind !== "players" && sel.team === ti) { swap(ti, sel.kind, sel.i, "players", i); return; }
        drag = { kind: "player", ti, i, el: tok, start: p, orig: { ...positions(ti)[i] }, moved: false };
        svg.setPointerCapture(e.pointerId);
        return;
      }
      if (dr) {
        selDraw = +dr.dataset.di; renderDraw();
        drag = { kind: "draw", di: selDraw, start: p, orig: JSON.stringify(B().draw[T.mode][selDraw].pts), before: JSON.stringify(B().draw[T.mode]), moved: false };
        svg.setPointerCapture(e.pointerId);
        return;
      }
      if (selDraw !== -1 || sel) { selDraw = -1; sel = null; renderDraw(); renderPlayers(); renderBench(); renderEditor(); }
      return;
    }
    if (T.tool === "poly") {
      if (!poly) poly = { type: "poly", color: T.color, pts: [] };
      const last = poly.pts[poly.pts.length - 1];
      if (!last || Math.hypot(last.x - p.x, last.y - p.y) > 0.6) poly.pts.push(p);
      renderPreview();
      return;
    }
    cur = { type: T.tool, color: T.color, pts: T.tool === "pen" || T.tool === "curve" ? [p] : [p, p] };
    svg.setPointerCapture(e.pointerId);
    renderPreview();
  });
  svg.addEventListener("pointermove", (e) => {
    const p = pt(e);
    if (poly) { hover = p; renderPreview(); }
    if (cur) {
      if (cur.type === "pen" || cur.type === "curve") { const l = cur.pts[cur.pts.length - 1]; if (Math.hypot(l.x - p.x, l.y - p.y) > (cur.type === "curve" ? 0.8 : 0.4)) cur.pts.push(p); }
      else cur.pts[1] = p;
      renderPreview();
      return;
    }
    if (!drag) return;
    const dx = p.x - drag.start.x, dy = p.y - drag.start.y;
    if (Math.hypot(dx, dy) > 0.5) drag.moved = true;
    if (!drag.moved) return;
    if (drag.kind === "player") {
      const q = inView({ x: drag.orig.x + dx, y: drag.orig.y + dy });
      drag.el.setAttribute("transform", `translate(${q.x} ${q.y})${upright()}`);
      drag.now = q;
    } else {
      const orig = JSON.parse(drag.orig);
      B().draw[T.mode][drag.di].pts = orig.map((o) => ({ x: r1(o.x + dx), y: r1(o.y + dy) }));
      renderDraw();
    }
  });
  function endPointer(e) {
    if (cur) {
      const d = cur; cur = null; renderPreview();
      const a = d.pts[0], b = d.pts[d.pts.length - 1];
      const size = d.type === "pen" ? d.pts.length : d.type === "curve" ? (d.pts.length > 2 ? 2 : Math.hypot(b.x - a.x, b.y - a.y)) : Math.hypot(b.x - a.x, b.y - a.y);
      if (size > 1.5) { snapshot(); B().draw[T.mode].push(d); save(); renderDraw(); renderTools(); }
      return;
    }
    if (!drag) return;
    const dg = drag; drag = null;
    if (dg.kind === "player") {
      if (!dg.moved) {
        sel = { team: dg.ti, kind: "players", i: dg.i, focus: true };
        renderPlayers(); renderBench(); renderEditor();
        return;
      }
      // Yedek kulübesine bırakıldıysa oyuncu değişikliği
      const hit = e && document.elementFromPoint(e.clientX, e.clientY);
      const chip = hit && hit.closest && hit.closest(".bench-chip");
      if (chip && +chip.dataset.team === dg.ti) { positions(dg.ti); renderPlayers(); swap(dg.ti, "players", dg.i, chip.dataset.kind, +chip.dataset.bi); return; }
      positions(dg.ti)[dg.i] = dg.now; save(); renderPlayers();
    } else if (dg.moved) {
      undo.push(dg.before); save(); renderTools();
    }
  }
  svg.addEventListener("pointerup", endPointer);
  svg.addEventListener("pointercancel", () => { cur = null; drag = null; renderPreview(); renderPlayers(); renderDraw(); });
  svg.addEventListener("dblclick", (e) => {
    if (!poly) return;
    e.preventDefault();
    finishPoly();
  });
  function finishPoly() {
    if (poly && poly.pts.length >= 3) { snapshot(); B().draw[T.mode].push(poly); save(); }
    poly = null; hover = null; renderPreview(); renderDraw(); renderTools();
  }

  // Yedek: sahaya sürükle (ya da tıkla, sonra sahadaki oyuncuya tıkla)
  let bdrag = null;
  benchBox.addEventListener("pointerdown", (e) => {
    const chip = e.target.closest(".bench-chip");
    if (!chip || e.button !== 0) return;
    e.preventDefault(); // sürüklerken yazı seçilmesin
    bdrag = { ti: +chip.dataset.team, kind: chip.dataset.kind, bi: +chip.dataset.bi, x: e.clientX, y: e.clientY, ghost: null, chip };
  });
  document.addEventListener("pointermove", (e) => {
    if (!bdrag) return;
    if (!bdrag.ghost && Math.hypot(e.clientX - bdrag.x, e.clientY - bdrag.y) > 5) {
      bdrag.ghost = el("div", { class: `bench-ghost t${bdrag.ti}`, text: String(B().teams[bdrag.ti][bdrag.kind][bdrag.bi].n) });
      document.body.append(bdrag.ghost);
    }
    if (bdrag.ghost) { bdrag.ghost.style.left = e.clientX + "px"; bdrag.ghost.style.top = e.clientY + "px"; }
  });
  document.addEventListener("pointerup", (e) => {
    if (!bdrag) return;
    const b = bdrag; bdrag = null;
    if (b.ghost) {
      b.ghost.remove();
      const hit = document.elementFromPoint(e.clientX, e.clientY);
      const tok = hit && hit.closest && hit.closest(".pl-tok");
      const chip = hit && hit.closest && hit.closest(".bench-chip");
      if (tok && +tok.dataset.team === b.ti) swap(b.ti, b.kind, b.bi, "players", +tok.dataset.i);
      else if (chip && chip !== b.chip && +chip.dataset.team === b.ti) swap(b.ti, b.kind, b.bi, chip.dataset.kind, +chip.dataset.bi);
      return;
    }
    const same = sel && sel.kind === b.kind && sel.team === b.ti && sel.i === b.bi;
    sel = same ? null : { team: b.ti, kind: b.kind, i: b.bi, focus: true };
    renderPlayers(); renderBench(); renderEditor();
  });
  document.addEventListener("pointercancel", () => { if (bdrag && bdrag.ghost) bdrag.ghost.remove(); bdrag = null; });

  // ------------------------------------------------------------ klavye
  document.addEventListener("keydown", (e) => {
    if (root.hidden) return;
    const tag = (e.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "select" || tag === "textarea") return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); doUndo(); return; }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Escape") { if (poly) { poly = null; renderPreview(); } else if (sel || selDraw !== -1) { sel = null; selDraw = -1; renderAll(); } return; }
    if (e.key === "Enter" && poly) { finishPoly(); return; }
    if ((e.key === "Delete" || e.key === "Backspace") && selDraw !== -1) {
      e.preventDefault(); snapshot(); B().draw[T.mode].splice(selDraw, 1); selDraw = -1; save(); renderDraw(); renderTools(); return;
    }
    const k = e.key.toUpperCase();
    if (k === "Z") { toggleZones(); return; }
    const t = TOOLS.find((x) => x[2] === k);
    if (t) setTool(t[0]);
  });

  function renderAll() { renderTop(); renderTools(); renderLayers(); renderPitch(); renderZones(); renderDraw(); renderPreview(); renderPlayers(); renderEditor(); renderBench(); }
  renderAll();

  window.FNTactics = {
    formations: FORMATIONS,   // kadro kurucu da (kadro.js) aynı dizilişleri kullanır
    show: () => { renderAll(); if (T.src === "real" && !REAL) loadReal(T.season); },
    // Yan menüdeki alt menü için: hangi tahta/saha açık, ve dışarıdan değiştirme
    state: () => ({ src: T.src, mode: T.mode, modes: MODES }),
    set: (patch) => {
      if (patch.src) T.src = patch.src;
      if (patch.mode) T.mode = patch.mode;
      sel = null; selDraw = -1; undo = []; save();
      if (S.tab === "tactics") { renderAll(); if (T.src === "real" && !REAL) loadReal(T.season); }
    },
  };
})();
