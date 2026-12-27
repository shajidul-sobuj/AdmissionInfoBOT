"""Telegram Bot API wrapper (send-only; webhook lives in the admin app) and test fake."""

import asyncio
from typing import Any, Protocol

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions
from telegram.constants import ParseMode

from admission_bot.config import Settings

ButtonRow = list[tuple[str, str]]
LINKS_PER_ROW = 2


class Telegram(Protocol):
    def send_channel(self, text: str, links: ButtonRow | None = None) -> int: ...

    def send_admin(
        self, text: str, buttons: ButtonRow | None = None, links: ButtonRow | None = None
    ) -> int: ...


class TelegramClient:
    """Thin sync wrapper around `telegram.Bot` (HTML parse mode, link previews disabled)."""

    def __init__(self, settings: Settings, bot: Any | None = None):
        self._settings = settings
        self._bot = bot

    def _markup(
        self, buttons: ButtonRow | None, links: ButtonRow | None = None
    ) -> InlineKeyboardMarkup | None:
        """`links` open a page; `buttons` send their data back to the admin app."""
        urls = [InlineKeyboardButton(label, url=url) for label, url in links or []]
        rows = [urls[i : i + LINKS_PER_ROW] for i in range(0, len(urls), LINKS_PER_ROW)]
        if buttons:
            rows.append([InlineKeyboardButton(label, callback_data=data) for label, data in buttons])
        return InlineKeyboardMarkup(rows) if rows else None

    def _send(
        self,
        chat_id: int | str,
        text: str,
        buttons: ButtonRow | None = None,
        links: ButtonRow | None = None,
    ) -> int:
        markup = self._markup(buttons, links)
        link_preview = LinkPreviewOptions(is_disabled=True)

        async def _call() -> int:
            if self._bot is not None:
                msg = await self._bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    link_preview_options=link_preview,
                    reply_markup=markup,
                )
                return int(msg.message_id)
            if not self._settings.telegram_bot_token:
                raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
            token = self._settings.telegram_bot_token.get_secret_value()
            async with Bot(token=token) as bot:
                msg = await bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    link_preview_options=link_preview,
                    reply_markup=markup,
                )
                return int(msg.message_id)

        return asyncio.run(_call())

    def send_channel(self, text: str, links: ButtonRow | None = None) -> int:
        if not self._settings.telegram_channel_id:
            raise RuntimeError("TELEGRAM_CHANNEL_ID is not configured")
        return self._send(self._settings.telegram_channel_id, text, links=links)

    def send_admin(self, text: str, buttons: ButtonRow | None = None, links: ButtonRow | None = None) -> int:
        if self._settings.telegram_admin_user_id is None:
            raise RuntimeError("TELEGRAM_ADMIN_USER_ID is not configured")
        return self._send(self._settings.telegram_admin_user_id, text, buttons=buttons, links=links)


class FakeTelegram:
    """In-memory test double recording all channel and admin sends."""

    def __init__(self) -> None:
        self.channel_messages: list[str] = []
        self.channel_links: list[ButtonRow | None] = []
        self.admin_messages: list[tuple[str, ButtonRow | None]] = []
        self._next_id = 0

    def _alloc_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def send_channel(self, text: str, links: ButtonRow | None = None) -> int:
        self.channel_messages.append(text)
        self.channel_links.append(links)
        return self._alloc_id()

    def send_admin(self, text: str, buttons: ButtonRow | None = None, links: ButtonRow | None = None) -> int:
        self.admin_messages.append((text, list(buttons) if buttons is not None else None))
        return self._alloc_id()
