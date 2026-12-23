# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import re
from html import escape

from pyrogram import enums, errors, filters, types

from anony import anon, app, config, db, lang, queue, tg, yt
from anony.helpers import Track, admin_check, buttons, can_manage_vc


@app.on_callback_query(filters.regex("^cancel_dl") & ~app.bl_users)
@lang.language()
async def cancel_dl(_, query: types.CallbackQuery):
    await query.answer()
    await tg.cancel(query)


@app.on_callback_query(filters.regex("^controls ") & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _controls(_, query: types.CallbackQuery):
    args = query.data.split()
    action, chat_id = args[1], int(args[2])
    qaction = len(args) == 4
    user = query.from_user.mention

    if not await db.get_call(chat_id):
        try:
            return await query.answer(query.lang["not_playing"], show_alert=True)
        except errors.QueryIdInvalid:
            try:
                await query.message.delete()
            except Exception:
                pass
            return

    if action == "status":
        return await query.answer()

    try:
        await query.answer(query.lang["processing"], show_alert=True)
    except errors.QueryIdInvalid:
        try:
            await query.message.delete()
        except Exception:
            pass
        return

    if action == "pause":
        if not await db.playing(chat_id):
            return await query.answer(
                query.lang["play_already_paused"], show_alert=True
            )
        await anon.pause(chat_id)
        if qaction:
            return await query.edit_message_reply_markup(
                reply_markup=buttons.queue_markup(chat_id, query.lang["paused"], False)
            )
        status = query.lang["paused"]
        reply = query.lang["play_paused"].format(user)

    elif action == "resume":
        if await db.playing(chat_id):
            return await query.answer(query.lang["play_not_paused"], show_alert=True)
        await anon.resume(chat_id)
        if qaction:
            return await query.edit_message_reply_markup(
                reply_markup=buttons.queue_markup(chat_id, query.lang["playing"], True)
            )
        reply = query.lang["play_resumed"].format(user)

    elif action == "skip":
        await anon.play_next(chat_id)
        status = query.lang["skipped"]
        reply = query.lang["play_skipped"].format(user)

    elif action == "force":
        pos, media = queue.check_item(chat_id, args[3])
        if not media or pos == -1:
            return await query.edit_message_text(query.lang["play_expired"])

        m_id = queue.get_current(chat_id).message_id
        queue.force_add(chat_id, media, remove=pos)
        try:
            await app.delete_messages(
                chat_id=chat_id, message_ids=[m_id, media.message_id], revoke=True
            )
            media.message_id = None
        except Exception:
            pass

        msg = await app.send_message(chat_id=chat_id, text=query.lang["play_next"])
        if not media.file_path:
            media.file_path = await yt.download(media.id, video=media.video)
        media.message_id = msg.id
        return await anon.play_media(chat_id, msg, media)

    elif action == "replay":
        media = queue.get_current(chat_id)
        media.user = user
        await anon.replay(chat_id)
        status = query.lang["replayed"]
        reply = query.lang["play_replayed"].format(user)

    elif action == "stop":
        await anon.stop(chat_id)
        status = query.lang["stopped"]
        reply = query.lang["play_stopped"].format(user)

    try:
        if action in ["skip", "replay", "stop"]:
            await query.message.reply_text(reply, quote=False)
            await query.message.delete()
        else:
            mtext = re.sub(
                r"\n\n<blockquote>.*?</blockquote>",
                "",
                query.message.caption.html or query.message.text.html,
                flags=re.DOTALL,
            )
            keyboard = buttons.controls(
                chat_id, status=status if action != "resume" else None
            )
        await query.edit_message_text(
            f"{mtext}\n\n<blockquote>{reply}</blockquote>", reply_markup=keyboard
        )
    except Exception:
        pass


@app.on_callback_query(filters.regex("^autoplay ") & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _autoplay(_, query: types.CallbackQuery):
    chat_id = query.message.chat.id
    enabled = await db.toggle_autoplay(chat_id)
    await query.answer(query.lang["autoplay_on" if enabled else "autoplay_off"])
    if await db.get_call(chat_id):
        await query.edit_message_reply_markup(reply_markup=buttons.controls(chat_id))


@app.on_callback_query(filters.regex("^addpl ") & ~app.bl_users)
@lang.language()
async def _add_it(_, query: types.CallbackQuery):
    track = queue.get_current(query.message.chat.id)
    if not isinstance(track, Track):
        return await query.answer(query.lang["pl_youtube_only"], show_alert=True)

    user_id = query.from_user.id
    songs = await db.get_playlist(user_id)
    if any(s["id"] == track.id for s in songs):
        return await query.answer(query.lang["pl_exists"], show_alert=True)
    if len(songs) >= config.SAVED_PLAYLIST_LIMIT:
        return await query.answer(query.lang["pl_full"], show_alert=True)

    songs.append(
        {
            "id": track.id,
            "title": track.title,
            "duration": track.duration,
            "duration_sec": track.duration_sec,
            "url": track.url,
        }
    )
    await db.set_playlist(user_id, songs)
    await query.answer(query.lang["pl_added"].format(1, len(songs)), show_alert=True)


@app.on_callback_query(filters.regex("^about$") & ~app.bl_users)
@lang.language()
async def _about(_, query: types.CallbackQuery):
    await query.answer()
    text = query.lang["about_text"].format(
        escape(app.name), config.OWNER_ID, config.SUPPORT_CHANNEL
    )
    markup = buttons.ikm(
        [[buttons.ikb(text=query.lang["back"], callback_data="help home")]]
    )
    if query.message.photo:
        await query.edit_message_caption(caption=text, reply_markup=markup)
    else:
        await query.edit_message_text(text=text, reply_markup=markup)


@app.on_callback_query(filters.regex("^help") & ~app.bl_users)
@lang.language()
async def _help(_, query: types.CallbackQuery):
    data = query.data.split()
    private = query.message.chat.type == enums.ChatType.PRIVATE
    if len(data) == 1 and not private:
        return await query.answer(url=f"https://t.me/{app.username}?start=help")

    await query.answer()
    if len(data) == 1 or data[1] == "back":
        text, markup = query.lang["help_menu"], buttons.help_markup(query.lang)
    elif data[1] == "home":
        text = query.lang["start_pm"].format(
            query.from_user.mention,
            f"<a href=https://t.me/{app.username}>{escape(app.name)}</a>",
        )
        markup = buttons.start_key(query.lang, True)
    elif data[1] == "close":
        try:
            await query.message.delete()
            await query.message.reply_to_message.delete()
        except Exception:
            pass
        return
    else:
        text = query.lang[f"h_{data[1]}"]
        markup = buttons.help_markup(query.lang, True)

    if query.message.photo:
        await query.edit_message_caption(caption=text, reply_markup=markup)
    else:
        await query.edit_message_text(text=text, reply_markup=markup)


@app.on_callback_query(filters.regex("^settings") & ~app.bl_users)
@lang.language()
@admin_check
async def _settings_cb(_, query: types.CallbackQuery):
    cmd = query.data.split()
    if len(cmd) == 1:
        return await query.answer()
    await query.answer(query.lang["processing"], show_alert=True)

    chat_id = query.message.chat.id
    _admin = await db.get_play_mode(chat_id)
    _delete = await db.get_cmd_delete(chat_id)
    _language = await db.get_lang(chat_id)

    if cmd[1] == "delete":
        _delete = not _delete
        await db.set_cmd_delete(chat_id, _delete)
    elif cmd[1] == "play":
        await db.set_play_mode(chat_id, _admin)
        _admin = not _admin
    await query.edit_message_reply_markup(
        reply_markup=buttons.settings_markup(
            query.lang,
            _admin,
            _delete,
            _language,
            chat_id,
        )
    )
