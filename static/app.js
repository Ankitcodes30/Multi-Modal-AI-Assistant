(() => {
  const GUEST_CHATS_KEY = "percepta_guest_chats_v1";
  const SETTINGS_KEY = "percepta_settings_v1";

  const ICONS = {
    copy: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`,
    check: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
    listen: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>`,
    regen: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>`,
    share: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/></svg>`,
    dots: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/></svg>`,
  };

  const state = {
    config: null,
    i18n: { en: {}, hi: {} },
    user: null,
    chats: [],
    projects: [],
    activeChatId: null,
    activeProjectId: null,
    streaming: false,
    lastRetryPayload: null,
    ctxTargetChatId: null,
    editingProjectId: null,
    activeShareId: null,
    searchResults: [],
    searchSelectedIdx: 0,
    attachments: { images: [], files: [], audio: null },
    imageGenMode: false,
    activeImageId: null,
    recording: { active: false, mode: "attach", recorder: null, stream: null, chunks: [], timerId: null, startedAt: 0, animId: null, audioCtx: null },
    webcamStream: null,
    audioPlayer: null,
    settings: {
      theme: "dark",
      ui_lang: "en",
      reply_lang: "auto",
      default_provider: "gemini",
      default_model: "gemini-3.5-flash-lite",
      default_focus: "Auto",
      tts_enabled: true,
      tts_autoplay: false,
      tts_lang: "en",
      tts_voice: "com",
      tts_speed: 1.25,
      temperature: 0.7,
      tokens_used: 0,
      token_limit: 100000,
    },
    tokenWarnDismissed: false,
  };

  const el = (id) => document.getElementById(id);

  function apiFetch(url, opts = {}) {
    const headers = new Headers(opts.headers || {});
    headers.set("X-Requested-With", "Percepta");
    return fetch(url, { ...opts, headers });
  }

  // ---------------- i18n ----------------
  function t(key, vars = {}) {
    const lang = state.settings.ui_lang || "en";
    let str = state.i18n[lang]?.[key] || state.i18n.en?.[key] || key;
    for (const [k, v] of Object.entries(vars)) {
      str = str.replace(`{${k}}`, String(v));
    }
    return str;
  }

  async function loadTranslations() {
    const [enRes, hiRes] = await Promise.all([
      fetch("/static/i18n/en.json"),
      fetch("/static/i18n/hi.json"),
    ]);
    if (enRes.ok) state.i18n.en = await enRes.json();
    if (hiRes.ok) state.i18n.hi = await hiRes.json();
  }

  function applyTranslations() {
    document.documentElement.lang = state.settings.ui_lang || "en";
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = t(node.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
      node.placeholder = t(node.getAttribute("data-i18n-placeholder"));
    });
    document.querySelectorAll("[data-i18n-aria]").forEach((node) => {
      node.setAttribute("aria-label", t(node.getAttribute("data-i18n-aria")));
    });
    document.querySelectorAll("[data-i18n-title]").forEach((node) => {
      node.title = t(node.getAttribute("data-i18n-title"));
    });

    if (state.config) {
      el("prompt-input").placeholder = t("message_placeholder");
      el("about-version").textContent = `${t("version")} ${state.config.app_version}`;
      renderSuggestionCards();
      renderKeyStatus();
    }

    el("chk-lang-en").textContent = state.settings.ui_lang === "en" ? "✓" : "";
    el("chk-lang-hi").textContent = state.settings.ui_lang === "hi" ? "✓" : "";
    el("chk-theme-light").textContent = state.settings.theme === "light" ? "✓" : "";
    el("chk-theme-dark").textContent = state.settings.theme === "dark" ? "✓" : "";
    el("chk-theme-system").textContent = state.settings.theme === "system" ? "✓" : "";

    renderHelpFaq();
    renderShortcutsGrid();
    updateProfileUI();
  }

  async function setUiLanguage(lang) {
    state.settings.ui_lang = lang;
    el("setting-ui-lang").value = lang;
    await persistSettings({ ui_lang: lang });
    applyTranslations();
  }

  // ---------------- Markdown + Auto-Close Streaming ----------------
  function closeUnclosedMarkdown(text) {
    let out = text || "";
    const fenceCount = (out.match(/```/g) || []).length;
    if (fenceCount % 2 === 1) return out + "\n```";
    const boldCount = (out.match(/\*\*/g) || []).length;
    if (boldCount % 2 === 1) out += "**";
    const backtickCount = (out.replace(/```[\s\S]*?```/g, "").match(/`/g) || []).length;
    if (backtickCount % 2 === 1) out += "`";
    return out;
  }

  function renderMarkdown(container, rawText, isStreaming = false) {
    const src = isStreaming ? closeUnclosedMarkdown(rawText) : rawText || "";
    if (window.marked) {
      const dirty = window.marked.parse(src);
      container.innerHTML = window.DOMPurify ? window.DOMPurify.sanitize(dirty) : dirty;
    } else {
      container.textContent = src;
    }
    if (!isStreaming) {
      container.querySelectorAll("pre").forEach((pre) => {
        const code = pre.querySelector("code");
        if (code && window.hljs) window.hljs.highlightElement(code);
        if (!pre.querySelector(".code-copy-btn")) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "code-copy-btn";
          btn.setAttribute("aria-label", t("copy"));
          btn.title = t("copy");
          btn.innerHTML = ICONS.copy;
          btn.addEventListener("click", () => copyWithFeedback(code ? code.textContent : pre.textContent, btn));
          pre.appendChild(btn);
        }
      });
    }
  }

  async function copyWithFeedback(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
      const prev = btn.innerHTML;
      btn.innerHTML = ICONS.check;
      setTimeout(() => (btn.innerHTML = prev), 1500);
    } catch {
      showError(t("err_clipboard"));
    }
  }

  // ---------------- Init ----------------
  async function init() {
    loadGuestSettings();
    applyTheme(state.settings.theme, false);
    if (window.marked) window.marked.setOptions({ breaks: true, gfm: true });
    if (window.innerWidth <= 900) el("sidebar").classList.add("collapsed");

    const params = new URLSearchParams(window.location.search);
    if (params.get("auth_error")) {
      showError(params.get("auth_error"));
      window.history.replaceState({}, "", "/");
    }

    try {
      const [, cfgRes] = await Promise.all([
        loadTranslations(),
        apiFetch("/api/config"),
      ]);
      if (!cfgRes.ok) throw new Error("config failed");
      state.config = await cfgRes.json();
      applyAppIdentity();
      populateControls();
    } catch {
      showError(t("err_network"));
    }

    await refreshAuthAndData();
    applyTranslations();
    bindEvents();
  }

  function applyAppIdentity() {
    const name = state.config.app_name;
    document.title = name;
    el("header-brand").alt = name;
    el("empty-brand").textContent = name;
  }

  function loadGuestSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "null");
      if (saved) Object.assign(state.settings, saved);
    } catch {}
  }

  async function persistSettings(partial = {}) {
    Object.assign(state.settings, partial);
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
    if (state.user) {
      await apiFetch("/api/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(partial),
      }).catch(() => {});
    }
  }

  function resolveTheme(themeSetting) {
    if (themeSetting === "system") {
      return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
    }
    return themeSetting === "light" ? "light" : "dark";
  }

  function applyTheme(themeSetting, save = true) {
    state.settings.theme = themeSetting;
    const effective = resolveTheme(themeSetting);
    document.documentElement.setAttribute("data-theme", effective);
    el("hljs-theme").href =
      effective === "light" ? "/static/vendor/github.min.css" : "/static/vendor/github-dark.min.css";
    el("setting-theme").value = themeSetting;
    if (save) persistSettings({ theme: themeSetting });
    if (state.i18n.en.theme) applyTranslations();
  }

  function populateControls() {
    const { providers, focus_options, google_auth_enabled } = state.config;
    el("google-login-btn").classList.toggle("hidden", !google_auth_enabled);
    el("auth-divider").classList.toggle("hidden", !google_auth_enabled);

    const modelSel = el("model-select");
    modelSel.innerHTML = "";
    let firstAvailable = null;
    for (const [pkey, pinfo] of Object.entries(providers)) {
      const group = document.createElement("optgroup");
      group.label = pinfo.available ? pinfo.label : `${pinfo.label} (Add key)`;
      for (const m of pinfo.models) {
        const opt = document.createElement("option");
        opt.value = `${pkey}::${m}`;
        opt.textContent = m;
        opt.disabled = !pinfo.available;
        if (pinfo.available && !firstAvailable) firstAvailable = opt.value;
        group.appendChild(opt);
      }
      modelSel.appendChild(group);
    }
    const curVal = `${state.settings.default_provider}::${state.settings.default_model}`;
    const valid = Array.from(modelSel.options).find((o) => o.value === curVal && !o.disabled);
    if (valid) modelSel.value = curVal;
    else if (firstAvailable) {
      modelSel.value = firstAvailable;
      const [p, m] = firstAvailable.split("::");
      state.settings.default_provider = p;
      state.settings.default_model = m;
    }

    const focusSel = el("focus-select");
    focusSel.innerHTML = focus_options
      .map((f) => `<option value="${escapeHtml(f)}">${escapeHtml(f)}</option>`)
      .join("");
    focusSel.value = focus_options.includes(state.settings.default_focus) ? state.settings.default_focus : "Auto";

    syncSettingsInputs();
  }

  function syncSettingsInputs() {
    el("setting-ui-lang").value = state.settings.ui_lang;
    el("setting-reply-lang").value = state.settings.reply_lang;
    el("setting-temp").value = state.settings.temperature;
    el("setting-temp-val").textContent = String(state.settings.temperature);
    el("setting-tts").checked = state.settings.tts_enabled;
    el("setting-autoplay").checked = state.settings.tts_autoplay;
    el("setting-tts-voice").value = state.settings.tts_voice || "com";
    el("setting-tts-speed").value = String(state.settings.tts_speed || 1.25);
    el("setting-tts-speed-val").textContent = `${state.settings.tts_speed || 1.25}x`;
    el("setting-theme").value = state.settings.theme;
    updateUsageUI();
  }

  function updateUsageUI() {
    const used = state.settings.tokens_used || 0;
    const limit = state.settings.token_limit || 100000;
    const pct = Math.min(100, Math.round((used / limit) * 100));
    el("usage-text").textContent = `${used.toLocaleString()} / ${limit.toLocaleString()} (${pct}%)`;
    el("usage-fill").style.width = `${pct}%`;

    if (pct >= 90 && !state.tokenWarnDismissed) {
      el("token-warn-text").textContent = t("token_warn_90", {
        pct,
        used: used.toLocaleString(),
        limit: limit.toLocaleString(),
      });
      el("token-warn-toast").classList.remove("hidden");
    }
  }

  function renderSuggestionCards() {
    if (!state.config) return;
    const grid = el("suggestion-grid");
    grid.innerHTML = "";
    state.config.suggestion_cards.forEach((card) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "suggestion-card";
      btn.textContent = t(card.title_key);
      btn.addEventListener("click", () => {
        state.settings.default_focus = card.focus;
        el("focus-select").value = card.focus;
        persistSettings({ default_focus: card.focus });
        el("prompt-input").value = t(card.prompt_key);
        autoResizeTextarea();
        el("prompt-input").focus();
      });
      grid.appendChild(btn);
    });
  }

  function renderKeyStatus() {
    if (!state.config) return;
    el("provider-keys-status").innerHTML = Object.values(state.config.providers)
      .map(
        (p) =>
          `<div class="key-status-row"><span>${escapeHtml(p.label)} ${t("key_loaded")}</span><span>${p.available ? t("yes") : t("no")}</span></div>`
      )
      .join("");
  }

  // ---------------- Auth & Persistence ----------------
  async function refreshAuthAndData() {
    try {
      const me = await (await apiFetch("/api/auth/me")).json();
      state.user = me.authenticated ? me.user : null;
      if (me.authenticated && me.settings) {
        Object.assign(state.settings, me.settings);
        applyTheme(state.settings.theme, false);
        syncSettingsInputs();
        populateControls();
      }
    } catch {
      state.user = null;
    }

    updateProfileUI();
    el("account-logged-out-note").classList.toggle("hidden", Boolean(state.user));
    el("account-logged-in-controls").classList.toggle("hidden", !state.user);

    if (state.user) {
      checkGuestImportPrompt();
      const [chatsRes, projRes] = await Promise.all([apiFetch("/api/chats"), apiFetch("/api/projects")]);
      state.chats = chatsRes.ok ? await chatsRes.json() : [];
      state.projects = projRes.ok ? await projRes.json() : [];
    } else {
      state.projects = [];
      el("import-banner").classList.add("hidden");
      try {
        state.chats = JSON.parse(localStorage.getItem(GUEST_CHATS_KEY) || "[]");
      } catch {
        state.chats = [];
      }
    }

    if (!state.chats.length) await createNewChat(false);
    else state.activeChatId = state.chats[0].id;

    renderSidebar();
    renderActiveChat();
  }

  function checkGuestImportPrompt() {
    try {
      const guestChats = JSON.parse(localStorage.getItem(GUEST_CHATS_KEY) || "[]").filter(
        (c) => (c.messages || []).length > 0
      );
      if (guestChats.length > 0) {
        el("import-banner-text").textContent = t("import_guest_prompt", { n: guestChats.length });
        el("import-banner").classList.remove("hidden");
      } else {
        el("import-banner").classList.add("hidden");
      }
    } catch {
      el("import-banner").classList.add("hidden");
    }
  }

  function updateProfileUI() {
    const avatar = el("profile-avatar");
    const img = el("profile-img");
    const nameEl = el("profile-name");
    const emailEl = el("profile-email");

    if (state.user) {
      el("acct-email-header").textContent = state.user.email;
      nameEl.textContent = state.user.name || state.user.email;
      emailEl.textContent = state.user.email;
      emailEl.classList.remove("hidden");
      if (state.user.picture) {
        img.src = state.user.picture;
        img.classList.remove("hidden");
        avatar.classList.add("hidden");
      } else {
        avatar.textContent = (state.user.name || state.user.email || "U")[0].toUpperCase();
        avatar.classList.remove("hidden");
        img.classList.add("hidden");
      }
    } else {
      avatar.classList.add("hidden");
      img.classList.add("hidden");
      emailEl.classList.add("hidden");
      nameEl.textContent = t("sign_in");
    }
  }

  function saveGuestChats() {
    if (!state.user) {
      const stripped = state.chats.map((c) => ({
        ...c,
        updated_at: c.updated_at || new Date().toISOString(),
        messages: c.messages.map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          has_image: Boolean(m.has_image || m.image_b64),
          incomplete: Boolean(m.incomplete),
        })),
      }));
      localStorage.setItem(GUEST_CHATS_KEY, JSON.stringify(stripped));
    }
  }

  function getActiveChat() {
    return state.chats.find((c) => c.id === state.activeChatId) || null;
  }

  async function createNewChat(render = true) {
    const newChat = {
      id: "chat_" + Date.now() + "_" + Math.random().toString(36).slice(2, 6),
      title: t("new_chat"),
      pinned: false,
      focus: state.settings.default_focus,
      project_id: state.activeProjectId,
      updated_at: new Date().toISOString(),
      messages: [],
    };
    if (state.user) {
      const res = await apiFetch("/api/chats", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(newChat),
      });
      if (res.ok) {
        const created = await res.json();
        state.chats.unshift(created);
        state.activeChatId = created.id;
      }
    } else {
      state.chats.unshift(newChat);
      state.activeChatId = newChat.id;
      saveGuestChats();
    }
    if (render) {
      renderSidebar();
      renderActiveChat();
      el("prompt-input").focus();
    }
  }

  // ---------------- Sidebar ----------------
  function renderSidebar() {
    const scopedChats = state.activeProjectId
      ? state.chats.filter((c) => c.project_id === state.activeProjectId)
      : state.chats.filter((c) => !c.project_id);
    const pinned = scopedChats.filter((c) => c.pinned);
    const recents = scopedChats.filter((c) => !c.pinned);

    el("pinned-section").classList.toggle("hidden", pinned.length === 0);
    el("pinned-list").innerHTML = "";
    el("recents-list").innerHTML = "";

    pinned.forEach((c) => el("pinned-list").appendChild(buildChatItem(c)));
    recents.forEach((c) => el("recents-list").appendChild(buildChatItem(c)));

    const projList = el("projects-list");
    projList.innerHTML = "";
    state.projects.forEach((p) => {
      const row = document.createElement("div");
      row.className = "chat-item" + (p.id === state.activeProjectId ? " active" : "");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chat-item-btn";
      btn.textContent = p.name;
      btn.addEventListener("click", () => selectProject(p.id));
      const moreBtn = document.createElement("button");
      moreBtn.type = "button";
      moreBtn.className = "chat-more-btn";
      moreBtn.setAttribute("aria-label", t("manage"));
      moreBtn.innerHTML = ICONS.dots;
      moreBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        openProjectModal(p);
      });
      row.append(btn, moreBtn);
      projList.appendChild(row);
    });
  }

  function buildChatItem(chat) {
    const row = document.createElement("div");
    row.className = "chat-item" + (chat.id === state.activeChatId ? " active" : "");

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chat-item-btn";
    btn.textContent = chat.title || t("new_chat");
    btn.addEventListener("click", () => {
      state.activeChatId = chat.id;
      renderSidebar();
      renderActiveChat();
      if (window.innerWidth <= 900) closeSidebar();
    });

    const moreBtn = document.createElement("button");
    moreBtn.type = "button";
    moreBtn.className = "chat-more-btn";
    moreBtn.setAttribute("aria-label", "Chat options");
    moreBtn.innerHTML = ICONS.dots;
    moreBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      openChatContextMenu(chat, moreBtn);
    });

    row.append(btn, moreBtn);
    return row;
  }

  function openChatContextMenu(chat, anchor) {
    state.ctxTargetChatId = chat.id;
    el("ctx-pin").textContent = chat.pinned ? t("unpin") : t("pin");
    const writableProjects = state.projects.filter((p) => p.my_role !== "read");
    el("ctx-move-project").classList.toggle("hidden", !state.user || writableProjects.length === 0);
    el("ctx-remove-project").classList.toggle("hidden", !state.user || !chat.project_id);
    const menu = el("chat-ctx-menu");
    const rect = anchor.getBoundingClientRect();
    menu.style.top = `${Math.min(rect.bottom + 4, window.innerHeight - 200)}px`;
    menu.style.left = `${Math.min(rect.left, window.innerWidth - 180)}px`;
    menu.classList.remove("hidden");
  }

  // ---------------- Chat Rendering ----------------
  function renderActiveChat(highlightMsgId = null) {
    const chat = getActiveChat();
    const list = el("messages-list");
    const empty = el("empty-state");
    const hub = el("project-hub");
    list.innerHTML = "";
    if (!chat && state.activeProjectId) {
      empty.classList.add("hidden");
      if (hub) {
        renderProjectHub();
        hub.classList.remove("hidden");
      }
      return;
    }
    if (hub) hub.classList.add("hidden");
    if (!chat || chat.messages.length === 0) {
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    let targetNode = null;
    chat.messages.forEach((m, idx) => {
      const node = appendMessageNode(m, idx);
      if (highlightMsgId && m.id === highlightMsgId) targetNode = node;
    });
    if (targetNode) {
      targetNode.scrollIntoView({ behavior: "smooth", block: "center" });
      targetNode.classList.add("msg-highlight");
      setTimeout(() => targetNode.classList.remove("msg-highlight"), 1500);
    } else {
      scrollToBottom();
    }
  }

  function appendMessageNode(msg, msgIndex) {
    const list = el("messages-list");
    const row = document.createElement("div");
    row.className = `msg-row ${msg.role === "user" ? "user" : "assistant"}`;
    if (msg.id) row.dataset.msgId = String(msg.id);

    if (msg.role === "user") {
      const chip = document.createElement("div");
      chip.className = "user-chip";
      if (msg.thumbUrl) {
        const img = document.createElement("img");
        img.src = msg.thumbUrl;
        img.alt = "Attached image";
        img.className = "user-thumb";
        chip.appendChild(img);
      }
      const txt = document.createElement("div");
      txt.textContent = msg.content || "";
      chip.appendChild(txt);
      row.appendChild(chip);
    } else {
      const genImgSrc = msg.imageUrl || msg.image_url;
      if (genImgSrc) {
        const wrap = document.createElement("div");
        wrap.className = "gen-image-wrap";
        const img = document.createElement("img");
        img.src = genImgSrc;
        img.alt = "Generated image";
        img.className = "gen-image";
        img.addEventListener("click", () => openImageViewer(genImgSrc));
        const btnRow = document.createElement("div");
        btnRow.className = "gen-image-actions";
        const dl = document.createElement("a");
        dl.href = genImgSrc;
        dl.download = "percepta-image.png";
        dl.className = "btn-secondary btn-sm";
        dl.textContent = t("download_image");
        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "btn-secondary btn-sm";
        editBtn.textContent = t("edit_image");
        editBtn.addEventListener("click", () => startEditFromImage(genImgSrc));
        btnRow.append(dl, editBtn);
        wrap.append(img, btnRow);
        row.appendChild(wrap);
      }
      const prose = document.createElement("div");
      prose.className = "assistant-prose";
      renderMarkdown(prose, msg.content || "", false);
      row.appendChild(prose);

      const actions = document.createElement("div");
      actions.className = "msg-actions";
      const copyBtn = makeActionBtn(t("copy"), ICONS.copy, () => copyWithFeedback(msg.content || "", copyBtn));
      const listenBtn = makeActionBtn(t("listen"), ICONS.listen, () => playTTS(msg.content || ""));
      const regenBtn = makeActionBtn(t("regenerate"), ICONS.regen, () => regenerateAt(msgIndex));
      const shareBtn = makeActionBtn(t("share"), ICONS.share, () => shareActiveChat());
      actions.append(copyBtn, listenBtn, regenBtn, shareBtn);
      row.appendChild(actions);
      row._prose = prose;
    }

    list.appendChild(row);
    return row;
  }

  function makeActionBtn(label, svg, onClick) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "msg-action-btn";
    btn.title = label;
    btn.setAttribute("aria-label", label);
    btn.innerHTML = svg;
    btn.addEventListener("click", onClick);
    return btn;
  }

  // ---------------- Send & SSE ----------------
  async function handleSend(override = null) {
    if (state.streaming) return;
    const promptInput = el("prompt-input");
    const prompt = override ? override.prompt : promptInput.value.trim();
    const imgItems = override ? override.images : [...state.attachments.images];
    const fileItems = override ? override.files : [...state.attachments.files];
    const audioItem = override ? override.audio : state.attachments.audio;

    if (!prompt && !imgItems.length && !fileItems.length && !audioItem) return;

    const activeProj = state.activeProjectId
      ? state.projects.find((p) => p.id === state.activeProjectId)
      : null;
    if (activeProj && activeProj.my_role === "read") {
      showError(t("read_only_badge"));
      return;
    }

    let chat = getActiveChat();
    if (!chat) {
      await createNewChat(false);
      chat = getActiveChat();
      if (!chat) return;
      el("project-hub")?.classList.add("hidden");
      renderSidebar();
    }

    const isImageGenPrompt =
      !fileItems.length &&
      !audioItem &&
      (/\b(create|generate|draw|make|paint|render)\b.*\b(image|picture|photo|illustration|drawing|sketch|art|pic)\b/i.test(prompt) ||
       /\b(image|picture|photo|pic)\b.*\b(create|generate|draw|make|banao)\b/i.test(prompt));

    if (state.imageGenMode || isImageGenPrompt) {
      await handleImageGeneration(prompt, chat, imgItems);
      return;
    }

    const pinfo = state.config?.providers?.[state.settings.default_provider];
    if (!pinfo?.available) {
      showError(`${pinfo?.label || "Provider"} key missing.`);
      return;
    }
    if (imgItems.length && !pinfo.capabilities?.vision) {
      showError(t("err_no_vision"));
      return;
    }

    hideError();
    state.lastRetryPayload = { prompt, images: imgItems, files: fileItems, audio: audioItem };

    let firstImageB64 = null;
    let firstThumbUrl = null;
    if (imgItems.length) {
      const blob = imgItems[0].processedBlob || imgItems[0].file;
      const dataUrl = await blobToDataUrl(blob);
      firstThumbUrl = dataUrl;
      firstImageB64 = dataUrl.split(",")[1];
    }

    const displayPrompt = prompt || (audioItem ? "[Voice]" : "[Attachment]");
    const priorHistory = chat.messages.slice();

    if (!override?.isRegenerate) {
      const userMsg = {
        id: Date.now(),
        role: "user",
        content: displayPrompt,
        has_image: Boolean(imgItems.length),
        image_b64: firstImageB64,
        thumbUrl: firstThumbUrl,
      };
      chat.messages.push(userMsg);
      chat.updated_at = new Date().toISOString();
      if (!chat.title || chat.title === "New chat" || chat.title === t("new_chat")) {
        chat.title = displayPrompt.slice(0, 40);
        if (state.user) {
          apiFetch(`/api/chats/${chat.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: chat.title }),
          });
        }
        renderSidebar();
      }
      if (state.user) {
        apiFetch(`/api/chats/${chat.id}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ role: "user", content: displayPrompt, has_image: Boolean(imgItems.length) }),
        }).then(async (r) => {
          if (r.ok) userMsg.id = (await r.json()).id;
        });
      }
      el("empty-state").classList.add("hidden");
      appendMessageNode(userMsg, chat.messages.length - 1);
      promptInput.value = "";
      autoResizeTextarea();
      clearAllAttachments();
    }

    const assistantMsg = { id: Date.now() + 1, role: "model", content: "", incomplete: true };
    chat.messages.push(assistantMsg);
    const assistantRow = appendMessageNode(assistantMsg, chat.messages.length - 1);
    assistantRow._prose.innerHTML = `<span class="thinking-indicator"><span class="thinking-dot"></span><span>${escapeHtml(t("thinking"))}</span></span>`;
    scrollToBottom();

    state.streaming = true;
    el("send-btn").disabled = true;

    const form = new FormData();
    form.append("prompt", prompt);
    form.append("focus", state.settings.default_focus);
    form.append("provider", state.settings.default_provider);
    form.append("model", state.settings.default_model);
    form.append("temperature", String(state.settings.temperature));
    form.append("reply_lang", state.settings.reply_lang);
    form.append("history_json", JSON.stringify(priorHistory.map((m) => ({
      role: m.role,
      content: m.content,
      has_image: Boolean(m.has_image),
      image_b64: m.image_b64 || null,
      incomplete: Boolean(m.incomplete),
    }))));
    if (state.activeProjectId) form.append("project_id", String(state.activeProjectId));
    imgItems.forEach((it) => form.append("images", it.processedBlob || it.file, it.file.name || "image.jpg"));
    fileItems.forEach((it) => form.append("files", it.file, it.file.name));
    if (audioItem) form.append("audio", audioItem.blob, "voice.wav");

    let sawDone = false;
    try {
      const res = await apiFetch("/api/chat", { method: "POST", body: form });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.message || t("err_network"));
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let renderScheduled = false;
      const scheduleStreamRender = () => {
        if (renderScheduled) return;
        renderScheduled = true;
        requestAnimationFrame(() => {
          renderScheduled = false;
          renderMarkdown(assistantRow._prose, assistantMsg.content, true);
          scrollToBottom();
        });
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";

        for (const frame of frames) {
          const parsed = parseSse(frame);
          if (!parsed) continue;
          if (parsed.event === "token") {
            assistantMsg.content += parsed.data.text || "";
            scheduleStreamRender();
          } else if (parsed.event === "error") {
            throw new Error(parsed.data.message || t("err_network"));
          } else if (parsed.event === "done") {
            sawDone = true;
            if (typeof parsed.data.tokens_used === "number") {
              state.settings.tokens_used = parsed.data.tokens_used;
              state.settings.token_limit = parsed.data.token_limit || state.settings.token_limit;
            } else if (typeof parsed.data.delta_tokens === "number") {
              state.settings.tokens_used = (state.settings.tokens_used || 0) + parsed.data.delta_tokens;
              localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
            }
            updateUsageUI();
          }
        }
      }

      if (!sawDone) throw new Error(t("err_network"));

      assistantMsg.incomplete = false;
      renderMarkdown(assistantRow._prose, assistantMsg.content, false);
      if (state.user) {
        apiFetch(`/api/chats/${chat.id}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ role: "model", content: assistantMsg.content, has_image: false }),
        }).then(async (r) => {
          if (r.ok) assistantMsg.id = (await r.json()).id;
        });
      }
      saveGuestChats();

      const shouldAutoTts =
        state.settings.tts_enabled && (state.settings.tts_autoplay || state.settings.default_focus === "Tutor");
      if (shouldAutoTts && assistantMsg.content) playTTS(assistantMsg.content);
    } catch (err) {
      assistantMsg.incomplete = true;
      if (!assistantMsg.content) {
        chat.messages.pop();
        assistantRow.remove();
      }
      showError(err.message || t("err_network"), true);
    } finally {
      state.streaming = false;
      el("send-btn").disabled = false;
      saveGuestChats();
    }
  }

  async function handleImageGeneration(prompt, chat, imgItems = []) {
    hideError();
    let sourceDataUrl = null;
    if (imgItems.length) {
      sourceDataUrl = await blobToDataUrl(imgItems[0].processedBlob || imgItems[0].file);
    }
    const priorHistory = chat.messages.slice(-6).map((m) => ({ role: m.role, content: m.content }));
    const userMsg = { id: Date.now(), role: "user", content: prompt, thumbUrl: sourceDataUrl };
    chat.messages.push(userMsg);
    chat.updated_at = new Date().toISOString();
    if (!chat.title || chat.title === "New chat" || chat.title === t("new_chat")) {
      chat.title = prompt.slice(0, 40);
      if (state.user) {
        apiFetch(`/api/chats/${chat.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title: chat.title }),
        });
      }
      renderSidebar();
    }
    if (state.user) {
      apiFetch(`/api/chats/${chat.id}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: "user", content: prompt, has_image: Boolean(sourceDataUrl) }),
      }).then(async (r) => {
        if (r.ok) userMsg.id = (await r.json()).id;
      });
    }
    el("empty-state").classList.add("hidden");
    appendMessageNode(userMsg, chat.messages.length - 1);
    el("prompt-input").value = "";
    autoResizeTextarea();
    clearAllAttachments();
    state.imageGenMode = false;
    el("create-image-btn").classList.remove("active");
    renderAttachmentBar();
    scrollToBottom();

    state.streaming = true;
    el("send-btn").disabled = true;

    // Typewriter loading status row in chat
    const loadingRow = document.createElement("div");
    loadingRow.className = "msg-row assistant";
    const statusEl = document.createElement("div");
    statusEl.className = "gen-status-text";
    loadingRow.appendChild(statusEl);
    el("messages-list").appendChild(loadingRow);
    scrollToBottom();

    const sentences = [t("img_gen_s1"), t("img_gen_s2"), t("img_gen_s3")];
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let stopTypewriter = () => {};
    if (reducedMotion) {
      statusEl.textContent = sentences[0];
    } else {
      let sIdx = 0;
      let cIdx = 0;
      let timer = null;
      const step = () => {
        const target = sentences[sIdx];
        if (cIdx <= target.length) {
          statusEl.textContent = target.slice(0, cIdx);
          cIdx += 1;
          timer = setTimeout(step, 40);
        } else {
          timer = setTimeout(() => {
            sIdx = (sIdx + 1) % sentences.length;
            cIdx = 0;
            step();
          }, 1100);
        }
      };
      step();
      stopTypewriter = () => clearTimeout(timer);
    }

    try {
      const res = await apiFetch("/api/image/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt,
          provider: state.settings.default_provider,
          history: priorHistory,
          source_image_data_url: sourceDataUrl,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || t("err_network"));
      stopTypewriter();
      loadingRow.remove();
      const assistantMsg = {
        id: Date.now() + 1,
        role: "model",
        content: data.caption || "",
        imageUrl: data.image_data_url,
      };
      chat.messages.push(assistantMsg);
      if (state.user) {
        apiFetch(`/api/chats/${chat.id}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            role: "model",
            content: data.caption || "",
            has_image: false,
            image_url: data.image_data_url || "",
          }),
        }).then(async (r) => {
          if (r.ok) assistantMsg.id = (await r.json()).id;
        });
      }
      appendMessageNode(assistantMsg, chat.messages.length - 1);
      saveGuestChats();
      scrollToBottom();
    } catch (err) {
      stopTypewriter();
      loadingRow.remove();
      showError(err.message || t("err_network"));
    } finally {
      state.streaming = false;
      el("send-btn").disabled = false;
    }
  }

  function regenerateAt(msgIndex) {
    const chat = getActiveChat();
    if (!chat || state.streaming) return;
    let userMsg = null;
    for (let i = msgIndex - 1; i >= 0; i--) {
      if (chat.messages[i].role === "user") {
        userMsg = chat.messages[i];
        break;
      }
    }
    if (!userMsg) return;
    chat.messages = chat.messages.slice(0, msgIndex);
    renderActiveChat();
    handleSend({ prompt: userMsg.content, images: [], files: [], audio: null, isRegenerate: true });
  }

  function parseSse(frame) {
    let event = "message";
    let dataStr = "";
    for (const line of frame.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
    }
    if (!dataStr) return null;
    try {
      return { event, data: JSON.parse(dataStr) };
    } catch {
      return null;
    }
  }

  // ---------------- Search Modal (FTS5 / Guest) ----------------
  let searchDebounce = null;
  function openSearchModal() {
    el("search-modal").classList.remove("hidden");
    const inp = el("search-modal-input");
    inp.value = "";
    inp.focus();
    runSearch("");
  }

  function scheduleSearch() {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => runSearch(el("search-modal-input").value), 200);
  }

  async function runSearch(query) {
    const q = query.trim();
    let results = [];
    if (state.user) {
      if (q.length === 1) {
        renderSearchResults([]);
        return;
      }
      const res = await apiFetch(`/api/search?q=${encodeURIComponent(q)}`);
      if (res.ok) results = await res.json();
    } else {
      results = searchGuestChats(q);
    }
    state.searchResults = results;
    state.searchSelectedIdx = 0;
    renderSearchResults(results);
  }

  function searchGuestChats(q) {
    if (!q) {
      return state.chats.slice(0, 5).map((c) => ({
        chat_id: c.id,
        message_id: null,
        title: c.title,
        snippet: "",
        updated_at: c.updated_at || new Date().toISOString(),
      }));
    }
    if (q.length < 2) return [];
    const low = q.toLowerCase();
    const out = [];
    for (const c of state.chats) {
      let matched = false;
      for (const m of c.messages || []) {
        const idx = (m.content || "").toLowerCase().indexOf(low);
        if (idx !== -1) {
          const start = Math.max(0, idx - 24);
          const raw = m.content.slice(start, idx + q.length + 40);
          const escaped = escapeHtml(raw).replace(
            new RegExp(`(${escapeRegex(q)})`, "ig"),
            "<mark>$1</mark>"
          );
          out.push({
            chat_id: c.id,
            message_id: m.id,
            title: c.title,
            snippet: escaped,
            updated_at: c.updated_at || new Date().toISOString(),
          });
          matched = true;
          break;
        }
      }
      if (!matched && (c.title || "").toLowerCase().includes(low)) {
        out.push({
          chat_id: c.id,
          message_id: null,
          title: c.title,
          snippet: "",
          updated_at: c.updated_at || new Date().toISOString(),
        });
      }
      if (out.length >= 20) break;
    }
    return out;
  }

  function groupLabelForDate(isoStr) {
    const d = isoStr ? new Date(isoStr) : new Date();
    const now = new Date();
    const diffDays = Math.floor((new Date(now.toDateString()) - new Date(d.toDateString())) / 86400000);
    if (diffDays <= 0) return t("group_today");
    if (diffDays === 1) return t("group_yesterday");
    if (diffDays <= 7) return t("group_prev_7");
    return t("group_older");
  }

  function renderSearchResults(results) {
    const box = el("search-results");
    box.innerHTML = "";
    if (!results.length) {
      box.innerHTML = `<div class="muted-label" style="padding:12px;">${escapeHtml(t("search_empty"))}</div>`;
      return;
    }

    let lastGroup = "";
    results.forEach((r, idx) => {
      const grp = groupLabelForDate(r.updated_at);
      if (grp !== lastGroup) {
        lastGroup = grp;
        const gEl = document.createElement("div");
        gEl.className = "search-group-label";
        gEl.textContent = grp;
        box.appendChild(gEl);
      }

      const item = document.createElement("button");
      item.type = "button";
      item.className = "search-result-item" + (idx === state.searchSelectedIdx ? " selected" : "");
      item.dataset.idx = String(idx);

      const top = document.createElement("div");
      top.className = "search-result-top";
      top.innerHTML = `<span>${escapeHtml(r.title)}</span><span class="search-result-date">${escapeHtml(grp)}</span>`;
      item.appendChild(top);

      if (r.snippet) {
        const snip = document.createElement("div");
        snip.className = "search-result-snip";
        snip.innerHTML = window.DOMPurify ? window.DOMPurify.sanitize(r.snippet, { ALLOWED_TAGS: ["mark"] }) : r.snippet;
        item.appendChild(snip);
      }

      item.addEventListener("click", () => openSearchResult(r));
      box.appendChild(item);
    });
  }

  function openSearchResult(r) {
    el("search-modal").classList.add("hidden");
    state.activeChatId = r.chat_id;
    renderSidebar();
    renderActiveChat(r.message_id);
  }

  // ---------------- Attachments & Image Drawer ----------------
  function addFiles(fileList) {
    const maxCount = state.config?.max_attachments || 5;
    const maxBytes = state.config?.max_file_bytes || 10 * 1024 * 1024;
    let currentCount = state.attachments.images.length + state.attachments.files.length + (state.attachments.audio ? 1 : 0);

    for (const file of fileList) {
      if (currentCount + 1 > maxCount) {
        showError(`Maximum ${maxCount} attachments allowed.`);
        break;
      }
      if (file.size > maxBytes) {
        showError(`${file.name} exceeds 10 MB.`);
        continue;
      }
      if (file.type.startsWith("image/")) {
        const pinfo = state.config?.providers?.[state.settings.default_provider];
        if (pinfo && !pinfo.capabilities?.vision) {
          showError(t("err_no_vision"));
          continue;
        }
        const item = {
          id: "img_" + Date.now() + "_" + Math.random().toString(36).slice(2, 5),
          file,
          url: URL.createObjectURL(file),
          processedBlob: null,
          processedUrl: null,
          grayscale: false,
          edge: false,
          brightness: 1.0,
          contrast: 1.0,
        };
        state.attachments.images.push(item);
        currentCount++;
        openImageDrawer(item.id);
      } else {
        state.attachments.files.push({ id: "file_" + Date.now() + "_" + Math.random().toString(36).slice(2, 5), file });
        currentCount++;
      }
    }
    renderAttachmentBar();
  }

  function renderAttachmentBar() {
    const bar = el("attachment-bar");
    bar.innerHTML = "";
    const { images, files, audio } = state.attachments;
    if (!images.length && !files.length && !audio && !state.imageGenMode) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");

    if (state.imageGenMode) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      const lbl = document.createElement("span");
      lbl.textContent = t("image_mode_chip");
      const rem = document.createElement("button");
      rem.type = "button";
      rem.className = "chip-remove";
      rem.textContent = "×";
      rem.addEventListener("click", () => {
        state.imageGenMode = false;
        renderAttachmentBar();
      });
      chip.append(lbl, rem);
      bar.appendChild(chip);
    }

    images.forEach((img) => {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      const trig = document.createElement("button");
      trig.type = "button";
      trig.className = "chip-trigger";
      trig.innerHTML = `<img class="attach-thumb" src="${img.processedUrl || img.url}" alt="" /><span>${escapeHtml(img.file.name || "Photo")}</span>`;
      trig.addEventListener("click", () => openImageDrawer(img.id));
      const rem = document.createElement("button");
      rem.type = "button";
      rem.className = "chip-remove";
      rem.textContent = "×";
      rem.addEventListener("click", () => {
        URL.revokeObjectURL(img.url);
        state.attachments.images = state.attachments.images.filter((x) => x.id !== img.id);
        if (state.activeImageId === img.id) el("image-drawer").classList.add("hidden");
        renderAttachmentBar();
      });
      chip.append(trig, rem);
      bar.appendChild(chip);
    });

    files.forEach((f) => {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      const lbl = document.createElement("span");
      lbl.textContent = f.file.name;
      const rem = document.createElement("button");
      rem.type = "button";
      rem.className = "chip-remove";
      rem.textContent = "×";
      rem.addEventListener("click", () => {
        state.attachments.files = state.attachments.files.filter((x) => x.id !== f.id);
        renderAttachmentBar();
      });
      chip.append(lbl, rem);
      bar.appendChild(chip);
    });

    if (audio) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      const lbl = document.createElement("span");
      lbl.textContent = `Audio (${formatDuration(audio.durationSec)})`;
      const rem = document.createElement("button");
      rem.type = "button";
      rem.className = "chip-remove";
      rem.textContent = "×";
      rem.addEventListener("click", () => {
        state.attachments.audio = null;
        renderAttachmentBar();
      });
      chip.append(lbl, rem);
      bar.appendChild(chip);
    }
  }

  function clearAllAttachments() {
    state.attachments.images.forEach((i) => URL.revokeObjectURL(i.url));
    state.attachments = { images: [], files: [], audio: null };
    state.activeImageId = null;
    el("image-drawer").classList.add("hidden");
    renderAttachmentBar();
  }

  function openImageDrawer(imgId) {
    const item = state.attachments.images.find((x) => x.id === imgId);
    if (!item) return;
    state.activeImageId = imgId;
    el("opt-grayscale").checked = item.grayscale;
    el("opt-edge").checked = item.edge;
    el("opt-brightness").value = String(item.brightness);
    el("opt-contrast").value = String(item.contrast);
    el("val-brightness").textContent = String(item.brightness);
    el("val-contrast").textContent = String(item.contrast);
    el("drawer-preview-img").src = item.processedUrl || item.url;
    el("image-drawer").classList.remove("hidden");
    requestImagePreview();
  }

  let previewDebounce = null;
  function scheduleImagePreview() {
    const item = state.attachments.images.find((x) => x.id === state.activeImageId);
    if (!item) return;
    item.grayscale = el("opt-grayscale").checked;
    item.edge = el("opt-edge").checked;
    item.brightness = parseFloat(el("opt-brightness").value);
    item.contrast = parseFloat(el("opt-contrast").value);
    clearTimeout(previewDebounce);
    previewDebounce = setTimeout(requestImagePreview, 250);
  }

  async function requestImagePreview() {
    const item = state.attachments.images.find((x) => x.id === state.activeImageId);
    if (!item) return;
    const form = new FormData();
    form.append("image", item.file);
    form.append("grayscale", String(item.grayscale));
    form.append("edge_detection", String(item.edge));
    form.append("brightness", String(item.brightness));
    form.append("contrast", String(item.contrast));
    try {
      const res = await apiFetch("/api/preview", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || "Preview failed.");
      item.processedUrl = data.preview_data_url;
      item.processedBlob = await (await fetch(data.preview_data_url)).blob();
      el("drawer-preview-img").src = data.preview_data_url;
      el("image-meta-grid").innerHTML = `
        <div><div>${escapeHtml(t("dimensions"))}</div><div>${escapeHtml(data.metadata.dimensions)}</div></div>
        <div><div>${escapeHtml(t("aspect_ratio"))}</div><div>${escapeHtml(data.metadata.aspect_ratio)}</div></div>
        <div><div>${escapeHtml(t("color_mode"))}</div><div>${escapeHtml(data.metadata.mode)}</div></div>
        <div><div>${escapeHtml(t("resolution"))}</div><div>${escapeHtml(data.metadata.megapixels)}</div></div>
      `;
      renderAttachmentBar();
    } catch (err) {
      showError(err.message);
    }
  }

  // ---------------- Voice Recording (16-bit PCM WAV) ----------------
  async function toggleRecording() {
    if (state.recording.active) stopRecording(false);
    else await startRecording();
  }

  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia) {
      showError(t("err_mic_denied"));
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      state.recording = { ...state.recording, stream, recorder, chunks: [], active: true, mode: "attach", startedAt: Date.now() };
      recorder.ondataavailable = (e) => { if (e.data.size > 0) state.recording.chunks.push(e.data); };
      recorder.onstop = async () => {
        const dur = Math.max(1, Math.round((Date.now() - state.recording.startedAt) / 1000));
        const recMode = state.recording.mode;
        cleanupRecording();
        if (recMode === "cancel") return;
        const raw = new Blob(state.recording.chunks, { type: recorder.mimeType || "audio/webm" });
        const wav = await encodeWav16(raw);
        if (recMode === "transcribe") {
          const form = new FormData();
          form.append("audio", wav, "voice.wav");
          try {
            const res = await apiFetch("/api/audio/transcribe", { method: "POST", body: form });
            const data = await res.json();
            if (!res.ok) throw new Error(data.message || t("err_network"));
            const inp = el("prompt-input");
            inp.value = inp.value ? `${inp.value.trim()} ${data.text}` : data.text;
            autoResizeTextarea();
            inp.focus();
          } catch (err) {
            showError(err.message || t("err_network"));
          }
          return;
        }
        state.attachments.audio = { blob: wav, durationSec: dur };
        renderAttachmentBar();
      };
      recorder.start();
      el("prompt-input").classList.add("hidden");
      el("recording-bar").classList.remove("hidden");
      state.recording.timerId = setInterval(() => {
        el("rec-timer").textContent = formatDuration(Math.floor((Date.now() - state.recording.startedAt) / 1000));
      }, 250);
      drawWaveform(stream);
    } catch {
      showError(t("err_mic_denied"));
    }
  }

  function stopRecording(mode = "attach") {
    if (!state.recording.active) return;
    state.recording.mode = typeof mode === "boolean" ? (mode ? "cancel" : "attach") : mode;
    state.recording.active = false;
    state.recording.recorder?.stop();
    state.recording.stream?.getTracks().forEach((x) => x.stop());
  }

  function cleanupRecording() {
    clearInterval(state.recording.timerId);
    cancelAnimationFrame(state.recording.animId);
    state.recording.audioCtx?.close().catch(() => {});
    state.recording.audioCtx = null;
    el("recording-bar").classList.add("hidden");
    el("prompt-input").classList.remove("hidden");
    el("rec-timer").textContent = "00:00";
  }

  function drawWaveform(stream) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    state.recording.audioCtx = ctx;
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 64;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    const canvas = el("rec-waveform");
    const c2d = canvas.getContext("2d");
    const tick = () => {
      if (!state.recording.active) return;
      state.recording.animId = requestAnimationFrame(tick);
      analyser.getByteFrequencyData(data);
      c2d.clearRect(0, 0, canvas.width, canvas.height);
      c2d.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
      for (let i = 0; i < data.length; i++) {
        const x = i * 6;
        if (x > canvas.width) break;
        const h = Math.max(2, (data[i] / 255) * canvas.height);
        c2d.fillRect(x, (canvas.height - h) / 2, 3, h);
      }
    };
    tick();
  }

  async function encodeWav16(blob) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    const audioBuf = await ctx.decodeAudioData(await blob.arrayBuffer());
    await ctx.close();
    const samples = audioBuf.getChannelData(0);
    const sr = audioBuf.sampleRate;
    const buf = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buf);
    const ascii = (off, s) => [...s].forEach((ch, idx) => view.setUint8(off + idx, ch.charCodeAt(0)));
    ascii(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    ascii(8, "WAVE");
    ascii(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sr, true);
    view.setUint32(28, sr * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    ascii(36, "data");
    view.setUint32(40, samples.length * 2, true);
    let off = 44;
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      off += 2;
    }
    return new Blob([view], { type: "audio/wav" });
  }

  // ---------------- TTS ----------------
  async function playTTS(text) {
    if (!text.trim()) return;
    if (state.audioPlayer) {
      state.audioPlayer.pause();
      state.audioPlayer = null;
    }
    try {
      const res = await apiFetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          lang: state.settings.reply_lang === "auto" ? "auto" : state.settings.reply_lang,
          reply_lang: state.settings.reply_lang,
          tld: state.settings.tts_voice || "com",
        }),
      });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).message || "TTS failed.");
      const url = URL.createObjectURL(await res.blob());
      const audio = new Audio(url);
      audio.playbackRate = state.settings.tts_speed || 1.25;
      state.audioPlayer = audio;
      audio.onended = () => URL.revokeObjectURL(url);
      await audio.play();
    } catch (err) {
      showError(err.message);
    }
  }

  // ---------------- Webcam ----------------
  async function openWebcam() {
    if (!navigator.mediaDevices?.getUserMedia) {
      showError(t("err_webcam_denied"));
      return;
    }
    try {
      state.webcamStream = await navigator.mediaDevices.getUserMedia({ video: true });
      el("webcam-video").srcObject = state.webcamStream;
      el("webcam-modal").classList.remove("hidden");
    } catch {
      showError(t("err_webcam_denied"));
    }
  }

  function closeWebcam() {
    state.webcamStream?.getTracks().forEach((x) => x.stop());
    state.webcamStream = null;
    el("webcam-video").srcObject = null;
    el("webcam-modal").classList.add("hidden");
  }

  function captureWebcam() {
    const vid = el("webcam-video");
    const canvas = document.createElement("canvas");
    canvas.width = vid.videoWidth || 640;
    canvas.height = vid.videoHeight || 480;
    canvas.getContext("2d").drawImage(vid, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (blob) addFiles([new File([blob], "photo.jpg", { type: "image/jpeg" })]);
      closeWebcam();
    }, "image/jpeg", 0.92);
  }

  // ---------------- Help & Shortcuts ----------------
  function renderHelpFaq(filter = "") {
    const list = el("help-faq-list");
    list.innerHTML = "";
    const low = filter.trim().toLowerCase();
    for (let i = 1; i <= 8; i++) {
      const q = t(`faq_${i}_q`);
      const a = t(`faq_${i}_a`);
      if (low && !q.toLowerCase().includes(low) && !a.toLowerCase().includes(low)) continue;
      const det = document.createElement("details");
      det.className = "faq-item";
      det.innerHTML = `<summary>${escapeHtml(q)}</summary><p>${escapeHtml(a)}</p>`;
      list.appendChild(det);
    }
  }

  function renderShortcutsGrid() {
    const items = [
      ["sc_send", "Enter"],
      ["sc_newline", "Shift + Enter"],
      ["sc_search", "Ctrl + K"],
      ["sc_focus_composer", "/"],
      ["sc_sidebar", "Ctrl + B"],
      ["sc_mic", "Ctrl + Shift + M"],
      ["sc_shortcuts", "?"],
      ["sc_esc", "Esc"],
    ];
    el("shortcuts-grid").innerHTML = items
      .map(([k, keys]) => `<div>${escapeHtml(t(k))}</div><div><span class="kbd">${escapeHtml(keys)}</span></div>`)
      .join("");
  }

  // ---------------- Projects & Share ----------------
  function renderProjectFiles(project, container) {
    const canEdit = project.my_role !== "read";
    const files = project.files || [];
    container.innerHTML = "";
    if (!files.length) {
      container.innerHTML = `<div class="muted-label">-</div>`;
      return;
    }
    files.forEach((f) => {
      const row = document.createElement("div");
      row.className = "project-file-row";
      const nameSpan = document.createElement("span");
      nameSpan.textContent = f.filename;
      row.appendChild(nameSpan);
      if (canEdit) {
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "text-btn";
        delBtn.textContent = "×";
        delBtn.setAttribute("aria-label", t("delete"));
        delBtn.addEventListener("click", async (e) => {
          e.stopPropagation();
          const res = await apiFetch(`/api/projects/${project.id}/files/${f.id}`, { method: "DELETE" });
          if (res.ok) {
            project.files = project.files.filter((x) => x.id !== f.id);
            if (state.activeProjectId === project.id) renderProjectHub();
          }
        });
        row.appendChild(delBtn);
      }
      container.appendChild(row);
    });
  }

  function renderProjectHub() {
    const proj = state.projects.find((p) => p.id === state.activeProjectId);
    if (!proj) return;
    const canEdit = proj.my_role !== "read";
    el("project-hub-title").textContent = proj.name + (proj.my_role === "read" ? ` (${t("read_only_badge")})` : "");
    el("project-hub-add-file").classList.toggle("hidden", !canEdit);
    renderProjectFiles(proj, el("project-hub-files"));
    el("project-hub-inst").textContent = (proj.instructions || "").trim() || t("project_no_instructions");

    const chatsWrap = el("project-hub-chats");
    chatsWrap.innerHTML = "";
    const projChats = state.chats.filter((c) => c.project_id === proj.id);
    if (!projChats.length) {
      chatsWrap.innerHTML = `<div class="muted-label">${escapeHtml(t("project_no_chats"))}</div>`;
      return;
    }
    projChats.forEach((c) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "project-hub-chat-row";
      const title = document.createElement("span");
      title.className = "project-hub-chat-title";
      title.textContent = c.title || t("new_chat");
      const meta = document.createElement("span");
      meta.className = "project-hub-chat-meta";
      const msgCount = (c.messages || []).length;
      meta.textContent = `${msgCount} ${msgCount === 1 ? "msg" : "msgs"}`;
      btn.append(title, meta);
      btn.addEventListener("click", () => {
        state.activeChatId = c.id;
        renderSidebar();
        renderActiveChat();
      });
      chatsWrap.appendChild(btn);
    });
  }

  function selectProject(projectId) {
    state.activeProjectId = projectId;
    state.activeChatId = null;
    renderSidebar();
    renderActiveChat();
  }

  function renderProjectMembers(project) {
    const list = el("project-members-list");
    const isOwner = project.my_role === "owner";
    el("project-member-add-row").classList.toggle("hidden", !isOwner);
    const members = project.members || [];
    if (!members.length) {
      list.innerHTML = `<div class="muted-label">-</div>`;
      return;
    }
    list.innerHTML = "";
    members.forEach((m) => {
      const row = document.createElement("div");
      row.className = "member-row";
      const info = document.createElement("span");
      info.textContent = `${m.email} (${m.role})`;
      row.appendChild(info);
      if (isOwner) {
        const actions = document.createElement("div");
        const roleSel = document.createElement("select");
        roleSel.className = "select-inline";
        roleSel.innerHTML = `<option value="read">${escapeHtml(t("role_read"))}</option><option value="write">${escapeHtml(t("role_write"))}</option>`;
        roleSel.value = m.role;
        roleSel.addEventListener("change", async () => {
          await apiFetch(`/api/projects/${project.id}/members/${m.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ role: roleSel.value }),
          });
          m.role = roleSel.value;
          info.textContent = `${m.email} (${m.role})`;
        });
        const rem = document.createElement("button");
        rem.type = "button";
        rem.className = "text-btn";
        rem.textContent = "×";
        rem.addEventListener("click", async () => {
          await apiFetch(`/api/projects/${project.id}/members/${m.id}`, { method: "DELETE" });
          project.members = project.members.filter((x) => x.id !== m.id);
          renderProjectMembers(project);
        });
        actions.append(roleSel, rem);
        row.appendChild(actions);
      }
      list.appendChild(row);
    });
  }

  function openProjectModal(project = null) {
    if (!state.user) return openAuthModal();
    state.editingProjectId = project ? project.id : null;
    el("project-modal-title").textContent = project ? project.name : t("new_project");
    el("project-name-input").value = project ? project.name : "";
    el("project-inst-input").value = project ? project.instructions || "" : "";
    const isOwner = !project || project.my_role === "owner";
    el("project-delete-btn").classList.toggle("hidden", !project || !isOwner);
    el("project-save-btn").classList.toggle("hidden", Boolean(project && project.my_role === "read"));
    el("project-members-section").classList.toggle("hidden", !project);
    if (project) {
      renderProjectMembers(project);
    }
    el("project-modal").classList.remove("hidden");
  }

  async function shareActiveChat(targetChatId = null) {
    const chat = targetChatId ? state.chats.find((c) => c.id === targetChatId) : getActiveChat();
    if (!chat || !chat.messages.length) {
      showError(t("err_no_share"));
      return;
    }
    const res = await apiFetch("/api/share", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chat.id, title: chat.title, messages: chat.messages }),
    });
    const data = await res.json();
    if (!res.ok) return showError(data.message || t("err_network"));
    state.activeShareId = data.id;
    el("share-url-input").value = `${window.location.origin}${data.url}`;
    el("share-modal").classList.remove("hidden");
  }

  // ---------------- Auth Modal ----------------
  let isSignupMode = false;
  function openAuthModal() {
    isSignupMode = false;
    updateAuthModalMode();
    el("auth-error").classList.add("hidden");
    el("auth-modal").classList.remove("hidden");
  }

  function updateAuthModalMode() {
    el("auth-modal-title").textContent = isSignupMode ? t("create_account") : t("sign_in");
    el("auth-name-wrap").classList.toggle("hidden", !isSignupMode);
    el("auth-submit-btn").textContent = isSignupMode ? t("create_account") : t("sign_in");
    el("auth-switch-btn").textContent = isSignupMode ? t("already_account") : t("switch_to_signup");
  }

  // ---------------- Helpers ----------------
  function autoResizeTextarea() {
    const ta = el("prompt-input");
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 132) + "px";
  }

  function scrollToBottom() {
    const s = el("chat-scroll");
    s.scrollTop = s.scrollHeight;
  }

  function showError(msg, canRetry = false) {
    el("error-text").textContent = msg;
    el("error-retry").classList.toggle("hidden", !canRetry);
    el("error-banner").classList.remove("hidden");
  }

  function hideError() {
    el("error-banner").classList.add("hidden");
  }

  function toggleSidebar() {
    const collapsed = el("sidebar").classList.toggle("collapsed");
    if (window.innerWidth <= 900) el("sidebar-backdrop").classList.toggle("hidden", collapsed);
  }

  function closeSidebar() {
    el("sidebar").classList.add("collapsed");
    el("sidebar-backdrop").classList.add("hidden");
  }

  function formatDuration(secs) {
    return `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;
  }

  function blobToDataUrl(blob) {
    return new Promise((resolve) => {
      const r = new FileReader();
      r.onloadend = () => resolve(r.result);
      r.readAsDataURL(blob);
    });
  }

  function escapeHtml(str) {
    return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function escapeRegex(str) {
    return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function exportChat(format) {
    const chat = getActiveChat();
    if (!chat) return;
    let content, mime, ext;
    if (format === "json") {
      content = JSON.stringify(chat, null, 2);
      mime = "application/json";
      ext = "json";
    } else {
      content = `# ${chat.title}\n\n` + chat.messages.map((m) => `## ${m.role === "user" ? "User" : state.config?.app_name}\n\n${m.content}\n`).join("\n---\n\n");
      mime = "text/markdown";
      ext = "md";
    }
    const url = URL.createObjectURL(new Blob([content], { type: mime }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `chat.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  let viewerZoom = 1;
  let viewerCurrentSrc = "";

  function openImageViewer(src) {
    viewerCurrentSrc = src;
    viewerZoom = 1;
    el("viewer-img").src = src;
    el("viewer-img").style.transform = "scale(1)";
    el("viewer-zoom-label").textContent = "100%";
    el("viewer-download").href = src;
    el("image-viewer-modal").classList.remove("hidden");
  }

  function setViewerZoom(next) {
    viewerZoom = Math.min(4, Math.max(0.5, next));
    el("viewer-img").style.transform = `scale(${viewerZoom})`;
    el("viewer-zoom-label").textContent = `${Math.round(viewerZoom * 100)}%`;
  }

  async function startEditFromImage(dataUrl) {
    el("image-viewer-modal").classList.add("hidden");
    try {
      const blob = await (await fetch(dataUrl)).blob();
      const file = new File([blob], "edit-source.png", { type: blob.type || "image/png" });
      clearAllAttachments();
      addFiles([file]);
      el("image-drawer").classList.add("hidden");
      state.imageGenMode = true;
      el("create-image-btn").classList.add("active");
      renderAttachmentBar();
      el("prompt-input").focus();
    } catch {
      showError(t("err_network"));
    }
  }

  function closeAllModals() {
    ["settings-modal", "auth-modal", "project-modal", "move-project-modal", "yt-nav-modal", "share-modal", "search-modal", "help-modal", "shortcuts-modal", "about-modal", "image-drawer", "image-viewer-modal"].forEach(
      (id) => el(id).classList.add("hidden")
    );
    el("account-menu").classList.add("hidden");
    closeWebcam();
  }

  // ---------------- Event Bindings ----------------
  function bindEvents() {
    el("sidebar-toggle").addEventListener("click", toggleSidebar);
    el("sidebar-backdrop").addEventListener("click", closeSidebar);
    el("new-chat-btn").addEventListener("click", () => {
      state.activeProjectId = null;
      createNewChat(true);
    });
    el("search-open-btn").addEventListener("click", openSearchModal);
    el("search-close").addEventListener("click", () => el("search-modal").classList.add("hidden"));
    el("search-modal-input").addEventListener("input", scheduleSearch);
    el("search-modal-input").addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        state.searchSelectedIdx = Math.min(state.searchSelectedIdx + 1, Math.max(0, state.searchResults.length - 1));
        renderSearchResults(state.searchResults);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        state.searchSelectedIdx = Math.max(0, state.searchSelectedIdx - 1);
        renderSearchResults(state.searchResults);
      } else if (e.key === "Enter" && state.searchResults[state.searchSelectedIdx]) {
        e.preventDefault();
        openSearchResult(state.searchResults[state.searchSelectedIdx]);
      }
    });

    el("theme-toggle").addEventListener("click", () => {
      const next = resolveTheme(state.settings.theme) === "dark" ? "light" : "dark";
      applyTheme(next);
    });

    el("model-select").addEventListener("change", (e) => {
      const [p, m] = e.target.value.split("::");
      persistSettings({ default_provider: p, default_model: m });
    });

    el("focus-select").addEventListener("change", (e) => {
      persistSettings({ default_focus: e.target.value });
    });

    const promptInput = el("prompt-input");
    promptInput.addEventListener("input", autoResizeTextarea);
    promptInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });
    promptInput.addEventListener("paste", (e) => {
      const cd = e.clipboardData;
      if (!cd) return;
      const pastedImages = [];
      if (cd.items) {
        for (const item of cd.items) {
          if (item.kind === "file" && item.type.startsWith("image/")) {
            const blob = item.getAsFile();
            if (blob) {
              const ext = (blob.type.split("/")[1] || "png").replace("jpeg", "jpg");
              const name = blob.name && blob.name !== "image.png"
                ? blob.name
                : `pasted-image-${Date.now()}.${ext}`;
              pastedImages.push(new File([blob], name, { type: blob.type || "image/png" }));
            }
          }
        }
      } else if (cd.files?.length) {
        for (const f of cd.files) {
          if (f.type.startsWith("image/")) pastedImages.push(f);
        }
      }
      if (pastedImages.length) {
        if (!cd.getData("text/plain")) e.preventDefault();
        addFiles(pastedImages);
      }
    });

    el("send-btn").addEventListener("click", () => handleSend());
    el("mic-btn").addEventListener("click", toggleRecording);
    el("rec-stop-btn").addEventListener("click", () => stopRecording("attach"));
    el("rec-transcribe-btn").addEventListener("click", () => stopRecording("transcribe"));
    el("rec-cancel-btn").addEventListener("click", () => stopRecording("cancel"));

    // "+" menu
    el("plus-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      el("plus-menu").classList.toggle("hidden");
    });
    el("menu-add-files").addEventListener("click", () => {
      el("plus-menu").classList.add("hidden");
      el("file-input").click();
    });
    el("menu-take-photo").addEventListener("click", () => {
      el("plus-menu").classList.add("hidden");
      openWebcam();
    });
    el("create-image-btn").addEventListener("click", () => {
      state.imageGenMode = !state.imageGenMode;
      el("create-image-btn").classList.toggle("active", state.imageGenMode);
      renderAttachmentBar();
      el("prompt-input").focus();
    });
    el("token-warn-close").addEventListener("click", () => {
      state.tokenWarnDismissed = true;
      el("token-warn-toast").classList.add("hidden");
    });
    el("project-add-member-btn").addEventListener("click", async () => {
      const email = el("member-email-input").value.trim();
      const role = el("member-role-select").value;
      if (!email || !state.editingProjectId) return;
      const res = await apiFetch(`/api/projects/${state.editingProjectId}/members`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, role }),
      });
      const data = await res.json();
      if (!res.ok) return showError(data.message || t("err_network"));
      const p = state.projects.find((x) => x.id === state.editingProjectId);
      if (p) {
        p.members = (p.members || []).filter((x) => x.id !== data.id);
        p.members.push(data);
        renderProjectMembers(p);
      }
      el("member-email-input").value = "";
    });
    el("file-input").addEventListener("change", (e) => {
      if (e.target.files?.length) addFiles(e.target.files);
      e.target.value = "";
    });

    // Webcam
    el("webcam-close").addEventListener("click", closeWebcam);
    el("webcam-cancel").addEventListener("click", closeWebcam);
    el("webcam-capture").addEventListener("click", captureWebcam);

    // Image drawer
    el("drawer-close").addEventListener("click", () => el("image-drawer").classList.add("hidden"));
    ["opt-grayscale", "opt-edge"].forEach((id) => el(id).addEventListener("change", scheduleImagePreview));
    el("opt-brightness").addEventListener("input", () => {
      el("val-brightness").textContent = el("opt-brightness").value;
      scheduleImagePreview();
    });
    el("opt-contrast").addEventListener("input", () => {
      el("val-contrast").textContent = el("opt-contrast").value;
      scheduleImagePreview();
    });
    el("reset-image-btn").addEventListener("click", () => {
      el("opt-grayscale").checked = false;
      el("opt-edge").checked = false;
      el("opt-brightness").value = "1.0";
      el("opt-contrast").value = "1.0";
      el("val-brightness").textContent = "1.0";
      el("val-contrast").textContent = "1.0";
      scheduleImagePreview();
    });
    const showOrig = () => { const it = state.attachments.images.find((x) => x.id === state.activeImageId); if (it) el("drawer-preview-img").src = it.url; };
    const showProc = () => { const it = state.attachments.images.find((x) => x.id === state.activeImageId); if (it) el("drawer-preview-img").src = it.processedUrl || it.url; };
    el("compare-btn").addEventListener("pointerdown", showOrig);
    el("compare-btn").addEventListener("pointerup", showProc);
    el("compare-btn").addEventListener("pointerleave", showProc);

    // Settings modal & tabs
    el("settings-open").addEventListener("click", () => el("settings-modal").classList.remove("hidden"));
    el("settings-close").addEventListener("click", () => el("settings-modal").classList.add("hidden"));
    el("stab-general").addEventListener("click", () => {
      el("stab-general").classList.add("active");
      el("stab-account").classList.remove("active");
      el("spane-general").classList.remove("hidden");
      el("spane-account").classList.add("hidden");
    });
    el("stab-account").addEventListener("click", () => {
      el("stab-account").classList.add("active");
      el("stab-general").classList.remove("active");
      el("spane-account").classList.remove("hidden");
      el("spane-general").classList.add("hidden");
    });

    el("setting-ui-lang").addEventListener("change", (e) => setUiLanguage(e.target.value));
    el("setting-reply-lang").addEventListener("change", (e) => persistSettings({ reply_lang: e.target.value }));
    el("setting-temp").addEventListener("input", (e) => {
      el("setting-temp-val").textContent = e.target.value;
      persistSettings({ temperature: parseFloat(e.target.value) });
    });
    el("setting-tts").addEventListener("change", (e) => persistSettings({ tts_enabled: e.target.checked }));
    el("setting-autoplay").addEventListener("change", (e) => persistSettings({ tts_autoplay: e.target.checked }));
    el("setting-tts-voice").addEventListener("change", (e) => persistSettings({ tts_voice: e.target.value }));
    el("setting-tts-speed").addEventListener("input", (e) => {
      el("setting-tts-speed-val").textContent = `${e.target.value}x`;
      persistSettings({ tts_speed: parseFloat(e.target.value) });
    });
    el("setting-theme").addEventListener("change", (e) => applyTheme(e.target.value));
    el("export-md-btn").addEventListener("click", () => exportChat("md"));
    el("export-json-btn").addEventListener("click", () => exportChat("json"));
    el("clear-chat-btn").addEventListener("click", () => {
      const chat = getActiveChat();
      if (chat) {
        chat.messages = [];
        chat.title = t("new_chat");
        saveGuestChats();
        renderSidebar();
        renderActiveChat();
      }
      el("settings-modal").classList.add("hidden");
    });

    // Account actions
    el("export-account-btn").addEventListener("click", () => {
      window.location.href = "/api/account/export";
    });
    el("logout-all-btn").addEventListener("click", async () => {
      await apiFetch("/api/auth/logout-all", { method: "POST" });
      el("settings-modal").classList.add("hidden");
      await refreshAuthAndData();
    });
    el("delete-acct-btn").addEventListener("click", async () => {
      const email = el("delete-acct-email").value.trim();
      const res = await apiFetch("/api/account", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      if (!res.ok) {
        showError((await res.json().catch(() => ({}))).message || t("err_network"));
        return;
      }
      el("settings-modal").classList.add("hidden");
      await refreshAuthAndData();
    });

    // Guest import banner
    el("import-yes-btn").addEventListener("click", async () => {
      const guestChats = JSON.parse(localStorage.getItem(GUEST_CHATS_KEY) || "[]");
      const res = await apiFetch("/api/account/import-guest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chats: guestChats }),
      });
      if (res.ok) {
        localStorage.removeItem(GUEST_CHATS_KEY);
        el("import-banner").classList.add("hidden");
        await refreshAuthAndData();
      }
    });
    el("import-no-btn").addEventListener("click", () => {
      el("import-banner").classList.add("hidden");
    });

    // Account Menu (bottom profile row)
    el("profile-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      if (!state.user) openAuthModal();
      else {
        el("account-menu").classList.toggle("hidden");
        ["sub-lang", "sub-help", "sub-theme"].forEach((id) => el(id).classList.add("hidden"));
      }
    });

    document.querySelectorAll("[data-acct-sub]").forEach((btn) => {
      const targetId = "sub-" + btn.getAttribute("data-acct-sub");
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        ["sub-lang", "sub-help", "sub-theme"].forEach((id) => {
          if (id !== targetId) el(id).classList.add("hidden");
        });
        el(targetId).classList.toggle("hidden");
      });
    });

    document.querySelectorAll("[data-set-lang]").forEach((btn) => {
      btn.addEventListener("click", () => {
        el("account-menu").classList.add("hidden");
        setUiLanguage(btn.getAttribute("data-set-lang"));
      });
    });

    document.querySelectorAll("[data-set-theme]").forEach((btn) => {
      btn.addEventListener("click", () => {
        el("account-menu").classList.add("hidden");
        applyTheme(btn.getAttribute("data-set-theme"));
      });
    });

    document.querySelectorAll("[data-acct-action]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.getAttribute("data-acct-action");
        el("account-menu").classList.add("hidden");
        if (act === "settings") el("settings-modal").classList.remove("hidden");
        else if (act === "help-centre") el("help-modal").classList.remove("hidden");
        else if (act === "shortcuts") el("shortcuts-modal").classList.remove("hidden");
        else if (act === "about") el("about-modal").classList.remove("hidden");
        else if (act === "report") {
          const email = state.config?.issue_report_email || "support@percepta.local";
          const subj = encodeURIComponent(`${state.config?.app_name || "Percepta"} Issue Report`);
          window.location.href = `mailto:${email}?subject=${subj}`;
        } else if (act === "signout") {
          await apiFetch("/api/auth/logout", { method: "POST" });
          state.activeProjectId = null;
          await refreshAuthAndData();
        }
      });
    });

    // Help / Shortcuts / About modals
    el("help-close").addEventListener("click", () => el("help-modal").classList.add("hidden"));
    el("help-search").addEventListener("input", (e) => renderHelpFaq(e.target.value));
    el("shortcuts-close").addEventListener("click", () => el("shortcuts-modal").classList.add("hidden"));
    el("about-close").addEventListener("click", () => el("about-modal").classList.add("hidden"));

    // Auth form
    el("auth-close").addEventListener("click", () => el("auth-modal").classList.add("hidden"));
    el("auth-switch-btn").addEventListener("click", () => {
      isSignupMode = !isSignupMode;
      updateAuthModalMode();
    });
    el("auth-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const url = isSignupMode ? "/api/auth/signup" : "/api/auth/login";
      const res = await apiFetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: el("auth-email").value,
          password: el("auth-password").value,
          name: el("auth-name").value,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        el("auth-error").textContent = data.message || "Authentication failed.";
        el("auth-error").classList.remove("hidden");
        return;
      }
      el("auth-modal").classList.add("hidden");
      await refreshAuthAndData();
    });

    // Context menu
    el("ctx-pin").addEventListener("click", async () => {
      const c = state.chats.find((x) => x.id === state.ctxTargetChatId);
      if (!c) return;
      c.pinned = !c.pinned;
      if (state.user) {
        await apiFetch(`/api/chats/${c.id}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pinned: c.pinned }),
        });
      }
      saveGuestChats();
      renderSidebar();
    });
    el("ctx-rename").addEventListener("click", async () => {
      const c = state.chats.find((x) => x.id === state.ctxTargetChatId);
      if (!c) return;
      const next = prompt(t("rename"), c.title);
      if (next && next.trim()) {
        c.title = next.trim();
        if (state.user) {
          await apiFetch(`/api/chats/${c.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: c.title }),
          });
        }
        saveGuestChats();
        renderSidebar();
      }
    });
    el("ctx-move-project").addEventListener("click", () => {
      const chat = state.chats.find((x) => x.id === state.ctxTargetChatId);
      if (!chat) return;
      const list = el("move-project-list");
      list.innerHTML = "";
      state.projects
        .filter((p) => p.my_role !== "read")
        .forEach((p) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn-secondary full-width";
          btn.textContent = p.name + (chat.project_id === p.id ? " ✓" : "");
          btn.addEventListener("click", async () => {
            const res = await apiFetch(`/api/chats/${chat.id}`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ project_id: p.id }),
            });
            if (res.ok) {
              chat.project_id = p.id;
              el("move-project-modal").classList.add("hidden");
              renderSidebar();
              renderActiveChat();
            }
          });
          list.appendChild(btn);
        });
      el("move-project-modal").classList.remove("hidden");
    });
    el("move-project-close").addEventListener("click", () => el("move-project-modal").classList.add("hidden"));
    el("ctx-remove-project").addEventListener("click", async () => {
      const chat = state.chats.find((x) => x.id === state.ctxTargetChatId);
      if (!chat) return;
      const res = await apiFetch(`/api/chats/${chat.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_id: null }),
      });
      if (res.ok) {
        chat.project_id = null;
        if (state.activeChatId === chat.id && state.activeProjectId) state.activeChatId = null;
        renderSidebar();
        renderActiveChat();
      }
    });
    el("ctx-share").addEventListener("click", () => shareActiveChat(state.ctxTargetChatId));
    el("ctx-delete").addEventListener("click", async () => {
      const id = state.ctxTargetChatId;
      state.chats = state.chats.filter((x) => x.id !== id);
      if (state.user) await apiFetch(`/api/chats/${id}`, { method: "DELETE" });
      if (state.activeChatId === id) {
        if (!state.chats.length) await createNewChat(false);
        else state.activeChatId = state.chats[0].id;
      }
      saveGuestChats();
      renderSidebar();
      renderActiveChat();
    });

    // Projects
    el("new-project-btn").addEventListener("click", () => openProjectModal(null));
    el("project-hub-manage").addEventListener("click", () => {
      const p = state.projects.find((x) => x.id === state.activeProjectId);
      if (p) openProjectModal(p);
    });
    el("project-hub-inst-card").addEventListener("click", () => {
      const p = state.projects.find((x) => x.id === state.activeProjectId);
      if (p) openProjectModal(p);
    });
    el("project-hub-add-file").addEventListener("click", () => {
      if (!state.activeProjectId) return;
      state.editingProjectId = state.activeProjectId;
      el("project-file-upload").click();
    });
    el("project-close").addEventListener("click", () => el("project-modal").classList.add("hidden"));
    el("project-save-btn").addEventListener("click", async () => {
      const name = el("project-name-input").value.trim();
      const instructions = el("project-inst-input").value;
      if (!name) return;
      if (state.editingProjectId) {
        await apiFetch(`/api/projects/${state.editingProjectId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, instructions }),
        });
      } else {
        const res = await apiFetch("/api/projects", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, instructions }),
        });
        if (res.ok) state.activeProjectId = (await res.json()).id;
      }
      el("project-modal").classList.add("hidden");
      await refreshAuthAndData();
      if (state.activeProjectId) selectProject(state.activeProjectId);
    });
    el("project-delete-btn").addEventListener("click", async () => {
      if (!state.editingProjectId) return;
      await apiFetch(`/api/projects/${state.editingProjectId}`, { method: "DELETE" });
      if (state.activeProjectId === state.editingProjectId) {
        state.activeProjectId = null;
      }
      el("project-modal").classList.add("hidden");
      await refreshAuthAndData();
    });
    el("project-file-upload").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file || !state.editingProjectId) return;
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch(`/api/projects/${state.editingProjectId}/files`, { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) showError(data.message);
      else {
        const p = state.projects.find((x) => x.id === state.editingProjectId);
        if (p) {
          p.files.push(data);
          if (state.activeProjectId === p.id) renderProjectHub();
        }
      }
      e.target.value = "";
    });

    // YouTube Question Navigator
    function setYouTubePlayer(videoId, startSec) {
      el("yt-player-frame").src = `https://www.youtube.com/embed/${encodeURIComponent(videoId)}?start=${Math.max(0, startSec)}&autoplay=1`;
      el("yt-player-wrap").classList.remove("hidden");
    }

    async function runYouTubeSearch() {
      const url = el("yt-url-input").value.trim();
      const query = el("yt-query-input").value.trim();
      if (!url || !query) return;
      const statusEl = el("yt-nav-status");
      const listEl = el("yt-matches-list");
      statusEl.textContent = t("yt_searching");
      statusEl.classList.remove("hidden");
      listEl.innerHTML = "";
      el("yt-find-btn").disabled = true;
      try {
        const res = await apiFetch("/api/youtube/navigate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url, query }),
        });
        const data = await res.json();
        if (!res.ok) {
          statusEl.textContent = data.message || t("err_network");
          return;
        }
        if (!data.found || !(data.matches || []).length) {
          statusEl.textContent = data.summary || t("yt_not_found");
          setYouTubePlayer(data.video_id, 0);
          return;
        }
        statusEl.textContent = data.summary || "";
        statusEl.classList.toggle("hidden", !data.summary);
        setYouTubePlayer(data.video_id, data.matches[0].start_seconds);
        data.matches.forEach((m) => {
          const card = document.createElement("button");
          card.type = "button";
          card.className = "yt-match-card";
          const timeSpan = document.createElement("span");
          timeSpan.className = "yt-match-time";
          timeSpan.textContent = `▶ ${m.timestamp}`;
          const labelSpan = document.createElement("span");
          labelSpan.className = "yt-match-label";
          labelSpan.textContent = m.label || query;
          card.append(timeSpan, labelSpan);
          card.addEventListener("click", () => setYouTubePlayer(data.video_id, m.start_seconds));
          listEl.appendChild(card);
        });
      } catch (_err) {
        statusEl.textContent = t("err_network");
      } finally {
        el("yt-find-btn").disabled = false;
      }
    }

    el("yt-nav-open-btn").addEventListener("click", () => {
      el("yt-nav-modal").classList.remove("hidden");
      el("yt-url-input").focus();
    });
    el("yt-nav-close").addEventListener("click", () => {
      el("yt-nav-modal").classList.add("hidden");
      el("yt-player-frame").src = "";
    });
    el("yt-find-btn").addEventListener("click", runYouTubeSearch);
    el("yt-query-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runYouTubeSearch();
      }
    });

    // Share modal
    el("share-close").addEventListener("click", () => el("share-modal").classList.add("hidden"));
    el("share-copy-btn").addEventListener("click", () =>
      copyWithFeedback(el("share-url-input").value, el("share-copy-btn"))
    );
    el("share-revoke-btn").addEventListener("click", async () => {
      if (!state.activeShareId) return;
      await apiFetch(`/api/share/${state.activeShareId}`, { method: "DELETE" });
      el("share-modal").classList.add("hidden");
    });

    // Error banner
    el("viewer-close").addEventListener("click", () => el("image-viewer-modal").classList.add("hidden"));
    el("viewer-zoom-in").addEventListener("click", () => setViewerZoom(viewerZoom + 0.25));
    el("viewer-zoom-out").addEventListener("click", () => setViewerZoom(viewerZoom - 0.25));
    el("viewer-zoom-reset").addEventListener("click", () => setViewerZoom(1));
    el("viewer-edit-btn").addEventListener("click", () => startEditFromImage(viewerCurrentSrc));
    el("viewer-stage").addEventListener("wheel", (e) => {
      e.preventDefault();
      setViewerZoom(viewerZoom + (e.deltaY < 0 ? 0.15 : -0.15));
    });

    el("error-dismiss").addEventListener("click", hideError);
    el("error-retry").addEventListener("click", () => {
      if (state.lastRetryPayload) handleSend(state.lastRetryPayload);
    });

    document.addEventListener("click", () => {
      el("plus-menu").classList.add("hidden");
      el("account-menu").classList.add("hidden");
      el("chat-ctx-menu").classList.add("hidden");
    });

    // Global shortcuts
    document.addEventListener("keydown", (e) => {
      const tag = (document.activeElement?.tagName || "").toLowerCase();
      const isTyping = tag === "input" || tag === "textarea" || tag === "select";

      if (e.ctrlKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openSearchModal();
      } else if (e.ctrlKey && e.key.toLowerCase() === "b") {
        e.preventDefault();
        toggleSidebar();
      } else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "m") {
        e.preventDefault();
        toggleRecording();
      } else if (e.key === "/" && !isTyping) {
        e.preventDefault();
        el("prompt-input").focus();
      } else if (e.key === "?" && !isTyping) {
        e.preventDefault();
        el("shortcuts-modal").classList.remove("hidden");
      } else if (e.key === "Escape") {
        closeAllModals();
        if (window.innerWidth <= 900) closeSidebar();
      }
    });
  }

  init();
})();
