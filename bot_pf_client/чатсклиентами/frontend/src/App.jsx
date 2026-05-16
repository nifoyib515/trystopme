import { useEffect, useMemo, useRef, useState } from "react";
import ChatList from "./components/ChatList";
import ChatWindow from "./components/ChatWindow";
import LoginPage from "./components/LoginPage";
import {
  addKnowledgeDocument,
  createWs,
  deleteKnowledgeDocument,
  getAiSettings,
  getBotPfStats,
  getDialogMeta,
  getDialogs,
  getKnowledgeDocuments,
  getMessages,
  getSuggestion,
  postBotPfBroadcast,
  restoreSession,
  sendMessage,
  sendPhotoMessage,
  updateAiSettings,
} from "./services/api";

export default function App() {
  const [authorized, setAuthorized] = useState(false);
  const [phone, setPhone] = useState(() => localStorage.getItem("telegram_phone") || "");
  const [dialogs, setDialogs] = useState([]);
  const [selectedDialog, setSelectedDialog] = useState(null);
  const [messages, setMessages] = useState([]);
  const [suggestions, setSuggestions] = useState([]);
  const [aiSettings, setAiSettings] = useState({
    tone: "тепло и по делу, как живой менеджер в переписке",
    instruction: "",
    suggestions_count: 3,
  });
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsSaving, setSettingsSaving] = useState(false);
  const [suggestLoading, setSuggestLoading] = useState(false);
  const [suggestError, setSuggestError] = useState("");
  const [knowledgeDocs, setKnowledgeDocs] = useState([]);
  const [knowledgeLoading, setKnowledgeLoading] = useState(false);
  const [knowledgeSaving, setKnowledgeSaving] = useState(false);
  const [knowledgeTitle, setKnowledgeTitle] = useState("");
  const [knowledgeBody, setKnowledgeBody] = useState("");
  const [knowledgeError, setKnowledgeError] = useState("");
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [mobileChatOpen, setMobileChatOpen] = useState(false);
  /** Личка Telethon vs клиенты сайта-бота vs рассылка */
  const [chatInboxTab, setChatInboxTab] = useState(() => {
    try {
      const raw = sessionStorage.getItem("tg_panel_inbox_tab_v2");
      if (raw === "bot" || raw === "telegram" || raw === "broadcast") return raw;
      const legacy = sessionStorage.getItem("tg_panel_inbox_tab_v1");
      if (legacy === "bot" || legacy === "telegram") return legacy;
    } catch {
      /* ignore */
    }
    return "telegram";
  });
  const [botPfStats, setBotPfStats] = useState(null);
  const [botPfStatsError, setBotPfStatsError] = useState("");
  const [botPfStatsLoading, setBotPfStatsLoading] = useState(false);
  const [broadcastText, setBroadcastText] = useState("");
  const [broadcastSending, setBroadcastSending] = useState(false);
  const [broadcastResult, setBroadcastResult] = useState(null);
  const [unreadByDialogId, setUnreadByDialogId] = useState({});
  const [focusedMessageIds, setFocusedMessageIds] = useState([]);
  const [selectedDialogMeta, setSelectedDialogMeta] = useState({
    is_online: null,
    last_seen: "",
    last_outgoing_read: null,
  });
  const didRestore = useRef(false);
  const selectedDialogIdRef = useRef(null);
  const mobileChatOpenRef = useRef(false);

  const unreadStorageKey = () => {
    const keyPhone = (phone || localStorage.getItem("telegram_phone") || "anon").trim();
    return `tg_panel_unread_v1_${keyPhone}`;
  };

  const dialogMap = useMemo(() => {
    const map = new Map();
    dialogs.forEach((dialog) => map.set(dialog.id, dialog));
    return map;
  }, [dialogs]);

  useEffect(() => {
    if (didRestore.current) return;
    didRestore.current = true;

    const storedPhone = phone.trim();
    if (!storedPhone) {
      setCheckingAuth(false);
      return;
    }

    restoreSession(storedPhone)
      .then(() => setAuthorized(true))
      .catch(() => {
        localStorage.removeItem("telegram_phone");
        setPhone("");
      })
      .finally(() => setCheckingAuth(false));
  }, []);

  useEffect(() => {
    if (!authorized) return;
    getDialogs().then(setDialogs).catch(console.error);
    getAiSettings().then(setAiSettings).catch(console.error);
  }, [authorized]);

  useEffect(() => {
    if (!authorized) return undefined;
    const timer = window.setInterval(() => {
      getDialogs().then(setDialogs).catch(() => {});
    }, 25000);
    return () => window.clearInterval(timer);
  }, [authorized]);

  useEffect(() => {
    if (!authorized || !selectedDialog?.id || selectedDialog.dialog_type !== "bot_pf") return undefined;
    const id = selectedDialog.id;
    const timer = window.setInterval(() => {
      getMessages(id).then(setMessages).catch(() => {});
    }, 2500);
    return () => window.clearInterval(timer);
  }, [authorized, selectedDialog?.id, selectedDialog?.dialog_type]);

  useEffect(() => {
    selectedDialogIdRef.current = selectedDialog?.id ?? null;
  }, [selectedDialog]);

  useEffect(() => {
    mobileChatOpenRef.current = mobileChatOpen;
  }, [mobileChatOpen]);

  useEffect(() => {
    if (!authorized) return;
    let initial = {};
    try {
      const raw = localStorage.getItem(unreadStorageKey());
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") initial = parsed;
      }
    } catch {
      // ignore
    }
    setUnreadByDialogId(initial);
  }, [authorized, phone]);

  useEffect(() => {
    if (!authorized) return;
    const timer = window.setTimeout(() => {
      try {
        localStorage.setItem(unreadStorageKey(), JSON.stringify(unreadByDialogId));
      } catch {
        // ignore
      }
    }, 80);
    return () => window.clearTimeout(timer);
  }, [authorized, unreadByDialogId, phone]);

  useEffect(() => {
    if (!selectedDialog) {
      setMessages([]);
      setSuggestions([]);
      setSuggestError("");
      setFocusedMessageIds([]);
      return;
    }
    setMessages([]);
    getMessages(selectedDialog.id).then(setMessages).catch(console.error);
  }, [selectedDialog]);

  useEffect(() => {
    try {
      sessionStorage.setItem("tg_panel_inbox_tab_v2", chatInboxTab);
    } catch {
      /* ignore */
    }
  }, [chatInboxTab]);

  useEffect(() => {
    if (!selectedDialog) return undefined;
    let stopped = false;

    async function refreshMeta() {
      try {
        const meta = await getDialogMeta(selectedDialog.id);
        if (!stopped) {
          setSelectedDialogMeta({
            is_online: meta?.is_online ?? null,
            last_seen: String(meta?.last_seen || ""),
            last_outgoing_read: meta?.last_outgoing_read ?? null,
          });
        }
      } catch {
        if (!stopped) {
          setSelectedDialogMeta({
            is_online: null,
            last_seen: "",
            last_outgoing_read: null,
          });
        }
      }
    }

    void refreshMeta();
    const timer = window.setInterval(refreshMeta, 15000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [selectedDialog]);

  useEffect(() => {
    if (!authorized || !settingsOpen) return undefined;
    let cancelled = false;
    setKnowledgeLoading(true);
    setKnowledgeError("");
    getKnowledgeDocuments()
      .then((rows) => {
        if (!cancelled) setKnowledgeDocs(rows);
      })
      .catch((error) => {
        if (!cancelled) setKnowledgeError(error?.message || "Не удалось загрузить базу знаний");
      })
      .finally(() => {
        if (!cancelled) setKnowledgeLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [authorized, settingsOpen]);

  function handleKnowledgeFile(file) {
    const reader = new FileReader();
    reader.onload = () => {
      const text = typeof reader.result === "string" ? reader.result : "";
      setKnowledgeBody((prev) => (prev ? `${prev.trim()}\n\n${text}` : text));
    };
    reader.onerror = () => setKnowledgeError("Не удалось прочитать файл");
    reader.readAsText(file, "UTF-8");
  }

  async function handleAddKnowledge() {
    const content = knowledgeBody.trim();
    if (!content) return;
    setKnowledgeSaving(true);
    setKnowledgeError("");
    try {
      await addKnowledgeDocument({ title: knowledgeTitle.trim(), content });
      setKnowledgeBody("");
      setKnowledgeTitle("");
      const rows = await getKnowledgeDocuments();
      setKnowledgeDocs(rows);
    } catch (error) {
      setKnowledgeError(error?.message || "Не удалось сохранить");
    } finally {
      setKnowledgeSaving(false);
    }
  }

  async function handleDeleteKnowledge(docId) {
    setKnowledgeError("");
    try {
      await deleteKnowledgeDocument(docId);
      setKnowledgeDocs((prev) => prev.filter((doc) => doc.id !== docId));
    } catch (error) {
      setKnowledgeError(error?.message || "Не удалось удалить");
    }
  }

  function normalizeSuggestionPayload(payload) {
    const incoming = Array.isArray(payload?.suggestions) ? payload.suggestions : [];
    const normalized = incoming
      .map((item) => {
        if (typeof item === "string") {
          return { text: item, intent: "unknown", reason: "legacy" };
        }
        if (!item || typeof item !== "object") {
          return null;
        }
        const text = String(item.text || "").trim();
        if (!text) return null;
        return {
          text,
          intent: String(item.intent || payload?.meta?.intent || "unknown"),
          reason: String(item.reason || "model_generated"),
        };
      })
      .filter(Boolean);
    setSuggestions(normalized);
  }

  useEffect(() => {
    if (!authorized) return undefined;

    function isActivelyViewingDialog(dialogId) {
      if (dialogId == null) return false;
      if (selectedDialogIdRef.current !== dialogId) return false;
      if (typeof window !== "undefined" && window.matchMedia("(min-width: 768px)").matches) return true;
      return mobileChatOpenRef.current;
    }

    const ws = createWs((payload) => {
      if (payload.type === "new_message") {
        const fromMe = Boolean(payload.from_me);
        const dialogId = payload.dialog_id;
        const msgKind = payload.message_kind || "text";

        if (!fromMe) {
          const noSelection = selectedDialogIdRef.current === null;
          const willAutoOpen = Boolean(noSelection && payload.dialog);
          const viewing = isActivelyViewingDialog(dialogId);
          if (!willAutoOpen && !viewing) {
            setUnreadByDialogId((prev) => ({
              ...prev,
              [dialogId]: (prev[dialogId] || 0) + 1,
            }));
          }
        }

        if (payload.dialog) {
          setDialogs((prev) => {
            const withoutCurrent = prev.filter((item) => item.id !== payload.dialog.id);
            return [payload.dialog, ...withoutCurrent];
          });
          if (selectedDialogIdRef.current === null && payload.dialog) {
            setSelectedDialog(payload.dialog);
            setChatInboxTab(payload.dialog.dialog_type === "bot_pf" ? "bot" : "telegram");
          }
        } else {
          getDialogs().then(setDialogs).catch(console.error);
        }

        if (!fromMe && isActivelyViewingDialog(dialogId) && dialogId === selectedDialogIdRef.current) {
          setMessages((prev) => [
            ...prev,
            {
              id: Date.now(),
              dialog_id: dialogId,
              text: payload.text,
              from_me: false,
              message_kind: msgKind,
            },
          ]);
        }
      }
      if (payload.type === "ai_suggestion" && payload.dialog_id === selectedDialogIdRef.current) {
        normalizeSuggestionPayload(payload);
      }
    });
    return () => ws.close();
  }, [authorized]);

  useEffect(() => {
    if (!authorized || chatInboxTab !== "broadcast") return undefined;
    let cancelled = false;
    setBotPfStatsLoading(true);
    setBotPfStatsError("");
    getBotPfStats()
      .then((data) => {
        if (!cancelled) setBotPfStats(data);
      })
      .catch((error) => {
        if (!cancelled) setBotPfStatsError(error?.message || "Не удалось загрузить статистику");
      })
      .finally(() => {
        if (!cancelled) setBotPfStatsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [authorized, chatInboxTab]);

  function inferInboxTab(dialog) {
    return dialog?.dialog_type === "bot_pf" ? "bot" : "telegram";
  }

  function handleInboxTabChange(tab) {
    setChatInboxTab(tab);
    setSelectedDialog((cur) => {
      if (!cur) return null;
      if (tab === "broadcast") return null;
      return inferInboxTab(cur) !== tab ? null : cur;
    });
    setMobileChatOpen(false);
    setBroadcastResult(null);
  }

  async function handleRefreshBotStats() {
    setBotPfStatsLoading(true);
    setBotPfStatsError("");
    try {
      const data = await getBotPfStats();
      setBotPfStats(data);
    } catch (error) {
      setBotPfStatsError(error?.message || "Не удалось загрузить статистику");
    } finally {
      setBotPfStatsLoading(false);
    }
  }

  async function handleBroadcastSend() {
    const text = broadcastText.trim();
    if (!text || broadcastSending) return;
    setBroadcastSending(true);
    setBroadcastResult(null);
    try {
      const res = await postBotPfBroadcast(text);
      setBroadcastResult(res);
      try {
        const stats = await getBotPfStats();
        setBotPfStats(stats);
      } catch {
        /* ignore */
      }
    } catch (error) {
      setBroadcastResult({ error: error?.message || "Ошибка рассылки" });
    } finally {
      setBroadcastSending(false);
    }
  }

  async function handleSelect(dialog) {
    setChatInboxTab(inferInboxTab(dialog));
    setSelectedDialog(dialog);
    setFocusedMessageIds([]);
    setUnreadByDialogId((prev) => {
      const next = { ...prev };
      delete next[dialog.id];
      return next;
    });
    setSuggestions([]);
    setSuggestError("");
    setMobileChatOpen(true);
  }

  function buildStructuredContext() {
    return messages
      .slice(-12)
      .map((item) => ({
        role: item.from_me ? "assistant" : "client",
        text: String(item.text || ""),
        from_me: Boolean(item.from_me),
        ts: item.created_at || null,
      }))
      .filter((item) => item.text.trim());
  }

  function getLatestIncomingText(context) {
    for (let index = context.length - 1; index >= 0; index -= 1) {
      if (!context[index].from_me) {
        return context[index].text.trim();
      }
    }
    return "";
  }

  function toggleFocusMessage(messageId) {
    setFocusedMessageIds((prev) => {
      if (prev.includes(messageId)) return prev.filter((x) => x !== messageId);
      return [...prev, messageId];
    });
  }

  async function handleSuggest() {
    if (!selectedDialog) return;
    setSuggestLoading(true);
    setSuggestError("");
    try {
      const context = buildStructuredContext();
      const idSet = new Set(focusedMessageIds);
      const focusedTexts = messages
        .map((m, idx) => ({ m, idx }))
        .filter(({ m }) => !m.from_me && idSet.has(m.id) && String(m.text || "").trim())
        .sort((a, b) => a.idx - b.idx)
        .map(({ m }) => String(m.text).trim());
      let latestIncomingText = getLatestIncomingText(context);
      if (focusedTexts.length > 0) {
        latestIncomingText = focusedTexts[focusedTexts.length - 1];
      }
      const data = await getSuggestion({
        dialog_id: selectedDialog.id,
        settings: aiSettings,
        context,
        latest_incoming_text: latestIncomingText,
        focused_client_messages: focusedTexts.length > 0 ? focusedTexts : undefined,
        dialog_state:
          focusedTexts.length > 0
            ? "focused_selection"
            : latestIncomingText
              ? "client_waiting_response"
              : "no_client_message",
        excluded: suggestions.map((item) => item.text),
      });
      normalizeSuggestionPayload(data);
      const list = Array.isArray(data?.suggestions) ? data.suggestions : [];
      if (list.length === 0) {
        const meta = data?.meta || {};
        if (meta.strategy === "llm_error" && meta.llm_error) {
          setSuggestError(String(meta.llm_error));
        } else if (meta.strategy === "no_llm_client") {
          setSuggestError("Нет ключа Cerebras/OpenAI в config — подсказки недоступны.");
        } else {
          setSuggestError("Модель не вернула варианты. Нажмите «Обновить» ещё раз.");
        }
      }
    } catch (error) {
      setSuggestError(error?.message || "Не удалось обновить подсказки");
    } finally {
      setSuggestLoading(false);
    }
  }

  async function handleSend(text) {
    if (!selectedDialog) return;
    await sendMessage(selectedDialog.id, text);
    const rows = await getMessages(selectedDialog.id);
    setMessages(rows);
    setDialogs((prev) =>
      prev.map((item) => (item.id === selectedDialog.id ? { ...item, last_message: text } : item)),
    );
  }

  async function handleSendPhoto(file) {
    if (!selectedDialog) return;
    await sendPhotoMessage(selectedDialog.id, file, "");
    const rows = await getMessages(selectedDialog.id);
    setMessages(rows);
    setDialogs((prev) =>
      prev.map((item) => (item.id === selectedDialog.id ? { ...item, last_message: "Фото" } : item)),
    );
  }

  async function handleSaveAiSettings(nextSettings) {
    setSettingsSaving(true);
    try {
      const saved = await updateAiSettings(nextSettings);
      setAiSettings(saved);
    } finally {
      setSettingsSaving(false);
    }
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center p-4 text-[var(--muted)]">
        Подключаемся...
      </div>
    );
  }

  if (!authorized) {
    return (
      <LoginPage
        onSuccess={(value) => {
          const nextPhone = String(value || "").trim();
          if (nextPhone) {
            localStorage.setItem("telegram_phone", nextPhone);
            setPhone(nextPhone);
          }
          setAuthorized(true);
        }}
      />
    );
  }

  return (
    <div className="app-shell">
      <ChatList
        className={
          chatInboxTab === "broadcast" ? "flex" : mobileChatOpen ? "hidden md:flex" : "flex"
        }
        dialogs={dialogs}
        inboxTab={chatInboxTab}
        onInboxTabChange={handleInboxTabChange}
        activeDialogId={selectedDialog?.id}
        unreadByDialogId={unreadByDialogId}
        onSelect={handleSelect}
        botPfStats={botPfStats}
        botPfStatsError={botPfStatsError}
        botPfStatsLoading={botPfStatsLoading}
        onRefreshBotStats={handleRefreshBotStats}
        broadcastText={broadcastText}
        onBroadcastTextChange={setBroadcastText}
        broadcastSending={broadcastSending}
        broadcastResult={broadcastResult}
        onBroadcastSend={handleBroadcastSend}
        aiSettings={aiSettings}
        settingsOpen={settingsOpen}
        settingsSaving={settingsSaving}
        onToggleSettings={() => setSettingsOpen((prev) => !prev)}
        onAiSettingsChange={setAiSettings}
        onAiSettingsSave={handleSaveAiSettings}
        knowledgeDocs={knowledgeDocs}
        knowledgeLoading={knowledgeLoading}
        knowledgeSaving={knowledgeSaving}
        knowledgeTitle={knowledgeTitle}
        knowledgeBody={knowledgeBody}
        knowledgeError={knowledgeError}
        onKnowledgeTitleChange={setKnowledgeTitle}
        onKnowledgeBodyChange={setKnowledgeBody}
        onKnowledgeFile={handleKnowledgeFile}
        onAddKnowledge={handleAddKnowledge}
        onDeleteKnowledge={handleDeleteKnowledge}
      />
      {chatInboxTab === "broadcast" ? (
        <main
          className="hidden h-full flex-1 flex-col items-center justify-center md:flex"
          style={{ background: "var(--bg)" }}
        >
          <p className="max-w-sm px-6 text-center text-sm leading-relaxed text-[var(--muted)]">
            Статистика заходов и рассылка настраиваются в левой колонке. Откройте вкладки «Личка» или «Бот», чтобы
            переписываться.
          </p>
        </main>
      ) : (
        <ChatWindow
          className={mobileChatOpen ? "flex" : "hidden md:flex"}
          selectedDialog={dialogMap.get(selectedDialog?.id)}
          selectedDialogMeta={selectedDialogMeta}
          focusedMessageIds={focusedMessageIds}
          onToggleFocusMessage={toggleFocusMessage}
          onClearFocus={() => setFocusedMessageIds([])}
          messages={messages}
          suggestions={suggestions}
          suggestLoading={suggestLoading}
          suggestError={suggestError}
          onSuggest={handleSuggest}
          onSend={handleSend}
          onSendPhoto={handleSendPhoto}
          onBackToDialogs={() => setMobileChatOpen(false)}
        />
      )}
    </div>
  );
}
