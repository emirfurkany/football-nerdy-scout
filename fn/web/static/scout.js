// Scout araçları: benzer oyuncu bul, izleme listesi + scout notları, paylaşılabilir oyuncu kartı,
// "çok yakında" bölümleri. app.js'teki yardımcıları (h, $, nf, META, S, save, setTab, openProfile,
// attachSuggest) kullanır. Veriden gelen yazılar textContent ile basılır.
"use strict";

(() => {
  const WATCH = new Map();          // player_id -> kayıt (not, puan, etiket, lists: liste id'leri)
  let LISTS = [];                   // üyenin izleme listeleri: { id, name, count }
  const QUICK_TAGS = ["Kiralık aday", "Yaz takibi", "Bonservissiz", "Genç yetenek", "Canlı izle"];
  const json = (url, opts) => fetch(url, opts).then((r) => (r.ok ? r.json() : Promise.reject(r)));
  const send = (url, method, body) => json(url, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const pctTxt = (v) => (v === null || v === undefined ? "—" : `%${Math.round(v)}`);

  // ---------------------------------------------------------------- izleme listesi verisi
  // İzleme listesi hesaba bağlı: girişsizken boş (sunucu 401 döner)
  async function loadWatch() {
    WATCH.clear();
    await window.FNAuth?.ready;
    if (window.FNAuth && !window.FNAuth.user) { updateCount(); return { items: [], tags: [], guest: true }; }
    try {
      const d = await json("/api/watchlist");
      d.items.forEach((i) => WATCH.set(i.player_id, i));
      LISTS = d.lists || [];
      updateCount();
      return d;
    } catch (r) { updateCount(); return { items: [], tags: [], lists: [], guest: r?.status === 401 }; }
  }
  const errText = async (r) => { try { return (await r.json()).detail; } catch { return "Bir sorun çıktı."; } };
  async function newList(onDone) {
    const name = prompt("Yeni listenin adı (ör. Sol bek adayları, Yaz transferi):", "");
    if (!name || !name.trim()) return null;
    try {
      const r = await send("/api/lists", "POST", { name });
      LISTS.push(r.list);
      if (onDone) onDone(r.list);
      return r.list;
    } catch (r) { alert(await errText(r)); return null; }
  }
  // Oyuncuyu bir listeye ekler / listeden çıkarır (hiçbir listede kalmazsa notu da silinir)
  async function toggleList(pid, listId, on, name) {
    const r = await send(`/api/lists/${listId}/players/${pid}`, on ? "PUT" : "DELETE", on ? { name } : undefined);
    if (r.item) WATCH.set(pid, r.item); else WATCH.delete(pid);
    updateCount();
    return r.item;
  }
  function updateCount() {
    const el = $("watch-count");
    el.hidden = !WATCH.size; el.textContent = WATCH.size;
  }
  async function saveWatch(pid, patch) {
    if (window.FNAuth && !window.FNAuth.need("İzleme listesine oyuncu eklemek için giriş yap ya da üye ol.")) return null;
    const r = await send(`/api/watchlist/${pid}`, "PUT", patch);
    WATCH.set(pid, r.item); updateCount();
    return r.item;
  }
  async function removeWatch(pid) {
    await send(`/api/watchlist/${pid}`, "DELETE");
    WATCH.delete(pid); updateCount();
  }

  // ---------------------------------------------------------------- izleme listesi ekranı
  // Üstte listeler (Tümü + her liste + "Yeni liste"), altında etiketler. S.watchList: seçili liste id'si (yoksa tümü).
  async function showWatch() {
    let d = await loadWatch();
    if (d.guest) {
      $("watch-lists").replaceChildren();
      $("watch-tags").replaceChildren();
      $("watch-body").replaceChildren(window.FNAuth.guestCard("İzleme listen için giriş yap.",
        "Her üyenin kendi izleme listesi, scout notları, puanları ve etiketleri olur. Giriş yapınca listen burada görünür."));
      return;
    }
    const all = d.items.length;
    const cur = LISTS.find((l) => l.id === S.watchList) || null;
    if (!cur) S.watchList = null;
    if (cur) d = await json(`/api/watchlist?list_id=${cur.id}`);
    const pick = (id) => { S.watchList = id; S.watchTag = null; save(); showWatch(); };
    const listName = (id) => LISTS.find((l) => l.id === id)?.name;
    $("watch-lists").replaceChildren(
      h("div", { class: "chips wl-chips", role: "tablist", "aria-label": "İzleme listeleri" },
        h("button", { class: "chip" + (cur ? "" : " on"), role: "tab", "aria-selected": String(!cur), onclick: () => pick(null) }, `Tümü (${all})`),
        ...LISTS.map((l) => h("button", { class: "chip" + (cur?.id === l.id ? " on" : ""), role: "tab", "aria-selected": String(cur?.id === l.id),
          onclick: () => pick(l.id) }, `${l.name} (${l.count})`)),
        h("button", { class: "chip add", type: "button", onclick: () => newList((l) => pick(l.id)) }, "+ Yeni liste")),
      cur ? h("div", { class: "wl-tools" },
        h("button", { class: "linkbtn", type: "button", text: "Adını değiştir", onclick: async () => {
          const name = prompt("Listenin yeni adı:", cur.name);
          if (!name || name.trim() === cur.name) return;
          try { await send(`/api/lists/${cur.id}`, "PUT", { name }); } catch (r) { alert(await errText(r)); }
          showWatch();
        } }),
        LISTS.length > 1 ? h("button", { class: "linkbtn danger", type: "button", text: "Listeyi sil", onclick: async () => {
          if (!confirm(`"${cur.name}" listesi silinsin mi? Başka listende olmayan oyuncuların notları da silinir.`)) return;
          try { await send(`/api/lists/${cur.id}`, "DELETE"); } catch (r) { alert(await errText(r)); }
          S.watchList = null; save(); showWatch();
        } }) : null) : null);
    const tag = S.watchTag && d.tags.some(([t]) => t === S.watchTag) ? S.watchTag : null;
    $("watch-tags").replaceChildren(...(d.tags.length ? [
      h("button", { class: "chip" + (tag ? "" : " on"), onclick: () => { S.watchTag = null; save(); showWatch(); } }, `Hepsi (${d.items.length})`),
      ...d.tags.map(([t, n]) => h("button", { class: "chip" + (t === tag ? " on" : ""), onclick: () => { S.watchTag = t; save(); showWatch(); } }, `${t} (${n})`)),
    ] : []));
    const items = tag ? d.items.filter((i) => i.tags.includes(tag)) : d.items;
    const box = $("watch-body");
    if (!d.items.length) {
      box.replaceChildren(h("div", { class: "card empty-state" },
        h("strong", { text: cur ? `"${cur.name}" listesi henüz boş.` : "Listen henüz boş." }),
        h("p", { class: "muted", text: "Bir oyuncunun profilini aç, \"İzleme listesine ekle\"ye bas. Not, 1-5 puan ve etiket (ör. kiralık aday, yaz takibi) ekleyebilirsin." })));
      return;
    }
    box.replaceChildren(h("div", { class: "tablebox" }, h("table", { class: "t watch-t" },
      h("thead", {}, h("tr", {}, ["Oyuncu", "Yaş", "Overall", "Puanın", "Listeler", "Etiketler", "Not", "Güncelleme"].map((x, i) =>
        h("th", { scope: "col", class: [2, 1].includes(i) ? "num" : "", style: "padding:10px 12px" }, x)))),
      h("tbody", {}, items.map((i) => {
        const p = i.player;
        const open = () => (p ? openProfile(p.row_id) : null);
        return h("tr", { tabindex: "0", onclick: open, onkeydown: (e) => { if (e.key === "Enter") open(); } },
          h("td", { class: "player" }, h("div", { class: "pname", text: p ? p.player_name : (i.name || `Oyuncu #${i.player_id}`) }),
            h("div", { class: "psub", text: p ? [p.position, p.team_name, p.league_name, p.season_label].filter(Boolean).join(" · ") : "Veride bulunamadı" })),
          h("td", { class: "num" }, p?.age ?? "—"),
          h("td", { class: "num" }, p?.overall != null ? h("strong", { text: String(Math.round(p.overall)) }) : "—"),
          h("td", { class: "stars-cell", "aria-label": i.rating ? `${i.rating} / 5` : "Puan yok" }, i.rating ? "★".repeat(i.rating) + "☆".repeat(5 - i.rating) : h("span", { class: "empty", text: "—" })),
          h("td", { class: "muted small" }, (i.lists || []).map(listName).filter(Boolean).join(", ") || "—"),
          h("td", {}, h("div", { class: "tags" }, i.tags.map((t) => h("span", { class: "wtag", text: t })))),
          h("td", { class: "wnote", title: i.note || null }, i.note ? (i.note.length > 140 ? i.note.slice(0, 140) + "…" : i.note) : h("span", { class: "empty", text: "—" })),
          h("td", { class: "nowrap muted small" }, (i.updated_at || "").replace("T", " ")));
      })))));
  }

  // ---------------------------------------------------------------- profil ekleri
  function profileExtras(d) {
    const info = d.info, pid = info.player_id;
    const wrap = h("div", { class: "pextras" });
    const noteBox = h("div", { class: "notebox" });
    const addBtn = h("button", { class: "ghost" });
    const drawAdd = () => {
      const on = WATCH.has(pid);
      addBtn.replaceChildren(on ? "★ İzleme listende" : "☆ İzleme listesine ekle");
      addBtn.classList.toggle("on", on);
      noteBox.hidden = !on;
      if (on) drawNote();
    };
    addBtn.onclick = async () => {
      // İzleme listesi ekranında bir liste seçiliyse oraya, değilse ilk listeye eklenir
      if (!WATCH.has(pid) && !(await saveWatch(pid, { name: info.player_name, list_id: S.watchList ?? null }))) return;
      drawAdd();
      noteBox.querySelector("textarea")?.focus();
    };

    function drawNote() {
      const it = WATCH.get(pid);
      let rating = it.rating, tags = [...it.tags];
      const status = h("span", { class: "muted small", role: "status" });
      const stars = h("div", { class: "stars", role: "radiogroup", "aria-label": "Puanın (1-5)" });
      const drawStars = () => stars.replaceChildren(...[1, 2, 3, 4, 5].map((n) => h("button", {
        type: "button", role: "radio", "aria-checked": String(rating === n), "aria-label": `${n} yıldız`,
        class: n <= (rating || 0) ? "on" : "", title: rating === n ? "Puanı kaldırmak için tekrar bas" : `${n} / 5`,
        onclick: () => { rating = rating === n ? null : n; drawStars(); dirty(); } }, n <= (rating || 0) ? "★" : "☆")));
      const tagBox = h("div", { class: "tags" });
      const tagIn = h("input", { type: "text", placeholder: "Etiket yaz, Enter", "aria-label": "Etiket ekle", maxlength: "40" });
      const addTag = (t) => { t = t.trim(); if (t && !tags.some((x) => x.toLocaleLowerCase("tr") === t.toLocaleLowerCase("tr"))) { tags.push(t); drawTags(); dirty(); } };
      const drawTags = () => {
        tagBox.replaceChildren(...tags.map((t) => h("button", { type: "button", class: "wtag", title: "Kaldır",
          onclick: () => { tags = tags.filter((x) => x !== t); drawTags(); dirty(); } }, t + " ✕")), tagIn);
        quick.replaceChildren(...QUICK_TAGS.filter((t) => !tags.includes(t)).map((t) => h("button", { type: "button", class: "linkbtn", onclick: () => addTag(t) }, "+ " + t)));
      };
      tagIn.onkeydown = (e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addTag(tagIn.value); tagIn.value = ""; } };
      const quick = h("div", { class: "quick" });
      const note = h("textarea", { rows: "3", placeholder: "Scout notun (ör. sol ayağı zayıf, yazın sözleşmesi bitiyor)", "aria-label": "Scout notu", maxlength: "4000" });
      note.value = it.note || "";
      note.oninput = () => dirty();
      const saveBtn = h("button", { class: "primary small-btn", type: "button" }, "Kaydet");
      function dirty() { saveBtn.classList.add("dirty"); status.textContent = ""; }
      saveBtn.onclick = async () => {
        if (tagIn.value.trim()) { addTag(tagIn.value); tagIn.value = ""; }
        await saveWatch(pid, { note: note.value, rating, set_rating: true, tags, name: info.player_name });
        saveBtn.classList.remove("dirty"); status.textContent = "Kaydedildi";
      };
      const rm = h("button", { class: "linkbtn danger", type: "button", onclick: async () => { await removeWatch(pid); drawAdd(); } }, "Tüm listelerden çıkar");
      // Oyuncunun hangi listelerde olduğu: tıklayınca eklenir / çıkar
      const listBox = h("div", { class: "chips wl-chips" });
      const drawLists = () => {
        const mine = new Set(WATCH.get(pid)?.lists || []);
        listBox.replaceChildren(...LISTS.map((l) => h("button", { type: "button", class: "chip" + (mine.has(l.id) ? " on" : ""),
          "aria-pressed": String(mine.has(l.id)), title: mine.has(l.id) ? "Bu listeden çıkar" : "Bu listeye ekle",
          onclick: async () => {
            const item = await toggleList(pid, l.id, !mine.has(l.id), info.player_name);
            if (!item) { drawAdd(); return; }   // son listeden de çıktı: izlenmiyor
            drawLists();
          } }, (mine.has(l.id) ? "✓ " : "+ ") + l.name)),
          h("button", { type: "button", class: "chip add", onclick: () => newList(async (l) => { await toggleList(pid, l.id, true, info.player_name); drawLists(); }) }, "+ Yeni liste"));
      };
      drawLists();
      noteBox.replaceChildren(
        h("div", { class: "field" }, h("span", { class: "lbl", text: "Listeler" }), listBox),
        h("div", { class: "row-between wrap" }, h("strong", { text: "Scout notu" }), stars),
        h("div", { class: "field" }, h("span", { class: "lbl", text: "Etiketler" }), tagBox, quick),
        note,
        h("div", { class: "row-between wrap" }, h("div", { class: "nbtns" }, saveBtn, status), rm));
      drawStars(); drawTags();
    }

    const simBtn = h("button", { class: "ghost", type: "button", onclick: () => similarTo(info.row_id, info.player_name) }, "Benzer oyuncuları bul");
    const cardBtn = h("button", { class: "ghost", type: "button", onclick: () => downloadCard(d) }, "Oyuncu kartını indir (PNG)");
    const cmpBtn = window.FNCompare ? h("button", { class: "ghost" + (FNCompare.has(info.row_id) ? " on" : ""), type: "button",
      title: "Bu oyuncuyu karşılaştırma ekranına ekler (en fazla 3)", onclick: () => FNCompare.add(info.row_id) },
      FNCompare.has(info.row_id) ? "⇄ Karşılaştırmada" : "⇄ Karşılaştır") : null;
    const soon = META.features || {};
    const soonRow = h("div", { class: "soon-row" }, h("span", { class: "lbl", text: "Çok yakında:" }),
      soon.progression && !soon.progression.enabled
        ? h("span", { class: "soon-chip", "aria-disabled": "true", title: soon.progression.why }, "Gelişim çizgisi") : null);
    wrap.append(h("div", { class: "pactions" }, addBtn, simBtn, cmpBtn, cardBtn), noteBox, soonRow);
    drawAdd();
    return wrap;
  }

  // ---------------------------------------------------------------- benzer oyuncu
  let simReady = false;
  function simState() {
    S.sim = Object.assign({ row_id: null, name: "", leagues: "", age_min: null, age_max: null, min: 900, cheaper: false, other: false }, S.sim || {});
    return S.sim;
  }
  function initSimilar() {
    if (simReady) return;
    simReady = true;
    const sel = $("sim-leagues");
    sel.replaceChildren(h("option", { value: "", text: "Tüm ligler" }),
      h("optgroup", { label: "Lig grupları" }, META.groups.filter((g) => g.key !== "all").map((g) => h("option", { value: "g:" + g.key, text: g.name }))),
      ...[1, 2].map((tier) => h("optgroup", { label: tier === 1 ? "1. ligler" : "2. ligler" },
        META.leagues.filter((l) => l.tier === tier).map((l) => h("option", { value: l.code, text: `${l.country} · ${l.name}` })))));
    attachSuggest($("sim-q"), (r) => { const st = simState(); st.row_id = r.row_id; st.name = r.player_name; $("sim-q").value = r.player_name; save(); runSimilar(); });
    const st = simState();
    const bind = (id, key, num) => ($(id).onchange = (e) => {
      st[key] = e.target.type === "checkbox" ? e.target.checked : num ? (e.target.value === "" ? null : +e.target.value) : e.target.value;
      save(); if (st.row_id) runSimilar();
    });
    bind("sim-leagues", "leagues"); bind("sim-age-min", "age_min", true); bind("sim-age-max", "age_max", true);
    bind("sim-min", "min", true); bind("sim-cheaper", "cheaper"); bind("sim-other", "other");
    $("sim-run").onclick = () => runSimilar();
  }
  function showSimilar() {
    initSimilar();
    const st = simState();
    $("sim-q").value = st.name; $("sim-leagues").value = st.leagues;
    $("sim-age-min").value = st.age_min ?? ""; $("sim-age-max").value = st.age_max ?? ""; $("sim-min").value = st.min ?? "";
    $("sim-cheaper").checked = st.cheaper; $("sim-other").checked = st.other;
    if (st.row_id) runSimilar();
    else {
      $("sim-target").replaceChildren();
      $("sim-results").replaceChildren(h("p", { class: "muted", text: "Yukarıdan bir oyuncu seç. Profil ekranındaki \"Benzer oyuncuları bul\" düğmesi de buraya getirir." }));
    }
  }
  function similarTo(rowId, name) {
    const st = simState(); st.row_id = rowId; st.name = name;
    if ($("profile").open) $("profile").close();
    setTab("similar");
  }
  let simReq = 0;
  async function runSimilar() {
    const st = simState();
    if (!st.row_id) { $("sim-q").focus(); return; }
    const my = ++simReq;
    let leagues = [];
    if (st.leagues.startsWith("g:")) leagues = META.groups.find((g) => g.key === st.leagues.slice(2))?.leagues || [];
    else if (st.leagues) leagues = [st.leagues];
    $("sim-results").replaceChildren(h("p", { class: "muted", text: "Hesaplanıyor…" }));
    let d;
    try {
      d = await send(`/api/similar/${st.row_id}`, "POST", { leagues, age_min: st.age_min, age_max: st.age_max, min_minutes: st.min || 0, cheaper: st.cheaper, other_leagues: st.other, limit: 30 });
    } catch {
      if (my !== simReq) return;
      st.row_id = null; save();
      $("sim-results").replaceChildren(h("div", { class: "warn", text: "Oyuncu bulunamadı (veri yenilenmiş olabilir). Yeniden seç." }));
      return;
    }
    if (my !== simReq) return;
    const t = d.target;
    $("sim-target").replaceChildren(h("div", { class: "card sim-target" },
      h("div", { class: "row-between wrap" },
        h("div", {}, h("span", { class: "lbl", text: "Seçilen oyuncu" }),
          h("button", { class: "linkbtn big", onclick: () => openProfile(t.row_id) }, t.player_name),
          h("div", { class: "muted small", text: [t.position, t.age ? `${t.age} yaş` : null, t.team_name, t.league_name, t.season_label, `${nf(t.minutes, "minutes") ?? 0} dk`].filter(Boolean).join(" · ") })),
        t.overall != null ? h("div", { class: "ovmini", title: "Overall" }, String(Math.round(t.overall))) : null),
      d.features.length ? h("div", {}, h("span", { class: "lbl", text: "Karşılaştırılan statlar (tüm liglerde mevkisindeki yüzdelik)" }),
        h("div", { class: "featchips" }, d.features.map((f) => h("span", { class: "featchip" + (f.pct >= 80 ? " hi" : ""), title: `Ağırlık ${f.weight}` }, `${f.name}${f.per90 ? " /90" : ""} `, h("b", { text: pctTxt(f.pct) }))))) : null));
    if (d.message) { $("sim-results").replaceChildren(h("div", { class: "warn", text: d.message })); return; }
    if (!d.rows.length) { $("sim-results").replaceChildren(h("p", { class: "muted", text: "Bu seçimlerle uygun oyuncu çıkmadı. Dakika sınırını düşürmeyi ya da lig seçimini genişletmeyi dene." })); return; }
    const star = (r) => h("button", { class: "x wbtn" + (WATCH.has(r.player_id) ? " on" : ""), type: "button",
      title: WATCH.has(r.player_id) ? "İzleme listende" : "İzleme listesine ekle", "aria-label": "İzleme listesine ekle",
      onclick: async (e) => { e.stopPropagation(); const b = e.currentTarget; if (!WATCH.has(r.player_id) && await saveWatch(r.player_id, { name: r.player_name })) { b.classList.add("on"); b.textContent = "★"; } } },
      WATCH.has(r.player_id) ? "★" : "☆");
    $("sim-results").replaceChildren(
      h("p", { class: "muted small", text: `${d.total} uygun oyuncu içinden en benzer ${d.rows.length} tanesi.` + (d.target_coef != null && st.cheaper ? ` Lig katsayısı ${nf(d.target_coef)} altındaki ligler.` : "") }),
      h("div", { class: "tablebox" }, h("table", { class: "t sim-t" },
        h("thead", {}, h("tr", {}, ["", "Benzerlik", "Oyuncu", "Yaş", "Dakika", "Overall", "En çok benzediği", "En çok ayrıştığı"].map((x, i) =>
          h("th", { scope: "col", class: [1, 3, 4, 5].includes(i) ? "num" : "", style: "padding:10px 12px" }, x)))),
        h("tbody", {}, d.rows.map((r) => h("tr", { tabindex: "0", onclick: () => openProfile(r.row_id), onkeydown: (e) => { if (e.key === "Enter") openProfile(r.row_id); } },
          h("td", { class: "nowrap" }, star(r), window.FNCompare ? h("button", { class: "x wbtn", type: "button", title: "Seçilen oyuncuyla karşılaştır",
            "aria-label": `${r.player_name}: seçilen oyuncuyla karşılaştır`, onclick: (e) => { e.stopPropagation(); FNCompare.open([t.row_id, r.row_id]); } }, "⇄") : null),
          h("td", { class: "num" }, h("span", { class: "simval", style: `--w:${Math.max(0, Math.min(100, r.similarity))}%` }, h("b", { text: nf(r.similarity) }))),
          h("td", { class: "player" }, h("div", { class: "pname", text: r.player_name }),
            h("div", { class: "psub", text: [r.team_name, r.league_name, r.league_coef != null ? `katsayı ${nf(r.league_coef)}` : null].filter(Boolean).join(" · ") }),
            r.minutes_band ? h("span", { class: "band", text: `${r.minutes_band} dk` }) : null),
          h("td", { class: "num" }, r.age ?? "—"),
          h("td", { class: "num" }, nf(r.minutes, "minutes") ?? "—"),
          h("td", { class: "num" }, r.overall != null ? String(Math.round(r.overall)) : "—"),
          h("td", { class: "small" }, r.closest.map((f) => f.name).join(", ")),
          h("td", { class: "small" }, r.furthest.length ? r.furthest.map((f) => h("div", { text: `${f.name}: ${pctTxt(f.them)} (seçilen ${pctTxt(f.me)})` })) : h("span", { class: "empty", text: "belirgin fark yok" }))))))));
  }

  // ---------------------------------------------------------------- paylaşılabilir kart
  function cssVar(name, fallback) {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  }
  function cardStats(d) {
    const byKey = {};
    d.categories.forEach((c) => c.stats.forEach((s) => (byKey[s.key] = s)));
    let list = [];
    if (d.overall) {
      list = d.overall.parts.filter((p) => p.pct !== null && p.pct !== undefined)
        .sort((a, b) => b.weight - a.weight).map((p) => ({ name: p.name, pct: p.pct, s: byKey[p.stat] }));
    }
    if (list.length < 4) {
      list = Object.values(byKey).filter((s) => s.top !== null && s.top !== undefined && (s.tie ?? 0) < 50)
        .sort((a, b) => a.top - b.top).map((s) => ({ name: s.name, pct: 100 - s.top, s }));
    }
    return list.slice(0, 8).map((x) => {
      const s = x.s;
      let val = "";
      if (s) {
        if (s.total !== null && s.value !== null && s.value !== undefined && STAT[s.key]?.per90) val = `${nf(s.value)} /90`;
        else if (s.season_total !== null && s.season_total !== undefined) val = nf(s.season_total, s.unit) + (s.unit === "pct" ? "%" : "");
      }
      return { ...x, val };
    });
  }
  function fit(ctx, text, maxW, size, weight) {
    let s = size;
    do { ctx.font = `${weight} ${s}px Inter, "Segoe UI", system-ui, sans-serif`; s -= 2; } while (ctx.measureText(text).width > maxW && s > 18);
    if (ctx.measureText(text).width <= maxW) return text;
    let t = text;
    while (t.length > 1 && ctx.measureText(t + "…").width > maxW) t = t.slice(0, -1);
    return t + "…";
  }
  function roundRect(ctx, x, y, w, hgt, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + hgt, r); ctx.arcTo(x + w, y + hgt, x, y + hgt, r);
    ctx.arcTo(x, y + hgt, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
  function drawCard(d) {
    const W = 1080, H = 1350, P = 72;
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const x = c.getContext("2d");
    const col = {
      bg: cssVar("--bg", "#0B0B0B"), surface: cssVar("--surface", "#131313"), s3: cssVar("--surface-3", "#222"),
      line: cssVar("--line", "#262626"), ink: cssVar("--ink", "#F2F2F4"), muted: cssVar("--muted", "#A8A8B2"),
      accent: cssVar("--green", "#FFB11B"), onAccent: cssVar("--on-accent", "#14110A"), good: cssVar("--good", "#4ADE80"),
      warn: cssVar("--warn", "#FDBA74"),
    };
    const font = (w, s) => `${w} ${s}px Inter, "Segoe UI", system-ui, sans-serif`;
    const i = d.info;
    x.fillStyle = col.bg; x.fillRect(0, 0, W, H);
    x.fillStyle = col.accent; x.fillRect(0, 0, W, 14);
    // Üst: marka
    x.textBaseline = "alphabetic";
    x.fillStyle = col.accent; x.font = font(800, 28); x.fillText("FOOTBALL NERDY", P, 92);
    x.fillStyle = col.muted; x.font = font(500, 24); x.textAlign = "right"; x.fillText("Scout kartı", W - P, 92); x.textAlign = "left";
    // Ad + alt bilgi
    const ovW = d.overall ? 220 : 0;
    x.fillStyle = col.ink;
    const name = fit(x, i.player_name || "", W - 2 * P - ovW - 24, 72, 800);
    x.fillText(name, P, 200);
    x.fillStyle = col.muted;
    const sub = fit(x, [i.team_name, i.league_name].filter(Boolean).join(" · "), W - 2 * P - ovW - 24, 32, 500);
    x.fillText(sub, P, 252);
    // Bilgi kutucukları
    const pills = [i.position, i.age ? `${i.age} yaş` : null, i.nationality, i.season_label, `${nf(i.minutes, "minutes") ?? 0} dk`].filter(Boolean);
    let px = P; x.font = font(600, 24);
    for (const p of pills) {
      const w = x.measureText(p).width + 36;
      if (px + w > W - P - ovW) break;
      x.fillStyle = col.surface; roundRect(x, px, 288, w, 48, 24); x.fill();
      x.strokeStyle = col.line; x.lineWidth = 2; x.stroke();
      x.fillStyle = col.ink; x.fillText(p, px + 18, 321);
      px += w + 12;
    }
    // Overall
    if (d.overall) {
      const ox = W - P - 200, oy = 132;
      x.fillStyle = col.accent; roundRect(x, ox, oy, 200, 204, 28); x.fill();
      x.fillStyle = col.onAccent; x.textAlign = "center";
      x.font = font(800, 104); x.fillText(String(Math.round(d.overall.overall)), ox + 100, oy + 124);
      x.font = font(700, 24); x.fillText("OVERALL", ox + 100, oy + 172);
      x.textAlign = "left";
    }
    // Statlar
    let y = 420;
    x.fillStyle = col.ink; x.font = font(700, 34); x.fillText("Öne çıkan statlar", P, y);
    x.fillStyle = col.muted; x.font = font(500, 22);
    x.fillText("Yüzdelik: kendi ligi ve mevkisinde kaç oyuncudan iyi (100 = en iyi)", P, y + 38);
    y += 86;
    const stats = cardStats(d);
    const rowH = 92, barX = P, barW = W - 2 * P;
    if (!stats.length) {
      x.fillStyle = col.muted; x.font = font(500, 28); x.fillText("Bu oyuncu için yüzdelik hesaplanamadı.", P, y + 40);
    }
    for (const s of stats) {
      x.fillStyle = col.ink; x.font = font(600, 28); x.fillText(fit(x, s.name, barW - 300, 28, 600), barX, y + 30);
      x.textAlign = "right";
      x.fillStyle = col.muted; x.font = font(500, 24);
      const pctLabel = `%${Math.round(s.pct)}`;
      x.font = font(800, 30); const pw = x.measureText(pctLabel).width;
      x.fillStyle = s.pct >= 90 ? col.good : col.ink; x.fillText(pctLabel, barX + barW, y + 30);
      if (s.val) { x.fillStyle = col.muted; x.font = font(500, 24); x.fillText(s.val, barX + barW - pw - 20, y + 30); }
      x.textAlign = "left";
      x.fillStyle = col.s3; roundRect(x, barX, y + 46, barW, 18, 9); x.fill();
      const fw = Math.max(18, barW * Math.max(0, Math.min(100, s.pct)) / 100);
      x.fillStyle = s.pct >= 90 ? col.good : col.accent; roundRect(x, barX, y + 46, fw, 18, 9); x.fill();
      y += rowH;
    }
    // Alt bilgi
    x.fillStyle = col.line; x.fillRect(P, H - 120, W - 2 * P, 2);
    x.fillStyle = col.muted; x.font = font(500, 22);
    const note = i.minutes_band ? `${i.minutes_band} dk oynadı: yüzdelikleri dikkatle oku. ` : "";
    x.fillText(fit(x, note + "Veri: API-Football · Football Nerdy", W - 2 * P - 220, 22, 500), P, H - 72);
    x.textAlign = "right"; x.fillText(new Date().toLocaleDateString("tr-TR"), W - P, H - 72); x.textAlign = "left";
    return c;
  }
  function downloadCard(d) {
    const c = drawCard(d);
    const slug = (d.info.player_name || "oyuncu").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i")
      .replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "oyuncu";
    c.toBlob((blob) => {
      const a = h("a", { href: URL.createObjectURL(blob), download: `${slug}-kart.png` });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    }, "image/png");
  }

  window.FNScout = { lists: () => LISTS, showWatch, showSimilar, profileExtras, similarTo, drawCard, isWatched: (pid) => WATCH.has(pid), reload: loadWatch };
  // Liste ekranındaki ★ işaretleri, izleme listesi yüklenince görünsün
  loadWatch().then(() => { if (WATCH.size && LAST && ["list", "filter"].includes(S.tab)) renderResults(LAST.res, LAST.q); });
})();
