from pathlib import Path

from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import ContextInfo

from bot import Uptime
from bot.lib import texts

_THUMBNAIL_PATH = Path("bot/files/lilith.jpg")
_THUMBNAIL: bytes | None = None
_THUMBNAIL_LOADED = False


def _get_thumbnail() -> bytes | None:
    global _THUMBNAIL, _THUMBNAIL_LOADED
    if not _THUMBNAIL_LOADED:
        _THUMBNAIL_LOADED = True
        try:
            _THUMBNAIL = _THUMBNAIL_PATH.read_bytes()
        except OSError:
            _THUMBNAIL = None
    return _THUMBNAIL


async def execute(client, m, prefix, **kwargs):
    try:
        if kwargs.get("command") not in ["help", "menu", "cmd"]:
            return False

        try:
            text_body = m.text or m.caption or ""
            parts = text_body.split()
            query_cat = parts[1].lower() if len(parts) > 1 else None
        except Exception:
            query_cat = None

        seen = set()
        categorized = {}

        for cmd_data in client.command_plugins.values():
            main_cmd = cmd_data["command"].lower()
            if main_cmd in seen:
                continue
            seen.add(main_cmd)

            cat = cmd_data.get("category", "misc").upper()
            if cat not in categorized:
                categorized[cat] = []
            categorized[cat].append(cmd_data)

        menu = ""

        if query_cat:
            target_cat = query_cat.upper()

            if target_cat in categorized:
                cat_title = target_cat.replace("_", " ")

                menu += f"✦ *{cat_title}* ✦\n"
                menu += f"_Here's what's inside~ {texts.HAPPY}_\n\n"

                for cmd in sorted(categorized[target_cat], key=lambda x: x["command"]):
                    menu += f"  ∘ `{prefix}{cmd['command']}` — {cmd['name']}\n"

                menu += f"\n_Enjoy~ {texts.LOVE}_"

            else:
                menu += f"Eh? Category *{query_cat}* doesn't exist {texts.SAD}\n"
                menu += f"Try checking `{prefix}menu` instead~"

        else:
            menu += f"Hiya~ what can Lilith do for you? {texts.HAPPY}\n"
            menu += "━━━━━━━━━━━━━━━━\n"
            menu += "*MENU CATEGORIES*\n\n"

            for cat in sorted(categorized):
                pretty_cat = cat.lower()
                menu += f"  › `{prefix}menu {pretty_cat}`\n"

            menu += "\n━━━━━━━━━━━━━━━━\n"
            menu += f"_Type one of the commands above~ {texts.SPARKLE}_"

        ad_reply = {
            "title": "Hello there~!",
            "body": f"Uptime: {Uptime.human()}",
            "mediaType": 1,
            "renderLargerThumbnail": True,
        }
        thumbnail = _get_thumbnail()
        if thumbnail is not None:
            ad_reply["thumbnail"] = thumbnail

        await client.send_message(
            m.chat,
            menu,
            context_info=ContextInfo(externalAdReply=ad_reply),
        )
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "command": "help",
    "name": "Help",
    "category": "general",
    "alias": ["menu", "cmd"],
    "exec": execute,
}
