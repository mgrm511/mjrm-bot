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
        logger.exception("ØªØ¹Ø°Ø± ÙØ±Ø§Ø¡Ø© ÙÙÙ Ø§ÙÙÙØ§Ø·: %s", exc)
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


# ===================== Ø¨Ø·Ø§ÙØ§Øª ØµÙØ± Ø§ÙÙØ§ÙÙØ§ =====================
ROLE_VISUALS = {
    "ÙØ§ÙÙØ§": ("MAFIA", (220, 38, 38), "Eliminate citizens secretly at night"),
    "Ø·Ø¨ÙØ¨": ("DOCTOR", (22, 163, 74), "Protect one player every night"),
    "ÙØ­ÙÙ": ("DETECTIVE", (37, 99, 235), "Investigate suspects every night"),
    "ÙÙØ§Ø·Ù": ("CITIZEN", (217, 119, 6), "Vote out the Mafia during the day"),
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
    header_text = f"MJRM GAMES  â¢  {server_name.upper()[:28]}"
    draw.text((240, 28), header_text, fill=(175, 185, 205), font=font_brand)
    draw.line([(240, 56), (width - 35, 56)], fill=(255, 255, 255, 30), width=2)

    draw.text((240, 72), title_en, fill=accent_color, font=font_role)

    clean_name = "".join(c for c in member.display_name if ord(c) < 0x10000)[:22] or member.name[:22]
    draw.text((240, 138), f"PLAYER: {clean_name}", fill=(255, 255, 255), font=font_player)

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


# ===================== Ø¨Ø·Ø§ÙØ© Ø§ÙØªØ±Ø­ÙØ¨ ÙÙØ¶ÙÙÙ =====================
async def create_welcome_card(member: discord.Member, session: aiohttp.ClientSession | None = None) -> discord.File:
    width, height = 800, 320
    accent = (99, 102, 241)  # Ø¨ÙÙØ³Ø¬Ù/Ø£Ø²Ø±Ù Ø£ÙÙÙ

    img = Image.new("RGBA", (width, height), (13, 16, 26, 255))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        ratio = y / height
        r = int(13 + 22 * (1 - ratio))
        g = int(16 + 24 * (1 - ratio))
        b = int(26 + 55 * (1 - ratio))
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    # Ø·Ø¨ÙØ© Ø§ÙØ¹ÙØ§ÙØ© Ø§ÙÙØ§Ø¦ÙØ© ØªÙØ±Ø³Ù ÙØ±Ø© ÙØ§Ø­Ø¯Ø© Ø®Ø§Ø±Ø¬ Ø­ÙÙØ§Øª Ø§ÙØ´Ø¨ÙØ© ÙØªÙÙÙÙ Ø§ÙØ¹ÙÙ.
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

    draw.text((255, 34), "MJRM GAMES  â¢  NEW MEMBER", fill=(165, 180, 252), font=font_top)
    draw.line([(255, 64), (width - 40, 64)], fill=(255, 255, 255, 28), width=2)

    draw.text((255, 82), "WELCOME", fill=(255, 255, 255), font=font_welcome)
    draw.text((255, 142), clean_name, fill=(129, 140, 248), font=font_user)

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

    preferred_names = ("welcome", "Ø§ÙØªØ±Ø­ÙØ¨", "ØªØ±Ø­ÙØ¨", "welcomes", "ÙÙØ§", "Ø§ÙÙØ³ØªØ¬Ø¯ÙÙ")
    for ch in guild.text_channels:
        cname = ch.name.lower().strip()
        if cname in preferred_names:
            return ch

    for ch in guild.text_channels:
        cname = ch.name.lower()
        if "welcome" in cname or "ØªØ±Ø­ÙØ¨" in cname:
            return ch

    return guild.system_channel if isinstance(guild.system_channel, discord.TextChannel) else None


# ===================== Ø§ÙØ£Ø³Ø§Ø³ Ø§ÙÙØ´ØªØ±Ù ÙÙØ£ÙØ¹Ø§Ø¨ =====================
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
        logger.info("Ø§ÙØªÙØª ÙÙÙØ© ÙØ§Ø¬ÙØ© ÙØ¹Ø¨Ø© ÙÙ Ø§ÙÙÙØ§Ø© %s", self.channel_id)


# ===================== 1. Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ =====================
class RPSChallengeView(BaseGameView):
    def __init__(self, p1: discord.Member, p2: discord.Member | None, channel_id: int):
        super().__init__(timeout=60, channel_id=channel_id)
        self.p1 = p1
        self.p2 = p2
        self.choices: dict[int, str] = {}
        self.finished = False

    async def handle_choice(self, interaction: discord.Interaction, choice: str):
        if self.finished or self.force_closed:
            await interaction.response.send_message("â³ Ø§ÙØªÙØª ÙØ°Ù Ø§ÙØ¬ÙÙØ©!", ephemeral=True)
            return

        uid = interaction.user.id
        allowed_ids = [self.p1.id] + ([self.p2.id] if self.p2 else [])
        if uid not in allowed_ids:
            await interaction.response.send_message("â ÙØ°Ù Ø§ÙØ¬ÙÙØ© ÙÙØ³Øª ÙÙ!", ephemeral=True)
            return

        if self.p2 is None:
            bc = random.choice(["Ø­Ø¬Ø±Ø©", "ÙØ±ÙØ©", "ÙÙØµ"])
            res, col = self.evaluate(choice, bc, self.p1.display_name, "Ø§ÙØ¨ÙØª ð¤", self.p1.id, None)
            self.finished = True
            self.disable_all()
            clear_game(self.channel_id, self)
            embed = discord.Embed(
                title="âï¸ Mjrm Games | Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ",
                description=f"**{self.p1.display_name}**: `{choice}`\n**Ø§ÙØ¨ÙØª ð¤**: `{bc}`\n\n{res}",
                color=col,
            )
            await interaction.response.edit_message(embed=embed, view=self)
        else:
            if uid in self.choices:
                await interaction.response.send_message("â Ø§Ø®ØªØ±Øª Ø­Ø±ÙØªÙ Ø¨Ø§ÙÙØ¹Ù!", ephemeral=True)
                return
            self.choices[uid] = choice
            if len(self.choices) < 2:
                await interaction.response.send_message(
                    f"â ØªÙ ØªØ³Ø¬ÙÙ Ø§Ø®ØªÙØ§Ø±Ù (`{choice}`). Ø¨Ø§ÙØªØ¸Ø§Ø± Ø§ÙØ®ØµÙ!", ephemeral=True
                )
            else:
                c1 = self.choices[self.p1.id]
                c2 = self.choices[self.p2.id]
                res, col = self.evaluate(c1, c2, self.p1.display_name, self.p2.display_name, self.p1.id, self.p2.id)
                self.finished = True
                self.disable_all()
                clear_game(self.channel_id, self)
                embed = discord.Embed(
                    title="âï¸ Mjrm Games | ØªØ­Ø¯Ù",
                    description=f"**{self.p1.display_name}**: `{c1}`\n**{self.p2.display_name}**: `{c2}`\n\n{res}",
                    color=col,
                )
                await interaction.response.edit_message(embed=embed, view=self)

    def evaluate(self, c1, c2, n1, n2, id1, id2):
        if c1 == c2:
            return "ð¤ **ØªØ¹Ø§Ø¯Ù!**", discord.Color.light_grey()
        if (c1 == "Ø­Ø¬Ø±Ø©" and c2 == "ÙÙØµ") or (c1 == "ÙØ±ÙØ©" and c2 == "Ø­Ø¬Ø±Ø©") or (c1 == "ÙÙØµ" and c2 == "ÙØ±ÙØ©"):
            return f"ð **ÙØ§Ø² {n1}!** (+20 ÙÙØ·Ø©Ø Ø±ØµÙØ¯Ù: `{add_points(id1, 20)}`)", discord.Color.green()
        if id2:
            return f"ð **ÙØ§Ø² {n2}!** (+20 ÙÙØ·Ø©Ø Ø±ØµÙØ¯Ù: `{add_points(id2, 20)}`)", discord.Color.green()
        return "ð¢ **ÙØ§Ø² Ø§ÙØ¨ÙØª!**", discord.Color.red()

    @discord.ui.button(label="Ø­Ø¬Ø±Ø©", emoji="ðª¨", style=discord.ButtonStyle.secondary)
    async def rock(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "Ø­Ø¬Ø±Ø©")

    @discord.ui.button(label="ÙØ±ÙØ©", emoji="ð", style=discord.ButtonStyle.primary)
    async def paper(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "ÙØ±ÙØ©")

    @discord.ui.button(label="ÙÙØµ", emoji="âï¸", style=discord.ButtonStyle.danger)
    async def scissors(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.handle_choice(interaction, "ÙÙØµ")


# ===================== 2. ÙØ¹Ø¨Ø© Ø¥ÙØ³ Ø£Ù (XO) =====================
class XOButton(discord.ui.Button):
    def __init__(self, row: int, col: int):
        super().__init__(label="â", style=discord.ButtonStyle.secondary, row=row)
        self.r = row
        self.c = col

    async def callback(self, interaction: discord.Interaction):
        view: XOView = self.view
        if view.finished or view.force_closed:
            await interaction.response.send_message("â³ Ø§ÙØªÙØª Ø§ÙÙØ¹Ø¨Ø©!", ephemeral=True)
            return
        if interaction.user.id != view.turn_id or view.board[self.r][self.c] != "":
            await interaction.response.send_message("â ÙÙØ³ Ø¯ÙØ±Ù!", ephemeral=True)
            return

        sym = "X" if view.turn_id == view.p1.id else "O"
        view.board[self.r][self.c] = sym
        self.label = "â" if sym == "X" else "â­"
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
                    item.label = "â­"
                    item.style = discord.ButtonStyle.primary
                    item.disabled = True

            winner = view.check_winner()
            if winner:
                await view.end_game(interaction, winner)
                return

            await interaction.response.edit_message(content=f"ð® **Ø¯ÙØ±Ù ÙØ§ {view.p1.mention} (â):**", view=view)
        else:
            view.turn_id = view.p2.id if view.turn_id == view.p1.id else view.p1.id
            next_player = view.p2 if view.turn_id == view.p2.id else view.p1
            await interaction.response.edit_message(content=f"ð® **Ø§ÙØ¯ÙØ± Ø§ÙØ¢Ù Ø¹ÙÙ: {next_player.mention}**", view=view)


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
            msg = f"ð **ÙØ§Ø² {self.p1.mention}!** (+35 ÙÙØ·Ø©Ø Ø±ØµÙØ¯Ù: `{add_points(self.p1.id, 35)}`)"
        elif winner == "O":
            if self.p2:
                msg = f"ð **ÙØ§Ø² {self.p2.mention}!** (+35 ÙÙØ·Ø©Ø Ø±ØµÙØ¯Ù: `{add_points(self.p2.id, 35)}`)"
            else:
                msg = "ð¤ **ÙØ§Ø² Ø§ÙØ¨ÙØª!**"
        else:
            add_points(self.p1.id, 10)
            if self.p2:
                add_points(self.p2.id, 10)
            msg = "ð¤ **ØªØ¹Ø§Ø¯Ù!** (+10 ÙÙØ§Ø· ÙÙÙ ÙØ§Ø¹Ø¨)"
        await interaction.response.edit_message(content=msg, view=self)


# ===================== 3. ØªØ®ÙÙÙ Ø§ÙØ±ÙÙ =====================
class GuessButton(discord.ui.Button):
    def __init__(self, num: int):
        super().__init__(label=str(num), style=discord.ButtonStyle.secondary, row=(num - 1) // 5)
        self.num = num

    async def callback(self, interaction: discord.Interaction):
        view: GuessView = self.view
        if view.finished or view.force_closed:
            await interaction.response.send_message("â³ Ø§ÙØªÙØª Ø§ÙØ¬ÙÙØ©!", ephemeral=True)
            return
        if interaction.user.id != view.author_id:
            await interaction.response.send_message("â ÙÙØ³Øª ÙÙ!", ephemeral=True)
            return

        if self.num == view.secret:
            view.finished = True
            view.disable_all()
            clear_game(view.channel_id, view)
            self.style = discord.ButtonStyle.success
            await interaction.response.edit_message(
                content=f"ð¯ **ØµØ­ÙØ­! Ø§ÙØ±ÙÙ `{view.secret}`.** (+25 ÙÙØ·Ø©Ø Ø±ØµÙØ¯Ù: `{add_points(interaction.user.id, 25)}`)",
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
                    content=f"â **Ø§ÙØªÙØª Ø§ÙÙØ­Ø§ÙÙØ§Øª!** Ø§ÙØ±ÙÙ ÙØ§Ù `{view.secret}`.",
                    view=view,
                )
            else:
                hint = "Ø£ÙØ¨Ø± â¬ï¸" if self.num < view.secret else "Ø£ØµØºØ± â¬ï¸"
                await interaction.response.edit_message(
                    content=f"ð¢ Ø®Ø·Ø£! Ø§ÙØ±ÙÙ **{hint}** ÙÙ `{self.num}` (Ø¨Ø§ÙÙ {view.attempts} ÙØ­Ø§ÙÙØ§Øª)",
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


# ===================== 4. ÙÙ Ø®ÙØ±ÙÙ =====================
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
        embed = discord.Embed(title="ð¤ Mjrm Games | ÙÙ Ø®ÙØ±ÙÙ...", color=discord.Color.blurple())
        embed.add_field(name="1ï¸â£ Ø§ÙØ®ÙØ§Ø± Ø§ÙØ£ÙÙ", value=f"**{self.q1}** (`{p1}%` | {c1} ØµÙØª)", inline=False)
        embed.add_field(name="2ï¸â£ Ø§ÙØ®ÙØ§Ø± Ø§ÙØ«Ø§ÙÙ", value=f"**{self.q2}** (`{p2}%` | {c2} ØµÙØª)", inline=False)
        embed.set_footer(text="ÙØ¥ÙÙØ§Ø¡ Ø§ÙÙØ¹Ø¨Ø© Ø§ÙØªØ¨ /endgame")
        return embed

    @discord.ui.button(label="Ø§ÙØ®ÙØ§Ø± Ø§ÙØ£ÙÙ", emoji="1ï¸â£", style=discord.ButtonStyle.primary)
    async def opt1(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed:
            await interaction.response.send_message("â³ ØªÙ Ø¥ØºÙØ§Ù Ø§ÙØªØµÙÙØª!", ephemeral=True)
            return
        self.v2.discard(interaction.user.id)
        self.v1.add(interaction.user.id)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Ø§ÙØ®ÙØ§Ø± Ø§ÙØ«Ø§ÙÙ", emoji="2ï¸â£", style=discord.ButtonStyle.success)
    async def opt2(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed:
            await interaction.response.send_message("â³ ØªÙ Ø¥ØºÙØ§Ù Ø§ÙØªØµÙÙØª!", ephemeral=True)
            return
        self.v1.discard(interaction.user.id)
        self.v2.add(interaction.user.id)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


# ===================== 5. Ø¹Ø¬ÙØ© Ø§ÙØ­Ø¸ =====================
class RouletteView(BaseGameView):
    def __init__(self, author_id: int, channel_id: int):
        super().__init__(timeout=60, channel_id=channel_id)
        self.author_id = author_id
        self.spun = False

    @discord.ui.button(label="ÙÙ Ø§ÙØ¹Ø¬ÙØ©!", emoji="ð°", style=discord.ButtonStyle.success)
    async def spin(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("â ÙÙØ³Øª ÙÙ!", ephemeral=True)
            return
        if self.spun or self.force_closed:
            await interaction.response.send_message("â ï¸ Ø§ÙØªÙØª ÙØ°Ù Ø§ÙØ¬ÙÙØ©!", ephemeral=True)
            return

        self.spun = True
        txt, pts, col = random.choice(
            [
                ("ð Ø¬Ø§Ø¦Ø²Ø© ÙØ¨Ø±Ù! +60 ÙÙØ·Ø©", 60, discord.Color.gold()),
                ("ð Ø­Ø¸ Ø±Ø§Ø¦Ø¹! +30 ÙÙØ·Ø©", 30, discord.Color.green()),
                ("ðª +15 ÙÙØ·Ø©", 15, discord.Color.blue()),
                ("ð¨ 0 ÙÙØ·Ø©!", 0, discord.Color.red()),
            ]
        )
        button.disabled = True
        button.label = "ØªÙ"
        clear_game(self.channel_id, self)
        embed = discord.Embed(
            title="ð° Mjrm Games | Ø±ÙÙÙØª Ø§ÙØ­Ø¸",
            description=f"{txt}\nð° Ø±ØµÙØ¯Ù: **{add_points(interaction.user.id, pts)}**",
            color=col,
        )
        await interaction.response.edit_message(embed=embed, view=self)


# ===================== 6. ÙØ¹Ø¨Ø© Ø§ÙÙØ§ÙÙØ§ Ø¨Ø§ÙØµÙØ± =====================
ROLE_INFO = {
    "ÙØ§ÙÙØ§": ("ðª ÙØ§ÙÙØ§ (Mafia)", "Ø§ÙØ¶Ù Ø¹ÙÙ Ø§ÙÙÙØ§Ø·ÙÙÙ Ø³Ø±Ø§Ù ÙÙ Ø§ÙÙÙÙ!"),
    "Ø·Ø¨ÙØ¨": ("ð Ø·Ø¨ÙØ¨ (Doctor)", "Ø§Ø­ÙÙ ÙØ§Ø¹Ø¨Ø§Ù ÙÙ ÙÙÙØ© ÙÙ Ø§ÙÙØ§ÙÙØ§!"),
    "ÙØ­ÙÙ": ("ð ÙØ­ÙÙ (Detective)", "Ø§ÙØ­Øµ ÙÙÙØ© ÙØ§Ø¹Ø¨ ÙÙ ÙÙÙØ©!"),
    "ÙÙØ§Ø·Ù": ("ð¡ï¸ ÙÙØ§Ø·Ù (Citizen)", "ØµÙÙØª ÙØ·Ø±Ø¯ Ø§ÙÙØ§ÙÙØ§ ÙÙ Ø§ÙÙÙØ§Ø±!"),
}


class MafiaNightSelect(discord.ui.Select):
    def __init__(self, game: "MafiaGameView", actor_id: int, role: str):
        self.game = game
        self.actor_id = actor_id
        self.role = role
        opts = [
            discord.SelectOption(label=m.display_name[:100], value=str(pid), emoji="ð¯")
            for pid, m in game.alive.items()
            if not (role == "ÙØ§ÙÙØ§" and game.roles[pid] == "ÙØ§ÙÙØ§")
            and not (role == "ÙØ­ÙÙ" and pid == actor_id)
        ]
        if not opts:
            opts = [discord.SelectOption(label="ÙØ§ ÙÙØ¬Ø¯ ÙØ¯Ù ÙØªØ§Ø­", value="none", emoji="â­ï¸")]
        super().__init__(placeholder="Ø§Ø®ØªØ± ÙØ¯ÙÙ ÙÙØ°Ù Ø§ÙÙÙÙØ©...", min_values=1, max_values=1, options=opts)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.actor_id:
            await interaction.response.send_message("â ÙØ°Ù Ø§ÙÙØ§Ø¦ÙØ© ÙÙØ³Øª ÙÙ!", ephemeral=True)
            return
        if self.game.force_closed or self.game.game_over or self.game.phase != "night" or self.game.night_resolved:
            await interaction.response.send_message("â³ Ø§ÙØªÙÙ ÙÙØª Ø§ÙÙÙÙ!", ephemeral=True)
            return

        val = self.values[0]
        if val == "none":
            self.disabled = True
            await interaction.response.edit_message(content="â­ï¸ ØªÙ ØªØ®Ø·Ù Ø§ÙÙÙÙØ© Ø§ÙÙÙÙÙØ©.", view=self.view)
            return

        tid = int(val)
        tm = self.game.alive.get(tid)
        if not tm:
            await interaction.response.send_message("â ï¸ Ø§ÙÙØ¯Ù ØºÙØ± ÙØªØ§Ø­!", ephemeral=True)
            return

        if self.role == "ÙØ§ÙÙØ§":
            if "kill" in self.game.night_actions:
                await interaction.response.send_message("â ï¸ ØªÙ ØªØ­Ø¯ÙØ¯ ÙØ¯Ù Ø§ÙÙØ§ÙÙØ§ Ø¨Ø§ÙÙØ¹Ù!", ephemeral=True)
                return
            self.game.night_actions["kill"] = tid
            msg = f"ðª ØªÙ Ø§Ø®ØªÙØ§Ø± **{tm.display_name}** ÙÙØ§ØºØªÙØ§Ù."
        elif self.role == "Ø·Ø¨ÙØ¨":
            if "save" in self.game.night_actions:
                await interaction.response.send_message("â ï¸ ÙÙØ¯ ÙÙØ°Øª ÙÙÙØªÙ ÙØ°Ù Ø§ÙÙÙÙØ©!", ephemeral=True)
                return
            self.game.night_actions["save"] = tid
            msg = f"ð Ø³ØªØ­ÙÙ **{tm.display_name}** Ø§ÙÙÙÙØ©."
        else:
            if "investigate" in self.game.night_actions:
                await interaction.response.send_message("â ï¸ ÙÙØ¯ ÙÙØ°Øª ÙÙÙØªÙ ÙØ°Ù Ø§ÙÙÙÙØ©!", ephemeral=True)
                return
            self.game.night_actions["investigate"] = tid
            is_mafia = self.game.roles[tid] == "ÙØ§ÙÙØ§"
            msg = f"ð **{tm.display_name}**: " + ("ðª **ÙØ§ÙÙØ§!**" if is_mafia else "ð¡ï¸ **Ø¨Ø±ÙØ¡.**")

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
            discord.SelectOption(label=m.display_name[:100], value=str(pid), emoji="âï¸")
            for pid, m in game.alive.items()
        ] + [discord.SelectOption(label="ØªØ®Ø·Ù Ø§ÙØªØµÙÙØª", value="skip", emoji="â­ï¸")]
        super().__init__(placeholder="ØµÙÙØª ÙØ·Ø±Ø¯ Ø§ÙÙØ´ØªØ¨Ù Ø¨Ù...", min_values=1, max_values=1, options=opts)

    async def callback(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if self.game.force_closed or self.game.game_over or self.game.phase != "day" or self.game.day_resolved:
            await interaction.response.send_message("â³ Ø§ÙØªÙÙ ÙÙØª Ø§ÙØªØµÙÙØª!", ephemeral=True)
            return
        if uid not in self.game.alive or uid in self.game.day_votes:
            await interaction.response.send_message("â ï¸ ÙØ§ ÙÙÙÙÙ Ø§ÙØªØµÙÙØª Ø§ÙØ¢Ù!", ephemeral=True)
            return

        self.game.day_votes[uid] = self.values[0]
        if len(self.game.day_votes) < len(self.game.alive):
            await interaction.response.send_message(
                f"ð³ï¸ ØªÙ Ø§ÙØªØµÙÙØª ({len(self.game.day_votes)}/{len(self.game.alive)})", ephemeral=True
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
            self.roles[pids[idx]] = "ÙØ§ÙÙØ§"
            idx += 1
        if idx < len(pids):
            self.roles[pids[idx]] = "Ø·Ø¨ÙØ¨"
            idx += 1
        if idx < len(pids) and len(pids) >= 5:
            self.roles[pids[idx]] = "ÙØ­ÙÙ"
            idx += 1
        while idx < len(pids):
            self.roles[pids[idx]] = "ÙÙØ§Ø·Ù"
            idx += 1

    async def check_night_complete(self):
        if self.night_resolved or self.game_over or self.force_closed:
            return
        needed = {
            key
            for key, role in [("kill", "ÙØ§ÙÙØ§"), ("save", "Ø·Ø¨ÙØ¨"), ("investigate", "ÙØ­ÙÙ")]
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
            story = f"âï¸ **Ø§ÙÙÙÙ {self.round_num}:** ð Ø£ÙÙØ° Ø§ÙØ·Ø¨ÙØ¨ {self.alive[kid].mention} ÙÙ Ø§ÙÙØ§ÙÙØ§!"
        elif kid and kid in self.alive:
            victim = self.alive.pop(kid)
            story = f"âï¸ **Ø§ÙÙÙÙ {self.round_num}:** ð ØªÙ Ø§ØºØªÙØ§Ù {victim.mention}! Ø¯ÙØ±Ù: **{ROLE_INFO[self.roles[kid]][0]}**"
        else:
            story = f"âï¸ **Ø§ÙÙÙÙ {self.round_num}:** ÙØ±Øª Ø§ÙÙÙÙØ© Ø¨Ø³ÙØ§Ù."

        await self.channel.send(story)
        if await self.check_win():
            return

        self.phase = "day"
        self.day_votes = {}
        self.day_resolved = False
        alive_mentions = " Ø ".join([m.mention for m in self.alive.values()])
        embed = discord.Embed(
            title=f"âï¸ ÙØ­ÙÙØ© Ø§ÙÙØ¯ÙÙØ© â Ø§ÙÙÙÙ {self.round_num}",
            description=f"**Ø§ÙØ£Ø­ÙØ§Ø¡:** {alive_mentions}",
            color=discord.Color.orange(),
        )
        day_view = MafiaDayVoteView(self, self.channel_id)
        register_game(self.channel_id, self.host.id, "Ø§ÙÙØ§ÙÙØ§", day_view)
        await self.channel.send(embed=embed, view=day_view)

    async def resolve_day_votes(self):
        if not self.channel or self.game_over or self.force_closed:
            return
        counts: dict[str, int] = {}
        for choice in self.day_votes.values():
            counts[choice] = counts.get(choice, 0) + 1

        if not counts:
            await self.channel.send("â­ï¸ **ÙÙ ÙØªÙ ØªØ³Ø¬ÙÙ Ø£ØµÙØ§ØªØ ØªÙ ØªØ®Ø·Ù Ø§ÙØªØµÙÙØª.**")
        else:
            highest = max(counts.values())
            leaders = [choice for choice, count in counts.items() if count == highest]
            if len(leaders) != 1:
                await self.channel.send("ð¤ **ØªØ¹Ø§Ø¯Ù ÙÙ Ø§ÙØ£ØµÙØ§ØªØ ÙÙ ÙØªÙ Ø·Ø±Ø¯ Ø£Ù ÙØ§Ø¹Ø¨.**")
            elif leaders[0] == "skip":
                await self.channel.send("â­ï¸ **ØªÙ ØªØ®Ø·Ù Ø§ÙØªØµÙÙØª.**")
            else:
                eid = int(leaders[0])
                if eid in self.alive:
                    exiled = self.alive.pop(eid)
                    await self.channel.send(
                        f"ð¨ **ØªÙ Ø·Ø±Ø¯ {exiled.mention}!** Ø¯ÙØ±Ù: **{ROLE_INFO[self.roles[eid]][0]}**"
                    )

        if await self.check_win():
            return

        self.round_num += 1
        self.phase = "night"
        self.night_actions = {}
        self.night_resolved = False
        register_game(self.channel_id, self.host.id, "Ø§ÙÙØ§ÙÙØ§", self)
        embed = discord.Embed(
            title=f"ð Ø­ÙÙ Ø§ÙÙÙÙ â Ø§ÙØ¬ÙÙØ© {self.round_num}",
            description="ÙÙØ°ÙØ§ ÙÙØ§ÙÙÙ Ø§ÙÙÙÙÙØ© Ø¨Ø§ÙØ£Ø³ÙÙ! (Ø£Ù `/endgame` ÙØ¥ÙÙØ§Ø¡ Ø§ÙÙØ¹Ø¨Ø©)",
            color=discord.Color.dark_blue(),
        )
        await self.channel.send(embed=embed, view=self)

    async def check_win(self) -> bool:
        if not self.channel:
            return False
        mafias = [p for p in self.alive if self.roles[p] == "ÙØ§ÙÙØ§"]
        citizens = [p for p in self.alive if self.roles[p] != "ÙØ§ÙÙØ§"]

        if not mafias:
            self.game_over = True
            self.disable_all()
            clear_game(self.channel_id)
            for pid, role in self.roles.items():
                if role != "ÙØ§ÙÙØ§":
                    add_points(pid, 60)
            summary = "\n".join([f"â¢ <@{pid}>: **{ROLE_INFO[role][0]}**" for pid, role in self.roles.items()])
            embed = discord.Embed(
                title="ð Mjrm Games | Ø§ÙØªØµØ± Ø§ÙÙÙØ§Ø·ÙÙÙ!",
                description=f"+60 ÙÙØ·Ø© ÙÙÙ ÙÙØ§Ø·Ù\n\n{summary}",
                color=discord.Color.green(),
            )
            await self.channel.send(embed=embed)
            return True

        if len(mafias) >= len(citizens):
            self.game_over = True
            self.disable_all()
            clear_game(self.channel_id)
            for pid, role in self.roles.items():
                if role == "ÙØ§ÙÙØ§":
                    add_points(pid, 90)
            summary = "\n".join([f"â¢ <@{pid}>: **{ROLE_INFO[role][0]}**" for pid, role in self.roles.items()])
            embed = discord.Embed(
                title="ðª Mjrm Games | Ø§ÙØªØµØ±Øª Ø§ÙÙØ§ÙÙØ§!",
                description=f"+90 ÙÙØ·Ø© ÙÙÙ ÙØ§ÙÙØ§\n\n{summary}",
                color=discord.Color.red(),
            )
            await self.channel.send(embed=embed)
            return True

        return False

    @discord.ui.button(label="Ø§ÙØ´Ù Ø¨Ø·Ø§ÙØªÙ Ø³Ø±Ø§Ù", emoji="ðªª", style=discord.ButtonStyle.primary)
    async def my_role_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if uid not in self.all_players:
            await interaction.response.send_message("â ÙØ³Øª ÙÙ Ø§ÙÙØ¹Ø¨Ø©!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            rk = self.roles[uid]
            title, desc = ROLE_INFO[rk]
            card = await create_role_card(self.all_players[uid], rk, self.http_session)
            await interaction.followup.send(content=f"ð­ **Ø¯ÙØ±Ù: {title}**\n{desc}", file=card, ephemeral=True)
        except Exception:
            await interaction.followup.send("â ï¸ ØªØ¹Ø°Ø± Ø¥Ø±Ø³Ø§Ù Ø§ÙØ¨Ø·Ø§ÙØ© Ø­Ø§ÙÙØ§ÙØ Ø­Ø§ÙÙ ÙØ±Ø© Ø£Ø®Ø±Ù.", ephemeral=True)

    @discord.ui.button(label="ÙÙÙØªÙ Ø§ÙÙÙÙÙØ©", emoji="ð", style=discord.ButtonStyle.danger)
    async def night_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if self.force_closed or self.game_over or self.phase != "night" or uid not in self.alive:
            await interaction.response.send_message("â ï¸ ØºÙØ± ÙØªØ§Ø­ Ø§ÙØ¢Ù!", ephemeral=True)
            return

        role = self.roles[uid]
        if role == "ÙÙØ§Ø·Ù":
            await interaction.response.send_message("ð¡ï¸ Ø£ÙØª ÙÙØ§Ø·ÙØ ÙÙØ³ ÙØ¯ÙÙ ÙÙÙØ© ÙÙÙÙØ©!", ephemeral=True)
            return
        if role == "ÙØ§ÙÙØ§" and "kill" in self.night_actions:
            await interaction.response.send_message("â ï¸ ØªÙ Ø§Ø®ØªÙØ§Ø± ÙØ¯Ù Ø§ÙÙØ§ÙÙØ§ ÙÙØ°Ù Ø§ÙÙÙÙØ©!", ephemeral=True)
            return
        if role == "Ø·Ø¨ÙØ¨" and "save" in self.night_actions:
            await interaction.response.send_message("â ÙÙØ¯ ÙÙØ°Øª ÙÙÙØªÙ Ø§ÙÙÙÙÙØ©!", ephemeral=True)
            return
        if role == "ÙØ­ÙÙ" and "investigate" in self.night_actions:
            await interaction.response.send_message("â ÙÙØ¯ ÙÙØ°Øª ÙÙÙØªÙ Ø§ÙÙÙÙÙØ©!", ephemeral=True)
            return

        await interaction.response.send_message(
            "ð **Ø§Ø®ØªØ± ÙØ¯ÙÙ:**", view=MafiaNightActionView(self, uid, role), ephemeral=True
        )


class MafiaLobbyView(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int, http_session: aiohttp.ClientSession | None = None):
        super().__init__(timeout=240, channel_id=channel_id)
        self.host = host
        self.http_session = http_session
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        names = "\n".join([f"â¢ {m.mention}" for m in self.players.values()])
        embed = discord.Embed(
            title="ðª Mjrm Games | ÙØ¹Ø¨Ø© Ø§ÙÙØ§ÙÙØ§",
            description="Ø§Ø¶ØºØ· **Ø§ÙØ¶ÙØ§Ù** (4-12 ÙØ§Ø¹Ø¨Ø§Ù) ÙØ¹ Ø¨Ø·Ø§ÙØ§Øª ØµÙØ± Ø³Ø±ÙØ©!",
            color=discord.Color.dark_red(),
        )
        embed.add_field(name=f"ð¥ Ø§ÙÙØ§Ø¹Ø¨ÙÙ ({len(self.players)}/12)", value=names)
        embed.set_footer(text=f"Ø§ÙÙÙØ¸Ù: {self.host.display_name} â¢ ÙØ¥ØºÙØ§Ù Ø§ÙÙØ¹Ø¨Ø©: /endgame")
        return embed

    @discord.ui.button(label="Ø§ÙØ¶ÙØ§Ù", emoji="â", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or self.started or interaction.user.id in self.players or len(self.players) >= 12:
            await interaction.response.send_message("â ï¸ ÙØ³Ø¬Ù Ø¨Ø§ÙÙØ¹Ù Ø£Ù Ø§ÙØºØ±ÙØ© ÙØºÙÙØ©/ÙÙØªÙØ¦Ø©!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Ø¨Ø¯Ø¡ Ø§ÙÙØ§ÙÙØ§", emoji="ð¥", style=discord.ButtonStyle.danger)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id or len(self.players) < 4:
            await interaction.response.send_message("â ï¸ ØªØ­ØªØ§Ø¬ 4 ÙØ§Ø¹Ø¨ÙÙ Ø¹ÙÙ Ø§ÙØ£ÙÙ ÙØ£Ù ØªÙÙÙ Ø§ÙÙÙØ¸Ù!", ephemeral=True)
            return
        self.started = True
        gv = MafiaGameView(self.host, self.players, self.channel_id, self.http_session)
        gv.channel = interaction.channel
        register_game(self.channel_id, self.host.id, "Ø§ÙÙØ§ÙÙØ§", gv)
        embed = discord.Embed(
            title="ð Ø¨Ø¯Ø£Øª Ø§ÙÙØ§ÙÙØ§ â Ø§ÙÙÙÙØ© Ø§ÙØ£ÙÙÙ!",
            description="Ø§ÙØ´Ù Ø¨Ø·Ø§ÙØªÙ ÙÙÙØ° ÙÙÙØªÙ Ø§ÙÙÙÙÙØ©!",
            color=discord.Color.dark_blue(),
        )
        await interaction.response.edit_message(embed=embed, view=gv)


# ===================== 7. Ø§ÙØ±ÙÙÙØª Ø§ÙÙÙÙÙ =====================
class RoyalRouletteLobby(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int):
        super().__init__(timeout=180, channel_id=channel_id)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        embed = discord.Embed(
            title="ð Mjrm Games | Ø§ÙØ±ÙÙÙØª Ø§ÙÙÙÙÙ",
            description="Ø§ÙÙØ§Ø¦Ø² Ø§ÙØ£Ø®ÙØ± ÙØ±Ø¨Ø­ **100 ÙÙØ·Ø©**!",
            color=discord.Color.gold(),
        )
        embed.add_field(
            name=f"ð¥ Ø§ÙÙØ´Ø§Ø±ÙÙÙ ({len(self.players)}/15)",
            value="\n".join([f"â¢ {m.mention}" for m in self.players.values()]),
        )
        embed.set_footer(text=f"Ø§ÙÙÙØ¸Ù: {self.host.display_name} â¢ ÙØ¥ØºÙØ§Ù Ø§ÙÙØ¹Ø¨Ø©: /endgame")
        return embed

    @discord.ui.button(label="Ø¯Ø®ÙÙ", emoji="ðï¸", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or self.started or interaction.user.id in self.players or len(self.players) >= 15:
            await interaction.response.send_message("â ï¸ ØºÙØ± ÙØªØ§Ø­!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Ø¨Ø¯Ø¡ Ø§ÙØ¥ÙØµØ§Ø¡", emoji="ð¥", style=discord.ButtonStyle.danger)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id or len(self.players) < 2:
            await interaction.response.send_message("â ï¸ ØªØ­ØªØ§Ø¬ ÙØ§Ø¹Ø¨ÙÙ Ø¹ÙÙ Ø§ÙØ£ÙÙ ÙØ£Ù ØªÙÙÙ Ø§ÙÙÙØ¸Ù!", ephemeral=True)
            return
        self.started = True
        self.disable_all()
        await interaction.response.edit_message(content="ð¥ **Ø¨Ø¯Ø£Øª Ø§ÙÙØ¹Ø±ÙØ©!**", embed=self.build_embed(), view=self)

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
                    f"ð£ **Ø§ÙØ¬ÙÙØ© {rnd}:** {killer.mention} Ø£ÙØµÙ {victim.mention}! (Ø§ÙÙØªØ¨ÙÙ: `{len(alive)}`)"
                )
            except Exception:
                pass
            rnd += 1

        clear_game(self.channel_id, self)
        if not self.force_closed and alive:
            winner = alive[0]
            win_embed = discord.Embed(
                title="ð Ø¨Ø·Ù Ø§ÙØ±ÙÙÙØª!",
                description=f"ð {winner.mention} Ø±Ø¨Ø­ **100 ÙÙØ·Ø©** (Ø±ØµÙØ¯Ù: `{add_points(winner.id, 100)}`)",
                color=discord.Color.gold(),
            )
            try:
                await interaction.followup.send(embed=win_embed)
            except Exception:
                pass


# ===================== 8. Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ© =====================
SPY_TOPICS = {
    "ÙÙØ§ÙÙ": ["ØªÙØ§Ø­", "ÙÙØ²", "Ø¨Ø·ÙØ®", "ÙØ§ÙØ¬Ù"],
    "Ø­ÙÙØ§ÙØ§Øª": ["Ø£Ø³Ø¯", "Ø¨Ø·Ø±ÙÙ", "Ø²Ø±Ø§ÙØ©", "ØµÙØ±"],
    "Ø£ÙÙØ§Øª": ["ÙØ¨Ø³Ø©", "Ø´Ø§ÙØ±ÙØ§", "ÙÙØ¯Ù", "Ø¨ÙØªØ²Ø§"],
    "ÙØ¯Ù": ["Ø§ÙØ±ÙØ§Ø¶", "Ø¯Ø¨Ù", "Ø§ÙÙØ§ÙØ±Ø©", "Ø·ÙÙÙÙ"],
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
            discord.SelectOption(label=p.display_name[:100], value=str(p.id), emoji="ðµï¸") for p in players
        ]
        super().__init__(placeholder="ÙÙ ÙÙ Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©Ø", options=options)

    async def callback(self, interaction: discord.Interaction):
        view: BaseGameView = self.view
        if self.resolved or view.force_closed:
            await interaction.response.send_message("â³ ØªÙ Ø­Ø³Ù Ø§ÙØªØµÙÙØª!", ephemeral=True)
            return
        if interaction.user.id not in [p.id for p in self.players]:
            await interaction.response.send_message("â ÙØ³Øª ÙØ§Ø¹Ø¨Ø§Ù!", ephemeral=True)
            return
        if interaction.user.id in self.votes:
            await interaction.response.send_message("â ÙÙØ¯ ØµÙÙØªØª Ø¨Ø§ÙÙØ¹Ù!", ephemeral=True)
            return

        self.votes[interaction.user.id] = int(self.values[0])
        if len(self.votes) < len(self.players):
            await interaction.response.send_message(
                f"â ØµÙÙØªØª ({len(self.votes)}/{len(self.players)})", ephemeral=True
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
                desc = f"ð **ÙØ´ÙØªÙ {self.spy.mention}!** Ø§ÙÙÙÙØ©: **{self.word}** (+40 ÙÙØ·Ø©)"
                col = discord.Color.green()
            else:
                desc = f"ð **Ø®Ø¯Ø¹ÙÙ {self.spy.mention}!** Ø§ÙÙÙÙØ©: **{self.word}** (+80 ÙÙØ·Ø© ÙÙ: `{add_points(self.spy.id, 80)}`)"
                col = discord.Color.red()

            await interaction.response.edit_message(
                embed=discord.Embed(title="ð ÙØªÙØ¬Ø© Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©", description=desc, color=col),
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

    @discord.ui.button(label="Ø§ÙØ´Ù Ø¯ÙØ±Ù Ø³Ø±Ø§Ù", emoji="ðï¸", style=discord.ButtonStyle.primary)
    async def rev(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed:
            await interaction.response.send_message("â³ Ø§ÙØªÙØª Ø§ÙÙØ¹Ø¨Ø©!", ephemeral=True)
            return
        if interaction.user.id not in [p.id for p in self.players]:
            await interaction.response.send_message("â ÙØ³Øª ÙØ´Ø§Ø±ÙØ§Ù!", ephemeral=True)
            return
        if interaction.user.id == self.spy.id:
            msg = f"ðµï¸ **Ø£ÙØª Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©!** Ø§ÙØªØµÙÙÙ: **{self.cat}**"
        else:
            msg = f"â **Ø¯Ø§Ø®Ù Ø§ÙØ³Ø§ÙÙØ©!** Ø§ÙØªØµÙÙÙ: **{self.cat}** | Ø§ÙÙÙÙØ©: **{self.word}**"
        await interaction.response.send_message(msg, ephemeral=True)

    @discord.ui.button(label="Ø¨Ø¯Ø¡ Ø§ÙØªØµÙÙØª", emoji="ð³ï¸", style=discord.ButtonStyle.danger)
    async def vot(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id:
            await interaction.response.send_message("â Ø§ÙÙÙØ¸Ù ÙÙØ·!", ephemeral=True)
            return
        view = BaseGameView(timeout=180, channel_id=self.channel_id)
        view.add_item(SpyVoteSelect(self.players, self.spy, self.word, self.channel_id))
        register_game(self.channel_id, self.host.id, "Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©", view)
        await interaction.response.edit_message(
            embed=discord.Embed(title="ð³ï¸ ØµÙÙØªÙØ§ Ø§ÙØ¢Ù!", color=discord.Color.orange()),
            view=view,
        )


class SpyLobbyView(BaseGameView):
    def __init__(self, host: discord.Member, channel_id: int):
        super().__init__(timeout=180, channel_id=channel_id)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        embed = discord.Embed(
            title="ðµï¸ Mjrm Games | Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©",
            description="Ø§Ø¶ØºØ· **Ø§ÙØ¶ÙØ§Ù** (3-10 ÙØ§Ø¹Ø¨ÙÙ)",
            color=discord.Color.purple(),
        )
        embed.add_field(
            name=f"ð¥ ({len(self.players)}/10)",
            value="\n".join([f"â¢ {m.mention}" for m in self.players.values()]),
        )
        embed.set_footer(text=f"Ø§ÙÙÙØ¸Ù: {self.host.display_name} â¢ ÙØ¥ØºÙØ§Ù Ø§ÙÙØ¹Ø¨Ø©: /endgame")
        return embed

    @discord.ui.button(label="Ø§ÙØ¶ÙØ§Ù", emoji="â", style=discord.ButtonStyle.success)
    async def jn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or self.started or interaction.user.id in self.players or len(self.players) >= 10:
            await interaction.response.send_message("â ï¸ ÙØ³Ø¬Ù Ø£Ù ÙÙØªÙØ¦!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Ø¨Ø¯Ø¡", emoji="ð", style=discord.ButtonStyle.primary)
    async def st(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.force_closed or interaction.user.id != self.host.id or len(self.players) < 3:
            await interaction.response.send_message("â ï¸ ØªØ­ØªØ§Ø¬ 3 ÙØ§Ø¹Ø¨ÙÙ ÙØ§ÙÙÙØ¸Ù!", ephemeral=True)
            return
        self.started = True
        pl = list(self.players.values())
        cat = random.choice(list(SPY_TOPICS.keys()))
        word = random.choice(SPY_TOPICS[cat])
        spy = random.choice(pl)
        rv = SpyRevealView(self.host, pl, cat, word, spy, self.channel_id)
        register_game(self.channel_id, self.host.id, "Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©", rv)
        embed = discord.Embed(
            title="ðµï¸ Ø¨Ø¯Ø£Øª Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©!",
            description=f"ð Ø§ÙØªØµÙÙÙ: `{cat}`",
            color=discord.Color.purple(),
        )
        await interaction.response.edit_message(embed=embed, view=rv)


# ===================== 9. ØªØ­Ø¯Ù ØµØ¯ÙÙ ÙÙ Ø¯Ø§Ø®Ù Ø§ÙÙØ§Ø¦ÙØ© =====================
class FriendChallengeModal(discord.ui.Modal, title="âï¸ ØªØ­Ø¯Ù ØµØ¯ÙÙ"):
    friend_input = discord.ui.TextInput(
        label="Ø§ÙØªØ¨ ID Ø§ÙØµØ¯ÙÙ Ø£Ù Ø§Ø³ÙÙ ÙÙ Ø§ÙØ³ÙØ±ÙØ±",
        placeholder="ÙØ«Ø§Ù: 123456789012345678 Ø£Ù Ø§Ø³Ù Ø§ÙØµØ¯ÙÙ",
        required=True,
        max_length=100,
    )
    game_type = discord.ui.TextInput(
        label="ÙÙØ¹ Ø§ÙÙØ¹Ø¨Ø© (Ø§ÙØªØ¨: xo Ø£Ù rps)",
        placeholder="xo = Ø¥ÙØ³ Ø£Ù | rps = Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ",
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
                f"â ï¸ ØªÙØ¬Ø¯ ÙØ¹Ø¨Ø© ÙØ´Ø·Ø© Ø­Ø§ÙÙØ§Ù (**{active_name}**). Ø£ÙÙÙÙØ§ Ø¹Ø¨Ø± `/endgame` Ø£ÙÙØ§Ù.",
                ephemeral=True,
            )
            return

        opponent = self._find_member(interaction.guild, self.friend_input.value)
        if not opponent or opponent.bot or opponent.id == self.challenger.id:
            await interaction.response.send_message(
                "â ÙÙ ÙØªÙ Ø§ÙØ¹Ø«ÙØ± Ø¹ÙÙ ØµØ¯ÙÙ ØµØ§ÙØ­! ØªØ£ÙØ¯ ÙÙ ÙØªØ§Ø¨Ø© ID Ø§ÙØµØ¯ÙÙ Ø£Ù Ø§Ø³ÙÙ Ø¨Ø´ÙÙ ØµØ­ÙØ­.",
                ephemeral=True,
            )
            return

        gtype = self.game_type.value.strip().lower()
        if gtype in ("rps", "Ø­Ø¬Ø±Ø©", "Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ"):
            v = RPSChallengeView(self.challenger, opponent, self.channel_id)
            register_game(self.channel_id, self.challenger.id, "Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ", v)
            embed = discord.Embed(
                title="âï¸ Mjrm Games | ØªØ­Ø¯Ù Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ",
                description=f"{self.challenger.mention} ÙØªØ­Ø¯Ù {opponent.mention}! Ø§Ø®ØªØ± Ø­Ø±ÙØªÙ Ø¨Ø§ÙØ£Ø³ÙÙ.",
                color=discord.Color.blurple(),
            )
            await interaction.response.edit_message(content=None, embed=embed, view=v)
        else:
            v = XOView(self.challenger, opponent, self.channel_id)
            register_game(self.channel_id, self.challenger.id, "Ø¥ÙØ³ Ø£Ù", v)
            await interaction.response.edit_message(
                content=f"âï¸ **ØªØ­Ø¯Ù Ø¥ÙØ³ Ø£Ù:** {self.challenger.mention} (â) Ø¶Ø¯ {opponent.mention} (â­)\nð® **Ø§ÙØ¯ÙØ± Ø§ÙØ¢Ù Ø¹ÙÙ: {self.challenger.mention}**",
                embed=None,
                view=v,
            )


# ===================== 10. ÙØ§Ø¦ÙØ© Ø§ÙØ£ÙØ¹Ø§Ø¨ Ø§ÙÙØ±ÙØ²ÙØ© (/games) =====================
class GamesSelectMenu(discord.ui.Select):
    def __init__(self, launcher_id: int, http_session: aiohttp.ClientSession | None = None):
        self.launcher_id = launcher_id
        self.http_session = http_session
        options = [
            discord.SelectOption(
                label="ÙØ¹Ø¨Ø© Ø§ÙÙØ§ÙÙØ§",
                value="mafia",
                description="4-12 ÙØ§Ø¹Ø¨ â¢ Ø£Ø¯ÙØ§Ø± Ø³Ø±ÙØ© Ø¨ØµÙØ± ÙØ®ØµØµØ©",
                emoji="ðª",
            ),
            discord.SelectOption(
                label="Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©",
                value="spy",
                description="3-10 ÙØ§Ø¹Ø¨ÙÙ â¢ Ø§ÙØªØ´Ù ÙÙ ÙØ§ ÙØ¹Ø±Ù Ø§ÙÙÙÙØ©",
                emoji="ðµï¸",
            ),
            discord.SelectOption(
                label="Ø§ÙØ±ÙÙÙØª Ø§ÙÙÙÙÙ",
                value="royal",
                description="2-15 ÙØ§Ø¹Ø¨ â¢ Ø¥ÙØµØ§Ø¡ Ø¹Ø´ÙØ§Ø¦Ù ÙØ§ÙØ¬Ø§Ø¦Ø²Ø© 100 ÙÙØ·Ø©",
                emoji="ð",
            ),
            discord.SelectOption(
                label="Ø¥ÙØ³ Ø£Ù (Ø¶Ø¯ Ø§ÙØ¨ÙØª)",
                value="xo",
                description="ØªØ­Ø¯Ù Ø°ÙÙ Ø¶Ø¯ Ø§ÙØ¨ÙØª Ø¨Ø¶ØºØ·Ø© ÙØ§Ø­Ø¯Ø©",
                emoji="â",
            ),
            discord.SelectOption(
                label="Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ (Ø¶Ø¯ Ø§ÙØ¨ÙØª)",
                value="rps",
                description="Ø¬ÙÙØ© Ø³Ø±ÙØ¹Ø© Ø¶Ø¯ Ø§ÙØ¨ÙØª ÙØ§Ø±Ø¨Ø­ 20 ÙÙØ·Ø©",
                emoji="âï¸",
            ),
            discord.SelectOption(
                label="ØªØ®ÙÙÙ Ø§ÙØ±ÙÙ (1-10)",
                value="guess",
                description="3 ÙØ­Ø§ÙÙØ§Øª ÙØªØ®ÙÙÙ Ø§ÙØ±ÙÙ Ø§ÙØ³Ø±Ù",
                emoji="ð¢",
            ),
            discord.SelectOption(
                label="ÙÙ Ø®ÙØ±ÙÙ",
                value="wyr",
                description="ØªØµÙÙØª Ø¬ÙØ§Ø¹Ù Ø¹ÙÙ Ø£ØµØ¹Ø¨ Ø§ÙØ®ÙØ§Ø±Ø§Øª",
                emoji="ð¤",
            ),
            discord.SelectOption(
                label="Ø¹Ø¬ÙØ© Ø§ÙØ­Ø¸",
                value="roulette",
                description="ÙÙ Ø§ÙØ¹Ø¬ÙØ© ÙØ§Ø±Ø¨Ø­ Ø­ØªÙ 60 ÙÙØ·Ø©",
                emoji="ð°",
            ),
        ]
        super().__init__(placeholder="ð¯ Ø§Ø®ØªØ± Ø§ÙÙØ¹Ø¨Ø© Ø§ÙØªÙ ØªØ±ÙØ¯ Ø¨Ø¯Ø¡ÙØ§...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.launcher_id:
            await interaction.response.send_message(
                "â ÙØ°Ù Ø§ÙÙØ§Ø¦ÙØ© ÙØµØ§Ø­Ø¨ Ø§ÙØ£ÙØ± ÙÙØ·! Ø§ÙØªØ¨ `/games` ÙÙØªØ­ ÙØ§Ø¦ÙØªÙ.", ephemeral=True
            )
            return

        cid = interaction.channel_id
        if cid in ACTIVE_GAMES:
            active_name = ACTIVE_GAMES[cid]["name"]
            await interaction.response.send_message(
                f"â ï¸ ØªÙØ¬Ø¯ ÙØ¹Ø¨Ø© ÙØ´Ø·Ø© Ø­Ø§ÙÙØ§Ù ÙÙ ÙØ°Ù Ø§ÙÙÙØ§Ø© (**{active_name}**).\nØ£ÙÙÙÙØ§ Ø£ÙÙØ§Ù Ø¹Ø¨Ø± `/endgame` ÙØ¨Ù Ø¨Ø¯Ø¡ ÙØ¹Ø¨Ø© Ø¬Ø¯ÙØ¯Ø©.",
                ephemeral=True,
            )
            return

        choice = self.values[0]
        user = interaction.user

        if choice == "mafia":
            v = MafiaLobbyView(user, cid, self.http_session)
            register_game(cid, user.id, "Ø§ÙÙØ§ÙÙØ§", v)
            await interaction.response.edit_message(embed=v.build_embed(), view=v)

        elif choice == "spy":
            v = SpyLobbyView(user, cid)
            register_game(cid, user.id, "Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©", v)
            await interaction.response.edit_message(embed=v.build_embed(), view=v)

        elif choice == "royal":
            v = RoyalRouletteLobby(user, cid)
            register_game(cid, user.id, "Ø§ÙØ±ÙÙÙØª Ø§ÙÙÙÙÙ", v)
            await interaction.response.edit_message(embed=v.build_embed(), view=v)

        elif choice == "xo":
            v = XOView(user, None, cid)
            register_game(cid, user.id, "Ø¥ÙØ³ Ø£Ù", v)
            await interaction.response.edit_message(
                content=f"ð® **Mjrm Games | Ø¥ÙØ³ Ø£Ù â Ø¯ÙØ±Ù ÙØ§ {user.mention} (â):**",
                embed=None,
                view=v,
            )

        elif choice == "rps":
            v = RPSChallengeView(user, None, cid)
            register_game(cid, user.id, "Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ", v)
            embed = discord.Embed(
                title="âï¸ Mjrm Games | Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ",
                description="Ø§Ø®ØªØ± Ø­Ø±ÙØªÙ Ø¨Ø§ÙØ£Ø³ÙÙ ÙØªØ­Ø¯Ù Ø§ÙØ¨ÙØª!",
                color=discord.Color.blurple(),
            )
            await interaction.response.edit_message(content=None, embed=embed, view=v)

        elif choice == "guess":
            v = GuessView(user.id, cid)
            register_game(cid, user.id, "ØªØ®ÙÙÙ Ø§ÙØ±ÙÙ", v)
            await interaction.response.edit_message(
                content="ð¢ **Ø§Ø®ØªØ± Ø§ÙØ±ÙÙ Ø§ÙØ³Ø±Ù Ø¨ÙÙ 1 Ù 10 (ÙØ¯ÙÙ 3 ÙØ­Ø§ÙÙØ§Øª):**",
                embed=None,
                view=v,
            )

        elif choice == "wyr":
            q1, q2 = random.choice(
                [
                    ("Ø¨Ø¯ÙÙ Ø¥ÙØªØ±ÙØª Ø³ÙØ© ÙØ§ÙÙØ©", "Ø¨Ø¯ÙÙ Ø¬ÙØ§Ù Ø³ÙØ© ÙØ§ÙÙØ©"),
                    ("Ø§ÙÙØ¯Ø±Ø© Ø¹ÙÙ Ø§ÙØ·ÙØ±Ø§Ù", "Ø§ÙÙØ¯Ø±Ø© Ø¹ÙÙ Ø§ÙØ§Ø®ØªÙØ§Ø¡"),
                    ("ÙÙÙÙÙ Ø±ÙØ§Ù Ø§ÙØ¢Ù", "10 ÙÙÙÙÙ Ø±ÙØ§Ù Ø¨Ø¹Ø¯ 10 Ø³ÙÙØ§Øª"),
                    ("Ø§ÙØ¹ÙØ´ ÙÙ Ø§ÙÙØ§Ø¶Ù", "Ø§ÙØ¹ÙØ´ ÙÙ Ø§ÙÙØ³ØªÙØ¨Ù"),
                    ("ÙØ±Ø§Ø¡Ø© Ø£ÙÙØ§Ø± Ø§ÙÙØ§Ø³", "Ø§ÙØªØ­ÙÙ ÙÙ Ø§ÙÙÙØª"),
                ]
            )
            v = WYRView(q1, q2, cid)
            register_game(cid, user.id, "ÙÙ Ø®ÙØ±ÙÙ", v)
            await interaction.response.edit_message(content=None, embed=v.build_embed(), view=v)

        elif choice == "roulette":
            v = RouletteView(user.id, cid)
            register_game(cid, user.id, "Ø¹Ø¬ÙØ© Ø§ÙØ­Ø¸", v)
            embed = discord.Embed(
                title="ð° Mjrm Games | Ø¹Ø¬ÙØ© Ø§ÙØ­Ø¸",
                description="Ø§Ø¶ØºØ· **ÙÙ Ø§ÙØ¹Ø¬ÙØ©!** ÙØ¬Ø±Ø¨ Ø­Ø¸Ù Ø§ÙØ¢Ù!",
                color=discord.Color.gold(),
            )
            await interaction.response.edit_message(content=None, embed=embed, view=v)


class GamesHubView(discord.ui.View):
    def __init__(self, launcher: discord.Member, channel_id: int, http_session: aiohttp.ClientSession | None = None):
        super().__init__(timeout=180)
        self.launcher = launcher
        self.channel_id = channel_id
        self.add_item(GamesSelectMenu(launcher.id, http_session))

    @discord.ui.button(label="ØªØ­Ø¯Ù ØµØ¯ÙÙ", emoji="âï¸", style=discord.ButtonStyle.primary, row=1)
    async def challenge_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.launcher.id:
            await interaction.response.send_message("â ÙØ°Ù Ø§ÙÙØ§Ø¦ÙØ© ÙØµØ§Ø­Ø¨ Ø§ÙØ£ÙØ± ÙÙØ·!", ephemeral=True)
            return
        await interaction.response.send_modal(FriendChallengeModal(self.launcher, self.channel_id))

    @discord.ui.button(label="Ø±ØµÙØ¯Ù", emoji="ð°", style=discord.ButtonStyle.secondary, row=1)
    async def bal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        pts = load_scores().get(str(interaction.user.id), 0)
        await interaction.response.send_message(
            f"ð° Ø±ØµÙØ¯Ù Ø§ÙØ­Ø§ÙÙ ÙØ§ **{interaction.user.display_name}**: **{pts}** ÙÙØ·Ø©!",
            ephemeral=True,
        )

    @discord.ui.button(label="Ø§ÙÙØªØµØ¯Ø±ÙÙ", emoji="ð", style=discord.ButtonStyle.secondary, row=1)
    async def top_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        scores = load_scores()
        if not scores:
            await interaction.response.send_message("ð ÙØ§ ØªÙØ¬Ø¯ ÙÙØ§Ø· ÙØ³Ø¬ÙØ© Ø­ØªÙ Ø§ÙØ¢Ù!", ephemeral=True)
            return
        top_players = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:10]
        desc = "\n".join([f"**{idx}.** <@{uid}> â `{pts}` ÙÙØ·Ø©" for idx, (uid, pts) in enumerate(top_players, 1)])
        embed = discord.Embed(title="ð ÙÙØ­Ø© ÙØªØµØ¯Ø±Ù Mjrm Games", description=desc, color=discord.Color.gold())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="Ø¥ØºÙØ§Ù Ø§ÙÙØ§Ø¦ÙØ©", emoji="ðï¸", style=discord.ButtonStyle.danger, row=1)
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.launcher.id:
            await interaction.response.send_message("â ØµØ§Ø­Ø¨ Ø§ÙÙØ§Ø¦ÙØ© ÙÙØ· ÙÙÙÙÙ Ø¥ØºÙØ§ÙÙØ§!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.message.delete()
        except discord.HTTPException:
            await interaction.followup.send("ØªØ¹Ø°Ø± Ø­Ø°Ù Ø§ÙÙØ§Ø¦ÙØ©Ø ÙÙÙ ÙÙÙÙÙ ØªØ¬Ø§ÙÙÙØ§.", ephemeral=True)


# ===================== Ø¥Ø¹Ø¯Ø§Ø¯ Ø§ÙØ¨ÙØª ÙØ§ÙØªØ±Ø­ÙØ¨ ÙØ§ÙØ£ÙØ§ÙØ± =====================
intents = discord.Intents.default()
intents.members = True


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
            print(f"â ï¸ Ø®Ø·Ø£ Ø£Ø«ÙØ§Ø¡ ÙØ²Ø§ÙÙØ© Ø§ÙØ£ÙØ§ÙØ±: {e}")
    try:
        await bot.change_presence(activity=discord.Game(name="Mjrm Games | /games"))
    except Exception:
        pass
    print(f"ð Mjrm Games Ready on Railway: {bot.user}")


@bot.event
async def on_member_join(member: discord.Member):
    if member.bot:
        return
    channel = find_welcome_channel(member.guild)
    if not channel:
        return
    try:
        card = await create_welcome_card(member, bot.http_session)
        embed = discord.Embed(
            title=f"ð Ø£ÙÙØ§Ù Ø¨Ù ÙÙ {member.guild.name}!",
            description=f"ÙØ±Ø­Ø¨Ø§Ù {member.mention} ÙÙ Ø³ÙØ±ÙØ± **{member.guild.name}**!",
            color=discord.Color.blurple(),
        )
        embed.set_image(url="attachment://mjrm_welcome.png")
        await channel.send(content=member.mention, embed=embed, file=card)
    except Exception as e:
        print(f"â ï¸ ØªØ¹Ø°Ø± Ø¥Ø±Ø³Ø§Ù Ø§ÙØªØ±Ø­ÙØ¨ ÙÙØ¹Ø¶Ù {member.id}: {e}")


@bot.tree.command(name="games", description="ÙØªØ­ ÙØ§Ø¦ÙØ© Ø§ÙØ£ÙØ¹Ø§Ø¨ Ø§ÙØªÙØ§Ø¹ÙÙØ© ÙØ§Ø®ØªÙØ§Ø± ÙØ¹Ø¨ØªÙ Ø¨Ø§ÙØ¶ØºØ·")
async def games_cmd(interaction: discord.Interaction):
    pts = load_scores().get(str(interaction.user.id), 0)
    server_name = interaction.guild.name if interaction.guild else "Ø§ÙØ±Ø³Ø§Ø¦Ù Ø§ÙØ®Ø§ØµØ©"
    embed = discord.Embed(
        title="ð® ÙØ±ÙØ² Ø£ÙØ¹Ø§Ø¨ Mjrm Games",
        description=(
            f"ÙØ±Ø­Ø¨Ø§Ù Ø¨Ù ÙÙ ØµØ§ÙØ© Ø£ÙØ¹Ø§Ø¨ **{server_name}**!\n"
            "Ø§Ø®ØªØ± ÙØ¹Ø¨ØªÙ Ø§ÙÙÙØ¶ÙØ© ÙÙ Ø§ÙÙØ§Ø¦ÙØ© Ø§ÙÙÙØ³Ø¯ÙØ© Ø¨Ø§ÙØ£Ø³ÙÙ Ø¨Ø¶ØºØ·Ø© ÙØ§Ø­Ø¯Ø©:\n\n"
            "**ð¥ Ø§ÙØ£ÙØ¹Ø§Ø¨ Ø§ÙØ¬ÙØ§Ø¹ÙØ©:**\n"
            "ðª **Ø§ÙÙØ§ÙÙØ§** â¢ ðµï¸ **Ø¨Ø±Ø§ Ø§ÙØ³Ø§ÙÙØ©** â¢ ð **Ø§ÙØ±ÙÙÙØª Ø§ÙÙÙÙÙ** â¢ ð¤ **ÙÙ Ø®ÙØ±ÙÙ**\n\n"
            "**â¡ Ø§ÙØ£ÙØ¹Ø§Ø¨ Ø§ÙÙØ±Ø¯ÙØ© ÙØ§ÙØªØ­Ø¯ÙØ§Øª:**\n"
            "â **Ø¥ÙØ³ Ø£Ù** â¢ âï¸ **Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ** â¢ ð¢ **ØªØ®ÙÙÙ Ø§ÙØ±ÙÙ** â¢ ð° **Ø¹Ø¬ÙØ© Ø§ÙØ­Ø¸**\n\n"
            "âï¸ ÙØªØ­Ø¯Ù ØµØ¯ÙÙ ÙÙ Ø¥ÙØ³ Ø£Ù Ø£Ù Ø­Ø¬Ø±Ø© ÙØ±ÙØ© ÙÙØµ: Ø§Ø¶ØºØ· Ø²Ø± **ØªØ­Ø¯Ù ØµØ¯ÙÙ**\n"
            "ð ÙØ¥ØºÙØ§Ù Ø£Ù ÙØ¹Ø¨Ø© Ø¬Ø§Ø±ÙØ© ÙÙ Ø§ÙØ±ÙÙ: `/endgame`"
        ),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text=f"Ø±ØµÙØ¯Ù: {pts} ÙÙØ·Ø© â¢ Ø¬ÙÙØ¹ Ø§ÙØ£ÙØ¹Ø§Ø¨ ØªÙØ¯Ø§Ø± ÙÙ ÙØ§Ø¦ÙØ© /games")
    if interaction.guild and interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
    await interaction.response.send_message(
        embed=embed,
        view=GamesHubView(interaction.user, interaction.channel_id, bot.http_session),
    )


@bot.tree.command(name="endgame", description="Ø¥ÙÙØ§Ø¡ ÙØ¥ØºÙØ§Ù Ø§ÙÙØ¹Ø¨Ø© Ø§ÙØ­Ø§ÙÙØ© ÙÙ ÙØ°Ù Ø§ÙÙÙØ§Ø©")
async def endgame_cmd(interaction: discord.Interaction):
    cid = interaction.channel_id
    game_info = ACTIVE_GAMES.get(cid)
    if not game_info:
        await interaction.response.send_message("â¹ï¸ ÙØ§ ØªÙØ¬Ø¯ Ø£Ù ÙØ¹Ø¨Ø© ÙØ´Ø·Ø© ÙÙ ÙØ°Ù Ø§ÙÙÙØ§Ø© Ø­Ø§ÙÙØ§Ù.", ephemeral=True)
        return

    is_host = interaction.user.id == game_info["host_id"]
    is_mod = interaction.user.guild_permissions.manage_messages if interaction.guild else False

    if not (is_host or is_mod):
        await interaction.response.send_message(
            "â ÙÙØ· **ÙÙØ¸Ù Ø§ÙÙØ¹Ø¨Ø©** Ø£Ù **ÙØ´Ø±Ù Ø§ÙØ³ÙØ±ÙØ±** ÙÙÙÙÙ Ø¥ÙÙØ§Ø¡ Ø§ÙÙØ¹Ø¨Ø©!",
            ephemeral=True,
        )
        return

    game_name = game_info["name"]
    view = game_info.get("view")
    if isinstance(view, BaseGameView):
        view.close_by_command()
    clear_game(cid)

    embed = discord.Embed(
        title="ð ØªÙ Ø¥ÙÙØ§Ø¡ ÙØ¥ØºÙØ§Ù Ø§ÙÙØ¹Ø¨Ø©",
        description=f"ØªÙ Ø¥ØºÙØ§Ù ÙØ¹Ø¨Ø© **{game_name}** Ø¨ÙØ§Ø³Ø·Ø© {interaction.user.mention}.",
        color=discord.Color.red(),
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="balance", description="Ø¹Ø±Ø¶ Ø±ØµÙØ¯ Ø§ÙÙÙØ§Ø·")
async def balance_cmd(interaction: discord.Interaction, member: discord.Member = None):
    target = member or interaction.user
    pts = load_scores().get(str(target.id), 0)
    await interaction.response.send_message(f"ð° Ø±ØµÙØ¯ **{target.display_name}**: **{pts}** ÙÙØ·Ø©!")


@bot.tree.command(name="top", description="Ø¹Ø±Ø¶ ÙØ§Ø¦ÙØ© Ø§ÙÙØªØµØ¯Ø±ÙÙ")
async def top_cmd(interaction: discord.Interaction):
    scores = load_scores()
    if not scores:
        await interaction.response.send_message("ð ÙØ§ ØªÙØ¬Ø¯ ÙÙØ§Ø·!")
        return
    top_players = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:10]
    desc = "\n".join([f"**{idx}.** <@{uid}> â `{pts}`" for idx, (uid, pts) in enumerate(top_players, 1)])
    await interaction.response.send_message(
        embed=discord.Embed(title="ð Ø§ÙÙØªØµØ¯Ø±ÙÙ", description=desc, color=discord.Color.gold())
    )


@bot.tree.command(name="help", description="Ø¹Ø±Ø¶ Ø¯ÙÙÙ Ø£ÙØ§ÙØ± Mjrm Games")
async def help_cmd(interaction: discord.Interaction):
    embed = discord.Embed(
        title="ð Ø¯ÙÙÙ Mjrm Games",
        description=(
            "â¢ `/games` â ÙØªØ­ ÙØ§Ø¦ÙØ© Ø§ÙØ£ÙØ¹Ø§Ø¨ ÙØ§ÙØ¨Ø¯Ø¡ Ø¨Ø§ÙØ¶ØºØ·\n"
            "â¢ `/endgame` â Ø¥ÙÙØ§Ø¡ ÙØ¥ØºÙØ§Ù Ø§ÙÙØ¹Ø¨Ø© Ø§ÙØ­Ø§ÙÙØ© ÙÙ Ø§ÙÙÙØ§Ø©\n"
            "â¢ `/balance` â Ø¹Ø±Ø¶ Ø±ØµÙØ¯ Ø§ÙÙÙØ§Ø·\n"
            "â¢ `/top` â Ø¹Ø±Ø¶ ÙØ§Ø¦ÙØ© Ø§ÙÙØªØµØ¯Ø±ÙÙ\n"
            "â¢ `/ping` â ÙØ­Øµ Ø³Ø±Ø¹Ø© Ø§Ø³ØªØ¬Ø§Ø¨Ø© Ø§ÙØ¨ÙØª"
        ),
        color=discord.Color.blurple(),
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="ping", description="ÙØ­Øµ Ø³Ø±Ø¹Ø© Ø§Ø³ØªØ¬Ø§Ø¨Ø© Ø§ÙØ¨ÙØª")
async def ping_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(f"ð **{round(bot.latency * 1000)}ms**")


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    token = os.environ.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError("ÙØªØºÙØ± DISCORD_TOKEN ØºÙØ± ÙØ¶Ø¨ÙØ· ÙÙ Railway Variables")
    bot.run(token, log_handler=None)