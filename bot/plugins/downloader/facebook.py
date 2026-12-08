import httpx

from bot.config import RYZUMI_API_URL
from bot.lib import texts


async def execute(client, m, text, **kwargs):
    try:
        if not text:
            return await m.reply(f"Where's the Facebook link? {texts.THINK}")

        async with httpx.AsyncClient() as hclient:
            response = await hclient.get(RYZUMI_API_URL+"/api/downloader/facebook", params={"url": text})
            data = response.json()

        link = data["result"]["media"]["all"][0]["downloadUrl"]
        await client.send_video(m.chat, link, quoted=m.message)
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Facebook Download",
    "command": "facebook",
    "alias": ["fb", "fesnuk", "fbdl"],
    "category": "downloader",
    "exec": execute,
}
