// Üyelik: giriş / kayıt penceresi, yan menünün en altındaki hesap düğmesi, Arama geçmişi sayfası,
// Ayarlar'daki Hesap kartı, kayıtlı aramaların hesaba taşınması.
// app.js'teki yardımcıları (h, $, nf, S, save, setTab, summaryText, renderSaved, renderHome) kullanır.
// Sunucudan ve kullanıcıdan gelen yazılar textContent ile basılır.
"use strict";

(() => {
  let USER = null;          // girişliyse { id, username, display_name, email, email_verified, created_at }
  let SAVED_SRV = null;     // girişliyse hesaptaki kayıtlı aramalar
  const LOCAL_SAVED = "fn.saved.v1";

  const req = async (url, method = "GET", body) => {
    const r = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined, credentials: "same-origin" });
    let d = {};
    try { d = await r.json(); } catch { /* boş cevap */ }
    if (!r.ok) {
      const msg = typeof d.detail === "string" ? d.detail : r.status === 422 ? "Alanları kontrol et." : "Bir sorun çıktı, tekrar dene.";
      throw Object.assign(new Error(msg), { status: r.status });
    }
    return d;
  };
  const card = (title, ...kids) => h("section", { class: "card about-card" }, h("h2", { text: title }), ...kids);
  const p = (text, cls) => h("p", { class: cls || null, text });
  const when = (iso) => {
    const d = new Date(iso);
    return new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(d);
  };

  // ---------------------------------------------------------------- oturum
  async function loadMe() {
    try { USER = (await req("/api/auth/me")).user; } catch { USER = null; }
    SAVED_SRV = null;
    if (USER) {
      try { SAVED_SRV = (await req("/api/saved")).items; } catch { SAVED_SRV = []; }
    }
    drawButton();
  }
  const ready = loadMe();

  // Giriş/çıkıştan sonra ekrandaki her şey yeni hesaba göre yeniden çizilir
  async function afterChange() {
    await loadMe();
    if (USER) await importLocalSaved();
    await window.FNScout?.reload();
    if (typeof renderSaved === "function") renderSaved();
    if (S.tab) setTab(S.tab);
  }

  // Girişten önce bu tarayıcıda kaydedilmiş aramalar hesaba taşınır (aynı adlı olan varsa hesaptaki kalır)
  async function importLocalSaved() {
    let local = [];
    try { local = JSON.parse(localStorage.getItem(LOCAL_SAVED) || "[]"); } catch { /* bozuk */ }
    if (!local.length) return;
    const have = new Set(SAVED_SRV.map((x) => x.name));
    for (const x of local.reverse()) {
      if (!x?.name || have.has(x.name)) continue;
      try { await req("/api/saved", "PUT", { name: x.name, state: x.state || {} }); } catch { return; }
    }
    localStorage.removeItem(LOCAL_SAVED);
    SAVED_SRV = (await req("/api/saved")).items;
  }

  async function logout() {
    await req("/api/auth/logout", "POST");
    await afterChange();
  }

  // ---------------------------------------------------------------- yan menünün en altındaki düğme
  const btn = h("button", { id: "acct-btn", class: "acct-btn", type: "button", "aria-haspopup": "menu", "aria-expanded": "false" });
  const menu = h("div", { id: "acct-menu", class: "acct-menu", role: "menu", hidden: true });
  const wrap = h("div", { class: "acct" }, btn, menu);
  document.querySelector("#sidenav .sn-foot")?.append(wrap);   // Hakkında ve Ayarlar'ın altı

  function drawButton() {
    if (!USER) {
      btn.replaceChildren(h("span", { class: "acct-ico", "aria-hidden": "true", text: "👤" }), "Giriş yap");
      btn.setAttribute("aria-label", "Giriş yap ya da üye ol");
      return;
    }
    const name = USER.display_name || USER.username;
    btn.replaceChildren(h("span", { class: "acct-av", "aria-hidden": "true", text: name.slice(0, 1).toLocaleUpperCase("tr") }),
      h("span", { class: "acct-name", text: name }));
    btn.setAttribute("aria-label", `Hesap: ${name}`);
  }
  function toggleMenu(open) {
    menu.hidden = !open; btn.setAttribute("aria-expanded", String(open));
    if (!open) return;
    const item = (text, fn) => h("button", { type: "button", role: "menuitem", onclick: () => { toggleMenu(false); fn(); } }, text);
    menu.replaceChildren(
      h("div", { class: "acct-who" }, h("strong", { text: USER.display_name || USER.username }), h("span", { class: "muted small", text: USER.username ? "@" + USER.username : USER.email || "" })),
      item("Hesabım ve ayarlar", () => setTab("settings")),
      item("İzleme listelerim", () => setTab("watch")),
      item("Arama geçmişim", () => setTab("history")),
      item("Çıkış yap", logout));
    menu.querySelector("button")?.focus();
  }
  btn.addEventListener("click", () => {
    if (USER) { toggleMenu(menu.hidden); return; }
    window.FNSide?.close(false);   // giriş penceresi açılırken yan menü kapanır
    openAuth("login");
  });
  document.addEventListener("click", (e) => { if (!menu.hidden && !wrap.contains(e.target)) toggleMenu(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) { toggleMenu(false); btn.focus(); } });

  // ---------------------------------------------------------------- giriş / kayıt penceresi
  const dlg = h("dialog", { id: "auth-dlg", class: "auth-dlg", "aria-labelledby": "auth-title" });
  document.body.append(dlg);

  function openAuth(mode = "login", reason = "") {
    const isReg = mode === "register";
    const err = h("div", { class: "warn", role: "alert", hidden: true });
    const field = (label, attrs) => {
      const input = h("input", { required: true, ...attrs });
      return [h("label", { class: "field" }, h("span", { class: "lbl", text: label }), input), input];
    };
    // Üyelik e-postayla; giriş e-posta ya da (seçtiysen) kullanıcı adıyla
    const [fUser, user] = isReg
      ? field("E-posta", { type: "email", autocomplete: "email", maxlength: "120", autocapitalize: "none",
        spellcheck: "false", placeholder: "ör. adin@gmail.com" })
      : field("E-posta ya da kullanıcı adı", { type: "text", autocomplete: "username", maxlength: "120",
        autocapitalize: "none", spellcheck: "false" });
    const [fPass, pass] = field("Şifre", { type: "password", autocomplete: isReg ? "new-password" : "current-password",
      minlength: isReg ? "8" : null, maxlength: "200" });
    const extra = [];
    let name;
    if (isReg) {
      let f;
      [f, name] = field("Görünen ad (isteğe bağlı)", { type: "text", autocomplete: "name", maxlength: "80", required: false });
      extra.push(f);
    }
    const submit = h("button", { class: "primary", type: "submit", text: isReg ? "Üye ol" : "Giriş yap" });
    const form = h("form", { class: "auth-form", novalidate: true },
      ...(reason ? [p(reason, "auth-reason")] : []),
      fUser, fPass,
      isReg ? p("Şifre en az 8 karakter. Üye olduktan sonra istersen bir kullanıcı adı da seçebilirsin.", "hint") : null,
      ...extra, err,
      isReg ? null : h("button", { class: "linkbtn auth-forgot", type: "button", text: "Şifremi unuttum",
        onclick: () => openForgot(user.value.trim()) }),
      h("div", { class: "auth-actions" }, submit,
        h("button", { class: "linkbtn", type: "button", text: isReg ? "Zaten üye misin? Giriş yap" : "Hesabın yok mu? Üye ol",
          onclick: () => openAuth(isReg ? "login" : "register", reason) })));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      err.hidden = true; submit.disabled = true;
      try {
        const body = isReg ? { email: user.value.trim(), password: pass.value, display_name: name.value.trim() }
          : { login: user.value.trim(), password: pass.value };
        const r = await req(isReg ? "/api/auth/register" : "/api/auth/login", "POST", body);
        dlg.close();
        await afterChange();
        if (isReg) openUsername(r.verification ? verifyText(r.verification, r.user.email) : "");
      } catch (ex) {
        err.textContent = ex.message; err.hidden = false;
      } finally { submit.disabled = false; }
    });
    dlg.replaceChildren(
      h("div", { class: "dlg-head" }, h("h2", { id: "auth-title", text: isReg ? "Üye ol" : "Giriş yap" }),
        h("button", { class: "ghost", type: "button", "aria-label": "Kapat", text: "Kapat", onclick: () => dlg.close() })),
      h("div", { class: "auth-body" }, form,
        p("Üyelikle izleme listen, scout notların, kayıtlı aramaların ve arama geçmişin hesabına bağlanır.", "muted small")));
    if (!dlg.open) dlg.showModal();
    user.focus();
  }

  // ---------------------------------------------------------------- şifremi unuttum / sıfırlama / doğrulama
  function dialog(title, ...body) {
    dlg.replaceChildren(
      h("div", { class: "dlg-head" }, h("h2", { id: "auth-title", text: title }),
        h("button", { class: "ghost", type: "button", "aria-label": "Kapat", text: "Kapat", onclick: () => dlg.close() })),
      h("div", { class: "auth-body" }, ...body));
    if (!dlg.open) dlg.showModal();
  }
  function showNotice(title, text, ok = true) {
    const close = h("button", { class: "primary", type: "button", text: "Tamam", onclick: () => dlg.close() });
    dialog(title, p(text, ok ? null : "warn"), h("div", { class: "auth-actions" }, close));
    close.focus();
  }
  const outboxNote = " (Deneme modu: e-posta servisi henüz ayarlanmadı, e-posta gönderilmedi. Bağlantı siteyi açan siyah pencerede ve data/giden-epostalar klasöründe.)";
  function verifyText(v, email) {
    if (!v.sent) return `E-posta doğrulama bağlantısı gönderilemedi: ${v.message}`;
    return `${email} adresine bir doğrulama bağlantısı gönderdik. E-postadaki düğmeye basınca adresin doğrulanır.`
      + (v.mode === "outbox" ? outboxNote : "");
  }

  // Kullanıcı adı input'u: yazarken boşta mı diye sorar
  function usernameInput(value = "") {
    const input = h("input", { type: "text", maxlength: "30", autocapitalize: "none", spellcheck: "false",
      autocomplete: "off", placeholder: "ör. scout.nerdy", value });
    const note = h("span", { class: "muted small uname-note", role: "status" });
    let timer;
    input.addEventListener("input", () => {
      clearTimeout(timer);
      const v = input.value.trim().toLowerCase();
      if (!v || v === (USER?.username || "")) { note.textContent = ""; note.className = "muted small uname-note"; return; }
      timer = setTimeout(async () => {
        try {
          const r = await req(`/api/auth/username-check?username=${encodeURIComponent(v)}`);
          note.textContent = r.message; note.className = `small uname-note ${r.ok ? "ok" : "bad"}`;
        } catch { /* sessiz */ }
      }, 300);
    });
    return { input, note };
  }

  // Üyelikten hemen sonra: isteğe bağlı kullanıcı adı
  function openUsername(verifyMsg = "") {
    const { input, note } = usernameInput();
    const err = h("div", { class: "warn", role: "alert", hidden: true });
    const submit = h("button", { class: "primary", type: "submit", text: "Kaydet" });
    const form = h("form", { class: "auth-form", novalidate: true },
      p("İstersen bir kullanıcı adı seç. Girişte e-postan yerine bunu da yazabilirsin. Şimdi seçmezsen sonra Ayarlar > Hesap'tan ekleyebilirsin.", "muted small"),
      h("label", { class: "field" }, h("span", { class: "lbl", text: "Kullanıcı adı (isteğe bağlı)" }), input, note),
      p("3-30 karakter: harf (a-z), rakam, nokta, tire, alt çizgi. Başka bir üyede olmamalı.", "hint"), err,
      h("div", { class: "auth-actions" }, submit,
        h("button", { class: "linkbtn", type: "button", text: "Şimdilik geç", onclick: () => dlg.close() })));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!input.value.trim()) { dlg.close(); return; }
      err.hidden = true; submit.disabled = true;
      try {
        USER = (await req("/api/auth/username", "PUT", { username: input.value.trim() })).user;
        drawButton(); dlg.close();
        if (S.tab === "settings") setTab("settings");
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
      finally { submit.disabled = false; }
    });
    dialog("Üyeliğin açıldı", ...(verifyMsg ? [p(verifyMsg, "auth-verify-msg")] : []), form);
    input.focus();
  }

  function openForgot(prefill = "") {
    const input = h("input", { type: "text", required: true, autocomplete: "username", maxlength: "120",
      autocapitalize: "none", spellcheck: "false", value: prefill });
    const err = h("div", { class: "warn", role: "alert", hidden: true });
    const submit = h("button", { class: "primary", type: "submit", text: "Sıfırlama bağlantısı gönder" });
    const form = h("form", { class: "auth-form", novalidate: true },
      p("Kullanıcı adını ya da hesabındaki e-posta adresini yaz. Hesabında doğrulanmış bir e-posta varsa oraya şifre sıfırlama bağlantısı göndereceğiz.", "muted small"),
      h("label", { class: "field" }, h("span", { class: "lbl", text: "Kullanıcı adı ya da e-posta" }), input), err,
      h("div", { class: "auth-actions" }, submit,
        h("button", { class: "linkbtn", type: "button", text: "Girişe dön", onclick: () => openAuth("login") })));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      err.hidden = true; submit.disabled = true;
      try {
        const r = await req("/api/auth/forgot", "POST", { login: input.value.trim() });
        showNotice("E-postanı kontrol et",
          "Bu bilgilerle eşleşen ve e-postası doğrulanmış bir hesap varsa, 1 saat geçerli bir şifre sıfırlama bağlantısı gönderdik. Birkaç dakika içinde gelmezse spam klasörüne de bak."
          + (r.mode === "outbox" ? outboxNote : ""));
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
      finally { submit.disabled = false; }
    });
    dialog("Şifremi unuttum", form,
      p("E-posta eklememiş ya da doğrulamamışsan şifreni bu yolla sıfırlayamazsın. Girişliyken Ayarlar > Hesap'tan e-postanı doğrulayabilirsin.", "muted small"));
    input.focus();
  }

  async function openReset(token) {
    let who;
    try { who = await req("/api/auth/reset/check", "POST", { token }); }
    catch (ex) {
      showNotice("Bağlantı çalışmadı", ex.message, false);
      return;
    }
    const pw1 = h("input", { type: "password", required: true, autocomplete: "new-password", minlength: "8", maxlength: "200" });
    const pw2 = h("input", { type: "password", required: true, autocomplete: "new-password", minlength: "8", maxlength: "200" });
    const err = h("div", { class: "warn", role: "alert", hidden: true });
    const submit = h("button", { class: "primary", type: "submit", text: "Şifremi değiştir" });
    const form = h("form", { class: "auth-form", novalidate: true },
      p(`${who.username ? "@" + who.username : who.email} hesabı için yeni şifre belirle. En az 8 karakter.`, "muted"),
      h("input", { type: "text", autocomplete: "username", value: who.email || who.username, hidden: true, readonly: true }),
      h("label", { class: "field" }, h("span", { class: "lbl", text: "Yeni şifre" }), pw1),
      h("label", { class: "field" }, h("span", { class: "lbl", text: "Yeni şifre (tekrar)" }), pw2), err,
      h("div", { class: "auth-actions" }, submit));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      err.hidden = true;
      if (pw1.value !== pw2.value) { err.textContent = "İki şifre aynı değil."; err.hidden = false; return; }
      submit.disabled = true;
      try {
        await req("/api/auth/reset", "POST", { token, password: pw1.value });
        await afterChange();
        showNotice("Şifren değişti", "Yeni şifrenle giriş yaptın. Güvenlik için diğer cihazlardaki oturumlar kapatıldı.");
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
      finally { submit.disabled = false; }
    });
    dialog("Yeni şifre belirle", form);
    pw1.focus();
  }

  async function verifyFromLink(token) {
    try {
      await req("/api/auth/verify", "POST", { token });
      await loadMe();
      if (S.tab === "settings") setTab("settings");
      showNotice("E-posta doğrulandı", "Teşekkürler. Şifreni unutursan artık bu adrese sıfırlama bağlantısı gönderebiliriz.");
    } catch (ex) { showNotice("Doğrulama olmadı", ex.message, false); }
  }

  // E-postadaki bağlantılar: /?sifre-sifirla=... ve /?dogrula=...
  // Anahtar hemen adres çubuğundan silinir (geçmişte ve ekran paylaşımında görünmesin).
  (() => {
    const q = new URLSearchParams(location.search);
    const reset = q.get("sifre-sifirla"), verify = q.get("dogrula");
    if (!reset && !verify) return;
    q.delete("sifre-sifirla"); q.delete("dogrula");
    history.replaceState(history.state, "", location.pathname + (q.toString() ? `?${q}` : "") + location.hash);
    ready.then(() => (reset ? openReset(reset) : verifyFromLink(verify)));
  })();

  // Giriş isteyen bir işlemden önce: girişliyse true, değilse pencereyi açar
  function need(reason) {
    if (USER) return true;
    openAuth("login", reason);
    return false;
  }
  const guestCard = (title, text) => h("div", { class: "card empty-state" }, h("strong", { text: title }), p(text, "muted"),
    h("div", { class: "auth-actions" },
      h("button", { class: "primary", type: "button", text: "Giriş yap", onclick: () => openAuth("login") }),
      h("button", { class: "ghost", type: "button", text: "Üye ol", onclick: () => openAuth("register") })));

  // ---------------------------------------------------------------- kayıtlı aramalar (app.js kullanır)
  async function saveSearch(name, state) {
    const r = await req("/api/saved", "PUT", { name, state });
    SAVED_SRV = [r.item, ...SAVED_SRV.filter((x) => x.id !== r.item.id)];
  }
  async function deleteSaved(id) {
    await req(`/api/saved/${id}`, "DELETE");
    SAVED_SRV = SAVED_SRV.filter((x) => x.id !== id);
  }

  // ---------------------------------------------------------------- arama geçmişi
  // Arama sonucu ekranda 2 sn kalınca kaydedilir (yazarken her harf ayrı satır olmasın).
  // Hiçbir seçim yapılmamış düz liste kaydedilmez. Sadece sıralama/sütun değişirse sunucu yeni satır açmaz.
  let histTimer;
  function isEmpty(st) {
    if (st.name) return false;
    if (st.tab === "list") return !st.list?.league && !st.list?.position;
    return !st.leagues.length && !st.positions.length && st.age_min == null && st.age_max == null
      && st.min_minutes == null && !st.filters.some((f) => f.min !== null || f.max !== null);
  }
  function recordSearch(q, res) {
    clearTimeout(histTimer);
    if (!USER || !["list", "filter"].includes(S.tab)) return;
    if ((S.tab === "list" ? S.list.page : S.page) !== 1) return;
    const state = JSON.parse(JSON.stringify(S));
    delete state.watchTag; delete state.watchList;
    if (isEmpty(state)) return;
    const parts = [];
    if (state.name) parts.push(`"${state.name}"`);
    const active = state.filters.filter((f) => f.min !== null || f.max !== null);
    if (state.tab === "filter" && active.length) parts.push(active.map((f) => {
      const st = typeof STAT === "object" && STAT[f.stat];
      const nm = st ? st.name : f.stat;
      const rng = f.kind === "top" ? `en iyi %${f.max ?? "?"}` : `${f.min ?? "…"}–${f.max ?? "…"}`;
      return `${nm} ${rng}`;
    }).join(", "));
    let base = "";
    try { base = summaryText(q, res); } catch { /* özet çıkmazsa sadece filtreler */ }
    const summary = [state.tab === "filter" ? "Filtre" : "Liste", ...parts, base].filter(Boolean).join(" · ");
    histTimer = setTimeout(() => {
      req("/api/history", "POST", { state, summary, result_count: res.total ?? null }).catch(() => {});
    }, 2000);
  }

  function openState(state) {
    const keep = JSON.parse(JSON.stringify(state));
    const tab = keep.tab === "list" ? "list" : "filter";
    Object.assign(S, keep);
    if (typeof syncCompare === "function") syncCompare();
    if (typeof renderPanel === "function") renderPanel();
    $("name").value = S.name || "";
    setTab(tab);
  }

  async function showHistory() {
    const box = $("history-body");
    const tools = $("history-tools");
    tools.replaceChildren();
    if (!USER) {
      box.replaceChildren(guestCard("Arama geçmişin için giriş yap.",
        "Üye olunca Oyuncular ekranında yaptığın aramalar burada sırayla durur; tıklayınca aynı arama aynı filtrelerle yeniden açılır."));
      return;
    }
    box.replaceChildren(p("Yükleniyor...", "muted"));
    let items = [];
    try { items = (await req("/api/history")).items; } catch (ex) { box.replaceChildren(h("div", { class: "warn", text: ex.message })); return; }
    if (!items.length) {
      box.replaceChildren(h("div", { class: "card empty-state" }, h("strong", { text: "Henüz arama yok." }),
        p("Oyuncular ekranında lig, mevki, yaş seçip ya da stat filtresi koyup arama yaptığında burada görünecek.", "muted")));
      return;
    }
    tools.append(h("button", { class: "linkbtn danger", type: "button", text: "Geçmişi temizle", onclick: async () => {
      if (!confirm("Arama geçmişinin tamamı silinsin mi?")) return;
      await req("/api/history", "DELETE"); showHistory();
    } }));
    box.replaceChildren(h("div", { class: "tablebox" }, h("table", { class: "t hist-t" },
      h("thead", {}, h("tr", {}, ["Zaman", "Arama", "Sonuç", ""].map((t) => h("th", { text: t })))),
      h("tbody", {}, items.map((it) => h("tr", {},
        h("td", { class: "muted nowrap", text: when(it.created_at) }),
        h("td", {}, h("button", { class: "linkbtn", type: "button", text: it.summary || "Arama", title: "Bu aramayı aç", onclick: () => openState(it.state) })),
        h("td", { class: "num", text: it.result_count == null ? "—" : `${nf(it.result_count)} oyuncu` }),
        h("td", {}, h("button", { class: "x", type: "button", "aria-label": "Bu satırı sil", title: "Sil",
          onclick: async () => { await req(`/api/history/${it.id}`, "DELETE"); showHistory(); } }, "✕"))))))));
  }

  // ---------------------------------------------------------------- Ayarlar: Hesap kartı
  function accountCard(counts) {
    if (!USER) {
      return card("Hesap",
        p("Giriş yapmadın. Üye olunca izleme listen, scout notların, kayıtlı aramaların ve arama geçmişin hesabına bağlanır; başka biri bu siteyi kullansa da kendi listelerini görür.", "muted"),
        h("div", { class: "auth-actions" },
          h("button", { class: "primary", type: "button", text: "Giriş yap", onclick: () => openAuth("login") }),
          h("button", { class: "ghost", type: "button", text: "Üye ol", onclick: () => openAuth("register") })));
    }
    const status = h("span", { class: "muted small", role: "status" });
    const inp = (label, value, attrs) => {
      const i = h("input", { value: value ?? "", ...attrs });
      return [h("label", { class: "field" }, h("span", { class: "lbl", text: label }), i), i];
    };
    const [fName, name] = inp("Görünen ad", USER.display_name, { type: "text", maxlength: "80" });
    const [fMail, mail] = inp("E-posta", USER.email, { type: "email", maxlength: "120" });
    const un = usernameInput(USER.username || "");
    const fUser = h("label", { class: "field" }, h("span", { class: "lbl", text: "Kullanıcı adı (isteğe bağlı)" }), un.input, un.note);
    const vBox = h("div", { class: "verify-box" });
    const drawVerify = (msg) => {
      if (!USER.email) {
        vBox.replaceChildren(p("E-posta eklemezsen şifreni unuttuğunda sıfırlayamazsın.", "muted small"));
        return;
      }
      if (USER.email_verified) {
        vBox.replaceChildren(h("span", { class: "verify-ok", text: "✓ E-posta doğrulandı" }));
        return;
      }
      const vStatus = h("span", { class: "muted small", role: "status", text: msg || "" });
      const vBtn = h("button", { class: "ghost", type: "button", text: "Doğrulama e-postası gönder", onclick: async () => {
        vBtn.disabled = true;
        try {
          const r = await req("/api/auth/verify/send", "POST");
          vStatus.textContent = verifyText({ sent: true, mode: r.mode }, USER.email);
        } catch (ex) { vStatus.textContent = ex.message; }
        finally { vBtn.disabled = false; }
      } });
      vBox.replaceChildren(h("span", { class: "verify-no", text: "E-posta doğrulanmadı" }),
        p("Şifre sıfırlama bağlantısı sadece doğrulanmış adrese gider.", "muted small"),
        h("div", { class: "auth-actions" }, vBtn, vStatus));
    };
    drawVerify();
    const saveBtn = h("button", { class: "primary", type: "button", text: "Kaydet", onclick: async () => {
      try {
        const wantName = un.input.value.trim().toLowerCase() || null;
        if (wantName !== (USER.username || null)) {
          USER = (await req("/api/auth/username", "PUT", { username: wantName })).user;
          un.note.textContent = "";
        }
        const r = await req("/api/auth/me", "PUT", { display_name: name.value, email: mail.value });
        USER = r.user;
        drawButton();
        status.textContent = "Kaydedildi" + (USER.username ? `. Girişte e-postan ya da @${USER.username} yazabilirsin.` : "");
        drawVerify(r.verification ? verifyText(r.verification, USER.email) : "");
      } catch (ex) { status.textContent = ex.message; }
    } });

    const pwStatus = h("span", { class: "muted small", role: "status" });
    const [fCur, cur] = inp("Mevcut şifre", "", { type: "password", autocomplete: "current-password" });
    const [fNew, nw] = inp("Yeni şifre (en az 8 karakter)", "", { type: "password", autocomplete: "new-password", minlength: "8" });
    const pwBtn = h("button", { class: "ghost", type: "button", text: "Şifreyi değiştir", onclick: async () => {
      try {
        await req("/api/auth/password", "POST", { current: cur.value, new: nw.value });
        cur.value = nw.value = ""; pwStatus.textContent = "Şifre değişti. Diğer cihazlardaki oturumlar kapatıldı.";
      } catch (ex) { pwStatus.textContent = ex.message; }
    } });

    const delStatus = h("span", { class: "muted small", role: "status" });
    const [fDel, delPw] = inp("Şifren", "", { type: "password", autocomplete: "current-password" });
    const delBtn = h("button", { class: "linkbtn danger", type: "button", text: "Hesabımı ve verilerimi sil", onclick: async () => {
      if (!confirm("Hesabın, izleme listen, notların, kayıtlı aramaların ve geçmişin kalıcı olarak silinecek. Emin misin?")) return;
      try { await req("/api/auth/me", "DELETE", { password: delPw.value }); await afterChange(); }
      catch (ex) { delStatus.textContent = ex.message; }
    } });

    return card("Hesap",
      p(`${USER.username ? "@" + USER.username : USER.email} olarak giriş yaptın` + (USER.created_at ? ` · üyelik ${USER.created_at.split("-").reverse().join(".")}` : "") + ".", "muted"),
      counts ? h("ul", { class: "settings-local" },
        h("li", {}, h("b", { text: String(counts.watchlist) }), ` oyuncu izleme listelerinde (${counts.lists || 1} liste)`),
        h("li", {}, h("b", { text: String(counts.saved) }), " kayıtlı arama"),
        h("li", {}, h("b", { text: String(counts.history) }), " arama geçmişinde")) : null,
      h("div", { class: "settings-account" }, fName, fMail, fUser),
      vBox,
      h("div", { class: "auth-actions" }, saveBtn, status),
      h("details", { class: "about-more" }, h("summary", { text: "Şifre değiştir" }),
        h("div", { class: "settings-account" }, fCur, fNew), h("div", { class: "auth-actions" }, pwBtn, pwStatus)),
      h("details", { class: "about-more" }, h("summary", { text: "Hesabı sil" }),
        p("Hesabın ve hesaba bağlı her şey silinir. Bu geri alınamaz.", "muted small"),
        h("div", { class: "settings-account" }, fDel), h("div", { class: "auth-actions" }, delBtn, delStatus)),
      h("div", { class: "auth-actions" }, h("button", { class: "ghost", type: "button", text: "Çıkış yap", onclick: logout })));
  }
  async function counts() {
    if (!USER) return null;
    try { return (await req("/api/auth/me")).counts; } catch { return null; }
  }

  window.FNAuth = {
    ready, openAuth, openForgot, need, guestCard, logout, showHistory, accountCard, counts, recordSearch, saveSearch, deleteSaved,
    get user() { return USER; },
    saved: () => (USER ? SAVED_SRV || [] : null),
  };
})();
