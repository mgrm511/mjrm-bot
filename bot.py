import os
import io
import json
import random
import asyncio
import threading
import tempfile
import logging
import aiohttp
from PIL import Image, ImageDraw, ImageFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display as bidi_get_display
except ImportError:
    arabic_reshaper = None
    bidi_get_display = None
import discord
from discord.ext import commands

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DATA_FILE = os.environ.get("DATA_FILE", "scores.json")
SCORE_LOCK = threading.RLock()
ACTIVE_GAMES: dict[int, dict] = {}
logger = logging.getLogger("mjrm_games")

# الهوية البصرية الموحدة: بنفسجي ملكي + أزرق متوهج + ذهبي
MJRM_PURPLE = (91, 42, 145)
MJRM_BLUE = (76, 110, 245)
MJRM_GOLD = (224, 183, 82)

def mjrm_embed(*, title=None, description=None, color=None, **kwargs):
    """بطاقات Mjrm Games بهوية بصرية قوية"""
    embed = discord.Embed(
        title=f"✦ {title} ✦" if title else None,
        description=description,
        color=color if color is not None else discord.Color.from_rgb(108, 60, 225),
        **kwargs,
    )
    embed.set_author(
        name="🎮 MJRM GAMES",
        icon_url="https://cdn.discordapp.com/embed/avatars/4.png"
    )
    embed.set_footer(
        text="✦ PREMIUM EXPERIENCE  •  PLAY  •  COMPETE  •  WIN ✦",
        icon_url="https://cdn.discordapp.com/embed/avatars/2.png"
    )
    embed.timestamp = discord.utils.utcnow()
    return embed

# Old function kept for compatibility if needed
def mjrm_embed_old(*, title=None, description=None, color=None, **kwargs):
    embed = discord.Embed(
        title=title,
        description=description,
        color=color if color is not None else discord.Color.from_rgb(*MJRM_PURPLE),
        **kwargs,
    )
    embed.set_author(name="MJRM GAMES  •  PREMIUM EXPERIENCE")
    embed.set_footer(text="MJRM GAMES  •  PLAY • COMPETE • WIN")
    return embed


def _read_scores_unlocked() -> dict[str, int]:
    source_file = DATA_FILE
    if not os.path.exists(source_file):
        legacy_file = "scores.json"
        if os.path.abspath(source_file) != os.path.abspath(legacy_file) and os.path.exists(legacy_file):
            source_file = legacy_file
        else:
            return {}
    try:
        with open(source_file, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return {}
        clean: dict[str, int] = {}
        for uid, points in raw.items():
            try:
                clean[str(int(uid))] = max(0, int(points))
            except (TypeError, ValueError):
                continue
        return clean
    except (OSError, json.JSONDecodeError) as exc:
        logger.exception("تعذر قراءة ملف النقاط: %s", exc)
        return {}


def _write_scores_unlocked(scores: dict[str, int]) -> None:
    directory = os.path.dirname(os.path.abspath(DATA_FILE))
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix="scores_", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(scores, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, DATA_FILE)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def load_scores() -> dict:
    with SCORE_LOCK:
        return _read_scores_unlocked()


def save_scores(scores: dict) -> None:
    with SCORE_LOCK:
        clean = {}
        for uid, points in scores.items():
            try:
                clean[str(int(uid))] = max(0, int(points))
            except (TypeError, ValueError):
                continue
        _write_scores_unlocked(clean)


def add_points(user_id: int, amount: int) -> int:
    with SCORE_LOCK:
        scores = _read_scores_unlocked()
        uid = str(user_id)
        scores[uid] = max(0, scores.get(uid, 0) + int(amount))
        _write_scores_unlocked(scores)
        return scores[uid]



def get_level(points: int) -> str:
    """نظام المستويات حسب النقاط"""
    if points >= 5000:
        return "💎 ماسي"
    elif points >= 2000:
        return "🥇 ذهبي"
    elif points >= 800:
        return "🥈 فضي"
    elif points >= 200:
        return "🥉 برونزي"
    else:
        return "🌱 مبتدئ"

def get_streak_bonus(user_id: int) -> int:
    """مكافأة سلسلة الفوز (مبسط)"""
    # يمكن تطويرها لاحقاً بحفظ الستريك في ملف
    return 0

def register_game(channel_id: int, host_id: int, name: str, view: discord.ui.View) -> None:
    ACTIVE_GAMES[channel_id] = {
        "host_id": host_id,
        "name": name,
        "view": view,
    }


def clear_game(channel_id: int, view: discord.ui.View | None = None) -> None:
    current = ACTIVE_GAMES.get(channel_id)
    if not current:
        return
    if view is None or current.get("view") is view:
        ACTIVE_GAMES.pop(channel_id, None)


def prepare_card_text(value: object) -> str:
    """Shape Arabic text and preserve mixed Arabic/English display in Pillow cards."""
    text = str(value)
    if arabic_reshaper is not None and bidi_get_display is not None:
        try:
            return bidi_get_display(arabic_reshaper.reshape(text))
        except Exception:
            logger.exception("تعذر تنسيق نص البطاقة؛ سيتم عرض النص الأصلي")
    return text


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_paths = [
        "arialbd.ttf" if bold else "arial.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for path in font_paths:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


async def fetch_avatar_image(session: aiohttp.ClientSession | None, member: discord.Member, size: int, fallback_color: tuple[int, int, int]) -> Image.Image:
    try:
        avatar_url = member.display_avatar.replace(size=256).url
        timeout = aiohttp.ClientTimeout(total=6)
        if session and not session.closed:
            async with session.get(avatar_url, timeout=timeout) as resp:
                resp.raise_for_status()
                avatar_bytes = await resp.read()
        else:
            async with aiohttp.ClientSession(timeout=timeout) as temp_session:
                async with temp_session.get(avatar_url) as resp:
                    resp.raise_for_status()
                    avatar_bytes = await resp.read()
        return Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    except Exception:
        return Image.new("RGBA", (size, size), (*fallback_color, 255))


async def create_mjrm_member_card(
    member: discord.abc.User, kicker: str, headline: str, detail: str = "",
    session: aiohttp.ClientSession | None = None, accent: tuple[int, int, int] = MJRM_GOLD,
) -> discord.File:
    """بطاقة Mjrm موحدة تحمل صورة العضو الفعلية وخلفية بنفسجية/زرقاء وذهبية."""
    width, height = 960, 360
    image = Image.new("RGB", (width, height))
    px = image.load()
    for y in range(height):
        for x in range(width):
            t = min(1.0, max(0.0, (x / width) * 0.68 + (y / height) * 0.32))
            px[x, y] = (int(24 + 38*t), int(10 + 15*t), int(62 + 100*t))
    draw = ImageDraw.Draw(image, "RGBA")
    draw.ellipse((700, -170, 1110, 240), fill=(135, 55, 210, 55))
    draw.ellipse((-170, 210, 250, 620), fill=(38, 100, 220, 45))
    for x in range(0, width, 48):
        draw.line((x, 0, x, height), fill=(255,255,255,10), width=1)
    for y in range(0, height, 48):
        draw.line((0, y, width, y), fill=(255,255,255,10), width=1)
    draw.rounded_rectangle((14, 14, width-14, height-14), radius=34, outline=(*accent, 220), width=4)
    avatar = await fetch_avatar_image(session, member, 208, (55, 48, 95))
    mask = Image.new("L", (208,208), 0)
    ImageDraw.Draw(mask).ellipse((0,0,208,208), fill=255)
    image_rgba = image.convert("RGBA")
    image_rgba.paste(avatar, (72, 76), mask)
    draw = ImageDraw.Draw(image_rgba, "RGBA")
    draw.ellipse((64,68,288,292), outline=(*accent,255), width=7)
    draw.text((340, 58), "MJRM GAMES  •  PREMIUM EXPERIENCE", font=get_font(24, True), fill=(220,205,255,255))
    draw.line((340, 103, 900, 103), fill=(255,255,255,65), width=2)
    draw.text((340, 130), headline[:34], font=get_font(52, True), fill=(255,255,255,255), stroke_width=1, stroke_fill=(0,0,0,100))
    name = getattr(member, "display_name", getattr(member, "name", "PLAYER"))
    draw.text((344, 213), prepare_card_text(str(name)[:26]), font=get_font(30, True), fill=(*accent,255))
    if detail:
        draw.rounded_rectangle((340, 270, 900, 320), radius=16, fill=(255,255,255,22), outline=(*accent,120), width=2)
        draw.text((360, 282), detail[:52], font=get_font(20, True), fill=(235,235,250,255))
    draw.text((74, 318), kicker.upper()[:22], font=get_font(14, True), fill=(205,195,235,255))
    buf=io.BytesIO()
    image_rgba.convert("RGB").save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return discord.File(fp=buf, filename="mjrm_member_card.png")


# ===================== بطاقات صور المافيا =====================
ROLE_VISUALS = {
    "مافيا": ("MAFIA", (220, 38, 38), "Eliminate citizens secretly at night"),
    "طبيب": ("DOCTOR", (22, 163, 74), "Protect one player every night"),
    "محقق": ("DETECTIVE", (37, 99, 235), "Investigate suspects every night"),
    "مواطن": ("CITIZEN", (217, 119, 6), "Vote out the Mafia during the day"),
}


async def create_role_card(member: discord.Member, role_key: str, session: aiohttp.ClientSession | None = None) -> discord.File:
    title_en, accent_color, subtitle_en = ROLE_VISUALS[role_key]
    width, height = 760, 300

    img = Image.new("RGBA", (width, height), (14, 16, 24, 255))
    draw = ImageDraw.Draw(img)

    r_acc, g_acc, b_acc = accent_color
    for y in range(height):
        ratio = y / height
        r = int(14 + (r_acc * 0.14 * (1 - ratio)))
        g = int(16 + (g_acc * 0.14 * (1 - ratio)))
        b = int(24 + (b_acc * 0.18 * (1 - ratio)))
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    for x in range(0, width, 40):
        draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 8), width=1)
    for y in range(0, height, 40):
        draw.line([(0, y), (width, y)], fill=(255, 255, 255, 8), width=1)

    draw.rounded_rectangle([4, 4, width - 5, height - 5], radius=18, outline=accent_color, width=4)
    draw.rounded_rectangle([14, 20, 26, height - 20], radius=6, fill=accent_color)

    avatar_img = await fetch_avatar_image(session, member, 156, (40, 44, 60))

    ax, ay = 52, 72
    draw.ellipse((ax - 8, ay - 8, ax + 164, ay + 164), outline=accent_color, width=4)
    draw.ellipse((ax - 3, ay - 3, ax + 159, ay + 159), fill=(25, 28, 40, 255))

    mask = Image.new("L", (156, 156), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 156, 156), fill=255)
    img.paste(avatar_img, (ax, ay), mask)

    font_brand = get_font(16, bold=True)
    font_role = get_font(42, bold=True)
    font_player = get_font(24, bold=True)
    font_sub = get_font(18, bold=False)

    server_name = member.guild.name if getattr(member, "guild", None) else "DISCORD SERVER"
    header_text = f"MJRM GAMES  •  {server_name.upper()[:28]}"
    draw.text((240, 28), header_text, fill=(175, 185, 205), font=font_brand)
    draw.line([(240, 56), (width - 35, 56)], fill=(255, 255, 255, 30), width=2)

    draw.text((240, 72), title_en, fill=accent_color, font=font_role)

    clean_name = "".join(c for c in member.display_name if ord(c) < 0x10000)[:22] or member.name[:22]
    draw.text((240, 138), prepare_card_text(f"PLAYER: {clean_name}"), fill=(255, 255, 255), font=font_player)

    draw.rounded_rectangle(
        [240, 185, width - 35, 240],
        radius=10,
        fill=(255, 255, 255, 18),
        outline=(r_acc, g_acc, b_acc, 110),
        width=1,
    )
    draw.text((256, 201), subtitle_en, fill=(225, 230, 240), font=font_sub)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return discord.File(fp=buf, filename="mjrm_role_card.png")


# ===================== بطاقة الترحيب للضيوف =====================
async def create_welcome_card(member: discord.Member, session: aiohttp.ClientSession | None = None) -> discord.File:
    width, height = 800, 320
    accent = (99, 102, 241)  # بنفسجي/أزرق أنيق

    img = Image.new("RGBA", (width, height), (13, 16, 26, 255))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        ratio = y / height
        r = int(13 + 22 * (1 - ratio))
        g = int(16 + 24 * (1 - ratio))
        b = int(26 + 55 * (1 - ratio))
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    # طبقة العلامة المائية تُرسم مرة واحدة خارج حلقات الشبكة لتقليل العمل.
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 28))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)
    for x in range(0, width, 40):
        draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 7), width=1)
    for y in range(0, height, 40):
        draw.line([(0, y), (width, y)], fill=(255, 255, 255, 7), width=1)
    bg_font = get_font(44, bold=True)
    draw.text((253, 133), "Mjrm Server", font=bg_font, fill=(0, 0, 0, 100))
    draw.text((250, 130), "Mjrm Server", font=bg_font, fill=(255, 255, 255, 65))

    draw.rounded_rectangle([4, 4, width - 5, height - 5], radius=20, outline=accent, width=4)
    draw.rounded_rectangle([16, 24, 28, height - 24], radius=6, fill=accent)

    avatar_img = await fetch_avatar_image(session, member, 164, (55, 65, 115))

    ax, ay = 56, 78
    draw.ellipse((ax - 8, ay - 8, ax + 172, ay + 172), outline=accent, width=4)
    draw.ellipse((ax - 3, ay - 3, ax + 167, ay + 167), fill=(24, 28, 42, 255))

    mask = Image.new("L", (164, 164), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 164, 164), fill=255)
    img.paste(avatar_img, (ax, ay), mask)

    font_top = get_font(16, bold=True)
    font_welcome = get_font(38, bold=True)
    font_user = get_font(26, bold=True)
    font_server = get_font(19, bold=False)

    server_name = member.guild.name if getattr(member, "guild", None) else "DISCORD SERVER"
    clean_name = "".join(c for c in member.display_name if ord(c) < 0x10000)[:22] or member.name[:22]
    clean_server = "".join(c for c in server_name if ord(c) < 0x10000)[:28] or "SERVER"

    draw.text((255, 34), "MJRM GAMES  •  NEW MEMBER", fill=(165, 180, 252), font=font_top)
    draw.line([(255, 64), (width - 40, 64)], fill=(255, 255, 255, 28), width=2)

    draw.text((255, 82), "WELCOME", fill=(255, 255, 255), font=font_welcome)
    draw.text((255, 142), prepare_card_text(clean_name), fill=(129, 140, 248), font=font_user)

    draw.rounded_rectangle(
        [255, 195, width - 40, 255],
        radius=12,
        fill=(255, 255, 255, 16),
        outline=(99, 102, 241, 110),
        width=1,
    )
    draw.text((272, 214), f"Server: {clean_server}", fill=(226, 232, 240), font=font_server)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return discord.File(fp=buf, filename="mjrm_welcome.png")


def find_welcome_channel(guild: discord.Guild) -> discord.TextChannel | None:
    env_cid = os.environ.get("WELCOME_CHANNEL_ID", "").strip()
    if env_cid.isdigit():
        ch = guild.get_channel(int(env_cid))
        if isinstance(ch, discord.TextChannel):
            return ch

    preferred_names = ("welcome", "الترحيب", "ترحيب", "welcomes", "هلا", "المستجدين")
    for ch in guild.text_channels:
        cname = ch.name.lower().strip()
        if cname in preferred_names:
            return ch

    for ch in guild.text_channels:
        cname = ch.name.lower()
        if "welcome" in cname or "ترحيب" in cname:
            return ch

    return guild.system_channel if isinstance(guild.system_channel, discord.TextChannel) else None


# ===================== الأساس المشترك للألعاب =====================

# ===================== دعم الذكاء الاصطناعي =====================
class SimpleAI:
    """ذكاء اصطناعي بسيط للألعاب"""
    @staticmethod
    def rps_choice():
        return random.choice(["حجرة", "ورقة", "مقص"])

    @staticmethod
    def xo_move(board):
        # يختار أول خانة فاضية
        for i in range(9):
            if board[i] is None:
                return i
        return None

    @staticmethod
    def quiz_delay_answer(correct, options):
        # يجاوب بعد تأخير بسيط (محاكاة)
        return correct if random.random() > 0.3 else random.choice(options)

class BaseGameView(discord.ui.View):
    def __init__(self, *, timeout: float | None = 180, channel_id: int | None = None):
        super().__init__(timeout=timeout)
        self.channel_id = channel_id
        self.force_closed = False

    def disable_all(self):
        for item in self.children:
            item.disabled = True

    def close_by_command(self):
        self.force_closed = True
        self.disable_all()
        self.stop()

    async def on_timeout(self):
        self.disable_all()
        if self.channel_id:
            clear_game(self.channel_id, self)
        logger.info("انتهت مهلة واجهة لعبة في القناة %s", self.channel_id)


# ===================== 1. حجرة ورقة مقص =====================
class RPSChallengeView(BaseGameView):
    def __init__(self, p1: discord.Member, p2: discord.Member | None, channel_id: int):
        super().__init__(timeout=60, channel_id=channel_id)
        self.p1 = p1
        self.p2 = p2
        self.choices: dict[int, str] = {}
        self.finished = False

    async def handle_choice(self, interaction: discord.Interaction, choice: str):
        if self.finished or self.force_closed:
            await interaction.response.send_message("⏳ انتهت هذه الجولة!", ephemeral=True)
            return

        uid = interaction.user.id
        allowed_ids = [self.p1.id] + ([self.p2.id] if self.p2 else [])
        if uid not in allowed_ids:
            await interaction.response.send_message("❌ هذه الجولة ليست لك!", ephemeral=True)
            return

        if self.p2 is None:
            bc = random.choice(["حجرة", "ورقة", "مقص"])
            res, col = self.evaluate(choice, bc, self.p1.display_name, "البوت 🤖", self.p1.id, None)
            self.finished = True
            self.disable_all()
            clear_game(self.channel_id, self)
            embed = mjrm_embed(
                title="✂️ ✦ Mjrm Games | حجرة ورقة مقص",
                description=f"**{self.p1.display_name}**: `{choice}`\n**البوت 🤖**: `{bc}`\n\n{res}",
                color=col,
            )
            await interaction.response.edit_message(embed=embed, view=self)
        else:
            if uid in self.choices:
                await interaction.response.send_message("✅ اخترت حركتك بالفعل!", ephemeral=True)
                return
            self.choices[uid] = choice
            if len(self.choices) < 2:
                await interaction.response.send_message(
                    f"✅ تم تسجيل اختيارك (`{choice}`). بانتظار الخصم!", ephemeral=True
                )
            else:
                c1 = self.choices[self.p1.id]
                c2 = self.choices[self.p2.id]
                res, col = self.evaluate(c1, c2, self.p1.display_name, self.p2.display_name, self.p1.id, self.p2.id)
                self.finished = True
                self.disable_all()
                clear_game(self.channel_id, self)
                embed = mjrm_embed(
                    title="⚔️ ✦ Mjrm Games | تحدي",
                    description=f"**{self.p1.display_name}**: `{c1}`\n**{self.p2.display_name}**: `{c2}`\n\n{res}",
                    color=col,
                )
                await interaction.response.edit_message(embed=embed, view=self)

    def evaluate(self, c1, c2, n1, n2, id1, id2):
        if c1 == c2:
            return "🤝 **تعادل!**", discord.Color.light_grey()
        if (c1 == "حجرة" and c2 == "مقص") or (c1 == "ورقة" and c2 == "حجرة") or (c1 == "مقص" and c2 == "ورقة"):
            return f"🏆 **فاز {n1}!** (+25 نقطة، رصيده: `{add_points(id1, 20)}`)", discord.Color.green()
        if id2:
            return f"🏆 **فاز {n2}!** (+25 نقطة، رصيده: `{add_points(id2, 20)}`)", discord.Color.green()
        return "😢 **فاز البوت!**", discord.Color.red()

    @discord.ui.button(label="حجرة", emoji="🪨", style=discord.ButtonStyle.secondary)
    async def rock(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "حجرة")

    @discord.ui.button(label="ورقة", emoji="📄", style=discord.ButtonStyle.primary)
    async def paper(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "ورقة")

    @discord.ui.button(label="مقص", emoji="✂️", style=discord.ButtonStyle.danger)
    async def scissors(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "مقص")


# ===================== 2. لعبة إكس أو (XO) =====================
class XOButton(discord.ui.Button):
    def __init__(self, row: int, col: int):
        super().__init__(label="➖", style=discord.ButtonStyle.secondary, row=row)
        self.r = row
        self.c = col

    async def callback(self, interaction: discord.Interaction):
        view: XOView = self.view
        if view.finished or view.force_closed:
            await interaction.response.send_message("⏳ انتهت اللعبة!", ephemeral=True)
            return
        if interaction.user.id != view.turn_id or view.board[self.r][self.c] != "":
            await interaction.response.send_message("❌ ليس دورك!", ephemeral=True)
            return

        sym = "X" if view.turn_id == view.p1.id else "O"
        view.board[self.r][self.c] = sym
        self.label = "❌" if sym == "X" else "⭕"
        self.style = discord.ButtonStyle.danger if sym == "X" else discord.ButtonStyle.primary
        self.disabled = True

        winner = view.check_winner()
        if winner:
            await view.end_game(interaction, winner)
            return

        if view.p2 is None:
            br, bc = view.bot_move()
            view.board[br][bc] = "O"
            for item in view.children:
                if isinstance(item, XOButton) and item.r == br and item.c == bc:
                    item.label = "⭕"
                    item.style = discord.ButtonStyle.primary
                    item.disabled = True

            winner = view.check_winner()
            if winner:
                await view.end_game(interaction, winner)
                return

            await interaction.response.edit_message(content=f"🎮 **دورك يا {view.p1.mention} (❌):**", view=view)
        else:
            view.turn_id = view.p2.id if view.turn_id == view.p1.id else view.p1.id
            next_player = view.p2 if view.turn_id == view.p2.id else view.p1
            await interaction.response.edit_message(content=f"🎮 **الدور الآن على: {next_player.mention}**", view=view)


class XOView(BaseGameView):
    def __init__(self, p1: discord.Member, p2: discord.Member | None, channel_id: int):
        super().__init__(timeout=120, channel_id=channel_id)
        self.p1 = p1
        self.p2 = p2
        self.turn_id = p1.id
        self.finished = False
        self.board = [["" for _ in range(3)] for _ in range(3)]
        for r in range(3):
            for c in range(3):
                self.add_item(XOButton(r, c))

    def bot_move(self):
        empty = [(r, c) for r in range(3) for c in range(3) if self.board[r][c] == ""]
        for sym in ("O", "X"):
            for r, c in empty:
                self.board[r][c] = sym
                if self.check_winner() == sym:
                    self.board[r][c] = ""
                    return r, c
                self.board[r][c] = ""
        return random.choice(empty)

    def check_winner(self):
        lines = (
            [self.board[i] for i in range(3)]
            + [[self.board[0][i], self.board[1][i], self.board[2][i]] for i in range(3)]
            + [
                [self.board[0][0], self.board[1][1], self.board[2][2]],
                [self.board[0][2], self.board[1][1], self.board[2][0]],
            ]
        )
        for line in lines:
            if line == ["X", "X", "X"]:
                return "X"
            if line == ["O", "O", "O"]:
                return "O"
        if all(self.board[r][c] != "" for r in range(3) for c in range(3)):
            return "Tie"
        return None

    async def end_game(self, interaction: discord.Interaction, winner: str):
        self.finished = True
        self.disable_all()
        clear_game(self.channel_id, self)
        if winner == "X":
            msg = f"🏆 **فاز {self.p1.mention}!** (+35 نقطة، رصيده: `{add_points(self.p1.id, 35)}`)"
        elif winner == "O":
            if self.p2:
                msg = f"🏆 **فاز {self.p2.mention}!** (+35 نقطة، رصيده: `{add_points(self.p2.id, 35)}`)"
            else:
                msg = "🤖 **فاز البوت!**"
        else:
            add_points(self.p1.id, 10)
            if self.p2:
                add_points(self.p2.id, 10)
            msg = "🤝 **تعادل!** (+10 نقاط لكل لاعب)"
        await interaction.response.edit_message(content=msg, view=self)


# ===================== 3. تخمين الرقم =====================
class GuessButton(discord.ui.Button):
    def __init__(self, num: int):
        super().__init__(label=str(num), style=discord.ButtonStyle.secondary, row=(num - 1) // 5)
        self.num = num

    async def callback(self, interaction: discord.Interaction):
        view: GuessView = self.view
        if view.finished or view.force_closed:
            await interaction.response.send_message("⏳ انتهت الجولة!", ephemeral=True)
            return
        if interaction.user.id != view.author_id:
            await interaction.response.send_message("❌ ليست لك!", ephemeral=True)
            return

        if self.num == view.secret:
            view.finished = True
            view.disable_all()
            clear_game(view.channel_id, view)
            self.style = discord.ButtonStyle.success
            await interaction.response.edit_message(
                content=f"🎯 **صحيحيح! الرقم `{view.secret}`.** (+35 نقطة، رصيدك: `{add_points(interaction.user.id, 35)}`)",
                view=view,
            )
        else:
            view.attempts -= 1
            self.disabled = True
            self.style = discord.ButtonStyle.danger
            if view.attempts <= 0:
                view.finished = True
                view.disable_all()
                clear_game(view.channel_id, view)
                await interaction.response.edit_message(
                    content=f"❌ **انتهت المحأولات!** الرقم كان `{view.secret}`.",
                    view=view,
                )
            else:
                hint = "أكبر ⬆️" if self.num < view.secret else "أصغر ⬇️"
                await interaction.response.edit_message(
                    content=f"🔢 خطأ! الرقم **{hint}** من `{self.num}` (باقي {view.attempts} محأولات)",
                    view=view,
                )


class GuessView(BaseGameView):
    def __init__(self, author_id: int, channel_id: int):
        super().__init__(timeout=60, channel_id=channel_id)
        self.author_id = author_id
        self.secret = random.randint(1, 10)
        self.attempts = 3
        self.finished = False
        for n in range(1, 11):
            self.add_item(GuessButton(n))


# ===================== 4. لو خيروك =====================
class WYRView(BaseGameView):
    def __init__(self, q1: str, q2: str, channel_id: int):
        super().__init__(timeout=300, channel_id=channel_id)
        self.q1 = q1
        self.q2 = q2
        self.v1: set[int] = set()
        self.v2: set[int] = set()

    def build_embed(self):
        c1, c2 = len(self.v1), len(self.v2)
        tot = c1 + c2
        p1 = round((c1 / tot) * 100) if tot else 0
        p2 = round((c2 / tot) * 100) if tot else 0
        embed = mjrm_embed(title="🤔 ✦ Mjrm Games | لو خيروك...", color=discord.Color.blurple())
        embed.add_field(name="1️⃣ الخيار الأول", value=f"**{self.q1}** (`{p1}%` | {c1} صوت)", inline=False)
        embed.add_field(name="2️⃣ الخيار الثاني", value=f"**{self.q2}** (`{p2}%` | {c2} صوت)", inline=False)
        embed.set_footer(text="لإنهاء اللعبة اكتب /endgame")
        return embed

    @discord.ui.button(label="الخيار الأول", emoji="1️⃣", style=discord.ButtonStyle.primary)
    async def opt1(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed:
            await interaction.response.send_message("⏳ تم إغلاق التصويت!", ephemeral=True)
            return
        self.v2.discard(interaction.user.id)
        self.v1.add(interaction.user.id)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="الخيار الثاني", emoji="2️⃣", style=discord.ButtonStyle.success)
    async def opt2(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed:
            await interaction.response.send_message("⏳ تم إغلاق التصويت!", ephemeral=True)
            return
        self.v1.discard(interaction.user.id)
        self.v2.add(interaction.user.id)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


# ===================== 5. عجلة الحظ =====================
class RouletteView(BaseGameView):
    def __init__(self, author_id: int, channel_id: int):
        super().__init__(timeout=60, channel_id=channel_id)
        self.author_id = author_id
        self.spun = False

    @discord.ui.button(label="لف العجلة!", emoji="🎰", style=discord.ButtonStyle.success)
    async def spin(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("❌ ليست لك!", ephemeral=True)
            return
        if self.spun or self.force_closed:
            await interaction.response.send_message("⚠️ انتهت هذه الجولة!", ephemeral=True)
            return

        self.spun = True
        txt, pts, col = random.choice(
            [
                ("💎 جائزة كبرى! +60 نقطة", 60, discord.Color.gold()),
                ("🍀 حظ رائع! +35 نقطة", 30, discord.Color.green()),
                ("🪙 +15 نقطة", 15, discord.Color.blue()),
                ("💨 0 نقطة!", 0, discord.Color.red()),
            ]
        )
        button.disabled = True
        button.label = "تم"
        clear_game(self.channel_id, self)
        embed = mjrm_embed(
            title="🎰 ✦ Mjrm Games | روليت الحظ",
            description=f"{txt}\n💰 رصيدك: **{add_points(interaction.user.id, pts)}**",
            color=col,
        )
        await interaction.response.edit_message(embed=embed, view=self)


# ===================== 6. لعبة المافيا بالصور =====================
ROLE_INFO = {
    "مافيا": ("🔪 مافيا (Mafia)", "اقضِ على المواطنين سراً في الليل!"),
    "طبيب": ("💉 طبيب (Doctor)", "احمِ لاعباً كل ليلة من المافيا!"),
    "محقق": ("🔍 محقق (Detective)", "افحص هوية لاعب كل ليلة!"),
    "مواطن": ("🛡️ مواطن (Citizen)", "صوّت لطرد المافيا في النهار!"),
}


class MafiaNightSelect(discord.ui.Select):
    def __init__(self, game: "MafiaGameView", actor_id: int, role: str):
        self.game = game
        self.actor_id = actor_id
        self.role = role
        opts = [
            discord.SelectOption(label=m.display_name[:100], value=str(pid), emoji="🎯")
            for pid, m in game.alive.items()
            if not (role == "مافيا" and game.roles[pid] == "مافيا")
            and not (role == "محقق" and pid == actor_id)
        ]
        if not opts:
            opts = [discord.SelectOption(label="لا يوجد هدف متاح", value="none", emoji="⏭️")]
        super().__init__(placeholder="اختر هدفك لهذه الليلة...", min_values=1, max_values=1, options=opts)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.actor_id:
            await interaction.response.send_message("❌ هذه القائمة ليست لك!", ephemeral=True)
            return
        if self.game.force_closed or self.game.game_over or self.game.phase != "night" or self.game.night_resolved:
            await interaction.response.send_message("⏳ انتهى وقت الليل!", ephemeral=True)
            return

        val = self.values[0]
        if val == "none":
            self.disabled = True
            await interaction.response.edit_message(content="⏭️ تم تخطي المهمة الليلية.", view=self.view)
            return

        tid = int(val)
        tm = self.game.alive.get(tid)
        if not tm:
            await interaction.response.send_message("⚠️ الهدف غير متاح!", ephemeral=True)
            return

        if self.role == "مافيا":
            if "kill" in self.game.night_actions:
                await interaction.response.send_message("⚠️ تم تحديد هدف المافيا بالفعل!", ephemeral=True)
                return
            self.game.night_actions["kill"] = tid
            msg = f"🔪 تم اختيار **{tm.display_name}** للاغتيال."
        elif self.role == "طبيب":
            if "save" in self.game.night_actions:
                await interaction.response.send_message("⚠️ لقد نفذت مهمتك هذه الليلة!", ephemeral=True)
                return
            self.game.night_actions["save"] = tid
            msg = f"💉 ستحمي **{tm.display_name}** الليلة."
        else:
            if "investigate" in self.game.night_actions:
                await interaction.response.send_message("⚠️ لقد نفذت مهمتك هذه الليلة!", ephemeral=True)
                return
            self.game.night_actions["investigate"] = tid
            is_mafia = self.game.roles[tid] == "مافيا"
            msg = f"🔍 **{tm.display_name}**: " + ("🔪 **مافيا!**" if is_mafia else "🛡️ **بريء.**")

        self.disabled = True
        await interaction.response.edit_message(content=msg, view=self.view)
        await self.game.check_night_complete()


class MafiaNightActionView(discord.ui.View):
    def __init__(self, game: "MafiaGameView", actor_id: int, role: str):
        super().__init__(timeout=60)
        self.add_item(MafiaNightSelect(game, actor_id, role))


class MafiaDayVoteSelect(discord.ui.Select):
    def __init__(self, game: "MafiaGameView"):
        self.game = game
        opts = [
            discord.SelectOption(label=m.display_name[:100], value=str(pid), emoji="⚖️")
            for pid, m in game.alive.items()
        ] + [discord.SelectOption(label="تخطي التصويت", value="skip", emoji="⏭️")]
        super().__init__(placeholder="صوّت لطرد المشتبه به...", min_values=1, max_values=1, options=opts)

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if self.game.force_closed or self.game.game_over or self.game.phase != "day" or self.game.day_resolved:
            await interaction.response.send_message("⏳ انتهى وقت التصويت!", ephemeral=True)
            return
        if uid not in self.game.alive or uid in self.game.day_votes:
            await interaction.response.send_message("⚠️ لا يمكنك التصويت الآن!", ephemeral=True)
            return

        self.game.day_votes[uid] = self.values[0]
        if len(self.game.day_votes) < len(self.game.alive):
            await interaction.response.send_message(
                f"🗳️ تم التصويت ({len(self.game.day_votes)}/{len(self.game.alive)})", ephemeral=True
            )
        else:
            self.game.day_resolved = True
            self.disabled = True
            await interaction.response.edit_message(view=self.view)
            await self.game.resolve_day_votes()


class MafiaDayVoteView(BaseGameView):
    def __init__(self, game: "MafiaGameView", channel_id: int):
        super().__init__(timeout=90, channel_id=channel_id)
        self.add_item(MafiaDayVoteSelect(game))


class MafiaGameView(BaseGameView):
    def __init__(self, host: discord.Member, players: dict[int, discord.Member], channel_id: int, http_session: aiohttp.ClientSession | None = None):
        super().__init__(timeout=600, channel_id=channel_id)
        self.host = host
        self.all_players = dict(players)
        self.alive = dict(players)
        self.http_session = http_session
        self.roles: dict[int, str] = {}
        self.phase = "night"
        self.round_num = 1
        self.channel = None  # سيتم تعيينه لاحقاً
        self.night_actions: dict[str, int] = {}
        self.day_votes: dict[int, str] = {}
        self.night_resolved = False
        self.day_resolved = False
        self.game_over = False
        self.channel: discord.abc.Messageable | None = None

        pids = list(self.all_players.keys())
        random.shuffle(pids)
        mc = 2 if len(pids) >= 7 else 1
        idx = 0
        for _ in range(mc):
            self.roles[pids[idx]] = "مافيا"
            idx += 1
        if idx < len(pids):
            self.roles[pids[idx]] = "طبيب"
            idx += 1
        if idx < len(pids) and len(pids) >= 5:
            self.roles[pids[idx]] = "محقق"
            idx += 1
        while idx < len(pids):
            self.roles[pids[idx]] = "مواطن"
            idx += 1


    async def begin_game(self, channel):
        """بدء اللعبة بشكل صحيح وآمن"""
        try:
            self.channel = channel
            asyncio.create_task(self.start_phase_timer("night"))
            embed = mjrm_embed(
                title="🌙 بدأت المافيا — الليلة الأولى!",
                description="اكشف بطاقتك ونفذ مهمتك الليلية!\nالمرحلة تنتهي تلقائياً بعد **25 ثانية**.",
                color=discord.Color.dark_blue(),
            )
            msg = await channel.send(embed=embed, view=self)
            self.message = msg
        except Exception as e:
            logger.error(f"begin_game error: {e}")
            if channel:
                await channel.send("⚠️ تعذر بدء اللعبة، حاول مرة أخرى.")

    async def start_phase_timer(self, phase: str):
        """مؤقت تلقائي 25 ثانية لكل مرحلة"""
        await asyncio.sleep(25)
        if self.force_closed or self.game_over:
            return
        if phase == "night" and not self.night_resolved and self.phase == "night":
            self.night_resolved = True
            await self.resolve_night()
        elif phase == "day" and not self.day_resolved and self.phase == "day":
            self.day_resolved = True
            await self.resolve_day_votes()

    async def check_night_complete(self):
        if self.night_resolved or self.game_over or self.force_closed:
            return
        needed = {
            key
            for key, role in [("kill", "مافيا"), ("save", "طبيب"), ("investigate", "محقق")]
            if any(self.roles[p] == role for p in self.alive)
        }
        if needed.issubset(set(self.night_actions.keys())):
            self.night_resolved = True
            await self.resolve_night()

    async def resolve_night(self):
        if not self.channel or self.force_closed:
            return
        kid = self.night_actions.get("kill")
        sid = self.night_actions.get("save")

        if kid and kid == sid and kid in self.alive:
            story = f"☀️ **اليوم {self.round_num}:** 💉 أنقذ الطبيب {self.alive[kid].mention} من المافيا!"
        elif kid and kid in self.alive:
            victim = self.alive.pop(kid)
            story = f"☀️ **اليوم {self.round_num}:** 💀 تم اغتيال {victim.mention}! دوره: **{ROLE_INFO[self.roles[kid]][0]}**"
        else:
            story = f"☀️ **اليوم {self.round_num}:** مرت الليلة بسلام."

        await self.channel.send(story)
        if await self.check_win():
            return

        self.phase = "day"
        self.day_votes = {}
        self.day_resolved = False
        alive_mentions = " ، ".join([m.mention for m in self.alive.values()])
        embed = mjrm_embed(
            title=f"⚖️ محكمة المدينة — اليوم {self.round_num}",
            description=f"**الأحياء:** {alive_mentions}",
            color=discord.Color.orange(),
        )
        day_view = MafiaDayVoteView(self, self.channel_id)
        register_game(self.channel_id, self.host.id, "المافيا", day_view)
        await self.channel.send(embed=embed, view=day_view)
        # بدء مؤقت النهار التلقائي (25 ثانية)
        asyncio.create_task(self.start_phase_timer("day"))

    async def resolve_day_votes(self):
        if not self.channel or self.game_over or self.force_closed:
            return
        counts: dict[str, int] = {}
        for choice in self.day_votes.values():
            counts[choice] = counts.get(choice, 0) + 1

        if not counts:
            await self.channel.send("⏭️ **لم يتم تسجيل أصوات، تم تخطي التصويت.**")
        else:
            highest = max(counts.values())
            leaders = [choice for choice, count in counts.items() if count == highest]
            if len(leaders) != 1:
                await self.channel.send("🤝 **تعادل في الأصوات؛ لم يتم طرد أي لاعب.**")
            elif leaders[0] == "skip":
                await self.channel.send("⏭️ **تم تخطي التصويت.**")
            else:
                eid = int(leaders[0])
                if eid in self.alive:
                    exiled = self.alive.pop(eid)
                    await self.channel.send(
                        f"🔨 **تم طرد {exiled.mention}!** دوره: **{ROLE_INFO[self.roles[eid]][0]}**"
                    )

        if await self.check_win():
            return

        self.round_num += 1
        self.phase = "night"
        self.night_actions = {}
        self.night_resolved = False
        # بدء مؤقت الليل التلقائي (25 ثانية)
        asyncio.create_task(self.start_phase_timer("night"))
        register_game(self.channel_id, self.host.id, "المافيا", self)
        embed = mjrm_embed(
            title=f"🌙 حلّ الليل — الجولة {self.round_num}",
            description="نفذوا مهامكم الليلية بالأسفل! (أو `/endgame` لإنهاء اللعبة)",
            color=discord.Color.dark_blue(),
        )
        await self.channel.send(embed=embed, view=self)

    async def check_win(self) -> bool:
        if not self.channel:
            return False
        mafias = [p for p in self.alive if self.roles[p] == "مافيا"]
        citizens = [p for p in self.alive if self.roles[p] != "مافيا"]

        if not mafias:
            self.game_over = True
            self.disable_all()
            clear_game(self.channel_id)
            for pid, role in self.roles.items():
                if role != "مافيا":
                    add_points(pid, 60)
            summary = "\n".join([f"• <@{pid}>: **{ROLE_INFO[role][0]}**" for pid, role in self.roles.items()])
            embed = mjrm_embed(
                title="🏆 ✦ Mjrm Games | انتصر المواطنون!",
                description=f"+60 نقطة لكل مواطن\n\n{summary}",
                color=discord.Color.green(),
            )
            await self.channel.send(embed=embed)
            return True

        if len(mafias) >= len(citizens):
            self.game_over = True
            self.disable_all()
            clear_game(self.channel_id)
            for pid, role in self.roles.items():
                if role == "مافيا":
                    add_points(pid, 90)
            summary = "\n".join([f"• <@{pid}>: **{ROLE_INFO[role][0]}**" for pid, role in self.roles.items()])
            embed = mjrm_embed(
                title="🔪 ✦ Mjrm Games | انتصرت المافيا!",
                description=f"+90 نقطة لكل مافيا\n\n{summary}",
                color=discord.Color.red(),
            )
            await self.channel.send(embed=embed)
            return True

        return False

    @discord.ui.button(label="اكشف بطاقتي سراً", emoji="🪪", style=discord.ButtonStyle.primary)
    async def my_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.all_players:
            await interaction.response.send_message("❌ لست في اللعبة!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            rk = self.roles[uid]
            title, desc = ROLE_INFO[rk]
            card = await create_role_card(self.all_players[uid], rk, self.http_session)
            await interaction.followup.send(content=f"🎭 **دورك: {title}**\n{desc}", file=card, ephemeral=True)
        except Exception:
            await interaction.followup.send("⚠️ تعذر إرسال البطاقة حالياً، حأول مرة أخرى.", ephemeral=True)

    @discord.ui.button(label="مهمتي الليلية", emoji="🌙", style=discord.ButtonStyle.danger)
    async def night_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if self.force_closed or self.game_over or self.phase != "night" or uid not in self.alive:
            await interaction.response.send_message("⚠️ غير متاح الآن!", ephemeral=True)
            return

        role = self.roles[uid]
        if role == "مواطن":
            await interaction.response.send_message("🛡️ أنت مواطن، ليس لديك مهمة ليلية!", ephemeral=True)
            return
        if role == "مافيا" and "kill" in self.night_actions:
            await interaction.response.send_message("⚠️ تم اختيار هدف المافيا لهذه الليلة!", ephemeral=True)
            return
        if role == "طبيب" and "save" in self.night_actions:
            await interaction.response.send_message("✅ لقد نفذت مهمتك الليلية!", ephemeral=True)
            return
        if role == "محقق" and "investigate" in self.night_actions:
            await interaction.response.send_message("✅ لقد نفذت مهمتك الليلية!", ephemeral=True)
            return

        await interaction.response.send_message(
            "🌙 **اختر هدفك:**", view=MafiaNightActionView(self, uid, role), ephemeral=True
        )


class MafiaLobbyView(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int, http_session: aiohttp.ClientSession | None = None):
        super().__init__(timeout=240, channel_id=channel_id)
        self.host = host
        self.http_session = http_session
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        names = "\n".join([f"• {m.mention}" for m in self.players.values()])
        embed = mjrm_embed(
            title="🔪 ✦ Mjrm Games | لعبة المافيا",
            description="اضغط **انضمام** (4-12 لاعباً) مع بطاقات صور سرية!",
            color=discord.Color.dark_red(),
        )
        embed.add_field(name=f"👥 اللاعبون ({len(self.players)}/12)", value=names)
        embed.set_footer(text=f"المنظم: {self.host.display_name} • لإغلاق اللعبة: /endgame")
        return embed

    @discord.ui.button(label="انضمام", emoji="➕", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or self.started or interaction.user.id in self.players or len(self.players) >= 12:
            await interaction.response.send_message("⚠️ مسجل بالفعل أو الغرفة مغلقة/ممتلئة!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء المافيا", emoji="🔥", style=discord.ButtonStyle.danger)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id or len(self.players) < 4:
            await interaction.response.send_message("⚠️ تحتاج 4 لاعبين على الأقل وأن تكون المنظم!", ephemeral=True)
            return
        self.started = True
        gv = MafiaGameView(self.host, self.players, self.channel_id, self.http_session)
        register_game(self.channel_id, self.host.id, "المافيا", gv)
        await interaction.response.defer()
        await gv.begin_game(interaction.channel)
        await interaction.followup.send("✅ بدأت لعبة المافيا! المراحل تتقدم تلقائياً كل 25 ثانية.", ephemeral=True)


# ===================== 7. الروليت الملكي =====================
class RoyalRouletteLobby(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int):
        super().__init__(timeout=180, channel_id=channel_id)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        embed = mjrm_embed(
            title="👑 ✦ Mjrm Games | الروليت الملكي",
            description="الفائز الأخير يربح **100 نقطة**!",
            color=discord.Color.gold(),
        )
        embed.add_field(
            name=f"👥 المشاركون ({len(self.players)}/15)",
            value="\n".join([f"• {m.mention}" for m in self.players.values()]),
        )
        embed.set_footer(text=f"المنظم: {self.host.display_name} • لإغلاق اللعبة: /endgame")
        return embed

    @discord.ui.button(label="دخول", emoji="🎟️", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or self.started or interaction.user.id in self.players or len(self.players) >= 15:
            await interaction.response.send_message("⚠️ غير متاح!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء الإقصاء", emoji="🔥", style=discord.ButtonStyle.danger)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id or len(self.players) < 2:
            await interaction.response.send_message("⚠️ تحتاج لاعبين على الأقل وأن تكون المنظم!", ephemeral=True)
            return
        self.started = True
        self.disable_all()
        await interaction.response.edit_message(content="🔥 **بدأت المعركة!**", embed=self.build_embed(), view=self)

        alive = list(self.players.values())
        rnd = 1
        while len(alive) > 1 and not self.force_closed:
            await asyncio.sleep(2.5)
            if self.force_closed:
                break
            killer = random.choice(alive)
            victim = random.choice([p for p in alive if p.id != killer.id])
            alive.remove(victim)
            try:
                await interaction.followup.send(
                    f"💣 **الجولة {rnd}:** {killer.mention} أقصى {victim.mention}! (المتبقي: `{len(alive)}`)"
                )
            except Exception:
                pass
            rnd += 1

        clear_game(self.channel_id, self)
        if not self.force_closed and alive:
            winner = alive[0]
            win_embed = mjrm_embed(
                title="👑 بطل الروليت!",
                description=f"🎉 {winner.mention} ربح **100 نقطة** (رصيده: `{add_points(winner.id, 100)}`)",
                color=discord.Color.gold(),
            )
            try:
                await interaction.followup.send(embed=win_embed)
            except Exception:
                pass


# ===================== 8. برا السالفة =====================
SPY_TOPICS = {
    "فواكه": ["تفاح", "موز", "بطيخ", "مانجو"],
    "حيوانات": ["أسد", "بطريق", "زرافة", "صقر"],
    "أكلات": ["كبسة", "شاورما", "مندي", "بيتزا"],
    "مدن": ["الرياض", "دبي", "القاهرة", "طوكيو"],
}


class SpyVoteSelect(discord.ui.Select):
    def __init__(self, players: list[discord.Member], spy: discord.Member, word: str, channel_id: int):
        self.spy = spy
        self.word = word
        self.players = players
        self.channel_id = channel_id
        self.votes: dict[int, int] = {}
        self.resolved = False
        options = [
            discord.SelectOption(label=p.display_name[:100], value=str(p.id), emoji="🕵️") for p in players
        ]
        super().__init__(placeholder="من هو برا السالفة؟", options=options)

    async def callback(self, interaction: discord.Interaction):
        view: BaseGameView = self.view
        if self.resolved or view.force_closed:
            await interaction.response.send_message("⏳ تم حسم التصويت!", ephemeral=True)
            return
        if interaction.user.id not in [p.id for p in self.players]:
            await interaction.response.send_message("❌ لست لاعباً!", ephemeral=True)
            return
        if interaction.user.id in self.votes:
            await interaction.response.send_message("✅ لقد صوّتت بالفعل!", ephemeral=True)
            return

        self.votes[interaction.user.id] = int(self.values[0])
        if len(self.votes) < len(self.players):
            await interaction.response.send_message(
                f"✅ صوّتت ({len(self.votes)}/{len(self.players)})", ephemeral=True
            )
        else:
            self.resolved = True
            self.disabled = True
            clear_game(self.channel_id, view)
            counts: dict[int, int] = {}
            for target_id in self.votes.values():
                counts[target_id] = counts.get(target_id, 0) + 1
            accused_id = max(counts, key=lambda k: counts[k])

            if accused_id == self.spy.id:
                for p in self.players:
                    if p.id != self.spy.id:
                        add_points(p.id, 40)
                desc = f"🎉 **كشفتم {self.spy.mention}!** الكلمة: **{self.word}** (+40 نقطة)"
                col = discord.Color.green()
            else:
                desc = f"😈 **خدعكم {self.spy.mention}!** الكلمة: **{self.word}** (+80 نقطة له: `{add_points(self.spy.id, 80)}`)"
                col = discord.Color.red()

            await interaction.response.edit_message(
                embed=mjrm_embed(title="🏁 نتيجة برا السالفة", description=desc, color=col),
                view=view,
            )


class SpyRevealView(BaseGameView):
    def __init__(
        self,
        host: discord.Member,
        players: list[discord.Member],
        cat: str,
        word: str,
        spy: discord.Member,
        channel_id: int,
    ):
        super().__init__(timeout=300, channel_id=channel_id)
        self.host = host
        self.players = players
        self.cat = cat
        self.word = word
        self.spy = spy

    @discord.ui.button(label="اكشف دوري سراً", emoji="👁️", style=discord.ButtonStyle.primary)
    async def rev(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed:
            await interaction.response.send_message("⏳ انتهت اللعبة!", ephemeral=True)
            return
        if interaction.user.id not in [p.id for p in self.players]:
            await interaction.response.send_message("❌ لست مشاركاً!", ephemeral=True)
            return
        if interaction.user.id == self.spy.id:
            msg = f"🕵️ **أنت برا السالفة!** التصنيف: **{self.cat}**"
        else:
            msg = f"✅ **داخل السالفة!** التصنيف: **{self.cat}** | الكلمة: **{self.word}**"
        await interaction.response.send_message(msg, ephemeral=True)

    @discord.ui.button(label="بدء التصويت", emoji="🗳️", style=discord.ButtonStyle.danger)
    async def vot(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id:
            await interaction.response.send_message("❌ المنظم فقط!", ephemeral=True)
            return
        view = BaseGameView(timeout=180, channel_id=self.channel_id)
        view.add_item(SpyVoteSelect(self.players, self.spy, self.word, self.channel_id))
        register_game(self.channel_id, self.host.id, "برا السالفة", view)
        await interaction.response.edit_message(
            embed=mjrm_embed(title="🗳️ صوّتوا الآن!", color=discord.Color.orange()),
            view=view,
        )


class SpyLobbyView(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int):
        super().__init__(timeout=180, channel_id=channel_id)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        embed = mjrm_embed(
            title="🕵️ ✦ Mjrm Games | برا السالفة",
            description="اضغط **انضمام** (3-10 لاعبين)",
            color=discord.Color.purple(),
        )
        embed.add_field(
            name=f"👥 ({len(self.players)}/10)",
            value="\n".join([f"• {m.mention}" for m in self.players.values()]),
        )
        embed.set_footer(text=f"المنظم: {self.host.display_name} • لإغلاق اللعبة: /endgame")
        return embed

    @discord.ui.button(label="انضمام", emoji="➕", style=discord.ButtonStyle.success)
    async def jn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or self.started or interaction.user.id in self.players or len(self.players) >= 10:
            await interaction.response.send_message("⚠️ مسجل أو ممتلئ!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء", emoji="🚀", style=discord.ButtonStyle.primary)
    async def st(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id or len(self.players) < 3:
            await interaction.response.send_message("⚠️ تحتاج 3 لاعبين والمنظم!", ephemeral=True)
            return
        self.started = True
        pl = list(self.players.values())
        cat = random.choice(list(SPY_TOPICS.keys()))
        word = random.choice(SPY_TOPICS[cat])
        spy = random.choice(pl)
        rv = SpyRevealView(self.host, pl, cat, word, spy, self.channel_id)
        register_game(self.channel_id, self.host.id, "برا السالفة", rv)
        embed = mjrm_embed(
            title="🕵️ بدأت برا السالفة!",
            description=f"📂 التصنيف: `{cat}`",
            color=discord.Color.purple(),
        )
        await interaction.response.edit_message(embed=embed, view=rv)


# ===================== 9. تحدي صديق من داخل القائمة =====================
class FriendChallengeModal(discord.ui.Modal, title="⚔️ تحدي صديق"):
    friend_input = discord.ui.TextInput(
        label="اكتب ID الصديق أو اسمه في السيرفر",
        placeholder="مثال: 123456789012345678 أو اسم الصديق",
        required=True,
        max_length=100,
    )
    game_type = discord.ui.TextInput(
        label="نوع اللعبة (اكتب: xo أو rps)",
        placeholder="xo = إكس أو | rps = حجرة ورقة مقص",
        default="xo",
        required=True,
        max_length=10,
    )

    def __init__(self, challenger: discord.Member, channel_id: int):
        super().__init__()
        self.challenger = challenger
        self.channel_id = channel_id

    def _find_member(self, guild: discord.Guild | None, raw: str) -> discord.Member | None:
        if not guild:
            return None
        cleaned = raw.strip().lstrip("<@!").rstrip(">")
        if cleaned.isdigit():
            member = guild.get_member(int(cleaned))
            if member:
                return member
        lower_raw = raw.strip().lower()
        for m in guild.members:
            if m.name.lower() == lower_raw or m.display_name.lower() == lower_raw:
                return m
        return None

    async def on_submit(self, interaction: discord.Interaction):
        if self.channel_id in ACTIVE_GAMES:
            active_name = ACTIVE_GAMES[self.channel_id]["name"]
            await interaction.response.send_message(
                f"⚠️ توجد لعبة نشطة حالياً (**{active_name}**). أنهِها عبر `/endgame` أولاً.",
                ephemeral=True,
            )
            return

        opponent = self._find_member(interaction.guild, self.friend_input.value)
        if not opponent or opponent.bot or opponent.id == self.challenger.id:
            await interaction.response.send_message(
                "❌ لم يتم العثور على صديق صالح! تأكد من كتابة ID الصديق أو اسمه بشكل صحيحيح.",
                ephemeral=True,
            )
            return

        gtype = self.game_type.value.strip().lower()
        if gtype in ("rps", "حجرة", "حجرة ورقة مقص"):
            v = RPSChallengeView(self.challenger, opponent, self.channel_id)
            register_game(self.channel_id, self.challenger.id, "حجرة ورقة مقص", v)
            embed = mjrm_embed(
                title="⚔️ ✦ Mjrm Games | تحدي حجرة ورقة مقص",
                description=f"{self.challenger.mention} يتحدى {opponent.mention}! اختر حركتك بالأسفل.",
                color=discord.Color.blurple(),
            )
            await interaction.response.edit_message(content=None, embed=embed, view=v)
        else:
            v = XOView(self.challenger, opponent, self.channel_id)
            register_game(self.channel_id, self.challenger.id, "إكس أو", v)
            await interaction.response.edit_message(
                content=f"⚔️ **تحدي إكس أو:** {self.challenger.mention} (❌) ضد {opponent.mention} (⭕)\n🎮 **الدور الآن على: {self.challenger.mention}**",
                embed=None,
                view=v,
            )




# ===================== ألعاب جماعية جديدة | MJRM PARTY =====================
PARTY_QUIZ = [
    ("ما الكوكب المعروف بالكوكب الأحمر؟", ["المريخ", "الزهرة", "زحل"], 0),
    ("كم ضلعاً للمثلث؟", ["أربعة", "ثلاثة", "خمسة"], 1),
    ("ما أكبر محيط في العالم؟", ["الأطلسي", "الهندي", "الهادئ"], 2),
    ("ما عاصمة اليابان؟", ["طوكيو", "سيول", "بكين"], 0),
    ("كم دقيقة في الساعة؟", ["ستون", "خمسون", "سبعون"], 0),
]

class MjrmPartyRoundView(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int, mode: str):
        super().__init__(timeout=120, channel_id=channel_id)
        self.host = host
        self.mode = mode
        self.votes: dict[int, int] = {}
        self.players: dict[int, str] = {host.id: host.display_name}
        self.question = random.choice(PARTY_QUIZ) if mode == "quiz" else None
        self.winner = random.randrange(3)
        self.finished = False

    def card(self):
        if self.mode == "quiz":
            q, opts, _ = self.question
            desc = f"**{q}**\n\n" + "\n".join(f"{i+1}. {v}" for i,v in enumerate(opts)) + "\n\nاضغط الإجابة الصحيحيحة. أول إجابة صحيحيحة تفوز بـ 25 نقطة."
            title = "🧠 تحدي العباقرة"
        elif self.mode == "treasure":
            desc = "اختر صندوقاً واحداً من الصناديق الثلاثة. يوجد كنز واحد فقط!\n\nكل عضو يملك محأولة واحدة، والفائز يحصل على 30 نقطة."
            title = "💎 صيد الكنز"
        else:
            desc = "🗳️ تصويت مملكة الخونة: اختر أحد الخيارات الثلاثة. أكثر اختيار يحصل على الأصوات يفوز صاحبه بـ 20 نقطة عند نهاية الجولة."
            title = "👑 مملكة الخونة"
        e = mjrm_embed(title=title, description=desc, color=discord.Color.from_rgb(*MJRM_PURPLE))
        e.add_field(name="👥 المشاركون", value=str(len(self.players)), inline=True)
        e.add_field(name="🎮 الحالة", value="الجولة مفتوحة", inline=True)
        return e

    async def choose(self, interaction: discord.Interaction, choice: int):
        if self.finished or self.force_closed:
            await interaction.response.send_message("انتهت الجولة بالفعل.", ephemeral=True); return
        uid = interaction.user.id
        if uid in self.votes:
            await interaction.response.send_message("سجلت اختيارك مسبقاً!", ephemeral=True); return
        self.players[uid] = interaction.user.display_name
        self.votes[uid] = choice
        if self.mode == "quiz":
            correct = self.question[2]
            if choice == correct:
                self.finished = True; self.disable_all(); clear_game(self.channel_id, self)
                add_points(uid, 25)
                await interaction.response.edit_message(embed=mjrm_embed(title="🏆 إجابة صحيحيحة!", description=f"{interaction.user.mention} أسرع العباقرة وحصل على **25 نقطة**!\nالإجابة: **{self.question[1][correct]}**", color=discord.Color.gold()), view=self)
                return
            await interaction.response.send_message("❌ إجابة خاطئة، حأول في الجولة القادمة!", ephemeral=True)
            return
        if self.mode == "treasure":
            if choice == self.winner:
                self.finished = True; self.disable_all(); clear_game(self.channel_id, self)
                add_points(uid, 30)
                await interaction.response.edit_message(embed=mjrm_embed(title="💎 عُثر على الكنز!", description=f"مبروك {interaction.user.mention}! ربحت **30 نقطة**.", color=discord.Color.gold()), view=self)
                return
            await interaction.response.send_message("📦 صندوق فارغ! انتهت محأولتك، انتظر الجولة التالية.", ephemeral=True)
            return
        await interaction.response.send_message("🗳️ تم تسجيل صوتك بنجاح!", ephemeral=True)

    @discord.ui.button(label="الخيار الأول", emoji="1️⃣", style=discord.ButtonStyle.primary)
    async def c1(self, i: discord.Interaction, b: discord.ui.Button): await self.choose(i, 0)
    @discord.ui.button(label="الخيار الثاني", emoji="2️⃣", style=discord.ButtonStyle.primary)
    async def c2(self, i: discord.Interaction, b: discord.ui.Button): await self.choose(i, 1)
    @discord.ui.button(label="الخيار الثالث", emoji="3️⃣", style=discord.ButtonStyle.primary)
    async def c3(self, i: discord.Interaction, b: discord.ui.Button): await self.choose(i, 2)
    @discord.ui.button(label="إنهاء التصويت", emoji="🏁", style=discord.ButtonStyle.danger, row=1)
    async def finish_vote(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.mode != "traitor" or interaction.user.id != self.host.id:
            await interaction.response.send_message("هذا الزر لمنظم الجولة فقط.", ephemeral=True); return
        if not self.votes:
            await interaction.response.send_message("لا توجد أصوات بعد.", ephemeral=True); return
        counts = [list(self.votes.values()).count(i) for i in range(3)]
        winning = max(range(3), key=lambda x: counts[x])
        winners = [uid for uid, v in self.votes.items() if v == winning]
        for uid in winners: add_points(uid, 20)
        self.finished = True; self.disable_all(); clear_game(self.channel_id, self)
        await interaction.response.edit_message(embed=mjrm_embed(title="👑 انتهت مملكة الخونة", description=f"الخيار الفائز: **{winning+1}**\nالأصوات: {counts[0]} / {counts[1]} / {counts[2]}\nحصل أصحيحاب الاختيار الفائز على **20 نقطة** لكل منهم.", color=discord.Color.gold()), view=self)


# ===================== 11. الألعاب الجماعية الجديدة =====================

CAPITALS = [
    ("السعودية", "الرياض"), ("مصر", "القاهرة"), ("الإمارات", "أبوظبي"), ("قطر", "الدوحة"),
    ("الكويت", "الكويت"), ("البحرين", "المنامة"), ("عُمان", "مسقط"), ("الأردن", "عمّان"),
    ("لبنان", "بيروت"), ("سوريا", "دمشق"), ("العراق", "بغداد"), ("فلسطين", "القدس"),
    ("المغرب", "الرباط"), ("الجزائر", "الجزائر"), ("تونس", "تونس"), ("ليبيا", "طرابلس"),
    ("السودان", "الخرطوم"), ("اليمن", "صنعاء"), ("تركيا", "أنقرة"), ("إيران", "طهران"),
    ("باكستان", "إسلام آباد"), ("الهند", "نيودلهي"), ("فرنسا", "باريس"), ("ألمانيا", "برلين"),
    ("إيطاليا", "روما"), ("إسبانيا", "مدريد"), ("بريطانيا", "لندن"), ("روسيا", "موسكو"),
    ("الصين", "بكين"), ("اليابان", "طوكيو"), ("الولايات المتحدة", "واشنطن"), ("البرازيل", "برازيليا"),
    ("كندا", "أوتاوا"), ("أستراليا", "كانبرا"), ("الأرجنتين", "بوينس آيرس"), ("المكسيك", "مكسيكو سيتي"),
    ("كوريا الجنوبية", "سيول"), ("إندونيسيا", "جاكرتا"), ("ماليزيا", "كوالالمبور"), ("جنوب أفريقيا", "بريتوريا"),
]

FLAGS = [
    ("🇸🇦", "السعودية"), ("🇪🇬", "مصر"), ("🇦🇪", "الإمارات"), ("🇶🇦", "قطر"),
    ("🇰🇼", "الكويت"), ("🇧🇭", "البحرين"), ("🇴🇲", "عُمان"), ("🇯🇴", "الأردن"),
    ("🇱🇧", "لبنان"), ("🇮🇶", "العراق"), ("🇲🇦", "المغرب"), ("🇩🇿", "الجزائر"),
    ("🇹🇳", "تونس"), ("🇹🇷", "تركيا"), ("🇫🇷", "فرنسا"), ("🇩🇪", "ألمانيا"),
    ("🇮🇹", "إيطاليا"), ("🇪🇸", "إسبانيا"), ("🇬🇧", "بريطانيا"), ("🇷🇺", "روسيا"),
    ("🇨🇳", "الصين"), ("🇯🇵", "اليابان"), ("🇺🇸", "أمريكا"), ("🇧🇷", "البرازيل"),
]

CURRENCIES = [
    ("السعودية", "الريال السعودي"), ("مصر", "الجنيه المصري"), ("الإمارات", "الدرهم"),
    ("قطر", "الريال القطري"), ("الكويت", "الدينار الكويتي"), ("الأردن", "الدينار الأردني"),
    ("لبنان", "الليرة اللبنانية"), ("تركيا", "الليرة التركية"), ("أوروبا", "اليورو"),
    ("أمريكا", "الدولار الأمريكي"), ("بريطانيا", "الجنيه الإسترليني"), ("اليابان", "الين"),
]

PROVERBS = [
    ("من جد وجد", "ومن زرع حصد"),
    ("الصبر مفتاح", "الفرج"),
    ("اليد الواحدة", "لا تصفق"),
    ("الجار قبل", "الدار"),
    ("العين بالعين", "والسن بالسن"),
    ("من شب على شيء", "شاب عليه"),
    ("الطيور على أشكالها", "تقع"),
    ("ما كل ما يتمنى المرء", "يدركه"),
    ("اتق شر من", "أحسنت إليه"),
    ("القناعة كنز", "لا يفنى"),
    ("من طلب العلا", "سهر الليالي"),
    ("خير الكلام", "ما قل ودل"),
    ("العلم في الصغر", "كالنقش على الحجر"),
    ("إذا تم العقل", "نقص الكلام"),
]

CULTURAL_QUESTIONS = [
    ("ما هي عاصمة السعودية؟", "الرياض", ["الرياض", "جدة", "مكة", "الدمام"]),
    ("في أي عام تأسست المملكة العربية السعودية؟", "1932", ["1932", "1902", "1920", "1945"]),
    ("من هو مؤلف كتاب 'الأيام'؟", "طه حسين", ["طه حسين", "نجيب محفوظ", "عباس العقاد", "جبران خليل جبران"]),
    ("ما هي أكبر قارة في العالم؟", "آسيا", ["آسيا", "أفريقيا", "أوروبا", "أمريكا"]),
    ("كم عدد أركان الإسلام؟", "5", ["5", "6", "4", "7"]),
    ("من بنى الأهرامات؟", "الفراعنة", ["الفراعنة", "الرومان", "اليونانيون", "البابليون"]),
    ("ما هو أطول نهر في العالم؟", "النيل", ["النيل", "الأمازون", "اليانغتسي", "المسيسيبي"]),
    ("من هو مؤسس المملكة العربية السعودية؟", "الملك عبدالعزيز", ["الملك عبدالعزيز", "الملك سعود", "الملك فيصل", "الملك خالد"]),
    ("كم عدد سور القرآن الكريم؟", "114", ["114", "110", "120", "100"]),
    ("ما هي عاصمة اليابان؟", "طوكيو", ["طوكيو", "أوساكا", "كيوتو", "هيروشيما"]),
    ("من اكتشف أمريكا؟", "كريستوفر كولومبوس", ["كريستوفر كولومبوس", "فاسكو دا غاما", "ماجلان", "ابن بطوطة"]),
    ("ما هو أسرع حيوان بري؟", "الفهد", ["الفهد", "الأسد", "الغزال", "الحصان"]),
]

QUOTES = [
    ("العلم في الصغر كالنقش على الحجر", "مثل عربي"),
    ("من جد وجد ومن زرع حصد", "مثل عربي"),
    ("إذا لم تستحِ فاصنع ما شئت", "حديث نبوي"),
    ("الوقت كالسيف إن لم تقطعه قطعك", "مثل عربي"),
    ("النجاح رحلة وليس محطة", "قول مأثور"),
]

class QuizChoiceView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int, title: str, question: str, correct: str, options: list[str], points: int = 30):
        super().__init__(timeout=30, channel_id=channel_id)
        self.host_id = host_id
        self.answered = False
        self.correct = correct
        self.points = points
        self.title = title
        self.question = question
        random.shuffle(options)
        for i, opt in enumerate(options):
            btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.secondary, custom_id=f"quiz_{i}")
            btn.callback = self.make_callback(opt)
            self.add_item(btn)

    async def on_timeout(self):
        if not self.answered:
            self.answered = True
            self.disable_all()
            clear_game(self.channel_id, self)
            # Auto result on timeout
            try:
                channel = self.message.channel if hasattr(self, "message") else None
            except:
                channel = None
        await super().on_timeout()

    def make_callback(self, option: str):
        async def callback(interaction: discord.Interaction):
            if self.answered:
                await interaction.response.send_message("اللعبة انتهت!", ephemeral=True)
                return
            self.answered = True
            self.disable_all()
            clear_game(self.channel_id, self)
            if option == self.correct:
                pts = add_points(interaction.user.id, self.points)
                desc = f"🏆 **{interaction.user.display_name}** أجاب بشكل صحيحيح!\nالإجابة: **{self.correct}**\n+{self.points} نقطة (رصيده: `{pts}`)"
                color = discord.Color.green()
            else:
                desc = f"❌ إجابة خاطئة من **{interaction.user.display_name}**\nالإجابة الصحيحيحة: **{self.correct}**"
                color = discord.Color.red()
            embed = mjrm_embed(title=self.title, description=desc, color=color)
            await interaction.response.edit_message(embed=embed, view=self)
        return callback

    def build_embed(self):
        return mjrm_embed(
            title=self.title,
            description=f"**{self.question}**\n\nاختر الإجابة الصحيحيحة بسرعة!",
            color=discord.Color.from_rgb(*MJRM_GOLD),
        )


class FastTypingView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=35, channel_id=channel_id)
        self.host_id = host_id
        self.answered = False
        sentences = [
            "Mjrm Games أفضل بوت ألعاب",
            "النجاح يحتاج إلى صبر وعمل",
            "السعودية وطن العز والفخر",
            "السرعة والدقة مفتاح الفوز",
            "نلعب وننافس ونستمتع معاً",
        ]
        self.sentence = random.choice(sentences)

    def build_embed(self):
        return mjrm_embed(
            title="⌨️ ✦ Mjrm Games | أسرع كتابة",
            description=f"**اكتب الجملة التالية بالضبط:**\n\n`{self.sentence}`\n\nأول من يكتبها بشكل صحيحيح يفوز بـ **30 نقطة**!",
            color=discord.Color.from_rgb(*MJRM_BLUE),
        )

    @discord.ui.button(label="أكتب الإجابة", style=discord.ButtonStyle.success, emoji="⌨️")
    async def type_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت اللعبة!", ephemeral=True)
            return
        await interaction.response.send_modal(TypingModal(self))


class TypingModal(discord.ui.Modal, title="اكتب الجملة"):
    text = discord.ui.TextInput(label="الجملة", style=discord.TextStyle.short, max_length=100)

    def __init__(self, view: FastTypingView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        if self.text.value.strip() == self.view.sentence:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 35)
            embed = mjrm_embed(
                title="🏆 فائز أسرع كتابة!",
                description=f"**{interaction.user.display_name}** كتب الجملة أولاً!\n+35 نقطة (رصيده: `{pts}`)",
                color=discord.Color.green(),
            )
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ الجملة غير مطابقة، حأول مرة أخرى!", ephemeral=True)


class QuickMathView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=30, channel_id=channel_id)
        self.host_id = host_id
        self.answered = False
        a = random.randint(8, 40)
        b = random.randint(3, 12)
        ops = ["+", "-", "×"]
        op = random.choice(ops)
        if op == "+":
            self.answer = a + b
        elif op == "-":
            self.answer = a - b
        else:
            self.answer = a * b
        self.question = f"{a} {op} {b}"

    def build_embed(self):
        return mjrm_embed(
            title="⚡ ✦ Mjrm Games | الحساب السريع",
            description=f"**حل بسرعة:**\n\n`{self.question} = ؟`\n\nأول إجابة صحيحيحة = **25 نقطة**",
            color=discord.Color.from_rgb(*MJRM_GOLD),
        )

    @discord.ui.button(label="أجب", style=discord.ButtonStyle.success, emoji="⚡")
    async def math_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(MathModal(self))


class MathModal(discord.ui.Modal, title="الناتج"):
    ans = discord.ui.TextInput(label="اكتب الرقم فقط")

    def __init__(self, view: QuickMathView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        try:
            val = int(self.ans.value.strip())
        except:
            await interaction.response.send_message("أدخل رقماً فقط!", ephemeral=True)
            return
        if val == self.view.answer:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 35)
            embed = mjrm_embed(
                title="🏆 فائز الحساب السريع!",
                description=f"**{interaction.user.display_name}** أجاب أولاً!\nالإجابة: `{self.view.answer}`\n+35 نقطة (رصيده: `{pts}`)",
                color=discord.Color.green(),
            )
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ خطأ، حأول مرة أخرى!", ephemeral=True)


# ===================== ألعاب إضافية =====================

class WordChainView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=60, channel_id=channel_id)
        self.host_id = host_id
        self.last_word = random.choice(["كتاب", "سيارة", "مدرسة", "قلم", "بيت"])
        self.used = {self.last_word}
        self.scores = {}
        self.finished = False

    def build_embed(self):
        return mjrm_embed(
            title="🔗 Mjrm Games | لعبة السلسلة",
            description=f"**آخر كلمة:** `{self.last_word}`\n\nاكتب كلمة تبدأ بآخر حرف: **{self.last_word[-1]}**\nأول كلمة صحيحيحة = نقاط!",
            color=discord.Color.from_rgb(*MJRM_BLUE),
        )

    @discord.ui.button(label="أكتب كلمة", style=discord.ButtonStyle.success, emoji="🔗")
    async def word_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.finished:
            await interaction.response.send_message("انتهت اللعبة!", ephemeral=True)
            return
        await interaction.response.send_modal(ChainModal(self))


class ChainModal(discord.ui.Modal, title="كلمة السلسلة"):
    word = discord.ui.TextInput(label="اكتب كلمة تبدأ بالحرف المطلوب")

    def __init__(self, view: WordChainView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        w = self.word.value.strip()
        if not w or w in self.view.used or not w.startswith(self.view.last_word[-1]):
            await interaction.response.send_message("❌ كلمة غير صالحة!", ephemeral=True)
            return
        self.view.used.add(w)
        self.view.last_word = w
        pts = add_points(interaction.user.id, 15)
        self.view.scores[interaction.user.id] = self.view.scores.get(interaction.user.id, 0) + 15
        await interaction.response.send_message(f"✅ `{w}` صحيحيحة! +15 نقطة (رصيدك: {pts})", ephemeral=True)


class EliminationView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=90, channel_id=channel_id)
        self.host_id = host_id
        self.alive = set()
        self.round = 0
        self.finished = False
        self.current_q = None

    def build_embed(self):
        return mjrm_embed(
            title="⚡ Mjrm Games | إقصاء سريع",
            description="اضغط **انضم** ثم ستبدأ الأسئلة.\nمن يجاوب غلط يُقصى حتى يتبقى فائز!",
            color=discord.Color.from_rgb(*MJRM_GOLD),
        )

    @discord.ui.button(label="انضم", style=discord.ButtonStyle.primary, emoji="⚡")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.alive.add(interaction.user.id)
        await interaction.response.send_message(f"✅ انضممت! عدد اللاعبين: {len(self.alive)}", ephemeral=True)


class MemoryView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=40, channel_id=channel_id)
        self.host_id = host_id
        self.sequence = [str(random.randint(1, 9)) for _ in range(4)]
        self.answered = False

    def build_embed(self):
        return mjrm_embed(
            title="🧠 Mjrm Games | تحدي الذاكرة",
            description=f"**احفظ التسلسل:**\n\n`{' - '.join(self.sequence)}`\n\nبعد قليل سيختفي، اكتب التسلسل!",
            color=discord.Color.from_rgb(*MJRM_PURPLE),
        )

    @discord.ui.button(label="أكتب التسلسل", style=discord.ButtonStyle.success, emoji="🧠")
    async def mem_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(MemoryModal(self))


class MemoryModal(discord.ui.Modal, title="التسلسل"):
    seq = discord.ui.TextInput(label="اكتب الأرقام مفصولة بمسافة أو -")

    def __init__(self, view: MemoryView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        user_seq = self.seq.value.replace("-", " ").split()
        if user_seq == self.view.sequence:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 40)
            embed = mjrm_embed(title="🏆 فائز تحدي الذاكرة!", description=f"**{interaction.user.display_name}** تذكر التسلسل!\n+40 نقطة (رصيده: `{pts}`)", color=discord.Color.green())
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ تسلسل خاطئ!", ephemeral=True)


class CategoryQuizView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=35, channel_id=channel_id)
        self.host_id = host_id
        self.answered = False
        categories = {
            "سعودي": [("عاصمة السعودية؟", "الرياض", ["الرياض", "جدة", "مكة", "الدمام"])],
            "رياضة": [("كم لاعب في فريق كرة القدم؟", "11", ["11", "10", "12", "9"])],
            "عام": [("أكبر قارة؟", "آسيا", ["آسيا", "أفريقيا", "أوروبا", "أمريكا"])],
        }
        cat = random.choice(list(categories.keys()))
        q, correct, opts = random.choice(categories[cat])
        self.title = f"📚 من يعرف أكثر؟ ({cat})"
        self.question = q
        self.correct = correct
        self.options = opts
        random.shuffle(self.options)
        for i, opt in enumerate(self.options):
            btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.secondary)
            btn.callback = self.make_cb(opt)
            self.add_item(btn)

    def make_cb(self, option):
        async def cb(interaction: discord.Interaction):
            if self.answered:
                await interaction.response.send_message("انتهت!", ephemeral=True)
                return
            self.answered = True
            self.disable_all()
            clear_game(self.channel_id, self)
            if option == self.correct:
                pts = add_points(interaction.user.id, 25)
                desc = f"🏆 **{interaction.user.display_name}** أجاب صحيح!\n+25 نقطة (رصيده: `{pts}`)"
                color = discord.Color.green()
            else:
                desc = f"❌ خطأ. الإجابة: **{self.correct}**"
                color = discord.Color.red()
            embed = mjrm_embed(title=self.title, description=desc, color=color)
            await interaction.response.edit_message(embed=embed, view=self)
        return cb

    def build_embed(self):
        return mjrm_embed(title=self.title, description=f"**{self.question}**", color=discord.Color.from_rgb(*MJRM_GOLD))


# ===================== ألعاب الذكاء الجماعية =====================

class ReverseWordView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=30, channel_id=channel_id)
        self.host_id = host_id
        self.word = random.choice(["كتاب", "مدرسة", "سيارة", "قلم", "بيت", "شمس", "قمر"])
        self.reversed = self.word[::-1]
        self.answered = False

    def build_embed(self):
        return mjrm_embed(
            title="🔄 Mjrm Games | عكس الكلمة",
            description=f"**اكتب الكلمة معكوسة:**\n\n`{self.word}`\n\nأول إجابة صحيحيحة = 25 نقطة!",
            color=discord.Color.from_rgb(*MJRM_BLUE),
        )

    @discord.ui.button(label="أكتب العكس", style=discord.ButtonStyle.success, emoji="🔄")
    async def rev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(ReverseModal(self))


class ReverseModal(discord.ui.Modal, title="الكلمة معكوسة"):
    ans = discord.ui.TextInput(label="اكتب الكلمة معكوسة")

    def __init__(self, view: ReverseWordView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        if self.ans.value.strip() == self.view.reversed:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 25)
            embed = mjrm_embed(title="🏆 فائز عكس الكلمة!", description=f"**{interaction.user.display_name}** كتبها صحيح!\n+25 نقطة (رصيده: `{pts}`)", color=discord.Color.green())
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ إجابة خاطئة!", ephemeral=True)


class PatternView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=35, channel_id=channel_id)
        self.host_id = host_id
        patterns = [
            ("2, 4, 6, 8, ?", "10"),
            ("1, 3, 5, 7, ?", "9"),
            ("5, 10, 15, 20, ?", "25"),
            ("أ، ب، ت، ث، ?", "ج"),
        ]
        self.pattern, self.answer = random.choice(patterns)
        self.answered = False

    def build_embed(self):
        return mjrm_embed(
            title="🔢 Mjrm Games | أكمل النمط",
            description=f"**أكمل التسلسل:**\n\n`{self.pattern}`\n\nأول إجابة صحيحيحة = 30 نقطة!",
            color=discord.Color.from_rgb(*MJRM_GOLD),
        )

    @discord.ui.button(label="أكتب الإجابة", style=discord.ButtonStyle.success, emoji="🔢")
    async def pat_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(PatternModal(self))


class PatternModal(discord.ui.Modal, title="إكمال النمط"):
    ans = discord.ui.TextInput(label="اكتب الرقم أو الحرف التالي")

    def __init__(self, view: PatternView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        if self.ans.value.strip() == self.view.answer:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 30)
            embed = mjrm_embed(title="🏆 فائز أكمل النمط!", description=f"**{interaction.user.display_name}** أكمل النمط!\n+30 نقطة (رصيده: `{pts}`)", color=discord.Color.green())
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ إجابة خاطئة!", ephemeral=True)


class SaudiQuizView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=30, channel_id=channel_id)
        self.host_id = host_id
        questions = [
            ("ما عاصمة السعودية؟", "الرياض", ["الرياض", "جدة", "مكة", "الدمام"]),
            ("في أي عام تأسست المملكة؟", "1932", ["1932", "1902", "1925", "1945"]),
            ("من هو مؤسس المملكة؟", "الملك عبدالعزيز", ["الملك عبدالعزيز", "الملك سعود", "الملك فيصل", "الملك خالد"]),
            ("ما عملة السعودية؟", "الريال", ["الريال", "الدينار", "الدرهم", "الجنيه"]),
        ]
        self.q, self.correct, self.opts = random.choice(questions)
        self.answered = False
        random.shuffle(self.opts)
        for opt in self.opts:
            btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.secondary)
            btn.callback = self.make_cb(opt)
            self.add_item(btn)

    def make_cb(self, option):
        async def cb(interaction: discord.Interaction):
            if self.answered:
                await interaction.response.send_message("انتهت!", ephemeral=True)
                return
            self.answered = True
            self.disable_all()
            clear_game(self.channel_id, self)
            if option == self.correct:
                pts = add_points(interaction.user.id, 25)
                desc = f"🏆 **{interaction.user.display_name}** أجاب صحيح!\n+25 نقطة"
                color = discord.Color.green()
            else:
                desc = f"❌ الإجابة الصحيحيحة: **{self.correct}**"
                color = discord.Color.red()
            embed = mjrm_embed(title="🇸🇦 من يعرف أكثر عن السعودية؟", description=desc, color=color)
            await interaction.response.edit_message(embed=embed, view=self)
        return cb

    def build_embed(self):
        return mjrm_embed(title="🇸🇦 Mjrm Games | أسئلة سعودية", description=f"**{self.q}**", color=discord.Color.from_rgb(*MJRM_PURPLE))


class SynonymView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=30, channel_id=channel_id)
        self.host_id = host_id
        pairs = [("سعيد", "فرحان"), ("كبير", "ضخم"), ("سريع", "خاطف"), ("جميل", "حسن")]
        self.word, self.syn = random.choice(pairs)
        self.answered = False

    def build_embed(self):
        return mjrm_embed(
            title="📝 Mjrm Games | تحدي المترادفات",
            description=f"**ما مرادف كلمة:**\n\n`{self.word}`\n\nأول مرادف صحيحيح = 20 نقطة!",
            color=discord.Color.from_rgb(*MJRM_GOLD),
        )

    @discord.ui.button(label="أكتب المرادف", style=discord.ButtonStyle.success, emoji="📝")
    async def syn_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(SynonymModal(self))


class SynonymModal(discord.ui.Modal, title="المرادف"):
    ans = discord.ui.TextInput(label="اكتب مرادف الكلمة")

    def __init__(self, view: SynonymView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        if self.ans.value.strip() == self.view.syn:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 20)
            embed = mjrm_embed(title="🏆 فائز المترادفات!", description=f"**{interaction.user.display_name}** عرف المرادف!\n+20 نقطة (رصيده: `{pts}`)", color=discord.Color.green())
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ ليس المرادف الصحيحيح!", ephemeral=True)

# ===================== 10. قائمة الألعاب المركزية (/games) =====================
# ===================== 12. ألعاب إضافية متقدمة =====================

class NumberRaceView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=45, channel_id=channel_id)
        self.host_id = host_id
        self.current = 1
        self.max_num = 20
        self.players: dict[int, str] = {}
        self.eliminated: set[int] = set()
        self.finished = False

    def build_embed(self):
        return mjrm_embed(
            title="🔢 ✦ Mjrm Games | سباق الأرقام",
            description=(
                f"**العد التنازلي الجماعي!**\n\n"
                f"ابدأوا العد من **1** إلى **{self.max_num}** بالترتيب.\n"
                f"كل لاعب يكتب الرقم التالي.\n"
                f"من يكتب رقماً خاطئاً أو يكرر يُقصى!\n\n"
                f"**الرقم الحالي المطلوب: `{self.current}`**\n"
                f"اللاعبون النشطون: {len(self.players) - len(self.eliminated)}"
            ),
            color=discord.Color.from_rgb(*MJRM_BLUE),
        )

    @discord.ui.button(label="انضم للسباق", style=discord.ButtonStyle.primary, emoji="🔢")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in self.players:
            self.players[interaction.user.id] = interaction.user.display_name
        await interaction.response.send_message(f"✅ انضممت! الرقم التالي هو `{self.current}`", ephemeral=True)

    @discord.ui.button(label="اكتب الرقم", style=discord.ButtonStyle.success, emoji="✍️")
    async def type_num(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.finished or interaction.user.id in self.eliminated:
            await interaction.response.send_message("أنت خارج أو اللعبة انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(NumberModal(self))


class NumberModal(discord.ui.Modal, title="الرقم التالي"):
    num = discord.ui.TextInput(label="اكتب الرقم")

    def __init__(self, view: NumberRaceView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.finished:
            return
        try:
            val = int(self.num.value.strip())
        except:
            await interaction.response.send_message("أدخل رقماً فقط!", ephemeral=True)
            return
        if val == self.view.current:
            self.view.current += 1
            if self.view.current > self.view.max_num:
                self.view.finished = True
                self.view.disable_all()
                clear_game(self.view.channel_id, self.view)
                pts = add_points(interaction.user.id, 40)
                embed = mjrm_embed(
                    title="🏆 فائز سباق الأرقام!",
                    description=f"**{interaction.user.display_name}** أكمل العد أولاً!\n+40 نقطة (رصيده: `{pts}`)",
                    color=discord.Color.green(),
                )
                await interaction.response.edit_message(embed=embed, view=self.view)
            else:
                await interaction.response.send_message(f"✅ صحيحيح! الرقم التالي: `{self.view.current}`", ephemeral=True)
        else:
            self.view.eliminated.add(interaction.user.id)
            await interaction.response.send_message(f"❌ إجابة خاطئة! الرقم كان `{self.view.current}`. أنت خارج.", ephemeral=True)


class TrueFalseView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=25, channel_id=channel_id)
        self.host_id = host_id
        self.answered = False
        statements = [
            ("الرياض عاصمة السعودية", True),
            ("الأهرامات في المغرب", False),
            ("عدد أركان الإسلام 5", True),
            ("اليابان عاصمتها طوكيو", True),
            ("القمر أكبر من الشمس", False),
            ("السعودية تقع في آسيا", True),
            ("نيوتن اكتشف الجاذبية", True),
            ("الماء يغلي عند 50 درجة", False),
        ]
        self.statement, self.is_true = random.choice(statements)

    def build_embed(self):
        return mjrm_embed(
            title="✅❌ ✦ Mjrm Games | صحيح أو خطأ",
            description=f"**هل هذه الجملة صحيحيحة؟**\n\n`{self.statement}`\n\nأول إجابة صحيحيحة تفوز بـ **20 نقطة**!",
            color=discord.Color.from_rgb(*MJRM_PURPLE),
        )

    @discord.ui.button(label="صحيح", style=discord.ButtonStyle.success, emoji="✅")
    async def true_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle(interaction, True)

    @discord.ui.button(label="خطأ", style=discord.ButtonStyle.danger, emoji="❌")
    async def false_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle(interaction, False)

    async def handle(self, interaction: discord.Interaction, choice: bool):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        self.answered = True
        self.disable_all()
        clear_game(self.channel_id, self)
        correct = choice == self.is_true
        if correct:
            pts = add_points(interaction.user.id, 25)
            desc = f"🏆 **{interaction.user.display_name}** أجاب بشكل صحيحيح!\n+25 نقطة (رصيده: `{pts}`)"
            color = discord.Color.green()
        else:
            desc = f"❌ إجابة خاطئة من **{interaction.user.display_name}**\nالإجابة الصحيحيحة: {'صحيح' if self.is_true else 'خطأ'}"
            color = discord.Color.red()
        embed = mjrm_embed(title="✅❌ نتيجة صحيح أو خطأ", description=desc, color=color)
        await interaction.response.edit_message(embed=embed, view=self)


class WordGuessView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=35, channel_id=channel_id)
        self.host_id = host_id
        self.answered = False
        words = [
            ("عاصمة السعودية", "الرياض"),
            ("أكبر قارة", "آسيا"),
            ("لغة القرآن", "العربية"),
            ("عملة السعودية", "الريال"),
            ("نبي الإسلام", "محمد"),
            ("أول خليفة راشد", "أبو بكر"),
            ("مدينة الحرمين", "مكة"),
        ]
        self.hint, self.answer = random.choice(words)

    def build_embed(self):
        return mjrm_embed(
            title="🔤 ✦ Mjrm Games | خمن الكلمة",
            description=f"**خمن الكلمة من الوصف:**\n\n`{self.hint}`\n\nأول من يكتبها بشكل صحيحيح يفوز بـ **25 نقطة**!",
            color=discord.Color.from_rgb(*MJRM_GOLD),
        )

    @discord.ui.button(label="أكتب الكلمة", style=discord.ButtonStyle.success, emoji="🔤")
    async def guess_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.answered:
            await interaction.response.send_message("انتهت!", ephemeral=True)
            return
        await interaction.response.send_modal(WordGuessModal(self))


class WordGuessModal(discord.ui.Modal, title="الكلمة"):
    word = discord.ui.TextInput(label="اكتب الكلمة")

    def __init__(self, view: WordGuessView):
        super().__init__()
        self.view = view

    async def on_submit(self, interaction: discord.Interaction):
        if self.view.answered:
            await interaction.response.send_message("سبقك أحد!", ephemeral=True)
            return
        if self.word.value.strip() == self.view.answer:
            self.view.answered = True
            self.view.disable_all()
            clear_game(self.view.channel_id, self.view)
            pts = add_points(interaction.user.id, 35)
            embed = mjrm_embed(
                title="🏆 فائز خمن الكلمة!",
                description=f"**{interaction.user.display_name}** خمّن الكلمة!\nالكلمة: `{self.view.answer}`\n+35 نقطة (رصيده: `{pts}`)",
                color=discord.Color.green(),
            )
            await interaction.response.edit_message(embed=embed, view=self.view)
        else:
            await interaction.response.send_message("❌ خطأ، حأول مرة أخرى!", ephemeral=True)


class MultiQuizView(BaseGameView):
    def __init__(self, host_id: int, channel_id: int):
        super().__init__(timeout=90, channel_id=channel_id)
        self.host_id = host_id
        self.scores: dict[int, int] = {}
        self.round = 0
        self.max_rounds = 5
        self.current_correct = None
        self.answered_this_round: set[int] = set()

    def next_question(self):
        self.round += 1
        self.answered_this_round.clear()
        q_data = random.choice(CULTURAL_QUESTIONS + [
            ("ما عاصمة مصر؟", "القاهرة", ["القاهرة", "الإسكندرية", "الجيزة", "أسوان"]),
            ("كم عدد أيام السنة؟", "365", ["365", "360", "366", "350"]),
        ])
        self.question, self.current_correct, self.options = q_data
        random.shuffle(self.options)

    def build_embed(self):
        if self.round == 0:
            self.next_question()
        return mjrm_embed(
            title=f"🧠 ✦ Mjrm Games | من الأسرع؟ (جولة {self.round}/{self.max_rounds})",
            description=f"**{self.question}**\n\nاختر الإجابة الصحيحيحة بسرعة!",
            color=discord.Color.from_rgb(*MJRM_PURPLE),
        )

    async def start_round(self, interaction: discord.Interaction):
        self.next_question()
        embed = self.build_embed()
        # Clear old buttons and add new
        self.clear_items()
        for i, opt in enumerate(self.options):
            btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.secondary)
            btn.callback = self.make_cb(opt)
            self.add_item(btn)
        await interaction.edit_original_response(embed=embed, view=self)

    def make_cb(self, option: str):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id in self.answered_this_round:
                await interaction.response.send_message("أجبت في هذه الجولة!", ephemeral=True)
                return
            self.answered_this_round.add(interaction.user.id)
            if option == self.current_correct:
                self.scores[interaction.user.id] = self.scores.get(interaction.user.id, 0) + 10
                await interaction.response.send_message("✅ صحيحيح! +10", ephemeral=True)
            else:
                await interaction.response.send_message("❌ خطأ", ephemeral=True)
            # Simple: after some time or manually advance - for demo advance on first correct
            if option == self.current_correct and self.round < self.max_rounds:
                await self.start_round(interaction)
            elif self.round >= self.max_rounds:
                self.finished = True
                self.disable_all()
                clear_game(self.channel_id, self)
                if self.scores:
                    winner_id = max(self.scores, key=self.scores.get)
                    winner_pts = self.scores[winner_id]
                    add_points(winner_id, winner_pts)
                    desc = f"🏆 الفائز: <@{winner_id}> بـ {winner_pts} نقطة!"
                else:
                    desc = "لم يفز أحد."
                embed = mjrm_embed(title="🏁 انتهت مسابقة من الأسرع!", description=desc, color=discord.Color.gold())
                await interaction.response.edit_message(embed=embed, view=self)
        return cb



class GamesSelectMenu(discord.ui.Select):
    def __init__(self, launcher_id: int, http_session: aiohttp.ClientSession | None = None):
        self.launcher_id = launcher_id
        self.http_session = http_session
        options = [
            discord.SelectOption(
                label="لعبة المافيا",
                value="mafia",
                description="4-12 لاعب • أدوار سرية بصور مخصصة",
                emoji="🔪",
            ),
            discord.SelectOption(
                label="برا السالفة",
                value="spy",
                description="3-10 لاعبين • اكتشف من لا يعرف الكلمة",
                emoji="🕵️",
            ),
            discord.SelectOption(
                label="الروليت الملكي",
                value="royal",
                description="2-15 لاعب • إقصاء عشوائي والجائزة 100 نقطة",
                emoji="👑",
            ),
            discord.SelectOption(
                label="إكس أو (ضد الذكاء الاصطناعي)",
                value="xo",
                description="تحدي ذكي ضد البوت بضغطة واحدة",
                emoji="❌",
            ),
            discord.SelectOption(
                label="حجرة ورقة مقص (ضد الذكاء الاصطناعي)",
                value="rps",
                description="جولة سريعة ضد البوت واربح 20 نقطة",
                emoji="✂️",
            ),
            discord.SelectOption(
                label="تخمين الرقم (1-10)",
                value="guess",
                description="3 محأولات لتخمين الرقم السري",
                emoji="🔢",
            ),
            discord.SelectOption(
                label="لو خيروك",
                value="wyr",
                description="تصويت جماعي على أصعب الخيارات",
                emoji="🤔",
            ),
            discord.SelectOption(
                label="عجلة الحظ",
                value="roulette",
                description="لف العجلة واربح حتى 60 نقطة",
                emoji="🎰",
            ),
            discord.SelectOption(label="تحدي العباقرة", value="quiz", description="أسئلة سريعة • أول إجابة صحيحيحة تفوز", emoji="🧠"),
            discord.SelectOption(label="صيد الكنز", value="treasure", description="اختر صندوقك واعثر على الكنز", emoji="💎"),
            discord.SelectOption(label="مملكة الخونة", value="traitor", description="تصويت جماعي ومنافسة على النقاط", emoji="👑"),
            discord.SelectOption(label="عواصم الدول", value="capitals", description="خمن عاصمة الدولة • أول إجابة صحيحيحة", emoji="🏛️"),
            discord.SelectOption(label="خمن العلم", value="flags", description="تعرف على العلم • سرعة ودقة", emoji="🚩"),
            discord.SelectOption(label="عملات الدول", value="currencies", description="ما عملة هذه الدولة؟", emoji="💱"),
            discord.SelectOption(label="الحساب السريع", value="quickmath", description="معادلة سريعة • أول يجاوب يفوز", emoji="⚡"),
            discord.SelectOption(label="أسرع كتابة", value="fasttype", description="اكتب الجملة بالضبط بسرعة", emoji="⌨️"),
            discord.SelectOption(label="أكمل المثل", value="proverb", description="أكمل المثل أو العبارة", emoji="📜"),
            discord.SelectOption(label="أسئلة ثقافية", value="cultural", description="معلومات عامة متنوعة", emoji="💡"),
            discord.SelectOption(label="من القائل؟", value="quote", description="من صاحب هذه المقولة؟", emoji="💬"),
            discord.SelectOption(label="سباق الأرقام", value="numrace", description="عد بالترتيب • من يغلط يخرج", emoji="🔢"),
        ]
        super().__init__(placeholder="🎯 اختر اللعبة التي تريد بدءها...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.launcher_id:
            await interaction.response.send_message(
                "❌ هذه القائمة لصاحب الأمر فقط! اكتب `/games` لفتح قائمتك.", ephemeral=True
            )
            return

        cid = interaction.channel_id
        if cid in ACTIVE_GAMES:
            active_name = ACTIVE_GAMES[cid]["name"]
            await interaction.response.send_message(
                f"⚠️ توجد لعبة نشطة حالياً في هذه القناة (**{active_name}**).\nأنهِها أولاً عبر `/endgame` قبل بدء لعبة جديدة.",
                ephemeral=True,
            )
            return

        choice = self.values[0]
        user = interaction.user
        game_titles = {
            "mafia": "MAFIA", "spy": "SPY GAME", "royal": "ROYAL ROULETTE",
            "xo": "TIC TAC TOE", "rps": "ROCK PAPER SCISSORS",
            "guess": "NUMBER GUESS", "wyr": "WOULD YOU RATHER", "roulette": "LUCKY WHEEL",
            "quiz": "GENIUS CHALLENGE", "treasure": "TREASURE HUNT", "traitor": "KINGDOM OF TRAITORS",
            "capitals": "CAPITALS QUIZ", "flags": "GUESS THE FLAG", "currencies": "CURRENCIES",
            "quickmath": "QUICK MATH", "fasttype": "FAST TYPING", "proverb": "COMPLETE PROVERB",
            "cultural": "CULTURAL QUIZ", "quote": "WHO SAID IT", "numrace": "NUMBER RACE", "truefalse": "TRUE OR FALSE", "wordguess": "WORD GUESS", "multiquiz": "FASTEST QUIZ",
        }
        # أقرّ بالتفاعل قبل تجهيز بطاقة اللاعب حتى لا تنتهي مهلة Discord.
        await interaction.response.defer()
        game_card = await create_mjrm_member_card(
            user, "Game Lobby", game_titles.get(choice, "MJRM GAME"),
            "PLAYER AVATAR  •  READY TO PLAY", self.http_session,
        )

        if choice == "mafia":
            v = MafiaLobbyView(user, cid, self.http_session)
            register_game(cid, user.id, "المافيا", v)
            game_embed = v.build_embed()
            game_embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=game_embed, view=v, attachments=[game_card])

        elif choice == "spy":
            v = SpyLobbyView(user, cid)
            register_game(cid, user.id, "برا السالفة", v)
            game_embed = v.build_embed()
            game_embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=game_embed, view=v, attachments=[game_card])

        elif choice == "royal":
            v = RoyalRouletteLobby(user, cid)
            register_game(cid, user.id, "الروليت الملكي", v)
            game_embed = v.build_embed()
            game_embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=game_embed, view=v, attachments=[game_card])

        elif choice == "xo":
            v = XOView(user, None, cid)
            register_game(cid, user.id, "إكس أو", v)
            game_embed = mjrm_embed(title="❌ ✦ Mjrm Games | إكس أو", description=f"دورك يا {user.mention} — ابدأ التحدي!", color=discord.Color.blurple())
            game_embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(
                content=f"🎮 **✦ Mjrm Games | إكس أو — دورك يا {user.mention} (❌):**",
                embed=game_embed, view=v, attachments=[game_card],
            )

        elif choice == "rps":
            v = RPSChallengeView(user, None, cid)
            register_game(cid, user.id, "حجرة ورقة مقص", v)
            embed = mjrm_embed(
                title="✂️ ✦ Mjrm Games | حجرة ورقة مقص",
                description="اختر حركتك بالأسفل لتحدي البوت!",
                color=discord.Color.blurple(),
            )
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(content=None, embed=embed, view=v, attachments=[game_card])

        elif choice == "guess":
            v = GuessView(user.id, cid)
            register_game(cid, user.id, "تخمين الرقم", v)
            game_embed = mjrm_embed(title="🔢 تخمين الرقم", description="اختر الرقم السري بين 1 و 10 — لديك 3 محأولات!", color=discord.Color.blurple())
            game_embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(
                content="🔢 **اختر الرقم السري بين 1 و 10 (لديك 3 محأولات):**",
                embed=game_embed, view=v, attachments=[game_card],
            )

        elif choice == "wyr":
            q1, q2 = random.choice(
                [
                    ("بدون إنترنت سنة كاملة", "بدون جوال سنة كاملة"),
                    ("القدرة على الطيران", "القدرة على الاختفاء"),
                    ("مليون ريال الآن", "10 مليون ريال بعد 10 سنوات"),
                    ("العيش في الماضي", "العيش في المستقبل"),
                    ("قراءة أفكار الناس", "التحكم في الوقت"),
                    ("أن تكون غنياً ومشهوراً", "أن تكون سعيداً ومجهولاً"),
                    ("السفر حول العالم مجاناً", "منزل فاخر مدى الحياة"),
                    ("التحدث بكل اللغات", "العزف على كل الآلات"),
                    ("عدم النوم أبداً", "عدم الأكل أبداً"),
                    ("أن تعيش 100 سنة بصحيحة", "أن تعيش 200 سنة بمرض خفيف"),
                ]
            )
            v = WYRView(q1, q2, cid)
            register_game(cid, user.id, "لو خيروك", v)
            game_embed = v.build_embed()
            game_embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(content=None, embed=game_embed, view=v, attachments=[game_card])

        elif choice == "roulette":
            v = RouletteView(user.id, cid)
            register_game(cid, user.id, "عجلة الحظ", v)
            embed = mjrm_embed(
                title="🎰 ✦ Mjrm Games | عجلة الحظ",
                description="اضغط **لف العجلة!** وجرب حظك الآن!",
                color=discord.Color.gold(),
            )
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(content=None, embed=embed, view=v, attachments=[game_card])

        elif choice in ("quiz", "treasure", "traitor"):
            names = {"quiz": "تحدي العباقرة", "treasure": "صيد الكنز", "traitor": "مملكة الخونة"}
            v = MjrmPartyRoundView(user, cid, choice)
            register_game(cid, user.id, names[choice], v)
            game_embed = v.card()
            game_embed.set_image(url="attachment://mjrm_member_card.png")

        elif choice == "capitals":
            country, capital = random.choice(CAPITALS)
            wrong = random.sample([c for _, c in CAPITALS if c != capital], 3)
            options = [capital] + wrong
            v = QuizChoiceView(user.id, cid, "🏛️ عواصم الدول", f"ما عاصمة {country}؟", capital, options)
            register_game(cid, user.id, "عواصم الدول", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "flags":
            flag, country = random.choice(FLAGS)
            wrong = random.sample([c for f, c in FLAGS if c != country], 3)
            options = [country] + wrong
            v = QuizChoiceView(user.id, cid, "🚩 خمن العلم", f"ما الدولة التي يمثلها هذا العلم؟\n\n{flag}", country, options)
            register_game(cid, user.id, "خمن العلم", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "currencies":
            country, curr = random.choice(CURRENCIES)
            wrong = random.sample([c for _, c in CURRENCIES if c != curr], 3)
            options = [curr] + wrong
            v = QuizChoiceView(user.id, cid, "💱 عملات الدول", f"ما عملة {country}؟", curr, options)
            register_game(cid, user.id, "عملات الدول", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "quickmath":
            v = QuickMathView(user.id, cid)
            register_game(cid, user.id, "الحساب السريع", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "fasttype":
            v = FastTypingView(user.id, cid)
            register_game(cid, user.id, "أسرع كتابة", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "proverb":
            start, end = random.choice(PROVERBS)
            v = QuizChoiceView(user.id, cid, "📜 أكمل المثل", f"أكمل: {start} ...", end, [end] + random.sample([e for s, e in PROVERBS if e != end], min(3, len(PROVERBS)-1)))
            register_game(cid, user.id, "أكمل المثل", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "cultural":
            q, correct, opts = random.choice(CULTURAL_QUESTIONS)
            v = QuizChoiceView(user.id, cid, "💡 أسئلة ثقافية", q, correct, opts)
            register_game(cid, user.id, "أسئلة ثقافية", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "quote":
            quote, author = random.choice(QUOTES)
            wrong = random.sample([a for q, a in QUOTES if a != author], min(3, len(QUOTES)-1))
            options = [author] + wrong
            v = QuizChoiceView(user.id, cid, "💬 من القائل؟", f'"{quote}"', author, options)
            register_game(cid, user.id, "من القائل؟", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

            await interaction.edit_original_response(embed=game_embed, view=v, attachments=[game_card])



        elif choice == "numrace":
            v = NumberRaceView(user.id, cid)
            register_game(cid, user.id, "سباق الأرقام", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "truefalse":
            v = TrueFalseView(user.id, cid)
            register_game(cid, user.id, "صحيح أو خطأ", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "wordguess":
            v = WordGuessView(user.id, cid)
            register_game(cid, user.id, "خمن الكلمة", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "multiquiz":
            v = MultiQuizView(user.id, cid)
            register_game(cid, user.id, "من الأسرع؟", v)
            embed = v.build_embed()
            # Add buttons dynamically
            for i, opt in enumerate(v.options):
                btn = discord.ui.Button(label=opt[:80], style=discord.ButtonStyle.secondary)
                btn.callback = v.make_cb(opt)
                v.add_item(btn)
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])


        elif choice == "chain":
            v = WordChainView(user.id, cid)
            register_game(cid, user.id, "لعبة السلسلة", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "elim":
            v = EliminationView(user.id, cid)
            register_game(cid, user.id, "إقصاء سريع", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "memory":
            v = MemoryView(user.id, cid)
            register_game(cid, user.id, "تحدي الذاكرة", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "category":
            v = CategoryQuizView(user.id, cid)
            register_game(cid, user.id, "من يعرف أكثر؟", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])


        elif choice == "reverse":
            v = ReverseWordView(user.id, cid)
            register_game(cid, user.id, "عكس الكلمة", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "pattern":
            v = PatternView(user.id, cid)
            register_game(cid, user.id, "أكمل النمط", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "saudi":
            v = SaudiQuizView(user.id, cid)
            register_game(cid, user.id, "أسئلة سعودية", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])

        elif choice == "synonym":
            v = SynonymView(user.id, cid)
            register_game(cid, user.id, "تحدي المترادفات", v)
            embed = v.build_embed()
            embed.set_image(url="attachment://mjrm_member_card.png")
            await interaction.edit_original_response(embed=embed, view=v, attachments=[game_card])


        elif choice == "wordle":
            v = WordleView(user.id, cid)
            register_game(cid, user.id, "ووردل عربي", v)
            embed = v.build_embed()
            await interaction.edit_original_response(embed=embed, view=v)
class GamesHubView(discord.ui.View):
    def __init__(self, launcher: discord.Member, channel_id: int, http_session: aiohttp.ClientSession | None = None):
        super().__init__(timeout=180)
        self.launcher = launcher
        self.channel_id = channel_id
        self.add_item(GamesSelectMenu(launcher.id, http_session))

    @discord.ui.button(label="تحدي صديق", emoji="⚔️", style=discord.ButtonStyle.primary, row=1)
    async def challenge_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.launcher.id:
            await interaction.response.send_message("❌ هذه القائمة لصاحب الأمر فقط!", ephemeral=True)
            return
        await interaction.response.send_modal(FriendChallengeModal(self.launcher, self.channel_id))

    @discord.ui.button(label="رصيدي", emoji="💰", style=discord.ButtonStyle.secondary, row=1)
    async def bal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        pts = load_scores().get(str(interaction.user.id), 0)
        await interaction.response.send_message(
            f"💰 رصيدك الحالي يا **{interaction.user.display_name}**: **{pts}** نقطة!",
            ephemeral=True,
        )

    @discord.ui.button(label="المتصدرين", emoji="🏆", style=discord.ButtonStyle.secondary, row=1)
    async def top_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        scores = load_scores()
        if not scores:
            await interaction.response.send_message("📉 لا توجد نقاط مسجلة حتى الآن!", ephemeral=True)
            return
        top_players = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:10]
        desc = "\n".join([f"**{idx}.** <@{uid}> — `{pts}` نقطة" for idx, (uid, pts) in enumerate(top_players, 1)])
        embed = mjrm_embed(title="🏆 لوحة متصدري Mjrm Games", description=desc, color=discord.Color.gold())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="إغلاق القائمة", emoji="🗑️", style=discord.ButtonStyle.danger, row=1)
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.launcher.id:
            await interaction.response.send_message("❌ صاحب القائمة فقط يمكنه إغلاقها!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            await interaction.followup.send("تعذر حذف القائمة، لكن يمكنك تجاهلها.", ephemeral=True)


# ===================== إعداد البوت والترحيب والأوامر =====================
intents = discord.Intents.default()
intents.members = True
intents.message_content = True


class MjrmGamesBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self.http_session: aiohttp.ClientSession | None = None
        self.synced_once = False

    async def setup_hook(self):
        self.http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))

    async def close(self):
        if self.http_session and not self.http_session.closed:
            await self.http_session.close()
        await super().close()


bot = MjrmGamesBot()


@bot.event
async def on_ready():
    if not bot.synced_once:
        try:
            await bot.tree.sync()
            bot.synced_once = True
        except Exception as e:
            print(f"⚠️ خطأ أثناء مزامنة الأوامر: {e}")
    try:
        await bot.change_presence(activity=discord.Game(name="✦ Mjrm Games | /games"))
    except Exception:
        pass
    print(f"🚀 Mjrm Games Ready on Railway: {bot.user}")


@bot.event
async def on_member_join(member: discord.Member):
    if member.bot:
        return
    channel = find_welcome_channel(member.guild)
    if not channel:
        return
    try:
        card = await create_welcome_card(member, bot.http_session)
        embed = mjrm_embed(
            title=f"🎉 أهلاً بك في {member.guild.name}!",
            description=f"مرحباً {member.mention} في سيرفر **{member.guild.name}**!",
            color=discord.Color.blurple(),
        )
        embed.set_image(url="attachment://mjrm_welcome.png")
        await channel.send(content=member.mention, embed=embed)
    except Exception as e:
        print(f"⚠️ تعذر إرسال الترحيب للعضو {member.id}: {e}")



async def create_games_menu_card(session, server_name: str, pts: int) -> discord.File:
    """بطاقة مصورة كاملة لقائمة الألعاب مع خلفية"""
    width, height = 1000, 620
    # خلفية داكنة بنفسجية
    image = Image.new("RGB", (width, height), (25, 10, 45))
    draw = ImageDraw.Draw(image, "RGBA")
    
    # تدرج بسيط
    for y in range(height):
        alpha = int(40 + (y / height) * 60)
        draw.line([(0, y), (width, y)], fill=(108, 60, 225, alpha))
    
    # إطار ذهبي
    draw.rounded_rectangle((20, 20, width-20, height-20), radius=25, outline=(224, 183, 82), width=4)
    
    # عنوان
    title_font = get_font(48, True)
    draw.text((width//2, 70), "MJRM GAMES", font=title_font, fill=(224, 183, 82), anchor="mm")
    draw.text((width//2, 120), "مركز الألعاب", font=get_font(32), fill=(255, 255, 255), anchor="mm")
    
    # وصف
    desc = f"مرحباً بك في صالة ألعاب {server_name}"
    draw.text((width//2, 180), desc, font=get_font(24), fill=(200, 200, 220), anchor="mm")
    
    # قائمة الألعاب (مختصرة)
    games_text = [
        "🔪 المافيا    🕵️ برا السالفة    👑 الروليت",
        "🤔 لو خيروك    🏛️ عواصم    🚩 أعلام",
        "❌ إكس أو    ✂️ حجرة ورقة مقص    🔢 تخمين",
        "⚡ حساب سريع    ⌨️ أسرع كتابة    🧠 تحدي"
    ]
    y_pos = 260
    for line in games_text:
        draw.text((width//2, y_pos), line, font=get_font(26), fill=(255, 255, 255), anchor="mm")
        y_pos += 50
    
    # رصيد
    draw.text((width//2, height-80), f"رصيدك: {pts} نقطة", font=get_font(28, True), fill=(224, 183, 82), anchor="mm")
    draw.text((width//2, height-40), "اختر لعبتك من القائمة أدناه", font=get_font(20), fill=(180, 180, 200), anchor="mm")
    
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    return discord.File(buffer, filename="mjrm_games_menu.png")


@bot.tree.command(name="games", description="افتح مركز الألعاب واختر لعبتك")
async def games_cmd(interaction: discord.Interaction):
    # أقرّ باستلام الأمر فوراً حتى لا تنتهي مهلة Discord أثناء تجهيز القائمة.
    await interaction.response.defer(thinking=True)
    try:
        pts = load_scores().get(str(interaction.user.id), 0)
        server_name = interaction.guild.name if interaction.guild else "الرسائل الخاصة"
        embed = mjrm_embed(
            title="🎮 ✦ مركز ألعاب Mjrm Games ✦",
            description=(
                f"مرحباً بك في صالة ألعاب **{server_name}**!\n"
                "اختر لعبتك من القائمة أدناه، واستمتع بتجربة Mjrm Games:\n\n"
                "**👥 الألعاب الجماعية:**\n"
                "🔪 **المافيا** • 🕵️ **برا السالفة** • 👑 **الروليت الملكي** • 🤔 **لو خيروك**\n"
                "🏛️ **عواصم الدول** • 🚩 **خمن العلم** • 💱 **عملات الدول** • 📜 **أكمل المثل**\n"
                "💡 **أسئلة ثقافية** • 💬 **من القائل؟** • 🔢 **سباق الأرقام**\n"
                "✅ **صحيح أو خطأ** • 🔤 **خمن الكلمة** • 🧠 **من الأسرع؟**\n\n"
                "**⚡ ألعاب السرعة والتحديات:**\n"
                "❌ **إكس أو** • ✂️ **حجرة ورقة مقص** • 🔢 **تخمين الرقم** • 🎰 **عجلة الحظ**\n"
                "⚡ **الحساب السريع** • ⌨️ **أسرع كتابة** • 🧠 **تحدي العباقرة**\n"
                "💎 **صيد الكنز** • 👑 **مملكة الخونة**\n\n"
                "⚔️ لتحدي صديق: اضغط زر **تحدي صديق**\n"
                "🛑 لإنهاء لعبة جارية: `/endgame`"
            ),
            color=discord.Color.blurple(),
        )
        card = await create_games_menu_card(bot.http_session, server_name, pts)
        embed.set_image(url="attachment://mjrm_games_menu.png")
        embed.set_footer(text=f"رصيدك: {pts} نقطة • Mjrm Games")
        if interaction.guild and interaction.guild.icon:
            embed.set_thumbnail(url=interaction.guild.icon.url)
        view = GamesHubView(interaction.user, interaction.channel_id, bot.http_session)
        await interaction.followup.send(embed=embed, file=card, view=view)
    except Exception:
        logger.exception("فشل تنفيذ أمر /games للمستخدم %s", interaction.user.id)
        await interaction.followup.send(
            "⚠️ تعذر فتح قائمة الألعاب حالياً. تم تسجيل الخطأ؛ حأول مرة أخرى بعد قليل.",
            ephemeral=True,
        )


@bot.tree.command(name="endgame", description="إنهاء وإغلاق اللعبة الحالية في هذه القناة")
async def endgame_cmd(interaction: discord.Interaction):
    cid = interaction.channel_id
    game_info = ACTIVE_GAMES.get(cid)
    if not game_info:
        await interaction.response.send_message("ℹ️ لا توجد أي لعبة نشطة في هذه القناة حالياً.", ephemeral=True)
        return

    is_host = interaction.user.id == game_info["host_id"]
    is_mod = interaction.user.guild_permissions.manage_messages if interaction.guild else False

    if not (is_host or is_mod):
        await interaction.response.send_message(
            "❌ فقط **منظم اللعبة** أو **مشرف السيرفر** يمكنه إنهاء اللعبة!",
            ephemeral=True,
        )
        return

    game_name = game_info["name"]
    view = game_info.get("view")
    if isinstance(view, BaseGameView):
        view.close_by_command()
    clear_game(cid)

    embed = mjrm_embed(
        title="🛑 تم إنهاء وإغلاق اللعبة",
        description=f"تم إغلاق لعبة **{game_name}** بواسطة {interaction.user.mention}.",
        color=discord.Color.red(),
    )
    # card = await create_mjrm_member_card  # disabled for speed in some games(interaction.user, "Game Control", "GAME CLOSED", game_name, bot.http_session, accent=(225,75,85))
    embed.set_image(url="attachment://mjrm_member_card.png")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="balance", description="عرض رصيد النقاط")
async def balance_cmd(interaction: discord.Interaction, member: discord.Member = None):
    target = member or interaction.user
    pts = load_scores().get(str(target.id), 0)
    level = get_level(pts)
    card = await create_mjrm_member_card(target, "Player Profile", "YOUR BALANCE", f"{pts} POINTS  •  {level}", bot.http_session)
    embed = mjrm_embed(title="💰 محفظة نقاط Mjrm", description=f"العضو: {target.mention}\nالرصيد الحالي: **{pts} نقطة**\nالمستوى: **{level}**", color=discord.Color.gold())
    embed.set_image(url="https://i.imgur.com/SO9FNee.jpeg")
    embed.set_image(url="attachment://mjrm_member_card.png")
    await interaction.response.send_message(embed=embed, file=card)


@bot.tree.command(name="top", description="عرض قائمة المتصدرين")
async def top_cmd(interaction: discord.Interaction):
    scores = load_scores()
    if not scores:
        await interaction.response.send_message("📉 لا توجد نقاط!")
        return
    top_players = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:10]
    desc = "\n".join([f"**{idx}.** <@{uid}> — `{pts}` نقطة ({get_level(pts)})" for idx, (uid, pts) in enumerate(top_players, 1)])
    embed = mjrm_embed(title="🏆 لوحة أبطال Mjrm Games", description=desc, color=discord.Color.gold())
    card = await create_mjrm_member_card(interaction.user, "Hall Of Fame", "TOP PLAYERS", "COMPETE  •  WIN  •  LEAD", bot.http_session)
    embed.set_image(url="attachment://mjrm_member_card.png")
    await interaction.response.send_message(embed=embed, file=card)


@bot.tree.command(name="help", description="عرض دليل أوامر Mjrm Games")
async def help_cmd(interaction: discord.Interaction):
    embed = mjrm_embed(
        title="📖 دليل Mjrm Games",
        description=(
            "• `/games` — فتح قائمة الألعاب والبدء بالضغط\n"
            "• `/endgame` — إنهاء وإغلاق اللعبة الحالية في القناة\n"
            "• `/balance` — عرض رصيد النقاط\n"
            "• `/top` — عرض قائمة المتصدرين\n"
            "• `/ping` — فحص سرعة استجابة البوت"
        ),
        color=discord.Color.blurple(),
    )
    embed.set_image(url="https://i.imgur.com/sRtOxnp.jpeg")
    await interaction.response.send_message(embed=embed)


def create_ping_card(latency_ms: int) -> discord.File:
    """Create a branded visual card for the /ping command."""
    width, height = 960, 320
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    # Smooth midnight-purple to deep-blue gradient.
    for y in range(height):
        for x in range(width):
            t = (x / (width - 1) * 0.72) + (y / (height - 1) * 0.28)
            pixels[x, y] = (
                int(30 + 34 * t),
                int(13 + 8 * t),
                int(75 + 95 * t),
            )
    draw = ImageDraw.Draw(image, "RGBA")
    draw.rounded_rectangle((18, 18, width - 18, height - 18), radius=34,
                           outline=(214, 177, 80, 190), width=3)
    draw.ellipse((730, -120, 1040, 190), fill=(151, 54, 190, 55))
    draw.ellipse((-120, 190, 210, 520), fill=(45, 95, 210, 45))
    draw.text((64, 55), "MJRM GAMES  •  NETWORK STATUS", font=get_font(30, True),
              fill=(218, 198, 255, 255))
    draw.text((64, 112), f"{latency_ms} ms", font=get_font(104, True),
              fill=(255, 255, 255, 255), stroke_width=1, stroke_fill=(255, 255, 255, 100))
    draw.rounded_rectangle((68, 250, 330, 286), radius=18, fill=(54, 190, 125, 45),
                           outline=(111, 239, 174, 170), width=2)
    draw.text((88, 254), "●  BOT ONLINE", font=get_font(20, True), fill=(147, 255, 196, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    buffer.seek(0)
    return discord.File(buffer, filename="mjrm_ping.png")


@bot.tree.command(name="ping", description="فحص سرعة استجابة البوت")
async def ping_cmd(interaction: discord.Interaction):
    latency_ms = round(bot.latency * 1000)
    card = create_ping_card(latency_ms)
    embed = mjrm_embed(
        title="🏓 فحص سرعة Mjrm Games",
        description=f"استجابة البوت الحالية: **{latency_ms} ms**",
        color=discord.Color.from_rgb(91, 42, 145),
    )
    embed.set_image(url="attachment://mjrm_ping.png")
    embed.set_thumbnail(url=interaction.user.display_avatar.url)
    embed.set_footer(text="Mjrm Games • Live Gateway Latency")
    await interaction.response.send_message(embed=embed)


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError("متغير DISCORD_TOKEN غير مضبوط في Railway Variables")
    bot.run(token)

# ===================== الردود التلقائية =====================
AUTO_REPLIES = {
    "سلام": "وعليكم السلام ورحمة الله 🌹",
    "السلام عليكم": "وعليكم السلام ورحمة الله وبركاته",
    "كيفك": "الحمد لله بخير، وأنت كيفك؟",
    "كيف حالك": "تمام الحمد لله",
    "شكرا": "العفو 😊",
    "شكراً": "العفو يا بطل",
    "بوت": "أنا هنا! اكتب /games",
    "مرحبا": "أهلاً وسهلاً 🌟",
    "هلا": "هلا والله",
    "صباح الخير": "صباح النور",
    "مساء الخير": "مساء النور",
    "منور": "بنورك",
    "العاب": "اكتب /games لفتح الألعاب",
    "مساعدة": "جرب /help أو /games",
}

@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or not message.content:
        return
    text = message.content.lower()
    for trigger, reply in AUTO_REPLIES.items():
        if trigger in text:
            try:
                await message.reply(reply, mention_author=False)
            except:
                pass
            break
    await bot.process_commands(message)

