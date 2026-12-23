# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import os
import asyncio
import aiohttp
from PIL import (Image, ImageDraw, ImageEnhance,
                 ImageFilter, ImageFont, ImageOps)

from anony import config
from anony.helpers import Track


class Thumbnail:
    def __init__(self):
        self.fill = (255, 255, 255)
        self.grey = (185, 185, 185)
        self.font1 = ImageFont.truetype("anony/helpers/Raleway-Bold.ttf", 34)
        self.font2 = ImageFont.truetype("anony/helpers/Inter-Light.ttf", 26)
        self.session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        self.session = aiohttp.ClientSession()

    async def close(self) -> None:
        await self.session.close()

    async def save_thumb(self, output_path: str, url: str) -> str:
        async with self.session.get(url) as resp:
            resp.raise_for_status()
            with open(output_path, "wb") as f:
                f.write(await resp.read())
        return output_path

    def fit_text(self, draw, text: str, font, width: int) -> str:
        if draw.textlength(text, font=font) <= width:
            return text
        while text and draw.textlength(text + "…", font=font) > width:
            text = text[:-1]
        return text + "…"

    def render(self, source: str, song: Track, output: str) -> str:
        """Draw a music player style card."""
        thumb = Image.open(source).convert("RGB")
        back = ImageOps.fit(thumb, (1280, 720), Image.Resampling.LANCZOS)
        back = back.filter(ImageFilter.GaussianBlur(35))
        image = ImageEnhance.Brightness(back).enhance(0.35)
        draw = ImageDraw.Draw(image)

        art = ImageOps.fit(thumb, (520, 520), Image.Resampling.LANCZOS)
        mask = Image.new("L", art.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 519, 519), radius=30, fill=255)
        image.paste(art, (70, 100), mask)

        title = self.fit_text(draw, song.title or "Unknown", self.font1, 420)
        draw.text((660, 140), title, font=self.font1, fill=self.fill)
        channel = self.fit_text(draw, song.channel_name or "YouTube", self.font2, 420)
        draw.text((660, 190), channel, font=self.font2, fill=self.grey)
        for x in (1125, 1190):
            draw.ellipse((x - 24, 146, x + 24, 194), fill=(110, 110, 110))
        draw.regular_polygon((1125, 170, 14), 5, fill=self.fill)
        for y in (158, 170, 182):
            draw.ellipse((1187, y - 3, 1193, y + 3), fill=self.fill)

        draw.rounded_rectangle((660, 258, 1210, 270), 6, fill=(120, 120, 120))
        draw.rounded_rectangle((660, 258, 690, 270), 6, fill=self.fill)
        draw.text((660, 285), "0:01", font=self.font2, fill=self.grey)
        draw.text((1210, 285), song.duration, font=self.font2, fill=self.grey, anchor="ra")

        # previous, pause, next
        for x in (750, 790):
            draw.polygon([(x, 410), (x + 40, 385), (x + 40, 435)], fill=self.fill)
        for x in (910, 948):
            draw.rounded_rectangle((x, 375, x + 22, 445), 5, fill=self.fill)
        for x in (1050, 1090):
            draw.polygon([(x, 385), (x + 40, 410), (x, 435)], fill=self.fill)

        # volume
        draw.polygon([(660, 522), (672, 522), (688, 508), (688, 548), (672, 534), (660, 534)], fill=self.grey)
        draw.rounded_rectangle((710, 522, 1155, 534), 6, fill=self.fill)
        for r in (10, 19):
            draw.arc((1175 - r, 528 - r, 1175 + r, 528 + r), -50, 50, fill=self.grey, width=4)

        # lyrics and list icons
        draw.rounded_rectangle((790, 590, 838, 624), 8, outline=self.grey, width=4)
        draw.polygon([(802, 624), (816, 624), (802, 638)], fill=self.grey)
        for y in (594, 608, 622):
            draw.ellipse((1030, y, 1037, y + 7), fill=self.grey)
            draw.line((1048, y + 3, 1092, y + 3), fill=self.grey, width=5)

        image.save(output)
        return output

    async def generate(self, song: Track) -> str:
        try:
            temp = f"cache/temp_{song.id}.jpg"
            output = f"cache/{song.id}.png"
            if os.path.exists(output):
                return output

            url = song.thumbnail or f"https://i.ytimg.com/vi/{song.id}/hqdefault.jpg"
            await self.save_thumb(temp, url)
            await asyncio.to_thread(self.render, temp, song, output)
            try:
                os.remove(temp)
            except OSError:
                pass
            return output
        except Exception:
            return config.DEFAULT_THUMB
