# Saved (personal) playlists

from html import escape
from pathlib import Path

from pyrogram import filters, types

from anony import anon, app, config, db, lang, queue, yt
from anony.helpers import Track, buttons, utils
from anony.helpers._play import checkUB


def to_song(track: Track) -> dict:
    return {
        "id": track.id,
        "title": track.title,
        "duration": track.duration,
        "duration_sec": track.duration_sec,
        "url": track.url,
    }


@app.on_message(filters.command(["addplaylist"]) & ~app.bl_users)
@lang.language()
async def _add(_, m: types.Message):
    url = utils.get_url(m)
    sent = await m.reply_text(m.lang["play_searching"])
    tracks = []

    if url:
        if not yt.valid(url):
            return await sent.edit_text(m.lang["pl_youtube_only"])
        if "playlist" in url:
            tracks = await yt.playlist(config.SAVED_PLAYLIST_LIMIT, "", url, False)
        else:
            tracks = [await yt.search(url, sent.id)]
    elif len(m.command) >= 2:
        tracks = [await yt.search(" ".join(m.command[1:]), sent.id)]
    else:
        current = queue.get_current(m.chat.id)
        if not isinstance(current, Track):
            return await sent.edit_text(m.lang["pl_add_usage"])
        tracks = [current]

    tracks = [t for t in tracks if t]
    if not tracks:
        return await sent.edit_text(m.lang["pl_not_found"])

    songs = await db.get_playlist(m.from_user.id)
    saved = {s["id"] for s in songs}
    added = []
    for track in tracks:
        if len(songs) >= config.SAVED_PLAYLIST_LIMIT:
            break
        if track.id not in saved:
            songs.append(to_song(track))
            saved.add(track.id)
            added.append(track)

    if not added:
        key = "pl_full" if len(songs) >= config.SAVED_PLAYLIST_LIMIT else "pl_exists"
        return await sent.edit_text(m.lang[key])

    await db.set_playlist(m.from_user.id, songs)
    await sent.edit_text(m.lang["pl_added"].format(len(added), len(songs)))


@app.on_message(filters.command(["playlist", "myplaylist"]) & ~app.bl_users)
@lang.language()
async def _show(_, m: types.Message):
    songs = await db.get_playlist(m.from_user.id)
    if not songs:
        return await m.reply_text(m.lang["pl_empty"])

    text = m.lang["pl_title"].format(m.from_user.mention) + "<blockquote expandable>"
    for i, song in enumerate(songs, 1):
        line = f"{i}. {escape(song['title'] or '')} - {song['duration']}\n"
        if len(text) + len(line) > 3900:
            break
        text += line
    await m.reply_text(text + "</blockquote>")


@app.on_message(filters.command(["delplaylist"]) & ~app.bl_users)
@lang.language()
async def _delete(_, m: types.Message):
    if len(m.command) < 2:
        return await m.reply_text(m.lang["pl_del_usage"])

    songs = await db.get_playlist(m.from_user.id)
    if not songs:
        return await m.reply_text(m.lang["pl_empty"])

    arg = m.command[1].lower()
    if arg == "all":
        await db.set_playlist(m.from_user.id, [])
        return await m.reply_text(m.lang["pl_cleared"])

    if not arg.isdecimal() or not 0 < int(arg) <= len(songs):
        return await m.reply_text(m.lang["pl_del_usage"])

    song = songs.pop(int(arg) - 1)
    await db.set_playlist(m.from_user.id, songs)
    await m.reply_text(m.lang["pl_removed"].format(escape(song["title"] or "")))


@app.on_message(
    filters.command(["playplaylist", "vplayplaylist"])
    & filters.group
    & ~app.bl_users
)
@lang.language()
@checkUB
async def _play_saved(
    _, m: types.Message, force=False, m3u8=False, video=False, url=None
):
    songs = await db.get_playlist(m.from_user.id)
    if not songs:
        return await m.reply_text(m.lang["pl_empty"])

    sent = await m.reply_text(m.lang["playlist_fetch"])
    songs = [s for s in songs if s["duration_sec"] <= config.DURATION_LIMIT]
    free = config.QUEUE_LIMIT - len(queue.get_queue(m.chat.id))
    tracks = [
        Track(**song, user=m.from_user.mention, video=video)
        for song in songs[:max(free, 0)]
    ]
    if not tracks:
        return await sent.edit_text(m.lang["pl_nothing"])

    busy = await db.get_call(m.chat.id) or bool(queue.get_queue(m.chat.id))
    for track in tracks:
        queue.add(m.chat.id, track)

    if busy:
        return await sent.edit_text(m.lang["pl_queued"].format(len(tracks)))

    first = tracks[0]
    first.message_id = sent.id
    ext = "mp4" if video else "webm"
    fname = f"downloads/{first.id}.{ext}"
    if Path(fname).exists():
        first.file_path = fname
    else:
        await sent.edit_text(m.lang["play_downloading"])
        first.file_path = await yt.download(first.id, video=video)

    await app.send_message(m.chat.id, m.lang["pl_queued"].format(len(tracks)))
    await anon.play_media(chat_id=m.chat.id, message=sent, media=first)
