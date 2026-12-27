import {
  Client,
  GatewayIntentBits,
  EmbedBuilder,
  ActionRowBuilder,
  ButtonBuilder,
  ButtonStyle,
  StringSelectMenuBuilder,
  Interaction,
  SlashCommandBuilder,
  REST,
  Routes,
  User,
  MessageFlags,
  TextChannel,
} from "discord.js";
import "dotenv/config";
import { THEME } from "./theme";

const client = new Client({
  intents: [
    GatewayIntentBits.Guilds,
    GatewayIntentBits.GuildMessages,
    GatewayIntentBits.MessageContent,
  ],
});

// ================= الاقتصاد والترتيب =================
const coins = new Map<string, number>();
const wins = new Map<string, number>();
const getCoins = (id: string) => coins.get(id) ?? 500;
const addCoins = (id: string, delta: number) =>
  coins.set(id, Math.max(0, getCoins(id) + delta));
const addWin = (id: string) => wins.set(id, (wins.get(id) ?? 0) + 1);

function shuffle<T>(arr: T[]): T[] {
  return [...arr].sort(() => Math.random() - 0.5);
}

// ================= بنك الأسئلة الثقافية المتتالية =================
interface TriviaItem {
  q: string;
  options: [string, string, string, string];
  answerIndex: number;
  category: string;
}

const TRIVIA_BANK: TriviaItem[] = [
  { q: "ما هي أكبر قارة في العالم من حيث المساحة؟", options: ["أفريقيا", "آسيا", "أوروبا", "أمريكا الشمالية"], answerIndex: 1, category: "جغرافيا" },
  { q: "أي كوكب يُعرف بالكوكب الأحمر؟", options: ["زحل", "المريخ", "عطارد", "نبتون"], answerIndex: 1, category: "علوم" },
  { q: "كم عدد أوتار العود القياسي في الموسيقى العربية؟", options: ["4", "5", "6", "8"], answerIndex: 1, category: "ثقافة" },
  { q: "ما هي عاصمة اليابان؟", options: ["كيوتو", "أوساكا", "طوكيو", "ناغويا"], answerIndex: 2, category: "جغرافيا" },
  { q: "في أي عام هبط الإنسان لأول مرة على سطح القمر؟", options: ["1965", "1969", "1973", "1980"], answerIndex: 1, category: "تاريخ" },
  { q: "ما هو أسرع حيوان بري؟", options: ["الفهد", "الغزال", "النمر", "الحصان"], answerIndex: 0, category: "طبيعة" },
  { q: "ما العنصر الكيميائي الذي رمزه Au؟", options: ["الفضة", "الألمنيوم", "الذهب", "النحاس"], answerIndex: 2, category: "علوم" },
  { q: "أي دولة تُعرف بأرض الشمس المشرقة؟", options: ["كوريا", "اليابان", "تايلاند", "الصين"], answerIndex: 1, category: "جغرافيا" },
  { q: "كم عدد لاعبي فريق كرة القدم داخل الملعب؟", options: ["9", "10", "11", "12"], answerIndex: 2, category: "رياضة" },
  { q: "ما أطول نهر في العالم؟", options: ["الأمازون", "النيل", "الفرات", "الدانوب"], answerIndex: 1, category: "جغرافيا" },
  { q: "أي لغة هي الأكثر انتشارًا كأول لغة في العالم؟", options: ["الإنجليزية", "الإسبانية", "الصينية الماندرين", "العربية"], answerIndex: 2, category: "عام" },
  { q: "ما هو الغاز الأكثر وفرة في الغلاف الجوي للأرض؟", options: ["الأكسجين", "ثاني أكسيد الكربون", "النيتروجين", "الهيليوم"], answerIndex: 2, category: "علوم" },
  { q: "من رسم لوحة الموناليزا؟", options: ["فان جوخ", "ليوناردو دافنشي", "بيكاسو", "مايكل أنجلو"], answerIndex: 1, category: "فن" },
  { q: "كم عدد ألوان قوس المطر التقليدية؟", options: ["5", "6", "7", "8"], answerIndex: 2, category: "علوم" },
  { q: "ما أعمق محيط على سطح الأرض؟", options: ["الأطلسي", "الهندي", "المتجمد", "الهادئ"], answerIndex: 3, category: "جغرافيا" },
  { q: "أين يقع برج إيفل؟", options: ["لندن", "روما", "باريس", "مدريد"], answerIndex: 2, category: "معالم" },
  { q: "ما الحيوان الذي لا ينام طوال حياته تقريبًا؟", options: ["الدلفين", "القرش", "الضفدع", "البومة"], answerIndex: 1, category: "طبيعة" },
  { q: "كم عدد أيام السنة الكبيسة؟", options: ["364", "365", "366", "367"], answerIndex: 2, category: "عام" },
  { q: "ما هو أصغر كوكب في المجموعة الشمسية؟", options: ["عطارد", "المريخ", "الزهرة", "بلوتو"], answerIndex: 0, category: "علوم" },
  { q: "ما العملة الرسمية للمملكة المتحدة؟", options: ["اليورو", "الدولار", "الجنيه الإسترليني", "الفرنك"], answerIndex: 2, category: "اقتصاد" },
];

// ================= جلسات الأسئلة المتتالية =================
interface TriviaSession {
  channelId: string;
  hostId: string;
  queue: TriviaItem[];
  index: number;
  scores: Map<string, number>;
  answeredThisRound: Set<string>;
  roundWinnerId?: string;
  active: boolean;
}
const triviaSessions = new Map<string, TriviaSession>();

function buildTriviaEmbed(session: TriviaSession) {
  const item = session.queue[session.index];
  return new EmbedBuilder()
    .setColor(THEME.colors.neon)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle(`🧠 سلسلة الأسئلة الثقافية • ${session.index + 1}/${session.queue.length}`)
    .setDescription(
      [
        `> **التصنيف:** \`${item.category}\``,
        "",
        `### ${item.q}`,
        "",
        `أسرع إجابة صحيحة تكسب **+50** ${THEME.currency}`,
      ].join("\n")
    )
    .setImage(THEME.bannerUrl)
    .setThumbnail(THEME.logoUrl)
    .setFooter({ text: THEME.footer });
}

function buildTriviaButtons(session: TriviaSession) {
  const item = session.queue[session.index];
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    item.options.map((opt, idx) =>
      new ButtonBuilder()
        .setCustomId(`tr_ans_${idx}`)
        .setLabel(`${["A", "B", "C", "D"][idx]} · ${opt}`.slice(0, 80))
        .setStyle(ButtonStyle.Secondary)
    )
  );
}

async function sendNextTrivia(channel: TextChannel, session: TriviaSession) {
  if (!session.active) return;
  if (session.index >= session.queue.length) {
    session.active = false;
    triviaSessions.delete(session.channelId);

    const ranking = [...session.scores.entries()].sort((a, b) => b[1] - a[1]);
    ranking.forEach(([uid, pts], i) => {
      addCoins(uid, i === 0 ? 350 : pts * 25);
      if (i === 0) addWin(uid);
    });

    await channel.send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.gold)
          .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
          .setTitle("🏆 ختام السلسلة الثقافية")
          .setDescription(
            ranking.length
              ? ranking
                  .map(([id, pts], i) => `${i === 0 ? "👑" : `**${i + 1}.**`} <@${id}> — **${pts}** نقاط`)
                  .join("\n")
              : "لم يشارك أحد."
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: THEME.footer }),
      ],
    });
    return;
  }

  session.answeredThisRound.clear();
  session.roundWinnerId = undefined;

  await channel.send({
    embeds: [buildTriviaEmbed(session)],
    components: [buildTriviaButtons(session)],
  });
}

// ================= جلسات التخمين الجماعي =================
interface GuessSession {
  channelId: string;
  mode: "NUMBER" | "WORD";
  secret: string;
  hint: string;
  attempts: number;
}
const guessSessions = new Map<string, GuessSession>();

const WORD_PUZZLES = [
  { word: "القاهرة", hint: "مدينة عربية عريقة على ضفاف النيل" },
  { word: "تلسكوب", hint: "أداة لرصد النجوم والكواكب" },
  { word: "بركان", hint: "جبل يخرج منه الحمم والصهارة" },
  { word: "مكتبة", hint: "مكان حفظ الكتب والمعرفة" },
  { word: "بوصلة", hint: "أداة تحدد الاتجاهات الأربعة" },
  { word: "سراب", hint: "وهم بصري يظهر في الصحراء" },
];

// ================= مافيا (أدوار وإجراءات داخل القناة Ephemeral) =================
type Role = "MAFIA" | "DOCTOR" | "DETECTIVE" | "CITIZEN";
type Phase = "LOBBY" | "NIGHT" | "DAY";

interface MafiaPlayer {
  user: User;
  role: Role;
  alive: boolean;
}
interface MafiaGame {
  channelId: string;
  hostId: string;
  phase: Phase;
  dayCount: number;
  players: Map<string, MafiaPlayer>;
  nightKill?: string;
  nightHeal?: string;
  actedNight: Set<string>;
  votes: Map<string, string>;
}
const mafiaGames = new Map<string, MafiaGame>();

function roleLabel(role: Role) {
  if (role === "MAFIA") return "🕶️ مافيا";
  if (role === "DOCTOR") return "🩺 طبيب";
  if (role === "DETECTIVE") return "🕵️ محقق";
  return "🏙️ مواطن";
}

function mafiaLobbyEmbed(g: MafiaGame) {
  const list = [...g.players.values()].map((p, i) => `**${i + 1}.** <@${p.user.id}>`);
  return new EmbedBuilder()
    .setColor(THEME.colors.obsidian)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle("🎭 MJRM MAFIA • غرفة العمليات")
    .setDescription(
      [
        `المضيف: <@${g.hostId}> · اللاعبون: **${g.players.size}** (الحد الأدنى 4)`,
        "الأدوار وإجراءات الليل تظهر **داخل القناة لك وحدك** (بدون خاص).",
        "",
        "**القائمة:**",
        list.join("\n"),
      ].join("\n")
    )
    .setImage(THEME.bannerUrl)
    .setThumbnail(THEME.logoUrl)
    .setFooter({ text: THEME.footer });
}

function mafiaLobbyButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("mf_join").setLabel("انضمام").setStyle(ButtonStyle.Success),
    new ButtonBuilder().setCustomId("mf_start").setLabel("بدء الليلة").setStyle(ButtonStyle.Danger)
  );
}

function mafiaNightButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("mf_role").setLabel("🎭 دوري وإجراء الليل").setStyle(ButtonStyle.Primary),
    new ButtonBuilder().setCustomId("mf_resolve").setLabel("☀️ إنهاء الليل (المضيف)").setStyle(ButtonStyle.Secondary)
  );
}

function mafiaDayComponents(g: MafiaGame) {
  const alive = [...g.players.values()].filter((p) => p.alive);
  const menu = new ActionRowBuilder<StringSelectMenuBuilder>().addComponents(
    new StringSelectMenuBuilder()
      .setCustomId("mf_vote")
      .setPlaceholder("صوّت لاستبعاد مشتبه به...")
      .addOptions(alive.map((p) => ({ label: p.user.username.slice(0, 90), value: p.user.id })))
  );
  const endBtn = new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("mf_end_day").setLabel("🌙 إغلاق التصويت (المضيف)").setStyle(ButtonStyle.Danger)
  );
  return [menu, endBtn];
}

// ================= لوحة التحكم الرئيسية =================
function buildArenaEmbed(user: User) {
  return new EmbedBuilder()
    .setColor(THEME.colors.neon)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle(THEME.arenaTitle)
    .setDescription(
      [
        `مرحبًا <@${user.id}> · رصيدك: **${getCoins(user.id)}** ${THEME.currency} · انتصاراتك: **${wins.get(user.id) ?? 0}**`,
        "",
        "• **أسئلة متتالية:** 20 سؤالًا متواصلًا مع نقاط فورية",
        "• **تخمين جماعي:** أرقام أو كلمات مباشرة في الشات",
        "• **مافيا:** أدوار وإجراءات مخفية داخل القناة (`Ephemeral`)",
      ].join("\n")
    )
    .setImage(THEME.bannerUrl)
    .setThumbnail(THEME.logoUrl)
    .setFooter({ text: THEME.footer })
    .setTimestamp();
}

function buildArenaButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("hub_trivia").setLabel("🧠 أسئلة متتالية").setStyle(ButtonStyle.Primary),
    new ButtonBuilder().setCustomId("hub_guess_num").setLabel("🔢 تخمين رقم").setStyle(ButtonStyle.Success),
    new ButtonBuilder().setCustomId("hub_guess_word").setLabel("🧩 تخمين كلمة").setStyle(ButtonStyle.Secondary),
    new ButtonBuilder().setCustomId("hub_mafia").setLabel("🎭 مافيا").setStyle(ButtonStyle.Danger)
  );
}

// ================= تسجيل الأوامر (فوري على السيرفر إذا وُجد GUILD_ID) =================
async function registerCommands() {
  const token = process.env.DISCORD_TOKEN;
  const clientId = process.env.CLIENT_ID;
  const guildId = process.env.GUILD_ID;
  if (!token || !clientId) {
    console.warn("Missing DISCORD_TOKEN or CLIENT_ID");
    return;
  }

  const commands = [
    new SlashCommandBuilder().setName("play").setDescription("فتح لوحة Mjrm Global Arena"),
    new SlashCommandBuilder().setName("trivia").setDescription("بدء سلسلة أسئلة ثقافية متتالية"),
    new SlashCommandBuilder().setName("guess").setDescription("بدء لعبة تخمين جماعية"),
    new SlashCommandBuilder().setName("mafia").setDescription("فتح غرفة مافيا (أدوار داخل القناة)"),
    new SlashCommandBuilder().setName("top").setDescription("عرض متصدري Mjrm Server"),
  ].map((c) => c.toJSON());

  const rest = new REST({ version: "10" }).setToken(token);
  if (guildId) {
    await rest.put(Routes.applicationGuildCommands(clientId, guildId), { body: commands });
    console.log(`Slash commands registered to guild ${guildId}`);
  } else {
    await rest.put(Routes.applicationCommands(clientId), { body: commands });
    console.log("Slash commands registered globally");
  }
}

client.once("ready", async () => {
  await registerCommands();
  console.log(`Mjrm Global Arena Online: ${client.user?.tag}`);
});

client.on("messageCreate", async (msg) => {
  if (msg.author.bot) return;
  const session = guessSessions.get(msg.channelId);
  if (!session) return;

  session.attempts += 1;
  const content = msg.content.trim().toLowerCase();

  if (session.mode === "NUMBER") {
    const num = Number(content);
    if (!Number.isInteger(num)) return;
    const secret = Number(session.secret);
    if (num === secret) {
      guessSessions.delete(msg.channelId);
      addCoins(msg.author.id, 200);
      addWin(msg.author.id);
      await msg.reply(`🎯 <@${msg.author.id}> خمّن الرقم **${secret}** في ${session.attempts} محاولة (+200 ${THEME.currency})`);
    } else if (num < secret) {
      await msg.reply("⬆️ أكبر!");
    } else {
      await msg.reply("⬇️ أصغر!");
    }
  } else if (content === session.secret.toLowerCase()) {
    guessSessions.delete(msg.channelId);
    addCoins(msg.author.id, 250);
    addWin(msg.author.id);
    await msg.reply(`✨ <@${msg.author.id}> حلّ الكلمة **${session.secret}** (+250 ${THEME.currency})`);
  }
});

client.on("interactionCreate", async (interaction: Interaction) => {
  if (interaction.isChatInputCommand()) {
    if (interaction.commandName === "play") {
      await interaction.reply({ embeds: [buildArenaEmbed(interaction.user)], components: [buildArenaButtons()] });
      return;
    }

    if (interaction.commandName === "trivia") {
      const session: TriviaSession = {
        channelId: interaction.channelId,
        hostId: interaction.user.id,
        queue: shuffle(TRIVIA_BANK),
        index: 0,
        scores: new Map(),
        answeredThisRound: new Set(),
        active: true,
      };
      triviaSessions.set(interaction.channelId, session);
      await interaction.reply({ embeds: [buildTriviaEmbed(session)], components: [buildTriviaButtons(session)] });
      return;
    }

    if (interaction.commandName === "guess") {
      const isNum = Math.random() < 0.5;
      if (isNum) {
        const secret = String(Math.floor(Math.random() * 100) + 1);
        guessSessions.set(interaction.channelId, { channelId: interaction.channelId, mode: "NUMBER", secret, hint: "1 - 100", attempts: 0 });
        await interaction.reply({
          embeds: [new EmbedBuilder().setColor(THEME.colors.gold).setTitle("🔢 تخمين رقم جماعي").setDescription("اكتب رقمًا بين **1 و 100** في الشات!").setImage(THEME.bannerUrl)],
        });
      } else {
        const p = WORD_PUZZLES[Math.floor(Math.random() * WORD_PUZZLES.length)];
        guessSessions.set(interaction.channelId, { channelId: interaction.channelId, mode: "WORD", secret: p.word, hint: p.hint, attempts: 0 });
        await interaction.reply({
          embeds: [new EmbedBuilder().setColor(THEME.colors.gold).setTitle("🧩 تخمين كلمة جماعي").setDescription(`التلميح: **${p.hint}**\nاكتب الكلمة في الشات!`).setImage(THEME.bannerUrl)],
        });
      }
      return;
    }

    if (interaction.commandName === "mafia") {
      if (mafiaGames.has(interaction.channelId)) {
        await interaction.reply({ content: "توجد جولة مافيا نشطة في هذه القناة.", flags: MessageFlags.Ephemeral });
        return;
      }
      const g: MafiaGame = {
        channelId: interaction.channelId,
        hostId: interaction.user.id,
        phase: "LOBBY",
        dayCount: 0,
        players: new Map([[interaction.user.id, { user: interaction.user, role: "CITIZEN", alive: true }]]),
        actedNight: new Set(),
        votes: new Map(),
      };
      mafiaGames.set(interaction.channelId, g);
      await interaction.reply({ embeds: [mafiaLobbyEmbed(g)], components: [mafiaLobbyButtons()] });
      return;
    }

    if (interaction.commandName === "top") {
      const top = [...coins.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10);
      await interaction.reply({
        embeds: [
          new EmbedBuilder()
            .setColor(THEME.colors.gold)
            .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
            .setTitle("🏆 متصدرو Mjrm Server")
            .setDescription(
              top.length
                ? top.map(([id, c], i) => `**${i + 1}.** <@${id}> — **${c}** ${THEME.currency} · ${wins.get(id) ?? 0} فوز`).join("\n")
                : "لا توجد بيانات بعد."
            )
            .setThumbnail(THEME.logoUrl)
            .setFooter({ text: THEME.footer }),
        ],
      });
    }
  }

  if (interaction.isButton()) {
    if (interaction.customId === "hub_trivia") {
      const session: TriviaSession = {
        channelId: interaction.channelId,
        hostId: interaction.user.id,
        queue: shuffle(TRIVIA_BANK),
        index: 0,
        scores: new Map(),
        answeredThisRound: new Set(),
        active: true,
      };
      triviaSessions.set(interaction.channelId, session);
      await interaction.reply({ embeds: [buildTriviaEmbed(session)], components: [buildTriviaButtons(session)] });
      return;
    }

    if (interaction.customId === "hub_guess_num") {
      const secret = String(Math.floor(Math.random() * 100) + 1);
      guessSessions.set(interaction.channelId, { channelId: interaction.channelId, mode: "NUMBER", secret, hint: "1 - 100", attempts: 0 });
      await interaction.reply("🔢 ابدأ التخمين: رقم بين **1 و 100** في الشات!");
      return;
    }

    if (interaction.customId === "hub_guess_word") {
      const p = WORD_PUZZLES[Math.floor(Math.random() * WORD_PUZZLES.length)];
      guessSessions.set(interaction.channelId, { channelId: interaction.channelId, mode: "WORD", secret: p.word, hint: p.hint, attempts: 0 });
      await interaction.reply(`🧩 التلميح: **${p.hint}** — اكتب الكلمة في الشات!`);
      return;
    }

    if (interaction.customId === "hub_mafia") {
      if (mafiaGames.has(interaction.channelId)) {
        await interaction.reply({ content: "جولة مافيا شغالة بالفعل.", flags: MessageFlags.Ephemeral });
        return;
      }
      const g: MafiaGame = {
        channelId: interaction.channelId,
        hostId: interaction.user.id,
        phase: "LOBBY",
        dayCount: 0,
        players: new Map([[interaction.user.id, { user: interaction.user, role: "CITIZEN", alive: true }]]),
        actedNight: new Set(),
        votes: new Map(),
      };
      mafiaGames.set(interaction.channelId, g);
      await interaction.reply({ embeds: [mafiaLobbyEmbed(g)], components: [mafiaLobbyButtons()] });
      return;
    }

    if (interaction.customId.startsWith("tr_ans_")) {
      const session = triviaSessions.get(interaction.channelId);
      if (!session || !session.active) return;

      const picked = Number(interaction.customId.replace("tr_ans_", ""));
      const item = session.queue[session.index];

      if (session.answeredThisRound.has(interaction.user.id)) {
        await interaction.reply({ content: "أجبت على هذا السؤال بالفعل.", flags: MessageFlags.Ephemeral });
        return;
      }
      session.answeredThisRound.add(interaction.user.id);

      if (picked === item.answerIndex) {
        if (!session.roundWinnerId) {
          session.roundWinnerId = interaction.user.id;
          session.scores.set(interaction.user.id, (session.scores.get(interaction.user.id) ?? 0) + 1);
          await interaction.reply(`✅ إجابة صحيحة من <@${interaction.user.id}>! السؤال التالي...`);
          session.index += 1;
          const ch = interaction.channel as TextChannel;
          setTimeout(() => sendNextTrivia(ch, session), 1600);
        }
      } else {
        await interaction.reply({ content: "❌ إجابة خاطئة، حاول في السؤال التالي.", flags: MessageFlags.Ephemeral });
      }
      return;
    }

    const g = mafiaGames.get(interaction.channelId);
    if (!g) return;

    if (interaction.customId === "mf_join") {
      g.players.set(interaction.user.id, { user: interaction.user, role: "CITIZEN", alive: true });
      await interaction.update({ embeds: [mafiaLobbyEmbed(g)], components: [mafiaLobbyButtons()] });
    } else if (interaction.customId === "mf_start") {
      if (interaction.user.id !== g.hostId || g.players.size < 4) {
        await interaction.reply({ content: "يلزم المضيف و4 لاعبين على الأقل.", flags: MessageFlags.Ephemeral });
        return;
      }
      const list = shuffle([...g.players.values()]);
      const mafiaCount = Math.max(1, Math.floor(list.length / 3));
      list.forEach((p, i) => {
        p.role = i < mafiaCount ? "MAFIA" : i === mafiaCount ? "DOCTOR" : i === mafiaCount + 1 && list.length >= 5 ? "DETECTIVE" : "CITIZEN";
      });
      g.phase = "NIGHT";
      g.actedNight.clear();
      await interaction.update({
        embeds: [new EmbedBuilder().setColor(THEME.colors.obsidian).setTitle("🌙 الليلة الأولى").setDescription("اضغط **دوري وإجراء الليل** داخل القناة (مخفي لك وحدك).").setImage(THEME.bannerUrl)],
        components: [mafiaNightButtons()],
      });
    } else if (interaction.customId === "mf_role") {
      const p = g.players.get(interaction.user.id);
      if (!p || !p.alive || g.phase !== "NIGHT") {
        await interaction.reply({ content: "لست حيًا في الليلة الحالية.", flags: MessageFlags.Ephemeral });
        return;
      }
      if (p.role === "CITIZEN") {
        await interaction.reply({ content: "🏙️ دورك مواطن — لا يوجد إجراء ليلي.", flags: MessageFlags.Ephemeral });
        return;
      }
      const targets = [...g.players.values()].filter((x) => x.alive && (p.role === "DOCTOR" || x.user.id !== interaction.user.id));
      const menu = new ActionRowBuilder<StringSelectMenuBuilder>().addComponents(
        new StringSelectMenuBuilder()
          .setCustomId(p.role === "MAFIA" ? "mf_kill" : p.role === "DOCTOR" ? "mf_heal" : "mf_inspect")
          .setPlaceholder("اختر هدفك...")
          .addOptions(targets.map((t) => ({ label: t.user.username.slice(0, 90), value: t.user.id })))
      );
      await interaction.reply({ content: `دورك: **${roleLabel(p.role)}**`, components: [menu], flags: MessageFlags.Ephemeral });
    } else if (interaction.customId === "mf_resolve") {
      if (interaction.user.id !== g.hostId) {
        await interaction.reply({ content: "للمضيف فقط.", flags: MessageFlags.Ephemeral });
        return;
      }
      let msgText = "لم يصب أحد هذه الليلة.";
      if (g.nightKill && g.nightKill !== g.nightHeal) {
        const v = g.players.get(g.nightKill);
        if (v) { v.alive = false; msgText = `خرج <@${v.user.id}> (${roleLabel(v.role)}).`; }
      } else if (g.nightKill) {
        msgText = "🩺 أنقذ الطبيب الضحية!";
      }
      g.nightKill = undefined;
      g.nightHeal = undefined;
      g.votes.clear();
      g.phase = "DAY";
      g.dayCount += 1;
      await interaction.update({
        embeds: [new EmbedBuilder().setColor(THEME.colors.gold).setTitle(`☀️ الصباح ${g.dayCount}`).setDescription(msgText).setImage(THEME.bannerUrl)],
        components: mafiaDayComponents(g),
      });
    } else if (interaction.customId === "mf_end_day") {
      if (interaction.user.id !== g.hostId) {
        await interaction.reply({ content: "للمضيف فقط.", flags: MessageFlags.Ephemeral });
        return;
      }
      const tally = new Map<string, number>();
      for (const targetId of g.votes.values()) tally.set(targetId, (tally.get(targetId) ?? 0) + 1);
      const top = [...tally.entries()].sort((a, b) => b[1] - a[1])[0];
      let outcome = "لم يتم استبعاد أحد اليوم.";
      if (top) {
        const acc = g.players.get(top[0]);
        if (acc) { acc.alive = false; outcome = `تم استبعاد <@${acc.user.id}> (${roleLabel(acc.role)}).`; }
      }
      const alive = [...g.players.values()].filter((p) => p.alive);
      const mafiaAlive = alive.filter((p) => p.role === "MAFIA").length;
      if (mafiaAlive === 0 || mafiaAlive >= alive.length - mafiaAlive) {
        const winner = mafiaAlive === 0 ? "TOWN" : "MAFIA";
        mafiaGames.delete(interaction.channelId);
        for (const p of g.players.values()) {
          if ((winner === "MAFIA" && p.role === "MAFIA") || (winner === "TOWN" && p.role !== "MAFIA")) {
            addCoins(p.user.id, 300);
            addWin(p.user.id);
          }
        }
        await interaction.update({
          embeds: [new EmbedBuilder().setColor(winner === "MAFIA" ? THEME.colors.crimson : THEME.colors.royal).setTitle(winner === "MAFIA" ? "🕶️ انتصار المافيا!" : "🏙️ انتصار المدينة!").setDescription(`${outcome}\n+300 ${THEME.currency} للفائزين.`).setImage(THEME.bannerUrl)],
          components: [],
        });
        return;
      }
      g.phase = "NIGHT";
      g.actedNight.clear();
      await interaction.update({
        embeds: [new EmbedBuilder().setColor(THEME.colors.obsidian).setTitle("🌙 حلول الليل").setDescription(`${outcome}\nاضغط **دوري وإجراء الليل**.`).setImage(THEME.bannerUrl)],
        components: [mafiaNightButtons()],
      });
    }
  }

  if (interaction.isStringSelectMenu()) {
    const g = mafiaGames.get(interaction.channelId);
    if (!g) return;

    if (interaction.customId === "mf_vote") {
      const voter = g.players.get(interaction.user.id);
      if (!voter?.alive || g.phase !== "DAY") {
        await interaction.reply({ content: "لا يمكنك التصويت الآن.", flags: MessageFlags.Ephemeral });
        return;
      }
      g.votes.set(interaction.user.id, interaction.values[0]);
      await interaction.reply({ content: `🗳️ تم تسجيل صوتك ضد <@${interaction.values[0]}>.`, flags: MessageFlags.Ephemeral });
      return;
    }

    if (g.actedNight.has(interaction.user.id)) return;
    g.actedNight.add(interaction.user.id);

    if (interaction.customId === "mf_kill") {
      g.nightKill = interaction.values[0];
      await interaction.reply({ content: `🕶️ تم تسجيل الهدف: <@${interaction.values[0]}>`, flags: MessageFlags.Ephemeral });
    } else if (interaction.customId === "mf_heal") {
      g.nightHeal = interaction.values[0];
      await interaction.reply({ content: `🩺 تم تسجيل الحماية: <@${interaction.values[0]}>`, flags: MessageFlags.Ephemeral });
    } else if (interaction.customId === "mf_inspect") {
      const t = g.players.get(interaction.values[0]);
      await interaction.reply({ content: t ? `🕵️ ${t.user.username}: ${roleLabel(t.role)}` : "غير متاح", flags: MessageFlags.Ephemeral });
    }
  }
});

client.login(process.env.DISCORD_TOKEN);