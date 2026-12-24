import io
import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:\\Windows\\Fonts\\arialbd.ttf",
            "arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:\\Windows\\Fonts\\arial.ttf",
            "arial.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


async def create_welcome_card(
    avatar_url: str,
    username: str,
    server_name: str = "MJRM Server",
    member_count: int = 1,
) -> io.BytesIO:
    width, height = 960, 380

    # 1. خلفية متدرجة (كحلي داكن -> بنفسجي عميق)
    base = Image.new("RGBA", (width, height), (12, 13, 22, 255))
    grad = Image.new("RGBA", (width, height), 0)
    gdraw = ImageDraw.Draw(grad)
    for x in range(width):
        t = x / max(1, width - 1)
        r = int(14 * (1 - t) + 46 * t)
        g = int(16 * (1 - t) + 18 * t)
        b = int(28 * (1 - t) + 82 * t)
        gdraw.line([(x, 0), (x, height)], fill=(r, g, b, 255))
    img = Image.alpha_composite(base, grad)

    # 2. طبقات إضاءة ناعمة (Glow) + شبكة خفيفة
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse([(width - 340, -160), (width + 180, 340)], fill=(139, 92, 246, 95))
    glow_draw.ellipse([(-180, 120), (280, 540)], fill=(56, 189, 248, 55))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=45))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    for x in range(0, width, 48):
        draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 10), width=1)
    for y in range(0, height, 48):
        draw.line([(0, y), (width, y)], fill=(255, 255, 255, 10), width=1)

    # إطار علوي وسفلي متدرج
    draw.rectangle([(0, 0), (width, 6)], fill=(167, 139, 250, 255))
    draw.rectangle([(0, height - 6), (width, height)], fill=(124, 58, 237, 255))

    # لوحة زجاجية داخلية للنصوص
    panel = Image.new("RGBA", (width - 60, height - 60), (15, 17, 30, 120))
    pdraw = ImageDraw.Draw(panel)
    pdraw.rounded_rectangle(
        [(0, 0), (width - 60, height - 60)],
        radius=28,
        outline=(255, 255, 255, 38),
        width=2,
    )
    img.paste(panel, (30, 30), panel)
    draw = ImageDraw.Draw(img)

    # 3. تحميل صورة العضو مع مهلة وحماية
    avatar_size = (184, 184)
    av_x, av_y = 78, (height - avatar_size[1]) // 2
    avatar: Image.Image | None = None

    try:
        timeout = aiohttp.ClientTimeout(total=6)
        headers = {"User-Agent": "MjrmBot/1.0"}
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(avatar_url) as resp:
                if resp.status == 200:
                    avatar_bytes = await resp.read()
                    avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
    except Exception:
        avatar = None

    # حلقة نيون خارجية للصورة
    draw.ellipse(
        (av_x - 8, av_y - 8, av_x + avatar_size[0] + 8, av_y + avatar_size[1] + 8),
        outline=(167, 139, 250, 255),
        width=5,
    )

    if avatar is not None:
        avatar = ImageOps.fit(avatar, avatar_size, method=Image.Resampling.LANCZOS)
        mask = Image.new("L", avatar_size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0) + avatar_size, fill=255)
        img.paste(avatar, (av_x, av_y), mask)
    else:
        draw.ellipse(
            (av_x, av_y, av_x + avatar_size[0], av_y + avatar_size[1]),
            fill=(45, 36, 78, 255),
        )
        fb_font = _load_font(64, bold=True)
        initials = (username[:1] or "M").upper()
        draw.text(
            (av_x + 64, av_y + 52),
            initials,
            font=fb_font,
            fill=(255, 255, 255, 255),
        )

    # 4. النصوص الترحيبية فقط
    font_kicker = _load_font(20, bold=True)
    font_title = _load_font(44, bold=True)
    font_user = _load_font(32, bold=False)
    font_sub = _load_font(22, bold=False)

    text_x = 305
    draw.text((text_x, 86), "WELCOME", font=font_kicker, fill=(196, 181, 253, 255))
    draw.text((text_x, 122), server_name, font=font_title, fill=(255, 255, 255, 255))
    draw.text((text_x, 184), f"@{username}", font=font_user, fill=(226, 232, 240, 255))
    draw.text(
        (text_x, 240),
        f"Member #{member_count}  •  Glad you're here",
        font=font_sub,
        fill=(148, 163, 184, 255),
    )

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer