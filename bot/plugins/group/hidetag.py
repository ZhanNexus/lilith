from bot.lib import texts


async def execute(client, m, text, groupMetadata, **kwargs):
    try:
        target = "".join(f"@{p.LID.User} " for p in groupMetadata.Participants)

        texttag = m.quoted.text if m.quoted else text
        if not texttag:
            await m.reply(texts.need("some text or reply to a message~"))
            return

        await client.send_message(
            m.chat, texttag, ghost_mentions=target, mentions_are_lids=True
        )
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Hidetag",
    "command": "hidetag",
    "admin": True,
    "alias": ["ht"],
    "category": "group",
    "exec": execute,
}
