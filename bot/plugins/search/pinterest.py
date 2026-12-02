import asyncio
import random

import httpx
from neonize.ext.interactive_message import (
    ButtonMessage,
    CarouselMessage,
)

from bot.lib import texts
from bot.lib.scrape import pins


async def _build_card(http_client: httpx.AsyncClient, client, data: dict):
    resp = await http_client.get(data["image"])
    resp.raise_for_status()
    title = (data.get("caption") or "Pinterest").strip()[:60] or "Pinterest"
    card = (
        ButtonMessage()
        .set_title(title)
        .set_body(f"*Uploaded by:* {data['upload_by']}")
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
        search_pins = await pins(text, limit=20)
        if not search_pins:
            return await m.reply(f"Aw~ couldn't find any photos {texts.SAD}")

        random.shuffle(search_pins)
        await m.react("🔎")
        valid = [
            d
            for d in search_pins
            if d["image"].lower().split("?")[0].endswith(("jpg", "png", "jpeg"))
        ][:10]
        if not valid:
            await m.react("❌")
            return await m.reply(f"Aw~ couldn't find any photos {texts.SAD}")

        await m.react("⏳")
        async with httpx.AsyncClient(follow_redirects=True, timeout=20) as http_client:
            built = await asyncio.gather(
                *(_build_card(http_client, client, data) for data in valid),
                return_exceptions=True,
            )

        cards = [c for c in built if not isinstance(c, Exception)]
        if not cards:
            await m.react("❌")
            return await m.reply(f"Aw~ couldn't load the photos {texts.SAD}")

        carousel = (
            CarouselMessage()
            .set_body(f"Here you go~ {texts.HAPPY}")
            .set_footer("Pinterest")
            .add_card(cards)
        )
        msg = await carousel.prepare_asend(client)
        await client.send_message(m.chat, msg)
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
