"""Send a short, fixed result to the configured Station without blocking voice actions."""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from itertools import cycle
from time import monotonic

LOGGER = logging.getLogger(__name__)
FEEDBACK_SECONDS = 5

PHRASES = {
    "tv.screen-on.screen-confirmed": ("Телевизор включён.", "Экран включён."),
    "tv.screen-off.screen-confirmed": ("Экран погашен.", "Экран выключен."),
    "tv.youtube.app-open": ("Приложение открыто.", "Готово, Ютуб открыт."),
    "tv.offline": ("Телевизор не отвечает.", "Телевизор недоступен."),
    "tv.app-unavailable": ("Приложение недоступно.",),
    "tv.busy": ("Телевизор занят.",),
    "tv.unconfirmed": ("Не удалось подтвердить результат.",),
    "music.working": ("Сохраняю.",),
    "music.no_track": ("Сейчас музыка не играет.",),
}


def music_result_phrase(destinations: tuple[str, ...], results: dict[str, str], status: str) -> str | None:
    """Fixed provider-aware wording, never song names or arbitrary event text."""
    if not destinations or any(name not in {"yandex", "youtube"} for name in destinations):
        return None
    if status == "choose_source":
        return "Уточни в панели, какой трек сохранить."
    phrases = []
    for name in destinations:
        service = "Яндексе" if name == "yandex" else "YouTube"
        owner = "Яндекса" if name == "yandex" else "YouTube"
        result = results.get(name, "unconfirmed")
        if result in {"liked", "in_music", "youtube_like"}:
            phrase = f"в {service} поставила лайк"
        elif result in {"already_liked", "already_in_music"}:
            phrase = f"в {service} уже стоит лайк"
        elif result == "no_match":
            phrase = f"в {service} не нашла"
        elif result == "choose_version":
            phrase = f"для {owner} нужно выбрать версию в панели"
        elif result in {"auth_required", "not_configured"}:
            phrase = f"аккаунт {owner} нужно подключить в панели"
        elif result == "blocked":
            phrase = f"лайк в {service} сейчас запрещён настройками доступа"
        elif result == "unavailable":
            phrase = "Яндекс Музыка сейчас недоступна" if name == "yandex" else "YouTube сейчас недоступен"
        else:
            phrase = f"лайк в {service} подтвердить не удалось"
        phrases.append(phrase)
    phrase = ", а ".join(phrases)
    return phrase[0].upper() + phrase[1:] + "."


class AliceVoiceFeedback:
    def __init__(self, speak: Callable[[str, str], Awaitable[None]], *,
                 local_music_entity: str = "",
                 speak_local: Callable[[str, Callable[[], bool]], Awaitable[bool]] | None = None,
                 clock: Callable[[], float] = monotonic) -> None:
        self.speak, self.speak_local, self.local_music_entity = speak, speak_local, local_music_entity
        self.clock = clock
        self.variants = {cue: cycle(phrases) for cue, phrases in PHRASES.items()}
        self.task: asyncio.Task | None = None
        self.closed = False
        self.completed: OrderedDict[str, None] = OrderedDict()

    def announce_music_result(self, entity: str, operation_id: str, destinations: tuple[str, ...],
                              results: dict[str, str], status: str, allowed: Callable[[], bool]) -> None:
        """One completion for a voice operation, through the existing Glagol sender.

        The coordinator supplies a gate tied to the original voice event,
        source/connection and current permissions. This is a separate completion
        contract, not an old event replayed with a replacement timestamp.
        """
        if (self.closed or operation_id in self.completed or not allowed()
                or self.task is not None and not self.task.done()):
            return
        phrase = music_result_phrase(destinations, results, status)
        if phrase is None or entity != self.local_music_entity or self.speak_local is None:
            return
        self.completed[operation_id] = None
        if len(self.completed) > 256:
            self.completed.popitem(last=False)
        deadline = self.clock() + FEEDBACK_SECONDS

        def may_send() -> bool:
            return not self.closed and self.clock() < deadline and allowed()

        self.task = asyncio.create_task(self._announce(entity, "music.result", phrase, may_send),
                                        name="alice-music-result")

    def announce(self, entity: str, cue: str, allowed: Callable[[], bool]) -> None:
        phrases = self.variants.get(cue)
        if self.closed or phrases is None or (self.task is not None and not self.task.done()):
            return
        deadline = self.clock() + FEEDBACK_SECONDS

        def may_send() -> bool:
            return not self.closed and self.clock() < deadline and allowed()

        self.task = asyncio.create_task(self._announce(entity, cue, next(phrases), may_send),
                                        name="alice-voice-feedback")

    async def _announce(self, entity: str, cue: str, phrase: str, may_send: Callable[[], bool]) -> None:
        if not may_send():
            return
        is_music = cue.startswith("music.")
        local = self.speak_local if is_music and entity == self.local_music_entity else None
        if is_music and local is None:
            return
        try:
            async with asyncio.timeout(FEEDBACK_SECONDS):
                if local is not None:
                    if not await local(phrase, may_send):
                        LOGGER.warning("Alice voice feedback not confirmed by Glagol: %s", cue)
                        return
                    LOGGER.info("Alice voice feedback accepted by Glagol: %s", cue)
                elif may_send():
                    await self.speak(entity, phrase)
                    LOGGER.info("Alice voice feedback accepted by HA: %s", cue)
        except Exception:
            LOGGER.warning("Alice voice feedback unavailable: %s", cue)

    async def close(self) -> None:
        self.closed = True
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
