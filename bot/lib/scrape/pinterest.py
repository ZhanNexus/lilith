import json
import re
import time
import urllib.parse
from typing import Any

import httpx

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/142.0.0.0 Safari/537.36"
)
BASE = "https://id.pinterest.com"


def is_pin(url: str) -> bool:
    if not url:
        return False
    patterns = [
        r"^https?:\/\/(?:www\.)?pinterest\.com\/pin\/[\w.-]+",
        r"^https?:\/\/(?:www\.)?pinterest\.[\w.]+\/pin\/[\w.-]+",
        r"^https?:\/\/(?:www\.)?pinterest\.(?:ca|co\.uk|com\.au|de|fr|id|es|mx|br|pt|jp|kr|nz|ru|at|be|ch|cl|dk|fi|gr|ie|nl|no|pl|pt|se|th|tr)\/pin\/[\w.-]+",
        r"^https?:\/\/pin\.it\/[\w.-]+",
        r"^https?:\/\/(?:www\.)?pinterest\.com\/amp\/pin\/[\w.-]+",
        r"^https?:\/\/(?:[a-z]{2}|www)\.pinterest\.com\/pin\/[\w.-]+",
        r"^https?:\/\/(?:www\.)?pinterest\.com\/pin\/[\d]+(?:\/)?$",
        r"^https?:\/\/(?:www\.)?pinterest\.[\w.]+\/pin\/[\d]+(?:\/)?$",
        r"^https?:\/\/(?:www\.)?pinterestcn\.com\/pin\/[\w.-]+",
        r"^https?:\/\/(?:www\.)?pinterest\.com\.[\w.]+\/pin\/[\w.-]+",
    ]
    url_lower = url.strip().lower()
    return any(re.match(pattern, url_lower) for pattern in patterns)


async def get_auth() -> tuple[str, str] | None:
    try:
        async with httpx.AsyncClient(
            follow_redirects=True, timeout=30, headers={"User-Agent": UA}
        ) as client:
            await client.get(f"{BASE}/")
            csrftoken = client.cookies.get("csrftoken")
            sess = client.cookies.get("_pinterest_sess")
            if csrftoken and sess:
                return csrftoken, f"csrftoken={csrftoken}; _pinterest_sess={sess}"
            print("Warning: Missing csrftoken or _pinterest_sess cookie.")
            return None
    except Exception as error:
        print(f"Error fetching Pinterest auth: {error}")
        return None


async def get_cookies() -> str | None:
    auth = await get_auth()
    return auth[1] if auth else None


async def pindl(pin_url: str) -> dict[str, Any] | None:
    try:
        auth = await get_auth()
        if not auth:
            print("Failed to retrieve auth cookies. Exiting.")
            return None
        csrftoken, cookies = auth

        if not is_pin(pin_url):
            print("URL is not a valid Pinterest pin.")
            return None

        pin_id = (
            pin_url.split("/pin/")[1].replace("/", "") if "/pin/" in pin_url else None
        )

        if not pin_id:
            async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
                response = await client.get(pin_url)
                final_url = str(response.url)
                pin_id = final_url.split("/pin/")[1].split("/")[0]

        url = "https://www.pinterest.com/resource/PinResource/get/"
        params = {
            "source_url": f"/pin/{pin_id}/",
            "data": json.dumps(
                {"options": {"field_set_key": "detailed", "id": pin_id}, "context": {}}
            ),
            "_": str(int(time.time() * 1000)),
        }

        headers = {
            "accept": "application/json, text/javascript, */*, q=0.01",
            "cookie": cookies,
            "referer": "https://www.pinterest.com/",
            "user-agent": UA,
            "x-app-version": "a9522f",
            "x-csrftoken": csrftoken,
            "x-pinterest-appstate": "active",
            "x-pinterest-pws-handler": "www/[username]/[slug].js",
            "x-pinterest-source-url": "/pin-resource/",
            "x-requested-with": "XMLHttpRequest",
        }

        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            response = await client.get(url, headers=headers, params=params)
            data = response.json()

        if not data.get("resource_response", {}).get("data"):
            print("Pin not found or no longer available.")
            return None

        pd = data["resource_response"]["data"]
        media_urls = []

        if pd.get("videos"):
            video_formats = list(pd["videos"]["video_list"].values())
            video_formats.sort(key=lambda x: x["width"], reverse=True)
            for video in video_formats:
                media_urls.append(
                    {
                        "type": "video",
                        "quality": f"{video['width']}x{video['height']}",
                        "url": video["url"],
                        "width": video["width"],
                        "height": video["height"],
                    }
                )

        if pd.get("images"):
            images = {
                "original": pd["images"].get("orig"),
                "large": pd["images"].get("736x"),
                "medium": pd["images"].get("474x"),
                "small": pd["images"].get("236x"),
                "thumbnail": pd["images"].get("170x"),
            }
            for quality, image in images.items():
                if image:
                    media_urls.append(
                        {
                            "type": "image",
                            "quality": quality,
                            "url": image["url"],
                            "width": image.get("width"),
                            "height": image.get("height"),
                        }
                    )

        return {
            "id": pd["id"],
            "title": pd.get("title", ""),
            "description": pd.get("description", ""),
            "media": media_urls,
        }

    except Exception as error:
        print(f"Error: {error}")
        return None


async def _search_link_header(query: str, limit: int = 20) -> list[dict[str, Any]]:
    try:
        data_param = urllib.parse.quote(json.dumps({"options": {"query": query}}))
        url = (
            "https://www.pinterest.com/resource/BaseSearchResource/get/"
            f"?data={data_param}"
        )
        headers = {
            "screen-dpr": "4",
            "x-pinterest-pws-handler": "www/search/[scope].js",
        }
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            response = await client.head(url, headers=headers)
        if not response.is_success:
            return []
        link = response.headers.get("Link")
        if not link:
            return []
        urls = re.findall(r"<(.*?)>", link)
        return [
            {
                "upload_by": "unknown",
                "fullname": "",
                "followers": 0,
                "caption": "",
                "image": img_url,
                "source": img_url,
            }
            for img_url in urls[:limit]
        ]
    except Exception as error:
        print(f"Fallback Pinterest search error: {error}")
        return []


async def pinterest(query: str, limit: int = 20) -> list[dict[str, Any]]:
    try:
        auth = await get_auth()
        if not auth:
            print("Failed to retrieve auth cookies; trying fallback search.")
            return await _search_link_header(query, limit)

        csrftoken, cookie_header = auth
        source_url = f"/search/pins/?q={urllib.parse.quote(query)}"
        headers = {
            "Accept": "application/json, text/javascript, */*, q=0.01",
            "User-Agent": UA,
            "X-Requested-With": "XMLHttpRequest",
            "X-CSRFToken": csrftoken,
            "X-Pinterest-Source-Url": source_url,
            "Cookie": cookie_header,
        }

        container: list[dict[str, Any]] = []
        bookmark: str | None = None

        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            for _ in range(5):
                if len(container) >= limit:
                    break

                post_data = {
                    "options": {
                        "query": query,
                        "scope": "pins",
                        "bookmarks": [bookmark] if bookmark else [],
                    },
                    "context": {},
                }
                response = await client.post(
                    f"{BASE}/resource/BaseSearchResource/get/",
                    data={
                        "source_url": source_url,
                        "data": json.dumps(post_data),
                    },
                    headers=headers,
                )
                response.raise_for_status()
                resp_json = response.json()

                resource_resp = resp_json.get("resource_response") or {}
                results = (resource_resp.get("data") or {}).get("results") or []
                if not results:
                    break

                for result in results:
                    if len(container) >= limit:
                        break
                    images = result.get("images") or {}
                    orig_img = (images.get("orig") or {}).get("url")
                    img = (images.get("736x") or {}).get("url") or orig_img
                    if not img:
                        continue

                    pinner = result.get("pinner") or {}
                    pid = str(result.get("id", ""))
                    source = (
                        f"https://id.pinterest.com/pin/{pid}"
                        if pid.isdigit()
                        else (orig_img or img)
                    )
                    container.append(
                        {
                            "upload_by": pinner.get("username", "unknown"),
                            "fullname": pinner.get("full_name", ""),
                            "followers": pinner.get("follower_count", 0),
                            "caption": result.get("grid_title", ""),
                            "image": img,
                            "source": source,
                        }
                    )

                bookmark = resource_resp.get("bookmark")
                if not bookmark:
                    break

        if container:
            return container[:limit]
        return await _search_link_header(query, limit)

    except Exception as error:
        print(f"Error: {error}")
        return await _search_link_header(query, limit)
