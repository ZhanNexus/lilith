import time
from ollama import AsyncClient as OllamaClient
from . import config

ollama = OllamaClient(
    host="https://ollama.com",
    headers={"Authorization": "Bearer " + config.apikeys["ollama"]},
)


class Uptime:
    start = time.time()

    @classmethod
    def seconds(cls):
        return time.time() - cls.start

    @classmethod
    def human(cls):
        s = int(cls.seconds())
        m, s = divmod(s, 60)
        h, m = divmod(m, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"
