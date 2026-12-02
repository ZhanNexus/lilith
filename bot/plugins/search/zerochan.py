import asyncio

from bot.lib import texts
from bot.lib.scrape import zero


async def execx(client, m, text, **kwargs):
    if not text:
        return await m.reply(
            f"What character or image should I search for? {texts.THINK}"
        )
    try:
        await m.react("⏳")
        searchz = await asyncio.to_thread(zero, text, 10)
        if not searchz:
            await m.react("❌")
            return await m.reply(f"Aw~ couldn't find any images {texts.SAD}")
        await m.react("⌛")
        await client.send_album(m.chat, searchz, quoted=m.message)
        await m.react("✅")
    except Exception as err:
        await m.react("❌")
        await m.reply(texts.err(err))


plugin = {
    "name": "Zerochan Search",
    "category": "search",
    "command": "zerochan",
    "alias": ["zero", "zerosearch", "zerochansearch", "zero-s", "zs"],
    "exec": execx,
}
