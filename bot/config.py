import os

from dotenv import find_dotenv, load_dotenv

env_path = find_dotenv()
load_dotenv(env_path)

public: bool = False
prefix = os.getenv("PREFIXES", "!").split(",")
namedb = os.getenv("NAMEDB", "db.sqlite3")
owner = os.getenv("OWNER", "").split(",")
bot_name = os.getenv("BOT_NAME", "Shiro Bot")
