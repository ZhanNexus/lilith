from bot.handler import is_group_banned, update_group_ban
from bot.lib import texts


async def execx(client, m, text, **kwargs):
    try:
        if not text:
            return await m.reply(texts.need("`on` or `off`~"))

        user_data = m.chat.User

        if text.lower() == "on":
            if is_group_banned(user_data):
                return await m.reply(f"This group is already muted~ {texts.SHY}")
            update_group_ban(user_data, "add")
            return await m.reply(f"Group muted! Shhh~ {texts.OK}")
        elif text.lower() == "off":
            if not is_group_banned(user_data):
                return await m.reply(f"This group isn't muted~ {texts.THINK}")
            update_group_ban(user_data, "remove")
            return await m.reply(f"Yay~ group unmuted! {texts.HAPPY}")
        else:
            return await m.reply(
                f"Invalid option~ please use `on` or `off` {texts.THINK}"
            )
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Mute group",
    "command": "mute",
    "category": "owner",
    "exec": execx,
    "owner": True,
}
