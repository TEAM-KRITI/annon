from pyrogram import filters, types

from anony import app, db, lang
from anony.helpers import can_manage_vc


@app.on_message(filters.command(["autoplay"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _autoplay(_, m: types.Message):
    arg = m.command[1].lower() if len(m.command) > 1 else None
    if arg not in (None, "on", "off"):
        return await m.reply_text("<b>Usage:</b> <code>/autoplay on|off</code>")
    if arg and (arg == "on") != (m.chat.id in db.autoplay):
        await db.toggle_autoplay(m.chat.id)

    state = "on" if m.chat.id in db.autoplay else "off"
    await m.reply_text(f"Autoplay is <b>{state}</b>.")
