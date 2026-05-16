export default function ChatList({
  className = "",
  dialogs,
  inboxTab = "telegram",
  onInboxTabChange,
  activeDialogId,
  unreadByDialogId = {},
  onSelect,
  botPfStats = null,
  botPfStatsError = "",
  botPfStatsLoading = false,
  onRefreshBotStats,
  broadcastText = "",
  onBroadcastTextChange,
  broadcastSending = false,
  broadcastResult = null,
  onBroadcastSend,
  aiSettings,
  settingsOpen,
  settingsSaving,
  onToggleSettings,
  onAiSettingsChange,
  onAiSettingsSave,
  knowledgeDocs,
  knowledgeLoading,
  knowledgeSaving,
  knowledgeTitle,
  knowledgeBody,
  knowledgeError,
  onKnowledgeTitleChange,
  onKnowledgeBodyChange,
  onKnowledgeFile,
  onAddKnowledge,
  onDeleteKnowledge,
}) {
  function updateField(field, value) {
    onAiSettingsChange({ ...aiSettings, [field]: value });
  }

  function handleSave(event) {
    event.preventDefault();
    onAiSettingsSave(aiSettings);
  }

  const telegramDialogs = dialogs.filter((d) => d.dialog_type !== "bot_pf");
  const botDialogs = dialogs.filter((d) => d.dialog_type === "bot_pf");
  const visibleDialogs = inboxTab === "bot" ? botDialogs : inboxTab === "telegram" ? telegramDialogs : [];

  const telegramUnread = telegramDialogs.reduce((n, d) => n + Number(unreadByDialogId[d.id] || 0), 0);
  const botUnread = botDialogs.reduce((n, d) => n + Number(unreadByDialogId[d.id] || 0), 0);

  function tabBtn(active, unread, label, tabKey) {
    return (
      <button
        type="button"
        key={tabKey}
        onClick={() => onInboxTabChange?.(tabKey)}
        className="relative flex-1 rounded-md px-2 py-2 text-center text-xs font-semibold transition-colors"
        style={{
          background: active ? "var(--surface-elevated)" : "transparent",
          color: active ? "var(--ink)" : "var(--muted)",
          boxShadow: active ? "0 0 0 1px var(--hairline)" : "none",
        }}
      >
        {label}
        {unread > 0 ? (
          <span
            className="absolute right-1 top-1 min-w-[16px] rounded-full px-1 text-[10px] font-bold leading-4"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            {unread > 99 ? "99+" : unread}
          </span>
        ) : null}
      </button>
    );
  }

  return (
    <aside
      className={`${className} h-full w-full flex-col md:w-72 lg:w-80`}
      style={{ borderRight: "1px solid var(--hairline)", background: "var(--panel)" }}
    >
      {/* Header */}
      <div style={{ borderBottom: "1px solid var(--hairline)" }}>
        <div className="flex items-center justify-between px-4 py-2">
          <span className="text-sm font-semibold tracking-tight text-[var(--ink)]">Переписки</span>
          <button
            onClick={onToggleSettings}
            className="btn-ghost h-8 w-8 rounded-lg"
            title="Настройки AI"
            aria-label="Настройки AI"
            style={{ color: settingsOpen ? "var(--accent)" : undefined }}
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" />
            </svg>
          </button>
        </div>
        <div className="px-3 pb-2">
          <div className="grid grid-cols-3 gap-1 rounded-lg p-1" style={{ background: "var(--bg)" }}>
            {tabBtn(inboxTab === "telegram", telegramUnread, "Личка", "telegram")}
            {tabBtn(inboxTab === "bot", botUnread, "Бот", "bot")}
            {tabBtn(inboxTab === "broadcast", 0, "Рассылка", "broadcast")}
          </div>
          <p className="mt-1.5 px-0.5 text-[11px] leading-snug text-[var(--muted)]">
            {inboxTab === "broadcast"
              ? "Метрики /start (UTC) и рассылка всем user_id из базы бота (plain text, до 4096 символов)."
              : inboxTab === "bot"
                ? "Клиенты, которые пишут через Telegram-бота (сайт / сервис)."
                : "Ваши диалоги из аккаунта Telegram (Telethon)."}
          </p>
        </div>
      </div>

      {/* Settings panel */}
      {settingsOpen ? (
        <div
          className="overflow-y-auto px-3 py-3"
          style={{ borderBottom: "1px solid var(--hairline)", background: "var(--bg)" }}
        >
          <form onSubmit={handleSave} className="space-y-2">
            <p className="mb-2 text-xs font-medium uppercase tracking-widest text-[var(--muted)]">AI · Настройки</p>
            <input
              value={aiSettings.tone}
              onChange={(e) => updateField("tone", e.target.value)}
              className="field-input"
              placeholder="Тон: как живой менеджер, без официоза…"
            />
            <textarea
              value={aiSettings.instruction}
              onChange={(e) => updateField("instruction", e.target.value)}
              className="field-input min-h-16"
              placeholder="Доп. инструкция для ответов"
            />
            <div className="flex items-center gap-2">
              <span className="text-xs text-[var(--muted)]">Вариантов</span>
              <select
                value={aiSettings.suggestions_count}
                onChange={(e) => updateField("suggestions_count", Number(e.target.value))}
                className="field-input w-16"
              >
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>{n}</option>
                ))}
              </select>
              <button disabled={settingsSaving} className="btn-primary ml-auto px-4 py-1.5 text-xs">
                {settingsSaving ? "…" : "Сохранить"}
              </button>
            </div>
          </form>

          {/* Knowledge base */}
          <div className="mt-4 space-y-2">
            <p className="text-xs font-medium uppercase tracking-widest text-[var(--muted)]">База знаний</p>
            <input
              value={knowledgeTitle}
              onChange={(e) => onKnowledgeTitleChange(e.target.value)}
              className="field-input"
              placeholder="Название: FAQ, цены…"
            />
            <textarea
              value={knowledgeBody}
              onChange={(e) => onKnowledgeBodyChange(e.target.value)}
              className="field-input min-h-20"
              placeholder="Вставь текст или экспорт переписок…"
            />
            <label className="flex items-center gap-2 text-xs text-[var(--muted)] cursor-pointer">
              <span>Файл .txt</span>
              <input
                type="file"
                accept=".txt,text/plain"
                className="text-xs"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) onKnowledgeFile(file);
                }}
              />
            </label>
            <button
              type="button"
              disabled={knowledgeSaving || !knowledgeBody.trim()}
              onClick={onAddKnowledge}
              className="btn-secondary w-full disabled:opacity-40"
            >
              {knowledgeSaving ? "Сохраняю…" : "Добавить документ"}
            </button>
            {knowledgeError ? <p className="text-xs" style={{ color: "#f87171" }}>{knowledgeError}</p> : null}

            <div className="max-h-36 space-y-1.5 overflow-y-auto">
              {knowledgeLoading ? <p className="text-xs text-[var(--muted)]">Загрузка…</p> : null}
              {!knowledgeLoading && knowledgeDocs.length === 0 ? (
                <p className="text-xs text-[var(--muted)]">Документов нет</p>
              ) : null}
              {knowledgeDocs.map((doc) => (
                <div
                  key={doc.id}
                  className="rounded-lg px-3 py-2"
                  style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-medium text-[var(--ink)]">{doc.title || `#${doc.id}`}</p>
                    <button
                      type="button"
                      className="shrink-0 text-xs text-[var(--muted)] hover:text-[#f87171]"
                      onClick={() => onDeleteKnowledge(doc.id)}
                    >
                      ✕
                    </button>
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--muted)] line-clamp-2">{doc.preview}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {inboxTab === "broadcast" ? (
        <div className="flex flex-1 flex-col overflow-y-auto px-3 py-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[var(--ink)]">Статистика бота</span>
            <button
              type="button"
              disabled={botPfStatsLoading}
              onClick={() => onRefreshBotStats?.()}
              className="btn-ghost rounded-lg px-2 py-1 text-[11px] font-medium"
            >
              {botPfStatsLoading ? "…" : "Обновить"}
            </button>
          </div>
          <p className="mt-1 text-[11px] leading-snug text-[var(--muted)]">
            Окна по UTC. «События /start» — сколько раз нажали /start; «Уникальные» — разные пользователи за период.
          </p>
          {botPfStatsError ? (
            <p className="mt-2 text-xs leading-snug" style={{ color: "#f87171" }}>
              {botPfStatsError}
            </p>
          ) : null}

          {botPfStats ? (
            <div className="mt-3 space-y-4">
              <div>
                <p className="text-[10px] font-medium uppercase tracking-wide text-[var(--muted)]">В базе под рассылку</p>
                <p className="mt-0.5 text-xl font-semibold tabular-nums text-[var(--ink)]">
                  {botPfStats.broadcast_recipients_total}
                </p>
              </div>
              <div>
                <p className="mb-1.5 text-[11px] font-medium text-[var(--muted)]">Сегодня</p>
                <div className="grid grid-cols-2 gap-2">
                  <div
                    className="rounded-lg px-2 py-2"
                    style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                  >
                    <p className="text-[10px] text-[var(--muted)]">События /start</p>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-[var(--ink)]">
                      {botPfStats.today?.starts_events ?? "—"}
                    </p>
                  </div>
                  <div
                    className="rounded-lg px-2 py-2"
                    style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                  >
                    <p className="text-[10px] text-[var(--muted)]">Уникальные</p>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-[var(--ink)]">
                      {botPfStats.today?.distinct_users ?? "—"}
                    </p>
                  </div>
                </div>
              </div>
              <div>
                <p className="mb-1.5 text-[11px] font-medium text-[var(--muted)]">7 дней</p>
                <div className="grid grid-cols-2 gap-2">
                  <div
                    className="rounded-lg px-2 py-2"
                    style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                  >
                    <p className="text-[10px] text-[var(--muted)]">События /start</p>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-[var(--ink)]">
                      {botPfStats.last_7_days?.starts_events ?? "—"}
                    </p>
                  </div>
                  <div
                    className="rounded-lg px-2 py-2"
                    style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                  >
                    <p className="text-[10px] text-[var(--muted)]">Уникальные</p>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-[var(--ink)]">
                      {botPfStats.last_7_days?.distinct_users ?? "—"}
                    </p>
                  </div>
                </div>
              </div>
              <div>
                <p className="mb-1.5 text-[11px] font-medium text-[var(--muted)]">30 дней</p>
                <div className="grid grid-cols-2 gap-2">
                  <div
                    className="rounded-lg px-2 py-2"
                    style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                  >
                    <p className="text-[10px] text-[var(--muted)]">События /start</p>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-[var(--ink)]">
                      {botPfStats.last_30_days?.starts_events ?? "—"}
                    </p>
                  </div>
                  <div
                    className="rounded-lg px-2 py-2"
                    style={{ border: "1px solid var(--hairline)", background: "var(--surface)" }}
                  >
                    <p className="text-[10px] text-[var(--muted)]">Уникальные</p>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-[var(--ink)]">
                      {botPfStats.last_30_days?.distinct_users ?? "—"}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          ) : !botPfStatsError ? (
            <p className="mt-4 text-xs text-[var(--muted)]">{botPfStatsLoading ? "Загрузка…" : "Нет данных"}</p>
          ) : null}

          <div className="mt-6 border-t border-[var(--hairline)] pt-4">
            <p className="text-xs font-semibold text-[var(--ink)]">Текст рассылки</p>
            <textarea
              value={broadcastText}
              onChange={(e) => onBroadcastTextChange?.(e.target.value)}
              className="field-input mt-2 min-h-24 text-sm"
              placeholder="Сообщение уйдёт всем из базы бота (обычный текст)…"
              maxLength={4096}
            />
            <button
              type="button"
              disabled={broadcastSending || !String(broadcastText || "").trim()}
              onClick={() => onBroadcastSend?.()}
              className="btn-primary mt-2 w-full py-2 text-xs font-semibold disabled:opacity-40"
            >
              {broadcastSending ? "Отправка…" : "Разослать"}
            </button>
            {broadcastResult?.error ? (
              <p className="mt-2 text-xs leading-snug" style={{ color: "#f87171" }}>
                {broadcastResult.error}
              </p>
            ) : null}
            {broadcastResult && !broadcastResult.error ? (
              <p className="mt-2 text-xs leading-snug text-[var(--muted)]">
                Отправлено: <span className="font-semibold text-[var(--ink)]">{broadcastResult.sent}</span>, ошибок:{" "}
                <span className="font-semibold text-[var(--ink)]">{broadcastResult.failed}</span>, всего в базе:{" "}
                {broadcastResult.total}
                {broadcastResult.note ? `. ${broadcastResult.note}` : ""}
              </p>
            ) : null}
          </div>
        </div>
      ) : (
        <div className="chat-list-scroll flex-1 overflow-y-auto py-1">
          {visibleDialogs.length === 0 ? (
            <p className="px-4 py-6 text-center text-xs leading-relaxed text-[var(--muted)]">
              {inboxTab === "bot"
                ? "Пока никто не писал боту или не задан BOT_PF_DB_PATH на сервере панели."
                : "Нет диалогов в личке. После входа Telethon список подтянется синхронизацией."}
            </p>
          ) : null}
          {visibleDialogs.map((dialog) => {
            const unread = Number(unreadByDialogId[dialog.id] || 0);
            const isActive = activeDialogId === dialog.id;
            return (
              <button
                key={dialog.id}
                onClick={() => onSelect(dialog)}
                className="w-full px-3 py-2.5 text-left transition-colors"
                style={{
                  background: isActive ? "var(--surface-elevated)" : "transparent",
                  borderRadius: 10,
                  margin: "1px 6px",
                  width: "calc(100% - 12px)",
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p
                      className="truncate text-sm leading-tight"
                      style={{ color: isActive ? "var(--ink)" : "var(--body)", fontWeight: isActive ? 600 : 400 }}
                    >
                      {dialog.name}
                    </p>
                    <p className="mt-0.5 truncate text-xs text-[var(--muted)]">{dialog.last_message || "—"}</p>
                  </div>
                  {unread > 0 ? <span className="unread-badge shrink-0">{unread > 99 ? "99+" : unread}</span> : null}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </aside>
  );
}
