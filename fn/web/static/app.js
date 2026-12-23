// Football Nerdy ekranı: oyuncu listesi + filtre sekmesi.
// Sayfadaki tüm yazılar textContent ile basılır (veriden gelen metin HTML olarak yorumlanmaz).
"use strict";

const $ = (id) => document.getElementById(id);
const STORE = "fn.state.v1";
const SAVED = "fn.saved.v1";

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "text") el.textContent = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const nf = (v, unit) => {
  if (v === null || v === undefined) return null;
  const digits = unit === "minutes" || Number.isInteger(v) ? 0 : (Math.abs(v) >= 10 ? 1 : 2);
  return new Intl.NumberFormat("tr-TR", { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(v);
};

let META = null;
const STAT = {};
let INFO = {};
const defaults = () => ({
  tab: "home",
  season: null,
  leagues: [],
  positions: [], label: "",
  age_min: null, age_max: null, min_minutes: null,
  include_low: true,
  name: "",
  pool: "own", pool_group: "big5",
  filters: [],
  columns: null,
  combo: [],
  compare: "position",
  sort: null, desc: true, page: 1,
  list: { league: "", position: "", label: "", sort: "minutes", desc: true, page: 1 },
});
let S = defaults();

// Ekran durumu sadece bu sekme açıkken saklanır (sessionStorage): sayfa yenilenince korunur,
// site yeniden açılınca varsayılan halle başlar. Kayıtlı aramalar kalıcıdır (localStorage).
function save() { sessionStorage.setItem(STORE, JSON.stringify(S)); }
function load() {
  localStorage.removeItem(STORE);   // eski sürümden kalan kalıcı durum
  try { S = Object.assign(defaults(), JSON.parse(sessionStorage.getItem(STORE) || "{}")); } catch { S = defaults(); }
}

// ------------------------------------------------------------------ başlangıç
async function init() {
  load();
  META = await (await fetch("/api/meta")).json();
  await window.FNAuth?.ready;   // giriş durumu (account.js): kayıtlı aramalar hesaptan gelsin
  META.stats.forEach((s) => (STAT[s.key] = s));
  S.filters = S.filters.filter((f) => STAT[f.stat]);
  INFO = Object.fromEntries(META.info.map((f, i) => [f.key, { ...f, order: i, group: "Kişisel bilgi" }]));
  META.stats.forEach((s, i) => (s.order = 100 + i));
  if (!Array.isArray(S.columns)) S.columns = [...META.default_columns];
  S.columns = S.columns.filter((k) => STAT[k] || INFO[k]);
  S.combo = (S.combo || []).filter((k) => STAT[k] && STAT[k].ranked);
  S.leagues = S.leagues.filter((c) => META.leagues.some((l) => l.code === c));
  if (!META.ready) {
    // Veri yokken de Taktik tahtası, Oyunlar, Hakkında ve Ayarlar açılabilir (oyuncu verisine ihtiyaçları yok)
    const free = ["tactics", "games", "about", "settings"];
    const freeNav = { tactics: "nav-tactics", games: "nav-games", about: "nav-about", settings: "nav-settings" };
    for (const tab of free) $(freeNav[tab]).onclick = (e) => { e.preventDefault(); setTab(tab); };
    const back = (e) => {
      e.preventDefault(); S.tab = "list"; save();
      for (const id of PAGES) $(id).hidden = true;
      $("notready").hidden = false;
      for (const id of Object.values(freeNav)) { $(id).classList.remove("active"); $(id).removeAttribute("aria-current"); }
      window.FNSide?.onTab(null);
    };
    for (const id of ["nav-home", "nav-players", "nav-sub-list", "nav-sub-filter", "nav-sub-similar", "nav-watch", "nav-compare", "nav-history", "nav-squad", "brand"]) $(id).onclick = back;
    $("notready").hidden = false; $("layout").hidden = true; $("subnav").hidden = true; $("home").hidden = true;
    if (free.includes(S.tab)) setTab(S.tab);
    return;
  }
  if (!S.season || !META.seasons.some((x) => x.year === S.season)) S.season = META.seasons[0]?.year ?? null;

  // Seçim kutuları
  const leagueOpts = (sel, first) => {
    sel.replaceChildren(h("option", { value: "" , text: first }));
    for (const tier of [1, 2]) {
      const g = h("optgroup", { label: tier === 1 ? "1. ligler" : "2. ligler" });
      META.leagues.filter((l) => l.tier === tier).forEach((l) =>
        g.append(h("option", { value: l.code, text: `${l.country} · ${l.name}${l.players ? "" : " (veri yok)"}` })));
      sel.append(g);
    }
  };
  leagueOpts($("league-add"), "+ Lig ekle");
  leagueOpts($("l-league"), "Tüm ligler");
  for (const sel of [$("season"), $("l-season")]) {
    sel.replaceChildren(...META.seasons.map((x) => h("option", { value: x.year, text: x.label })));
  }
  for (const sel of [$("position"), $("l-position")]) {
    sel.replaceChildren(h("option", { value: "", text: "Tüm mevkiler" }), ...META.positions.map((p) => h("option", { value: p.value, text: p.label })));
  }
  const labelGroups = [...new Set(META.labels.map((x) => x.group))];
  for (const sel of [$("label"), $("l-label")]) {
    sel.replaceChildren(h("option", { value: "", text: "Tüm etiketler" }), ...labelGroups.map((g) => h("optgroup", { label: g },
      META.labels.filter((x) => x.group === g).map((x) => h("option", { value: x.key, text: x.name })))));
  }
  if (!labelName(S.label)) S.label = "";
  if (!labelName(S.list.label)) S.list.label = "";
  $("pool-group").replaceChildren(...META.groups.map((g) => h("option", { value: g.key, text: g.name })));
  META.groups.forEach((g) => $("quick-groups").append(h("button", { class: "linkbtn", text: g.name, onclick: () => { S.leagues = [...g.leagues]; renderPanel(); } })));

  wire();
  syncCompare();
  renderPanel();
  setTab(S.tab);
}

// ------------------------------------------------------------------ tema
// Her tema 60-30-10: zemin, yazı/kart tonu, vurgu. Seçim bu bilgisayarda hatırlanır.
const THEME_GROUPS = [
  ["Siyah zemin, parlak vurgu", [
    ["dark", "Primary Arch", "#0B0B0B", "#F2F2F4", "#FFB11B"],
    ["altin", "Şampiyon altını", "#0D0C0A", "#F7F3EA", "#FFC21A"],
    ["volt", "Volt turuncu", "#0B0B0C", "#F5F5F0", "#FF5F1F"],
    ["nova", "Nova", "#0B0B0C", "#FFFFFF", "#C8F53B"],
    ["buz", "Buz camgöbeği", "#08090B", "#EEF6F7", "#22E1E1"],
    ["elektrik", "Elektrik mavisi", "#0A0B0F", "#F2F4F8", "#3D7BFF"]]],
  ["Koyu renkli zemin", [
    ["kekova", "Kekova", "#16233F", "#F3ECDF", "#FF6F61"],
    ["arduvaz", "Arduvaz", "#1B2430", "#E8EEF3", "#FF7A1A"],
    ["petrol", "Petrol", "#0F3B3A", "#F0E6D6", "#FFB000"],
    ["fidan", "Fidan", "#1E3A2B", "#E6DAC3", "#7B3FF2"],
    ["murdum", "Mürdüm", "#2A1A3A", "#E7E1EE", "#D4F53C"]]],
  ["Açık zemin", [
    ["light-kagit", "Kağıt", "#E4DCCB", "#29241B", "#A35F00"]]],
];
const THEMES = THEME_GROUPS.flatMap(([, list]) => list);
const swatch = (t) => h("span", { class: "sw" }, t.slice(2).map((c) => h("i", { style: `background:${c}` })));
function applyTheme(key) {
  const t = THEMES.find((x) => x[0] === key) || THEMES[0];
  document.documentElement.dataset.theme = t[0];
  localStorage.setItem("fn.theme", t[0]);
  $("theme-btn").replaceChildren(swatch(t), h("span", { text: t[1] }), h("span", { class: "muted", text: "▾" }));
  $("theme-btn").title = "Tema: " + t[1];
  $("theme-pick").querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.key === t[0])));
}
function toggleThemes(open) {
  $("theme-pick").hidden = !open;
  $("theme-btn").setAttribute("aria-expanded", String(open));
}
$("theme-pick").replaceChildren(...THEME_GROUPS.map(([title, list]) => h("div", {},
  h("h4", { text: title }),
  h("div", { class: "theme-grid" }, list.map((t) => h("button", {
    type: "button", role: "radio", "data-key": t[0], onclick: () => applyTheme(t[0]) }, swatch(t), t[1]))))));
$("theme-btn").onclick = () => toggleThemes($("theme-pick").hidden);
applyTheme(localStorage.getItem("fn.theme"));

function wire() {
  $("nav-home").onclick = (e) => { e.preventDefault(); setTab("home"); };
  $("brand").onclick = (e) => { e.preventDefault(); setTab("home"); };
  $("nav-players").onclick = (e) => { e.preventDefault(); if (!["list", "filter", "similar"].includes(S.tab)) setTab("list"); };
  $("nav-tactics").onclick = (e) => { e.preventDefault(); setTab("tactics"); };
  $("nav-watch").onclick = (e) => { e.preventDefault(); setTab("watch"); };
  $("nav-compare").onclick = (e) => { e.preventDefault(); setTab("compare"); };
  $("nav-history").onclick = (e) => { e.preventDefault(); setTab("history"); };
  // Yan menüde Oyuncular'ın alt menüsü: doğrudan sekmeye gider
  for (const tab of ["list", "filter", "similar"]) $("nav-sub-" + tab).onclick = (e) => { e.preventDefault(); setTab(tab); };
  for (const tab of ["squad", "games", "about", "settings"]) $("nav-" + tab).onclick = (e) => { e.preventDefault(); setTab(tab); };
  $("tab-similar").onclick = () => setTab("similar");
  $("go-list").onclick = () => setTab("list");
  $("go-filter").onclick = () => setTab("filter");
  attachSuggest($("home-q"));
  attachSuggest($("name"));
  $("home-q").onkeydown = (e) => {
    if (e.key !== "Enter" || e.defaultPrevented) return;
    S.name = $("home-q").value.trim(); $("name").value = S.name; S.list.page = 1; setTab("list");
  };
  $("tab-list").onclick = () => setTab("list");
  $("tab-filter").onclick = () => setTab("filter");
  let t;
  $("name").value = S.name;
  $("name").oninput = () => { clearTimeout(t); t = setTimeout(() => {
    S.name = $("name").value; S.page = 1; S.list.page = 1;
    if (S.tab === "home") setTab("list"); else refresh();
  }, 300); };

  $("league-add").onchange = (e) => { const c = e.target.value; if (c && !S.leagues.includes(c)) S.leagues.push(c); e.target.value = ""; renderPanel(); };
  $("season").onchange = (e) => { S.season = +e.target.value; $("l-season").value = S.season; markDirty(); };
  $("position").onchange = (e) => { S.positions = e.target.value ? [e.target.value] : []; markDirty(); };
  $("label").onchange = (e) => { S.label = e.target.value; markDirty(); };
  // Kıyas seçimi: iki yerde (liste ve filtre) aynı ayar; biri her zaman seçili
  document.querySelectorAll('input[name="compare"], input[name="l-compare"]').forEach((r) => (r.onchange = () => {
    S.compare = r.value; syncCompare(); S.page = 1; S.list.page = 1;
    save(); markDirty();
  }));
  const numIn = (id, key) => ($(id).oninput = (e) => { S[key] = e.target.value === "" ? null : +e.target.value; markDirty(); });
  numIn("age-min", "age_min"); numIn("age-max", "age_max"); numIn("min-minutes", "min_minutes");
  $("include-low").onchange = (e) => { S.include_low = e.target.checked; markDirty(); };
  document.querySelectorAll('input[name="pool"]').forEach((r) => (r.onchange = () => { S.pool = r.value; markDirty(); }));
  $("pool-group").onchange = (e) => { S.pool_group = e.target.value; S.pool = "group"; renderPanel(); };

  $("add-stat").onclick = () => togglePicker($("picker"), $("picker-q"), $("picker-list"), (k) => {
    S.filters.push({ stat: k, kind: STAT[k].kinds.includes("p90") ? "p90" : "value", min: null, max: null });
    renderPanel();
  });
  $("columns-btn").onclick = () => { toggleGroupSort(false); toggleColumns(!!$("colpicker").hidden); };
  $("groupsort-btn").onclick = () => { toggleColumns(false); toggleGroupSort(!!$("groupsort").hidden); };
  $("gs-close").onclick = () => toggleGroupSort(false);
  $("col-close").onclick = () => toggleColumns(false);
  $("col-q").oninput = drawColumns;
  $("col-reset").onclick = () => { S.columns = [...META.default_columns]; drawColumns(); refresh(); };
  $("run").onclick = () => { S.page = 1; save(); refresh(); };
  $("save").onclick = saveSearch;
  $("csv").onclick = downloadCsv;

  // Tüm oyuncular sekmesi: seçimler "Uygula"ya basınca listeye işlenir
  $("l-league").onchange = (e) => { S.list.league = e.target.value; S.list.page = 1; markDirty(); };
  $("l-label").onchange = (e) => { S.list.label = e.target.value; S.list.page = 1; markDirty(); };
  $("l-position").onchange = (e) => { S.list.position = e.target.value; S.list.page = 1; markDirty(); };
  $("l-season").onchange = (e) => { S.season = +e.target.value; $("season").value = S.season; S.list.page = 1; markDirty(); };
  $("l-apply").onclick = () => refresh();
  $("p-close").onclick = () => $("profile").close();
}

// Uygulanmamış değişiklik varsa Uygula / Oyuncuları bul düğmesi vurgulanır
function markDirty() {
  save();
  $("l-apply").classList.add("dirty"); $("run").classList.add("dirty");
}

function syncCompare() {
  if (S.compare !== "all" && S.compare !== "position") S.compare = "position";
  document.querySelectorAll('input[name="compare"], input[name="l-compare"]').forEach((r) => (r.checked = r.value === S.compare));
}

// Açık seçim panelleri: dışına tıklayınca kapanır (Kapat'a basmak gerekmez)
document.addEventListener("click", (e) => {
  const panels = [
    ["colpicker", "columns-btn", () => toggleColumns(false)],
    ["groupsort", "groupsort-btn", () => toggleGroupSort(false)],
    ["picker", "add-stat", () => ($("picker").hidden = true)],
    ["theme-pick", "theme-btn", () => toggleThemes(false)],
  ];
  for (const [box, btn, close] of panels) {
    if ($(box).hidden) continue;
    if ($(box).contains(e.target) || $(btn).contains(e.target)) continue;
    if (!document.contains(e.target)) continue;   // tıklanan öğe o anda yeniden çizildiyse
    close();
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("colpicker").hidden) toggleColumns(false);
  if (!$("groupsort").hidden) toggleGroupSort(false);
  $("picker").hidden = true;
  toggleThemes(false);
});

// Yan menüden açılan ve Oyuncular ekranının dışında kalan sayfalar
const PAGES = ["tactics", "watch", "similar", "compare", "history", "squad", "games", "about", "settings"];
function setTab(tab) {
  S.tab = tab;
  const home = tab === "home", tac = tab === "tactics", watch = tab === "watch", sim = tab === "similar";
  const cmp = tab === "compare", hist = tab === "history", side = ["squad", "games", "about", "settings"].includes(tab);
  const players = !home && !tac && !watch && !cmp && !hist && !side;   // Oyuncular: liste, filtre, benzer oyuncu
  const nav = (id, on) => { $(id).classList.toggle("active", on); $(id).toggleAttribute("aria-current", on); };
  nav("nav-home", home); nav("nav-players", players); nav("nav-tactics", tac); nav("nav-watch", watch); nav("nav-compare", cmp);
  nav("nav-history", hist);
  for (const t of ["list", "filter", "similar"]) nav("nav-sub-" + t, tab === t);
  for (const p of ["squad", "games", "about", "settings"]) nav("nav-" + p, tab === p);
  for (const id of PAGES) $(id).hidden = id !== tab;
  $("home").hidden = !home; $("subnav").hidden = !players; $("layout").hidden = !players || sim;
  window.FNSide?.onTab(tab);   // yan menü kapanır, üstteki konum yazısı güncellenir (sidenav.js)
  if (side) {
    $("notready").hidden = true;
    save();
    window.FNSide?.show(tab);
    return;
  }
  if (tac) {
    // Taktik tahtası ayrı dosyada (taktik.js); diğer ekranlar gizlenir
    $("notready").hidden = true;
    save();
    if (window.FNTactics) window.FNTactics.show();
    return;
  }
  if (home) { save(); renderHome(); return; }
  if (watch) { save(); window.FNScout?.showWatch(); return; }
  if (cmp) { save(); window.FNCompare?.show(); return; }
  if (hist) { save(); window.FNAuth?.showHistory(); return; }   // arama geçmişi: account.js   // karşılaştırma ekranı: compare.js
  // İzleme listesi ve benzer oyuncu ekranları ayrı dosyada (scout.js)
  for (const [id, on] of [["tab-list", tab === "list"], ["tab-filter", tab === "filter"], ["tab-similar", sim]]) {
    $(id).classList.toggle("on", on); $(id).setAttribute("aria-selected", String(on));
  }
  if (sim) { save(); window.FNScout?.showSimilar(); return; }
  const f = tab === "filter";
  $("panel").hidden = !f;
  $("list-tools").hidden = f;
  $("l-league").value = S.list.league; $("l-position").value = S.list.position; $("l-label").value = S.list.label || ""; $("l-season").value = S.season ?? "";
  refresh();
}

// ------------------------------------------------------------------ stat seçici
function togglePicker(box, q, list, onPick) {
  if (!box.hidden) { box.hidden = true; return; }
  box.hidden = false;
  const draw = () => {
    const term = q.value.trim().toLocaleLowerCase("tr");
    list.replaceChildren();
    for (const cat of META.categories) {
      const items = META.stats.filter((s) => s.category === cat && s.name.toLocaleLowerCase("tr").includes(term));
      if (!items.length) continue;
      list.append(h("h3", { text: cat }));
      items.forEach((s) => list.append(h("button", {
        title: [s.note, s.formula ? "Formül: " + s.formula : "", "Kaynak: " + s.source].filter(Boolean).join("\n"),
        onclick: () => { box.hidden = true; q.value = ""; onPick(s.key); },
      }, h("span", { text: s.name }), s.has_data ? null : h("span", { class: "tag", text: "veri yok" }))));
    }
    if (!list.childElementCount) list.append(h("p", { class: "hint", text: "Eşleşen stat yok." }));
  };
  q.oninput = draw;
  draw();
  q.focus();
}

// ------------------------------------------------------------------ sütunlar
const labelName = (k) => META.labels.find((x) => x.key === k)?.name;
const fieldOf = (k) => STAT[k] || INFO[k];
const groupIdx = (k) => META.column_groups.indexOf(fieldOf(k).group);
function orderedColumns() {
  const keys = new Set(S.columns);
  if (S.tab === "filter") S.filters.forEach((f) => keys.add(f.stat));
  S.combo.forEach((k) => keys.add(k));
  return [...keys].filter(fieldOf).sort((a, b) => groupIdx(a) - groupIdx(b) || fieldOf(a).order - fieldOf(b).order);
}
function toggleColumns(open) {
  $("colpicker").hidden = !open;
  $("columns-btn").setAttribute("aria-expanded", String(open));
  if (open) { drawColumns(); $("col-q").focus(); }
}
function drawColumns() {
  const term = $("col-q").value.trim().toLocaleLowerCase("tr");
  const box = $("col-groups");
  box.replaceChildren();
  for (const g of META.column_groups) {
    const fields = [...META.info.map((f) => INFO[f.key]), ...META.stats].filter((f) => f.group === g && f.name.toLocaleLowerCase("tr").includes(term));
    if (!fields.length) continue;
    const on = fields.filter((f) => S.columns.includes(f.key)).length;
    box.append(h("fieldset", { class: "colgroup" },
      h("legend", {}, g, h("span", { class: "muted small", text: ` ${on}/${fields.length}` })),
      fields.map((f) => h("label", { class: "colitem", title: [f.note, f.formula ? "Formül: " + f.formula : "", f.source ? "Kaynak: " + f.source : ""].filter(Boolean).join("\n") || null },
        h("input", { type: "checkbox", checked: S.columns.includes(f.key), onchange: (e) => {
          S.columns = e.target.checked ? [...S.columns, f.key] : S.columns.filter((k) => k !== f.key);
          drawColumns(); refresh();
        } }),
        h("span", { text: f.name }), f.has_data ? null : h("span", { class: "tag", text: "veri yok" })))));
  }
  if (!box.childElementCount) box.append(h("p", { class: "hint", text: "Eşleşen stat yok." }));
}

// ------------------------------------------------------------------ filtre paneli
function renderPanel() {
  const chips = $("league-chips");
  chips.replaceChildren(...S.leagues.map((c) => {
    const l = META.leagues.find((x) => x.code === c);
    return h("button", { class: "chip", title: "Kaldır", onclick: () => { S.leagues = S.leagues.filter((x) => x !== c); renderPanel(); } },
      `${l.country} · ${l.name} ✕`);
  }));
  if (!S.leagues.length) chips.append(h("span", { class: "hint", text: "Tüm ligler" }));
  $("season").value = S.season ?? "";
  $("position").value = S.positions[0] || "";
  $("label").value = S.label || "";
  $("age-min").value = S.age_min ?? ""; $("age-max").value = S.age_max ?? ""; $("min-minutes").value = S.min_minutes ?? "";
  $("include-low").checked = S.include_low;
  document.querySelectorAll('input[name="pool"]').forEach((r) => (r.checked = r.value === S.pool));
  $("pool-group").value = S.pool_group;

  const box = $("filters");
  box.replaceChildren();
  S.filters.forEach((f, i) => box.append(filterCard(f, i)));
  $("filter-n").textContent = S.filters.length ? `${S.filters.length} filtre` : "";
  const active = S.filters.filter((f) => f.min !== null || f.max !== null).length;
  $("filter-count").hidden = !active; $("filter-count").textContent = active;
  renderSaved();
  markDirty();
}

function filterCard(f, i) {
  const st = STAT[f.stat];
  const card = h("div", { class: "fcard" + (st.has_data ? "" : " nodata") });
  card.append(h("div", { class: "row-between" },
    h("strong", { text: st.name, title: [st.note, st.formula ? "Formül: " + st.formula : ""].filter(Boolean).join("\n") || null }),
    h("button", { class: "x", "aria-label": "Filtreyi kaldır", onclick: () => { S.filters.splice(i, 1); renderPanel(); } }, "✕")));
  if (!st.has_data) {
    card.append(h("span", { class: "nodata-msg", text: `Bu stat için henüz veri yok (${st.source}). Filtre şu an kimseyi elemez; sütunda hücreler boş görünür.` }));
    return card;
  }
  card.append(h("div", { class: "seg" }, st.kinds.map((k) => h("button", {
    class: k === f.kind ? "on" : "", "aria-pressed": String(k === f.kind),
    onclick: () => { f.kind = k; f.min = null; f.max = null; renderPanel(); },
  }, META.kinds[k]))));
  const inp = (key, label, ph) => h("input", {
    type: "number", step: "any", value: f[key] ?? "", placeholder: ph || "—", "aria-label": label,
    oninput: (e) => { f[key] = e.target.value === "" ? null : +e.target.value; markDirty(); updateCount(); },
  });
  if (f.kind === "top") {
    card.append(h("div", { class: "minmax" }, "En iyi %", inp("max", "En iyi yüzde", "10"), "içinde"));
  } else if (f.kind === "rank") {
    card.append(h("div", { class: "minmax" }, "Havuzda ilk", inp("max", "En kötü sıra", "20"), "sırada"));
  } else {
    const unit = f.kind === "p90" ? " (90 dk başına)" : st.unit === "pct" ? " (%)" : "";
    card.append(h("div", { class: "minmax" }, "en az", inp("min", "En az"), "en çok", inp("max", "En çok"), h("span", { class: "hint", text: unit })));
  }
  return card;
}

function updateCount() {
  const active = S.filters.filter((f) => f.min !== null || f.max !== null).length;
  $("filter-count").hidden = !active; $("filter-count").textContent = active;
}

// ------------------------------------------------------------------ kayıtlı aramalar
// Girişliyken hesapta (sunucuda) tutulur; girişsizken bu tarayıcıda. Girişte tarayıcıdakiler hesaba taşınır (account.js).
function savedList() {
  const srv = window.FNAuth?.saved();
  if (srv) return srv;
  try { return JSON.parse(localStorage.getItem(SAVED) || "[]"); } catch { return []; }
}
async function saveSearch() {
  const name = prompt("Bu aramaya bir ad ver:", "Yeni arama");
  if (!name) return;
  const keep = { ...S }; delete keep.tab; delete keep.list; delete keep.watchTag; delete keep.watchList;
  const state = JSON.parse(JSON.stringify(keep));
  if (window.FNAuth?.user) {
    try { await window.FNAuth.saveSearch(name, state); } catch (e) { alert(e.message); return; }
  } else {
    const all = savedList().filter((x) => x.name !== name);
    all.unshift({ name, state });
    localStorage.setItem(SAVED, JSON.stringify(all));
  }
  renderSaved();
}
async function deleteSaved(x, i) {
  if (x.id !== undefined && window.FNAuth?.user) await window.FNAuth.deleteSaved(x.id);
  else { const all = savedList(); all.splice(i, 1); localStorage.setItem(SAVED, JSON.stringify(all)); }
  renderSaved();
}
function renderSaved() {
  const all = savedList();
  $("saved").replaceChildren(...(all.length ? [h("span", { class: "lbl", text: "Kayıtlı aramalar" })] : []),
    ...all.map((x, i) => h("div", { class: "item" },
      h("button", { class: "linkbtn", text: x.name, onclick: () => openSaved(x) }),
      h("button", { class: "x", "aria-label": `${x.name} aramasını sil`, onclick: () => deleteSaved(x, i) }, "✕"))));
}

function openSaved(x) {
  Object.assign(S, x.state); S.page = 1; syncCompare(); renderPanel(); setTab("filter");
}

// ------------------------------------------------------------------ yazarken öneri
// Ad yazılırken kutunun altında eşleşen oyuncular çıkar; tıklayınca (ya da ok + Enter) profil açılır.
function attachSuggest(input, onPick) {
  const box = h("div", { class: "suggest", role: "listbox", hidden: true });
  input.parentElement.classList.add("has-suggest");
  input.parentElement.append(box);
  input.setAttribute("autocomplete", "off");
  let items = [], active = -1, t, my = 0;
  const close = () => { box.hidden = true; active = -1; };
  const mark = () => [...box.children].forEach((el, i) => el.classList.toggle("on", i === active));
  const pick = (r) => { close(); (onPick || ((x) => openProfile(x.row_id)))(r); };
  input.addEventListener("input", () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const q = input.value.trim(), n = ++my;
      if (q.length < 2) { close(); return; }
      const resp = await fetch("/api/suggest?q=" + encodeURIComponent(q));
      if (n !== my) return;
      if (!resp.ok) {   // sunucu eski kodla çalışıyorsa öneri adresi yok
        items = []; box.replaceChildren(h("div", { class: "sg none", text: "Site eski sürümle çalışıyor: site.bat penceresini kapatıp yeniden aç." }));
        box.hidden = false; return;
      }
      items = await resp.json(); active = -1;
      const firstSimilar = items.findIndex((r) => r.similar);
      box.replaceChildren(...(items.length ? items.map((r, i) => h("button", { class: "sg" + (i === firstSimilar ? " first-similar" : ""), type: "button", role: "option",
        "data-similar-label": i === firstSimilar ? (i === 0 ? "Bunu mu demek istedin?" : "Benzer adlar") : null,
        onmousedown: (e) => e.preventDefault(), onclick: () => pick(r) },
        h("strong", { text: r.player_name }),
        h("span", { text: [r.age ? `${r.age} yaş` : null, r.position, r.team_name, r.league_name, r.season_label].filter(Boolean).join(" · ") })))
        : [h("div", { class: "sg none", text: "Bu adla oyuncu bulunamadı" })]));
      box.hidden = false;
    }, 150);
  });
  input.addEventListener("keydown", (e) => {
    if (box.hidden || !items.length) { if (e.key === "Escape") close(); return; }
    if (e.key === "ArrowDown") { active = (active + 1) % items.length; mark(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { active = (active - 1 + items.length) % items.length; mark(); e.preventDefault(); }
    else if (e.key === "Enter") { if (active >= 0) { e.preventDefault(); pick(items[active]); } else close(); }
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
}

// ------------------------------------------------------------------ ana sayfa
async function renderHome() {
  const all = savedList();
  $("home-saved").replaceChildren(...(all.length
    ? all.map((x) => h("button", { class: "linkbtn", text: x.name, onclick: () => openSaved(x) }))
    : [h("span", { class: "hint", text: "Henüz yok. Filtrele sekmesinde \"Aramayı kaydet\" ile ekleyebilirsin." })]));
  const d = await (await fetch("/api/home")).json();
  if (!d.ready) { $("home-status").textContent = "Henüz veri yok. Günlük görev ilk turu bitirince burada görünür."; return; }
  $("home-status").textContent = [`${d.leagues} lig`, `${new Intl.NumberFormat("tr-TR").format(d.players)} oyuncu`,
    d.season_label ? `son sezon ${d.season_label}` : null, d.last_update ? `son güncelleme ${d.last_update.replace("T", " ")}` : null]
    .filter(Boolean).join(" · ");
  $("home-lists").replaceChildren(...d.lists.map((l) => h("section", { class: "card listcard" },
    h("h2", { text: l.title }),
    h("p", { class: "hint", text: `${d.season_label ?? ""} · en az 900 dk · overall puana göre · tüm ligler` }),
    l.rows.length ? h("ol", { class: "toplist" }, l.rows.map((r) => h("li", {}, h("div", { class: "row" },
      h("button", { class: "linkbtn name", text: r.player_name, onclick: () => openProfile(r.row_id) }),
      h("span", { class: "muted sub", text: [r.age ? `${r.age} yaş` : null, r.position, r.team_name, r.league_name].filter(Boolean).join(" · ") }),
      h("strong", { class: "num", text: r.overall === null ? "—" : String(Math.round(r.overall)) })))))
      : h("p", { class: "muted", text: "Bu yaş grubunda en az 900 dakika oynamış oyuncu henüz yok. Veri çekildikçe dolacak." }))),
    quizCard());
}

// ------------------------------------------------------------------ günün sorusu
function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function quizCard() {
  const card = h("section", { class: "card quiz" }, h("h2", { text: "Günün sorusu" }), h("p", { class: "muted", text: "Yükleniyor..." }));
  const day = today();
  fetch("/api/quiz?day=" + day).then((r) => r.json()).then((q) => {
    const key = "fn.quiz." + q.day;
    const body = [h("p", { class: "hint", text: "Her gün yeni bir futbol tarihi sorusu. Tahminini seç." }),
      h("p", { class: "quiz-q", text: q.q })];
    const opts = h("div", { class: "quiz-opts" });
    const result = h("div", { class: "quiz-result", hidden: true });
    const show = (pick) => {
      [...opts.children].forEach((b, i) => {
        b.disabled = true;
        b.classList.toggle("right", i === q.answer);
        b.classList.toggle("wrong", i === pick && pick !== q.answer);
      });
      const ok = pick === q.answer;
      result.className = "quiz-result " + (ok ? "ok" : "no");
      result.replaceChildren(h("strong", { text: ok ? "Doğru!" : `Yanlış. Doğru cevap: ${q.options[q.answer]}.` }), h("p", { text: q.why }));
      result.hidden = false;
    };
    q.options.forEach((o, i) => opts.append(h("button", { class: "quiz-opt", type: "button", text: `${"ABC"[i]}) ${o}`,
      onclick: () => { localStorage.setItem(key, String(i)); show(i); } })));
    card.replaceChildren(card.firstChild, ...body, opts, result);
    const saved = localStorage.getItem(key);
    if (saved !== null) show(+saved);
  }).catch(() => card.lastChild.textContent = "Soru yüklenemedi.");
  return card;
}

// ------------------------------------------------------------------ arama
function buildQuery() {
  if (S.tab === "list") {
    return {
      season: S.season, leagues: S.list.league ? [S.list.league] : [], positions: S.list.position ? [S.list.position] : [],
      label: S.list.label || "", name: S.name, columns: orderedColumns().filter((k) => STAT[k]), combo: S.combo,
      compare: S.compare,
      sort: S.list.sort, desc: S.list.desc, page: S.list.page, page_size: 50,
    };
  }
  const group = META.groups.find((g) => g.key === S.pool_group);
  return {
    season: S.season, leagues: S.leagues, positions: S.positions, label: S.label || "",
    age_min: S.age_min, age_max: S.age_max, min_minutes: S.min_minutes, include_low: S.include_low, name: S.name,
    pool: S.pool, pool_leagues: S.pool === "group" && group ? group.leagues : [], compare: S.compare,
    filters: S.filters, columns: orderedColumns().filter((k) => STAT[k]), combo: S.combo,
    sort: S.sort || defaultSort(), desc: S.sort ? S.desc : defaultDesc(), page: S.page, page_size: 50,
  };
}
function defaultSort() {
  const f = S.filters.find((x) => STAT[x.stat].has_data && STAT[x.stat].ranked);
  return f ? `${f.stat}:top` : "minutes";
}
function defaultDesc() { return !S.sort && defaultSort().endsWith(":top") ? false : true; }

let reqId = 0;
async function refresh() {
  save();
  $("l-apply").classList.remove("dirty"); $("run").classList.remove("dirty");
  if (!META || !META.ready) return;
  const my = ++reqId;
  const q = buildQuery();
  const res = await (await fetch("/api/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(q) })).json();
  if (my !== reqId) return;
  renderResults(res, q);
  window.FNAuth?.recordSearch(q, res);   // girişliyse arama geçmişine (account.js)
}

function summaryText(q, res) {
  const parts = [];
  const season = META.seasons.find((x) => x.year === q.season);
  if (season) parts.push(season.label);
  parts.push(q.leagues.length ? q.leagues.map((c) => META.leagues.find((l) => l.code === c).name).join(", ") : "Tüm ligler");
  parts.push(q.positions.length ? q.positions.map((v) => META.positions.find((p) => p.value === v)?.label || v).join(", ") : "Tüm mevkiler");
  if (q.label) parts.push(`etiket: ${labelName(q.label) || q.label}`);
  if (q.age_min != null || q.age_max != null) parts.push(`${q.age_min ?? "?"}-${q.age_max ?? "?"} yaş`);
  const byPos = res.pool_by_position !== false;
  const pos = byPos ? "mevkisinde sıra dışı (aynı mevkiyle kıyas)" : "mutlak en iyi (herkesle kıyas)";
  if (S.tab === "filter") {
    const poolName = q.pool === "own" ? "oyuncunun kendi ligi" : q.pool === "selected" ? "seçili liglerin ortak havuzu" : (META.groups.find((g) => g.key === S.pool_group)?.name || "") + " havuzu";
    parts.push(`yüzdelik: ${poolName}, ${pos}` + (res.pool_size && q.pool !== "own" ? ` (en büyük havuz ${res.pool_size} oyuncu)` : ""));
  } else {
    parts.push(`yüzdelik: kendi ligi, ${pos}`);
  }
  return parts.join(" · ");
}

let LAST = null;
function renderResults(res, q) {
  LAST = { res, q };
  const isList = S.tab === "list";
  $("title").textContent = isList ? "Oyuncular" : `${nf(res.total)} oyuncu bulundu`;
  $("summary").textContent = (isList ? `${nf(res.total)} oyuncu · ` : "") + summaryText(q, res);
  $("warnings").replaceChildren(...res.warnings.map((w) => h("div", { class: "warn", text: w })),
    ...(res.similar_names ? [h("div", { class: "warn", text: `"${q.name}" adıyla tam eşleşen oyuncu yok; benzer adlar gösteriliyor.` })] : []));
  renderComboBar();

  const sortKey = q.sort, desc = q.desc;
  const setSort = (key, defDesc) => {
    const tgt = isList ? S.list : S;
    tgt.desc = sortKey === key ? !desc : defDesc;
    tgt.sort = key;
    tgt.page = 1;
    refresh();
  };
  const arrow = (key) => (sortKey === key ? (desc ? " ↓" : " ↑") : "");
  const removeCol = (k) => h("button", { class: "x", "aria-label": `${fieldOf(k).name} sütununu kaldır`, title: "Sütunu kaldır",
    onclick: (e) => { e.stopPropagation(); S.columns = S.columns.filter((x) => x !== k); S.combo = S.combo.filter((x) => x !== k); if (!$("colpicker").hidden) drawColumns(); refresh(); } }, "✕");
  const th = (label, key, defDesc, cls, extra) => h("th", { scope: "col", class: cls || "", "aria-sort": sortKey === key ? (desc ? "descending" : "ascending") : null },
    h("span", { class: "thin" }, h("button", { onclick: () => setSort(key, defDesc), title: "Sırala" }, label + arrow(key)), extra || null));

  const filterStats = new Set(isList ? [] : S.filters.map((f) => f.stat));
  const cols = orderedColumns();
  const statCol = Object.fromEntries(res.columns.map((c) => [c.key, c]));
  // 1. satır: grup başlıkları (aynı gruptaki sütunlar yan yana)
  const bands = [];
  for (const k of cols) {
    const g = fieldOf(k).group;
    if (bands.length && bands[bands.length - 1].g === g) bands[bands.length - 1].n++;
    else bands.push({ g, n: 1 });
  }
  const hasCombo = S.combo.length > 0;
  const groupRow = h("tr", { class: "groups" }, h("th", { class: "sticky", scope: "col" }, ""),
    hasCombo ? h("th", { scope: "col", class: "gband gc combo-col" }, "Birleşik") : null,
    h("th", { scope: "col", class: "gband gov" }, "Puan"),
    bands.map((b, i) => h("th", { colspan: b.n, scope: "colgroup", class: "gband g" + (META.column_groups.indexOf(b.g) % 6) }, b.g)));
  const head = h("tr", {},
    th("Oyuncu", "player_name", false, "sticky"),
    hasCombo ? th("Birleşik puan", "combo", true, "num combo-col") : null,
    th("Overall", "overall", true, "num ov-col"),
    cols.map((k) => {
      if (INFO[k]) return th(INFO[k].name, k, false, "", removeCol(k));
      const st = STAT[k], c = statCol[k] || { kind: st.per90 ? "p90" : "value" };
      const kindForSort = "value";   // başlık: sezon değerine göre sıralar
      const defDesc = kindForSort === "top" ? false : st.higher_is_better;
      const label = st.name;
      return th(label, `${k}:${kindForSort}`, defDesc, "num" + (S.combo.includes(k) ? " in-combo" : ""),
        [filterStats.has(k) ? h("span", { class: "fmark", title: "Filtrede kullanılıyor" }, "filtre") : removeCol(k)]);
    }));
  $("table").tHead.replaceChildren(groupRow, head);

  const body = $("table").tBodies[0];
  body.replaceChildren(...res.rows.map((r) => h("tr", { tabindex: "0", onclick: () => openProfile(r.row_id), onkeydown: (e) => { if (e.key === "Enter") openProfile(r.row_id); } },
    h("td", { class: "player sticky" }, h("div", { class: "pname" }, r.player_name, window.FNScout?.isWatched(r.player_id) ? h("span", { class: "wstar", title: "İzleme listende", text: " ★" }) : null), h("div", { class: "psub", text: `${r.team_name} · ${r.league_name}` }),
      r.minutes_band ? h("span", { class: "band", title: "900 dakikanın altında: yüzdeliği dikkatle oku", text: `${r.minutes_band} dk` }) : null,
      r.data_note ? h("div", { class: "note", text: r.data_note }) : null),
    hasCombo ? comboCell(r.combo) : null,
    ovCell(r),
    cols.map((k) => (INFO[k] ? infoCell(r, k) : cell(r.cells[k], statCol[k], r.row_id))))));
  if (!res.rows.length) body.append(h("tr", {}, h("td", { colspan: 2 + (hasCombo ? 1 : 0) + cols.length, class: "empty", text: "Bu filtrelere uyan oyuncu yok. Sınırları biraz gevşetmeyi dene." })));

  const page = res.page || 1, pages = Math.max(1, Math.ceil(res.total / (res.page_size || 50)));
  const go = (p) => { if (isList) S.list.page = p; else S.page = p; refresh(); };
  $("pager").replaceChildren(
    h("button", { class: "ghost", disabled: page <= 1, onclick: () => go(page - 1) }, "‹ Önceki"),
    h("span", { text: `Sayfa ${page} / ${pages}` }),
    h("button", { class: "ghost", disabled: page >= pages, onclick: () => go(page + 1) }, "Sonraki ›"));
}

// Havuzun büyük kısmı aynı değerdeyse (çoğu zaman 0) yüzdelik pek bir şey söylemez: uyar.
function tieWarning(c) {
  if (c.tie === null || c.tie === undefined || c.tie < META.tie_warn_pct) return null;
  const text = c.value === 0 ? `⚠ çoğunluk 0 değerinde (havuzda %${c.tie})` : `⚠ çoğunluk aynı değerde (havuzda %${c.tie})`;
  return h("div", { class: "tiewarn", title: "Havuzdaki oyuncuların büyük kısmı bu değerde. Eşit olanlar aynı sırayı (eşitliğin ortası) paylaşır; bu statta yüzdelik ayırt edici değil.", text });
}

// ------------------------------------------------------------------ birleşik sıralama
// Birimleri farklı statları (gol sayısı, yüzdeler) birlikte sıralamak için her stat önce havuzdaki
// yerine ("en iyi %X") çevrilir, ortalaması alınır: puan = 100 − ortalama(en iyi %).
function toggleCombo(k) {
  if (S.combo.includes(k)) S.combo = S.combo.filter((x) => x !== k);
  else S.combo = [...S.combo, k];
  const tgt = S.tab === "list" ? S.list : S;
  if (S.combo.length) { tgt.sort = "combo"; tgt.desc = true; } else if (tgt.sort === "combo") { tgt.sort = S.tab === "list" ? "minutes" : null; tgt.desc = true; }
  tgt.page = 1;
  refresh();
}
function clearCombo() {
  S.combo = [];
  const tgt = S.tab === "list" ? S.list : S;
  if (tgt.sort === "combo") { tgt.sort = S.tab === "list" ? "minutes" : null; tgt.desc = true; }
  refresh();
}
function toggleGroupSort(open) {
  $("groupsort").hidden = !open;
  $("groupsort-btn").setAttribute("aria-expanded", String(open));
  if (open) drawGroupSort();
}
// Tablodaki (sıralanabilen) statlar, aynı "Stat ekle" gruplarıyla: işaretlenenler birlikte sıralanır.
function drawGroupSort() {
  const box = $("gs-groups");
  box.replaceChildren();
  const cols = orderedColumns().filter((k) => STAT[k] && STAT[k].ranked);
  for (const g of META.column_groups) {
    const fields = cols.filter((k) => STAT[k].group === g);
    if (!fields.length) continue;
    box.append(h("fieldset", { class: "colgroup" }, h("legend", { text: g }),
      fields.map((k) => h("label", { class: "colitem" },
        h("input", { type: "checkbox", checked: S.combo.includes(k), onchange: () => { toggleCombo(k); drawGroupSort(); } }),
        h("span", { text: STAT[k].name })))));
  }
  if (!box.childElementCount) box.append(h("p", { class: "hint", text: "Tabloda sıralanabilen stat yok. Önce \"+ Stat ekle\" ile stat ekle." }));
}
function renderComboBar() {
  const bar = $("combo-bar");
  if (!S.combo.length) { bar.hidden = true; return; }
  bar.hidden = false;
  bar.replaceChildren(
    h("div", { class: "combo-head" },
      h("strong", { text: "Birleşik sıralama: " }),
      S.combo.map((k) => h("button", { class: "chip", title: "Çıkar", onclick: () => toggleCombo(k) }, `${STAT[k].name} ✕`)),
      h("button", { class: "linkbtn", onclick: () => { clearCombo(); if (!$("groupsort").hidden) drawGroupSort(); } }, "Temizle")),
    h("p", { class: "hint", text: "Puan 0-100 arası: seçtiğin statlarda oyuncunun havuzdaki yüzdeliklerinin ortalaması. Örnek: golde en iyi %10, şut isabetinde en iyi %20, ikili kazanmada en iyi %30 ise puanı 80. Birimler farklı olduğu için ham değerler toplanmaz, her stat eşit ağırlık taşır. Seçili statlardan birinde değeri olmayan oyuncu listenin sonuna düşer. Stat seçmek için üstteki Grup olarak sırala düğmesini kullan." }));
}
// Overall puan (0-100): mevki ağırlıklı yüzdelikler + güçlü yan bonusu, süre güveni ve lig çarpanıyla.
function ovCell(r) {
  const td = h("td", { class: "num ov-col" });
  if (r.overall === null || r.overall === undefined) td.append(h("span", { class: "empty", text: "—", title: "Puan için yeterli veri yok" }));
  else td.append(h("div", { class: "v ov", text: nf(Math.round(r.overall)) }),
    h("div", { class: "rk", text: `×${nf(r.overall_mult)} lig`, title: "Lig çarpanı. Oyuncuya tıklayınca puanın dökümü açılır." }));
  return td;
}
function comboCell(v) {
  const td = h("td", { class: "num combo-col" });
  if (v === null || v === undefined) td.append(h("span", { class: "empty", text: "—", title: "Seçili statlardan birinde değer yok" }));
  else td.append(h("div", { class: "v", text: nf(v) }), h("div", { class: "rk", text: `ort. en iyi %${nf(Math.max(1, Math.round(100 - v)))}` }));
  return td;
}

function infoCell(r, k) {
  let v = r[k];
  if (k === "birth_date" && v) v = v.split("-").reverse().join(".");
  if (k === "role_label" && v) {
    return h("td", { class: "role-cell", title: r.role_approx ? "Yaklaşık rol: eldeki statlardan tahmin edildi, yanlış olabilir" : "" }, h("div", { text: v }),
      r.role_approx || r.role_note ? h("div", { class: "rk", text: [r.role_approx ? "yaklaşık" : null, r.role_note].filter(Boolean).join(" · ") }) : null);
  }
  const num = ["age", "height_cm", "weight_kg"].includes(k);
  return h("td", { class: (num ? "num " : "") + "nowrap" }, v === null || v === undefined || v === "" ? h("span", { class: "empty", text: "—", title: INFO[k].has_data ? "" : "Bu bilgi için henüz veri yok" }) : String(v));
}

// Hücrede sezon değeri (ör. kaç gol) görünür. Yanındaki küçük kutucuklar o sütunda
// 90 dk değerini, yüzdelik dilimi ve sırayı sadece o oyuncunun hücresinde açıp kapatır.
const DETAILS = [
  { kind: "p90", label: "90", title: "90 dakika başına" },
  { kind: "top", label: "%", title: "Yüzdelik dilim (en iyi %X)" },
  { kind: "rank", label: "#", title: "Havuzdaki sırası" },
];
function detailKinds(key) {
  const st = STAT[key];
  return DETAILS.filter((d) => (d.kind === "p90" ? st.per90 : st.ranked));
}
const DETAIL = {};   // "<satır>:<stat>" -> açık kutucuklar (sayfa yenilenince kapanır)
function toggleDetail(key, kind) {
  const on = new Set(DETAIL[key] || []);
  if (on.has(kind)) on.delete(kind); else on.add(kind);
  DETAIL[key] = [...on];
  if (LAST) renderResults(LAST.res, LAST.q);
}
function cell(c, col, rowId) {
  if (!col) return h("td", { class: "num" }, h("span", { class: "empty", text: "—" }));
  const td = h("td", { class: "num" });
  const main = c ? (c.season ?? c.value) : null;
  if (!c || main === null || main === undefined) { td.append(h("span", { class: "empty", text: "—", title: col.has_data ? "Bu oyuncu için değer yok" : "Bu stat için henüz veri yok" })); return td; }
  const unit = col.unit === "pct" ? "%" : "";
  const dkey = `${rowId}:${col.key}`;
  const shown = new Set(DETAIL[dkey] || []);
  const lines = h("div", { class: "cell-main" }, h("div", { class: "v", text: nf(main, col.unit) + unit }));
  if (shown.has("p90") && c.p90 !== null && c.p90 !== undefined) lines.append(h("div", { class: "rk", text: `${nf(c.p90)} / 90 dk` }));
  if (shown.has("top") && c.top !== null && c.top !== undefined) lines.append(h("div", { class: "rk" + (c.top <= 10 ? " good" : ""), text: `en iyi %${nf(Math.max(1, Math.ceil(c.top)))}` }));
  if (shown.has("rank") && c.rank !== null && c.rank !== undefined) lines.append(h("div", { class: "rk", text: `${c.pool} içinde ${c.rank}.` }));
  if ((shown.has("top") || shown.has("rank")) && c.top !== null) { const w = tieWarning(c); if (w) lines.append(w); }
  const kinds = detailKinds(col.key);
  const boxes = kinds.length ? h("div", { class: "dboxes" }, kinds.map((d) => h("button", {
    class: "dbox" + (shown.has(d.kind) ? " on" : ""), "aria-pressed": String(shown.has(d.kind)),
    title: `${d.title} (göster/gizle)`, "aria-label": `${STAT[col.key].name}: ${d.title}`,
    onclick: (e) => { e.stopPropagation(); toggleDetail(dkey, d.kind); },
    onkeydown: (e) => e.stopPropagation(),
  }, d.label))) : null;
  td.append(h("div", { class: "cellwrap" }, lines, boxes));
  return td;
}

// ------------------------------------------------------------------ CSV
async function downloadCsv() {
  const q = buildQuery();
  const res = await fetch("/api/search.csv", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(q) });
  const blob = await res.blob();
  const a = h("a", { href: URL.createObjectURL(blob), download: "football-nerdy.csv" });
  document.body.append(a); a.click(); a.remove();
}

// ------------------------------------------------------------------ oyuncu profili
async function openProfile(rowId) {
  const res = await fetch(`/api/player/${rowId}`);
  if (!res.ok) return;
  const d = await res.json();
  const i = d.info;
  $("p-name").textContent = i.player_name;
  $("p-sub").textContent = [i.team_name, i.league_name, i.season_label, i.position, i.age ? `${i.age} yaş` : null, i.nationality,
    i.height_cm ? `${i.height_cm} cm` : null, `${nf(i.minutes, "minutes") ?? 0} dk`, i.minutes_band ? `(${i.minutes_band} dk: yüzdelik dikkatle)` : null].filter(Boolean).join(" · ");
  const body = $("p-body");
  body.replaceChildren();
  if (i.data_note) body.append(h("div", { class: "warn", text: i.data_note }));
  if (d.position?.source) {
    body.append(h("div", { class: "muted small", text: d.position.source === "group"
      ? `Mevki: ${i.position}. Ayrıntısı (${{ Defans: "stoper mi bek mi", "Orta saha": "defansif mi merkez mi", Forvet: "kanat mı santrafor mu" }[i.position]}) henüz bilinmiyor; o yüzden bu gruptaki herkesle kıyaslanıyor.`
      : `Mevki: ${i.position} (${d.position.source_name}${d.position.detail ? `; ilk 11 maçları: ${d.position.detail}` : ""})` }));
  }
  if (d.overall) body.append(overallBox(d.overall));
  if (d.labels) body.append(labelBox(d.labels, i.season_label));
  if (d.seasons.length > 1) {
    body.append(h("div", {}, h("h3", { text: "Diğer sezon / lig kayıtları" }),
      h("div", { class: "chips" }, d.seasons.filter((s) => s.row_id !== i.row_id).map((s) =>
        h("button", { class: "chip", onclick: () => openProfile(s.row_id) }, `${s.season_label} · ${s.league_name} · ${s.team_name}`)))));
  }
  // İzleme listesi, scout notu, benzer oyuncular, kart indirme, çok yakında bölümleri (scout.js)
  if (window.FNScout) body.append(window.FNScout.profileExtras(d));
  body.append(h("p", { class: "hint", text: "Yüzdelikler oyuncunun kendi ligi ve mevkisindeki havuza göre (en az 900 dk)." }));
  for (const cat of d.categories) {
    const rows = cat.stats.map((s) => h("tr", {},
      h("td", { title: [s.note, "Kaynak: " + s.source].filter(Boolean).join("\n") }, s.name),
      h("td", { class: "num" }, s.season_total === null ? h("span", { class: "empty", text: "—" }) : nf(s.season_total, s.unit) + (s.unit === "pct" ? "%" : "")),
      h("td", { class: "num" }, s.total !== null && s.value !== null ? nf(s.value) : h("span", { class: "empty", text: s.total === null && STAT[s.key].per90 ? "—" : "" })),
      h("td", { class: "num" }, s.top !== null ? [h("span", { class: "rk" + (s.top <= 10 ? " good" : ""), text: `en iyi %${nf(Math.max(1, Math.ceil(s.top)))} · ${s.pool} içinde ${s.rank}.` }), tieWarning(s)] : "")));
    body.append(h("div", {}, h("h3", { text: cat.name }),
      h("div", { class: "tablebox" }, h("table", { class: "t", style: "table-layout:fixed" },
        h("thead", {}, h("tr", {}, ["İstatistik", "Sezon", "90 dk", "Havuzda"].map((x, k) => h("th", { scope: "col", class: k ? "num" : "", style: `padding:8px 12px;width:${[40, 16, 14, 30][k]}%` }, x)))),
        h("tbody", {}, rows)))));
  }
  $("profile").showModal();
}

// Oyuncunun iki etiketi (rol + rozetler): o sezon ve tüm kariyer. Profilde ve kadro kurucuda kullanılır.
// Etiket yoksa neden olmadığı yazar; eldeki statlardan tahmin edilen rol "yaklaşık" diye işaretlenir.
function labelBox(L, season) {
  const tag = (t, why) => (t
    ? [h("div", {}, h("strong", { text: t.label }), t.approx ? h("span", { class: "approx-chip", text: "yaklaşık", title: "Gerçek statlar yerine eldekilerden tahmin edildi, yanlış olabilir" }) : null),
      t.note ? h("div", { class: "muted small", text: t.note }) : null,
      t.badges.length ? h("div", { class: "chips" }, t.badges.map((b) => h("span", { class: b.warning ? "tag" : "lb-badge", text: b.name }))) : null,
      t.status === "az_sure" ? h("div", { class: "muted small", text: "Az süre: 900 dakikanın altında" }) : null]
    : [h("span", { class: "soon-chip", text: L.enabled ? "etiket yok" : "çok yakında" }), h("div", { class: "muted small", text: why })]);
  const g = L.progress;
  const careerWhy = g.ok ? (L.enabled ? "Rolü ayıran statların verisi yetersiz." : "Rolleri ayıran statlar gelince görünecek.")
    : `En az ${L.min_seasons} sezon ve ${nf(L.min_minutes, "minutes")} dk gerekiyor; sistemde ${g.seasons} sezonu, ${nf(g.minutes, "minutes") ?? 0} dakikası var.`;
  return h("div", { class: "lbox" },
    h("div", {}, h("h3", { text: "Sezon etiketi" + (season ? ` (${season})` : "") }),
      tag(L.season, L.enabled ? "Süresi ya da statları yetersiz, ayrıntılı mevkisi bilinmiyor ya da ölçümü olmayan bir kaleci (kaleci rolleri şimdilik sadece 5 büyük ligde var)." : "Rolleri ayıran statlar gelince görünecek.")),
    h("div", {}, h("h3", { text: "Tüm kariyer etiketi" }), tag(L.career, careerWhy)),
    L.season?.approx || L.career?.approx ? h("p", { class: "approx-note small" }, "Bu rol yaklaşık ve yanlış olabilir: rolü ayıran statların çoğu henüz yok, eldekilerden tahmin ediliyor. ",
      h("button", { class: "linkbtn", type: "button", onclick: () => { if ($("profile").open) $("profile").close(); window.FNSide?.goAbout("yaklasik"); } }, "Nasıl hesaplanıyor?")) : null,
    L.differs ? h("p", { class: "muted small", text: "İki etiket farklı: bu sezon alışık olduğundan başka bir rolde kullanılıyor." }) : null);
}

// Profilde "puan nereden geldi" dökümü
function overallBox(o) {
  const n1 = (v) => (v === null || v === undefined ? "—" : v.toLocaleString("tr-TR", { maximumFractionDigits: 1 }));
  const n2 = (v) => (v === null || v === undefined ? "—" : v.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const rows = o.parts.map((p) => h("tr", {},
    h("td", {}, p.name + (p.per90 ? " /90" : "") + (p.lower_better ? " (az iyi)" : "")),
    h("td", { class: "num" }, String(p.weight)),
    h("td", { class: "num" }, p.pct === null ? h("span", { class: "empty", text: "veri yok", title: "Ağırlığı diğer statlara dağıtıldı" }) : n1(p.pct)),
    h("td", { class: "num" }, p.points === null ? "" : n1(p.points))));
  const steps = [
    `Mevki puanı ${n1(o.base)}` + (o.bonus ? ` + güçlü yan bonusu ${o.bonus}` : ""),
    o.conf < 1 ? `süre güveni ${n2(o.conf)} (900 dk altı, puan 50'ye doğru çekildi)` : null,
    `lig çarpanı ${n2(o.mult)} (katsayı ${n2(o.coef)})`,
  ].filter(Boolean).join(" → ");
  const seasonLine = o.prev !== null && o.prev !== undefined
    ? `Bu sezon ${n1(o.season)}, önceki sezon (${o.prev_label}) ${n1(o.prev)}. Son puan ikisinin 2/3 ve 1/3 ağırlıklı ortalaması (az oynanan sezonun etkisi daha az).`
    : null;
  return h("div", { class: "ovbox" },
    h("div", { class: "ovhead" }, h("span", { class: "ovbig", text: String(Math.round(o.overall)) }),
      h("div", {}, h("strong", { text: "Overall puan" }), h("div", { class: "muted small", text: `${o.model} model · ${steps}` }),
        seasonLine ? h("div", { class: "muted small", text: seasonLine }) : null)),
    h("div", { class: "tablebox" }, h("table", { class: "t", style: "table-layout:fixed" },
      h("thead", {}, h("tr", {}, ["Stat", "Ağırlık", "Yüzdelik", "Katkı"].map((x, k) => h("th", { scope: "col", class: k ? "num" : "", style: `padding:8px 12px;width:${[46, 16, 18, 20][k]}%` }, x)))),
      h("tbody", {}, rows))),
    h("p", { class: "hint", text: `Yüzdelik: oyuncunun kendi ligi ve mevkisinde oyuncuların yüzde kaçından iyi olduğu (kendisi yarım kişi sayılır). Katkı = ağırlık payı × yüzdelik. Bir statta en iyi %${o.bonus_top} içindeyse +1 bonus (en fazla +${o.bonus_max}).` }));
}

init();
