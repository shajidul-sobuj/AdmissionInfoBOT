"""Telegram Bot API wrapper (send-only; webhook lives in the admin app) and test fake."""

import asyncio
from typing import Any, Protocol

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, ReplyParameters
from telegram.constants import ParseMode

from admission_bot.config import Settings

ButtonRow = list[tuple[str, str]]

UPLOAD_TIMEOUT = 120  # seconds: a scanned circular can be 20 MB


class Telegram(Protocol):
    def send_channel(self, text: str) -> int: ...

    def send_channel_file(self, data: bytes, filename: str, caption: str, reply_to: int) -> int: ...

    def send_admin(self, text: str, buttons: ButtonRow | None = None, *, silent: bool = False) -> int: ...


class TelegramClient:
    """Thin sync wrapper around `telegram.Bot` (HTML parse mode, link previews disabled)."""

    def __init__(self, settings: Settings, bot: Any | None = None):
        self._settings = settings
        self._bot = bot

    def _markup(self, buttons: ButtonRow | None) -> InlineKeyboardMarkup | None:
        """Buttons that send their data back to the admin app."""
        if not buttons:
            return None
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton(label, callback_data=data) for label, data in buttons]]
        )

    def _send(
        self,
        chat_id: int | str,
        text: str,
        buttons: ButtonRow | None = None,
        silent: bool = False,
    ) -> int:
        markup = self._markup(buttons)
        link_preview = LinkPreviewOptions(is_disabled=True)

        async def _call() -> int:
            if self._bot is not None:
                msg = await self._bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    link_preview_options=link_preview,
                    reply_markup=markup,
                    disable_notification=silent,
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
                    disable_notification=silent,
                )
                return int(msg.message_id)

        return asyncio.run(_call())

    def send_channel(self, text: str) -> int:
        if not self._settings.telegram_channel_id:
            raise RuntimeError("TELEGRAM_CHANNEL_ID is not configured")
        return self._send(self._settings.telegram_channel_id, text)

    def send_channel_file(self, data: bytes, filename: str, caption: str, reply_to: int) -> int:
        """Put a file under an earlier post, without a second notification sound."""
        if not self._settings.telegram_channel_id:
            raise RuntimeError("TELEGRAM_CHANNEL_ID is not configured")

        async def _send_with(bot: Any) -> int:
            msg = await bot.send_document(
                chat_id=self._settings.telegram_channel_id,
                document=data,
                filename=filename,
                caption=caption,
                parse_mode=ParseMode.HTML,
                disable_notification=True,
                reply_parameters=ReplyParameters(reply_to, allow_sending_without_reply=True),
                write_timeout=UPLOAD_TIMEOUT,
                read_timeout=UPLOAD_TIMEOUT,
            )
            return int(msg.message_id)

        async def _call() -> int:
            if self._bot is not None:
                return await _send_with(self._bot)
            if not self._settings.telegram_bot_token:
                raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
            async with Bot(token=self._settings.telegram_bot_token.get_secret_value()) as bot:
                return await _send_with(bot)

        return asyncio.run(_call())

    def send_admin(self, text: str, buttons: ButtonRow | None = None, *, silent: bool = False) -> int:
        if self._settings.telegram_admin_user_id is None:
            raise RuntimeError("TELEGRAM_ADMIN_USER_ID is not configured")
        return self._send(self._settings.telegram_admin_user_id, text, buttons=buttons, silent=silent)


class FakeTelegram:
    """In-memory test double recording all channel and admin sends."""

    def __init__(self) -> None:
        self.channel_messages: list[str] = []
        self.channel_files: list[tuple[bytes, str, str, int]] = []
        self.admin_messages: list[tuple[str, ButtonRow | None]] = []
        self.silent_admin: list[bool] = []
        self._next_id = 0

    def _alloc_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def send_channel(self, text: str) -> int:
        self.channel_messages.append(text)
        return self._alloc_id()

    def send_channel_file(self, data: bytes, filename: str, caption: str, reply_to: int) -> int:
        self.channel_files.append((data, filename, caption, reply_to))
        return self._alloc_id()

    def send_admin(self, text: str, buttons: ButtonRow | None = None, *, silent: bool = False) -> int:
        self.silent_admin.append(silent)
        self.admin_messages.append((text, list(buttons) if buttons is not None else None))
        return self._alloc_id()
