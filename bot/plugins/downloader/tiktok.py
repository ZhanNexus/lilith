import asyncio
import urllib.parse

import requests

from bot.lib import texts


def _fetch_tiktok(url: str) -> dict:
    resp = requests.get(
        f"https://tikwm.com/api/?url={urllib.parse.quote(url)}",
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


async def execute(client, m, text, **kwargs):
    if not text:
        return await m.reply(f"Where's the TikTok link? {texts.THINK}")

    await m.react("⏳")

    try:
        res = await asyncio.to_thread(_fetch_tiktok, text)
        response = res.get("data") or {}

        if response.get("images"):
            if len(response["images"]) == 1:
                await client.send_image(m.chat, response["images"][0])
            elif len(response["images"]) > 1:
                await client.send_album(m.chat, response["images"])
            await m.react("✅")

        # If content is a video
        elif response.get("play"):
            await client.send_video(m.chat, response["play"])
            await m.react("✅")

        else:
            await m.reply(f"Couldn't find anything~ {texts.SAD}")
            await m.react("❌")

    except Exception as e:
        await m.reply(texts.err(e))
        await m.react("❌")


plugin = {
    "name": "TikTok Download",
    "command": "tiktok",
    "alias": ["tt", "tikdl"],
    "category": "Downloader",
    "exec": execute,
}
