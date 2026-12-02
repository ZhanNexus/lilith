import asyncio
import random
from urllib.parse import urlsplit

import httpx
from neonize.ext.interactive_message import (
    ButtonMessage,
    CarouselMessage,
)

from bot.lib import texts
from bot.lib.scrape import pins

IMAGE_EXTS = (".jpg", ".jpeg", ".png")
MAX_CARDS = 10
CAPTION_MAX = 60


def _is_image_url(url: str) -> bool:
    return urlsplit(url).path.lower().endswith(IMAGE_EXTS)


async def _build_card(http: httpx.AsyncClient, client, data: dict):
    resp = await http.get(data["image"])
    resp.raise_for_status()
    title = (data.get("caption") or "").strip()[:CAPTION_MAX] or "Pinterest"
    card = (
        ButtonMessage()
        .set_title(title)
        .set_body(f"*Uploaded by:* {data.get('upload_by', '-')}")
        .set_footer("Pinterest")
        .set_image(resp.content)
        .add_url("Source", data["source"])
    )
    return await card.to_acard(client)


async def execx(client, m, text, **kwargs):
    try:
        if not text:
            return await m.reply(
                f"What kind of photos should I search for? {texts.THINK}"
            )

        results = await pins(text, limit=20)
        candidates = [d for d in results if _is_image_url(d.get("image", ""))]
        if not candidates:
            return await m.reply(f"Aw~ couldn't find any photos {texts.SAD}")

        random.shuffle(candidates)
        await m.react("🔎")
        await m.react("⏳")

        # Ambil lebih banyak kandidat, karena sebagian bisa gagal di-download.
        pool = candidates[: MAX_CARDS * 2]
        async with httpx.AsyncClient(follow_redirects=True, timeout=20) as http:
            built = await asyncio.gather(
                *(_build_card(http, client, d) for d in pool),
                return_exceptions=True,
            )

        cards = [c for c in built if not isinstance(c, BaseException)][:MAX_CARDS]
        if not cards:
            await m.react("❌")
            return await m.reply(f"Aw~ couldn't load the photos {texts.SAD}")

        carousel = (
            CarouselMessage()
            .set_body(f"Here you go~ {texts.HAPPY}")
            .set_footer("Pinterest")
            .add_card(cards)
        )
        await client.send_message(m.chat, await carousel.prepare_asend(client))
        await m.react("✅")
    except Exception as e:
        await m.react("❌")
        await m.reply(texts.err(e))


plugin = {
    "name": "Pinterest Search",
    "category": "search",
    "command": "pinterest",
    "alias": ["pins", "pin-search", "pinterest-search", "pin-s"],
    "exec": execx,
}