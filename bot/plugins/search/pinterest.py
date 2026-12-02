import random

from neonize.ext.interactive_message import (
    ButtonMessage,
    CarouselMessage,
)

from bot.lib import texts
from bot.lib.scrape import pins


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
        valid = [d for d in search_pins if d["image"].endswith(("jpg", "png", "jpeg"))][
            :10
        ]
        if not valid:
            await m.react("❌")
            return await m.reply(f"Aw~ couldn't find any photos {texts.SAD}")

        await m.react("⏳")
        carousel = CarouselMessage().set_body(f"Here you go~ {texts.HAPPY}")
        for data in valid:
            card = (
                ButtonMessage()
                .set_title("Pinterest")
                .set_body(f"*Uploaded by:* {data['upload_by']}")
                .set_footer("Pinterest")
                .set_image(data["image"])
                .add_url("Source", data["source"])
            )
            carousel.add_card(await card.to_acard(client))
        msg = await carousel.prepare_asend(client)
        await client.send_message(m.chat, msg)
        await m.react("✅")
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Pinterest Search",
    "category": "search",
    "command": "pinterest",
    "alias": ["pins", "pin-search", "pinterest-search", "pin-s"],
    "exec": execx,
}
