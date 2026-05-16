import asyncio

from ai import AIService
from config import load_config


SCENARIOS = [
    {
        "name": "confirm_time",
        "context_turns": [
            {"role": "client", "text": "Пойдешь гулять?", "from_me": False},
            {"role": "assistant", "text": "Да, с радостью. Во сколько удобно?", "from_me": True},
            {"role": "client", "text": "Го в 5", "from_me": False},
        ],
        "latest_client_message": "Го в 5",
        "dialog_state": "client_waiting_response",
    },
    {
        "name": "reschedule",
        "context_turns": [
            {"role": "client", "text": "Давай созвон в 16:00", "from_me": False},
            {"role": "assistant", "text": "Подходит, фиксируем 16:00.", "from_me": True},
            {"role": "client", "text": "Можно перенести на завтра?", "from_me": False},
        ],
        "latest_client_message": "Можно перенести на завтра?",
        "dialog_state": "client_waiting_response",
    },
]


async def run() -> None:
    service = AIService(load_config())
    for scenario in SCENARIOS:
        suggestions, meta = await service.get_suggestions(
            context_turns=scenario["context_turns"],
            settings={"tone": "дружелюбный, уверенный", "suggestions_count": 3},
            latest_client_message=scenario["latest_client_message"],
            dialog_state=scenario["dialog_state"],
        )
        print(f"== {scenario['name']} ==")
        print("meta:", meta)
        for index, suggestion in enumerate(suggestions, start=1):
            print(f"{index}. [{suggestion.get('intent')}] {suggestion.get('text')}")
        print()


if __name__ == "__main__":
    asyncio.run(run())
