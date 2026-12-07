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
    user: null,
    chats: [],
    projects: [],
    activeChatId: null,
    activeProjectId: null,
    searchQuery: "",
    streaming: false,
    lastRetryPayload: null,
    ctxTargetChatId: null,
    editingProjectId: null,
    activeShareId: null,
    attachments: {
      images: [], // { id, file, url, processedBlob, processedUrl, grayscale, edge, brightness, contrast, metadata }
      files: [],  // { id, file }
      audio: null, // { blob, durationSec }
    },
    activeImageId: null,
    recording: {
      active: false,
      cancelled: false,
      recorder: null,
      stream: null,
      chunks: [],
      timerId: null,
      startedAt: 0,
      animId: null,
      audioCtx: null,
    },
    webcamStream: null,
    audioPlayer: null,
    settings: {
      theme: "dark",
      provider: "gemini",
      model: "gemini-3.5-flash-lite",
      focus: "Auto",
      temperature: 0.7,
      ttsEnabled: true,
      ttsAutoPlay: false,
      ttsLang: "en",
    },
  };

  const el = (id) => document.getElementById(id);

  // ---------------- Markdown + Auto-Close Streaming ----------------
  function closeUnclosedMarkdown(text) {
    let out = text || "";
    const fenceCount = (out.match(/```/g) || []).length;
    if (fenceCount % 2 === 1) {
      out += "\n```";
      return out;
    }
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
    container.querySelectorAll("pre").forEach((pre) => {
      const code = pre.querySelector("code");
      if (code && window.hljs) window.hljs.highlightElement(code);
      if (!pre.querySelector(".code-copy-btn")) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "code-copy-btn";
        btn.setAttribute("aria-label", "Copy code");
        btn.title = "Copy code";
        btn.innerHTML = ICONS.copy;
        btn.addEventListener("click", () => copyWithFeedback(code ? code.textContent : pre.textContent, btn));
        pre.appendChild(btn);
      }
    });
  }

  async function copyWithFeedback(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
      const prev = btn.innerHTML;
      btn.innerHTML = ICONS.check;
      setTimeout(() => {
        btn.innerHTML = prev;
      }, 1500);
    } catch {
      showError("Clipboard permission denied.");
    }
  }

  // ---------------- Init ----------------
  async function init() {
    loadSettings();
    applyTheme(state.settings.theme);
    if (window.marked) window.marked.setOptions({ breaks: true, gfm: true });
    if (window.innerWidth <= 900) el("sidebar").classList.add("collapsed");

    try {
      const cfgRes = await fetch("/api/config");
      if (!cfgRes.ok) throw new Error("Failed to load config");
      state.config = await cfgRes.json();
      applyAppIdentity();
      populateControls();
    } catch {
      showError("Unable to reach server. Verify uvicorn is running.");
    }

    await refreshAuthAndData();
    bindEvents();
  }

  function applyAppIdentity() {
    const name = state.config.app_name;
    document.title = name;
    el("header-brand").textContent = name;
    el("empty-brand").textContent = name;
    el("prompt-input").placeholder = `Message ${name}`;
  }

  function loadSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "null");
      if (saved) Object.assign(state.settings, saved);
    } catch {}
  }

  function saveSettings() {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
  }

  function applyTheme(theme) {
    state.settings.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    el("hljs-theme").href =
      theme === "light" ? "/static/vendor/github.min.css" : "/static/vendor/github-dark.min.css";
    el("setting-theme").value = theme;
    saveSettings();
  }

  function populateControls() {
    const { providers, focus_options, suggestion_cards } = state.config;

    // Model dropdown grouped by provider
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
    const currentVal = `${state.settings.provider}::${state.settings.model}`;
    const validOpt = Array.from(modelSel.options).find((o) => o.value === currentVal && !o.disabled);
    if (validOpt) {
      modelSel.value = currentVal;
    } else if (firstAvailable) {
      modelSel.value = firstAvailable;
      const [p, m] = firstAvailable.split("::");
      state.settings.provider = p;
      state.settings.model = m;
    }

    // Focus dropdown
    const focusSel = el("focus-select");
    focusSel.innerHTML = focus_options
      .map((f) => `<option value="${escapeHtml(f)}">${escapeHtml(f)}</option>`)
      .join("");
    focusSel.value = focus_options.includes(state.settings.focus) ? state.settings.focus : "Auto";

    // Suggestion cards
    const grid = el("suggestion-grid");
    grid.innerHTML = "";
    suggestion_cards.forEach((card) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "suggestion-card";
      btn.textContent = card.title;
      btn.addEventListener("click", () => {
        state.settings.focus = card.focus;
        focusSel.value = card.focus;
        saveSettings();
        el("prompt-input").value = card.prompt;
        autoResizeTextarea();
        el("prompt-input").focus();
      });
      grid.appendChild(btn);
    });

    // Settings modal key status
    const keyList = el("provider-keys-status");
    keyList.innerHTML = Object.values(providers)
      .map(
        (p) =>
          `<div class="key-status-row"><span>${escapeHtml(p.label)} key loaded</span><span>${p.available ? "yes" : "no"}</span></div>`
      )
      .join("");

    el("setting-temp").value = state.settings.temperature;
    el("setting-temp-val").textContent = String(state.settings.temperature);
    el("setting-tts").checked = state.settings.ttsEnabled;
    el("setting-autoplay").checked = state.settings.ttsAutoPlay;
    el("setting-lang").value = state.settings.ttsLang;
  }

  // ---------------- Auth & Persistence ----------------
  async function refreshAuthAndData() {
    try {
      const me = await (await fetch("/api/auth/me")).json();
      state.user = me.authenticated ? me.user : null;
    } catch {
      state.user = null;
    }
    updateProfileUI();

    if (state.user) {
      const [chatsRes, projRes] = await Promise.all([fetch("/api/chats"), fetch("/api/projects")]);
      state.chats = chatsRes.ok ? await chatsRes.json() : [];
      state.projects = projRes.ok ? await projRes.json() : [];
    } else {
      state.projects = [];
      try {
        state.chats = JSON.parse(localStorage.getItem(GUEST_CHATS_KEY) || "[]");
      } catch {
        state.chats = [];
      }
    }

    if (!state.chats.length) {
      await createNewChat(false);
    } else {
      state.activeChatId = state.chats[0].id;
    }
    renderSidebar();
    renderActiveChat();
  }

  function updateProfileUI() {
    const avatar = el("profile-avatar");
    const label = el("profile-label");
    const signoutBtn = el("profile-signout");
    if (state.user) {
      avatar.textContent = (state.user.name || state.user.email || "U")[0].toUpperCase();
      avatar.classList.remove("hidden");
      label.textContent = state.user.name || state.user.email;
      signoutBtn.classList.remove("hidden");
    } else {
      avatar.classList.add("hidden");
      label.textContent = "Sign in";
      signoutBtn.classList.add("hidden");
    }
  }

  function saveGuestChats() {
    if (!state.user) {
      const stripped = state.chats.map((c) => ({
        ...c,
        messages: c.messages.map((m) => ({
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
      title: "New chat",
      pinned: false,
      focus: state.settings.focus,
      project_id: state.activeProjectId,
      messages: [],
    };
    if (state.user) {
      const res = await fetch("/api/chats", {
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

  // ---------------- Sidebar Rendering ----------------
  function renderSidebar() {
    const q = state.searchQuery.trim().toLowerCase();
    const filtered = state.chats.filter((c) => (c.title || "New chat").toLowerCase().includes(q));
    const pinned = filtered.filter((c) => c.pinned);
    const recents = filtered.filter((c) => !c.pinned);

    const pinnedSec = el("pinned-section");
    const pinnedList = el("pinned-list");
    const recentsList = el("recents-list");

    pinnedSec.classList.toggle("hidden", pinned.length === 0);
    pinnedList.innerHTML = "";
    recentsList.innerHTML = "";

    pinned.forEach((c) => pinnedList.appendChild(buildChatItem(c)));
    recents.forEach((c) => recentsList.appendChild(buildChatItem(c)));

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
      row.appendChild(btn);
      projList.appendChild(row);
    });
  }

  function buildChatItem(chat) {
    const row = document.createElement("div");
    row.className = "chat-item" + (chat.id === state.activeChatId ? " active" : "");

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chat-item-btn";
    btn.textContent = chat.title || "New chat";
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

    row.appendChild(btn);
    row.appendChild(moreBtn);
    return row;
  }

  function openChatContextMenu(chat, anchor) {
    state.ctxTargetChatId = chat.id;
    el("ctx-pin").textContent = chat.pinned ? "Unpin" : "Pin";
    const menu = el("chat-ctx-menu");
    const rect = anchor.getBoundingClientRect();
    menu.style.top = `${Math.min(rect.bottom + 4, window.innerHeight - 160)}px`;
    menu.style.left = `${Math.min(rect.left, window.innerWidth - 180)}px`;
    menu.classList.remove("hidden");
  }

  // ---------------- Chat Rendering ----------------
  function renderActiveChat() {
    const chat = getActiveChat();
    const list = el("messages-list");
    const empty = el("empty-state");
    list.innerHTML = "";
    if (!chat || chat.messages.length === 0) {
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    chat.messages.forEach((m, idx) => appendMessageNode(m, idx));
    scrollToBottom();
  }

  function appendMessageNode(msg, msgIndex) {
    const list = el("messages-list");
    const row = document.createElement("div");
    row.className = `msg-row ${msg.role === "user" ? "user" : "assistant"}`;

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
      const prose = document.createElement("div");
      prose.className = "assistant-prose";
      renderMarkdown(prose, msg.content || "", false);
      row.appendChild(prose);

      const actions = document.createElement("div");
      actions.className = "msg-actions";

      const copyBtn = makeActionBtn("Copy", ICONS.copy, () => copyWithFeedback(msg.content || "", copyBtn));
      const listenBtn = makeActionBtn("Listen", ICONS.listen, () => playTTS(msg.content || ""));
      const regenBtn = makeActionBtn("Regenerate", ICONS.regen, () => regenerateAt(msgIndex));
      const shareBtn = makeActionBtn("Share", ICONS.share, () => shareActiveChat());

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

  // ---------------- Send & SSE Streaming ----------------
  async function handleSend(override = null) {
    if (state.streaming) return;
    const promptInput = el("prompt-input");
    const prompt = override ? override.prompt : promptInput.value.trim();
    const imgItems = override ? override.images : [...state.attachments.images];
    const fileItems = override ? override.files : [...state.attachments.files];
    const audioItem = override ? override.audio : state.attachments.audio;

    if (!prompt && !imgItems.length && !fileItems.length && !audioItem) return;

    const pinfo = state.config?.providers?.[state.settings.provider];
    if (!pinfo?.available) {
      showError("Add an API key for the selected provider in .env.");
      return;
    }
    if (imgItems.length && !pinfo.capabilities?.vision) {
      showError("Selected model does not support image attachments.");
      return;
    }

    hideError();
    state.lastRetryPayload = { prompt, images: imgItems, files: fileItems, audio: audioItem };

    const chat = getActiveChat();
    if (!chat) return;

    let firstImageB64 = null;
    let firstThumbUrl = null;
    if (imgItems.length) {
      const blob = imgItems[0].processedBlob || imgItems[0].file;
      const dataUrl = await blobToDataUrl(blob);
      firstThumbUrl = dataUrl;
      firstImageB64 = dataUrl.split(",")[1];
    }

    const displayPrompt = prompt || (audioItem ? "[Voice prompt]" : "[Attachment]");
    const priorHistory = chat.messages.slice();

    if (!override?.isRegenerate) {
      const userMsg = {
        role: "user",
        content: displayPrompt,
        has_image: Boolean(imgItems.length),
        image_b64: firstImageB64,
        thumbUrl: firstThumbUrl,
      };
      chat.messages.push(userMsg);
      if (chat.title === "New chat") {
        chat.title = displayPrompt.slice(0, 40);
        if (state.user) {
          fetch(`/api/chats/${chat.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: chat.title }),
          });
        }
        renderSidebar();
      }
      if (state.user) {
        fetch(`/api/chats/${chat.id}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ role: "user", content: displayPrompt, has_image: Boolean(imgItems.length) }),
        });
      }
      el("empty-state").classList.add("hidden");
      appendMessageNode(userMsg, chat.messages.length - 1);
      promptInput.value = "";
      autoResizeTextarea();
      clearAllAttachments();
    }

    const assistantMsg = { role: "model", content: "", incomplete: true };
    chat.messages.push(assistantMsg);
    const assistantRow = appendMessageNode(assistantMsg, chat.messages.length - 1);
    scrollToBottom();

    state.streaming = true;
    el("send-btn").disabled = true;

    const form = new FormData();
    form.append("prompt", prompt);
    form.append("focus", state.settings.focus);
    form.append("provider", state.settings.provider);
    form.append("model", state.settings.model);
    form.append("temperature", String(state.settings.temperature));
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
      const res = await fetch("/api/chat", { method: "POST", body: form });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.message || "Request failed.");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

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
            renderMarkdown(assistantRow._prose, assistantMsg.content, true);
            scrollToBottom();
          } else if (parsed.event === "error") {
            throw new Error(parsed.data.message || "Stream error.");
          } else if (parsed.event === "done") {
            sawDone = true;
          }
        }
      }

      if (!sawDone) {
        throw new Error("Stream ended unexpectedly.");
      }

      assistantMsg.incomplete = false;
      renderMarkdown(assistantRow._prose, assistantMsg.content, false);
      if (state.user) {
        fetch(`/api/chats/${chat.id}/messages`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ role: "model", content: assistantMsg.content, has_image: false }),
        });
      }
      saveGuestChats();

      const shouldAutoTts =
        state.settings.ttsEnabled && (state.settings.ttsAutoPlay || state.settings.focus === "Tutor");
      if (shouldAutoTts && assistantMsg.content) {
        playTTS(assistantMsg.content);
      }
    } catch (err) {
      assistantMsg.incomplete = true;
      if (!assistantMsg.content) {
        chat.messages.pop();
        assistantRow.remove();
      }
      showError(err.message || "Network error.", true);
    } finally {
      state.streaming = false;
      el("send-btn").disabled = false;
      saveGuestChats();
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

  // ---------------- Attachments & Image Drawer ----------------
  function addFiles(fileList) {
    const maxCount = state.config?.max_attachments || 5;
    const maxBytes = state.config?.max_file_bytes || 10 * 1024 * 1024;
    const currentCount =
      state.attachments.images.length + state.attachments.files.length + (state.attachments.audio ? 1 : 0);

    for (const file of fileList) {
      if (currentCount + 1 > maxCount) {
        showError(`Maximum ${maxCount} attachments allowed.`);
        break;
      }
      if (file.size > maxBytes) {
        showError(`${file.name} exceeds the 10 MB limit.`);
        continue;
      }
      if (file.type.startsWith("image/")) {
        const pinfo = state.config?.providers?.[state.settings.provider];
        if (pinfo && !pinfo.capabilities?.vision) {
          showError("Selected model does not support images.");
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
          metadata: null,
        };
        state.attachments.images.push(item);
        openImageDrawer(item.id);
      } else {
        state.attachments.files.push({
          id: "file_" + Date.now() + "_" + Math.random().toString(36).slice(2, 5),
          file,
        });
      }
    }
    renderAttachmentBar();
  }

  function renderAttachmentBar() {
    const bar = el("attachment-bar");
    bar.innerHTML = "";
    const { images, files, audio } = state.attachments;
    if (!images.length && !files.length && !audio) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");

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
      const res = await fetch("/api/preview", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || "Preview failed.");
      item.processedUrl = data.preview_data_url;
      item.processedBlob = await (await fetch(data.preview_data_url)).blob();
      item.metadata = data.metadata;
      el("drawer-preview-img").src = data.preview_data_url;
      el("image-meta-grid").innerHTML = `
        <div><div>Dimensions</div><div>${escapeHtml(data.metadata.dimensions)}</div></div>
        <div><div>Aspect ratio</div><div>${escapeHtml(data.metadata.aspect_ratio)}</div></div>
        <div><div>Color mode</div><div>${escapeHtml(data.metadata.mode)}</div></div>
        <div><div>Resolution</div><div>${escapeHtml(data.metadata.megapixels)}</div></div>
      `;
      renderAttachmentBar();
    } catch (err) {
      showError(err.message || "Could not process image.");
    }
  }

  // ---------------- Voice Recording (16-bit PCM WAV) ----------------
  async function toggleRecording() {
    if (state.recording.active) {
      stopRecording(false);
    } else {
      await startRecording();
    }
  }

  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia) {
      showError("Microphone recording is not supported in this browser.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      state.recording.stream = stream;
      state.recording.recorder = recorder;
      state.recording.chunks = [];
      state.recording.active = true;
      state.recording.cancelled = false;
      state.recording.startedAt = Date.now();

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) state.recording.chunks.push(e.data);
      };
      recorder.onstop = async () => {
        const dur = Math.max(1, Math.round((Date.now() - state.recording.startedAt) / 1000));
        const cancelled = state.recording.cancelled;
        cleanupRecording();
        if (cancelled) return;
        try {
          const raw = new Blob(state.recording.chunks, { type: recorder.mimeType || "audio/webm" });
          const wav = await encodeWav16(raw);
          state.attachments.audio = { blob: wav, durationSec: dur };
          renderAttachmentBar();
        } catch {
          showError("Could not process recorded audio.");
        }
      };

      recorder.start();
      el("prompt-input").classList.add("hidden");
      el("recording-bar").classList.remove("hidden");
      state.recording.timerId = setInterval(() => {
        const secs = Math.floor((Date.now() - state.recording.startedAt) / 1000);
        el("rec-timer").textContent = formatDuration(secs);
      }, 250);
      drawWaveform(stream);
    } catch {
      showError("Microphone permission denied.");
    }
  }

  function stopRecording(cancel) {
    if (!state.recording.active) return;
    state.recording.cancelled = cancel;
    state.recording.active = false;
    state.recording.recorder?.stop();
    state.recording.stream?.getTracks().forEach((t) => t.stop());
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
      const res = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, lang: state.settings.ttsLang }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.message || "TTS failed.");
      }
      const url = URL.createObjectURL(await res.blob());
      const audio = new Audio(url);
      state.audioPlayer = audio;
      audio.onended = () => URL.revokeObjectURL(url);
      await audio.play();
    } catch (err) {
      showError(err.message || "Voice playback failed.");
    }
  }

  // ---------------- Webcam ----------------
  async function openWebcam() {
    if (!navigator.mediaDevices?.getUserMedia) {
      showError("Webcam is not supported in this browser.");
      return;
    }
    try {
      state.webcamStream = await navigator.mediaDevices.getUserMedia({ video: true });
      el("webcam-video").srcObject = state.webcamStream;
      el("webcam-modal").classList.remove("hidden");
    } catch {
      showError("Webcam permission denied.");
    }
  }

  function closeWebcam() {
    state.webcamStream?.getTracks().forEach((t) => t.stop());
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
    canvas.toBlob(
      (blob) => {
        if (blob) addFiles([new File([blob], "photo.jpg", { type: "image/jpeg" })]);
        closeWebcam();
      },
      "image/jpeg",
      0.92
    );
  }

  // ---------------- Projects & Share ----------------
  function selectProject(projectId) {
    state.activeProjectId = projectId;
    const proj = state.projects.find((p) => p.id === projectId);
    if (proj) {
      el("project-banner-name").textContent = `Project: ${proj.name}`;
      el("project-banner").classList.remove("hidden");
    }
    renderSidebar();
  }

  function openProjectModal(project = null) {
    if (!state.user) {
      openAuthModal();
      return;
    }
    state.editingProjectId = project ? project.id : null;
    el("project-modal-title").textContent = project ? "Edit project" : "New project";
    el("project-name-input").value = project ? project.name : "";
    el("project-inst-input").value = project ? project.instructions || "" : "";
    el("project-delete-btn").classList.toggle("hidden", !project);
    el("project-files-section").classList.toggle("hidden", !project);
    if (project) renderProjectFiles(project);
    el("project-modal").classList.remove("hidden");
  }

  function renderProjectFiles(project) {
    const list = el("project-files-list");
    list.innerHTML = (project.files || []).map((f) => `<div>${escapeHtml(f.filename)}</div>`).join("") || "No files";
  }

  async function shareActiveChat(targetChatId = null) {
    const chat = targetChatId ? state.chats.find((c) => c.id === targetChatId) : getActiveChat();
    if (!chat || !chat.messages.length) {
      showError("Nothing to share in this chat.");
      return;
    }
    try {
      const res = await fetch("/api/share", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: chat.id, title: chat.title, messages: chat.messages }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || "Could not create share link.");
      state.activeShareId = data.id;
      el("share-url-input").value = `${window.location.origin}${data.url}`;
      el("share-modal").classList.remove("hidden");
    } catch (err) {
      showError(err.message || "Share failed.");
    }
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
    el("auth-modal-title").textContent = isSignupMode ? "Create account" : "Sign in";
    el("auth-name-wrap").classList.toggle("hidden", !isSignupMode);
    el("auth-submit-btn").textContent = isSignupMode ? "Create account" : "Sign in";
    el("auth-switch-btn").textContent = isSignupMode ? "Already have an account?" : "Create an account";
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
    const m = String(Math.floor(secs / 60)).padStart(2, "0");
    const s = String(secs % 60).padStart(2, "0");
    return `${m}:${s}`;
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

  function exportChat(format) {
    const chat = getActiveChat();
    if (!chat) return;
    let content, mime, ext;
    if (format === "json") {
      content = JSON.stringify(chat, null, 2);
      mime = "application/json";
      ext = "json";
    } else {
      content = `# ${chat.title}\n\n` + chat.messages.map((m) => `## ${m.role === "user" ? "User" : state.config?.app_name || "Assistant"}\n\n${m.content}\n`).join("\n---\n\n");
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

  // ---------------- Event Bindings ----------------
  function bindEvents() {
    el("sidebar-toggle").addEventListener("click", toggleSidebar);
    el("sidebar-backdrop").addEventListener("click", closeSidebar);
    el("new-chat-btn").addEventListener("click", () => createNewChat(true));
    el("search-chats").addEventListener("input", (e) => {
      state.searchQuery = e.target.value;
      renderSidebar();
    });

    el("theme-toggle").addEventListener("click", () => {
      applyTheme(state.settings.theme === "dark" ? "light" : "dark");
    });

    el("model-select").addEventListener("change", (e) => {
      const [p, m] = e.target.value.split("::");
      state.settings.provider = p;
      state.settings.model = m;
      saveSettings();
    });

    el("focus-select").addEventListener("change", (e) => {
      state.settings.focus = e.target.value;
      saveSettings();
    });

    const promptInput = el("prompt-input");
    promptInput.addEventListener("input", autoResizeTextarea);
    promptInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });

    el("send-btn").addEventListener("click", () => handleSend());
    el("mic-btn").addEventListener("click", toggleRecording);
    el("rec-stop-btn").addEventListener("click", () => stopRecording(false));
    el("rec-cancel-btn").addEventListener("click", () => stopRecording(true));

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
    const showOrig = () => {
      const it = state.attachments.images.find((x) => x.id === state.activeImageId);
      if (it) el("drawer-preview-img").src = it.url;
    };
    const showProc = () => {
      const it = state.attachments.images.find((x) => x.id === state.activeImageId);
      if (it) el("drawer-preview-img").src = it.processedUrl || it.url;
    };
    el("compare-btn").addEventListener("pointerdown", showOrig);
    el("compare-btn").addEventListener("pointerup", showProc);
    el("compare-btn").addEventListener("pointerleave", showProc);

    // Settings
    el("settings-open").addEventListener("click", () => el("settings-modal").classList.remove("hidden"));
    el("settings-close").addEventListener("click", () => el("settings-modal").classList.add("hidden"));
    el("setting-temp").addEventListener("input", (e) => {
      state.settings.temperature = parseFloat(e.target.value);
      el("setting-temp-val").textContent = e.target.value;
      saveSettings();
    });
    el("setting-tts").addEventListener("change", (e) => {
      state.settings.ttsEnabled = e.target.checked;
      saveSettings();
    });
    el("setting-autoplay").addEventListener("change", (e) => {
      state.settings.ttsAutoPlay = e.target.checked;
      saveSettings();
    });
    el("setting-lang").addEventListener("change", (e) => {
      state.settings.ttsLang = e.target.value;
      saveSettings();
    });
    el("setting-theme").addEventListener("change", (e) => applyTheme(e.target.value));
    el("export-md-btn").addEventListener("click", () => exportChat("md"));
    el("export-json-btn").addEventListener("click", () => exportChat("json"));
    el("clear-chat-btn").addEventListener("click", () => {
      const chat = getActiveChat();
      if (chat) {
        chat.messages = [];
        chat.title = "New chat";
        saveGuestChats();
        renderSidebar();
        renderActiveChat();
      }
      el("settings-modal").classList.add("hidden");
    });

    // Profile menu & Auth
    el("profile-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      if (!state.user) openAuthModal();
      else el("profile-menu").classList.toggle("hidden");
    });
    el("profile-settings").addEventListener("click", () => {
      el("profile-menu").classList.add("hidden");
      el("settings-modal").classList.remove("hidden");
    });
    el("profile-theme").addEventListener("click", () => {
      el("profile-menu").classList.add("hidden");
      applyTheme(state.settings.theme === "dark" ? "light" : "dark");
    });
    el("profile-signout").addEventListener("click", async () => {
      el("profile-menu").classList.add("hidden");
      await fetch("/api/auth/logout", { method: "POST" });
      state.activeProjectId = null;
      el("project-banner").classList.add("hidden");
      await refreshAuthAndData();
    });
    el("auth-close").addEventListener("click", () => el("auth-modal").classList.add("hidden"));
    el("auth-switch-btn").addEventListener("click", () => {
      isSignupMode = !isSignupMode;
      updateAuthModalMode();
    });
    el("auth-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const url = isSignupMode ? "/api/auth/signup" : "/api/auth/login";
      const body = {
        email: el("auth-email").value,
        password: el("auth-password").value,
        name: el("auth-name").value,
      };
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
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

    // Chat context menu
    el("ctx-pin").addEventListener("click", async () => {
      const c = state.chats.find((x) => x.id === state.ctxTargetChatId);
      if (!c) return;
      c.pinned = !c.pinned;
      if (state.user) {
        await fetch(`/api/chats/${c.id}`, {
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
      const next = prompt("Rename chat:", c.title);
      if (next && next.trim()) {
        c.title = next.trim();
        if (state.user) {
          await fetch(`/api/chats/${c.id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: c.title }),
          });
        }
        saveGuestChats();
        renderSidebar();
      }
    });
    el("ctx-share").addEventListener("click", () => shareActiveChat(state.ctxTargetChatId));
    el("ctx-delete").addEventListener("click", async () => {
      const id = state.ctxTargetChatId;
      state.chats = state.chats.filter((x) => x.id !== id);
      if (state.user) await fetch(`/api/chats/${id}`, { method: "DELETE" });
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
    el("project-manage-btn").addEventListener("click", () => {
      const p = state.projects.find((x) => x.id === state.activeProjectId);
      if (p) openProjectModal(p);
    });
    el("project-exit-btn").addEventListener("click", () => {
      state.activeProjectId = null;
      el("project-banner").classList.add("hidden");
      renderSidebar();
    });
    el("project-close").addEventListener("click", () => el("project-modal").classList.add("hidden"));
    el("project-save-btn").addEventListener("click", async () => {
      const name = el("project-name-input").value.trim();
      const instructions = el("project-inst-input").value;
      if (!name) return;
      if (state.editingProjectId) {
        await fetch(`/api/projects/${state.editingProjectId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, instructions }),
        });
      } else {
        const res = await fetch("/api/projects", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name, instructions }),
        });
        if (res.ok) {
          const proj = await res.json();
          state.activeProjectId = proj.id;
        }
      }
      el("project-modal").classList.add("hidden");
      await refreshAuthAndData();
      if (state.activeProjectId) selectProject(state.activeProjectId);
    });
    el("project-delete-btn").addEventListener("click", async () => {
      if (!state.editingProjectId) return;
      await fetch(`/api/projects/${state.editingProjectId}`, { method: "DELETE" });
      if (state.activeProjectId === state.editingProjectId) {
        state.activeProjectId = null;
        el("project-banner").classList.add("hidden");
      }
      el("project-modal").classList.add("hidden");
      await refreshAuthAndData();
    });
    el("project-add-file-btn").addEventListener("click", () => el("project-file-upload").click());
    el("project-file-upload").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file || !state.editingProjectId) return;
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(`/api/projects/${state.editingProjectId}/files`, { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) {
        showError(data.message || "File upload failed.");
      } else {
        const p = state.projects.find((x) => x.id === state.editingProjectId);
        if (p) {
          p.files.push(data);
          renderProjectFiles(p);
        }
      }
      e.target.value = "";
    });

    // Share modal
    el("share-close").addEventListener("click", () => el("share-modal").classList.add("hidden"));
    el("share-copy-btn").addEventListener("click", () =>
      copyWithFeedback(el("share-url-input").value, el("share-copy-btn"))
    );
    el("share-revoke-btn").addEventListener("click", async () => {
      if (!state.activeShareId) return;
      await fetch(`/api/share/${state.activeShareId}`, { method: "DELETE" });
      el("share-modal").classList.add("hidden");
    });

    // Error banner
    el("error-dismiss").addEventListener("click", hideError);
    el("error-retry").addEventListener("click", () => {
      if (state.lastRetryPayload) handleSend(state.lastRetryPayload);
    });

    // Close popovers on outside click
    document.addEventListener("click", () => {
      el("plus-menu").classList.add("hidden");
      el("profile-menu").classList.add("hidden");
      el("chat-ctx-menu").classList.add("hidden");
    });

    // Global shortcuts
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        el("prompt-input").focus();
      } else if (e.ctrlKey && e.key.toLowerCase() === "b") {
        e.preventDefault();
        toggleSidebar();
      } else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "m") {
        e.preventDefault();
        toggleRecording();
      } else if (e.key === "Escape") {
        el("settings-modal").classList.add("hidden");
        el("auth-modal").classList.add("hidden");
        el("project-modal").classList.add("hidden");
        el("share-modal").classList.add("hidden");
        el("image-drawer").classList.add("hidden");
        closeWebcam();
        if (window.innerWidth <= 900) closeSidebar();
      }
    });
  }

  init();
})();
