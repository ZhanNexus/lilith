import asyncio
import random
from urllib.parse import urlsplit

import httpx
from neonize.ext.interactive_message import CarouselMessage

from bot.lib import texts
from bot.lib.scrape import pins

IMAGE_EXTS = (".jpg", ".jpeg", ".png")
MAX_CARDS = 10
CAPTION_MAX = 60


def _is_image_url(url: str) -> bool:
    return urlsplit(url).path.lower().endswith(IMAGE_EXTS)


def _build_card(data: dict) -> dict:
    title = (
        (data.get("caption") or "").strip()[:CAPTION_MAX]
        or "Pinterest"
    )

    source = data.get("source", "")
    upload_by = data.get("upload_by", "-")

    buttons = []

    if source:
        buttons.append({
            "name": "cta_url",
            "buttonParamsJSON": (
                '{"display_text":"Source",'
                f'"url":"{source}",'
                '"merchant_url":"https://www.pinterest.com"}'
            ),
        })

    return {
        "title": title,
        "card_body": f"*Uploaded by:* {upload_by}",
        "card_footer": "Pinterest",
        "image_url": data["image"],
        "buttons": buttons,
    }


async def execx(client, m, text, **kwargs):
    try:
        if not text:
            return await m.reply(
                f"What kind of photos should I search for? {texts.THINK}"
            )

        results = await pins(text, limit=20)

        candidates = [
            d for d in results
            if _is_image_url(d.get("image", ""))
        ]

        if not candidates:
            return await m.reply(
                f"Aw~ couldn't find any photos {texts.SAD}"
            )

        random.shuffle(candidates)

        await m.react("🔎")
        await m.react("⏳")

        # Validasi image URL agar card yang gagal tidak ikut dikirim.
        pool = candidates[: MAX_CARDS * 2]

        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=20,
        ) as http:

            async def check_image(data: dict) -> bool:
                try:
                    resp = await http.get(data["image"])
                    resp.raise_for_status()

                    content_type = resp.headers.get(
                        "content-type", ""
                    ).lower()

                    return content_type.startswith("image/")

                except Exception:
                    return False

            checks = await asyncio.gather(
                *(check_image(d) for d in pool),
                return_exceptions=True,
            )

        valid_candidates = [
            data
            for data, valid in zip(pool, checks)
            if valid is True
        ][:MAX_CARDS]

        if not valid_candidates:
            await m.react("❌")
            return await m.reply(
                f"Aw~ couldn't load the photos {texts.SAD}"
            )

        cards = [
            _build_card(data)
            for data in valid_candidates
        ]

        carousel = (
            CarouselMessage()
            .set_body(f"Here you go~ {texts.HAPPY}")
            .set_footer("Pinterest")
            .add_card(cards)
        )

        await client.send_message(
            m.chat,
            await carousel.prepare_asend(client),
        )

        await m.react("✅")

    except Exception as e:
        await m.react("❌")
        await m.reply(texts.err(e))


plugin = {
    "name": "Pinterest Search",
    "category": "search",
    "command": "pinterest",
    "alias": [
        "pins",
        "pin-search",
        "pinterest-search",
        "pin-s",
    ],
    "exec": execx,
}
