from py_yt import Search

from bot.lib import texts

try:
    from bot.lib.scrape import YTDL
except ImportError:
    YTDL = None


async def execx(client, m, text, command, **kwargs):
    try:
        if not text:
            return await m.reply(texts.need("a song title to search~"))
        yts = Search(text, limit=1)
        results = await yts.next()
        if not results["result"]:
            await m.reply(f"Couldn't find that video~ {texts.SAD}")
            await m.react("❌")
            return
        result = results["result"][0]
        url = result["link"]
        title = result.get("title", "Unknown")
        channel = result.get("channel", {}).get("name", "Unknown")
        duration = result.get("duration", "Unknown")
        views = result.get("viewCount", {}).get("short", "Unknown")
        thumbs = result.get("thumbnails") or []
        thumbnail = thumbs[0].get("url", "").split("&rs")[0] if thumbs else ""

        await m.react("⏳")
        info_text = f"🎵 *Title:* {title}\n"
        info_text += f"📺 *Channel:* {channel}\n"
        if duration != "Unknown":
            info_text += f"⏱️ *Duration:* {duration}\n"
        if views != "Unknown":
            info_text += f"👁️ *Views:* {views}\n"
        info_text += f"🔗 *Link:* {url}"

        if thumbnail:
            await client.send_image(
                m.chat, thumbnail, caption=info_text, quoted=m.message
            )
        else:
            await m.reply(info_text)

        if YTDL is None:
            await m.reply(
                f"Sorry~ audio download isn't available right now {texts.SAD}"
            )
            await m.react("❌")
            return

        yt = YTDL()
        audio_url = await yt.download(url, "128k")
        await client.send_audio(
            m.chat, audio_url.get("downloadUrl"), quoted=m.message
        )
        await m.react("✅")
    except Exception as e:
        await m.reply(texts.err(e))


plugin = {
    "name": "Play YouTube",
    "command": "play",
    "exec": execx,
    "category": "downloader",
}
