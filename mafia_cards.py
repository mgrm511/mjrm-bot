import asyncio
import io
import os
from typing import Iterable
import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROLE_META = {
    "mafia": {
        "title_ar": "المافيا (MAFIA)",
        "color": (220, 38, 38),
        "ability": "تصفية هدف واحد في الليل وتضليل المدينة.",
    },
    "detective": {
        "title_ar": "المحقق (DETECTIVE)",
        "color": (56, 189, 248),
        "ability": "فحص لاعب كل ليلة لكشف انتمائه للمافيا (+15 لكل مافيا).",
    },
    "doctor": {
        "title_ar": "الدكتور (DOCTOR)",
        "color": (16, 185, 129),
        "ability": "حماية لاعب في الليل من القتل (+25 لكل إنقاذ ناجح).",
    },
    "citizen": {
        "title_ar": "مواطن (CITIZEN)",
        "color": (234, 179, 8),
        "ability": "كشف الخداع بالمنطق والتصويت النهاري.",
    },
}


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


async def _fetch_avatar(avatar_url: str) -> Image.Image:
    timeout = aiohttp.ClientTimeout(total=8)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(avatar_url) as resp:
                if resp.status == 200:
                    return Image.open(io.BytesIO(await resp.read())).convert("RGBA")
    except Exception:
        pass
    return Image.new("RGBA", (256, 256), (30, 41, 59, 255))


def _mjrm_canvas(width: int, height: int, accent: tuple[int, int, int], server_name: str) -> Image.Image:
    bg = Image.new("RGBA", (width, height), (10, 14, 24, 255))
    draw = ImageDraw.Draw(bg)

    for y in range(height):
        ratio = y / max(1, height - 1)
        draw.line(
            [(0, y), (width, y)],
            fill=(int(10 + ratio * 18), int(14 + ratio * 24), int(24 + ratio * 42), 255),
        )

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((-130, -130, 420, 420), fill=(accent[0], accent[1], accent[2], 78))
    gdraw.ellipse((width - 370, height - 320, width + 160, height + 160), fill=(99, 102, 241, 55))
    bg = Image.alpha_composite(bg, glow.filter(ImageFilter.GaussianBlur(72)))

    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle(
        (20, 20, width - 20, height - 20),
        radius=26,
        outline=(accent[0], accent[1], accent[2], 225),
        width=3,
    )

    f_tag = _load_font(22, bold=True)
    draw.text((46, 36), "MJRM SERVER • MAFIA PRO", font=f_tag, fill=(226, 232, 240, 230))
    draw.text((width - 290, 36), server_name[:24], font=f_tag, fill=(148, 163, 184, 220))
    return bg


def _paste_circle_avatar(
    canvas: Image.Image,
    avatar: Image.Image,
    box: tuple[int, int, int, int],
    border_color: tuple[int, int, int],
) -> None:
    x0, y0, x1, y1 = box
    size = (x1 - x0, y1 - y0)
    av = avatar.resize(size, Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size[0], size[1]), fill=255)
    canvas.paste(av, (x0, y0), mask)
    ImageDraw.Draw(canvas).ellipse(
        (x0 - 3, y0 - 3, x1 + 3, y1 + 3),
        outline=(border_color[0], border_color[1], border_color[2], 255),
        width=5,
    )


def _render_role_card_sync(username: str, avatar_img: Image.Image, role: str, server_name: str) -> io.BytesIO:
    meta = ROLE_META.get(role, ROLE_META["citizen"])
    accent = meta["color"]
    canvas = _mjrm_canvas(940, 420, accent, server_name)
    draw = ImageDraw.Draw(canvas)

    _paste_circle_avatar(canvas, avatar_img, (54, 110, 294, 350), accent)

    f_name = _load_font(42, bold=True)
    f_role = _load_font(34, bold=True)
    f_desc = _load_font(24, bold=False)

    draw.text((334, 108), username[:24], font=f_name, fill=(248, 250, 252, 255))
    draw.rounded_rectangle(
        (334, 174, 770, 236),
        radius=14,
        fill=(accent[0], accent[1], accent[2], 65),
        outline=(accent[0], accent[1], accent[2], 240),
        width=2,
    )
    draw.text((354, 185), meta["title_ar"], font=f_role, fill=(255, 255, 255, 255))
    draw.text((334, 268), meta["ability"], font=f_desc, fill=(203, 213, 225, 245))

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="PNG", optimize=True)
    out.seek(0)
    return out


async def build_role_card(username: str, avatar_url: str, role: str, server_name: str) -> io.BytesIO:
    av = await _fetch_avatar(avatar_url)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _render_role_card_sync, username, av, role, server_name)


def _render_elimination_card_sync(
    username: str,
    avatar_img: Image.Image,
    reason: str,
    role_revealed: str,
    server_name: str,
) -> io.BytesIO:
    accent = (239, 68, 68)
    canvas = _mjrm_canvas(940, 420, accent, server_name)
    draw = ImageDraw.Draw(canvas)

    _paste_circle_avatar(canvas, avatar_img, (54, 110, 294, 350), accent)

    f_title = _load_font(42, bold=True)
    f_name = _load_font(34, bold=True)
    f_info = _load_font(25, bold=False)

    draw.text((334, 106), "إقصاء في المافيا", font=f_title, fill=(248, 113, 113, 255))
    draw.text((334, 166), username[:24], font=f_name, fill=(248, 250, 252, 255))
    draw.text((334, 226), f"السبب: {reason}", font=f_info, fill=(226, 232, 240, 240))
    draw.text(
        (334, 276),
        f"الدور: {ROLE_META.get(role_revealed, ROLE_META['citizen'])['title_ar']}",
        font=f_info,
        fill=(250, 204, 21, 255),
    )

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="PNG", optimize=True)
    out.seek(0)
    return out


async def build_elimination_card(
    username: str,
    avatar_url: str,
    reason: str,
    role_revealed: str,
    server_name: str,
) -> io.BytesIO:
    av = await _fetch_avatar(avatar_url)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None, _render_elimination_card_sync, username, av, reason, role_revealed, server_name
    )


def _render_endgame_card_sync(
    winner_team: str,
    rows: list[tuple[str, str, bool, int]],
    mvp_line: str,
    server_name: str,
) -> io.BytesIO:
    is_mafia_win = winner_team == "mafia"
    accent = (220, 38, 38) if is_mafia_win else (16, 185, 129)
    height = max(390, 205 + len(rows) * 58)
    canvas = _mjrm_canvas(980, height, accent, server_name)
    draw = ImageDraw.Draw(canvas)

    f_head = _load_font(38, bold=True)
    f_mvp = _load_font(23, bold=False)
    f_row = _load_font(25, bold=True)

    banner = "🏆 انتصار المافيا" if is_mafia_win else "🏆 انتصار المدينة (محقق + دكتور + مواطن)"
    draw.text((46, 82), banner, font=f_head, fill=(255, 255, 255, 255))
    draw.text((46, 134), mvp_line[:95], font=f_mvp, fill=(250, 204, 21, 255))

    y = 184
    for name, role, won, pts in rows[:14]:
        status = f"فائز (+{pts})" if won else f"خاسر (+{pts})"
        r_title = ROLE_META.get(role, ROLE_META["citizen"])["title_ar"]
        row_color = (110, 231, 183, 255) if won else (248, 113, 113, 255)
        draw.rounded_rectangle((46, y - 6, 934, y + 44), radius=10, fill=(30, 41, 59, 190))
        draw.text((64, y), name[:20], font=f_row, fill=(248, 250, 252, 255))
        draw.text((390, y), r_title, font=f_row, fill=(148, 163, 184, 255))
        draw.text((755, y), status, font=f_row, fill=row_color)
        y += 58

    out = io.BytesIO()
    canvas.convert("RGB").save(out, format="PNG", optimize=True)
    out.seek(0)
    return out


async def build_endgame_card(
    winner_team: str,
    players_summary: Iterable[tuple[str, str, bool, int]],
    mvp_line: str,
    server_name: str,
) -> io.BytesIO:
    rows = list(players_summary)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _render_endgame_card_sync, winner_team, rows, mvp_line, server_name)