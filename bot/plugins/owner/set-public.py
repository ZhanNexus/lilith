from bot import config
from bot.lib import texts


async def execute(client, m, text, prefix, command, **kwargs):
    try:
        if not text:
            return await m.reply(
                f"Usage: *{prefix}{command}* `public` or `self`~ {texts.THINK}"
            )
        cmd = text.lower().strip()
        if cmd == "self":
            config.public = False
            await m.reply(f"Bot is now in *self* mode~ {texts.OK}")
        elif cmd == "public":
            config.public = True
            await m.reply(f"Bot is now in *public* mode~ {texts.HAPPY}")
        else:
            await m.reply(
                f"Invalid option~ please choose `public` or `self` {texts.THINK}"
            )
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Set permission of bot",
    "command": "set",
    "owner": True,
    "category": "owner",
    "exec": execute,
}
