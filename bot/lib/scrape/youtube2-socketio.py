#####################
# Youtube downloader using metube ( private server )
# Supported format mp4, mp3, opus, aac, flac, opus
#####################
from bot import config
import socketio
import httpx
import json
import re
import urllib.parse
import time


def ytdl(yt_url: str, format_type: str = "mp3"):
    BASE = config.metube_url
    DOWNLOAD_BASE = f"{BASE}/download"
    UA = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36"

    def sanitize(name):
        return re.sub(r'[\/:*?"<>|]', "", name).strip()

    result_data = {}
    error_occurred = None

    sio = socketio.Client(logger=False, engineio_logger=False)

    @sio.event
    def connect():
        try:
            headers = {"User-Agent": UA, "Origin": BASE, "Referer": f"{BASE}/"}
            payload = {
                "url": yt_url,
                "quality": "best",
                "format": format_type,
                "auto_start": True,
            }
            response = httpx.post(
                f"{BASE}/add", json=payload, headers=headers, timeout=30
            )
            response.raise_for_status()
        except Exception as e:
            nonlocal error_occurred
            error_occurred = e
            sio.disconnect()

    @sio.on("updated")
    def on_updated(payload):
        if isinstance(payload, dict) and "percent" in payload:
            pass

    @sio.on("completed")
    def on_completed(raw):
        try:
            nonlocal result_data
            payload = json.loads(raw) if isinstance(raw, str) else raw
            filename = (
                payload.get("filename")
                or f"{payload.get('title')}.{payload.get('format')}"
            )

            clean = sanitize(filename)
            download_url = f"{DOWNLOAD_BASE}/{urllib.parse.quote(clean)}"

            result_data = {
                "title": payload.get("title"),
                "filename": clean,
                "download_url": download_url,
                "format": payload.get("format"),
            }
        except Exception as e:
            nonlocal error_occurred
            error_occurred = e
        finally:
            sio.disconnect()

    @sio.event
    def connect_error(data):
        nonlocal error_occurred
        error_occurred = Exception(f"Connection Error: {data}")

    try:
        sio.connect(
            BASE, socketio_path="/socket.io", transports=["websocket"], wait=False
        )

        start_time = time.time()
        timeout = 120
        while sio.connected and not result_data and not error_occurred:
            time.sleep(0.5)
            if time.time() - start_time > timeout:
                raise TimeoutError("Proses melebihi batas waktu 2 menit.")

        if error_occurred:
            raise error_occurred

        if not result_data:
            raise RuntimeError("Koneksi terputus sebelum mendapatkan hasil.")

        return result_data

    except Exception as e:
        raise e
    finally:
        if sio.connected:
            sio.disconnect()
