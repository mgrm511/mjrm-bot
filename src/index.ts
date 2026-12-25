import {
  Client,
  GatewayIntentBits,
  EmbedBuilder,
  ActionRowBuilder,
  ButtonBuilder,
  ButtonStyle,
  StringSelectMenuBuilder,
  ModalBuilder,
  TextInputBuilder,
  TextInputStyle,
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
  intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMessages, GatewayIntentBits.MessageContent],
});

// ================= الاقتصاد والترتيب =================
const coins = new Map<string, number>();
const getCoins = (id: string) => coins.get(id) ?? 500;
const addCoins = (id: string, delta: number) => coins.set(id, Math.max(0, getCoins(id) + delta));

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

function shuffle<T>(arr: T[]): T[] {
  return [...arr].sort(() => Math.random() - 0.5);
}

function buildTriviaEmbed(session: TriviaSession) {
  const item = session.queue[session.index];
  return new EmbedBuilder()
    .setColor(THEME.accentColor)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle(`🧠 تحدي الأسئلة المتتالية (${session.index + 1}/${session.queue.length})`)
    .setDescription(`**التصنيف:** ${item.category}\n\n### ${item.q}\n\nأسرع إجابة صحيحة تكسب **+50** ${THEME.currency}`)
    .setImage(THEME.bannerUrl)
    .setFooter({ text: THEME.footer });
}

function buildTriviaButtons(session: TriviaSession) {
  const item = session.queue[session.index];
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    item.options.map((opt, idx) =>
      new ButtonBuilder()
        .setCustomId(`tr_ans_${idx}`)
        .setLabel(`${["A", "B", "C", "D"][idx]}: ${opt}`.slice(0, 80))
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
    ranking.forEach(([uid, pts], i) => addCoins(uid, i === 0 ? 300 : pts * 2));

    await channel.send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.goldColor)
          .setTitle("🏆 انتهت سلسلة الأسئلة الثقافية!")
          .setDescription(
            ranking.length
              ? ranking.map(([id, pts], i) => `**${i + 1}.** <@${id}> — **${pts}** نقاط`).join("\n")
              : "لم يجب أحد."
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
  const list = [...g.players.values()].map((p, i) => `${i + 1}. <@${p.user.id}>`);
  return new EmbedBuilder()
    .setColor(THEME.accentColor)
    .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
    .setTitle("🎭 Mjrm Mafia — غرفة الانتظار")
    .setDescription(
      `المضيف: <@${g.hostId}> | العدد: **${g.players.size}** (الحد الأدنى 4)\nالأدوار تظهر **داخل القناة لك وحدك**.\n\n${list.join("\n")}`
    )
    .setImage(THEME.bannerUrl)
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

// ================= تسجيل الأوامر =================
async function registerCommands() {
  const token = process.env.DISCORD_TOKEN;
  const clientId = process.env.CLIENT_ID;
  if (!token || !clientId) return;

  const commands = [
    new SlashCommandBuilder().setName("play").setDescription("اللوحة العالمية لـ Mjrm Server"),
    new SlashCommandBuilder().setName("trivia").setDescription("بدء سلسلة أسئلة ثقافية متتالية"),
    new SlashCommandBuilder().setName("guess").setDescription("بدء لعبة تخمين جماعية (رقم أو كلمة)"),
    new SlashCommandBuilder().setName("mafia").setDescription("فتح غرفة مافيا (أدوار داخل القناة)"),
    new SlashCommandBuilder().setName("top").setDescription("عرض المتصدرين"),
  ].map((c) => c.toJSON());

  const rest = new REST({ version: "10" }).setToken(token);
  await rest.put(Routes.applicationCommands(clientId), { body: commands });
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
      await msg.reply(`🎯 كفو <@${msg.author.id}>! الرقم الصحيح كان **${secret}** (بعد ${session.attempts} محاولة) +200 ${THEME.currency}`);
    } else if (num < secret) {
      await msg.reply("⬆️ أكبر!");
    } else {
      await msg.reply("⬇️ أصغر!");
    }
  } else {
    if (content === session.secret.toLowerCase()) {
      guessSessions.delete(msg.channelId);
      addCoins(msg.author.id, 250);
      await msg.reply(`✨ ممتاز <@${msg.author.id}>! الكلمة هي **${session.secret}** +250 ${THEME.currency}`);
    }
  }
});

client.on("interactionCreate", async (interaction: Interaction) => {
  if (interaction.isChatInputCommand()) {
    if (interaction.commandName === "play") {
      const embed = new EmbedBuilder()
        .setColor(THEME.accentColor)
        .setAuthor({ name: THEME.brandName, iconURL: THEME.logoUrl })
        .setTitle("🌐 Mjrm Global Arena")
        .setDescription(
          `رصيدك: **${getCoins(interaction.user.id)}** ${THEME.currency}\n\n` +
            "• **أسئلة متتالية:** 20 سؤالًا متواصلًا\n" +
            "• **تخمين جماعي:** أرقام أو كلمات في الشات\n" +
            "• **مافيا:** أدوار وإجراءات مخفية داخل القناة"
        )
        .setImage(THEME.bannerUrl)
        .setThumbnail(THEME.logoUrl)
        .setFooter({ text: THEME.footer });

      const row = new ActionRowBuilder<ButtonBuilder>().addComponents(
        new ButtonBuilder().setCustomId("hub_trivia").setLabel("🧠 أسئلة متتالية").setStyle(ButtonStyle.Primary),
        new ButtonBuilder().setCustomId("hub_guess_num").setLabel("🔢 تخمين رقم").setStyle(ButtonStyle.Success),
        new ButtonBuilder().setCustomId("hub_guess_word").setLabel("🧩 تخمين كلمة").setStyle(ButtonStyle.Secondary),
        new ButtonBuilder().setCustomId("hub_mafia").setLabel("🎭 مافيا").setStyle(ButtonStyle.Danger)
      );

      await interaction.reply({ embeds: [embed], components: [row] });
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
          embeds: [new EmbedBuilder().setColor(THEME.goldColor).setTitle("🔢 تخمين جماعي").setDescription("خمّن رقمًا من **1 إلى 100** في الشات!").setImage(THEME.bannerUrl)],
        });
      } else {
        const p = WORD_PUZZLES[Math.floor(Math.random() * WORD_PUZZLES.length)];
        guessSessions.set(interaction.channelId, { channelId: interaction.channelId, mode: "WORD", secret: p.word, hint: p.hint, attempts: 0 });
        await interaction.reply({
          embeds: [new EmbedBuilder().setColor(THEME.goldColor).setTitle("🧩 تخمين كلمة").setDescription(`التلميح: **${p.hint}**\nاكتب الكلمة في الشات!`).setImage(THEME.bannerUrl)],
        });
      }
      return;
    }

    if (interaction.commandName === "mafia") {
      if (mafiaGames.has(interaction.channelId)) {
        await interaction.reply({ content: "توجد جولة مافيا نشطة.", flags: MessageFlags.Ephemeral });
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
            .setColor(THEME.goldColor)
            .setTitle(`🏆 متصدرو ${THEME.brandName}`)
            .setDescription(top.length ? top.map(([id, c], i) => `**${i + 1}.** <@${id}> — **${c}** ${THEME.currency}`).join("\n") : "لا توجد بيانات بعد."),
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
          await interaction.reply(`✅ إجابة صحيحة من <@${interaction.user.id}>! ننتقل للسؤال التالي...`);
          session.index += 1;
          const ch = interaction.channel as TextChannel;
          setTimeout(() => sendNextTrivia(ch, session), 1800);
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
        embeds: [new EmbedBuilder().setColor(THEME.accentColor).setTitle("🌙 الليلة الأولى").setDescription("اضغط **دوري وإجراء الليل** داخل القناة (مخفي لك وحدك).")],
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
      g.phase = "DAY";
      g.dayCount += 1;
      await interaction.update({
        embeds: [new EmbedBuilder().setColor(THEME.goldColor).setTitle(`☀️ الصباح ${g.dayCount}`).setDescription(msgText)],
        components: [],
      });
    }
  }

  if (interaction.isStringSelectMenu()) {
    const g = mafiaGames.get(interaction.channelId);
    if (!g || g.actedNight.has(interaction.user.id)) return;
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