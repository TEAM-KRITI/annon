# Automatic promo broadcast to all groups

import asyncio
import time
from html import escape

from pyrogram import errors, types

from anony import app, config, db, lang, logger, tasks


async def send_promo(chat_id: int) -> None:
    _lang = await lang.get_lang(chat_id)
    link = f"<a href=https://t.me/{app.username}>{escape(app.name)}</a>"
    text = _lang["auto_promo"].format(link)
    markup = types.InlineKeyboardMarkup(
        [
            [
                types.InlineKeyboardButton(
                    text=_lang["add_me"],
                    url=f"https://t.me/{app.username}?startgroup=true",
                )
            ]
        ]
    )
    try:
        await app.send_photo(
            chat_id=chat_id, photo=config.START_IMG, caption=text, reply_markup=markup
        )
    except errors.ChatSendPhotosForbidden:
        await app.send_message(chat_id=chat_id, text=text, reply_markup=markup)


async def broadcast_promo() -> None:
    sent = 0
    for chat_id in list(await db.get_chats()):
        if chat_id == app.logger or chat_id in db.blacklisted:
            continue
        for _ in range(2):
            try:
                await send_promo(chat_id)
                sent += 1
            except errors.FloodWait as fw:
                await asyncio.sleep(fw.value + 5)
                continue
            except errors.ChannelPrivate:
                await db.rm_chat(chat_id)
            except Exception as ex:
                logger.warning(f"Auto broadcast failed in {chat_id}: {type(ex).__name__}")
            break
        await asyncio.sleep(1)
    logger.info(f"Auto broadcast sent to {sent} groups.")


async def auto_broadcast() -> None:
    interval = 24 * 60 * 60 / config.BROADCASTS_PER_DAY
    while True:
        try:
            wait = await db.get_last_promo() + interval - time.time()
            await asyncio.sleep(max(wait, 60))
            await db.set_last_promo(time.time())
            await broadcast_promo()
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            logger.error(f"Auto broadcast error: {ex}")
            await asyncio.sleep(60)


if config.AUTO_BROADCAST:
    tasks.append(asyncio.create_task(auto_broadcast()))
