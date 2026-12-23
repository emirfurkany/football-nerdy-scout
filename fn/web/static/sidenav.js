// Yan menü (soldan açılır) ve yan menüdeki sayfalar: Oyunlar, Hakkında, Ayarlar.
// app.js'teki yardımcıları (h, $, nf, setTab, quizCard, THEME_GROUPS, swatch, applyTheme, savedList) kullanır.
// Sunucudan gelen yazılar textContent ile basılır.
"use strict";

(() => {
  const menu = $("sidenav"), backdrop = $("sidenav-backdrop"), btn = $("menu-btn");

  // ---------------------------------------------------------------- aç / kapa
  // ---------------------------------------------------------------- alt menüler
  // Alt bölümü olan her başlığın yanında küçük bir ok var; oka basınca alt menü aşağı açılır.
  // Oyuncular'ın alt menüsü index.html'de sabit; diğerleri (izleme listeleri, taktik modları,
  // Hakkında ve Ayarlar bölümleri) menü her açıldığında güncel haliyle burada çizilir.
  function toggleSub(btnEl, on) {
    const box = $(btnEl.getAttribute("aria-controls"));
    if (on && box.dataset.dynamic) fillSub(box);
    box.hidden = !on;
    btnEl.setAttribute("aria-expanded", String(on));
    btnEl.setAttribute("aria-label", `${btnEl.dataset.title} alt menüsünü ${on ? "kapat" : "aç"}`);
  }
  const chevron = () => {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
    for (const [k, v] of Object.entries({ width: 14, height: 14, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
      "stroke-width": 2.5, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
    path.setAttribute("d", "M6 9l6 6 6-6"); svg.append(path);
    return svg;
  };
  // Bir bağlantıyı "başlık + ok + alt menü" haline getirir; build() alt menü öğelerini verir
  const SUBS = new Map();
  function addSub(linkId, key, title, build) {
    const link = $(linkId), boxId = key + "-sub";
    const toggle = h("button", { id: key + "-toggle", class: "sn-toggle", type: "button", "aria-expanded": "false",
      "aria-controls": boxId, "data-title": title, "aria-label": `${title} alt menüsünü aç` }, chevron());
    const row = h("div", { class: "sn-row" });
    link.replaceWith(row); row.append(link, toggle);
    const box = h("div", { id: boxId, class: "sn-sub", hidden: true, "data-dynamic": "1" });
    row.after(box);
    SUBS.set(boxId, build);
  }
  function fillSub(box) {
    box.replaceChildren(...SUBS.get(box.id)().map((it) => h("a", { href: "#", class: "sn-link" + (it.active ? " active" : "") + (it.sep ? " sep" : ""),
      "aria-current": it.active ? "true" : null, onclick: (e) => { e.preventDefault(); it.go(); } }, it.label)));
  }
  // Hakkında / Ayarlar: sayfayı açıp ilgili bölüme kaydırır (sayfa çizildikten sonra)
  let pendingScroll = null;
  const goSection = (tab, id) => () => { pendingScroll = id; if (S.tab === tab) scrollPending(); else setTab(tab); };
  function scrollPending() {
    const el = pendingScroll && $(pendingScroll);
    if (!el) return;
    pendingScroll = null;
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  addSub("nav-watch", "watch", "İzleme listesi", () => {
    const lists = window.FNScout?.lists?.() || [];
    const pick = (id) => () => { S.watchList = id; S.watchTag = null; save(); if (S.tab === "watch") window.FNScout?.showWatch(); else setTab("watch"); };
    const on = (id) => S.tab === "watch" && (S.watchList ?? null) === id;
    return [{ label: "Tümü", active: on(null), go: pick(null) },
      ...lists.map((l) => ({ label: `${l.name} (${l.count ?? 0})`, active: on(l.id), go: pick(l.id) }))];
  });
  addSub("nav-tactics", "tactics", "Taktik tahtası", () => {
    const st = window.FNTactics?.state?.() || {};
    const go = (patch) => () => { window.FNTactics?.set(patch); if (S.tab !== "tactics") setTab("tactics"); };
    const here = S.tab === "tactics";
    return [
      { label: "Serbest mod", active: here && st.src === "free", go: go({ src: "free" }) },
      { label: "Gerçek takımlar", active: here && st.src === "real", go: go({ src: "real" }) },
      ...(st.modes || []).map(([k, label], i) => ({ label, sep: i === 0, active: here && st.mode === k, go: go({ mode: k }) })),
    ];
  });
  const ABOUT_SECTIONS = [["veri", "Veri nereden geliyor?"], ["mevki", "7 mevki"], ["yuzdelik", "90 dakika ve yüzdelikler"],
    ["statlar", "Hesapladığımız statlar"], ["overall", "Overall puan"], ["katsayi", "Lig katsayıları"],
    ["listeler", "Oyuncu listeleri ve arama"], ["benzer", "Benzer oyuncu ve karşılaştırma"],
    ["roller", "Roller ve rozetler"], ["yaklasik", "Yaklaşık roller"], ["uyum", "Uyum puanı"],
    ["taktik", "Taktik tahtası"]];
  addSub("nav-about", "about", "Hakkında", () =>
    ABOUT_SECTIONS.map(([id, label]) => ({ label, go: goSection("about", "about-" + id) })));
  addSub("nav-settings", "settings", "Ayarlar", () => [
    { label: "Hesap", go: goSection("settings", "settings-account") },
    { label: "Görünüm", go: goSection("settings", "settings-look") },
    { label: "Bu bilgisayarda kayıtlı", go: goSection("settings", "settings-local") }]);

  menu.addEventListener("click", (e) => {
    const t = e.target.closest(".sn-toggle");
    if (t) toggleSub(t, $(t.getAttribute("aria-controls")).hidden);
  });

  function open() {
    // Açık alt menüler güncel haliyle çizilir; bulunulan ekranın alt menüsü açık gelir
    for (const t of menu.querySelectorAll(".sn-toggle")) {
      const box = $(t.getAttribute("aria-controls"));
      if (box.dataset.dynamic) fillSub(box);
      if (box.querySelector(".sn-link.active")) toggleSub(t, true);
      else if (!box.hidden) toggleSub(t, true);
    }
    menu.hidden = false; backdrop.hidden = false;
    requestAnimationFrame(() => { menu.classList.add("open"); backdrop.classList.add("open"); });
    btn.setAttribute("aria-expanded", "true");
    (menu.querySelector(".sn-link.active") || menu.querySelector(".sn-link"))?.focus();
  }
  function close(returnFocus) {
    if (menu.hidden) return;
    menu.classList.remove("open"); backdrop.classList.remove("open");
    btn.setAttribute("aria-expanded", "false");
    setTimeout(() => { if (!menu.classList.contains("open")) { menu.hidden = true; backdrop.hidden = true; } }, 200);
    if (returnFocus) btn.focus();
  }
  btn.addEventListener("click", () => (menu.hidden ? open() : close(true)));
  $("menu-close").addEventListener("click", () => close(true));
  backdrop.addEventListener("click", () => close(true));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) close(true); });
  // Menüdeki bir bağlantıya tıklanınca menü kapanır (sayfa değişmese bile, ör. veri yokken)
  menu.addEventListener("click", (e) => { if (e.target.closest("a.sn-link")) close(false); });

  // Üst çubuktaki konum yazısı: "Veri havuzu · Oyuncular" gibi
  const CRUMB = {
    list: ["Veri havuzu", "Oyuncular"], filter: ["Veri havuzu", "Oyuncular"], similar: ["Veri havuzu", "Oyuncular"],
    watch: ["Veri havuzu", "İzleme listesi"], compare: ["Veri havuzu", "Karşılaştırma"], history: ["Veri havuzu", "Arama geçmişi"],
    tactics: ["Taktik", "Taktik tahtası"], squad: ["Oyunlar", "Kadro kurucu"], games: ["Oyunlar", "Günün sorusu"],
    about: ["Hakkında"], settings: ["Ayarlar"],
  };
  function onTab(tab) {
    close(false);
    $("crumb").textContent = (CRUMB[tab] || []).join(" · ");
  }

  // ---------------------------------------------------------------- sayfalar
  const json = (url) => fetch(url).then((r) => (r.ok ? r.json() : Promise.reject(r)));
  const card = (title, ...kids) => h("section", { class: "card about-card" }, h("h2", { text: title }), ...kids);
  const p = (text, cls) => h("p", { class: cls || null, text });
  const soon = () => h("span", { class: "soon-chip", text: "çok yakında" });
  const fmt = (v, d = 2) => new Intl.NumberFormat("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d }).format(v);
  const pct = (v) => "%" + Math.round(v * 100);

  function show(tab) {
    if (tab === "squad") window.FNSquad?.show();
    else if (tab === "games") showGames();
    else if (tab === "about") showAbout();
    else if (tab === "settings") showSettings();
  }

  function showGames() {
    $("games-body").replaceChildren(
      card("Kadro kurucu", p("Bir diziliş seç, sistemdeki oyunculardan kendi ilk 11'ini kur."),
        h("div", { class: "soon-row" }, h("button", { class: "primary", type: "button", onclick: () => setTab("squad") }, "Kadronu kur"))),
      quizCard(),
      card("Yeni oyunlar", p("Kadro tahmini, kariyer yolundan oyuncu bulma gibi küçük futbol oyunları zamanla burada olacak."),
        h("div", { class: "soon-row" }, soon())));
  }

  // ---- Hakkında
  let ABOUT = null;
  async function showAbout() {
    const body = $("about-body");
    if (!ABOUT) {
      body.replaceChildren(p("Yükleniyor...", "muted"));
      try { ABOUT = await json("/api/about"); } catch { body.replaceChildren(p("Bilgiler yüklenemedi.", "muted")); return; }
    }
    const a = ABOUT, ov = a.overall;
    const sections = [
      ["veri", "Veri nereden geliyor?", aboutData(a)],
      ["mevki", "7 mevki nasıl bulunuyor?", aboutPositions(a.positions)],
      ["yuzdelik", "90 dakika başına ve yüzdelikler", aboutPercentile(a)],
      ["statlar", "Bizim hesapladığımız statlar", aboutDerived(a)],
      ["overall", "Overall puan", aboutOverall(ov, a)],
      ["katsayi", "Lig katsayıları", aboutLeagues(a, ov)],
      ["listeler", "Oyuncu listeleri ve arama", aboutLists(a)],
      ["benzer", "Benzer oyuncu ve karşılaştırma", aboutSimilar(a)],
      ["roller", "Roller ve rozetler", aboutRoles(a.roles)],
      ["yaklasik", "Yaklaşık roller: hangi statı nasıl tahmin ediyoruz?", aboutApprox(a.roles.approx)],
      ["uyum", "Uyum puanı", aboutFit(a.fit, a)],
      ["taktik", "Taktik tahtası", aboutTactics()],
    ];
    const toc = h("nav", { class: "about-toc", "aria-label": "Bu sayfada" },
      sections.map(([id, title]) => h("a", { href: "#about-" + id, text: title, onclick: (e) => {
        e.preventDefault(); $("about-" + id).scrollIntoView({ behavior: "smooth", block: "start" }); } })));
    body.replaceChildren(toc, ...sections.map(([id, title, kids]) => {
      const c = card(title, ...kids); c.id = "about-" + id; return c;
    }));
    scrollPending();
  }

  function aboutData(a) {
    const f = a.fetch, skipped = [2022, 2023, 2024].filter((y) => !f.plan.includes(y));
    const src = Object.entries(a.stats.sources).map(([k, n]) => `${k}: ${n}`).join(" · ");
    return [
      p(`Oyuncu istatistikleri API-Football'dan geliyor. Ücretsiz planda günde 100 istek hakkı var, biz ${f.budget} tanesini kullanıyoruz. Bu yüzden ${a.leagues.length} ligin verisi bilgisayar açıkken parça parça çekiliyor: görev saatte bir çalışır, günlük hak bitince ertesi günü bekler.`),
      p(`Sezonlar: ücretsiz plan 2022, 2023 ve 2024 sezonlarını veriyor, daha yenisini vermiyor. Sistemde şu an ${f.seasons.length ? f.seasons.join(", ") + " var" : "henüz sezon yok"}. Çekme sırası yeniden eskiye: ${f.plan.join(", sonra ")}. Bir sezonun bütün işleri bitmeden sonrakine geçilmez (Güney Amerika ligleri ve Norveç'te sezon takvim yılıdır). ${skipped.length ? skipped.join(", ") + " şimdilik sırada yok. " : ""}Bir sezonun ${a.leagues.length} lig için tamamlanması 3-4 hafta sürüyor: oyuncu sayfaları yaklaşık 2 hafta, kalabalık kadroların maç kadrolarından tamamlanması kalan süre. Eski sezonun bir ligi, takımlarının oyuncu sayfaları tamamlanana kadar siteye girmez; yarım veri yüzdelikleri ve overall'ı bozmasın diye.`),
      p(`Stat kataloğunda ${a.stats.total} stat var. Kaynağa göre: ${src}. Ücretli kaynaklara (Sportmonks, Opta/StatsBomb/Wyscout) ait statlar katalogda hazır bekliyor; veri gelene kadar hücreleri boş ("—") kalır.`),
      p("Kaynağın hatalı verdiği bazı statlar (pas isabeti, çalımlanma, kazanılan penaltı) katalogdan çıkarılmadı ama boş gösterilir. Yanlış sayı göstermektense boş bırakmak tercih edildi.", "muted small"),
      h("h3", { text: "Veriyi nasıl temizliyoruz?" }),
      h("ul", { class: "about-steps" },
        h("li", {}, h("b", { text: "İki takımda görünen kopya: " }), "Kaynak bazen aynı lig içinde transfer olan oyuncunun statlarını iki takımına birden yazıyor. Pas, ikili mücadele, şut gibi sayılar birebir aynıysa satır kopya sayılır ve bir kez alınır. Doğru takım oyuncunun transfer geçmişinden bulunur: 1 Ekim'de (takvim yılıyla oynanan liglerde 15 Haziran'da) hangi kulüpteyse o. Geçmişi henüz çekilmediyse en çok dakikalı satır kalır. Profilde bununla ilgili not çıkar."),
        h("li", {}, h("b", { text: "Gerçekten iki takımda oynayan: " }), "Statları farklıysa iki dönem de gerçektir. Aynı ligdeyse toplanıp tek satır olur ve iki takımın adı da yazar; farklı liglerdeyse her lig için ayrı satır olur."),
        h("li", {}, h("b", { text: "Boş gelen stat: " }), "Kaynak 0 olan sayıları çoğu zaman boş gönderiyor. Oyuncu süre aldıysa ve o stat o ligde başka oyunculara geliyorsa boş sayım 0 kabul edilir. Stat o ligde hiç gelmiyorsa boş kalır."),
        h("li", {}, h("b", { text: "Kalabalık kadrolar: " }), `Ücretsiz plan takım başına en fazla ${f.max_players} oyuncu veriyor. Kadrosu bundan uzun takımlarda sezona yayılmış ${f.fill_fixtures} maçın kadrosuna bakılır; en az ${f.fill_min} maçta kadroda olup bizde olmayan oyuncular tek tek çekilir. Bu adım takım sayfaları bittikten sonra çalışır.`)),
    ];
  }

  function aboutPositions(m) {
    return [
      p(`Site ${m.names.length} mevki kullanır: ${m.names.join(", ")}. API-Football oyuncu verisinde sadece 4 grup (kaleci, defans, orta saha, forvet) olduğu için ayrıntılı mevkiyi başka yerden buluyoruz. Aşağıdaki sırayla ilk bulunan geçerli olur:`),
      h("ol", { class: "about-steps" },
        h("li", {}, h("b", { text: "O sezon oynadığı yer: " }), `açık transfermarkt-datasets veri setindeki maç kadrolarında oyuncunun ilk 11'de en çok başladığı mevki (en az ${m.min_starts} maç).`),
        h("li", {}, h("b", { text: "Maç kadrosundaki dizilişi: " }), `API-Football maç kadrolarındaki yeri (en az ${m.min_lineups} maç).`),
        h("li", {}, h("b", { text: "Genel mevkisi: " }), "aynı veri setindeki profil mevkisi."),
        h("li", {}, h("b", { text: "Hiçbiri yoksa: " }), "4'lü grubu kalır (ör. \"Defans\"). Mevkisini tahmin etmiyoruz; yüzdelikleri ve overall puanı grubunun tamamına göre hesaplanır.")),
      p("Birkaç mevkide oynayan oyuncu: her sezon için tek mevki seçilir, en çok başladığı yer. Eşitlik varsa genel mevkisi onlardan biriyse o alınır. Yüzdelikler, overall, benzer oyuncu ve uyum puanındaki mevki payı sadece bu mevkiye göre hesaplanır; maçları mevkilere bölünmez. Rol etiketinde ise oynadığı diğer yerler de hesaba katılır (\"Yaklaşık roller\" bölümü). Mevkilere göre maç sayıları profilde yazar."),
      p("Kenar orta sahalar üçlü ya da beşli savunmada Bek (kanat bek), diğer dizilişlerde Kanat sayılır. 10 numaralar Merkez OS, ikinci forvetler Santrafor içindedir. Oyuncular iki kaynak arasında doğum tarihi ve isimle eşleştirilir. Hangi yolun kullanıldığı oyuncu profilinde yazar.", "muted small"),
    ];
  }

  function aboutPercentile(a) {
    const m = a.percentile.min_minutes;
    return [
      p("90 dakika başına değer = toplam / oynanan dakika × 90. Az oynayan ile çok oynayan oyuncuyu aynı ölçekte kıyaslamak için kullanılır. Oranlar (ör. şut isabeti %) zaten süreden bağımsız olduğu için 90 dakika hali yoktur."),
      p(`"En iyi %X": oyuncunun o statta kıyas havuzundaki yeri. En iyi %5, havuzdaki oyuncuların %95'inden iyi demek. Havuz, aynı lig, aynı sezon ve (seçime göre) aynı mevkide en az ${m} dakika oynayan oyunculardır.`),
      p(`${m} dakikanın altındaki oyuncular havuza girmez ama yüzdelikleri bu havuza göre hesaplanıp gösterilir; yanlarında süre sınıfı uyarısı çıkar (${a.percentile.bands.join(", ")} dk). Az sürede bir iki iyi maç sayıları şişirebilir, bu yüzden dikkatle okunmalı.`),
      p(`Eşitlik: aynı değerdeki oyuncular eşitliğin ortasındaki sırayı paylaşır. Örneğin 12 kişilik havuzda 11 kişi 0, biri 1 ise 0 olanlar 2. değil 7. sayılır. Havuzun en az %${a.percentile.tie_warn}'si aynı değerdeyse "çoğunluk aynı değerde" uyarısı çıkar, çünkü o statta yüzdelik ayırt edici değildir.`),
      p('Kıyas seçimi: "Mevkisinde sıra dışı" oyuncuyu sadece kendi mevkisindekilerle, "Mutlak en iyi" ise mevki ayırmadan herkesle kıyaslar. Filtre ekranında havuz olarak seçili liglerin tamamını ya da başka bir lig grubunu da seçebilirsin.'),
    ];
  }

  function aboutDerived(a) {
    const rows = a.stats.derived.map((d) => h("tr", {},
      h("td", { text: d.name }), h("td", { class: "muted", text: d.category }),
      h("td", { text: d.formula || d.note || "—" }),
      h("td", { class: "muted small", text: [d.min_den ? `Payda ${d.min_den} altındaysa boş kalır.` : "", d.formula ? d.note : ""].filter(Boolean).join(" ") })));
    return [
      p("Kaynaktaki ham sayılardan bu statları biz türetiyoruz. Oranlarda payda çok küçükse (ör. 3 şuttan 2 gol) yanıltıcı olmasın diye değer boş bırakılır."),
      h("div", { class: "tablebox" }, h("table", { class: "t about-t" },
        h("thead", {}, h("tr", {}, ["Stat", "Grup", "Hesap", "Not"].map((t) => h("th", { text: t })))),
        h("tbody", {}, rows))),
    ];
  }

  function weightTable(table, sign = "%") {
    return h("div", { class: "about-weights" }, Object.entries(table).map(([pos, list]) =>
      h("div", { class: "aw" }, h("h4", { text: pos }),
        h("ul", {}, list.map((x) => h("li", {}, h("span", { text: x.name }), h("b", { text: sign + x.weight })))))));
  }

  function aboutOverall(ov, a) {
    const [w1, w2] = ov.season_weights;
    return [
      p("Overall, oyuncunun kendi mevkisinde ne kadar iyi olduğunu ve oynadığı ligin gücünü birleştiren 0-100 arası bir puandır. Oyuncu profilinde puanın dökümü stat stat görünür."),
      h("ol", { class: "about-steps" },
        h("li", {}, h("b", { text: "Mevki puanı: " }), "oyuncunun kendi ligi, sezonu ve mevkisindeki yüzdelik puanlarının, aşağıdaki mevki tablosundaki ağırlıklarla ortalaması. Yüzdelik puanı = 100 × (havuzdaki oyuncu sayısı − sıra + 0,5) / havuzdaki oyuncu sayısı. Yarım pay oyuncunun kendisi içindir; olmasa az oyunculu mevkilerde herkesin puanı düşük çıkardı (8 kişilik havuzun birincisi 93,8 alır, yarım pay olmasa 87,5 alırdı). Aynı değerdeki oyuncular ortadaki yeri paylaşır. Boş stat varsa onun ağırlığı diğerlerine dağıtılır; tablonun yarısından azı doluysa puan verilmez."),
        h("li", {}, h("b", { text: "Güçlü yan bonusu: " }), `tablodaki her stat için en iyi %${ov.bonus_top}'daysa +1, en fazla +${ov.bonus_max}.`),
        h("li", {}, h("b", { text: "Süre güveni: " }), `g = dakika / ${a.percentile.min_minutes} (en fazla 1). Az oynayanın puanı 50'ye doğru çekilir: 50 + (mevki puanı + bonus − 50) × g.`),
        h("li", {}, h("b", { text: "Lig çarpanı: " }), `${fmt(1 - ov.league_effect, 1)} + ${fmt(ov.league_effect, 1)} × lig katsayısı. Premier Lig'de çarpan 1, katsayısı düşük liglerde puan biraz aşağı iner. ${fmt(ov.league_effect, 1)} "lig etkisinin gücü"dür; katsayıyı doğrudan çarpmak çok sert sonuç veriyordu.`),
        h("li", {}, h("b", { text: "İki sezon: " }), `önceki sezon da varsa ${Math.round(w1 * 3)}/3 bu sezon, ${Math.round(w2 * 3)}/3 önceki sezon ağırlıkla birleştirilir (her sezonun ağırlığı süre güveniyle çarpılır). Önceki sezonda birden çok ligde oynadıysa en çok dakikalı satırı alınır.${a.fetch.seasons.length === 1 ? ` Şu an sistemde sadece ${a.fetch.seasons[0]} olduğu için bu adım henüz devreye girmiyor.` : ""}`)),
      p(`Mevki tabloları iki tane: "Temel" bugün elimizdeki statlarla çalışır. Ücretli statlar gelince "Tam veri" tablosu kullanılır: bir ligde tablonun ağırlığının ${pct(ov.full_coverage)}'i, oyuncuların en az ${pct(ov.full_coverage)}'inde dolu statlardan oluşuyorsa o ligde tam tabloya geçilir.`),
      h("h3", { text: "Temel tablo (şu an kullanılan)" }), weightTable(ov.basic),
      h("details", { class: "about-more" }, h("summary", { text: "Ayrıntılı mevkisi bilinmeyenlerin tablosu" }), weightTable(ov.groups)),
      h("details", { class: "about-more" }, h("summary", { text: "Tam veri tablosu (ücretli statlar gelince)" }), weightTable(ov.full)),
    ];
  }

  function aboutLeagues(a, ov) {
    const rows = a.leagues.map((l, i) => h("tr", {},
      h("td", { class: "muted", text: String(i + 1) }),
      h("td", { text: `${l.country} · ${l.name}` }), h("td", { class: "muted", text: l.tier === 1 ? "1. lig" : "2. lig" }),
      h("td", { class: "num" }, h("span", { class: "coefbar", style: `--w:${Math.round(l.coef * 100)}%` }, fmt(l.coef))),
      h("td", { class: "num", text: "×" + fmt(l.mult, 3) })));
    return [
      p("Lig katsayısı, ligin gücünü Premier Lig = 1,00 ölçeğinde gösterir. Avrupa 1. ligleri için UEFA ülke katsayısının son 5 yılı kullanıldı. Güney Amerika ligleri ve 2. ligler için UEFA verisi olmadığından, Global Football Rankings lig puanları UEFA ölçeğine çevrilerek tahmin edildi (Brezilya elle 0,56'ya çekildi)."),
      p(`Katsayı overall'a doğrudan girmez, yumuşatılmış çarpan olarak girer: çarpan = ${fmt(1 - ov.league_effect, 1)} + ${fmt(ov.league_effect, 1)} × katsayı. Benzer oyuncu ekranındaki "daha düşük katsayılı ligler" seçeneği de bu katsayıları kullanır.`),
      h("div", { class: "tablebox" }, h("table", { class: "t about-t" },
        h("thead", {}, h("tr", {}, ["#", "Lig", "Seviye", "Katsayı", "Overall çarpanı"].map((t) => h("th", { text: t })))),
        h("tbody", {}, rows))),
    ];
  }

  // Oyuncular tablosu, ana sayfa listeleri ve isim arama
  function aboutLists(a) {
    const m = a.percentile.min_minutes;
    return [
      h("ul", { class: "about-steps" },
        h("li", {}, h("b", { text: "Birleşik puan: " }), "Oyuncular tablosunda birkaç statı birlikte sıralamak için kullanılır. Birimler farklı olduğu için ham sayılar toplanmaz: 100 − seçilen statlardaki \"en iyi %X\" değerlerinin ortalaması. Her stat eşit ağırlıktadır. Örneğin en iyi %10, %20 ve %30 olan oyuncu 80 alır. Seçilen statlardan biri bile boşsa puan verilmez."),
        h("li", {}, h("b", { text: "Ana sayfadaki listeler: " }), `${a.home.join(", ")}. En son sezonda en az ${m} dakika oynayanlar, bütün ligler birlikte, lig çarpanı dahil overall puanına göre sıralanır.`),
        h("li", {}, h("b", { text: "Rol etiketi ve rozet sütunları: " }), "O satırdaki sezonun etiketini gösterir. Etikete göre süzerken oyuncunun ana rolüne, ikinci rolüne ve rozetlerine bakılır."),
        h("li", {}, h("b", { text: "İsim arama: " }), "Aksan, büyük-küçük harf ve Türkçe harf farkı önemsizdir. Yazım hatasında benzer adlar önerilir: 5 harfli kelimede 1, daha uzununda 2 harf hataya kadar. Daha kısa kelimeler aynen geçmelidir.")),
    ];
  }

  function aboutTactics() {
    return [
      p("\"Gerçek takımlar\" modunda takım seçince ilk 11 kendiliğinden kurulur. Dizilişteki her yere, sırayla, o mevkide en çok ilk 11'de başlayan oyuncu konur. O mevkide kimse kalmadıysa aynı gruptan (ör. defans), o da yoksa kalanlardan biri seçilir; kaleci başka yere ancak başka oyuncu kalmadıysa yazılır."),
      p("Yedekler: kalanlardan maç kadrosuna en çok yazılan 11 oyuncu, varsa biri kaleci. Diğerleri rezervde durur. Hepsini elle değiştirebilirsin."),
      p("Forma numaraları gerçek değildir, sırayla verilir. Kadro kaynaktaki takım kayıtlarından geldiği için, kaynağın kopyaladığı bir transfer oyuncusu burada iki takımda birden görünebilir. Takımın verisi eksikse tahtanın üstünde uyarı çıkar.", "muted small"),
    ];
  }

  function aboutSimilar(a) {
    return [
      p("Benzer oyuncu: her stat, aynı sezon ve mevkide tüm liglerin ortak havuzunda (en az 900 dk) yüzdeliğe çevrilir. İki oyuncunun yüzdelikleri arasındaki farkların ağırlıklı ortalaması \"fark\"tır; benzerlik = 100 − fark. Lig gücü benzerliğe girmez."),
      p(`Karşılaştırılan oyuncuda bazı statlar boşsa ağırlıkları kalanlara dağıtılır; ağırlığın en az ${pct(a.similar.min_coverage)}'ı dolu değilse oyuncu listeye girmez. Mevkiye göre statlar ve ağırlıkları aşağıda: 3, 1'in üç katı etkili demek. Ücretli statlar gelirse overall'ın tam tablosundakiler de 1 ağırlıkla eklenir.`),
      h("details", { class: "about-more" }, h("summary", { text: "Benzerlikte kullanılan statlar ve ağırlıkları" }), weightTable(a.similar.weights, "×")),
      p("Karşılaştırma: en fazla 3 oyuncu yan yana. Yüzdelik havuzu \"Kendi ligi\" (her oyuncu kendi ligine göre) ya da \"Tüm ligler\" (hepsi tek havuzda) seçilebilir. Bir statta yüzdelik farkı en az 3 puansa önde olan işaretlenir."),
    ];
  }

  // Rol ve rozet etiketleri (fn/roles.py): yöntem, mevki mevki roller, rozetler
  function refText(x) {
    if (x.ref === null) return "veriyle ayarlanacak";
    const n = fmt(x.ref, Number.isInteger(x.ref) ? 0 : (x.ref < 1 ? 2 : 1));
    const v = x.unit === "pct" ? "%" + n : x.unit === "meters" ? n + " m" : n;
    return v + (x.per90 ? " / 90 dk" : x.total ? " (sezon)" : "");
  }
  function itemTable(items) {
    return h("div", { class: "tablebox" }, h("table", { class: "t about-t role-t" },
      h("thead", {}, h("tr", {}, ["Stat", "Ağırlık", "100 puan", "Kaynak"].map((t) => h("th", { text: t })))),
      h("tbody", {}, items.map((x) => h("tr", {},
        h("td", {}, x.name, x.inverse ? h("span", { class: "muted small", text: " (az olması iyi)" }) : null),
        h("td", { class: "num" }, h("b", { text: "%" + x.weight })),
        h("td", { class: "num", text: (x.inverse && x.ref !== null ? "≤ " : "") + refText(x) }),
        h("td", { class: "muted small", text: x.source }))))));
  }
  function aboutRoles(r) {
    const m = r.method;
    const nRoles = r.positions.reduce((s, x) => s + x.roles.length, 0);
    return [
      p(`Her oyuncuya mevkisine göre bir rol (ör. "Sprinter kanat", "Denge stoperi") ve rolden bağımsız rozetler (ör. "Presçi") verilir. Şu an ${nRoles} rol ve ${r.badges.length} rozet tanımlı. Rolleri ayıran statların çoğu (sprint, progresif pas, hat kıran pas, ortalama pozisyon...) ücretli kaynaklardan gelecek; o veriler gelene kadar roller eldeki statlardan yaklaşık hesaplanıyor (aşağıdaki "Yaklaşık roller" bölümü). Rozetler tahmin edilmez, sadece gerçek statı elimizde olan rozetler verilir.`),
      p("Etiketler oyuncuyu başka oyuncularla kıyaslayarak değil, kendi statlarına bakarak verilir: \"bu oyuncu en çok neye benziyor?\""),
      h("ol", { class: "about-steps" },
        h("li", {}, h("b", { text: "Stat puanı: " }), "Her statın sabit bir referans değeri var. Referansa ulaşan oyuncu o statta 100 puan alır, yarısında 50; referansın üstü 100'de kalır, eksi değer 0 sayılır. Az olması iyi olan statlarda (ör. çalımlanma) referans ve altı 100 puan, referansın 2 katı ve üstü 0 puan."),
        h("li", {}, h("b", { text: "Rol puanı: " }), `Rolün statlarındaki puanların ağırlıklı ortalaması (ağırlıklar toplamı %100). Verisi olmayan statın ağırlığı diğerlerine dağıtılır; ağırlığın %${Math.round(m.min_coverage * 100)}'inden azı hesaplanabiliyorsa rol puanı verilmez.`),
        h("li", {}, h("b", { text: "Rol: " }), `Oyuncunun kendi mevkisindeki en yüksek puanlı rol. İkinci rol ${m.hybrid_gap} puandan az gerideyse ikisi birlikte yazılır (hibrit, ör. "Sprinter kanat / Oyun kurucu kanat").`),
        h("li", {}, h("b", { text: "Sezon ve kariyer rolü: " }), `Sezon rolü seçili sezonun statlarıyla hesaplanır. Kariyer rolü için oyuncunun o mevkide sayıldığı bütün sezonlar toplanıp 90 dakikaya çevrilir (en az ${m.career_min_seasons} sezon ve ${fmt(m.career_min_minutes, 0)} dk). Rozetler de ikisi için ayrı verilir. İkisi farklıysa "farklı kullanılıyor" işareti çıkar: oyuncu kariyeri boyunca bir tipken takımı onu başka bir rolde kullanıyor olabilir.`),
        h("li", {}, h("b", { text: "Süre: " }), `Sezon rolü için en az ${m.min_minutes} dk. ${m.low_minutes}-${m.min_minutes} dk arası oyuncular rolü "az süre" uyarısıyla alır, daha azına rol verilmez.`),
        h("li", {}, h("b", { text: "Rozetler: " }), `Rolle aynı puanlama, ama en yüksek olan kazanmaz: puan ${m.badge_min} ve üstüyse rozet verilir. Oyuncu hiç almayabilir ya da birkaç tane alabilir. Bazı rozetlerde referanslar mevkiye göre ayrıdır.`)),
      p("Lig gücü katsayısı rollere katılmaz: rol, oyuncunun kendi stat dengesinden belirlenir. Yakın sezonlara ek ağırlık verilmez.", "muted small"),
      h("h3", { text: "Pozisyon statları" }),
      p("Ortalama pozisyon, oyuncunun topa dokunduğu ve savunma yaptığı yerlerden hesaplanır. Takımın önde ya da geride oynaması sonucu bozmasın diye sahaya göre değil, takımın kendi düzenine göre ölçülür. Göreli derinlik: ortalama pozisyonun takımın stoperlerinden kaç metre önde olduğu (stoperlerde partner stopere göre). Pozisyon yayılımı: sahada kaplanan alan (ısı haritasının genişliği). Genişlik: ortalama pozisyonun sahanın orta ekseninden yana uzaklığı."),
      p("Oyuncu kendi mevkisinin rolleriyle puanlanır. Ayrıntılı mevkisi henüz bilinmeyen oyuncu (ör. sadece \"Defans\") grubundaki bütün rollerle puanlanır (stoper ve bek) ve en yüksek puanlı rol kazanır. Yaklaşık hesapta bu oyunculara rol verilmez.", "muted small"),
      p("Aşağıdaki \"100 puan\" değerleri gerçek statlar içindir. Yaklaşık hesabın kendi 100 puan değerleri \"Yaklaşık roller\" bölümünde.", "muted small"),
      h("h3", { text: "Roller" }),
      ...r.positions.map((pos) => h("details", { class: "about-more role-pos" },
        h("summary", { text: `${pos.detail} (${pos.roles.length} rol)` }),
        ...pos.roles.map((role) => h("div", { class: "role-def" },
          h("h4", { text: role.name }), p(role.description, "muted"), itemTable(role.items))))),
      h("h3", { text: "Rozetler" }),
      h("details", { class: "about-more role-pos" }, h("summary", { text: `Bütün rozetler (${r.badges.length})` }),
        ...r.badges.map((b) => h("div", { class: "role-def" },
          h("h4", {}, b.name, b.warning ? h("span", { class: "soon-chip", text: "uyarı" }) : null),
          p(b.description, "muted"),
          p([b.details.length === 7 ? "Her mevki" : b.details.join(", "),
            b.exclude_roles.length ? `(${b.exclude_roles.join(", ")} hariç)` : "",
            b.requires.map((q) => `· şart: sezonda en az ${q.min} ${q.name.toLocaleLowerCase("tr")}`).join(" "),
            b.by_position ? "· referanslar mevkiye göre ayrı" : ""].filter(Boolean).join(" "), "small"),
          itemTable(b.items)))),
    ];
  }

  // Yaklaşık roller (fn/approx.py): eksik statların formülleri, güvenilirlikleri ve referansları
  const fitWord = (r) => (r >= 0.8 ? "iyi" : r >= 0.6 ? "orta" : "zayıf");
  function formulaText(x) {
    if (x.kind === "hesap") return x.formula;
    if (x.kind === "gercek") return "Elimizdeki stat, olduğu gibi";
    if (x.kind === "yok") return "Tahmin edilemiyor, ağırlığı rolün diğer statlarına dağıtılıyor";
    const num = (v) => new Intl.NumberFormat("tr-TR", { maximumSignificantDigits: 3 }).format(Math.abs(v));
    return (x.intercept < 0 ? "−" : "") + num(x.intercept)
      + x.terms.map((t) => ` ${t.coef < 0 ? "−" : "+"} ${num(t.coef)} × ${t.name.toLocaleLowerCase("tr")}`).join("");
  }
  // Kaleci rolleri (fn/keepers.py): tahmin değil, ölçülmüş statlar; 0 ve 100 puan değerleri
  function aboutKeepers(k) {
    const val = (s, v) => refText({ ...s, ref: v });
    return [
      h("h3", { text: "Kaleciler" }),
      p("Kaleci rollerini ayıran statlar (kesilen orta, ceza sahası dışı müdahale, kısa kale vuruşu...) eldeki statlardan tahmin edilemiyor. Bu yüzden kalecilerde formül kullanmıyoruz: 5 büyük ligin kaleciler için ölçülmüş statlarını kullanıyoruz. Diğer liglerdeki kalecilere ve ölçümü olmayanlara rol verilmez."),
      h("ul", { class: "about-steps" },
        h("li", {}, h("b", { text: "Neden yaklaşık: " }), `Ölçümler Premier Lig'de 2024/25'in tamamını, öteki 4 ligde sadece ilk 5-9 haftasını kapsıyor (pas sayıları hariç). Bu yüzden önceki iki sezon da katılıyor: ağırlıklar ${k.weights.map((w) => fmt(w)).join(" / ")}, başka takımdaki sezonun ağırlığı ayrıca ${fmt(k.other_team)} ile çarpılıyor. Ölçülmüş süre en az ${k.min_minutes} dk olmalı.`),
        h("li", {}, h("b", { text: "Puan: " }), "Her statta en zayıf %10'un sınırı 0, en iyi %10'un sınırı 100 puan. Böyle olmasa kurtarış yüzdesi gibi dar aralıklı statlar neredeyse herkese yüksek puan verirdi. Rollerin ağırlıkları değişmedi."),
        h("li", {}, h("b", { text: "Libero kalecisi: " }), `Bu rolün statlarının yarısı elimizde olmadığı için puanı kolay yükseliyor. Bu yüzden ana rol olması için en az ${k.min_sweeper} puan gerekir; altındaysa ana rol sıradaki en yüksek puanlı roldür.`),
        h("li", {}, h("b", { text: "Ne kadar güvenilir: " }), `Aynı takımda kalan bir kalecinin önceki iki sezonundan çıkan ana rol, sonraki sezonunkiyle %${k.repeat.same} aynı (rastgele olsa %${k.repeat.chance}); %${k.repeat.either}'inde ana ya da ikinci rol olarak tutuyor. En oturmuş rol "Oyun kurucu kaleci", en oynak rol "Çizgi kalecisi".`),
        h("li", {}, h("b", { text: "Ölçümü olmayan statlar: " }), k.missing.join(", ") + ". Ağırlıkları rolün diğer statlarına dağıtılıyor. Ceza sahası içindeki kurtarış, toplam kurtarışın %60'ı sayılıyor.")),
      h("details", { class: "about-more role-pos" }, h("summary", { text: `Kaleci statları (${k.stats.length})` }),
        h("div", { class: "tablebox" }, h("table", { class: "t about-t" },
          h("thead", {}, h("tr", {}, ["Stat", "Roller ve ağırlıkları", "0 puan", "100 puan"].map((t) => h("th", { scope: "col", text: t })))),
          h("tbody", {}, k.stats.map((s) => h("tr", {},
            h("td", {}, s.name, s.inverse ? h("span", { class: "muted small", text: " (az olması iyi)" }) : null),
            h("td", { text: s.roles.join(", ") }),
            h("td", { class: "num", text: val(s, s.zero) }), h("td", { class: "num", text: val(s, s.ref) }))))))),
      p("Kaleci verisi: FBref (worldfootballR veri dosyaları). Sadece yerel deneme için; site herkese açılmadan lisanslı kaynakla değişecek.", "muted small"),
    ];
  }
  function aboutApprox(x) {
    const KIND = { hesap: "Hesap", tahmin: "Tahmin", gercek: "Gerçek", yok: "Yok" };
    const n = (kind) => new Set(x.positions.flatMap((q) => q.stats.filter((s) => s.kind === kind).map((s) => s.name))).size;
    const [all, ...rest] = x.accuracy;
    return [
      p("Bu etiketler tam doğru değildir. Rolleri ayıran statların çoğu elimizde olmadığı için onları API-Football statlarından tahmin ediyoruz. Rollerin tanımı, ağırlıkları ve puanlaması değişmiyor. Gerçek statlar gelince tahminin yerini onlar alacak.", "approx-note"),
      h("ol", { class: "about-steps" },
        h("li", {}, h("b", { text: "Formüller nereden geldi: " }), "Eksik statların gerçeği StatsBomb'un açık verisinde var: 2015/16 sezonu, 4 büyük lig, en az 900 dakika oynayanlar. Orada, API-Football'da da olan statlardan eksik statı en iyi veren doğrusal formülü her mevki için ayrı hesapladık (en çok 4 stat). Katsayılar elle seçilmedi, tahminle gerçek arasındaki farkı en aza indiren sayılardır. Sonra sayılar API-Football ölçeğine çevrildi."),
        h("li", {}, h("b", { text: "Hesaplanan stat: " }), "Kazanılan hava topu tahmin değildir. Kazanılan ikili mücadelelerden top kapma, başarılı çalım ve kazanılan faul çıkarılınca geriye hava topu kalır."),
        h("li", {}, h("b", { text: "100 puan değeri: " }), "Asıl referanslarla neredeyse herkes aynı rolü alıyordu. Bu yüzden yaklaşık hesapta 100 puan, o mevkide en iyi %10'un ulaştığı sabit değerdir."),
        h("li", {}, h("b", { text: "Hangi roller yarışır: " }), `Oyuncunun o sezon ilk 11'de tam olarak nerede başladığına bakılır (10 numara, sol kanat, üçlüde stoper...). Rolün yeri başlamalarının en az ${pct(x.min_share)}'i olmalı. Ana rol en çok oynadığı mevkiden gelir; başka mevkinin rolü ancak ${x.gap} puan öndeyse geçer. Stoper ile bek arasında ve kanattan forvete hiç geçmez: en çok kanatta başlayan oyuncunun ana rolü hep bir kanat rolüdür. Bu oyuncu forvette de sık başladıysa ve "Forvetleşen kanat" puanı yakınsa ikinci rolü o olur. Kaydı ${x.min_starts} maçtan az olan oyuncu, sitedeki mevkisinin rolleriyle puanlanır; üçlü savunmada oynadığı bilinmediği için ona "Üçlüde yan stoper" rolü verilmez.`),
        h("li", {}, h("b", { text: "Kanatlarda ek bilgi: " }), "\"Ters ayaklı kanat\", oyuncunun kullandığı ayağın tersi olan kanatta oynadığını söyler (ör. sağ ayaklı, sol kanatta). İçeri girip girmediğini göstermez.")),
      h("h3", { text: "Ne kadar doğru?" }),
      p(`Gerçek statlarla çıkan rol ile tahminle çıkan rolü karşılaştırdık; her ligi diğer 3 ligden öğrenilen formülle denedik. Ana rol oyuncuların %${all.same}'inde aynı çıktı, %${all.either}'ünde gerçek ana ya da ikinci rolden biriydi (${rest.map((r) => `${r.name}: %${r.same} ve %${r.either}`).join("; ")}). Bu sınama 2015/16 verisiyle yapıldı, bugünkü oyuncularda hata daha fazla olabilir.`),
      h("ul", { class: "about-steps" },
        h("li", {}, h("b", { text: "Bilinen hatalar: " }), "Box-to-box orta sahalar bazen \"Oyun kurucu\" çıkıyor (ör. Goretzka). Hızıyla öne çıkan oyuncular ayırt edilemiyor. Üçlü savunmanın ortasındaki stoper \"yan stoper\" sayılabiliyor."),
        h("li", {}, h("b", { text: "Verilmeyen roller: " }), x.off.map((o) => `${o.name} (${o.why})`).join(", ") + "."),
        ...x.renamed.map((o) => h("li", {}, h("b", { text: `${o.shown}: ` }), `Hız ölçülmediği için "${o.name}" rolü bu adla yazılıyor.`))),
      h("h3", { text: "Stat stat formüller" }),
      p(`Rollerde ${n("tahmin")} stat tahmin ediliyor. Formüllerdeki sayımlar 90 dakika başınadır; sonuç eksi çıkarsa çoğu statta 0 sayılır. Güven, tahminin gerçeğe ne kadar yakın sıraladığını gösterir (1 = tam aynı): 0,8 ve üstü iyi, 0,6-0,8 orta, altı zayıf.`),
      ...x.positions.map((q) => h("details", { class: "about-more role-pos" },
        h("summary", { text: `${q.detail} (${q.stats.filter((s) => s.kind === "tahmin").length} tahmin)` }),
        h("div", { class: "tablebox" }, h("table", { class: "t about-t approx-t" },
          h("thead", {}, h("tr", {}, ["Stat", "Tür", "Nasıl bulunuyor", "Güven", "100 puan"].map((t) => h("th", { scope: "col", text: t })))),
          h("tbody", {}, q.stats.map((s) => h("tr", {},
            h("td", { title: "Kullanan roller: " + s.roles.join(", ") }, s.name, s.inverse ? h("span", { class: "muted small", text: " (az olması iyi)" }) : null),
            h("td", { text: KIND[s.kind] }),
            h("td", { text: formulaText(s) }),
            h("td", { text: s.kind === "tahmin" ? `${fmt(s.fit)} (${fitWord(s.fit)})` : "—" }),
            h("td", { class: "num", text: s.ref === null || s.kind === "yok" ? "—" : (s.inverse ? "≤ " : "") + refText(s) })))))))),
      ...aboutKeepers(x.keepers),
      p("Veri: StatsBomb Open Data (formüller) ve transfermarkt-datasets (oyuncuların ilk 11'de oynadığı yerler).", "muted small"),
    ];
  }

  // Uyum puanı (fn/uyum.py): paylar, görev tabloları, şemalar, kesintiler, mevki ve rozetler
  function fitTable(first, cols, groups) {
    const val = (v) => h("td", {}, h("span", { class: `fit-v v${v}`, text: String(v) }));
    return h("div", { class: "tablebox" }, h("table", { class: "t about-t fit-t" },
      h("thead", {}, h("tr", {}, [first, ...cols].map((c) => h("th", { scope: "col", text: c })))),
      h("tbody", {}, groups.flatMap(([title, rows]) => [
        title ? h("tr", { class: "grp" }, h("td", { colspan: cols.length + 1, text: title })) : null,
        ...rows.map(([name, values]) => h("tr", {}, h("td", { text: name }), values.map(val)))]))));
  }
  function fitPhase(x) {
    const groups = new Map();
    for (const r of x.rows) groups.set(r.detail, [...(groups.get(r.detail) || []), [r.role, r.values]]);
    return [
      h("details", { class: "about-more role-pos" }, h("summary", { text: `Görevler ve rollerin uygunluğu (${x.places.length} görev)` }),
        h("ul", { class: "about-steps" }, x.places.map((pl) => h("li", {}, h("b", { text: pl.name + ": " }), pl.description))),
        fitTable("Rol", x.places.map((pl) => pl.name), [...groups])),
      h("details", { class: "about-more role-pos" }, h("summary", { text: `Şemalar (${x.schemes.length})` }),
        h("ul", { class: "about-steps" }, x.schemes.map((s) => h("li", {}, h("b", { text: s.name + (s.height ? ` (savunma ${s.height})` : "") + ": " }),
          s.slots.map((t) => (t.count > 1 ? `${t.count} ` : "") + t.name.toLocaleLowerCase("tr")).join(", "))))),
    ];
  }
  function aboutFit(f, a) {
    const s = f.shares, b = (title, text) => h("li", {}, h("b", { text: title + ": " }), text);
    return [
      p("Uyum puanı, Oyunlar bölümündeki Kadro kurucu'da kurduğun 11'in birbirini ne kadar tamamladığını gösterir (0-100). Sen sadece dizilişi ve oyuncuları seçersin; kadronun topla ve topsuz hangi düzene döndüğünü sistem bulur. Oyuncuların ne kadar iyi olduğu (overall) puana girmez."),
      f.enabled ? null : h("div", { class: "soon-row" }, soon(), h("span", { class: "muted small", text: "Hesap hazır, puan henüz ekranda gösterilmiyor." })),
      p("Her oyuncunun iki etiketi olur: son sezonu ve tüm kariyeri. Puanın hangisiyle hesaplanacağını Kadro kurucu'daki Etiketler kutusundan sen seçersin."),
      p(`Puan için 11 oyuncunun hepsinde seçilen etiket olmalı. Tek bir oyuncunun bile rolü yoksa puan verilmez, kimin eksik olduğu yazar. Kaleci rolleri sadece 5 büyük ligde, ölçümü olan kalecilerde bulunduğu için kalecinin onlardan biri olması gerekir. Tüm kariyer etiketi en az ${a.roles.method.career_min_seasons} sezon ister${a.fetch.seasons.length === 1 ? `; sistemde şu an tek sezon (${a.fetch.seasons[0]}) olduğu için o seçimle henüz puan çıkmaz` : ""}.`),
      p(`Oyuncu listesinde herkes en son sezonuyla yer alır, overall'ı yüksek olan önce, en çok ${a.squad.limit} kişi. Takım seçmediysen en az ${a.percentile.min_minutes} dakika oynayanlar gelir; takım seçince az oynayanlar da gelir.`, "muted small"),
      h("ol", { class: "about-steps" },
        b(`Topla düzen (%${s.toplu})`, `Oyuncular ${f.toplu.schemes.length} hücum şemasının her birine görev görev dağıtılır. Her rolün her göreve uygunluğu ${f.levels.join(", ")} puandan biridir. Sistem bütün şemaları dener, kesintiler düşülünce en yüksek puanı veren yerleşimi sayar. Uygunluğu 0 olan görev "oynayamaz" demektir: başka yol varken kimse oraya yazılmaz (ör. santrafor stoper olmaz). Hiçbir şemaya oturmayan kadroda puan yine verilir, sorun çıkaran oyuncu uyarıda yazar.`),
        b(`Topsuz düzen (%${s.topsuz})`, `Aynı hesap ${f.topsuz.schemes.length} savunma şemasıyla yapılır.`),
        b(`Mevki (%${s.mevki})`, "Oyuncunun asıl mevkisi, dizildiği yerle karşılaştırılır."),
        b(`Takım rozetleri (en fazla ${s.rozet} puan)`, "Kadroda bulunması gereken özel beceriler ayrıca puan getirir."),
        b("Ölçek", `Bu dört payın toplamı (ham toplam) çoğu kadroda birbirine yakın çıkıyor. Farkı göstermek için ${f.scale[0]} ve altı 0, ${f.scale[1]} ve üstü 100 puan olacak şekilde yayılır.`)),
      p("Şema puanı 11 oyuncunun ortalamasıdır. Soldaki oyuncu sağdaki göreve geçemez (0 sayılır), ortada oynayanlar iki tarafa da geçebilir. İki rolü birden olan (hibrit) oyuncuda görev için uygun olanı sayılır.", "muted small"),
      h("h3", { text: "Uyarılar ve öneri" }),
      h("ul", { class: "about-steps" },
        b("Çakışma", "Aynı görevde en iyi olan (uygunluğu 100) oyuncular o görevin yerinden fazlaysa ve biri uygunluğu 50 ya da altı bir göreve kaydıysa yazar."),
        b("Zayıf görev", "Uygunluğu 50 ya da altı olan göreve düşen oyuncu yazar."),
        b("Mevki dışı", "Mevki puanı 50 ya da altıysa asıl mevkisi ve dizildiği yer yazar."),
        b("Yer değiştir önerisi", `Sol ve sağdaki eş yerler (ör. iki bek) karşılıklı denenir. Ham toplam en az ${f.swap_min_gain} puan artıyorsa en çok kazandıran değişiklik önerilir.`)),
      p("Uyarılar puanı ayrıca düşürmez; düşüren, aşağıdaki kesintiler ve görev uygunluklarıdır.", "muted small"),
      h("h3", { text: "Zayıf görev kesintisi" }),
      p("Kendine uymayan görevde kalan oyuncu çoksa şema puanından ayrıca kesilir. Kesinti oyuncu başına değil, sınır aşılınca bir kez uygulanır; kaleci bu sayıma girmez."),
      h("ul", { class: "about-steps" }, f.penalties.map((x) => b(`Uygunluğu ${x.level} olan`, `en az ${x.least} oyuncu varsa ${x.points} puan kesilir.`))),
      h("h3", { text: "Topla" }), ...fitPhase(f.toplu),
      h("h3", { text: "Topsuz" }), ...fitPhase(f.topsuz),
      h("h3", { text: "Kaleci" }),
      p("Kalecinin topsuz uygunluğu, savunmanın ne kadar önde kurulduğuna göre değişir."),
      fitTable("Rol", ["Topla", "Savunma önde", "Savunma ortada", "Savunma derinde"], [[null, f.keepers.map((k) => [k.role, [k.toplu, k.high, k.mid, k.low]])]]),
      h("h3", { text: "Mevki puanı" }),
      h("ul", { class: "about-steps" },
        b("Kendi mevkisi", "100"),
        b(`Defansif OS ile Merkez OS`, `ikili orta sahalı dizilişlerde (${f.pair_formations.join(", ")}) 100`),
        b("Kanat oyuncusu, kanat bek yerinde", String(f.wingback_winger)),
        ...f.positions.map((x) => b(`${x.a} ile ${x.b} arası`, String(x.points))),
        b("Diğerleri", "0")),
      h("h3", { text: "Rozetlerin etkisi" }),
      p("Bu rozetler oyuncunun ilgili görevdeki uygunluğunu bir basamak artırır (ör. 50 yerine 75). Uygunluğu 0 olan 0 kalır."),
      h("ul", { class: "about-steps" }, f.steps.map((x) => b(x.badge, x.places.map((n) => n.toLocaleLowerCase("tr")).join(", ")))),
      p("Takım rozetleri:"),
      h("ul", { class: "about-steps" },
        ...f.team_badges.map((x) => b(x.name, `en az ${x.need} oyuncu varsa ${x.points} puan`)),
        ...f.card_risk.map((x) => b("Kart riski", `en az ${x.least} oyuncuda varsa −${x.points} puan`))),
      p(`Hava gücü sayılırken rozeti olmasa da ${f.aerial_roles.join(" ve ")} rolündekiler de sayılır.`, "muted small"),
    ].filter(Boolean);
  }

  // ---- Ayarlar
  const withId = (el, id) => { el.id = id; return el; };
  async function showSettings() {
    const theme = document.documentElement.dataset.theme;
    const themeGrid = h("div", { class: "settings-themes" }, THEME_GROUPS.map(([title, list]) => h("div", {},
      h("h4", { text: title }),
      h("div", { class: "theme-grid" }, list.map((t) => h("button", {
        type: "button", role: "radio", "aria-checked": String(t[0] === theme), "data-key": t[0],
        onclick: () => { applyTheme(t[0]); showSettings(); } }, swatch(t), t[1]))))));
    const local = h("ul", { class: "settings-local" }, h("li", { class: "muted", text: "Yükleniyor..." }));
    $("settings-body").replaceChildren(
      withId(window.FNAuth ? window.FNAuth.accountCard(await window.FNAuth.counts()) : card("Hesap"), "settings-account"),
      withId(card("Görünüm", p("Sitenin renk teması. Üst çubuktaki tema düğmesiyle de değiştirilebilir; seçim bu bilgisayarda hatırlanır.", "muted"), themeGrid), "settings-look"),
      withId(card("Bu bilgisayarda kayıtlı", local), "settings-local"),
    );
    scrollPending();
    let tactics = false;
    try { tactics = !!localStorage.getItem("fn.tactics.v1"); } catch { /* yok */ }
    const member = !!window.FNAuth?.user;
    local.replaceChildren(...[
      member ? null : h("li", {}, h("b", { text: String(savedList().length) }), " kayıtlı arama (bu tarayıcıda; giriş yapınca hesabına taşınır)"),
      h("li", {}, h("b", { text: tactics ? "Var" : "Yok" }), ": kayıtlı taktik tahtası (bu tarayıcıda)"),
      member ? null : h("li", { class: "muted", text: "İzleme listesi ve arama geçmişi hesaba bağlı; görmek için giriş yap." })].filter(Boolean));
  }

  window.FNSide = { open, close, onTab, show, goAbout: (id) => goSection("about", "about-" + id)() };
})();
