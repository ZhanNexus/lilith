"""
Core Message Handler.
"""

import asyncio
import json
import os
import time
import traceback
from collections import OrderedDict
from datetime import datetime

from termcolor import colored

from . import config
from .lib import texts
from .lib.database import cache_manager
from .lib.msg_store import save_message_to_store, store
from .lib.serialize import Mess

_USER_BAN_CACHE = None
_GROUP_BAN_CACHE = None
_OWN_BOT_CACHE = None
_BOT_LID = None
_OWNER_CACHE = set(config.owner) if hasattr(config, "owner") else set()

_PN_CACHE_MAX = 2048
_PN_CACHE_TTL = 3600.0
_PN_CACHE: OrderedDict[str, tuple[str, float]] = OrderedDict()
_BACKGROUND_TASKS: set[asyncio.Task] = set()


def _track_task(task: asyncio.Task):
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


async def drain_background_tasks(timeout: float = 5.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while _BACKGROUND_TASKS:
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        pending = list(_BACKGROUND_TASKS)
        await asyncio.wait(pending, timeout=remaining)
    if _BACKGROUND_TASKS:
        pending = list(_BACKGROUND_TASKS)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)


async def _get_bot_lid(client):
    global _BOT_LID
    if _BOT_LID is None:
        user_bot = await client.get_me()
        if user_bot and hasattr(user_bot, "LID"):
            _BOT_LID = user_bot.LID
    return _BOT_LID


async def _resolve_pn(client, jid) -> str | None:
    key = jid.User
    now = time.monotonic()
    cached = _PN_CACHE.get(key)
    if cached is not None and now - cached[1] < _PN_CACHE_TTL:
        _PN_CACHE.move_to_end(key)
        return cached[0]
    try:
        pn = (await client.get_pn_from_lid(jid)).User
    except Exception:
        pn = None
    if pn:
        _PN_CACHE[key] = (pn, now)
        if len(_PN_CACHE) > _PN_CACHE_MAX:
            _PN_CACHE.popitem(last=False)
    return pn


def _load_ban_caches():
    global _USER_BAN_CACHE, _GROUP_BAN_CACHE, _OWN_BOT_CACHE

    if _USER_BAN_CACHE is None:
        _USER_BAN_CACHE = cache_manager.user_ban_cache.copy()
        _GROUP_BAN_CACHE = cache_manager.group_ban_cache.copy()

        JSON_DIR = "bot/database"
        filename = os.path.join(JSON_DIR, "alt_owner.json")
        if os.path.exists(filename):
            try:
                with open(filename, "r", encoding="utf-8") as f:
                    _OWN_BOT_CACHE = set(json.load(f))
            except:
                _OWN_BOT_CACHE = set()
        else:
            _OWN_BOT_CACHE = set()


def is_user_banned(user_id: str) -> bool:
    global _USER_BAN_CACHE
    if _USER_BAN_CACHE is None:
        _load_ban_caches()
    return user_id in _USER_BAN_CACHE


def is_group_banned(group_id: str) -> bool:
    global _GROUP_BAN_CACHE
    if _GROUP_BAN_CACHE is None:
        _load_ban_caches()
    return group_id in _GROUP_BAN_CACHE


async def get_group_info_cached(client, chat_jid):
    group_id = chat_jid.User
    cached_info = cache_manager.get_group_info_cached(group_id)

    if cached_info:
        return cached_info

    try:
        fresh_info = await client.get_group_info(chat_jid)
        cache_manager.set_group_info_cached(group_id, fresh_info)
        return fresh_info
    except Exception as e:
        print(f"Error fetching group info: {e}")
        return None


async def check_admin_status_cached(client, group_info, sender):
    if not group_info:
        return False

    group_id = (
        group_info.JID.User
        if hasattr(group_info, "JID") and group_info.JID
        else "unknown"
    )
    sender_id = sender.User

    cached_status = cache_manager.get_admin_status_cached(group_id, sender_id)
    if cached_status is not None:
        return cached_status

    if hasattr(group_info, "Participants"):
        admin_jids = set()
        for p in group_info.Participants:
            jid = p.JID.User if hasattr(p, "JID") and p.JID else None
            lid = p.LID.User if hasattr(p, "LID") and p.LID else None

            if p.IsAdmin or p.IsSuperAdmin:
                if jid:
                    admin_jids.add(jid)
                if lid:
                    admin_jids.add(lid)

        is_admin = sender_id in admin_jids
    else:
        is_admin = False

    cache_manager.set_admin_status_cached(group_id, sender_id, is_admin)
    return is_admin


def is_message_duplicate(chat_id, sender_id, msg_id):
    return cache_manager.is_duplicate_message(chat_id, sender_id, msg_id)


def update_user_ban(user_id: str, action: str = "add"):
    global _USER_BAN_CACHE

    if action == "add":
        cache_manager.add_user_to_ban(user_id)
        if _USER_BAN_CACHE is not None:
            _USER_BAN_CACHE.add(user_id)
    elif action == "remove":
        cache_manager.remove_user_from_ban(user_id)
        if _USER_BAN_CACHE is not None:
            _USER_BAN_CACHE.discard(user_id)


def update_group_ban(group_id: str, action: str = "add"):
    global _GROUP_BAN_CACHE

    if action == "add":
        cache_manager.add_group_to_ban(group_id)
        if _GROUP_BAN_CACHE is not None:
            _GROUP_BAN_CACHE.add(group_id)
    elif action == "remove":
        cache_manager.remove_group_from_ban(group_id)
        if _GROUP_BAN_CACHE is not None:
            _GROUP_BAN_CACHE.discard(group_id)


def _extract_command_parts(budy: str, prefix_list: list[str]):
    if not budy:
        return False, "", "", ""

    for p in prefix_list:
        if budy.startswith(p):
            content = budy[len(p) :].strip()
            if not content:
                return True, p, "", ""

            space_idx = content.find(" ")
            if space_idx != -1:
                return True, p, content[:space_idx].lower(), content[space_idx + 1 :]
            return True, p, content.lower(), ""

    return False, "", "", ""


async def handler(client, message):
    try:
        if _USER_BAN_CACHE is None:
            _load_ban_caches()

        plugins = client.plugins
        commands = client.command_plugins

        m = Mess(client, message)

        if is_message_duplicate(m.chat.User, m.sender.User, m.id):
            return

        _track_task(asyncio.create_task(save_message_to_store(client, message)))

        if hasattr(client, "my_func") and hasattr(client.my_func, "set_expiration"):
            msg = message.Message
            msg_fields = msg.ListFields()
            if msg_fields:
                _, field_value = msg_fields[0]
                if hasattr(field_value, "contextInfo") and field_value.contextInfo:
                    ci = field_value.contextInfo
                    if hasattr(ci, "expiration") and ci.expiration:
                        client.my_func.set_expiration(m.chat.User, ci.expiration)

        budy = m.text or ""
        is_cmd, matched_prefix, command_name, text = _extract_command_parts(
            budy, config.prefix
        )

        is_group = m.is_group

        sender_id = m.sender.User if m.sender.Server == "s.whatsapp.net" else None
        is_owner = sender_id in _OWNER_CACHE if sender_id else False

        if not is_owner and m.sender.Server == "lid":
            pn = await _resolve_pn(client, m.sender)
            is_owner = pn in _OWNER_CACHE if pn else False

        if not is_owner and _OWN_BOT_CACHE:
            is_owner = (
                (m.sender.User in _OWN_BOT_CACHE)
                if m.sender.Server == "s.whatsapp.net"
                else False
            )

        if m.sender.User in _USER_BAN_CACHE:
            return

        if is_group and m.chat.User in _GROUP_BAN_CACHE and not is_owner:
            return

        if getattr(config, "public", True) == False and not is_owner:
            return

        if not is_owner and not is_group:
            return

        is_admin = False
        isBotAdmin = False
        groupMetadata = None

        cmd_info = commands.get(command_name) if is_cmd else None

        if cmd_info:
            if cmd_info.get("owner", False) and not is_owner:
                await m.reply(
                    f"Ehehe~ this command is only for my owner-sama! {texts.ANGRY}"
                )
                return

            if is_group:
                groupMetadata = await get_group_info_cached(client, m.chat)
                if groupMetadata:
                    is_admin = await check_admin_status_cached(
                        client, groupMetadata, m.sender
                    )
                    bot_lid = await _get_bot_lid(client)
                    if bot_lid:
                        isBotAdmin = await check_admin_status_cached(
                            client, groupMetadata, bot_lid
                        )

            if cmd_info.get("admin", False) and not (is_owner or is_admin):
                await m.reply(f"Only group admins can do this~ {texts.SAD}")
                return

            if cmd_info.get("botAdmin", False) and not isBotAdmin:
                await m.reply(
                    f"Please make me an admin first, pretty please~ {texts.SHY}"
                )
                return

            try:
                await cmd_info["exec"](
                    client=client,
                    m=m,
                    text=text,
                    is_owner=is_owner,
                    is_admin=is_admin,
                    is_bot_admin=isBotAdmin,
                    is_group=is_group,
                    groupMetadata=groupMetadata,
                    prefix=matched_prefix,
                    command=command_name,
                    body=budy,
                    store=store,
                )
            except Exception as e:
                print(f"❌ Command plugin error ({command_name}): {e}")
                traceback.print_exc()
                try:
                    await m.reply(texts.err(e))
                except Exception:
                    pass

            _log_plugin(
                cmd_info.get("name", "unknown"),
                m,
                is_group,
                groupMetadata,
                command_name,
            )
            return

        logic_plugins = getattr(client, "logic_plugins", None)
        if logic_plugins is None:
            logic_plugins = [
                plugin
                for plugin in plugins
                if "command" not in plugin.get("config", {})
            ]
            needs_admin = any(
                plugin.get("config", {}).get("admin")
                for plugin in logic_plugins
            )
            needs_bot_admin = any(
                plugin.get("config", {}).get("botAdmin")
                for plugin in logic_plugins
            )
        else:
            needs_admin = getattr(client, "logic_needs_admin", False)
            needs_bot_admin = getattr(client, "logic_needs_bot_admin", False)

        if is_group and (needs_admin or needs_bot_admin):
            groupMetadata = await get_group_info_cached(client, m.chat)
            if needs_admin and groupMetadata:
                is_admin = await check_admin_status_cached(
                    client, groupMetadata, m.sender
                )
            if needs_bot_admin and groupMetadata:
                bot_lid = await _get_bot_lid(client)
                if bot_lid:
                    isBotAdmin = await check_admin_status_cached(
                        client, groupMetadata, bot_lid
                    )

        for plugin in logic_plugins:
            try:
                handled = await plugin["exec"](
                    client=client,
                    m=m,
                    text=budy,
                    is_owner=is_owner,
                    is_admin=is_admin,
                    is_bot_admin=isBotAdmin,
                    is_group=is_group,
                    group_metadata=groupMetadata,
                    body=budy,
                    store=store,
                )

                if handled:
                    mod_name = plugin["exec"].__module__.split(".")[-1]
                    _log_plugin(mod_name, m, is_group, groupMetadata, "")
                    break

            except Exception as e:
                print(f"❌ Logic plugin error: {e}")
                traceback.print_exc()

    except Exception as err:
        print(f"❌ Fatal error in handler pipeline: {err}")
        traceback.print_exc()


def _log_plugin(name, m, is_group, groupMetadata, command):
    """Execution Command Log."""
    now = datetime.now().strftime("%H:%M")
    gc_name = (
        groupMetadata.GroupName.Name
        if (groupMetadata and groupMetadata.GroupName)
        else ""
    )
    log_msg = f"[{now}] {name}{' (' + command + ')' if command else ''} by {m.pushname or 'Unknown'} : {m.sender.User}"

    if is_group and gc_name:
        log_msg += f" in {gc_name}"

    print("\n" + colored(log_msg, "white", "on_blue"))


_load_ban_caches()
