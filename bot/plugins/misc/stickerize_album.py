import asyncio

from bot.lib import texts


async def execute(client, m, store, **kwargs):
    if not m.quoted:
        return await m.reply(
            f"Please reply to an album image to stickerize~ (at least 2 images) {texts.THINK}"
        )
    album_id = await m.quoted.album_id()
    mess = store.get_messages_by_album_id(chat_id=m.chat.User, album_id=album_id)
    media = [client.download_any(msgs.proto.Message) for msgs in mess]
    files = await asyncio.gather(*media)
    await client.send_stickerpack(
        m.chat, files, quoted=m.message, packname="You", publisher=m.pushname
    )


plugin = {"name": "Stickerize Album", "command": "stickerize", "exec": execute}
