import asyncio
import json
import re
import unicodedata
from typing import Any, Sequence

from openai import APIStatusError, AsyncOpenAI, RateLimitError

from config import AppConfig
from intent_hints import pricing_query_hint


class AIService:
    def __init__(self, config: AppConfig) -> None:
        self.provider = "none"
        self.model = "gpt-4o-mini"
        self.client: AsyncOpenAI | None = None

        if config.mistral_api_key:
            self.provider = "mistral"
            self.model = config.mistral_model or "mistral-small-latest"
            self.client = AsyncOpenAI(
                api_key=config.mistral_api_key,
                base_url="https://api.mistral.ai/v1",
            )
        elif config.cerebras_api_key:
            self.provider = "cerebras"
            self.model = config.cerebras_model or "qwen-3-235b-a22b-instruct-2507"
            self.client = AsyncOpenAI(
                api_key=config.cerebras_api_key,
                base_url="https://api.cerebras.ai/v1",
            )
        elif config.openai_api_key:
            self.provider = "openai"
            self.model = "gpt-4o-mini"
            self.client = AsyncOpenAI(api_key=config.openai_api_key)

    async def _chat_completion_with_retry(self, **kwargs: Any) -> Any:
        """Повтор запроса при перегрузке очереди (429) или временной недоступности (503)."""
        if not self.client:
            raise RuntimeError("LLM client is not configured")
        delays = (0.0, 0.8, 2.0, 4.0, 7.0)
        last_exc: BaseException | None = None
        for delay in delays:
            if delay > 0:
                await asyncio.sleep(delay)
            try:
                return await self.client.chat.completions.create(**kwargs)
            except RateLimitError as exc:
                last_exc = exc
            except APIStatusError as exc:
                if exc.status_code in (429, 503):
                    last_exc = exc
                else:
                    raise
        assert last_exc is not None
        raise last_exc

    def _norm_text(self, text: str) -> str:
        raw = unicodedata.normalize("NFKC", text or "")
        return re.sub(r"\s+", " ", raw).strip().lower()

    def _pricing_hit(self, text: str) -> bool:
        return pricing_query_hint(self._norm_text(text))

    def _banned_generic_templates(self) -> tuple[str, ...]:
        return (
            "предложу самый простой вариант",
            "краткий план из 2 шагов",
            "что делаем первым, а что можно отложить",
            "давайте без воды",
            "если коротко по вашему вопросу",
            "хороший вопрос",
            "понял вас. могу ответить по-простому",
        )

    def _is_template_fluff(self, text: str) -> bool:
        lowered = text.lower()
        return any(b in lowered for b in self._banned_generic_templates())

    def _label_for_prompt(self, latest_client_message: str, focus: list[str]) -> str:
        if focus and any(self._pricing_hit(x) for x in focus):
            return "pricing"
        if self._pricing_hit(latest_client_message):
            return "pricing"
        return "dialog"

    def _dialogue_window(self, context_turns: Sequence[dict[str, Any]]) -> str:
        lines: list[str] = []
        for turn in context_turns[-12:]:
            text = str(turn.get("text") or "").strip()
            if not text:
                continue
            role = "Вы" if bool(turn.get("from_me")) else "Клиент"
            lines.append(f"{role}: {text}")
        return "\n".join(lines)

    def _extract_json(self, content: str) -> list[dict[str, Any]]:
        text = (content or "").strip()
        if not text:
            return []
        candidates = [text]
        start = text.find("[")
        end = text.rfind("]")
        if start != -1 and end > start:
            candidates.append(text[start : end + 1])
        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, list):
                    return [item for item in parsed if isinstance(item, dict)]
            except json.JSONDecodeError:
                continue
        return []

    def _score_suggestion(self, text: str, latest_client_message: str, intent: str) -> int:
        score = 0
        lowered = text.lower()
        if len(text) <= 200:
            score += 1
        if "уточню детали и вернусь" in lowered:
            score -= 3
        if intent == "pricing" and self._is_template_fluff(text):
            score -= 8
        if intent == "pricing" and any(token in lowered for token in ("₽", "руб", "цена", "стоит", "клик", "бюджет")):
            score += 2
        if latest_client_message:
            tokens = [token for token in re.findall(r"[a-zA-Zа-яА-Я0-9]+", latest_client_message.lower()) if len(token) > 3]
            overlap = sum(1 for token in tokens if token in lowered)
            score += min(2, overlap)
        score -= self._human_voice_penalty(text)
        return score

    def _human_voice_penalty(self, text: str) -> int:
        """Штраф за «роботический» вид: буллеты, списки, перегруз тире — ниже при ранжировании."""
        if not (text or "").strip():
            return 0
        penalty = 0
        # Строки, как у маркированных списков (- пункт / • пункт / * пункт)
        if re.search(r"(?:^|\n)[ \t]*[-•*·−‐‑]\s+\S", text):
            penalty += 5
        # Нумерованные списки «1. ...» на новой строке
        if re.search(r"(?:^|\n)[ \t]*\d{1,2}[.)]\s+\S", text):
            penalty += 5
        # Частые длинные тире (типичный ИИ-приём в русском)
        em_count = text.count("—") + text.count("–")
        if em_count >= 3:
            penalty += min(4, em_count)
        # Клише «официального отдела»
        official = ("уважаемый", "направляем вам", "информируем вас", "остаёмся на связи")
        low = text.lower()
        if any(p in low for p in official):
            penalty += 2
        return penalty

    def _normalize_suggestions(
        self,
        raw_content: str,
        count: int,
        latest_client_message: str,
        intent: str,
        excluded: Sequence[str] | None = None,
        pricing_context: bool = False,
    ) -> list[dict[str, Any]]:
        parsed_items = self._extract_json(raw_content)
        candidates: list[dict[str, Any]] = []
        for item in parsed_items:
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            candidates.append(
                {
                    "text": text,
                    "intent": str(item.get("intent") or intent).strip() or intent,
                    "reason": str(item.get("reason") or "model_generated").strip() or "model_generated",
                }
            )

        excluded_set = {str(item).strip().lower() for item in (excluded or []) if str(item).strip()}
        unique: list[dict[str, Any]] = []
        seen: set[str] = set()
        for candidate in candidates:
            key = candidate["text"].lower()
            if key in seen or key in excluded_set:
                continue
            seen.add(key)
            candidate["score"] = self._score_suggestion(candidate["text"], latest_client_message, intent)
            unique.append(candidate)

        if pricing_context:
            unique = [item for item in unique if not self._is_template_fluff(item["text"])]
            for item in unique:
                item["intent"] = "pricing"

        if not unique:
            return []

        unique.sort(key=lambda item: int(item.get("score", 0)), reverse=True)
        return unique[:count]

    async def get_suggestions(
        self,
        context_turns: Sequence[dict[str, Any]],
        settings: dict[str, Any] | None = None,
        excluded: Sequence[str] | None = None,
        latest_client_message: str = "",
        dialog_state: str = "",
        feedback: dict[str, Sequence[str]] | None = None,
        business_knowledge: str = "",
        focus_client_messages: Sequence[str] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        settings = settings or {}
        tone = str(settings.get("tone") or "вежливый, деловой").strip()
        instruction = str(settings.get("instruction") or "").strip()
        try:
            requested_count = int(settings.get("suggestions_count", 3))
        except (TypeError, ValueError):
            requested_count = 3
        count = max(1, min(5, requested_count))

        focus: list[str] = []
        if focus_client_messages:
            seen: set[str] = set()
            for line in focus_client_messages:
                s = str(line or "").strip()
                if not s or s.lower() in seen:
                    continue
                seen.add(s.lower())
                focus.append(s)
                if len(focus) >= 12:
                    break

        context_size = len([turn for turn in context_turns if str(turn.get("text") or "").strip()])

        if not latest_client_message:
            for turn in reversed(context_turns):
                if not bool(turn.get("from_me")) and str(turn.get("text") or "").strip():
                    latest_client_message = str(turn.get("text") or "").strip()
                    break

        if focus:
            latest_client_message = focus[-1]

        inferred_intent = self._label_for_prompt(latest_client_message, focus)
        pricing_context = (
            any(self._pricing_hit(x) for x in focus) if focus else self._pricing_hit(latest_client_message)
        )
        if pricing_context:
            inferred_intent = "pricing"

        base_meta: dict[str, Any] = {
            "intent": inferred_intent,
            "context_size": context_size,
            "provider": self.provider,
            "focus_size": len(focus),
            "pricing_context": pricing_context,
        }

        if not self.client:
            return [], {
                **base_meta,
                "strategy": "no_llm_client",
                "used_fallback": False,
            }

        prompt_context = self._dialogue_window(context_turns)
        if not prompt_context:
            prompt_context = "Клиент пока не написал текст."
        try:
            instruction_block = f"\nДополнительные инструкции: {instruction}" if instruction else ""
            excluded_block = ""
            if excluded:
                unique_excluded = [str(item).strip() for item in excluded if str(item).strip()]
                if unique_excluded:
                    excluded_block = "\nНе повторяй следующие варианты:\n" + "\n".join(unique_excluded[:5])
            feedback_block = ""
            if feedback:
                accepted = [str(item).strip() for item in feedback.get("accepted", []) if str(item).strip()]
                rejected = [str(item).strip() for item in feedback.get("rejected", []) if str(item).strip()]
                parts: list[str] = []
                if accepted:
                    parts.append("Нравится пользователю:\n" + "\n".join(accepted[:3]))
                if rejected:
                    parts.append("Не использовать стиль:\n" + "\n".join(rejected[:3]))
                if parts:
                    feedback_block = "\n" + "\n".join(parts)

            knowledge_section = ""
            if str(business_knowledge or "").strip():
                knowledge_section = (
                    "\n\nСправочник по бизнесу (опирайся на факты только из этого блока; "
                    "если вопрос не про бизнес — не навязывай продажи):\n"
                    f"{business_knowledge.strip()}\n"
                )
            focus_block = ""
            if focus:
                joined = "\n".join(focus)
                focus_block = (
                    "\n\nОператор выделил входящие сообщения клиента — ответь именно на них "
                    "(приоритетнее последней строке переписки, если расходится).\n"
                    "Выделенные реплики клиента (каждая с новой строки):\n"
                    f"{joined}\n"
                )
            pricing_note = ""
            if pricing_context:
                if str(business_knowledge or "").strip():
                    pricing_note = (
                        "\nВопрос про деньги: используй конкретные цифры из справочника, если они там есть. "
                        "Если точных сумм нет — дай рабочий ориентир (диапазон/от чего зависит) и попроси минимум данных для точного расчёта.\n"
                    )
                else:
                    pricing_note = (
                        "\nВопрос про деньги: дай понятный ориентир по стоимости (диапазон или от чего зависит цена) и один чёткий следующий шаг.\n"
                    )
            pricing_guard = ""
            if pricing_context:
                pricing_guard = (
                    "\nЗапрещено для ценового запроса: «хороший вопрос», «давайте без воды», «краткий план из 2 шагов», "
                    "«предложу самый простой вариант», «что делаем первым, а что отложить» — если рядом нет конкретных сумм или условий.\n"
                )
            if focus:
                user_message = (
                    "Помоги ответить клиенту одной живой репликой за раз.\n"
                    f"Переписка:\n{prompt_context}\n\nСначала учти выделенные сообщения клиента (каждое с новой строки):\n"
                    + "\n".join(focus)
                    + f"\n\nКлючевая реплика (последняя в выделении): {latest_client_message or 'нет'}"
                )
            else:
                user_message = (
                    "Помоги ответить клиенту одной живой репликой за раз.\n"
                    f"Переписка:\n{prompt_context}\n\nПоследнее сообщение клиента: {latest_client_message or 'нет'}"
                )
            temperature = 0.65 if excluded else 0.46
            max_out_tokens = min(900, 220 + count * 160)
            completion = await self._chat_completion_with_retry(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Ты задаёшь тон переписки так же, как опытный менеджер пишет в Telegram знакомому клиенту: спокойно, профессионально, но живым языком, без следов генератора.\n"
                            f"Нужно ровно {count} разных вариантов — каждый отдельной связной репликой для отправки как есть.\n"
                            f"Базовый тон (можешь смягчать формулировки под контекст): {tone}.\n"
                            f"Тип запроса (подсказка для содержания, не для канцелярита): {inferred_intent}.\n"
                            f"Состояние диалога: {dialog_state or 'unknown'}."
                            f"{focus_block}{instruction_block}{excluded_block}{feedback_block}{knowledge_section}{pricing_note}{pricing_guard}\n"
                            "Стиль текста для клиента (обязательно):\n"
                            "Обычное сообщение в мессенджере: короткие предложения, естественные связки, без официоза («уважаемый клиент», «направляем информацию» и т.п.).\n"
                            "Запрещено имитировать списки: не начинай строки с дефиса, звёздочки или точки с пробелом в виде «- пункт», «• …», «1. …»; не делай столбиком несколько коротких строк как маркированный список.\n"
                            "Если нужно два-три тезиса — вплети их в связный текст через запятые, «и», «ещё» или разбей на одну-две фразы, но без маркировки.\n"
                            "Не злоупотребляй длинным тире «—»; там где уместно, делай как в живой речи: запятая, точка или «то есть», без цепочек из тире.\n"
                            "Избегай пустых фраз вроде «уточню детали и вернусь», если клиент задал конкретный вопрос.\n"
                            + (
                                "Для вопроса про цену: в каждом варианте либо конкретные суммы/диапазон, либо честно «точно скажу после …» с 1–2 входными данными — "
                                "в одном-двух предложениях без списков.\n"
                                if pricing_context
                                else ""
                            )
                            + "В каждом варианте поле text — до ~380 символов, без длинных вступлений и без markdown.\n"
                            "Ответ строго JSON-массивом объектов формата: "
                            "[{\"text\":\"...\",\"intent\":\"...\",\"reason\":\"...\"}] без markdown."
                        ),
                    },
                    {
                        "role": "user",
                        "content": user_message,
                    },
                ],
                temperature=temperature,
                max_tokens=max_out_tokens,
            )
            content = completion.choices[0].message.content or ""
            suggestions = self._normalize_suggestions(
                content,
                count,
                latest_client_message=latest_client_message,
                intent=inferred_intent,
                excluded=excluded,
                pricing_context=pricing_context,
            )
            return suggestions, {
                **base_meta,
                "intent": suggestions[0]["intent"] if suggestions else inferred_intent,
                "strategy": "llm_json",
                "used_fallback": False,
            }
        except Exception as exc:
            return [], {
                **base_meta,
                "strategy": "llm_error",
                "used_fallback": False,
                "llm_error": str(exc)[:240],
            }

    async def get_suggestion(self, context: Sequence[str]) -> str:
        context_turns = [
            {"role": "client", "text": text, "from_me": False}
            for text in context
            if str(text or "").strip()
        ]
        suggestions, _ = await self.get_suggestions(
            context_turns=context_turns,
            settings={"suggestions_count": 1},
        )
        return suggestions[0]["text"] if suggestions else ""
