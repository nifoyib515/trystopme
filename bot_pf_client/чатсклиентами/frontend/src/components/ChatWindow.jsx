import { useEffect, useRef, useState } from "react";

export default function ChatWindow({
  className = "",
  selectedDialog,
  selectedDialogMeta,
  focusedMessageIds = [],
  onToggleFocusMessage,
  onClearFocus,
  messages,
  suggestions,
  suggestLoading,
  suggestError,
  onSuggest,
  onSend,
  onSendPhoto = async () => {},
  onBackToDialogs,
}) {
  const [draft, setDraft] = useState("");
  const [suggestionsCollapsed, setSuggestionsCollapsed] = useState(true);
  const draftRef = useRef(null);

  function autoResizeDraft() {
    const node = draftRef.current;
    if (!node) return;
    node.style.height = "0px";
    node.style.height = `${Math.min(node.scrollHeight, 180)}px`;
  }

  useEffect(() => { autoResizeDraft(); }, [draft]);

  useEffect(() => {
    if (!selectedDialog) return;
    setSuggestionsCollapsed(window.innerWidth < 768);
  }, [selectedDialog]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!draft.trim()) return;
    await onSend(draft);
    setDraft("");
  }

  function handleDraftKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!draft.trim()) return;
      void handleSubmit(event);
    }
  }

  async function handlePhotoPick(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !String(file.type || "").startsWith("image/")) return;
    try { await onSendPhoto(file); } catch { /* ignore */ }
  }

  if (!selectedDialog) {
    return (
      <main className={`${className} h-full flex-1 items-center justify-center`}>
        <p className="text-sm text-[var(--muted)]">Выберите чат</p>
      </main>
    );
  }

  const subtitle = selectedDialog?.dialog_type === "bot_pf"
    ? "через Telegram-бота"
    : selectedDialogMeta?.is_online
      ? "онлайн"
      : selectedDialogMeta?.last_seen || "";

  return (
    <main className={`${className} h-full flex-1 flex-col`} style={{ background: "var(--bg)" }}>

      {/* Header */}
      <div
        className="flex items-center gap-3 px-4 py-3"
        style={{ borderBottom: "1px solid var(--hairline)", background: "var(--panel)" }}
      >
        <button
          type="button"
          onClick={onBackToDialogs}
          className="btn-ghost h-8 w-8 md:hidden"
          aria-label="Назад"
        >
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M15 18l-6-6 6-6" />
          </svg>
        </button>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-[var(--ink)]">{selectedDialog.name}</p>
          {subtitle ? <p className="text-xs text-[var(--muted)]">{subtitle}</p> : null}
        </div>
      </div>

      {/* Messages */}
      <div className="chat-window-scroll flex-1 space-y-1.5 overflow-y-auto px-4 py-3">
        {messages.map((message) => {
          const isPhoto = message.message_kind === "photo" || message.preview_url;
          const isMine = message.from_me;
          const focused = !isMine && focusedMessageIds.includes(message.id);
          return (
            <div
              key={message.id}
              role={isMine ? undefined : "button"}
              tabIndex={isMine ? undefined : 0}
              onClick={() => { if (!isMine) onToggleFocusMessage?.(message.id); }}
              onKeyDown={(e) => {
                if (isMine) return;
                if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onToggleFocusMessage?.(message.id); }
              }}
              className={`max-w-[78%] px-3 py-2 text-sm leading-relaxed md:max-w-lg ${
                isMine ? "ml-auto" : "msg-selectable"
              } ${focused ? "msg-selected" : ""}`}
              style={{
                background: isMine ? "var(--accent-soft)" : "var(--surface)",
                borderRadius: isMine ? "16px 16px 4px 16px" : "16px 16px 16px 4px",
                border: isMine ? "none" : undefined,
                color: "var(--ink)",
              }}
            >
              {isPhoto ? (
                <div className="space-y-1.5">
                  {message.preview_url ? (
                    <img src={message.preview_url} alt="" className="max-h-48 rounded-lg object-contain" />
                  ) : (
                    <div className="photo-placeholder">
                      <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2">
                        <rect x="3" y="5" width="18" height="14" rx="2" />
                        <circle cx="8.5" cy="10.5" r="1.5" />
                        <path d="M21 15l-5-5L5 21" />
                      </svg>
                      <span>Фото</span>
                    </div>
                  )}
                  {message.text && message.text !== "Фото" ? (
                    <p className="whitespace-pre-wrap text-sm">{message.text}</p>
                  ) : null}
                </div>
              ) : (
                <p className="whitespace-pre-wrap">{message.text}</p>
              )}
            </div>
          );
        })}
      </div>

      {/* Bottom panel */}
      <div
        className="px-3 pb-3 pt-2"
        style={{ borderTop: "1px solid var(--hairline)", background: "var(--panel)" }}
      >
        {/* AI suggestions */}
        <div className="mb-2">
          <div className="flex items-center gap-2 py-1">
            <button
              type="button"
              onClick={() => setSuggestionsCollapsed((p) => !p)}
              className="flex-1 text-left text-xs text-[var(--muted)] hover:text-[var(--ink)] transition-colors"
            >
              AI подсказки
              {focusedMessageIds.length > 0 ? (
                <span className="ml-1.5 rounded px-1 py-0.5 text-[10px] font-medium" style={{ background: "var(--accent-soft)", color: "var(--accent)" }}>
                  {focusedMessageIds.length} выделено
                </span>
              ) : null}
            </button>
            {focusedMessageIds.length > 0 ? (
              <button
                type="button"
                onClick={() => onClearFocus?.()}
                className="text-xs text-[var(--muted)] hover:text-[var(--ink)]"
              >
                сброс
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => setSuggestionsCollapsed((p) => !p)}
              className="btn-ghost h-6 w-6 rounded"
            >
              <svg
                viewBox="0 0 24 24"
                className={`h-3.5 w-3.5 transition-transform ${suggestionsCollapsed ? "" : "rotate-180"}`}
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                strokeLinecap="round"
              >
                <path d="M6 9l6 6 6-6" />
              </svg>
            </button>
          </div>

          {!suggestionsCollapsed ? (
            <div className="space-y-1.5 pb-1">
              {suggestions.length === 0 ? (
                <p className="text-xs text-[var(--muted)]">
                  {focusedMessageIds.length > 0
                    ? "Нажмите «Обновить» — получите ответы на выделенные сообщения"
                    : "Нажмите на сообщения клиента чтобы выделить, потом обновите"}
                </p>
              ) : (
                suggestions.map((item, i) => (
                  <button
                    key={`${i}-${item.text.slice(0, 20)}`}
                    type="button"
                    onClick={() => setDraft(item.text)}
                    className="block w-full rounded-xl px-3 py-2 text-left text-sm transition-colors"
                    style={{
                      border: "1px solid var(--hairline)",
                      background: "var(--surface)",
                      color: "var(--ink)",
                    }}
                    onMouseEnter={(e) => { e.currentTarget.style.borderColor = "var(--accent)"; }}
                    onMouseLeave={(e) => { e.currentTarget.style.borderColor = "var(--hairline)"; }}
                  >
                    <span className="mr-1.5 text-[var(--muted)]">{i + 1}.</span>
                    {item.text}
                  </button>
                ))
              )}
              <div className="flex items-center gap-2 pt-0.5">
                <button
                  onClick={onSuggest}
                  disabled={suggestLoading}
                  className="btn-secondary disabled:opacity-40"
                >
                  {suggestLoading ? "…" : "Обновить"}
                </button>
                {suggestError ? <p className="text-xs" style={{ color: "#fbbf24" }}>{suggestError}</p> : null}
              </div>
            </div>
          ) : null}
        </div>

        {/* Composer */}
        <form onSubmit={handleSubmit} className="flex items-end gap-2">
          {selectedDialog?.dialog_type === "bot_pf" ? null : (
            <label
              className="btn-ghost h-9 w-9 shrink-0 cursor-pointer rounded-full"
              title="Отправить фото"
            >
              <input type="file" accept="image/*" className="hidden" onChange={handlePhotoPick} />
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="5" width="18" height="14" rx="2" />
                <circle cx="8.5" cy="10.5" r="1.5" />
                <path d="M21 15l-5-5L5 21" />
              </svg>
            </label>
          )}
          <div className="composer-shell flex-1">
            <textarea
              ref={draftRef}
              rows={1}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onInput={autoResizeDraft}
              onKeyDown={handleDraftKeyDown}
              placeholder="Сообщение"
              className="composer-input"
            />
          </div>
          <button
            type="submit"
            className="btn-primary flex h-9 w-9 shrink-0 items-center justify-center rounded-full p-0"
            aria-label="Отправить"
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M22 2L11 13" />
              <path d="M22 2L15 22L11 13L2 9L22 2Z" />
            </svg>
          </button>
        </form>
      </div>
    </main>
  );
}
