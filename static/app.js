(() => {
  const STORAGE_CHATS_KEY = "mm_assistant_chats_v1";
  const STORAGE_SETTINGS_KEY = "mm_assistant_settings_v1";

  const state = {
    config: null,
    chats: [],
    activeChatId: null,
    streaming: false,
    lastRetryPayload: null,
    image: {
      rawFile: null,
      originalUrl: null,
      processedUrl: null,
      processedBlob: null,
      grayscale: false,
      edge: false,
      brightness: 1.0,
      contrast: 1.0,
      metadata: null,
    },
    audio: {
      blob: null,
      recording: false,
      mediaRecorder: null,
      stream: null,
      chunks: [],
      timerId: null,
      startedAt: 0,
      animId: null,
      audioCtx: null,
    },
    webcamStream: null,
    settings: {
      theme: "dark",
      persona: "General",
      model: "gemini-3.5-flash-lite",
      temperature: 0.7,
      ttsEnabled: true,
      ttsAutoPlay: false,
      ttsLang: "en",
    },
    currentAudioPlayer: null,
  };

  const el = (id) => document.getElementById(id);

  // Elements
  const sidebar = el("sidebar");
  const sidebarBackdrop = el("sidebar-backdrop");
  const sidebarToggle = el("sidebar-toggle");
  const personaSelect = el("persona-select");
  const themeToggle = el("theme-toggle");
  const settingsOpen = el("settings-open");
  const settingsModal = el("settings-modal");
  const settingsClose = el("settings-close");
  const newChatBtn = el("new-chat-btn");
  const historyList = el("history-list");
  const errorBanner = el("error-banner");
  const errorText = el("error-text");
  const errorRetry = el("error-retry");
  const errorDismiss = el("error-dismiss");
  const chatScroll = el("chat-scroll");
  const emptyState = el("empty-state");
  const quickActions = el("quick-actions");
  const messagesList = el("messages-list");
  const attachmentBar = el("attachment-bar");
  const recordingBar = el("recording-bar");
  const recTimer = el("rec-timer");
  const recWaveform = el("rec-waveform");
  const recStopBtn = el("rec-stop-btn");
  const promptInput = el("prompt-input");
  const imageFileInput = el("image-file-input");
  const uploadImageBtn = el("upload-image-btn");
  const webcamBtn = el("webcam-btn");
  const voiceBtn = el("voice-btn");
  const sendBtn = el("send-btn");

  // Drawer elements
  const imageDrawer = el("image-drawer");
  const drawerClose = el("drawer-close");
  const drawerPreviewImg = el("drawer-preview-img");
  const compareBtn = el("compare-btn");
  const optGrayscale = el("opt-grayscale");
  const optEdge = el("opt-edge");
  const optBrightness = el("opt-brightness");
  const optContrast = el("opt-contrast");
  const valBrightness = el("val-brightness");
  const valContrast = el("val-contrast");
  const imageMetaGrid = el("image-meta-grid");
  const resetImageBtn = el("reset-image-btn");

  // Webcam modal
  const webcamModal = el("webcam-modal");
  const webcamVideo = el("webcam-video");
  const webcamClose = el("webcam-close");
  const webcamCancel = el("webcam-cancel");
  const webcamCapture = el("webcam-capture");

  // Settings modal elements
  const apiKeyStatus = el("api-key-status");
  const settingModel = el("setting-model");
  const settingTemp = el("setting-temp");
  const settingTempVal = el("setting-temp-val");
  const settingTts = el("setting-tts");
  const settingAutoplay = el("setting-autoplay");
  const settingLang = el("setting-lang");
  const exportMdBtn = el("export-md-btn");
  const exportJsonBtn = el("export-json-btn");
  const clearChatBtn = el("clear-chat-btn");

  // ---------------- Init ----------------
  async function init() {
    loadLocalState();
    applyTheme(state.settings.theme);
    configureMarked();

    if (window.innerWidth <= 900) {
      sidebar.classList.add("collapsed");
    }

    try {
      const res = await fetch("/api/config");
      if (!res.ok) throw new Error("Failed to load configuration.");
      state.config = await res.json();
      populateConfigUI();
    } catch (err) {
      showError("Could not connect to backend server. Check that uvicorn is running.");
    }

    if (!state.chats.length) {
      createNewChat(false);
    } else if (!state.activeChatId) {
      state.activeChatId = state.chats[0].id;
    }

    renderHistory();
    renderActiveChat();
    bindEvents();
  }

  function configureMarked() {
    if (window.marked) {
      window.marked.setOptions({ breaks: true, gfm: true });
    }
  }

  function loadLocalState() {
    try {
      const savedSettings = JSON.parse(localStorage.getItem(STORAGE_SETTINGS_KEY) || "null");
      if (savedSettings) Object.assign(state.settings, savedSettings);
      const savedChats = JSON.parse(localStorage.getItem(STORAGE_CHATS_KEY) || "[]");
      if (Array.isArray(savedChats)) state.chats = savedChats;
    } catch {
      state.chats = [];
    }
  }

  function saveSettings() {
    localStorage.setItem(STORAGE_SETTINGS_KEY, JSON.stringify(state.settings));
  }

  function saveChats() {
    localStorage.setItem(STORAGE_CHATS_KEY, JSON.stringify(state.chats));
  }

  function applyTheme(theme) {
    state.settings.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    const hljsLink = el("hljs-theme");
    if (hljsLink) {
      hljsLink.href =
        theme === "light"
          ? "/static/vendor/github.min.css"
          : "/static/vendor/github-dark.min.css";
    }
    saveSettings();
  }

  function populateConfigUI() {
    const personas = Object.keys(state.config.personas || {});
    personaSelect.innerHTML = personas
      .map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`)
      .join("");
    if (personas.includes(state.settings.persona)) {
      personaSelect.value = state.settings.persona;
    } else if (personas.length) {
      state.settings.persona = personas[0];
    }

    const models = state.config.models || [];
    settingModel.innerHTML = models
      .map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`)
      .join("");
    settingModel.value = models.includes(state.settings.model)
      ? state.settings.model
      : state.config.default_model;

    apiKeyStatus.textContent = state.config.api_key_loaded ? "yes" : "no";
    settingTemp.value = state.settings.temperature;
    settingTempVal.textContent = String(state.settings.temperature);
    settingTts.checked = state.settings.ttsEnabled;
    settingAutoplay.checked = state.settings.ttsAutoPlay;
    settingLang.value = state.settings.ttsLang;

    if (!state.config.api_key_loaded) {
      showError("API key is missing. Add GEMINI_API_KEY to your .env file and restart the server.");
    }

    renderQuickActions();
  }

  function renderQuickActions() {
    const personas = state.config?.personas || {};
    const actions = personas[state.settings.persona]?.quick_actions || [];
    quickActions.innerHTML = "";
    actions.forEach((act) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quick-chip";
      btn.textContent = act.label;
      btn.addEventListener("click", () => {
        promptInput.value = act.prompt;
        autoResizeTextarea();
        promptInput.focus();
      });
      quickActions.appendChild(btn);
    });
  }

  // ---------------- Chats & History ----------------
  function getActiveChat() {
    return state.chats.find((c) => c.id === state.activeChatId) || null;
  }

  function createNewChat(render = true) {
    const chat = {
      id: "chat_" + Date.now() + "_" + Math.random().toString(36).slice(2, 6),
      title: "New chat",
      messages: [],
    };
    state.chats.unshift(chat);
    state.activeChatId = chat.id;
    saveChats();
    if (render) {
      renderHistory();
      renderActiveChat();
      promptInput.focus();
    }
  }

  function renderHistory() {
    historyList.innerHTML = "";
    state.chats.forEach((chat) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "history-item" + (chat.id === state.activeChatId ? " active" : "");
      btn.textContent = chat.title || "New chat";
      btn.addEventListener("click", () => {
        state.activeChatId = chat.id;
        renderHistory();
        renderActiveChat();
        if (window.innerWidth <= 900) closeSidebar();
      });
      historyList.appendChild(btn);
    });
  }

  function renderActiveChat() {
    const chat = getActiveChat();
    messagesList.innerHTML = "";
    if (!chat || chat.messages.length === 0) {
      emptyState.classList.remove("hidden");
      return;
    }
    emptyState.classList.add("hidden");
    chat.messages.forEach((msg) => appendMessageElement(msg));
    scrollToBottom();
  }

  function appendMessageElement(msg) {
    const row = document.createElement("div");
    row.className = `message ${msg.role}`;

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";

    if (msg.imageUrl) {
      const img = document.createElement("img");
      img.src = msg.imageUrl;
      img.alt = "Attached image";
      img.className = "msg-image";
      bubble.appendChild(img);
    }

    const body = document.createElement("div");
    body.className = "msg-body";
    if (msg.role === "assistant") {
      renderMarkdownInto(body, msg.content || "");
    } else {
      body.textContent = msg.content || "";
    }
    bubble.appendChild(body);
    row.appendChild(bubble);

    if (msg.role === "assistant") {
      const footer = document.createElement("div");
      footer.className = "msg-footer";

      const meta = document.createElement("span");
      meta.className = "msg-meta";
      if (msg.meta) {
        const fb = msg.meta.fallback ? " · fallback" : "";
        meta.textContent = `${msg.meta.latency_ms}ms · ${msg.meta.model}${fb}`;
      }

      const actions = document.createElement("div");
      actions.className = "msg-actions";

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn-link";
      copyBtn.textContent = "Copy";
      copyBtn.addEventListener("click", () => copyText(msg.content || "", copyBtn));
      actions.appendChild(copyBtn);

      if (state.settings.ttsEnabled) {
        const ttsBtn = document.createElement("button");
        ttsBtn.type = "button";
        ttsBtn.className = "btn-link";
        ttsBtn.textContent = "Listen";
        ttsBtn.addEventListener("click", () => playTTS(msg.content || "", ttsBtn));
        actions.appendChild(ttsBtn);
      }

      footer.appendChild(meta);
      footer.appendChild(actions);
      row.appendChild(footer);
      row._refs = { body, meta, ttsBtn: actions.lastChild };
    }

    messagesList.appendChild(row);
    return row;
  }

  function renderMarkdownInto(container, markdownText) {
    if (window.marked) {
      container.innerHTML = window.marked.parse(markdownText);
    } else {
      container.textContent = markdownText;
    }
    container.querySelectorAll("pre").forEach((pre) => {
      const code = pre.querySelector("code");
      if (code && window.hljs) {
        window.hljs.highlightElement(code);
      }
      if (!pre.querySelector(".code-copy-btn")) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "code-copy-btn";
        btn.textContent = "Copy";
        btn.addEventListener("click", () => copyText(code ? code.textContent : pre.textContent, btn));
        pre.appendChild(btn);
      }
    });
  }

  async function copyText(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
      const prev = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => (btn.textContent = prev), 1400);
    } catch {
      showError("Clipboard permission denied.");
    }
  }

  async function playTTS(text, btn) {
    if (!text.trim()) return;
    if (state.currentAudioPlayer) {
      state.currentAudioPlayer.pause();
      state.currentAudioPlayer = null;
    }
    const prevLabel = btn ? btn.textContent : "";
    if (btn) btn.textContent = "Loading...";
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
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      state.currentAudioPlayer = audio;
      audio.onended = () => URL.revokeObjectURL(url);
      await audio.play();
      if (btn) btn.textContent = "Playing";
      audio.addEventListener("ended", () => {
        if (btn) btn.textContent = prevLabel || "Listen";
      });
    } catch (err) {
      if (btn) btn.textContent = prevLabel || "Listen";
      showError(err.message || "Unable to play voice output.");
    }
  }

  // ---------------- Send & SSE Streaming ----------------
  async function handleSend(retryPayload = null) {
    if (state.streaming) return;

    const prompt = retryPayload ? retryPayload.prompt : promptInput.value.trim();
    const imageBlob = retryPayload
      ? retryPayload.imageBlob
      : state.image.processedBlob || state.image.rawFile;
    const audioBlob = retryPayload ? retryPayload.audioBlob : state.audio.blob;

    if (!prompt && !imageBlob && !audioBlob) return;

    hideError();
    state.lastRetryPayload = { prompt, imageBlob, audioBlob };

    const chat = getActiveChat();
    if (!chat) return;

    const userDisplayText = prompt || (audioBlob ? "[Voice query]" : "[Image]");
    let imageDataUrl = null;
    if (imageBlob) {
      imageDataUrl = await blobToDataUrl(imageBlob);
    }

    if (!retryPayload) {
      const userMsg = { role: "user", content: userDisplayText, imageUrl: imageDataUrl };
      chat.messages.push(userMsg);
      if (chat.title === "New chat") {
        chat.title = userDisplayText.slice(0, 36);
        renderHistory();
      }
      emptyState.classList.add("hidden");
      appendMessageElement(userMsg);

      promptInput.value = "";
      autoResizeTextarea();
      clearAttachments();
    }

    const assistantMsg = { role: "assistant", content: "", meta: null };
    chat.messages.push(assistantMsg);
    const assistantRow = appendMessageElement(assistantMsg);
    scrollToBottom();

    state.streaming = true;
    sendBtn.disabled = true;

    const form = new FormData();
    form.append("prompt", prompt);
    form.append("persona", state.settings.persona);
    form.append("model", state.settings.model);
    form.append("temperature", String(state.settings.temperature));
    if (imageBlob) form.append("image", imageBlob, "image.jpg");
    if (audioBlob) form.append("audio", audioBlob, "voice.wav");

    try {
      const res = await fetch("/api/chat", { method: "POST", body: form });
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.message || "Request failed.");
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
          const parsed = parseSseFrame(frame);
          if (!parsed) continue;
          if (parsed.event === "token") {
            assistantMsg.content += parsed.data.text || "";
            renderMarkdownInto(assistantRow._refs.body, assistantMsg.content);
            scrollToBottom();
          } else if (parsed.event === "meta") {
            assistantMsg.meta = parsed.data;
            const fb = parsed.data.fallback ? " · fallback" : "";
            assistantRow._refs.meta.textContent = `${parsed.data.latency_ms}ms · ${parsed.data.model}${fb}`;
          } else if (parsed.event === "error") {
            throw new Error(parsed.data.message || "Stream error.");
          }
        }
      }

      saveChats();
      if (state.settings.ttsEnabled && state.settings.ttsAutoPlay && assistantMsg.content) {
        playTTS(assistantMsg.content, assistantRow._refs.ttsBtn);
      }
    } catch (err) {
      if (!assistantMsg.content) {
        chat.messages.pop();
        assistantRow.remove();
      }
      showError(err.message || "Failed to generate response.", true);
    } finally {
      state.streaming = false;
      sendBtn.disabled = false;
      saveChats();
    }
  }

  function parseSseFrame(frame) {
    const lines = frame.split("\n");
    let event = "message";
    let dataStr = "";
    for (const line of lines) {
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
  function renderAttachmentChips() {
    attachmentBar.innerHTML = "";
    const hasImg = Boolean(state.image.rawFile);
    const hasAud = Boolean(state.audio.blob);

    if (!hasImg && !hasAud) {
      attachmentBar.classList.add("hidden");
      return;
    }
    attachmentBar.classList.remove("hidden");

    if (hasImg) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";

      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "attach-chip-btn";
      openBtn.textContent = state.image.rawFile.name || "image.jpg";
      openBtn.title = "Open image adjustments";
      openBtn.addEventListener("click", () => imageDrawer.classList.remove("hidden"));

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "attach-chip-btn";
      removeBtn.textContent = "×";
      removeBtn.ariaLabel = "Remove image";
      removeBtn.addEventListener("click", clearImageAttachment);

      chip.appendChild(openBtn);
      chip.appendChild(removeBtn);
      attachmentBar.appendChild(chip);
    }

    if (hasAud) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";

      const label = document.createElement("span");
      label.textContent = "Voice note (WAV)";

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "attach-chip-btn";
      removeBtn.textContent = "×";
      removeBtn.ariaLabel = "Remove audio";
      removeBtn.addEventListener("click", () => {
        state.audio.blob = null;
        renderAttachmentChips();
      });

      chip.appendChild(label);
      chip.appendChild(removeBtn);
      attachmentBar.appendChild(chip);
    }
  }

  function clearImageAttachment() {
    if (state.image.originalUrl) URL.revokeObjectURL(state.image.originalUrl);
    state.image = {
      rawFile: null,
      originalUrl: null,
      processedUrl: null,
      processedBlob: null,
      grayscale: false,
      edge: false,
      brightness: 1.0,
      contrast: 1.0,
      metadata: null,
    };
    resetDrawerControls();
    imageDrawer.classList.add("hidden");
    renderAttachmentChips();
  }

  function clearAttachments() {
    clearImageAttachment();
    state.audio.blob = null;
    renderAttachmentChips();
  }

  function attachImageFile(file) {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      showError("Unsupported file type. Upload a JPG, PNG, or WEBP image.");
      return;
    }
    clearImageAttachment();
    state.image.rawFile = file;
    state.image.originalUrl = URL.createObjectURL(file);
    drawerPreviewImg.src = state.image.originalUrl;
    renderAttachmentChips();
    imageDrawer.classList.remove("hidden");
    requestImagePreview();
  }

  function resetDrawerControls() {
    optGrayscale.checked = false;
    optEdge.checked = false;
    optBrightness.value = "1.0";
    optContrast.value = "1.0";
    valBrightness.textContent = "1.0";
    valContrast.textContent = "1.0";
    imageMetaGrid.innerHTML = "";
  }

  let previewTimer = null;
  function scheduleImagePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(requestImagePreview, 250);
  }

  async function requestImagePreview() {
    if (!state.image.rawFile) return;
    const form = new FormData();
    form.append("image", state.image.rawFile);
    form.append("grayscale", String(optGrayscale.checked));
    form.append("edge_detection", String(optEdge.checked));
    form.append("brightness", optBrightness.value);
    form.append("contrast", optContrast.value);

    try {
      const res = await fetch("/api/preview", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || "Invalid image file.");

      state.image.processedUrl = data.preview_data_url;
      drawerPreviewImg.src = data.preview_data_url;
      state.image.processedBlob = await (await fetch(data.preview_data_url)).blob();
      state.image.metadata = data.metadata;
      renderImageMetadata(data.metadata);
    } catch (err) {
      showError(err.message || "Could not preview image.");
    }
  }

  function renderImageMetadata(meta) {
    if (!meta) return;
    imageMetaGrid.innerHTML = `
      <div><strong>Dimensions</strong><br>${escapeHtml(meta.dimensions)}</div>
      <div><strong>Aspect ratio</strong><br>${escapeHtml(meta.aspect_ratio)}</div>
      <div><strong>Color mode</strong><br>${escapeHtml(meta.mode)}</div>
      <div><strong>Resolution</strong><br>${escapeHtml(meta.megapixels)}</div>
    `;
  }

  // ---------------- Voice Recording -> 16-bit PCM WAV ----------------
  async function toggleVoiceRecording() {
    if (state.audio.recording) {
      stopVoiceRecording();
    } else {
      await startVoiceRecording();
    }
  }

  async function startVoiceRecording() {
    if (!navigator.mediaDevices?.getUserMedia) {
      showError("Microphone recording is not supported in this browser.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      state.audio.stream = stream;
      state.audio.mediaRecorder = recorder;
      state.audio.chunks = [];
      state.audio.recording = true;
      state.audio.startedAt = Date.now();

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) state.audio.chunks.push(e.data);
      };

      recorder.onstop = async () => {
        const rawBlob = new Blob(state.audio.chunks, { type: recorder.mimeType || "audio/webm" });
        try {
          state.audio.blob = await convertBlobToWav16(rawBlob);
          renderAttachmentChips();
        } catch {
          showError("Could not encode recorded audio.");
        }
        cleanupRecordingUI();
      };

      recorder.start();
      recordingBar.classList.remove("hidden");
      startRecTimer();
      startWaveform(stream);
    } catch {
      showError("Microphone access denied. Allow microphone permissions and try again.");
    }
  }

  function stopVoiceRecording() {
    if (state.audio.mediaRecorder && state.audio.recording) {
      state.audio.recording = false;
      state.audio.mediaRecorder.stop();
      state.audio.stream?.getTracks().forEach((t) => t.stop());
    }
  }

  function cleanupRecordingUI() {
    clearInterval(state.audio.timerId);
    cancelAnimationFrame(state.audio.animId);
    state.audio.audioCtx?.close().catch(() => {});
    state.audio.audioCtx = null;
    recordingBar.classList.add("hidden");
    recTimer.textContent = "00:00";
  }

  function startRecTimer() {
    clearInterval(state.audio.timerId);
    state.audio.timerId = setInterval(() => {
      const secs = Math.floor((Date.now() - state.audio.startedAt) / 1000);
      const mm = String(Math.floor(secs / 60)).padStart(2, "0");
      const ss = String(secs % 60).padStart(2, "0");
      recTimer.textContent = `${mm}:${ss}`;
    }, 250);
  }

  function startWaveform(stream) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    state.audio.audioCtx = ctx;
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 64;
    source.connect(analyser);

    const dataArray = new Uint8Array(analyser.frequencyBinCount);
    const canvasCtx = recWaveform.getContext("2d");

    function draw() {
      if (!state.audio.recording) return;
      state.audio.animId = requestAnimationFrame(draw);
      analyser.getByteFrequencyData(dataArray);
      canvasCtx.clearRect(0, 0, recWaveform.width, recWaveform.height);
      const barWidth = 4;
      const gap = 3;
      for (let i = 0; i < dataArray.length; i++) {
        const val = dataArray[i] / 255;
        const h = Math.max(2, val * recWaveform.height);
        const x = i * (barWidth + gap);
        if (x > recWaveform.width) break;
        canvasCtx.fillStyle = "#3b82f6";
        canvasCtx.fillRect(x, (recWaveform.height - h) / 2, barWidth, h);
      }
    }
    draw();
  }

  async function convertBlobToWav16(blob) {
    const arrayBuffer = await blob.arrayBuffer();
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const audioCtx = new AudioCtx();
    const audioBuffer = await audioCtx.decodeAudioData(arrayBuffer);
    await audioCtx.close();

    const numChannels = 1;
    const sampleRate = audioBuffer.sampleRate;
    const channelData = audioBuffer.getChannelData(0);
    const buffer = new ArrayBuffer(44 + channelData.length * 2);
    const view = new DataView(buffer);

    writeAscii(view, 0, "RIFF");
    view.setUint32(4, 36 + channelData.length * 2, true);
    writeAscii(view, 8, "WAVE");
    writeAscii(view, 12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, numChannels, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeAscii(view, 36, "data");
    view.setUint32(40, channelData.length * 2, true);

    let offset = 44;
    for (let i = 0; i < channelData.length; i++) {
      const s = Math.max(-1, Math.min(1, channelData[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
    return new Blob([view], { type: "audio/wav" });
  }

  function writeAscii(view, offset, str) {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  }

  // ---------------- Webcam Modal ----------------
  async function openWebcamModal() {
    if (!navigator.mediaDevices?.getUserMedia) {
      showError("Webcam is not supported in this browser.");
      return;
    }
    try {
      state.webcamStream = await navigator.mediaDevices.getUserMedia({ video: true });
      webcamVideo.srcObject = state.webcamStream;
      webcamModal.classList.remove("hidden");
    } catch {
      showError("Camera permission denied.");
    }
  }

  function closeWebcamModal() {
    state.webcamStream?.getTracks().forEach((t) => t.stop());
    state.webcamStream = null;
    webcamVideo.srcObject = null;
    webcamModal.classList.add("hidden");
  }

  function captureWebcamPhoto() {
    const canvas = document.createElement("canvas");
    canvas.width = webcamVideo.videoWidth || 640;
    canvas.height = webcamVideo.videoHeight || 480;
    canvas.getContext("2d").drawImage(webcamVideo, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (blob) {
          const file = new File([blob], "webcam.jpg", { type: "image/jpeg" });
          attachImageFile(file);
        }
        closeWebcamModal();
      },
      "image/jpeg",
      0.92
    );
  }

  // ---------------- Export & Helpers ----------------
  function exportChat(format) {
    const chat = getActiveChat();
    if (!chat) return;
    let content = "";
    let mime = "text/plain";
    let ext = "txt";

    if (format === "json") {
      content = JSON.stringify(chat, null, 2);
      mime = "application/json";
      ext = "json";
    } else {
      content = `# ${chat.title}\n\n` + chat.messages
        .map((m) => `## ${m.role === "user" ? "User" : "Assistant"}\n\n${m.content}\n`)
        .join("\n---\n\n");
      mime = "text/markdown";
      ext = "md";
    }

    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `chat-export.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function autoResizeTextarea() {
    promptInput.style.height = "auto";
    promptInput.style.height = Math.min(promptInput.scrollHeight, 132) + "px";
  }

  function scrollToBottom() {
    chatScroll.scrollTop = chatScroll.scrollHeight;
  }

  function showError(msg, canRetry = false) {
    errorText.textContent = msg;
    errorRetry.classList.toggle("hidden", !canRetry);
    errorBanner.classList.remove("hidden");
  }

  function hideError() {
    errorBanner.classList.add("hidden");
  }

  function toggleSidebar() {
    const collapsed = sidebar.classList.toggle("collapsed");
    if (window.innerWidth <= 900) {
      sidebarBackdrop.classList.toggle("hidden", collapsed);
    }
  }

  function closeSidebar() {
    sidebar.classList.add("collapsed");
    sidebarBackdrop.classList.add("hidden");
  }

  function blobToDataUrl(blob) {
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result);
      reader.readAsDataURL(blob);
    });
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // ---------------- Event Bindings ----------------
  function bindEvents() {
    sidebarToggle.addEventListener("click", toggleSidebar);
    sidebarBackdrop.addEventListener("click", closeSidebar);
    newChatBtn.addEventListener("click", () => createNewChat(true));

    themeToggle.addEventListener("click", () => {
      applyTheme(state.settings.theme === "dark" ? "light" : "dark");
    });

    personaSelect.addEventListener("change", () => {
      state.settings.persona = personaSelect.value;
      saveSettings();
      renderQuickActions();
    });

    promptInput.addEventListener("input", autoResizeTextarea);
    promptInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });

    sendBtn.addEventListener("click", () => handleSend());
    uploadImageBtn.addEventListener("click", () => imageFileInput.click());
    imageFileInput.addEventListener("change", (e) => {
      if (e.target.files?.[0]) attachImageFile(e.target.files[0]);
      imageFileInput.value = "";
    });

    webcamBtn.addEventListener("click", openWebcamModal);
    webcamClose.addEventListener("click", closeWebcamModal);
    webcamCancel.addEventListener("click", closeWebcamModal);
    webcamCapture.addEventListener("click", captureWebcamPhoto);

    voiceBtn.addEventListener("click", toggleVoiceRecording);
    recStopBtn.addEventListener("click", stopVoiceRecording);

    // Image drawer
    drawerClose.addEventListener("click", () => imageDrawer.classList.add("hidden"));
    [optGrayscale, optEdge].forEach((cb) => cb.addEventListener("change", scheduleImagePreview));
    optBrightness.addEventListener("input", () => {
      valBrightness.textContent = optBrightness.value;
      scheduleImagePreview();
    });
    optContrast.addEventListener("input", () => {
      valContrast.textContent = optContrast.value;
      scheduleImagePreview();
    });
    resetImageBtn.addEventListener("click", () => {
      resetDrawerControls();
      requestImagePreview();
    });

    // Hold-to-compare original vs processed
    const showOriginal = () => {
      if (state.image.originalUrl) drawerPreviewImg.src = state.image.originalUrl;
    };
    const showProcessed = () => {
      if (state.image.processedUrl) drawerPreviewImg.src = state.image.processedUrl;
    };
    compareBtn.addEventListener("pointerdown", showOriginal);
    compareBtn.addEventListener("pointerup", showProcessed);
    compareBtn.addEventListener("pointerleave", showProcessed);

    // Settings modal
    settingsOpen.addEventListener("click", () => settingsModal.classList.remove("hidden"));
    settingsClose.addEventListener("click", () => settingsModal.classList.add("hidden"));
    settingModel.addEventListener("change", () => {
      state.settings.model = settingModel.value;
      saveSettings();
    });
    settingTemp.addEventListener("input", () => {
      state.settings.temperature = parseFloat(settingTemp.value);
      settingTempVal.textContent = settingTemp.value;
      saveSettings();
    });
    settingTts.addEventListener("change", () => {
      state.settings.ttsEnabled = settingTts.checked;
      saveSettings();
      renderActiveChat();
    });
    settingAutoplay.addEventListener("change", () => {
      state.settings.ttsAutoPlay = settingAutoplay.checked;
      saveSettings();
    });
    settingLang.addEventListener("change", () => {
      state.settings.ttsLang = settingLang.value;
      saveSettings();
    });
    exportMdBtn.addEventListener("click", () => exportChat("md"));
    exportJsonBtn.addEventListener("click", () => exportChat("json"));
    clearChatBtn.addEventListener("click", () => {
      const chat = getActiveChat();
      if (chat) {
        chat.messages = [];
        chat.title = "New chat";
        saveChats();
        renderHistory();
        renderActiveChat();
      }
      settingsModal.classList.add("hidden");
    });

    // Error banner
    errorDismiss.addEventListener("click", hideError);
    errorRetry.addEventListener("click", () => {
      if (state.lastRetryPayload) handleSend(state.lastRetryPayload);
    });

    // Global keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        createNewChat(true);
      } else if (e.ctrlKey && e.key.toLowerCase() === "b") {
        e.preventDefault();
        toggleSidebar();
      } else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "m") {
        e.preventDefault();
        toggleVoiceRecording();
      } else if (e.key === "Escape") {
        settingsModal.classList.add("hidden");
        closeWebcamModal();
        imageDrawer.classList.add("hidden");
        if (window.innerWidth <= 900) closeSidebar();
      }
    });
  }

  init();
})();
