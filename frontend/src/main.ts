import axios from "axios";
import "./style.css";

const api = axios.create({ baseURL: "/api/v1", timeout: 60000 });

declare global {
  interface Window {
    ONBOARDIQ_BOT_CONTEXT?: Partial<BotContext>;
  }
}

type BotContext = {
  authToken: string;
  customerId: string;
  customerName: string;
  sessionId: string;
  caseId: string;
};
type Role = "user" | "bot" | "system";
type Message = { role: Role; html: string; time: string; speakText?: string };

function safeGet(key: string, fallback = ""): string {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function safeSet(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Ignore storage write failures in restricted environments.
  }
}

const host = window.ONBOARDIQ_BOT_CONTEXT || {};
const ctx: BotContext = {
  authToken: host.authToken || safeGet("obq_host_access_token", ""),
  customerId: host.customerId || safeGet("obq_customer_id", "CUST0001"),
  customerName: host.customerName || safeGet("obq_customer_name", "Customer"),
  sessionId: host.sessionId || safeGet("obq_session_id", "SESSION-UI-01"),
  caseId: host.caseId || safeGet("obq_case_id", "CASE-VOICE-01"),
};
let preferredLanguage = safeGet("obq_preferred_language", "en");
let aiVoiceEnabled = safeGet("obq_ai_voice_enabled", "true") !== "false";

let messages: Message[] = [];
let mediaRecorder: MediaRecorder | null = null;
let mediaStream: MediaStream | null = null;
let chunks: Blob[] = [];
let eventSource: EventSource | null = null;

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) throw new Error("App root not found.");

app.innerHTML = `
<div class="widgetRoot">
  <button id="botLauncher" class="botLauncher hidden">💬</button>
  <section id="botPanel" class="botPanel">
    <header class="botHeader">
      <div>
        <h2>OnBoardIQ Assistant</h2>
        <p id="authStatus" class="botStatus"></p>
      </div>
      <div class="headerActions">
        <button id="startCallBtn" class="headerActionBtn" title="Request call assistance">Call</button>
        <button id="botClose" class="closeBtn">✕</button>
      </div>
    </header>

    <div id="welcomePanel" class="welcomePanel">
      <h3>How can I help you today?</h3>
      <div class="languagePicker">
        <span>Preferred language</span>
        <div class="languageActions">
          <button class="languageBtn" data-lang="en">English</button>
          <button class="languageBtn" data-lang="hi">Hindi</button>
        </div>
      </div>
      <div class="welcomeActions">
        <button class="quickPromptBtn" data-prompt="Check onboarding status">Check onboarding status</button>
        <button class="quickPromptBtn" data-prompt="Recover abandoned application">Recover abandoned application</button>
        <button class="quickPromptBtn" data-prompt="What documents are missing?">Understand missing documents</button>
        <button class="quickPromptBtn" data-prompt="Explain onboarding requirements">Explain onboarding requirements</button>
      </div>
    </div>

    <div id="chatWindow" class="chatWindow"></div>

    <div class="composer">
      <div class="composerShell">
        <textarea id="chatInput" placeholder="Message OnBoardIQ..."></textarea>
        <div class="composerActions">
          <button id="voiceEnableBtn" class="iconAction subtleAction" aria-label="AI voice response toggle" title="AI voice response toggle">
            AI Voice
          </button>
          <button id="micToggleBtn" class="iconAction" aria-label="Start voice input" title="Start voice input">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 14c1.66 0 3-1.34 3-3V5a3 3 0 1 0-6 0v6c0 1.66 1.34 3 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2z"/></svg>
          </button>
          <button id="sendTextBtn" class="iconAction sendAction" aria-label="Send message" title="Send message">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3.4 20.4 17.45-7.48a1 1 0 0 0 0-1.84L3.4 3.6a.75.75 0 0 0-1.04.88l1.68 6.52a1 1 0 0 0 .73.72l8.08 1.83-8.08 1.84a1 1 0 0 0-.73.72l-1.68 6.51a.75.75 0 0 0 1.04.88Z"/></svg>
          </button>
        </div>
      </div>
      <p id="liveTranscript" class="liveTranscript"></p>
    </div>
  </section>
</div>
`;

const botLauncher = getEl<HTMLButtonElement>("botLauncher");
const botPanel = getEl<HTMLElement>("botPanel");
const botClose = getEl<HTMLButtonElement>("botClose");
const authStatus = getEl<HTMLParagraphElement>("authStatus");
const welcomePanel = getEl<HTMLDivElement>("welcomePanel");
const chatWindow = getEl<HTMLDivElement>("chatWindow");
const chatInput = getEl<HTMLTextAreaElement>("chatInput");
const liveTranscript = getEl<HTMLParagraphElement>("liveTranscript");
const micToggleBtn = getEl<HTMLButtonElement>("micToggleBtn");
const voiceEnableBtn = getEl<HTMLButtonElement>("voiceEnableBtn");
const startCallBtn = getEl<HTMLButtonElement>("startCallBtn");

persistContext();
updateStatus();
connectRealtimeStream();
bindQuickPrompts();
bindLanguagePicker();
bindVoiceEnable();
setupMicRecording();
updateVoiceControls();
addText("system", "Welcome! Ask anything about onboarding and I will help recover the journey.");

botLauncher.onclick = () => {
  botPanel.classList.remove("hidden");
  botLauncher.classList.add("hidden");
};
botClose.onclick = () => {
  botPanel.classList.add("hidden");
  botLauncher.classList.remove("hidden");
};
getEl<HTMLButtonElement>("sendTextBtn").onclick = () =>
  run(async () => {
    const text = chatInput.value.trim();
    if (!text) throw new Error("Type a message first.");
    await handleTranscript(text, "chat_text");
  });
chatInput.onkeydown = (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    getEl<HTMLButtonElement>("sendTextBtn").click();
  }
};
startCallBtn.onclick = () =>
  run(async () => {
    const phone = window.prompt("Enter customer phone number for call assistance (e.g. +919999999999):");
    if (!phone) return;
    const { data } = await api.post(
      "/voice/call/start",
      {
        case_id: ctx.caseId,
        customer_id: ctx.customerId,
        phone_number: phone.trim(),
      },
      authHeaders(),
    );
    addText("system", `Call initiated. Status: ${String(data.status || "started")}`);
    addText("bot", "Our support assistant call has been initiated. Please expect a call shortly.");
  });

function getEl<T extends HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing element: ${id}`);
  return el as T;
}

function now() {
  return new Date().toLocaleTimeString();
}

function authHeaders() {
  if (!ctx.authToken) return { headers: {} as Record<string, string> };
  return { headers: { Authorization: `Bearer ${ctx.authToken}` } };
}

function persistContext() {
  safeSet("obq_host_access_token", ctx.authToken);
  safeSet("obq_customer_id", ctx.customerId);
  safeSet("obq_customer_name", ctx.customerName);
  safeSet("obq_session_id", ctx.sessionId);
  safeSet("obq_case_id", ctx.caseId);
  safeSet("obq_preferred_language", preferredLanguage);
  safeSet("obq_ai_voice_enabled", aiVoiceEnabled ? "true" : "false");
}

function updateStatus() {
  authStatus.textContent = ctx.authToken ? "Connected to host context" : "Connected (dev mode, token optional)";
  authStatus.className = "botStatus ok";
}

function connectRealtimeStream() {
  if (eventSource) {
    eventSource.close();
    eventSource = null;
  }
  if (!ctx.authToken) return;

  const streamUrl = `/api/v1/events/stream?access_token=${encodeURIComponent(ctx.authToken)}`;
  eventSource = new EventSource(streamUrl);
  eventSource.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data) as {
        event_type?: string;
        payload?: Record<string, unknown>;
      };
      handleRealtimeEvent(String(parsed.event_type || "event"), parsed.payload || {});
    } catch {
      addText("system", "Realtime update received.");
    }
  };
}

function handleRealtimeEvent(eventType: string, payload: Record<string, unknown>) {
  if (eventType === "review.decided") {
    addText("system", `Human review ${String(payload.status || "updated")} for case ${String(payload.case_id || "")}.`);
    if (payload.final_message) addText("bot", `Final reviewed response:\n${String(payload.final_message)}`);
    return;
  }
  if (eventType === "notification.sent") {
    addText("system", `Notification sent to ${String(payload.recipient || "recipient")}.`);
    return;
  }
  if (eventType === "call.status_updated") {
    addText("system", `Call status: ${String(payload.status || "unknown")}.`);
  }
}

function bindQuickPrompts() {
  document.querySelectorAll<HTMLButtonElement>(".quickPromptBtn").forEach((btn) => {
    btn.onclick = () => {
      chatInput.value = btn.dataset.prompt || "";
      chatInput.focus();
    };
  });
}

function bindLanguagePicker() {
  document.querySelectorAll<HTMLButtonElement>(".languageBtn").forEach((button) => {
    button.classList.toggle("active", button.dataset.lang === preferredLanguage);
    button.onclick = () => {
      preferredLanguage = button.dataset.lang === "hi" ? "hi" : "en";
      safeSet("obq_preferred_language", preferredLanguage);
      document.querySelectorAll<HTMLButtonElement>(".languageBtn").forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.lang === preferredLanguage);
      });
    };
  });
}

function bindVoiceEnable() {
  voiceEnableBtn.onclick = () => {
    aiVoiceEnabled = !aiVoiceEnabled;
    if (!aiVoiceEnabled && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    persistContext();
    updateVoiceControls();
  };
}

function updateVoiceControls() {
  voiceEnableBtn.classList.toggle("active", aiVoiceEnabled);
  voiceEnableBtn.textContent = aiVoiceEnabled ? "AI Voice On" : "AI Voice Off";
}

function addText(role: Role, text: string) {
  messages.push({
    role,
    html: `<p>${escapeHtml(text).replaceAll("\n", "<br/>")}</p>`,
    time: now(),
    speakText: role === "bot" ? text : undefined,
  });
  renderMessages();
}

function addHtml(role: Role, html: string) {
  messages.push({ role, html, time: now() });
  renderMessages();
}

function renderMessages() {
  chatWindow.innerHTML = messages
    .map(
      (msg, idx) => `
      <div class="msgRow ${msg.role}">
        <div class="bubble ${msg.role}">
          ${msg.role === "bot" && msg.speakText ? `<button class="speakBtn" data-msg-index="${idx}" title="Play voice">🔊</button>` : ""}
          ${msg.html}
          <span>${msg.time}</span>
        </div>
      </div>`,
    )
    .join("");
  bindSpeakButtons();
  chatWindow.scrollTop = chatWindow.scrollHeight;
}

function bindSpeakButtons() {
  chatWindow.querySelectorAll<HTMLButtonElement>(".speakBtn").forEach((button) => {
    button.onclick = () => {
      const idx = Number(button.dataset.msgIndex || "-1");
      if (Number.isNaN(idx) || idx < 0 || idx >= messages.length) return;
      const text = messages[idx].speakText || "";
      speak(text);
    };
  });
}

async function handleTranscript(text: string, source: string) {
  welcomePanel.style.display = "none";
  addText("user", text);
  const clearAck = addFastAck();
  chatInput.value = "";
  const clearThinking = showThinking();

  try {
    const { data } = await api.post(
      "/voice/assist",
      {
        session_id: ctx.sessionId,
        case_id: ctx.caseId,
        customer_id: ctx.customerId,
        transcript: text,
        source,
        preferred_language: preferredLanguage,
      },
      authHeaders(),
    );
    clearAck();
    clearThinking();
    const response = data as Record<string, unknown>;
    addText("bot", formatBotReply(response));
    speak(String(response.suggestion_text || ""));
  } catch (error) {
    clearAck();
    clearThinking();
    throw error;
  }
}

function addFastAck() {
  const token = `ack-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  const message =
    preferredLanguage === "hi" ? "Samajh gaya, main check kar raha hoon..." : "Got it. Let me quickly check that...";
  addHtml("system", `<div class="thinkingCard" data-ack-token="${token}"><p>${escapeHtml(message)}</p></div>`);
  return () => {
    messages = messages.filter((messageItem) => !messageItem.html.includes(`data-ack-token="${token}"`));
    renderMessages();
  };
}

function showThinking() {
  const token = `thinking-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  addHtml(
    "system",
    `
      <div class="thinkingCard" data-thinking-token="${token}">
        <span class="thinkingDot"></span>
        <p>Thinking through the best recovery response...</p>
      </div>
    `,
  );
  return () => {
    messages = messages.filter((message) => !message.html.includes(`data-thinking-token="${token}"`));
    renderMessages();
  };
}

function setupMicRecording() {
  micToggleBtn.onclick = () =>
    run(async () => {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("Mic recording not supported.");

      if (mediaRecorder?.state === "recording") {
        mediaRecorder.stop();
        liveTranscript.textContent = "Stopping...";
        setMicVisualState(false);
        return;
      }

      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      mediaRecorder = new MediaRecorder(mediaStream, { mimeType: "audio/webm" });
      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };
      mediaRecorder.onstop = () => {
        liveTranscript.textContent = "Sending voice...";
        setMicVisualState(false);
        if (mediaStream) mediaStream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunks, { type: "audio/webm" });
        if (blob.size < 1024) {
          addErrorCard("No audible voice captured. Please speak closer to mic.");
          liveTranscript.textContent = "";
          return;
        }
        void run(async () => {
          addText("user", "[Live voice message]");
          const form = new FormData();
          form.append("session_id", ctx.sessionId);
          form.append("case_id", ctx.caseId);
          form.append("customer_id", ctx.customerId);
          form.append("source", "live_mic");
          form.append("preferred_language", preferredLanguage);
          form.append("audio_file", blob, `voice-${Date.now()}.webm`);
          const clearThinking = showThinking();

          try {
            const { data } = await api.post("/voice/assist/audio", form, {
              ...authHeaders(),
              headers: {
                ...authHeaders().headers,
                "Content-Type": "multipart/form-data",
              },
            });

            clearThinking();
            const response = data as Record<string, unknown>;
            addText("bot", formatBotReply(response));
            speak(String(response.suggestion_text || ""));
            liveTranscript.textContent = "";
          } catch (error) {
            clearThinking();
            throw error;
          }
        });
      };
      mediaRecorder.start(250);
      setMicVisualState(true);
      liveTranscript.textContent = "Listening... tap mic again to stop";
    });
}

function setMicVisualState(isRecording: boolean) {
  micToggleBtn.classList.toggle("recording", isRecording);
  micToggleBtn.setAttribute("aria-label", isRecording ? "Stop voice input" : "Start voice input");
  micToggleBtn.setAttribute("title", isRecording ? "Stop voice input" : "Start voice input");
}

function addErrorCard(message: string) {
  addHtml(
    "system",
    `
      <div class="errorCard">
        <strong>Request issue</strong>
        <p>${escapeHtml(message)}</p>
      </div>
    `,
  );
}

function formatBotReply(response: Record<string, unknown>) {
  const primary = String(response.suggestion_text || "").trim();
  const lastBot = [...messages].reverse().find((msg) => msg.role === "bot")?.speakText?.trim().toLowerCase() || "";
  const normalizedPrimary = primary.toLowerCase();

  if (primary && normalizedPrimary && normalizedPrimary === lastBot) {
    return preferredLanguage === "hi"
      ? "Main same issue samajh raha hoon. Kya aap alternative documents dekhna chahenge ya direct support call chahenge?"
      : "I see this is the same issue. Would you like alternative document options or direct support call assistance?";
  }

  if (primary) {
    if (Boolean(response.review_required)) {
      const suffix =
        preferredLanguage === "hi"
          ? "\n\n(Main is request ko internally verify bhi kar raha hoon.)"
          : "\n\n(I am also verifying this internally.)";
      return `${primary}${suffix}`;
    }
    return primary;
  }

  if (Boolean(response.review_required)) {
    return preferredLanguage === "hi"
      ? "Dhanyavaad. Aapki request review team ko bhej di gayi hai. Hum jaldi update denge."
      : "Thanks. Your request has been sent for internal review. We will share an update shortly.";
  }
  return preferredLanguage === "hi"
    ? "Main yahan aapki onboarding mein madad ke liye hoon. Kripya apni exact problem batayein."
    : "I am here to help with your onboarding. Please share your exact issue.";
}

function speak(text: string) {
  if (!text || !aiVoiceEnabled || !("speechSynthesis" in window)) return;
  const synth = window.speechSynthesis;
  const allVoices = synth.getVoices();
  const langPrefix = preferredLanguage === "hi" ? "hi" : "en";
  const languageVoices = allVoices.filter((voice) => voice.lang.toLowerCase().startsWith(langPrefix));
  const femaleVoice =
    languageVoices.find((voice) => /female|woman|zira|susan|aria|samantha|heera/i.test(voice.name)) ||
    languageVoices[0] ||
    allVoices[0];
  const utterance = new SpeechSynthesisUtterance(text);
  if (femaleVoice) utterance.voice = femaleVoice;
  utterance.rate = 0.95;
  utterance.pitch = 1.15;
  utterance.volume = 1;
  utterance.lang = preferredLanguage === "hi" ? "hi-IN" : "en-US";
  synth.cancel();
  synth.speak(utterance);
}

async function run(work: () => Promise<void>) {
  try {
    await work();
  } catch (error) {
    let message = error instanceof Error ? error.message : String(error);
    if (axios.isAxiosError(error) && error.code === "ECONNABORTED") {
      message = "The request took too long and timed out. Please try again.";
    }
    addErrorCard(message);
  }
}

function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
