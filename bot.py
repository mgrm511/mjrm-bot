import discord
from discord.ext import commands
from discord_games import button_games
import discord_games as games
import random
import asyncio

COLOR = 0x6C5CE7
FOOTER = "MJRM GAMES • تجربة احترافية"

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ==================== نظام المافيا الكامل ====================
class MafiaGame:
    def __init__(self, channel):
        self.channel = channel
        self.players = []
        self.roles = {}
        self.alive = set()
        self.night = True
        self.votes = {}
        self.doctor_save = None
        self.mafia_kill = None
        self.detective_check = None
        self.phase_message = None

    async def start(self):
        if len(self.players) < 4:
            await self.channel.send("❌ تحتاج 4 لاعبين على الأقل لبدء المافيا")
            return

        roles_list = ["مافيا", "طبيب", "محقق"] + ["مدني"] * (len(self.players) - 3)
        random.shuffle(roles_list)
        self.roles = dict(zip(self.players, roles_list))
        self.alive = set(self.players)

        for player in self.players:
            try:
                await player.send(f"🎭 **دورك في المافيا:** {self.roles[player]}")
            except:
                await self.channel.send(f"⚠️ {player.mention} ما يقدر يستقبل رسائل خاصة")

        await self.channel.send("🌙 **بدأت لعبة المافيا!** الأدوار أُرسلت في الخاص.\nالليل الأول يبدأ الآن...")
        await self.night_phase()

    async def night_phase(self):
        self.night = True
        self.votes.clear()
        self.doctor_save = None
        self.mafia_kill = None
        self.detective_check = None

        embed = discord.Embed(title="🌙 الليل", description="المافيا والطبيب والمحقق يقومون بأدوارهم في الخاص...", color=0x2C3E50)
        embed.set_footer(text=FOOTER)
        self.phase_message = await self.channel.send(embed=embed)

        # إرسال خيارات للمافيا والطبيب والمحقق
        for player in list(self.alive):
            role = self.roles[player]
            if role == "مافيا":
                await self.send_action(player, "اختر شخصاً لقتله", "kill")
            elif role == "طبيب":
                await self.send_action(player, "اختر شخصاً لإنقاذه", "save")
            elif role == "محقق":
                await self.send_action(player, "اختر شخصاً للتحقق من دوره", "check")

        await asyncio.sleep(25)
        await self.resolve_night()

    async def send_action(self, player, title, action_type):
        view = discord.ui.View(timeout=20)
        options = [discord.SelectOption(label=p.display_name, value=str(p.id)) for p in self.alive if p != player]
        select = discord.ui.Select(placeholder=title, options=options[:25])

        async def callback(interaction):
            if interaction.user != player:
                return
            target_id = int(select.values[0])
            target = next((p for p in self.alive if p.id == target_id), None)
            if action_type == "kill":
                self.mafia_kill = target
            elif action_type == "save":
                self.doctor_save = target
            elif action_type == "check":
                self.detective_check = target
                role = self.roles.get(target, "غير معروف")
                await player.send(f"🔍 نتيجة التحقيق: {target.display_name} هو **{role}**")
            await interaction.response.send_message("تم تسجيل اختيارك", ephemeral=True)

        select.callback = callback
        view.add_item(select)
        try:
            await player.send(f"**{title}**", view=view)
        except:
            pass

    async def resolve_night(self):
        killed = None
        if self.mafia_kill and self.mafia_kill != self.doctor_save:
            killed = self.mafia_kill
            self.alive.discard(killed)

        result = "🌙 **انتهى الليل**\n"
        if killed:
            result += f"💀 تم قتل **{killed.display_name}**"
        else:
            result += "🛡️ لم يُقتل أحد هذه الليلة"

        await self.channel.send(result)
        if len(self.alive) <= 2:
            await self.end_game()
            return
        await self.day_phase()

    async def day_phase(self):
        self.night = False
        self.votes.clear()
        embed = discord.Embed(title="☀️ النهار", description="ناقشوا وصوتوا على من تريدون إعدامه", color=0xF39C12)
        embed.set_footer(text=FOOTER)
        await self.channel.send(embed=embed)

        view = discord.ui.View(timeout=30)
        options = [discord.SelectOption(label=p.display_name, value=str(p.id)) for p in self.alive]
        select = discord.ui.Select(placeholder="صوّت على شخص", options=options[:25])

        async def vote_callback(interaction):
            if interaction.user not in self.alive:
                return
            target_id = int(select.values[0])
            self.votes[interaction.user.id] = target_id
            await interaction.response.send_message("تم تسجيل صوتك", ephemeral=True)

        select.callback = vote_callback
        view.add_item(select)
        await self.channel.send("صوّتوا الآن:", view=view)
        await asyncio.sleep(30)
        await self.resolve_day()

    async def resolve_day(self):
        if not self.votes:
            await self.channel.send("لم يصوت أحد. ننتقل لليل التالي.")
            await self.night_phase()
            return

        vote_count = {}
        for target_id in self.votes.values():
            vote_count[target_id] = vote_count.get(target_id, 0) + 1

        max_votes = max(vote_count.values())
        executed_id = max(vote_count, key=vote_count.get)
        executed = next((p for p in self.alive if p.id == executed_id), None)

        if executed:
            self.alive.discard(executed)
            await self.channel.send(f"⚖️ تم إعدام **{executed.display_name}**")

        if len([p for p in self.alive if self.roles[p] == "مافيا"]) == 0:
            await self.channel.send("🏆 **فاز المدنيون!**")
            await self.end_game()
        elif len(self.alive) <= 2:
            await self.channel.send("🏆 **فازت المافيا!**")
            await self.end_game()
        else:
            await self.night_phase()

    async def end_game(self):
        roles_text = "\n".join([f"{p.display_name}: {self.roles[p]}" for p in self.players])
        embed = discord.Embed(title="🏁 انتهت اللعبة", description=roles_text, color=COLOR)
        embed.set_footer(text=FOOTER)
        await self.channel.send(embed=embed)

mafia_games = {}

@bot.hybrid_command(name="mafia", description="بدء لعبة مافيا")
async def mafia_start(ctx):
    if ctx.channel.id in mafia_games:
        await ctx.send("⚠️ هناك لعبة مافيا قائمة بالفعل")
        return

    game = MafiaGame(ctx.channel)
    mafia_games[ctx.channel.id] = game

    embed = discord.Embed(title="🎭 لعبة المافيا", description="اضغط الزر للانضمام\nتحتاج 4 لاعبين على الأقل", color=COLOR)
    embed.set_footer(text=FOOTER)

    view = discord.ui.View(timeout=60)
    join_btn = discord.ui.Button(label="انضم", style=discord.ButtonStyle.success)
    start_btn = discord.ui.Button(label="ابدأ اللعبة", style=discord.ButtonStyle.primary)

    async def join(interaction):
        if interaction.user not in game.players:
            game.players.append(interaction.user)
            await interaction.response.send_message(f"✅ انضممت! العدد: {len(game.players)}", ephemeral=True)
        else:
            await interaction.response.send_message("أنت منضم بالفعل", ephemeral=True)

    async def start(interaction):
        if interaction.user != ctx.author:
            return
        await interaction.response.defer()
        await game.start()
        del mafia_games[ctx.channel.id]

    join_btn.callback = join
    start_btn.callback = start
    view.add_item(join_btn)
    view.add_item(start_btn)
    await ctx.send(embed=embed, view=view)

# ==================== قائمة الألعاب ====================
class GamesMenu(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="مافيا", style=discord.ButtonStyle.danger, emoji="🎭")
    async def mafia(self, interaction, button):
        await interaction.response.send_message("اكتب `/mafia` أو `!mafia` لبدء اللعبة", ephemeral=True)

    @discord.ui.button(label="شطرنج", style=discord.ButtonStyle.primary, emoji="♟️")
    async def chess(self, interaction, button):
        await interaction.response.send_message("اكتب `/chess @الخصم`", ephemeral=True)

    @discord.ui.button(label="كونكت فور", style=discord.ButtonStyle.primary, emoji="🔴")
    async def c4(self, interaction, button):
        await interaction.response.send_message("اكتب `/connect4 @الخصم`", ephemeral=True)

    @discord.ui.button(label="تيك تاك تو", style=discord.ButtonStyle.primary, emoji="⭕")
    async def ttt(self, interaction, button):
        await interaction.response.send_message("اكتب `/tictactoe @الخصم`", ephemeral=True)

    @discord.ui.button(label="ووردل", style=discord.ButtonStyle.success, emoji="🟩")
    async def wordle(self, interaction, button):
        game = button_games.BetaWordle()
        await game.start(interaction)

    @discord.ui.button(label="هانغمان", style=discord.ButtonStyle.secondary, emoji="🔤")
    async def hangman(self, interaction, button):
        game = games.Hangman()
        await game.start(interaction)

    @discord.ui.button(label="2048", style=discord.ButtonStyle.success, emoji="🔢")
    async def t48(self, interaction, button):
        game = button_games.BetaTwenty48()
        await game.start(interaction)

@bot.hybrid_command(name="games", description="قائمة الألعاب")
async def games_menu(ctx):
    embed = discord.Embed(
        title="✦ MJRM GAMES ✦",
        description="**الألعاب المتاحة:**\n🎭 مافيا (كاملة)\n♟️ شطرنج • 🔴 كونكت فور • ⭕ تيك تاك تو\n🟩 ووردل • 🔤 هانغمان • 🔢 2048\nوغيرها...",
        color=COLOR
    )
    embed.set_footer(text=FOOTER)
    await ctx.send(embed=embed, view=GamesMenu())

# أوامر الألعاب الأخرى (نفس السابق مع تحسين عربي)
@bot.hybrid_command(name="chess", description="شطرنج")
async def chess(ctx, opponent: discord.Member):
    game = games.Chess(white=ctx.author, black=opponent)
    await game.start(ctx)

@bot.hybrid_command(name="connect4", description="كونكت فور")
async def connect4(ctx, opponent: discord.Member):
    game = games.ConnectFour(red=ctx.author, blue=opponent)
    await game.start(ctx)

@bot.hybrid_command(name="tictactoe", description="تيك تاك تو")
async def tictactoe(ctx, opponent: discord.Member):
    game = button_games.BetaTictactoe(cross=ctx.author, circle=opponent)
    await game.start(ctx)

@bot.hybrid_command(name="wordle", description="ووردل")
async def wordle(ctx):
    game = button_games.BetaWordle()
    await game.start(ctx)

@bot.hybrid_command(name="hangman", description="هانغمان")
async def hangman(ctx):
    game = games.Hangman()
    await game.start(ctx)

@bot.hybrid_command(name="2048", description="2048")
async def twenty48(ctx):
    game = button_games.BetaTwenty48()
    await game.start(ctx)

@bot.event
async def on_ready():
    print(f"البوت جاهز: {bot.user}")
    await bot.tree.sync()

bot.run("ضع_التوكن_هنا")