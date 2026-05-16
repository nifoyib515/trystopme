function trimTrailingSlash(s) {
  return s.replace(/\/$/, "");
}

/**
 * На проде nginx отдаёт UI и проксирует те же пути (/dialogs, /auth, …) на FastAPI.
 * Если не задать VITE_API_BASE при сборке, браузер ходил бы на localhost:8000 — список ботов пустой.
 */
function resolveApiBase() {
  const raw = import.meta.env.VITE_API_BASE;
  const env = typeof raw === "string" ? raw.trim() : "";
  if (env) return trimTrailingSlash(env);
  if (import.meta.env.DEV) return "http://localhost:8000";
  return "";
}

const API_BASE = resolveApiBase();

function resolveWsUrl() {
  const raw = import.meta.env.VITE_WS_URL;
  const env = typeof raw === "string" ? raw.trim() : "";
  if (env) return env;
  if (import.meta.env.DEV) return "ws://127.0.0.1:8000/ws";
  if (typeof window !== "undefined" && window.location?.origin) {
    const wsUrl = new URL("/ws", window.location.origin);
    wsUrl.protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    return wsUrl.toString();
  }
  return "ws://127.0.0.1:8000/ws";
}

const WS_URL = resolveWsUrl();

async function getErrorMessage(response, fallbackMessage) {
  try {
    const payload = await response.json();
    if (payload?.detail) {
      return payload.detail;
    }
  } catch {
    // ignore parsing error and return fallback
  }
  return fallbackMessage;
}

export async function sendPhone(phone) {
  const response = await fetch(`${API_BASE}/auth/phone`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone }),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось отправить номер"));
  return response.json();
}

export async function verifyCode(phone, code) {
  const response = await fetch(`${API_BASE}/auth/code`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, code }),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось подтвердить код"));
  return response.json();
}

export async function verifyPassword(phone, password) {
  const response = await fetch(`${API_BASE}/auth/password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone, password }),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось проверить пароль"));
  return response.json();
}

export async function restoreSession(phone) {
  const response = await fetch(`${API_BASE}/auth/restore`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ phone }),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось восстановить сессию"));
  return response.json();
}

export async function getDialogs() {
  const response = await fetch(`${API_BASE}/dialogs`);
  if (!response.ok) throw new Error("Не удалось загрузить чаты");
  return response.json();
}

export async function getMessages(dialogId) {
  const response = await fetch(`${API_BASE}/dialogs/${dialogId}`);
  if (!response.ok) throw new Error("Не удалось загрузить сообщения");
  return response.json();
}

export async function getDialogMeta(dialogId) {
  const response = await fetch(`${API_BASE}/dialogs/${dialogId}/meta`);
  if (!response.ok) throw new Error("Не удалось загрузить статус диалога");
  return response.json();
}

export async function sendMessage(dialogId, text) {
  const response = await fetch(`${API_BASE}/dialogs/${dialogId}/send`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось отправить сообщение"));
  return response.json();
}

export async function sendPhotoMessage(dialogId, file, caption = "") {
  const formData = new FormData();
  formData.append("file", file);
  if (caption && caption.trim()) {
    formData.append("caption", caption.trim());
  }
  const response = await fetch(`${API_BASE}/dialogs/${dialogId}/send_photo`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось отправить фото"));
  return response.json();
}

export async function getSuggestion(payload) {
  const response = await fetch(`${API_BASE}/ai/suggest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error("Не удалось получить AI подсказку");
  return response.json();
}

export async function getAiSettings() {
  const response = await fetch(`${API_BASE}/ai/settings`);
  if (!response.ok) throw new Error("Не удалось загрузить AI-настройки");
  return response.json();
}

export async function updateAiSettings(settings) {
  const response = await fetch(`${API_BASE}/ai/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
  if (!response.ok) throw new Error("Не удалось сохранить AI-настройки");
  return response.json();
}

export async function getKnowledgeDocuments() {
  const response = await fetch(`${API_BASE}/ai/knowledge`);
  if (!response.ok) throw new Error("Не удалось загрузить базу знаний");
  return response.json();
}

export async function addKnowledgeDocument(payload) {
  const response = await fetch(`${API_BASE}/ai/knowledge`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось сохранить документ"));
  return response.json();
}

export async function deleteKnowledgeDocument(docId) {
  const response = await fetch(`${API_BASE}/ai/knowledge/${docId}`, { method: "DELETE" });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось удалить документ"));
  return response.json();
}

export async function getBotPfStats() {
  let response = await fetch(`${API_BASE}/dialogs/bot-pf/stats`);
  if (response.status === 404) {
    response = await fetch(`${API_BASE}/ai/bot-stats`);
  }
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось загрузить статистику бота"));
  return response.json();
}

export async function postBotPfBroadcast(text) {
  let response = await fetch(`${API_BASE}/dialogs/bot-pf/broadcast`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (response.status === 404) {
    response = await fetch(`${API_BASE}/ai/bot-broadcast`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
  }
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось выполнить рассылку"));
  return response.json();
}

export async function sendAiFeedback(payload) {
  const response = await fetch(`${API_BASE}/ai/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(await getErrorMessage(response, "Не удалось отправить feedback"));
  return response.json();
}

export function createWs(onMessage) {
  const ws = new WebSocket(WS_URL);
  ws.onmessage = (event) => {
    const payload = JSON.parse(event.data);
    onMessage(payload);
  };
  return ws;
}
