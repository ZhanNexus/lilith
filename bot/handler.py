import asyncio
import traceback
from datetime import datetime
from termcolor import colored
from typing import List

from .lib.serialize import Mess
from .lib.msg_store import save_message_to_store, store
from .lib.database import cache_manager
from . import config

# --- Helpers ---
def is_user_banned(user_id: str) -> bool:
    return cache_manager.is_user_banned(user_id)


def is_group_banned(group_id: str) -> bool:
    return cache_manager.is_group_banned(group_id)


def update_user_ban(user_id: str, action: str):
    add = action == "add"
    cache_manager.update_user_ban(user_id, add)


def update_group_ban(group_id: str, action: str):
    add = action == "add"
    cache_manager.update_group_ban(group_id, add)


async def get_group_metadata(client, chat_jid):
    group_id = chat_jid.User
    cached = cache_manager.get_group_info(group_id)
    if cached:
        return cached

    try:
        fresh_info = await client.get_group_info(chat_jid)
        cache_manager.set_group_info(group_id, fresh_info)
        return fresh_info
    except Exception as e:
        print(f"Error fetch group: {e}")
        return None


async def is_user_admin(client, metadata, sender_jid) -> bool:
    if not metadata:
        return False

    group_id = getattr(getattr(metadata, "JID", None), "User", "unknown")
    sender_id = sender_jid.User

    cached = cache_manager.get_admin_status(group_id, sender_id)
    if cached is not None:
        return cached

    is_admin = False
    if hasattr(metadata, "Participants"):
        admin_jids = {
            getattr(p.JID, "User", None) or getattr(p.LID, "User", None)
            for p in metadata.Participants
            if p.IsAdmin or p.IsSuperAdmin
        }
        is_admin = sender_id in admin_jids

    cache_manager.set_admin_status(group_id, sender_id, is_admin)
    return is_admin


def extract_command(text: str, prefixes: List[str]):
    if not text:
        return False, "", "", ""
    for prefix in prefixes:
        if text.startswith(prefix):
            content = text[len(prefix) :].strip()
            parts = content.split(" ", 1)
            cmd = parts[0].lower()
            args = parts[1] if len(parts) > 1 else ""
            return True, prefix, cmd, args
    return False, "", "", ""


def _log_plugins(name, m, group_name, command):
    time_str = datetime.now().strftime("%H:%M")
    cmd_str = f" ({command})" if command else ""
    gc_str = f" in {group_name}" if group_name else ""
    log_msg = f"[{time_str}] {name}{cmd_str} by {m.pushname or 'Unknown'} : {m.sender.User}{gc_str}"
    print("\n" + colored(log_msg, "white", "on_blue"))


# --- Main Handler ---
async def handler(client, message):
    try:
        m = Mess(client, message)

        # Anti Duplicate O(1)
        if cache_manager.is_duplicate(m.chat.User, m.sender.User, m.id):
            return

        asyncio.create_task(save_message_to_store(client, message))

        # Check Expiration (Ephemeral)
        if hasattr(client, "my_func") and hasattr(client.my_func, "set_expiration"):
            try:
                exp = message.Message.ListFields()[0][1].contextInfo.expiration
                if exp:
                    client.my_func.set_expiration(m.chat.User, exp)
            except Exception:
                pass

        body = m.text or ""
        is_cmd, prefix, command, args = extract_command(body, config.prefix)

        is_group = m.is_group
        is_owner = (
            m.from_me or 
            (m.sender_alt and m.sender_alt.User in config.owner) or 
            (m.sender and m.sender.User in config.owner)
        )
        is_newsletter = m.sender.Server == "newsletter"

        # Ban System
        if cache_manager.is_user_banned(m.sender.User):
            return
        if is_group and cache_manager.is_group_banned(m.chat.User) and not is_owner:
            return

        # Public Mode
        if not getattr(config, "public", True) and not (is_owner or is_newsletter):
            return
        if not any([is_owner, is_group, is_newsletter]):
            return

        # Variables for plugins
        group_meta = None
        is_admin = False
        is_bot_admin = False

        # --- EXECUTE COMMAND PLUGINS ---
        if is_cmd and command in client.command_plugins:
            cmd_info = client.command_plugins[command]

            if cmd_info.get("owner") and not is_owner:
                return await m.reply("❌ Kamu bukan owner!")

            # LAZY FETCHING: Ambil data grup HANYA jika command butuh admin
            need_admin = cmd_info.get("admin")
            need_bot_admin = cmd_info.get("botAdmin")

            if is_group and (need_admin or need_bot_admin):
                group_meta = await get_group_metadata(client, m.chat)

                if need_admin:
                    is_admin = await is_user_admin(client, group_meta, m.sender)
                    if not (is_owner or is_admin):
                        return await m.reply("❌ Perlu jadi admin grup!")

                if need_bot_admin:
                    bot_jid = (await client.get_me()).LID
                    is_bot_admin = await is_user_admin(client, group_meta, bot_jid)
                    if not is_bot_admin:
                        return await m.reply("❌ Bot harus jadi admin dulu!")

            # Jalankan Command
            await cmd_info["exec"](
                client=client,
                m=m,
                text=args,
                body=body,
                command=command,
                prefix=prefix,
                is_owner=is_owner,
                is_admin=is_admin,
                is_bot_admin=is_bot_admin,
                is_group=is_group,
                group_metadata=group_meta,
                store=store,
            )

            g_name = (
                group_meta.GroupName.Name
                if (group_meta and hasattr(group_meta, "GroupName"))
                else ""
            )
            _log_plugins(cmd_info.get("name", "Command"), m, g_name, command)
            return

        # --- EXECUTE NON-COMMAND PLUGINS ---
        for plugin in client.plugins:
            if "command" in plugin.get("config", {}):
                continue
            try:
                handled = await plugin["exec"](
                    client=client,
                    m=m,
                    text=body,
                    body=body,
                    command=command,
                    is_owner=is_owner,
                    is_admin=is_admin,
                    is_bot_admin=is_bot_admin,
                    is_group=is_group,
                    group_metadata=group_meta,
                    store=store,
                )
                if handled:
                    plugin_name = plugin["exec"].__module__.split(".")[-1]
                    _log_plugins(plugin_name, m, "", "")
                    break
            except Exception as e:
                print(f"❌ Plugin logic error: {e}")

    except Exception as err:
        print(f"❌ Fatal error in handler: {err}")
        traceback.print_exc()
