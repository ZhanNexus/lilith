from bot.handler import is_user_banned, update_user_ban
from bot.lib import texts


async def execx(client, m, text, command, **kwargs):
    try:
        target = (m.mentioned_jid[0] if m.mentioned_jid else None) or (
            m.quoted.sender if m.quoted else None
        )

        if not target:
            return await m.reply(
                f"Who should I ban or unban? Please tag or reply to them~ {texts.THINK}"
            )

        text_parts = text.split() if text else []
        action = text_parts[0].lower() if text_parts else ""

        pn = await client.get_pn_from_lid(target) if target.Server == "lid" else target

        match action:
            case "ban":
                if is_user_banned(pn.User):
                    return await m.reply(f"They're already banned~ {texts.SHY}")
                update_user_ban(pn.User, "add")
                await m.reply(f"Done~ user has been banned! {texts.OK}")
            case "unban":
                if not is_user_banned(pn.User):
                    return await m.reply(
                        f"Hmm? That user isn't on the ban list~ {texts.THINK}"
                    )
                update_user_ban(pn.User, "remove")
                await m.reply(f"Yay~ user has been unbanned! {texts.HAPPY}")
            case _:
                return await m.reply(
                    f"Invalid option~ please use `ban` or `unban` {texts.THINK}"
                )

    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "User management",
    "command": "user",
    "category": "owner",
    "owner": True,
    "exec": execx,
}
