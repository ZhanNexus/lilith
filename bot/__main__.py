import asyncio
import importlib.util
import logging
import os
import sys
import time
from pathlib import Path

from neonize.aioze.client import NewAClient
from neonize.aioze.events import (
    ConnectedEv,
    MessageEv,
    PairStatusEv,
)
from neonize.utils import log
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config
from .handler import drain_background_tasks, handler
from .lib.func import MyFunc

log.setLevel(logging.NOTSET)
client = NewAClient(config.namedb)

BOT_DIR = Path(__file__).resolve().parent
PLUGINS_DIR = BOT_DIR / "plugins"
REPO_ROOT = BOT_DIR.parent


def _is_plugin_path(path: str) -> bool:
    try:
        return Path(path).resolve().is_relative_to(PLUGINS_DIR)
    except (OSError, ValueError):
        return False


class GlobalWatcher(FileSystemEventHandler):
    def __init__(self, reload_plugins_func, restart_func):
        self.reload_plugins_func = reload_plugins_func
        self.restart_func = restart_func
        self.last_reload = 0.0
        self.restarting = False

    def _handle(self, *paths: str):
        py_paths = [
            path
            for path in paths
            if path
            and path.endswith(".py")
            and "__pycache__" not in Path(path).parts
        ]
        if not py_paths:
            return

        now = time.monotonic()
        if now - self.last_reload <= 1.0:
            return
        self.last_reload = now

        if any(_is_plugin_path(path) for path in py_paths):
            print(f"\n🔄 Plugin Change: {py_paths[0]}. Reloading plugins...")
            self.reload_plugins_func()
            return

        if self.restarting:
            return
        self.restarting = True
        print(f"\n⚠️ Core Change: {py_paths[0]}. Restarting bot...")
        self.restart_func()

    def on_modified(self, event):
        if not event.is_directory:
            self._handle(event.src_path)

    def on_created(self, event):
        if not event.is_directory:
            self._handle(event.src_path)

    def on_moved(self, event):
        if not event.is_directory:
            self._handle(event.src_path, event.dest_path)

    def on_deleted(self, event):
        if not event.is_directory and _is_plugin_path(event.src_path):
            self._handle(event.src_path)


def load_plugins():
    new_plugins = []
    new_commands = {}

    if PLUGINS_DIR.exists():
        for plugin_file in PLUGINS_DIR.rglob("*.py"):
            if plugin_file.name.startswith("__"):
                continue
            try:
                rel_path = plugin_file.relative_to(PLUGINS_DIR)
                module_name = (
                    f"bot.plugins.{rel_path.with_suffix('').as_posix().replace('/', '.')}"
                )
                if module_name in sys.modules:
                    del sys.modules[module_name]

                spec = importlib.util.spec_from_file_location(module_name, plugin_file)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                if hasattr(module, "plugin") and isinstance(module.plugin, dict):
                    plugin_data = module.plugin
                    exec_func = plugin_data.get("exec")
                    if callable(exec_func):
                        new_plugins.append({"exec": exec_func, "config": plugin_data})
                        cmd_name = plugin_data.get("command")
                        if isinstance(cmd_name, str) and cmd_name.strip():
                            cmd_key = cmd_name.lower().strip()
                            cmd_record = {
                                "command": cmd_name.strip(),
                                "name": plugin_data.get("name") or cmd_name.strip(),
                                "category": plugin_data.get("category", "misc"),
                                "exec": exec_func,
                                "owner": bool(plugin_data.get("owner", False)),
                                "admin": bool(plugin_data.get("admin", False)),
                                "botAdmin": bool(plugin_data.get("botAdmin", False)),
                            }
                            new_commands[cmd_key] = cmd_record
                            for alias in plugin_data.get("alias", []):
                                if isinstance(alias, str) and alias.strip():
                                    new_commands[alias.lower().strip()] = cmd_record
            except Exception as e:
                print(f"❌ Error {plugin_file.name}: {e}")

    logic_plugins = [
        p for p in new_plugins if "command" not in p.get("config", {})
    ]
    client.plugins = new_plugins
    client.command_plugins = new_commands
    client.logic_plugins = logic_plugins
    client.logic_needs_admin = any(
        p.get("config", {}).get("admin") for p in logic_plugins
    )
    client.logic_needs_bot_admin = any(
        p.get("config", {}).get("botAdmin") for p in logic_plugins
    )
    print(f"⚡ {len(new_plugins)} plugins | {len(new_commands)} commands.")


@client.event(ConnectedEv)
async def on_connected(_: NewAClient, __: ConnectedEv):
    print("\n⚡ Connected")


@client.event(MessageEv)
async def on_message(client: NewAClient, message: MessageEv):
    await handler(client, message)


@client.event(PairStatusEv)
async def on_pair_status(_: NewAClient, message: PairStatusEv):
    print(f"\n✅ Logged in: {message.ID.User}")


async def restart_bot():
    await drain_background_tasks(timeout=5.0)
    sys.stdout.flush()
    sys.stderr.flush()

    env = os.environ.copy()
    root = str(REPO_ROOT)
    env["PYTHONPATH"] = (
        root + os.pathsep + env["PYTHONPATH"]
        if env.get("PYTHONPATH")
        else root
    )

    try:
        os.execvpe(
            sys.executable,
            [sys.executable, "-m", "bot", *sys.argv[1:]],
            env,
        )
    except Exception as e:
        print(f"❌ Restart failed: {e}")


async def start_bot():
    load_plugins()

    loop = asyncio.get_running_loop()

    def request_restart():
        if loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(restart_bot(), loop)
        except RuntimeError:
            pass

    observer = Observer()
    handler_watch = GlobalWatcher(
        reload_plugins_func=load_plugins, restart_func=request_restart
    )
    observer.schedule(handler_watch, path=str(BOT_DIR), recursive=True)
    observer.start()

    client.my_func = MyFunc(client)

    try:
        await client.connect()
        await client.idle()
    finally:
        observer.stop()
        observer.join(timeout=5)
        if observer.is_alive():
            print("⚠️ Watcher did not stop within 5 seconds.")
        await drain_background_tasks(timeout=5.0)


if __name__ == "__main__":
    try:
        asyncio.run(start_bot())
    except KeyboardInterrupt:
        print("\n👋 Shutdown")
