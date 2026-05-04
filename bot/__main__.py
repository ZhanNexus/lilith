import time
import asyncio
import logging
import os
import sys
from pathlib import Path
import importlib.util
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from .lib.msg_store import store
from . import config
from .handler import handler
from .lib.func import MyFunc

from neonize.aioze.client import NewAClient
from neonize.aioze.events import (
    ConnectedEv,
    MessageEv,
    PairStatusEv,
)

# =========================
# Setup Logging
# =========================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
# Supaya log internal neonize tidak terlalu berisik
logging.getLogger("neonize").setLevel(logging.WARNING)

client = NewAClient(config.namedb)

# =========================
# Watchdog & Hot-Reloading
# =========================


class GlobalWatcher(FileSystemEventHandler):
    def __init__(self, reload_plugins_func, loop):
        self.reload_plugins_func = reload_plugins_func
        self.loop = loop
        self.last_reload = 0

    def on_modified(self, event):
        if event.src_path.endswith(".py"):
            now = time.time()
            if now - self.last_reload > 1:
                if "plugins" in event.src_path:
                    logging.info(
                        f"🔄 Plugin Change: {Path(event.src_path).name}. Reloading..."
                    )
                    self.reload_plugins_func()
                else:
                    logging.warning(
                        f"⚠️ Core Change: {Path(event.src_path).name}. Restarting bot safely..."
                    )
                    # Panggil fungsi restart dengan aman di dalam event loop utama
                    asyncio.run_coroutine_threadsafe(safe_restart(), self.loop)

                self.last_reload = now


async def safe_restart():
    """Fungsi untuk nge-save DB sebelum os.execv membunuh proses"""
    logging.info("Menyimpan database sebelum restart...")
    await store.save_store_to_file()
    logging.info("Restarting proses...")
    os.execv(sys.executable, ["python"] + sys.argv)


# =========================
# Plugin Loader
# =========================


def load_plugins():
    plugins_dir = Path(__file__).parent / "plugins"
    if not plugins_dir.exists():
        client.plugins, client.command_plugins = [], {}
        return

    client.plugins, client.command_plugins = [], {}

    for plugin_file in plugins_dir.rglob("*.py"):
        if plugin_file.name.startswith("__"):
            continue
        try:
            rel_path = plugin_file.relative_to(plugins_dir)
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
                    client.plugins.append({"exec": exec_func, "config": plugin_data})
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
                        client.command_plugins[cmd_key] = cmd_record
                        for alias in plugin_data.get("alias", []):
                            if isinstance(alias, str) and alias.strip():
                                client.command_plugins[alias.lower().strip()] = (
                                    cmd_record
                                )
        except Exception as e:
            logging.error(f"❌ Error memuat {plugin_file.name}: {e}")

    logging.info(
        f"⚡ {len(client.plugins)} plugins | {len(client.command_plugins)} commands loaded."
    )


# =========================
# Background Tasks
# =========================


async def save_store_periodically(interval_minutes=5):
    from .config import store_to_file

    while True:
        try:
            await asyncio.sleep(
                interval_minutes * 60
            )  # Pindah ke atas agar tidak langsung save saat boot
            if store_to_file:
                await store.save_store_to_file()
                logging.info("Database synchronized (Auto-Save).")
        except asyncio.CancelledError:
            # Diabaikan, ini wajar kalau bot mau dimatikan
            break
        except Exception as e:
            logging.error(f"Error sync store: {e}")


# =========================
# Neonize Events
# =========================


@client.event(ConnectedEv)
async def on_connected(_: NewAClient, __: ConnectedEv):
    logging.info("⚡ WhatsApp Connected!")


@client.event(MessageEv)
async def on_message(client: NewAClient, message: MessageEv):
    await handler(client, message)


@client.event(PairStatusEv)
async def on_pair_status(_: NewAClient, message: PairStatusEv):
    logging.info(f"✅ Logged in as: {message.ID.User}")


# =========================
# Main Execution
# =========================


async def start_bot():
    load_plugins()

    # Ambil event loop untuk di-passing ke Watchdog
    loop = asyncio.get_running_loop()

    observer = Observer()
    handler_watch = GlobalWatcher(reload_plugins_func=load_plugins, loop=loop)
    observer.schedule(handler_watch, path=str(Path(__file__).parent), recursive=True)
    observer.start()

    client.my_func = MyFunc(client)

    # Simpan task di variabel agar bisa dimatikan dengan aman
    auto_save_task = asyncio.create_task(save_store_periodically(5))

    try:
        await client.connect()
        await client.idle()
        # neonize akan memblokir di sini selama bot hidup
    except asyncio.CancelledError:
        logging.info("Menerima sinyal pembatalan...")
    finally:
        # ===== GRACEFUL SHUTDOWN (SANGAT PENTING) =====
        logging.info("Menjalankan Graceful Shutdown...")

        # 1. Matikan task auto-save agar tidak bentrok
        auto_save_task.cancel()

        # 2. Paksa RAM memuntahkan isinya ke Database
        logging.info("Menyimpan pesan dari Memory ke Database...")
        from .config import store_to_file

        if store_to_file:
            await store.save_store_to_file()

        # 3. Matikan Watchdog
        observer.stop()
        observer.join()

        logging.info("Semua data aman. Bot offline.")


if __name__ == "__main__":
    try:
        asyncio.run(start_bot())
    except KeyboardInterrupt:
        logging.info("👋 Bot dimatikan oleh user (Ctrl+C).")
