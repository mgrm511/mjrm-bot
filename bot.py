import os
import io
import json
import random
import asyncio
import aiohttp
from PIL import Image, ImageDraw, ImageFont
import discord
from discord.ext import commands

DATA_FILE = "scores.json"


def load_scores() -> dict:
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_scores(scores: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(scores, f, indent=4, ensure_ascii=False)


def add_points(user_id: int, amount: int) -> int:
    scores = load_scores()
    uid = str(user_id)
    scores[uid] = max(0, int(scores.get(uid, 0)) + amount)
    save_scores(scores)
    return scores[uid]


ROLE_VISUALS = {
    "مافيا": ("MAFIA", (220, 38, 38), "Eliminate citizens secretly at night"),
    "طبيب": ("DOCTOR", (22, 163, 74), "Protect one player every night"),
    "محقق": ("DETECTIVE", (37, 99, 235), "Investigate suspects every night"),
    "مواطن": ("CITIZEN", (217, 119, 6), "Vote out the Mafia during the day"),
}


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


async def create_role_card(member: discord.Member, role_key: str) -> discord.File:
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

    try:
        avatar_url = member.display_avatar.replace(size=256).url
        async with aiohttp.ClientSession() as session:
            async with session.get(avatar_url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                resp.raise_for_status()
                avatar_bytes = await resp.read()
        avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((156, 156))
    except Exception:
        avatar_img = Image.new("RGBA", (156, 156), (40, 44, 60, 255))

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


class RPSChallengeView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member | None):
        super().__init__(timeout=60)
        self.p1 = p1
        self.p2 = p2
        self.choices: dict[int, str] = {}
        self.finished = False

    def disable_all(self):
        for item in self.children:
            item.disabled = True

    async def handle_choice(self, interaction: discord.Interaction, choice: str):
        if self.finished:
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
            embed = discord.Embed(
                title="🎮 Mjrm Games | حجرة ورقة مقص",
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
                embed = discord.Embed(
                    title="⚔️ Mjrm Games | تحدي",
                    description=f"**{self.p1.display_name}**: `{c1}`\n**{self.p2.display_name}**: `{c2}`\n\n{res}",
                    color=col,
                )
                await interaction.response.edit_message(embed=embed, view=self)

    def evaluate(self, c1, c2, n1, n2, id1, id2):
        if c1 == c2:
            return "🤝 **تعادل!**", discord.Color.light_grey()
        if (c1 == "حجرة" and c2 == "مقص") or (c1 == "ورقة" and c2 == "حجرة") or (c1 == "مقص" and c2 == "ورقة"):
            return f"🏆 **فاز {n1}!** (+20 نقطة، رصيده: `{add_points(id1, 20)}`)", discord.Color.green()
        if id2:
            return f"🏆 **فاز {n2}!** (+20 نقطة، رصيده: `{add_points(id2, 20)}`)", discord.Color.green()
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


class XOButton(discord.ui.Button):
    def __init__(self, row: int, col: int):
        super().__init__(label="➖", style=discord.ButtonStyle.secondary, row=row)
        self.r = row
        self.c = col

    async def callback(self, interaction: discord.Interaction):
        view: XOView = self.view
        if view.finished:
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


class XOView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member | None):
        super().__init__(timeout=120)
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
        for item in self.children:
            item.disabled = True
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


class GuessButton(discord.ui.Button):
    def __init__(self, num: int):
        super().__init__(label=str(num), style=discord.ButtonStyle.secondary, row=(num - 1) // 5)
        self.num = num

    async def callback(self, interaction: discord.Interaction):
        view: GuessView = self.view
        if view.finished:
            await interaction.response.send_message("⏳ انتهت الجولة!", ephemeral=True)
            return
        if interaction.user.id != view.author_id:
            await interaction.response.send_message("❌ ليست لك!", ephemeral=True)
            return

        if self.num == view.secret:
            view.finished = True
            for item in view.children:
                item.disabled = True
            self.style = discord.ButtonStyle.success
            await interaction.response.edit_message(
                content=f"🎯 **صحيح! الرقم `{view.secret}`.** (+25 نقطة، رصيدك: `{add_points(interaction.user.id, 25)}`)",
                view=view,
            )
        else:
            view.attempts -= 1
            self.disabled = True
            self.style = discord.ButtonStyle.danger
            if view.attempts <= 0:
                view.finished = True
                for item in view.children:
                    item.disabled = True
                await interaction.response.edit_message(
                    content=f"❌ **انتهت المحاولات!** الرقم كان `{view.secret}`.",
                    view=view,
                )
            else:
                hint = "أكبر ⬆️" if self.num < view.secret else "أصغر ⬇️"
                await interaction.response.edit_message(
                    content=f"🔢 خطأ! الرقم **{hint}** من `{self.num}` (باقي {view.attempts} محاولات)",
                    view=view,
                )


class GuessView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        self.secret = random.randint(1, 10)
        self.attempts = 3
        self.finished = False
        for n in range(1, 11):
            self.add_item(GuessButton(n))


class WYRView(discord.ui.View):
    def __init__(self, q1: str, q2: str):
        super().__init__(timeout=300)
        self.q1 = q1
        self.q2 = q2
        self.v1: set[int] = set()
        self.v2: set[int] = set()

    def build_embed(self):
        c1, c2 = len(self.v1), len(self.v2)
        tot = c1 + c2
        p1 = round((c1 / tot) * 100) if tot else 0
        p2 = round((c2 / tot) * 100) if tot else 0
        embed = discord.Embed(title="🤔 Mjrm Games | لو خيروك...", color=discord.Color.blurple())
        embed.add_field(name="1️⃣ الخيار الأول", value=f"**{self.q1}** (`{p1}%` | {c1} صوت)", inline=False)
        embed.add_field(name="2️⃣ الخيار الثاني", value=f"**{self.q2}** (`{p2}%` | {c2} صوت)", inline=False)
        return embed

    @discord.ui.button(label="الخيار الأول", emoji="1️⃣", style=discord.ButtonStyle.primary)
    async def opt1(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.v2.discard(interaction.user.id)
        self.v1.add(interaction.user.id)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="الخيار الثاني", emoji="2️⃣", style=discord.ButtonStyle.success)
    async def opt2(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.v1.discard(interaction.user.id)
        self.v2.add(interaction.user.id)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class RouletteView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        self.spun = False

    @discord.ui.button(label="لف العجلة!", emoji="🎰", style=discord.ButtonStyle.success)
    async def spin(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("❌ ليست لك!", ephemeral=True)
            return
        if self.spun:
            await interaction.response.send_message("⚠️ لقد لفيت العجلة بالفعل!", ephemeral=True)
            return

        self.spun = True
        txt, pts, col = random.choice(
            [
                ("💎 جائزة كبرى! +60 نقطة", 60, discord.Color.gold()),
                ("🍀 حظ رائع! +30 نقطة", 30, discord.Color.green()),
                ("🪙 +15 نقطة", 15, discord.Color.blue()),
                ("💨 0 نقطة!", 0, discord.Color.red()),
            ]
        )
        button.disabled = True
        button.label = "تم"
        embed = discord.Embed(
            title="🎰 Mjrm Games | روليت",
            description=f"{txt}\n💰 رصيدك: **{add_points(interaction.user.id, pts)}**",
            color=col,
        )
        await interaction.response.edit_message(embed=embed, view=self)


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
        if self.game.phase != "night" or self.game.night_resolved:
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
        if self.game.phase != "day" or self.game.day_resolved:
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


class MafiaDayVoteView(discord.ui.View):
    def __init__(self, game: "MafiaGameView"):
        super().__init__(timeout=90)
        self.add_item(MafiaDayVoteSelect(game))


class MafiaGameView(discord.ui.View):
    def __init__(self, host: discord.Member, players: dict[int, discord.Member]):
        super().__init__(timeout=600)
        self.host = host
        self.all_players = dict(players)
        self.alive = dict(players)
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

    def disable_all(self):
        for item in self.children:
            item.disabled = True

    async def check_night_complete(self):
        if self.night_resolved or self.game_over:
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
        if not self.channel:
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
        embed = discord.Embed(
            title=f"⚖️ محكمة المدينة — اليوم {self.round_num}",
            description=f"**الأحياء:** {alive_mentions}",
            color=discord.Color.orange(),
        )
        await self.channel.send(embed=embed, view=MafiaDayVoteView(self))

    async def resolve_day_votes(self):
        if not self.channel or self.game_over:
            return
        counts: dict[str, int] = {}
        for choice in self.day_votes.values():
            counts[choice] = counts.get(choice, 0) + 1

        if not counts:
            await self.channel.send("⏭️ **لم يتم تسجيل أصوات، تم تخطي التصويت.**")
        else:
            top = max(counts, key=lambda k: counts[k])
            if top == "skip":
                await self.channel.send("⏭️ **تم تخطي التصويت.**")
            else:
                eid = int(top)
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
        embed = discord.Embed(
            title=f"🌙 حلّ الليل — الجولة {self.round_num}",
            description="نفذوا مهامكم الليلية بالأسفل!",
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
            for pid, role in self.roles.items():
                if role != "مافيا":
                    add_points(pid, 60)
            summary = "\n".join([f"• <@{pid}>: **{ROLE_INFO[role][0]}**" for pid, role in self.roles.items()])
            embed = discord.Embed(
                title="🏆 Mjrm Games | انتصر المواطنون!",
                description=f"+60 نقطة لكل مواطن\n\n{summary}",
                color=discord.Color.green(),
            )
            await self.channel.send(embed=embed)
            return True

        if len(mafias) >= len(citizens):
            self.game_over = True
            self.disable_all()
            for pid, role in self.roles.items():
                if role == "مافيا":
                    add_points(pid, 90)
            summary = "\n".join([f"• <@{pid}>: **{ROLE_INFO[role][0]}**" for pid, role in self.roles.items()])
            embed = discord.Embed(
                title="🔪 Mjrm Games | انتصرت المافيا!",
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
        rk = self.roles[uid]
        title, desc = ROLE_INFO[rk]
        card = await create_role_card(self.all_players[uid], rk)
        await interaction.followup.send(content=f"🎭 **دورك: {title}**\n{desc}", file=card, ephemeral=True)

    @discord.ui.button(label="مهمتي الليلية", emoji="🌙", style=discord.ButtonStyle.danger)
    async def night_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if self.game_over or self.phase != "night" or uid not in self.alive:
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


class MafiaLobbyView(discord.ui.View):
    def __init__(self, host: discord.Member):
        super().__init__(timeout=240)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        names = "\n".join([f"• {m.mention}" for m in self.players.values()])
        embed = discord.Embed(
            title="🔪 Mjrm Games | لعبة المافيا",
            description="اضغط **انضمام** (4-12 لاعباً) مع بطاقات صور سرية!",
            color=discord.Color.dark_red(),
        )
        embed.add_field(name=f"👥 اللاعبون ({len(self.players)}/12)", value=names)
        return embed

    @discord.ui.button(label="انضمام", emoji="➕", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started or interaction.user.id in self.players or len(self.players) >= 12:
            await interaction.response.send_message("⚠️ مسجل بالفعل أو الغرفة ممتلئة!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء المافيا", emoji="🔥", style=discord.ButtonStyle.danger)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id or len(self.players) < 4:
            await interaction.response.send_message("⚠️ تحتاج 4 لاعبين على الأقل وأن تكون المنظم!", ephemeral=True)
            return
        self.started = True
        gv = MafiaGameView(self.host, self.players)
        gv.channel = interaction.channel
        embed = discord.Embed(
            title="🌙 بدأت المافيا — الليلة الأولى!",
            description="اكشف بطاقتك ونفذ مهمتك الليلية!",
            color=discord.Color.dark_blue(),
        )
        await interaction.response.edit_message(embed=embed, view=gv)


class RoyalRouletteLobby(discord.ui.View):
    def __init__(self, host: discord.Member):
        super().__init__(timeout=180)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        embed = discord.Embed(
            title="👑 Mjrm Games | الروليت الملكي",
            description="الفائز الأخير يربح **100 نقطة**!",
            color=discord.Color.gold(),
        )
        embed.add_field(
            name=f"👥 المشاركون ({len(self.players)}/15)",
            value="\n".join([f"• {m.mention}" for m in self.players.values()]),
        )
        return embed

    @discord.ui.button(label="دخول", emoji="🎟️", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started or interaction.user.id in self.players or len(self.players) >= 15:
            await interaction.response.send_message("⚠️ غير متاح!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء الإقصاء", emoji="🔥", style=discord.ButtonStyle.danger)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id or len(self.players) < 2:
            await interaction.response.send_message("⚠️ تحتاج لاعبين على الأقل وأن تكون المنظم!", ephemeral=True)
            return
        self.started = True
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(content="🔥 **بدأت المعركة!**", embed=self.build_embed(), view=self)

        alive = list(self.players.values())
        rnd = 1
        while len(alive) > 1:
            await asyncio.sleep(3)
            killer = random.choice(alive)
            victim = random.choice([p for p in alive if p.id != killer.id])
            alive.remove(victim)
            await interaction.followup.send(
                f"💣 **الجولة {rnd}:** {killer.mention} أقصى {victim.mention}! (المتبقي: `{len(alive)}`)"
            )
            rnd += 1

        winner = alive[0]
        win_embed = discord.Embed(
            title="👑 بطل الروليت!",
            description=f"🎉 {winner.mention} ربح **100 نقطة** (رصيده: `{add_points(winner.id, 100)}`)",
            color=discord.Color.gold(),
        )
        await interaction.followup.send(embed=win_embed)


SPY_TOPICS = {
    "فواكه": ["تفاح", "موز", "بطيخ", "مانجو"],
    "حيوانات": ["أسد", "بطريق", "زرافة", "صقر"],
    "أكلات": ["كبسة", "شاورما", "مندي", "بيتزا"],
    "مدن": ["الرياض", "دبي", "القاهرة", "طوكيو"],
}


class SpyVoteSelect(discord.ui.Select):
    def __init__(self, players: list[discord.Member], spy: discord.Member, word: str):
        self.spy = spy
        self.word = word
        self.players = players
        self.votes: dict[int, int] = {}
        self.resolved = False
        options = [
            discord.SelectOption(label=p.display_name[:100], value=str(p.id), emoji="🕵️") for p in players
        ]
        super().__init__(placeholder="من هو برا السالفة؟", options=options)

    async def callback(self, interaction: discord.Interaction):
        if self.resolved:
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
                embed=discord.Embed(title="🏁 نتيجة برا السالفة", description=desc, color=col),
                view=self.view,
            )


class SpyRevealView(discord.ui.View):
    def __init__(self, host: discord.Member, players: list[discord.Member], cat: str, word: str, spy: discord.Member):
        super().__init__(timeout=300)
        self.host = host
        self.players = players
        self.cat = cat
        self.word = word
        self.spy = spy

    @discord.ui.button(label="اكشف دوري سراً", emoji="👁️", style=discord.ButtonStyle.primary)
    async def rev(self, interaction: discord.Interaction, button: discord.ui.Button):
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
        if interaction.user.id != self.host.id:
            await interaction.response.send_message("❌ المنظم فقط!", ephemeral=True)
            return
        view = discord.ui.View(timeout=180)
        view.add_item(SpyVoteSelect(self.players, self.spy, self.word))
        await interaction.response.edit_message(
            embed=discord.Embed(title="🗳️ صوّتوا الآن!", color=discord.Color.orange()),
            view=view,
        )


class SpyLobbyView(discord.ui.View):
    def __init__(self, host: discord.Member):
        super().__init__(timeout=180)
        self.host = host
        self.players: dict[int, discord.Member] = {host.id: host}
        self.started = False

    def build_embed(self):
        embed = discord.Embed(title="🕵️ Mjrm Games | برا السالفة", color=discord.Color.purple())
        embed.add_field(
            name=f"👥 ({len(self.players)}/10)",
            value="\n".join([f"• {m.mention}" for m in self.players.values()]),
        )
        return embed

    @discord.ui.button(label="انضمام", emoji="➕", style=discord.ButtonStyle.success)
    async def jn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started or interaction.user.id in self.players or len(self.players) >= 10:
            await interaction.response.send_message("⚠️ مسجل أو ممتلئ!", ephemeral=True)
            return
        self.players[interaction.user.id] = interaction.user
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="بدء", emoji="🚀", style=discord.ButtonStyle.primary)
    async def st(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.host.id or len(self.players) < 3:
            await interaction.response.send_message("⚠️ تحتاج 3 لاعبين والمنظم!", ephemeral=True)
            return
        self.started = True
        pl = list(self.players.values())
        cat = random.choice(list(SPY_TOPICS.keys()))
        word = random.choice(SPY_TOPICS[cat])
        spy = random.choice(pl)
        embed = discord.Embed(
            title="🕵️ بدأت برا السالفة!",
            description=f"📂 التصنيف: `{cat}`",
            color=discord.Color.purple(),
        )
        await interaction.response.edit_message(
            embed=embed, view=SpyRevealView(self.host, pl, cat, word, spy)
        )


intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    await bot.tree.sync()
    await bot.change_presence(activity=discord.Game(name="Mjrm Games | /help"))
    print(f"🚀 Mjrm Games Ready: {bot.user}")


@bot.tree.command(name="help", description="قائمة ألعاب Mjrm Games")
async def help_cmd(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎮 مركز ألعاب Mjrm Games",
        description=(
            "`/mafia` مافيا بالصور | `/spy` برا السالفة | `/royal` روليت ملكي\n"
            "`/xo` إكس أو | `/rps` حجرة ورقة مقص | `/wyr` لو خيروك\n"
            "`/guess` تخمين الرقم | `/roulette` عجلة الحظ | `/balance` رصيدك | `/top` المتصدرين"
        ),
        color=discord.Color.blurple(),
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="mafia", description="لعبة المافيا مع بطاقات الصور")
async def mafia_cmd(interaction: discord.Interaction):
    view = MafiaLobbyView(interaction.user)
    await interaction.response.send_message(embed=view.build_embed(), view=view)


@bot.tree.command(name="spy", description="لعبة برا السالفة")
async def spy_cmd(interaction: discord.Interaction):
    view = SpyLobbyView(interaction.user)
    embed = discord.Embed(
        title="🕵️ Mjrm Games | برا السالفة",
        description="اضغط انضمام (3-10 لاعبين)",
        color=discord.Color.purple(),
    )
    embed.add_field(name="👥 (1/10)", value=f"• {interaction.user.mention}")
    await interaction.response.send_message(embed=embed, view=view)


@bot.tree.command(name="royal", description="الروليت الملكي الجماعي")
async def royal_cmd(interaction: discord.Interaction):
    view = RoyalRouletteLobby(interaction.user)
    await interaction.response.send_message(embed=view.build_embed(), view=view)


@bot.tree.command(name="xo", description="إكس أو ضد صديق أو البوت")
async def xo_cmd(interaction: discord.Interaction, opponent: discord.Member = None):
    if opponent and (opponent.bot or opponent.id == interaction.user.id):
        await interaction.response.send_message("❌ خصم غير صالح!", ephemeral=True)
        return
    await interaction.response.send_message("🎮 **Mjrm Games | إكس أو:**", view=XOView(interaction.user, opponent))


@bot.tree.command(name="rps", description="حجرة ورقة مقص")
async def rps_cmd(interaction: discord.Interaction, opponent: discord.Member = None):
    if opponent and (opponent.bot or opponent.id == interaction.user.id):
        await interaction.response.send_message("❌ خصم غير صالح!", ephemeral=True)
        return
    await interaction.response.send_message(
        embed=discord.Embed(title="🎮 حجرة ورقة مقص", color=discord.Color.blurple()),
        view=RPSChallengeView(interaction.user, opponent),
    )


@bot.tree.command(name="guess", description="خمن الرقم 1-10")
async def guess_cmd(interaction: discord.Interaction):
    await interaction.response.send_message("🔢 **اختر الرقم:**", view=GuessView(interaction.user.id))


@bot.tree.command(name="wyr", description="لو خيروك")
async def wyr_cmd(interaction: discord.Interaction):
    q1, q2 = random.choice(
        [
            ("بدون إنترنت سنة", "بدون جوال سنة"),
            ("الطيران", "الاختفاء"),
            ("مليون الآن", "10 مليون بعد 10 سنوات"),
        ]
    )
    view = WYRView(q1, q2)
    await interaction.response.send_message(embed=view.build_embed(), view=view)


@bot.tree.command(name="roulette", description="عجلة الحظ")
async def roulette_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(
        embed=discord.Embed(title="🎰 عجلة الحظ", color=discord.Color.gold()),
        view=RouletteView(interaction.user.id),
    )


@bot.tree.command(name="balance", description="رصيد النقاط")
async def balance_cmd(interaction: discord.Interaction, member: discord.Member = None):
    target = member or interaction.user
    pts = load_scores().get(str(target.id), 0)
    await interaction.response.send_message(f"💰 رصيد **{target.display_name}**: **{pts}** نقطة!")


@bot.tree.command(name="top", description="المتصدرين")
async def top_cmd(interaction: discord.Interaction):
    scores = load_scores()
    if not scores:
        await interaction.response.send_message("📉 لا توجد نقاط!")
        return
    top_players = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:10]
    desc = "\n".join([f"**{idx}.** <@{uid}> — `{pts}`" for idx, (uid, pts) in enumerate(top_players, 1)])
    await interaction.response.send_message(embed=discord.Embed(title="🏆 المتصدرين", description=desc, color=discord.Color.gold()))


@bot.tree.command(name="ping", description="سرعة البوت")
async def ping_cmd(interaction: discord.Interaction):
    await interaction.response.send_message(f"🏓 **{round(bot.latency * 1000)}ms**")


if __name__ == "__main__":
    token = os.environ.get("DISCORD_TOKEN")
    if token:
        bot.run(token)
    else:
        print("❌ لم يتم العثور على المتغير البيئي DISCORD_TOKEN")