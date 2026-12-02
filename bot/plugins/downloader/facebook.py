import asyncio

from bot.lib import texts
from bot.lib.scrape import fesnuk


async def execute(client, m, text, **kwargs):
    try:
        if not text:
            return await m.reply(f"Where's the Facebook link? {texts.THINK}")
        linku = await asyncio.to_thread(fesnuk, text)
        await client.send_video(m.chat, linku, quoted=m.message)
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Facebook Download",
    "command": "facebook",
    "alias": ["fb", "fesnuk", "fbdl"],
    "category": "downloader",
    "exec": execute,
}
