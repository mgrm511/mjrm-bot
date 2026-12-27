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
  ButtonInteraction,
  StringSelectMenuInteraction,
} from "discord.js";
import fs from "node:fs";
import path from "node:path";
import "dotenv/config";
import { THEME } from "./theme";

// ================= حفظ دائم على القرص =================
interface PlayerStats {
  coins: number;
  wins: number;
  games: number;
  lastDaily: number;
}
interface PersistentState {
  players: Record<string, PlayerStats>;
}

const DATA_DIR = path.resolve(process.cwd(), "data");
const STATE_FILE = path.join(DATA_DIR, "state.json");

function loadState(): PersistentState {
  try {
    if (!fs.existsSync(STATE_FILE)) {
      return { players: {} };
    }
    const raw = fs.readFileSync(STATE_FILE, "utf8");
    const parsed = JSON.parse(raw) as PersistentState;
    return { players: parsed.players ?? {} };
  } catch {
    return { players: {} };
  }
}

let state = loadState();
let saveTimer: NodeJS.Timeout | null = null;

function scheduleSave() {
  if (saveTimer) return;
  saveTimer = setTimeout(() => {
    saveTimer = null;
    try {
      fs.mkdirSync(DATA_DIR, { recursive: true });
      fs.writeFileSync(STATE_FILE, JSON.stringify(state, null, 2), "utf8");
    } catch (err) {
      console.error("Failed to save state:", err);
    }
  }, 500);
}

function getStats(userId: string): PlayerStats {
  if (!state.players[userId]) {
    state.players[userId] = { coins: 500, wins: 0, games: 0, lastDaily: 0 };
    scheduleSave();
  }
  return state.players[userId];
}

function rewardPlayer(userId: string, coinsDelta: number, winDelta = 0, gameDelta = 0) {
  const s = getStats(userId);
  s.coins = Math.max(0, s.coins + coinsDelta);
  s.wins += winDelta;
  s.games += gameDelta;
  scheduleSave();
}

function shuffle<T>(arr: T[]): T[] {
  const copy = [...arr];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

// ================= بنك الأسئلة =================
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

// ================= جلسات الأسئلة التلقائية =================
interface TriviaSession {
  channelId: string;
  queue: TriviaItem[];
  index: number;
  scores: Map<string, number>;
  participants: Set<string>;
  answeredThisRound: Set<string>;
  roundWinnerId?: string;
  active: boolean;
  timer?: NodeJS.Timeout;
}
const triviaSessions = new Map<string, TriviaSession>();

function buildTriviaEmbed(session: TriviaSession) {
  const item = session.queue[session.index];
  return new EmbedBuilder()
    .setColor(THEME.colors.neon)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle(`🧠 سلسلة الأسئلة • ${session.index + 1}/${session.queue.length}`)
    .setDescription(
      [
        `> **التصنيف:** \`${item.category}\` · **مهلة السؤال:** \`25 ثانية\``,
        "",
        `### ${item.q}`,
        "",
        `أول إجابة صحيحة تكسب **+60** ${THEME.currency}`,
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

function clearTriviaTimer(session: TriviaSession) {
  if (session.timer) {
    clearTimeout(session.timer);
    session.timer = undefined;
  }
}

async function finishTrivia(channel: TextChannel, session: TriviaSession) {
  clearTriviaTimer(session);
  session.active = false;
  triviaSessions.delete(session.channelId);

  const ranking = [...session.scores.entries()].sort((a, b) => b[1] - a[1]);
  for (const uid of session.participants) {
    rewardPlayer(uid, 0, 0, 1);
  }
  ranking.forEach(([uid, pts], i) => {
    rewardPlayer(uid, i === 0 ? 400 : pts * 30, i === 0 ? 1 : 0, 0);
  });

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.gold)
          .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
          .setTitle("🏆 نتائج السلسلة الثقافية")
          .setDescription(
            ranking.length
              ? ranking
                  .map(([id, pts], i) => `${i === 0 ? "👑" : `**${i + 1}.**`} <@${id}> — **${pts}** نقاط`)
                  .join("\n")
              : "انتهت السلسلة دون تسجيل نقاط."
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: THEME.footer }),
      ],
    })
    .catch(() => null);
}

async function sendTriviaRound(channel: TextChannel, session: TriviaSession) {
  clearTriviaTimer(session);
  if (!session.active) return;
  if (session.index >= session.queue.length) {
    await finishTrivia(channel, session);
    return;
  }

  session.answeredThisRound.clear();
  session.roundWinnerId = undefined;

  await channel
    .send({
      embeds: [buildTriviaEmbed(session)],
      components: [buildTriviaButtons(session)],
    })
    .catch(() => null);

  session.timer = setTimeout(async () => {
    if (!session.active) return;
    const current = session.queue[session.index];
    if (!session.roundWinnerId && current) {
      await channel
        .send(`⏱️ انتهى الوقت! الإجابة الصحيحة كانت: **${current.options[current.answerIndex]}**`)
        .catch(() => null);
    }
    session.index += 1;
    await sendTriviaRound(channel, session);
  }, 25_000);
}

async function startTriviaInChannel(channel: TextChannel) {
  const existing = triviaSessions.get(channel.id);
  if (existing) clearTriviaTimer(existing);

  const session: TriviaSession = {
    channelId: channel.id,
    queue: shuffle(TRIVIA_BANK),
    index: 0,
    scores: new Map(),
    participants: new Set(),
    answeredThisRound: new Set(),
    active: true,
  };
  triviaSessions.set(channel.id, session);
  await sendTriviaRound(channel, session);
}

// ================= جلسات التخمين التلقائية =================
interface GuessSession {
  channelId: string;
  mode: "NUMBER" | "WORD";
  secret: string;
  hint: string;
  attempts: number;
  timer: NodeJS.Timeout;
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

async function startGuessInChannel(channel: TextChannel, forcedMode?: "NUMBER" | "WORD") {
  const prev = guessSessions.get(channel.id);
  if (prev) clearTimeout(prev.timer);

  const mode: "NUMBER" | "WORD" = forcedMode ?? (Math.random() < 0.5 ? "NUMBER" : "WORD");
  const secret = mode === "NUMBER" ? String(Math.floor(Math.random() * 100) + 1) : "";
  const puzzle = WORD_PUZZLES[Math.floor(Math.random() * WORD_PUZZLES.length)];

  const timer = setTimeout(async () => {
    const active = guessSessions.get(channel.id);
    if (!active) return;
    guessSessions.delete(channel.id);
    await channel
      .send(`⌛ انتهى وقت التخمين! الحل كان: **${active.secret}**`)
      .catch(() => null);
  }, 90_000);

  const session: GuessSession = {
    channelId: channel.id,
    mode,
    secret: mode === "NUMBER" ? secret : puzzle.word,
    hint: mode === "NUMBER" ? "1 - 100" : puzzle.hint,
    attempts: 0,
    timer,
  };
  guessSessions.set(channel.id, session);

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.gold)
          .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
          .setTitle(mode === "NUMBER" ? "🔢 تخمين رقم جماعي" : "🧩 تخمين كلمة جماعي")
          .setDescription(
            mode === "NUMBER"
              ? "اكتب رقمًا بين **1 و 100** في الشات خلال **90 ثانية**!"
              : `التلميح: **${puzzle.hint}** — اكتب الكلمة في الشات خلال **90 ثانية**!`
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: THEME.footer }),
      ],
    })
    .catch(() => null);
}

// ================= مافيا تلقائية (Ephemeral داخل القناة) =================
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
  timer?: NodeJS.Timeout;
}
const mafiaGames = new Map<string, MafiaGame>();

function clearMafiaTimer(g: MafiaGame) {
  if (g.timer) {
    clearTimeout(g.timer);
    g.timer = undefined;
  }
}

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
        "الأدوار وإجراءات الليل تظهر **داخل القناة لك وحدك** (بدون رسائل خاصة).",
        "يبدأ الليل تلقائيًا أو عبر المضيف، وتُحسم المراحل بمؤقّت تلقائي.",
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
    new ButtonBuilder().setCustomId("mf_start").setLabel("بدء اللعبة").setStyle(ButtonStyle.Danger)
  );
}

function mafiaNightButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("mf_role").setLabel("🎭 دوري وإجراء الليل").setStyle(ButtonStyle.Primary),
    new ButtonBuilder().setCustomId("mf_resolve").setLabel("☀️ إنهاء الليل الآن").setStyle(ButtonStyle.Secondary)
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
    new ButtonBuilder().setCustomId("mf_end_day").setLabel("🌙 إغلاق التصويت الآن").setStyle(ButtonStyle.Danger)
  );
  return [menu, endBtn];
}

async function resolveNight(channel: TextChannel, g: MafiaGame) {
  clearMafiaTimer(g);
  if (!mafiaGames.has(channel.id)) return;

  let msgText = "لم يصب أحد هذه الليلة.";
  if (g.nightKill && g.nightKill !== g.nightHeal) {
    const v = g.players.get(g.nightKill);
    if (v) {
      v.alive = false;
      msgText = `خرج <@${v.user.id}> (${roleLabel(v.role)}).`;
    }
  } else if (g.nightKill) {
    msgText = "🩺 أنقذ الطبيب الضحية!";
  }

  g.nightKill = undefined;
  g.nightHeal = undefined;
  g.votes.clear();
  g.phase = "DAY";
  g.dayCount += 1;

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.gold)
          .setTitle(`☀️ الصباح ${g.dayCount}`)
          .setDescription(`${msgText}\nمهلة التصويت: **60 ثانية**.`)
          .setImage(THEME.bannerUrl),
      ],
      components: mafiaDayComponents(g),
    })
    .catch(() => null);

  g.timer = setTimeout(() => {
    void resolveDay(channel, g);
  }, 60_000);
}

async function resolveDay(channel: TextChannel, g: MafiaGame) {
  clearMafiaTimer(g);
  if (!mafiaGames.has(channel.id)) return;

  const tally = new Map<string, number>();
  for (const targetId of g.votes.values()) {
    tally.set(targetId, (tally.get(targetId) ?? 0) + 1);
  }
  const top = [...tally.entries()].sort((a, b) => b[1] - a[1])[0];
  let outcome = "لم يتم استبعاد أحد اليوم.";
  if (top) {
    const acc = g.players.get(top[0]);
    if (acc) {
      acc.alive = false;
      outcome = `تم استبعاد <@${acc.user.id}> (${roleLabel(acc.role)}).`;
    }
  }

  const alive = [...g.players.values()].filter((p) => p.alive);
  const mafiaAlive = alive.filter((p) => p.role === "MAFIA").length;

  if (mafiaAlive === 0 || mafiaAlive >= alive.length - mafiaAlive) {
    const winner = mafiaAlive === 0 ? "TOWN" : "MAFIA";
    mafiaGames.delete(channel.id);

    for (const p of g.players.values()) {
      const won = (winner === "MAFIA" && p.role === "MAFIA") || (winner === "TOWN" && p.role !== "MAFIA");
      rewardPlayer(p.user.id, won ? 350 : 50, won ? 1 : 0, 1);
    }

    await channel
      .send({
        embeds: [
          new EmbedBuilder()
            .setColor(winner === "MAFIA" ? THEME.colors.crimson : THEME.colors.royal)
            .setTitle(winner === "MAFIA" ? "🕶️ انتصار المافيا!" : "🏙️ انتصار المدينة!")
            .setDescription(`${outcome}\nتم توزيع الجوائز وحفظ الإحصائيات.`)
            .setImage(THEME.bannerUrl),
        ],
      })
      .catch(() => null);
    return;
  }

  g.phase = "NIGHT";
  g.actedNight.clear();

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.obsidian)
          .setTitle("🌙 حلول الليل")
          .setDescription(`${outcome}\nاضغط **دوري وإجراء الليل** (يُحسم تلقائيًا خلال **45 ثانية**).`)
          .setImage(THEME.bannerUrl),
      ],
      components: [mafiaNightButtons()],
    })
    .catch(() => null);

  g.timer = setTimeout(() => {
    void resolveNight(channel, g);
  }, 45_000);
}

// ================= واجهة العميل =================
const client = new Client({
  intents: [
    GatewayIntentBits.Guilds,
    GatewayIntentBits.GuildMessages,
    GatewayIntentBits.MessageContent,
  ],
});

function buildArenaEmbed(user: User) {
  const s = getStats(user.id);
  return new EmbedBuilder()
    .setColor(THEME.colors.neon)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle(THEME.arenaTitle)
    .setDescription(
      [
        `مرحبًا <@${user.id}> · رصيدك: **${s.coins}** ${THEME.currency} · انتصاراتك: **${s.wins}**`,
        "",
        "• **أسئلة تلقائية:** 20 سؤالًا متتاليًا بمهلة تلقائية",
        "• **تخمين جماعي:** أرقام أو كلمات في الشات بمهلة 90 ثانية",
        "• **مافيا تلقائية:** أدوار داخل القناة + مؤقّتات ليل/نهار",
      ].join("\n")
    )
    .setImage(THEME.bannerUrl)
    .setThumbnail(THEME.logoUrl)
    .setFooter({ text: THEME.footer })
    .setTimestamp();
}

function buildArenaButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("hub_trivia").setLabel("🧠 أسئلة").setStyle(ButtonStyle.Primary),
    new ButtonBuilder().setCustomId("hub_guess_num").setLabel("🔢 رقم").setStyle(ButtonStyle.Success),
    new ButtonBuilder().setCustomId("hub_guess_word").setLabel("🧩 كلمة").setStyle(ButtonStyle.Secondary),
    new ButtonBuilder().setCustomId("hub_mafia").setLabel("🎭 مافيا").setStyle(ButtonStyle.Danger),
    new ButtonBuilder().setCustomId("hub_daily").setLabel("🎁 مكافأة").setStyle(ButtonStyle.Success)
  );
}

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
    new SlashCommandBuilder().setName("trivia").setDescription("بدء سلسلة أسئلة ثقافية تلقائية"),
    new SlashCommandBuilder().setName("guess").setDescription("بدء لعبة تخمين جماعية تلقائية"),
    new SlashCommandBuilder().setName("mafia").setDescription("فتح غرفة مافيا تلقائية (داخل القناة)"),
    new SlashCommandBuilder().setName("daily").setDescription("استلام المكافأة اليومية"),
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

client.once("clientReady", async () => {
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
      clearTimeout(session.timer);
      guessSessions.delete(msg.channelId);
      rewardPlayer(msg.author.id, 220, 1, 1);
      await msg.reply(`🎯 <@${msg.author.id}> خمّن الرقم **${secret}** في ${session.attempts} محاولة (+220 ${THEME.currency})`);
    } else if (num < secret) {
      await msg.reply("⬆️ أكبر!");
    } else {
      await msg.reply("⬇️ أصغر!");
    }
  } else if (content === session.secret.toLowerCase()) {
    clearTimeout(session.timer);
    guessSessions.delete(msg.channelId);
    rewardPlayer(msg.author.id, 260, 1, 1);
    await msg.reply(`✨ <@${msg.author.id}> حلّ الكلمة **${session.secret}** (+260 ${THEME.currency})`);
  }
});

async function handleDaily(userId: string) {
  const s = getStats(userId);
  const now = Date.now();
  const dayMs = 24 * 60 * 60 * 1000;
  if (now - s.lastDaily < dayMs) {
    const remMin = Math.ceil((dayMs - (now - s.lastDaily)) / 60_000);
    return `⏳ المكافأة اليومية متاحة بعد **${remMin}** دقيقة.`;
  }
  s.lastDaily = now;
  rewardPlayer(userId, 250, 0, 0);
  return `🎁 تم إضافة **+250** ${THEME.currency} إلى رصيدك!`;
}

client.on("interactionCreate", async (interaction: Interaction) => {
  try {
    if (interaction.isChatInputCommand()) {
      const ch = interaction.channel as TextChannel;
      if (interaction.commandName === "play") {
        await interaction.reply({ embeds: [buildArenaEmbed(interaction.user)], components: [buildArenaButtons()] });
        return;
      }
      if (interaction.commandName === "daily") {
        await interaction.reply({ content: await handleDaily(interaction.user.id), flags: MessageFlags.Ephemeral });
        return;
      }
      if (interaction.commandName === "top") {
        const top = Object.entries(state.players)
          .sort((a, b) => b[1].coins - a[1].coins)
          .slice(0, 10);
        await interaction.reply({
          embeds: [
            new EmbedBuilder()
              .setColor(THEME.colors.gold)
              .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
              .setTitle("🏆 متصدرو Mjrm Server")
              .setDescription(
                top.length
                  ? top.map(([id, s], i) => `**${i + 1}.** <@${id}> — **${s.coins}** ${THEME.currency} · ${s.wins} فوز`).join("\n")
                  : "لا توجد بيانات بعد."
              )
              .setThumbnail(THEME.logoUrl)
              .setFooter({ text: THEME.footer }),
          ],
        });
        return;
      }
      if (interaction.commandName === "trivia") {
        await interaction.deferReply();
        await startTriviaInChannel(ch);
        await interaction.deleteReply().catch(() => null);
        return;
      }
      if (interaction.commandName === "guess") {
        await interaction.deferReply();
        await startGuessInChannel(ch);
        await interaction.deleteReply().catch(() => null);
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
      }
      return;
    }

    if (interaction.isButton()) {
      await handleButton(interaction);
      return;
    }

    if (interaction.isStringSelectMenu()) {
      await handleSelect(interaction);
    }
  } catch (err) {
    console.error("Interaction error:", err);
  }
});

async function handleButton(interaction: ButtonInteraction) {
  const ch = interaction.channel as TextChannel;

  if (interaction.customId === "hub_daily") {
    await interaction.reply({ content: await handleDaily(interaction.user.id), flags: MessageFlags.Ephemeral });
    return;
  }
  if (interaction.customId === "hub_trivia") {
    await interaction.deferReply();
    await startTriviaInChannel(ch);
    await interaction.deleteReply().catch(() => null);
    return;
  }
  if (interaction.customId === "hub_guess_num") {
    await interaction.deferReply();
    await startGuessInChannel(ch, "NUMBER");
    await interaction.deleteReply().catch(() => null);
    return;
  }
  if (interaction.customId === "hub_guess_word") {
    await interaction.deferReply();
    await startGuessInChannel(ch, "WORD");
    await interaction.deleteReply().catch(() => null);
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
    if (!item) return;

    session.participants.add(interaction.user.id);
    if (session.answeredThisRound.has(interaction.user.id)) {
      await interaction.reply({ content: "أجبت على هذا السؤال بالفعل.", flags: MessageFlags.Ephemeral });
      return;
    }
    session.answeredThisRound.add(interaction.user.id);

    if (picked === item.answerIndex) {
      if (!session.roundWinnerId) {
        clearTriviaTimer(session);
        session.roundWinnerId = interaction.user.id;
        session.scores.set(interaction.user.id, (session.scores.get(interaction.user.id) ?? 0) + 1);
        await interaction.reply(`✅ إجابة صحيحة من <@${interaction.user.id}>! السؤال التالي...`);
        session.index += 1;
        session.timer = setTimeout(() => {
          void sendTriviaRound(ch, session);
        }, 1500);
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
      p.role =
        i < mafiaCount
          ? "MAFIA"
          : i === mafiaCount
          ? "DOCTOR"
          : i === mafiaCount + 1 && list.length >= 5
          ? "DETECTIVE"
          : "CITIZEN";
    });
    g.phase = "NIGHT";
    g.actedNight.clear();
    await interaction.update({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.obsidian)
          .setTitle("🌙 الليلة الأولى")
          .setDescription("اضغط **دوري وإجراء الليل** داخل القناة (تُحسم تلقائيًا خلال **45 ثانية**).")
          .setImage(THEME.bannerUrl),
      ],
      components: [mafiaNightButtons()],
    });
    clearMafiaTimer(g);
    g.timer = setTimeout(() => {
      void resolveNight(ch, g);
    }, 45_000);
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
    const targets = [...g.players.values()].filter(
      (x) => x.alive && (p.role === "DOCTOR" || x.user.id !== interaction.user.id)
    );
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
    await interaction.deferUpdate();
    await resolveNight(ch, g);
  } else if (interaction.customId === "mf_end_day") {
    if (interaction.user.id !== g.hostId) {
      await interaction.reply({ content: "للمضيف فقط.", flags: MessageFlags.Ephemeral });
      return;
    }
    await interaction.deferUpdate();
    await resolveDay(ch, g);
  }
}

async function handleSelect(interaction: StringSelectMenuInteraction) {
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

  if (g.actedNight.has(interaction.user.id)) {
    await interaction.reply({ content: "سجّلت إجراءك لهذه الليلة بالفعل.", flags: MessageFlags.Ephemeral });
    return;
  }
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

client.login(process.env.DISCORD_TOKEN);