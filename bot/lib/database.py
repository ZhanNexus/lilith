import os
import glob
import json
import time
import threading
from typing import Dict, Any, Optional
from collections import OrderedDict

JSON_DIR = "database"
os.makedirs(JSON_DIR, exist_ok=True)


class CacheManager:
    def __init__(self):
        # Anti duplicate (O(1) Lookup, sangat cepat)
        self.anti_duplicate = OrderedDict()
        self.max_duplicate = 10000

        # Cache memori
        self.group_cache: Dict[str, tuple[Any, float]] = {}
        self.admin_cache: Dict[str, tuple[bool, float]] = {}
        self.cache_timeout = 300  # 5 Menit

        # Ban list
        self.user_bans = self._load_set("bot/database/user_ban.json")
        self.group_bans = self._load_set("bot/database/group_ban.json")

    # --- File I/O ---
    @staticmethod
    def _load_set(path: str) -> set[str]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()

    @staticmethod
    def _write_set(path: str, data: set[str]):
        # Background write agar tidak mem-block bot (Anti Lemot)
        def write_task():
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(sorted(data), f, indent=4)
            except Exception as e:
                print(f"File save error: {e}")

        threading.Thread(target=write_task, daemon=True).start()

    # --- Ban System ---
    def is_user_banned(self, user_id: str) -> bool:
        return user_id in self.user_bans

    def is_group_banned(self, group_id: str) -> bool:
        return group_id in self.group_bans

    def update_user_ban(self, user_id: str, add: bool = True):
        if add:
            self.user_bans.add(user_id)
        else:
            self.user_bans.discard(user_id)
        self._write_set("bot/database/user_ban.json", self.user_bans)

    def update_group_ban(self, group_id: str, add: bool = True):
        if add:
            self.group_bans.add(group_id)
        else:
            self.group_bans.discard(group_id)
        self._write_set("bot/database/group_ban.json", self.group_bans)

    # --- Anti Duplicate ---
    def is_duplicate(self, chat_id: str, sender_id: str, msg_id: str) -> bool:
        key = f"{chat_id}:{sender_id}:{msg_id}"
        if key in self.anti_duplicate:
            return True

        self.anti_duplicate[key] = True
        if len(self.anti_duplicate) > self.max_duplicate:
            self.anti_duplicate.popitem(last=False)  # Hapus yang paling lama (FIFO)
        return False

    # --- Temporary Cache (Group & Admin) ---
    def get_group_info(self, group_id: str) -> Optional[Any]:
        data, saved_time = self.group_cache.get(group_id, (None, 0))
        return data if (time.time() - saved_time) < self.cache_timeout else None

    def set_group_info(self, group_id: str, data: Any):
        self.group_cache[group_id] = (data, time.time())

    def get_admin_status(self, group_id: str, user_id: str) -> Optional[bool]:
        status, saved_time = self.admin_cache.get(f"{group_id}:{user_id}", (None, 0))
        return status if (time.time() - saved_time) < self.cache_timeout else None

    def set_admin_status(self, group_id: str, user_id: str, is_admin: bool):
        self.admin_cache[f"{group_id}:{user_id}"] = (is_admin, time.time())


cache_manager = CacheManager()

# Load DB lain jika diperlukan
all_db = {}
for filename in glob.glob(os.path.join(JSON_DIR, "*.json")):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            db_key = os.path.basename(filename).removesuffix(".json")
            all_db[db_key] = json.load(f)
    except Exception:
        pass
