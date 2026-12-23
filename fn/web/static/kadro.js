// Kadro kurucu: diziliş seç, sistemdeki oyunculardan 11 kişi diz. Dizilişler taktik tahtasından (taktik.js) gelir.
// app.js'teki yardımcıları (h, $, nf, META, attachSuggest, openProfile) kullanır; veriden gelen yazılar textContent ile basılır.
"use strict";

(() => {
  const KEY = "fn.squad.v1";
  const FORMATIONS = window.FNTactics.formations;
  // Yer kısaltması -> [adı, sistemdeki mevkisi]
  const SLOTS = {
    KL: ["Kaleci", "Kaleci"], STP: ["Stoper", "Stoper"], SLB: ["Sol bek", "Bek"], "SĞB": ["Sağ bek", "Bek"],
    SLKB: ["Sol kanat bek", "Bek"], "SĞKB": ["Sağ kanat bek", "Bek"], DOS: ["Defansif orta saha", "Defansif OS"],
    MO: ["Merkez orta saha", "Merkez OS"], OOS: ["Ofansif orta saha", "Merkez OS"], SLK: ["Sol kanat", "Kanat"],
    "SĞK": ["Sağ kanat", "Kanat"], SLO: ["Sol orta saha", "Kanat"], "SĞO": ["Sağ orta saha", "Kanat"], SNT: ["Santrafor", "Santrafor"],
  };
  const EMPTY = () => Array(11).fill(null);

  // ids: 11 yerdeki oyuncuların kalıcı numarası (player_id); sıra dizilişteki yerlerin sırası
  let T = { formation: "4-3-3", basis: "season", ids: EMPTY() };
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || "null");
    if (raw && FORMATIONS[raw.formation] && Array.isArray(raw.ids) && raw.ids.length === 11) {
      T = { formation: raw.formation, basis: raw.basis === "career" ? "career" : "season", ids: raw.ids.map((x) => (Number.isInteger(x) ? x : null)) };
    }
  } catch { /* bozuk kayıt: boş kadroyla başla */ }
  const store = () => localStorage.setItem(KEY, JSON.stringify(T));

  const INFO = new Map();        // player_id -> sunucudan gelen oyuncu bilgisi
  let sel = null, swapping = false, fit = null, seasons = 0, failed = false, req = 0;

  const slot = (i) => FORMATIONS[T.formation][i];
  const slotName = (i) => SLOTS[slot(i)[2]][0];
  const slotDetail = (i) => SLOTS[slot(i)[2]][1];
  const player = (i) => (T.ids[i] === null ? null : INFO.get(T.ids[i]) || { player_name: "..." });

  // ---------------------------------------------------------------- değişiklikler
  function changed() { store(); draw(); refresh(); }
  function choose(r) {
    if (sel === null) return;
    const at = T.ids.indexOf(r.player_id);
    if (at >= 0 && at !== sel) T.ids[at] = null;   // aynı oyuncu iki yerde olamaz: yeni yerine taşınır
    INFO.set(r.player_id, r);
    T.ids[sel] = r.player_id;
    const next = T.ids.indexOf(null);              // sıradaki boş yere geç
    sel = next >= 0 ? next : sel;
    changed();
  }
  function clickSlot(i) {
    if (swapping && sel !== null && i !== sel) {
      [T.ids[sel], T.ids[i]] = [T.ids[i], T.ids[sel]];
      swapping = false; sel = i; changed();
    } else { swapping = false; sel = i; draw(); }
    $("sq-pitch").querySelector(`[data-slot="${i}"]`)?.focus();
  }
  // Diziliş değişince oyuncular önce aynı yere, sonra aynı mevkiye, kalanlar boş yerlere oturur
  function setFormation(name) {
    const old = FORMATIONS[T.formation].map(([, w, label], i) => ({ id: T.ids[i], w, label, detail: SLOTS[label][1] })).filter((x) => x.id !== null);
    T.formation = name;
    T.ids = EMPTY();
    const slots = FORMATIONS[name];
    for (const same of [(o, s) => o.label === s[2], (o, s) => o.detail === SLOTS[s[2]][1], (o, s) => o.label !== "KL" && s[2] !== "KL", () => true]) {
      for (const o of old.filter((x) => !T.ids.includes(x.id))) {
        const free = slots.map((s, i) => i).filter((i) => T.ids[i] === null && same(o, slots[i]));
        free.sort((a, b) => Math.abs(slots[a][1] - o.w) - Math.abs(slots[b][1] - o.w));   // en yakın genişlik
        if (free.length) T.ids[free[0]] = o.id;
      }
    }
    sel = null; swapping = false;
    changed();
  }

  async function refresh() {
    const my = ++req;
    try {
      const r = await fetch("/api/squad", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ formation: T.formation, players: T.ids, basis: T.basis }) });
      if (!r.ok) throw r;
      const d = await r.json();
      if (my !== req) return;
      d.players.forEach((p) => p && INFO.set(p.player_id, p));
      if (d.missing.length) { T.ids = T.ids.map((x) => (d.missing.includes(x) ? null : x)); store(); }   // veriden çıkan oyuncu
      fit = d.fit; seasons = d.seasons; failed = false;
    } catch {
      if (my !== req) return;
      failed = true;
    }
    draw(false);
    const p = sel === null ? null : player(sel), box = $("sq-slot").querySelector(".sq-labels");
    if (box && p?.labels) box.replaceChildren(labelBox(p.labels, p.season_label));   // etiketler sunucudan sonra gelir
  }

  // ---------------------------------------------------------------- çizim
  function draw(panel = true) {
    const n = T.ids.filter((x) => x !== null).length;
    $("sq-count").textContent = `${n} / 11 oyuncu`;
    $("sq-clear").disabled = !n;
    $("sq-pitch").classList.toggle("swapping", swapping);
    $("sq-pitch").replaceChildren(
      h("div", { class: "sq-lines", "aria-hidden": "true" }, ["half", "circle", "box top", "box bottom", "six top", "six bottom"].map((c) => h("i", { class: c }))),
      ...FORMATIONS[T.formation].map(([d, w, label], i) => {
        const p = player(i);
        return h("button", { class: "sq-slot" + (p ? " filled" : "") + (i === sel ? " on" : ""), type: "button", "data-slot": i,
          style: `left:${(8 + w * 84).toFixed(1)}%;top:${(91 - d * 87).toFixed(1)}%`, "aria-pressed": String(i === sel),
          "aria-label": `${slotName(i)}: ${p ? p.player_name : "boş"}`, onclick: () => clickSlot(i) },
        h("span", { class: "sq-dot", text: p ? label : "+" }),
        h("span", { class: "sq-name", text: p ? p.player_name : slotName(i) }));
      }));
    if (panel || !$("sq-slot").querySelector("input")) drawSlot();
    drawFit();
  }

  const sub = (p) => [p.age ? `${p.age} yaş` : null, p.position, p.team_name, p.season_label].filter(Boolean).join(" · ");

  function drawSlot() {
    const box = $("sq-slot");
    if (sel === null) {
      box.replaceChildren(h("h2", { text: "Oyuncu seç" }),
        h("p", { class: "muted", text: "Sahada bir yere tıkla, sonra o yere oyuncu ara ya da listeden seç." }));
      return;
    }
    const i = sel, p = player(i);
    const input = h("input", { type: "search", placeholder: p ? "Başka oyuncu ara" : "Oyuncu adı yaz", "aria-label": `${slotName(i)} için oyuncu ara` });
    const list = h("div", { class: "sq-list" }, h("p", { class: "muted small", text: "Yükleniyor..." }));
    box.replaceChildren(...[
      h("h2", { text: slotName(i) }),
      p ? h("div", { class: "sq-current" },
        h("button", { class: "linkbtn big", type: "button", title: "Profili aç", onclick: () => p.row_id && openProfile(p.row_id) }, p.player_name),
        h("span", { class: "muted small", text: sub(p) }),
        h("div", { class: "sq-actions" },
          h("button", { class: "ghost" + (swapping ? " on" : ""), type: "button", "aria-pressed": String(swapping),
            onclick: () => { swapping = !swapping; draw(); } }, "Yer değiştir"),
          h("button", { class: "ghost", type: "button", onclick: () => { T.ids[i] = null; swapping = false; changed(); } }, "Çıkar")),
        h("div", { class: "sq-labels" }, p.labels ? labelBox(p.labels, p.season_label) : null),
        swapping ? h("p", { class: "hint", text: "Şimdi sahada yer değiştireceği yere tıkla." }) : null) : null,
      h("label", { class: "namesearch" }, input),
      h("h3", { text: "Listeden seç" }), filterBoxes(() => fillList(list, slotDetail(i)), slotDetail(i)), list].filter(Boolean));
    attachSuggest(input, choose);
    fillList(list, slotDetail(i));
  }

  // Lig / takım / mevki süzgeci; seçim yerden yere geçerken korunur
  const F = { league: "", team: "", anyPos: false };
  let LEAGUES = null;            // [{code, name, country, tier, teams}], ilk açılışta bir kez çekilir
  function filterBoxes(apply, detail) {
    const league = h("select", { "aria-label": "Lig" }), team = h("select", { "aria-label": "Takım" });
    const teamOpts = () => {
      const lg = (LEAGUES || []).find((l) => l.code === F.league);
      team.disabled = !lg;
      team.replaceChildren(h("option", { value: "", text: lg ? "Tüm takımlar" : "Önce lig seç" }),
        ...(lg ? lg.teams.map((t) => h("option", { value: t, text: t })) : []));
      team.value = F.team;
    };
    const leagueOpts = () => {
      league.replaceChildren(h("option", { value: "", text: "Tüm ligler" }), ...[1, 2].map((tier) =>
        h("optgroup", { label: `${tier}. ligler` }, (LEAGUES || []).filter((l) => l.tier === tier)
          .map((l) => h("option", { value: l.code, text: `${l.country} · ${l.name}` })))).filter((g) => g.children.length));
      league.value = F.league;
      teamOpts();
    };
    league.onchange = () => { F.league = league.value; F.team = ""; teamOpts(); apply(); };
    team.onchange = () => { F.team = team.value; apply(); };
    leagueOpts();
    if (!LEAGUES) {
      fetch("/api/squad/filters").then((r) => (r.ok ? r.json() : Promise.reject(r)))
        .then((d) => { LEAGUES = d.leagues; leagueOpts(); }).catch(() => { /* liste zaten hata yazar */ });
    }
    const any = h("input", { type: "checkbox", checked: F.anyPos, onchange: (e) => { F.anyPos = e.target.checked; apply(); } });
    return h("div", { class: "sq-filters" }, league, team, h("label", { class: "check" }, any, `Sadece ${detail} değil, her mevki`));
  }

  let listReq = 0;
  async function fillList(list, detail) {
    const my = ++listReq;
    const q = new URLSearchParams();
    if (!F.anyPos) q.set("position", detail);
    if (F.league) q.set("league", F.league);
    if (F.team) q.set("team", F.team);
    let rows;
    try {
      const r = await fetch("/api/squad/players?" + q);
      if (!r.ok) throw r;
      rows = (await r.json()).rows;
    } catch {
      if (my === listReq) list.replaceChildren(h("p", { class: "muted small", text: "Liste yüklenemedi. Site eski sürümle çalışıyorsa site.bat penceresini kapatıp yeniden aç." }));
      return;
    }
    if (my !== listReq) return;
    const free = rows.filter((r) => !T.ids.includes(r.player_id));
    list.scrollTop = 0;
    list.replaceChildren(...(free.length ? free.map((r) => h("button", { class: "sg", type: "button", onclick: () => choose(r) },
      h("strong", {}, r.player_name, r.overall != null ? h("b", { title: "Overall", text: String(Math.round(r.overall)) }) : null),
      h("span", { text: [r.age ? `${r.age} yaş` : null, r.position, r.team_name, F.league ? null : r.league_name].filter(Boolean).join(" · ") })))
      : [h("p", { class: "muted small", text: "Bu seçimle başka oyuncu yok. Takımı değiştirebilir ya da her mevkiyi açabilirsin." })]));
  }

  // ---------------------------------------------------------------- uyum puanı
  const about = () => h("button", { class: "linkbtn", type: "button", onclick: () => window.FNSide?.goAbout("uyum") }, "Nasıl hesaplanıyor?");
  // Seçilen etiketin ne demek olduğu ve kariyer verisi yetmiyorsa nedeni
  function basisText() {
    if (T.basis === "season") return "Seçim: Sezon. Puan, oyuncuların son sezonundaki etiketleriyle hesaplanacak.";
    return "Seçim: Tüm kariyer. Puan, oyuncuların bütün sezonlarının birleşik etiketiyle hesaplanacak; bir oyuncu için en az 2 sezon ve 1.800 dk gerekir."
      + (seasons === 1 ? " Şu an sistemde sadece 1 sezon var, geçmiş sezonlar eklenince dolacak." : "");
  }
  function drawFit() {
    const box = $("sq-fit"), title = h("h2", { text: "Uyum puanı" });
    if (failed) {
      box.replaceChildren(title, h("div", { class: "warn", text: "Kadro bilgisi yüklenemedi. Site eski sürümle çalışıyorsa site.bat penceresini kapatıp yeniden aç." }));
    } else if (!fit || fit.status === "soon") {
      box.replaceChildren(title, h("div", { class: "soon-row" }, h("span", { class: "soon-chip", text: "çok yakında" })),
        h("p", { class: "muted small", text: "Kurduğun 11'in birbirine ne kadar uyduğunu gösterecek. Bunun için 11 oyuncunun da rolü gerekiyor." }),
        h("p", { class: "muted small", text: basisText() }), about());
    } else if (fit.status === "incomplete") {
      box.replaceChildren(title, h("p", { class: "muted", text: `Puan 11 oyuncu tamamlanınca hesaplanır (şu an ${fit.count}).` }));
    } else if (fit.status === "no_role") {
      box.replaceChildren(title, h("p", { class: "muted", text: `Puan verilemiyor, şu oyuncuların ${T.basis === "career" ? "tüm kariyer" : "sezon"} etiketi yok: ${fit.players.join(", ")}. Kaleci rolleri şimdilik sadece 5 büyük ligde, ölçümü olan kalecilerde var.` }),
        T.basis === "career" ? h("p", { class: "muted small", text: basisText() }) : null);
    } else drawScore(box, title, fit.result);
  }

  function drawScore(box, title, r) {
    const n1 = (v) => nf(v, "rating") ?? "0";
    const cut = (x) => (x.penalties.length ? ` (${x.penalties.map((c) => `uygunluğu ${c.level} olan ${c.count} oyuncu: −${c.points}`).join(", ")})` : "");
    const row = (name, value, note) => h("li", {}, h("span", {}, name, note ? h("small", { class: "muted", text: note }) : null), h("b", { text: value }));
    const warnList = (list) => h("ul", { class: "sq-warns" }, list.map((w) => h("li", { class: w.level <= 25 ? "bad" : "mid" },
      h("small", { text: { toplu: "Topla", topsuz: "Topsuz", mevki: "Mevki" }[w.phase] }), w.text)));
    // Hiçbir şemaya oturmayan kadro: puanın hemen altında yazar
    const nofit = r.warnings.filter((w) => w.kind === "nofit"), others = r.warnings.filter((w) => w.kind !== "nofit");
    box.replaceChildren(...[title,
      h("div", { class: "sq-score" }, h("b", { text: String(r.score) }), h("span", { class: "muted", text: "/ 100" })),
      nofit.length ? warnList(nofit) : null,
      h("p", { class: "muted small", text: T.basis === "career" ? "Tüm kariyer etiketleriyle" : "Sezon etiketleriyle" }),
      h("p", { text: `Bu kadro topla ${r.toplu.name}, topsuz ${r.topsuz.name} düzenine dönüyor (savunma ${r.topsuz.height}).` }),
      h("ul", { class: "sq-parts" },
        row("Topla", n1(r.toplu.score), r.toplu.name + cut(r.toplu)), row("Topsuz", n1(r.topsuz.score), r.topsuz.name + cut(r.topsuz)),
        row("Mevki", n1(r.mevki.score)), row("Takım rozetleri", `${r.rozet.score} / 15`), row("Ham toplam", n1(r.raw), "0-100 ölçeğine yayılmadan önce")),
      r.swap ? h("p", { class: "sq-tip" }, `${r.swap.players.join(" ile ")} yer değiştirirse puan ${n1(r.swap.gain)} artar. `,
        h("button", { class: "linkbtn", type: "button", onclick: () => {
          const [a, b] = r.swap.slots; [T.ids[a], T.ids[b]] = [T.ids[b], T.ids[a]]; changed(); } }, "Yerlerini değiştir")) : null,
      h("h3", { text: "Uyarılar" }),
      others.length ? warnList(others)
        : h("p", { class: "muted small", text: nofit.length ? "Başka uyarı yok." : "Çakışan ya da yerinde zorlanan oyuncu yok." }),
      about()].filter(Boolean));
  }

  let ready = false;
  function show() {
    if (!ready) {
      ready = true;
      $("sq-formation").replaceChildren(...Object.keys(FORMATIONS).map((f) => h("option", { value: f, text: f })));
      $("sq-formation").onchange = (e) => setFormation(e.target.value);
      $("sq-basis").onchange = (e) => { T.basis = e.target.value; store(); refresh(); };
      $("sq-clear").onclick = () => { T.ids = EMPTY(); sel = null; swapping = false; changed(); };
    }
    $("sq-formation").value = T.formation;
    $("sq-basis").value = T.basis;
    draw(); refresh();
  }

  window.FNSquad = { show };
})();
