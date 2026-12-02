import asyncio

from bot.lib import texts


async def execute(client, m, body, is_owner, **kwargs):
    try:
        if body.startswith("&"):
            if not is_owner:
                return await m.reply(
                    f"Ehehe~ only my owner-sama can run shell commands! {texts.ANGRY}"
                )
            command = body[1:].strip()
            process = await asyncio.create_subprocess_shell(
                f"bash -c {command!r}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await process.communicate()
            if stdout:
                await m.reply(stdout.decode())
            if stderr:
                await m.reply(stderr.decode())
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {"exec": execute}
