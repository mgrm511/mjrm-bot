import io
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageOps

async def create_welcome_card(avatar_url: str, username: str, server_name: str = "MJRM Server", member_count: int = 1) -> io.BytesIO:
    width, height = 900, 350

    # 1. إنشاء خلفية متدرجة داكنة مع لمسة بنفسجي نيون (هوية Mjrm)
    img = Image.new("RGBA", (width, height), (18, 19, 26, 255))
    draw = ImageDraw.Draw(img)

    # شريط علوي وسفلي بنفسجي نيون
    draw.rectangle([(0, 0), (width, 8)], fill=(124, 58, 237, 255))
    draw.rectangle([(0, height - 8), (width, height)], fill=(124, 58, 237, 255))

    # دوائر إضاءة خفيفة في الخلفية (Glow)
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse([(width - 260, -100), (width + 120, 280)], fill=(124, 58, 237, 45))
    glow_draw.ellipse([(-120, 120), (240, 480)], fill=(124, 58, 237, 35))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # 2. تحميل صورة العضو وقصها بشكل دائري
    async with aiohttp.ClientSession() as session:
        async with session.get(avatar_url) as resp:
            avatar_bytes = await resp.read()

    avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
    avatar_size = (180, 180)
    avatar = ImageOps.fit(avatar, avatar_size, method=Image.Resampling.LANCZOS)

    mask = Image.new("L", avatar_size, 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.ellipse((0, 0) + avatar_size, fill=255)

    # رسم إطار بنفسجي حول الصورة الدائرية
    av_x, av_y = 65, (height - avatar_size[1]) // 2
    draw.ellipse((av_x - 6, av_y - 6, av_x + avatar_size[0] + 6, av_y + avatar_size[1] + 6), fill=(124, 58, 237, 255))
    img.paste(avatar, (av_x, av_y), mask)

    # 3. تحميل الخطوط (تأكد من وجود خط يدعم العربية مثل Cairo.ttf إن أردت نصوصاً عربية داخل الصورة)
    try:
        font_title = ImageFont.truetype("arial.ttf", 48)
        font_user = ImageFont.truetype("arial.ttf", 38)
        font_sub = ImageFont.truetype("arial.ttf", 24)
    except IOError:
        font_title = ImageFont.load_default()
        font_user = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    text_x = 290
    draw.text((text_x, 85), f"WELCOME TO {server_name.upper()}", font=font_title, fill=(255, 255, 255, 255))
    draw.text((text_x, 155), f"@{username}", font=font_user, fill=(167, 139, 250, 255))
    draw.text((text_x, 225), f"Member #{member_count}  •  Enjoy your stay!", font=font_sub, fill=(180, 185, 200, 255))

    # 4. حفظ الصورة في الذاكرة لإرسالها لديسكورد
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer