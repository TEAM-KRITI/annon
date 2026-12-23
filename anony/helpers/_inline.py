# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


from pyrogram import types

from anony import app, config, lang
from anony.core.lang import lang_codes


class Inline:
    def __init__(self):
        self.ikm = types.InlineKeyboardMarkup
        self.ikb = types.InlineKeyboardButton

    def cancel_dl(self, text) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.ikb(text=text, callback_data=f"cancel_dl")]])

    def progress(self, media, length: int = 12) -> str:
        def fmt(sec: int) -> str:
            m, sec = divmod(int(sec), 60)
            h, m = divmod(m, 60)
            return f"{h}:{m:02}:{sec:02}" if h else f"{m:02}:{sec:02}"

        total = media.duration_sec
        played = min(media.time, total)
        pos = min(int(played / total * length), length - 1)
        bar = "—" * pos + "⚪" + "—" * (length - pos - 1)
        return f"{fmt(played)} {bar} {fmt(total)}"

    def controls(
        self,
        chat_id: int,
        status: str = None,
        timer: str = None,
        remove: bool = False,
    ) -> types.InlineKeyboardMarkup:
        from anony import db, queue

        keyboard = []
        if not status and not timer and not remove:
            media = queue.get_current(chat_id)
            if media and media.duration_sec:
                timer = self.progress(media)
        if status or timer:
            keyboard.append(
                [self.ikb(text=status or timer, callback_data=f"controls status {chat_id}")]
            )

        if not remove:
            auto = (
                "🔁 ᴛᴀᴘ ᴛᴏ ᴏғғ ᴀᴜᴛᴏᴘʟᴀʏ: ✅"
                if chat_id in db.autoplay
                else "🔁 ᴛᴀᴘ ᴛᴏ ᴏɴ ᴀᴜᴛᴏᴘʟᴀʏ: ❌"
            )
            paused = db.active_calls.get(chat_id) == 0
            action, icon = ("resume", "▷") if paused else ("pause", "▐▐")
            keyboard.append([self.ikb(text=auto, callback_data=f"autoplay {chat_id}")])
            keyboard.append(
                [
                    self.ikb(text=icon, callback_data=f"controls {action} {chat_id}"),
                    self.ikb(text="＋ ᴀᴅᴅ ɪᴛ", callback_data=f"addpl {chat_id}"),
                    self.ikb(text="|▸▸", callback_data=f"controls skip {chat_id}"),
                ]
            )
        return self.ikm(keyboard)

    def help_markup(
        self, _lang: dict, back: bool = False
    ) -> types.InlineKeyboardMarkup:
        if back:
            rows = [
                [
                    self.ikb(text=_lang["back"], callback_data="help back"),
                    self.ikb(text=_lang["close"], callback_data="help close"),
                ]
            ]
        else:
            cbs = ["playback", "controls", "playlists", "admins", "general", "sudoers"]
            buttons = [
                self.ikb(text=_lang[f"cat_{cb}"], callback_data=f"help {cb}")
                for cb in cbs
            ]
            rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
            rows.append([self.ikb(text=_lang["back"], callback_data="help home")])

        return self.ikm(rows)

    def lang_markup(self, _lang: str) -> types.InlineKeyboardMarkup:
        langs = lang.get_languages()

        buttons = [
            self.ikb(
                text=f"{name} ({code}) {'✔️' if code == _lang else ''}",
                callback_data=f"lang_change {code}",
            )
            for code, name in langs.items()
        ]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        return self.ikm(rows)

    def ping_markup(self, text: str) -> types.InlineKeyboardMarkup:
        return self.ikm([[self.ikb(text=text, url=config.SUPPORT_CHAT)]])

    def play_queued(
        self, chat_id: int, item_id: str, _text: str
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=_text, callback_data=f"controls force {chat_id} {item_id}"
                    )
                ]
            ]
        )

    def queue_markup(
        self, chat_id: int, _text: str, playing: bool
    ) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        return self.ikm(
            [[self.ikb(text=_text, callback_data=f"controls {_action} {chat_id} q")]]
        )

    def settings_markup(
        self, lang: dict, admin_only: bool, cmd_delete: bool, language: str, chat_id: int
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=lang["play_mode"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=admin_only, callback_data="settings play"),
                ],
                [
                    self.ikb(
                        text=lang["cmd_delete"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=cmd_delete, callback_data="settings delete"),
                ],
                [
                    self.ikb(
                        text=lang["language"] + " ➜",
                        callback_data="settings",
                    ),
                    self.ikb(text=lang_codes[language], callback_data="language"),
                ],
            ]
        )

    def start_key(
        self, lang: dict, private: bool = False
    ) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=lang["add_me"],
                        url=f"https://t.me/{app.username}?startgroup=true",
                    )
                ],
                [
                    self.ikb(text=lang["support"], url=config.SUPPORT_CHAT),
                    self.ikb(text=lang["update"], url=config.SUPPORT_CHANNEL),
                ],
                [self.ikb(text=lang["help"], callback_data="help")],
            ]
        )

    def yt_key(self, link: str) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(text="❐", copy_text=link),
                    self.ikb(text="Youtube", url=link),
                ],
            ]
        )
