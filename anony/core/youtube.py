import asyncio
import logging
import os
import re
from typing import Union

import aiohttp
import yt_dlp
from py_yt import Playlist, VideosSearch
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message

API_URL = os.environ.get("SHRUTI_API_URL", "https://api.shrutibots.in").rstrip("/")

# Get your own API key from Telegram bot @SHRUTIAPIBOT and set SHRUTI_API_KEY
API_KEY = os.environ.get("SHRUTI_API_KEY", "ShrutiBotsh2jcm4QdSPD4etzslKWd")

DOWNLOAD_DIR = "downloads"

LOGGER = logging.getLogger(__name__)

VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})")


def time_to_seconds(time):
    return sum(int(x) * 60**i for i, x in enumerate(reversed(str(time).split(":"))))


def get_video_id(link: str) -> Union[str, None]:
    """Return the video id from any YouTube link, or the id itself."""
    match = VIDEO_ID.search(link)
    if match:
        return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{3,}", link):
        return link
    return None


async def _download(link: str, kind: str, ext: str, timeout: int) -> Union[str, None]:
    video_id = get_video_id(link)
    if not video_id:
        return None

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.{ext}")
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        return file_path

    # Download into a temporary file so a half file is never played
    temp_path = f"{file_path}.{id(asyncio.current_task())}.part"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{API_URL}/download",
                params={"url": video_id, "type": kind, "api_key": API_KEY},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                if resp.status != 200:
                    LOGGER.error("Download API returned %s for %s", resp.status, video_id)
                    return None
                with open(temp_path, "wb") as f:
                    async for chunk in resp.content.iter_chunked(131072):
                        f.write(chunk)

        if os.path.getsize(temp_path) == 0:
            LOGGER.error("Download API sent an empty file for %s", video_id)
            return None
        os.replace(temp_path, file_path)
        return file_path
    except Exception as e:
        # Only the error type: the message can contain the URL with the API key
        LOGGER.error("Download failed for %s: %s", video_id, type(e).__name__)
        return None
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


async def download_song(link: str) -> Union[str, None]:
    return await _download(link, "audio", "mp3", 300)


async def download_video(link: str) -> Union[str, None]:
    return await _download(link, "video", "mp4", 600)


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:youtube\.com|youtu\.be)"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

    def _clean(self, link: str, videoid: Union[bool, str] = None) -> str:
        if videoid:
            link = self.base + link
        return link.split("&")[0]

    async def _search(self, query: str, limit: int = 1) -> list:
        try:
            results = await VideosSearch(query, limit=limit).next()
            return results.get("result") or []
        except Exception as e:
            LOGGER.error("YouTube search failed: %s", e)
            return []

    async def _first(self, link: str, videoid: Union[bool, str] = None) -> dict:
        results = await self._search(self._clean(link, videoid))
        if not results:
            raise ValueError("No YouTube result found")
        return results[0]

    @staticmethod
    def _thumb(result: dict) -> str:
        return result["thumbnails"][0]["url"].split("?")[0]

    async def exists(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        return bool(re.search(self.regex, link))

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        for message in messages:
            text = message.text or message.caption
            for entity in message.entities or message.caption_entities or []:
                if entity.type == MessageEntityType.TEXT_LINK:
                    return entity.url
                if entity.type == MessageEntityType.URL and text:
                    # Telegram offsets are counted in UTF-16 units (emoji = 2)
                    raw = text.encode("utf-16-le")
                    start = entity.offset * 2
                    end = start + entity.length * 2
                    return str(raw[start:end], "utf-16-le")
        return None

    async def details(self, link: str, videoid: Union[bool, str] = None):
        result = await self._first(link, videoid)
        duration_min = result.get("duration")
        duration_sec = time_to_seconds(duration_min) if duration_min else 0
        return (
            result["title"],
            duration_min,
            duration_sec,
            self._thumb(result),
            result["id"],
        )

    async def title(self, link: str, videoid: Union[bool, str] = None):
        results = await self._search(self._clean(link, videoid))
        return results[0]["title"] if results else None

    async def duration(self, link: str, videoid: Union[bool, str] = None):
        results = await self._search(self._clean(link, videoid))
        return results[0].get("duration") if results else None

    async def thumbnail(self, link: str, videoid: Union[bool, str] = None):
        results = await self._search(self._clean(link, videoid))
        return self._thumb(results[0]) if results else None

    async def video(self, link: str, videoid: Union[bool, str] = None):
        downloaded_file = await download_video(self._clean(link, videoid))
        if downloaded_file:
            return 1, downloaded_file
        return 0, "Video download failed"

    async def playlist(self, link, limit, user_id, videoid: Union[bool, str] = None):
        if videoid:
            link = self.listbase + link
        link = link.split("&")[0]
        try:
            plist = await Playlist.get(link)
        except Exception as e:
            LOGGER.error("Playlist fetch failed: %s", e)
            return []
        videos = plist.get("videos") or []
        return [data["id"] for data in videos[:limit] if data and data.get("id")]

    async def track(self, link: str, videoid: Union[bool, str] = None):
        result = await self._first(link, videoid)
        track_details = {
            "title": result["title"],
            "link": result["link"],
            "vidid": result["id"],
            "duration_min": result.get("duration"),
            "thumb": self._thumb(result),
        }
        return track_details, result["id"]

    async def formats(self, link: str, videoid: Union[bool, str] = None):
        link = self._clean(link, videoid)

        def extract():
            with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
                return ydl.extract_info(link, download=False)

        info = await asyncio.to_thread(extract)
        formats_available = []
        for item in info.get("formats") or []:
            if not item.get("format") or "dash" in item["format"].lower():
                continue
            formats_available.append(
                {
                    "format": item["format"],
                    "filesize": item.get("filesize"),
                    "format_id": item.get("format_id"),
                    "ext": item.get("ext"),
                    "format_note": item.get("format_note"),
                    "yturl": link,
                }
            )
        return formats_available, link

    async def slider(self, link: str, query_type: int, videoid: Union[bool, str] = None):
        results = await self._search(self._clean(link, videoid), limit=10)
        if not results:
            raise ValueError("No YouTube result found")
        result = results[query_type % len(results)]
        return (
            result["title"],
            result.get("duration"),
            self._thumb(result),
            result["id"],
        )

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
    ) -> tuple:
        if videoid:
            link = self.base + link
        downloader = download_video if video else download_song
        downloaded_file = await downloader(link)
        if downloaded_file:
            return downloaded_file, True
        return None, False


YouTube = YouTubeAPI()
