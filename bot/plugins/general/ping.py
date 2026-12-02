import time

from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message

from bot.lib import texts


async def execute(client, m, **kwargs):
    try:
        start = time.time()
        msg = await m.reply(f"Pong~! {texts.HAPPY}")
        end = time.time()
        latency = (end - start) * 1000
        await client.edit_message(
            m.chat,
            msg.ID,
            Message(
                conversation=f"Pong~! {texts.OK}\n*Speed:* `{latency:.2f}ms`"
            ),
        )
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "command": "ping",
    "name": "Ping Bot",
    "category": "general",
    "alias": ["ngap"],
    "exec": execute,
}
