from pyrogram import filters, types

from anony import anon, app, lang
from anony.helpers import can_manage_vc


@app.on_message(filters.command(["autoplay"]) & filters.group & ~app.bl_users)
@lang.language()
@can_manage_vc
async def _autoplay(_, m: types.Message):
    arg = m.command[1].lower() if len(m.command) > 1 else None
    if arg == "on":
        anon.autoplay.add(m.chat.id)
    elif arg == "off":
        anon.autoplay.discard(m.chat.id)
    elif arg:
        return await m.reply_text("<b>Usage:</b> <code>/autoplay on|off</code>")

    state = "on" if m.chat.id in anon.autoplay else "off"
    await m.reply_text(f"Autoplay is <b>{state}</b>.")
