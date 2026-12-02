from bot.lib import texts


async def execute(client, m, **kwargs):
    try:
        if not m.is_media and not (m.quoted and m.quoted.is_media):
            return await m.reply(
                texts.need("or reply to a photo to turn into a sticker~")
            )

        if m.media_type == "video" or (m.quoted and m.quoted.media_type == "video"):
            return await m.reply(
                f"Sorry~ I can't turn videos into stickers {texts.SAD}"
            )

        buffer = (
            await m.download()
            if m.is_media
            else await m.quoted.download()
            if m.quoted and m.quoted.is_media
            else None
        )

        if not buffer:
            return await m.reply(f"Aw~ couldn't download the media {texts.SAD}")

        await client.send_sticker(m.chat, buffer)
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "category": "general",
    "name": "Sticker",
    "command": "sticker",
    "alias": ["s", "stiker", "stc"],
    "exec": execute,
}
