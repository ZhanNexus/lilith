import re

from neonize.utils.enum import ParticipantChange
from neonize.utils.jid import build_jid

from bot.lib import texts


async def execute(client, m, text, **kwargs):
    target = (m.mentioned_jid[0] if m.mentioned_jid else None) or (
        getattr(m, "quoted", None) and getattr(m.quoted, "sender", None)
    )
    if not target and text:
        digits = re.sub(r"\D", "", text)
        if digits:
            target = build_jid(digits)

    if not target:
        return await m.reply(
            f"Who should I add? Please tag, reply, or send their number~ {texts.THINK}"
        )

    try:
        await client.update_group_participants(m.chat, [target], ParticipantChange.ADD)
        await m.reply(f"Yay~ added *{target.User}* to the group! {texts.HAPPY}")
    except Exception as e:
        await m.reply(
            f"Aw~ couldn't add *{target.User}* to the group {texts.SAD}\n> `{e!s}`"
        )


plugin = {
    "name": "Add member",
    "command": "add",
    "category": "group",
    "owner": True,
    "botAdmin": True,
    "exec": execute,
}
