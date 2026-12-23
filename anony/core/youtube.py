# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import re
import yt_dlp
import random
import asyncio
import aiohttp
from pathlib import Path

from py_yt import Playlist, VideosSearch

from anony import config, logger
from anony.helpers import Track, utils


class DummyLogger:
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass

class YouTube:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.cookies = []
        self.checked = False
        self.cookie_dir = "anony/cookies"
        self.warned = False
        self.regex = re.compile(
            r"(https?://)?(www\.|m\.|music\.)?"
            r"(youtube\.com/(watch\?v=|shorts/|playlist\?list=)|youtu\.be/)"
            r"([A-Za-z0-9_-]{11}|PL[A-Za-z0-9_-]+)([&?][^\s]*)?"
        )
        self.iregex = re.compile(
            r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)"
            r"(?!/(watch\?v=[A-Za-z0-9_-]{11}|shorts/[A-Za-z0-9_-]{11}"
            r"|playlist\?list=PL[A-Za-z0-9_-]+|[A-Za-z0-9_-]{11}))\S*"
        )

    def get_cookies(self):
        if not self.checked:
            for file in os.listdir(self.cookie_dir):
                if file.endswith(".txt"):
                    self.cookies.append(f"{self.cookie_dir}/{file}")
            self.checked = True
        if not self.cookies:
            if not self.warned:
                self.warned = True
                logger.warning("Cookies are missing; downloads might fail.")
            return None
        return random.choice(self.cookies)

    async def save_cookies(self, urls: list[str]) -> None:
        logger.info("Saving cookies from urls...")
        async with aiohttp.ClientSession() as session:
            for url in urls:
                name = url.split("/")[-1]
                link = "https://batbin.me/raw/" + name
                async with session.get(link) as resp:
                    resp.raise_for_status()
                    with open(f"{self.cookie_dir}/{name}.txt", "wb") as fw:
                        fw.write(await resp.read())
        logger.info(f"Cookies saved in {self.cookie_dir}.")

    def valid(self, url: str) -> bool:
        return bool(re.match(self.regex, url))

    def invalid(self, url: str) -> bool:
        return bool(re.match(self.iregex, url))

    def _track(self, data: dict, **extra) -> Track | None:
        """Build a Track from a search/playlist result; None if unplayable."""
        video_id, duration = data.get("id"), data.get("duration")
        if not video_id or not duration:  # private, deleted, live or upcoming
            return None
        thumbs = data.get("thumbnails") or [{}]
        thumb = thumbs[-1].get("url") or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        return Track(
            id=video_id,
            channel_name=(data.get("channel") or {}).get("name") or "",
            duration=duration,
            duration_sec=utils.to_seconds(duration),
            title=(data.get("title") or "Unknown")[:25],
            thumbnail=thumb.split("?")[0],
            url=(data.get("link") or self.base + video_id).split("&list=")[0],
            **extra,
        )

    async def search(self, query: str, m_id: int, video: bool = False) -> Track | None:
        try:
            _search = VideosSearch(query, limit=1, with_live=False)
            results = await _search.next()
            if not results or not results["result"]:
                return None
            return self._track(
                results["result"][0],
                message_id=m_id,
                view_count=(results["result"][0].get("viewCount") or {}).get("short"),
                video=video,
            )
        except Exception as ex:
            logger.warning("Search failed: %s", ex)
            return None

    async def playlist(self, limit: int, user: str, url: str, video: bool) -> list[Track]:
        try:
            plist = await Playlist.get(url)
            entries = plist["videos"]
        except Exception as ex:
            logger.warning("Playlist fetch failed: %s", ex)
            return []

        tracks = []
        for data in entries:
            if len(tracks) >= limit:
                break
            try:
                track = self._track(data, user=user, view_count="", video=video)
            except Exception:
                continue  # one bad entry must not drop the rest
            if track:
                tracks.append(track)
        return tracks

    async def related(self, last: Track, exclude, max_sec: int) -> Track | None:
        """Pick the next song from YouTube's mix for the given video."""
        opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": True,
            "playlistend": 25,
            "cookiefile": self.get_cookies(),
            "logger": DummyLogger(),
        }

        def _extract():
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(
                    f"{self.base}{last.id}&list=RD{last.id}", download=False
                )

        try:
            info = await asyncio.to_thread(_extract)
        except Exception as ex:
            logger.warning("Autoplay mix lookup failed: %s", ex)
            info = {}

        for data in info.get("entries") or []:
            seconds = int(data.get("duration") or 0)
            if data.get("id") in exclude or not 0 < seconds <= max_sec:
                continue
            m, s = divmod(seconds, 60)
            h, m = divmod(m, 60)
            return Track(
                id=data["id"],
                channel_name=data.get("channel") or data.get("uploader") or "YouTube",
                duration=f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}",
                duration_sec=seconds,
                title=(data.get("title") or "Unknown")[:25],
                thumbnail=f"https://i.ytimg.com/vi/{data['id']}/hqdefault.jpg",
                url=self.base + data["id"],
            )

        # Mix unavailable (YouTube often blocks server IPs): use normal search
        try:
            query = f"{last.channel_name or last.title} songs"
            results = await VideosSearch(query, limit=20, with_live=False).next()
            entries = results["result"]
        except Exception as ex:
            logger.warning("Autoplay search failed: %s", ex)
            return None

        for data in entries:
            if data.get("id") in exclude:
                continue
            try:
                track = self._track(data, view_count="")
            except Exception:
                continue
            if track and track.duration_sec <= max_sec:
                return track
        logger.warning("Autoplay found no song after %s", last.id)
        return None

    async def api_download(self, video_id: str, video: bool, filename: str) -> str | None:
        if not config.API_KEY:
            return None

        temp = f"{filename}.{id(asyncio.current_task())}.part"
        params = {
            "url": video_id,
            "type": "video" if video else "audio",
            "api_key": config.API_KEY,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{config.API_URL}/download",
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=600 if video else 300),
                ) as resp:
                    if resp.status != 200 or resp.content_type == "application/json":
                        logger.warning("Download API failed with status %s", resp.status)
                        return None
                    with open(temp, "wb") as fw:
                        async for chunk in resp.content.iter_chunked(131072):
                            fw.write(chunk)
            if not os.path.getsize(temp):
                return None
            os.replace(temp, filename)
            return filename
        except Exception as ex:
            # Only the error type: the message can contain the API key
            logger.warning("Download API error: %s", type(ex).__name__)
            return None
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    async def download(self, video_id: str, video: bool = False) -> str | None:
        url = self.base + video_id
        ext = "mp4" if video else "webm"
        filename = f"downloads/{video_id}.{ext}"

        if Path(filename).exists():
            return filename

        if await self.api_download(video_id, video, filename):
            return filename

        cookie = self.get_cookies()
        base_opts = {
            "outtmpl": "downloads/%(id)s.%(ext)s",
            "quiet": True,
            "noplaylist": True,
            "geo_bypass": True,
            "no_warnings": True,
            "overwrites": False,
            "logger": DummyLogger(),
            "nocheckcertificate": True,
            "cookiefile": cookie,
            "remote_components": ["ejs:github"],
        }

        if video:
            ydl_opts = {
                **base_opts,
                "format": (
                    "bestvideo[height<=?720][width<=?1280][ext=mp4]+bestaudio"
                    "/bestvideo[height<=?720][width<=?1280]+bestaudio"
                    "/best[height<=?720]"
                ),
                "merge_output_format": "mp4",
            }
        else:
            ydl_opts = {
                **base_opts,
                "format": "bestaudio[ext=webm][acodec=opus]/bestaudio/best",
            }

        def _download():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                try:
                    info = ydl.extract_info(url, download=True)
                    # fallback formats can have another extension than `filename`
                    done = info.get("requested_downloads") or [{}]
                    path = done[0].get("filepath") or ydl.prepare_filename(info)
                except Exception as ex:
                    logger.warning("Download failed: %s", ex)
                    return None
            return path if Path(path).exists() else None

        return await asyncio.to_thread(_download)
