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

// ================= إعدادات التوقيت السريع =================
const NIGHT_DURATION_MS = 25_000;
const DAY_DURATION_MS = 35_000;
const NIGHT_DURATION_LABEL = "25 ثانية";
const DAY_DURATION_LABEL = "35 ثانية";

// ================= الهوية والترحيب =================
const THEME = {
  brand: "Mjrm Server",
  currency: "💎",
  colors: {
    obsidian: 0x111318,
    crimson: 0xb91c1c,
    royal: 0x1d4ed8,
    gold: 0xeab308,
    neon: 0x5865f2,
  },
  bannerUrl:
    process.env.WELCOME_BANNER_URL ??
    "https://images.unsplash.com/photo-1542751371-adc38448a05e?auto=format&fit=crop&w=1400&q=85",
  logoUrl:
    process.env.SERVER_LOGO_URL ??
    "https://images.unsplash.com/photo-1614680376593-902f74cf0d41?auto=format&fit=crop&w=512&q=85",
  welcomeChannelId: process.env.WELCOME_CHANNEL_ID ?? "",
};

// ================= حفظ دائم للإحصائيات =================
interface PlayerStats {
  coins: number;
  wins: number;
  games: number;
}
const DATA_DIR = path.resolve(process.cwd(), "data");
const STATE_FILE = path.join(DATA_DIR, "mafia_stats.json");

let stats: Record<string, PlayerStats> = {};
try {
  if (fs.existsSync(STATE_FILE)) {
    stats = JSON.parse(fs.readFileSync(STATE_FILE, "utf8")) as Record<string, PlayerStats>;
  }
} catch {
  stats = {};
}

function saveStats() {
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(STATE_FILE, JSON.stringify(stats, null, 2), "utf8");
  } catch (err) {
    console.error("Save stats error:", err);
  }
}

function getStats(id: string): PlayerStats {
  if (!stats[id]) {
    stats[id] = { coins: 500, wins: 0, games: 0 };
  }
  return stats[id];
}

function addResult(id: string, coinsDelta: number, won: boolean) {
  const s = getStats(id);
  s.coins = Math.max(0, s.coins + coinsDelta);
  s.games += 1;
  if (won) s.wins += 1;
  saveStats();
}

function shuffle<T>(arr: T[]): T[] {
  const copy = [...arr];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

// ================= منطق المافيا =================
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
  lastHealed?: string;
  actedNight: Set<string>;
  votes: Map<string, string>;
  timer?: NodeJS.Timeout;
}

const games = new Map<string, MafiaGame>();

function roleName(role: Role): string {
  switch (role) {
    case "MAFIA":
      return "🕶️ مافيا";
    case "DOCTOR":
      return "🩺 طبيب";
    case "DETECTIVE":
      return "🕵️ محقق";
    default:
      return "🏙️ مواطن";
  }
}

function roleDescription(role: Role): string {
  switch (role) {
    case "MAFIA":
      return "هدفك إقصاء المواطنين. في كل ليلة اختر لاعبًا لاغتياله.";
    case "DOCTOR":
      return "في كل ليلة اختر لاعبًا لحمايته من المافيا (لا يمكنك حماية نفس الشخص ليلتين متتاليتين).";
    case "DETECTIVE":
      return "في كل ليلة اختر لاعبًا لكشف هل هو من المافيا أم لا.";
    default:
      return "راقب النقاشات وصوّت نهارًا لاستبعاد المافيا.";
  }
}

function clearGameTimer(g: MafiaGame) {
  if (g.timer) {
    clearTimeout(g.timer);
    g.timer = undefined;
  }
}

function lobbyEmbed(g: MafiaGame) {
  const list = [...g.players.values()].map((p, i) => `**${i + 1}.** <@${p.user.id}>`).join("\n");
  return new EmbedBuilder()
    .setColor(THEME.colors.obsidian)
    .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
    .setTitle("🎭 MJRM MAFIA • غرفة العمليات")
    .setDescription(
      [
        `المضيف: <@${g.hostId}> · اللاعبون: **${g.players.size}** (الحد الأدنى **4**)`,
        "الأدوار وإجراءات الليل سرّية داخل نفس القناة (`Ephemeral`) بدون خاص.",
        `مدة الليل: **${NIGHT_DURATION_LABEL}** · مدة التصويت: **${DAY_DURATION_LABEL}**`,
        "",
        "**القائمة:**",
        list || "لا يوجد لاعبون بعد.",
      ].join("\n")
    )
    .setImage(THEME.bannerUrl)
    .setThumbnail(THEME.logoUrl)
    .setFooter({ text: "Mjrm Server • Global Mafia" });
}

function lobbyButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("mf_join").setLabel("انضمام").setStyle(ButtonStyle.Success),
    new ButtonBuilder().setCustomId("mf_leave").setLabel("خروج").setStyle(ButtonStyle.Secondary),
    new ButtonBuilder().setCustomId("mf_start").setLabel("بدء الجولة").setStyle(ButtonStyle.Danger)
  );
}

function nightButtons() {
  return new ActionRowBuilder<ButtonBuilder>().addComponents(
    new ButtonBuilder().setCustomId("mf_role").setLabel("🎭 دوري وإجراء الليل").setStyle(ButtonStyle.Primary),
    new ButtonBuilder().setCustomId("mf_resolve").setLabel("☀️ إنهاء الليل (المضيف)").setStyle(ButtonStyle.Secondary)
  );
}

function dayComponents(g: MafiaGame) {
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

function assignRoles(g: MafiaGame) {
  const list = shuffle([...g.players.values()]);
  const count = list.length;
  const mafiaCount = Math.max(1, Math.floor(count / 4));
  list.forEach((p, idx) => {
    if (idx < mafiaCount) p.role = "MAFIA";
    else if (idx === mafiaCount) p.role = "DOCTOR";
    else if (idx === mafiaCount + 1 && count >= 5) p.role = "DETECTIVE";
    else p.role = "CITIZEN";
  });
}

async function resolveNight(channel: TextChannel, g: MafiaGame) {
  clearGameTimer(g);
  if (!games.has(channel.id)) return;

  let summary = "🌙 مرت الليلة بسلام دون ضحايا.";
  if (g.nightKill && g.nightKill !== g.nightHeal) {
    const target = g.players.get(g.nightKill);
    if (target) {
      target.alive = false;
      summary = `💀 تم العثور على <@${target.user.id}> خارج الجولة — كان دوره: **${roleName(target.role)}**.`;
    }
  } else if (g.nightKill && g.nightKill === g.nightHeal) {
    summary = "🩺 حاولت المافيا الهجوم، لكن **الطبيب** أنقذ الضحية!";
  }

  g.lastHealed = g.nightHeal;
  g.nightKill = undefined;
  g.nightHeal = undefined;
  g.votes.clear();
  g.phase = "DAY";
  g.dayCount += 1;

  const winner = checkWinner(g);
  if (winner) {
    await finishGame(channel, g, winner, summary);
    return;
  }

  const aliveList = [...g.players.values()]
    .filter((p) => p.alive)
    .map((p) => `<@${p.user.id}>`)
    .join(" · ");

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.gold)
          .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
          .setTitle(`☀️ الصباح ${g.dayCount}`)
          .setDescription(
            `${summary}\n\n**الأحياء:** ${aliveList}\nمهلة التصويت التلقائية: **${DAY_DURATION_LABEL}**.`
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: "Mjrm Server • Global Mafia" }),
      ],
      components: dayComponents(g),
    })
    .catch(() => null);

  g.timer = setTimeout(() => {
    void resolveDay(channel, g);
  }, DAY_DURATION_MS);
}

async function resolveDay(channel: TextChannel, g: MafiaGame) {
  clearGameTimer(g);
  if (!games.has(channel.id)) return;

  const tally = new Map<string, number>();
  for (const targetId of g.votes.values()) {
    tally.set(targetId, (tally.get(targetId) ?? 0) + 1);
  }

  let outcome = "⚖️ انتهى التصويت بتعادل أو دون أصوات — لم يُستبعد أحد اليوم.";
  const sorted = [...tally.entries()].sort((a, b) => b[1] - a[1]);
  if (sorted.length && (sorted.length === 1 || sorted[0][1] > sorted[1][1])) {
    const accused = g.players.get(sorted[0][0]);
    if (accused) {
      accused.alive = false;
      outcome = `🔨 صوّتت المدينة على استبعاد <@${accused.user.id}> (${sorted[0][1]} أصوات) — دوره: **${roleName(accused.role)}**.`;
    }
  }

  const winner = checkWinner(g);
  if (winner) {
    await finishGame(channel, g, winner, outcome);
    return;
  }

  g.phase = "NIGHT";
  g.actedNight.clear();

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.obsidian)
          .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
          .setTitle(`🌙 حلول الليل (${g.dayCount + 1})`)
          .setDescription(
            `${outcome}\n\nاضغط **دوري وإجراء الليل** (تُحسم الليلة تلقائيًا خلال **${NIGHT_DURATION_LABEL}**).`
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: "Mjrm Server • Global Mafia" }),
      ],
      components: [nightButtons()],
    })
    .catch(() => null);

  g.timer = setTimeout(() => {
    void resolveNight(channel, g);
  }, NIGHT_DURATION_MS);
}

function checkWinner(g: MafiaGame): "TOWN" | "MAFIA" | null {
  const alive = [...g.players.values()].filter((p) => p.alive);
  const mafiaAlive = alive.filter((p) => p.role === "MAFIA").length;
  const townAlive = alive.length - mafiaAlive;
  if (mafiaAlive === 0) return "TOWN";
  if (mafiaAlive >= townAlive) return "MAFIA";
  return null;
}

async function finishGame(channel: TextChannel, g: MafiaGame, winner: "TOWN" | "MAFIA", lastEvent: string) {
  clearGameTimer(g);
  games.delete(channel.id);

  const reveal = [...g.players.values()]
    .map((p) => `${p.alive ? "🟢" : "💀"} <@${p.user.id}> — **${roleName(p.role)}**`)
    .join("\n");

  for (const p of g.players.values()) {
    const won = (winner === "MAFIA" && p.role === "MAFIA") || (winner === "TOWN" && p.role !== "MAFIA");
    addResult(p.user.id, won ? 350 : 60, won);
  }

  await channel
    .send({
      embeds: [
        new EmbedBuilder()
          .setColor(winner === "MAFIA" ? THEME.colors.crimson : THEME.colors.royal)
          .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
          .setTitle(winner === "MAFIA" ? "🕶️ انتصار المافيا!" : "🏙️ انتصار المدينة!")
          .setDescription(
            [
              lastEvent,
              "",
              "**كشف الأدوار:**",
              reveal,
              "",
              `تم توزيع **+350** ${THEME.currency} للفائزين و**+60** للمشاركين.`,
            ].join("\n")
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: "Mjrm Server • Global Mafia" }),
      ],
    })
    .catch(() => null);
}

// ================= العميل والأحداث =================
const client = new Client({
  intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMembers],
});

async function registerCommands() {
  const token = process.env.DISCORD_TOKEN;
  const clientId = process.env.CLIENT_ID;
  const guildId = process.env.GUILD_ID;
  if (!token || !clientId) {
    console.warn("Missing DISCORD_TOKEN or CLIENT_ID");
    return;
  }

  const commands = [
    new SlashCommandBuilder().setName("mafia").setDescription("فتح غرفة لعبة المافيا التلقائية"),
    new SlashCommandBuilder().setName("mafia_stop").setDescription("إيقاف جولة المافيا الحالية (للمضيف)"),
    new SlashCommandBuilder().setName("profile").setDescription("عرض إحصائياتك ورصيدك"),
    new SlashCommandBuilder().setName("top").setDescription("عرض متصدري المافيا في Mjrm Server"),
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
  console.log(`Mjrm Mafia & Welcome Online: ${client.user?.tag}`);
});

// ================= الترحيب التلقائي =================
client.on("guildMemberAdd", async (member) => {
  if (!THEME.welcomeChannelId) return;
  const ch = member.guild.channels.cache.get(THEME.welcomeChannelId) as TextChannel | undefined;
  if (!ch) return;

  const embed = new EmbedBuilder()
    .setColor(THEME.colors.neon)
    .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
    .setTitle("أهلًا وسهلًا بك في Mjrm Server")
    .setDescription(
      [
        `مرحبًا <@${member.id}>، نوّرت السيرفر!`,
        `العضو رقم: **#${member.guild.memberCount}**`,
        "استمتع بجولات المافيا والتحديات باستخدام `/mafia`.",
      ].join("\n")
    )
    .setThumbnail(member.user.displayAvatarURL({ extension: "png", size: 512 }))
    .setImage(THEME.bannerUrl)
    .setFooter({ text: "Mjrm Server • أهلاً وسهلاً" })
    .setTimestamp();

  await ch.send({ content: `أهلًا وسهلًا <@${member.id}>!`, embeds: [embed] }).catch(() => null);
});

// ================= التفاعلات =================
client.on("interactionCreate", async (interaction: Interaction) => {
  try {
    if (interaction.isChatInputCommand()) {
      if (interaction.commandName === "mafia") {
        if (games.has(interaction.channelId)) {
          await interaction.reply({ content: "توجد جولة مافيا نشطة في هذه القناة بالفعل.", flags: MessageFlags.Ephemeral });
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
        games.set(interaction.channelId, g);
        await interaction.reply({ embeds: [lobbyEmbed(g)], components: [lobbyButtons()] });
        return;
      }

      if (interaction.commandName === "mafia_stop") {
        const g = games.get(interaction.channelId);
        if (!g) {
          await interaction.reply({ content: "لا توجد جولة نشطة.", flags: MessageFlags.Ephemeral });
          return;
        }
        if (interaction.user.id !== g.hostId) {
          await interaction.reply({ content: "المضيف فقط يمكنه إيقاف الجولة.", flags: MessageFlags.Ephemeral });
          return;
        }
        clearGameTimer(g);
        games.delete(interaction.channelId);
        await interaction.reply("🛑 تم إيقاف جولة المافيا.");
        return;
      }

      if (interaction.commandName === "profile") {
        const s = getStats(interaction.user.id);
        await interaction.reply({
          embeds: [
            new EmbedBuilder()
              .setColor(THEME.colors.gold)
              .setAuthor({ name: interaction.user.username, iconURL: interaction.user.displayAvatarURL() })
              .setTitle("📊 بطاقة اللاعب")
              .setDescription(`الرصيد: **${s.coins}** ${THEME.currency}\nالانتصارات: **${s.wins}**\nالمباريات: **${s.games}**`)
              .setFooter({ text: THEME.brand }),
          ],
        });
        return;
      }

      if (interaction.commandName === "top") {
        const top = Object.entries(stats)
          .sort((a, b) => b[1].wins - a[1].wins || b[1].coins - a[1].coins)
          .slice(0, 10);
        await interaction.reply({
          embeds: [
            new EmbedBuilder()
              .setColor(THEME.colors.gold)
              .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
              .setTitle("🏆 متصدرو المافيا")
              .setDescription(
                top.length
                  ? top.map(([id, s], i) => `**${i + 1}.** <@${id}> — **${s.wins}** فوز · **${s.coins}** ${THEME.currency}`).join("\n")
                  : "لا توجد بيانات بعد."
              )
              .setFooter({ text: THEME.brand }),
          ],
        });
        return;
      }
    }

    if (interaction.isButton()) await handleButton(interaction);
    if (interaction.isStringSelectMenu()) await handleSelect(interaction);
  } catch (err) {
    console.error("Interaction error:", err);
  }
});

async function handleButton(interaction: ButtonInteraction) {
  const g = games.get(interaction.channelId);
  if (!g) return;
  const ch = interaction.channel as TextChannel;

  if (interaction.customId === "mf_join") {
    if (g.phase !== "LOBBY") return;
    g.players.set(interaction.user.id, { user: interaction.user, role: "CITIZEN", alive: true });
    await interaction.update({ embeds: [lobbyEmbed(g)], components: [lobbyButtons()] });
  } else if (interaction.customId === "mf_leave") {
    if (g.phase !== "LOBBY") return;
    if (interaction.user.id === g.hostId) {
      await interaction.reply({ content: "المضيف لا يمكنه الخروج، استخدم `/mafia_stop`.", flags: MessageFlags.Ephemeral });
      return;
    }
    g.players.delete(interaction.user.id);
    await interaction.update({ embeds: [lobbyEmbed(g)], components: [lobbyButtons()] });
  } else if (interaction.customId === "mf_start") {
    if (interaction.user.id !== g.hostId) {
      await interaction.reply({ content: "المضيف فقط يمكنه بدء الجولة.", flags: MessageFlags.Ephemeral });
      return;
    }
    if (g.players.size < 4) {
      await interaction.reply({ content: "يلزم **4 لاعبين** على الأقل لبدء المافيا.", flags: MessageFlags.Ephemeral });
      return;
    }
    assignRoles(g);
    g.phase = "NIGHT";
    g.actedNight.clear();

    await interaction.update({
      embeds: [
        new EmbedBuilder()
          .setColor(THEME.colors.obsidian)
          .setAuthor({ name: THEME.brand, iconURL: THEME.logoUrl })
          .setTitle("🌙 الليلة الأولى")
          .setDescription(
            `اضغط **دوري وإجراء الليل** لمعرفة دورك وتنفيذ مهمتك (تُحسم تلقائيًا خلال **${NIGHT_DURATION_LABEL}**).`
          )
          .setImage(THEME.bannerUrl)
          .setFooter({ text: "Mjrm Server • Global Mafia" }),
      ],
      components: [nightButtons()],
    });

    clearGameTimer(g);
    g.timer = setTimeout(() => {
      void resolveNight(ch, g);
    }, NIGHT_DURATION_MS);
  } else if (interaction.customId === "mf_role") {
    const p = g.players.get(interaction.user.id);
    if (!p || !p.alive || g.phase !== "NIGHT") {
      await interaction.reply({ content: "لست مشاركًا حيًا في هذه الليلة.", flags: MessageFlags.Ephemeral });
      return;
    }
    if (p.role === "CITIZEN") {
      await interaction.reply({
        content: `دورك: **${roleName(p.role)}**\n${roleDescription(p.role)}`,
        flags: MessageFlags.Ephemeral,
      });
      return;
    }
    const targets = [...g.players.values()].filter((t) => {
      if (!t.alive) return false;
      if (p.role === "DOCTOR" && g.lastHealed === t.user.id) return false;
      if (p.role !== "DOCTOR" && t.user.id === interaction.user.id) return false;
      return true;
    });
    const menu = new ActionRowBuilder<StringSelectMenuBuilder>().addComponents(
      new StringSelectMenuBuilder()
        .setCustomId(p.role === "MAFIA" ? "mf_kill" : p.role === "DOCTOR" ? "mf_heal" : "mf_inspect")
        .setPlaceholder("اختر هدفك لهذه الليلة...")
        .addOptions(targets.map((t) => ({ label: t.user.username.slice(0, 90), value: t.user.id })))
    );
    await interaction.reply({
      content: `دورك: **${roleName(p.role)}**\n${roleDescription(p.role)}`,
      components: [menu],
      flags: MessageFlags.Ephemeral,
    });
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
  const g = games.get(interaction.channelId);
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
    await interaction.reply({ content: "نفّذت إجراءك لهذه الليلة بالفعل.", flags: MessageFlags.Ephemeral });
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
    const target = g.players.get(interaction.values[0]);
    const verdict = target?.role === "MAFIA" ? "🚨 **مافيا!**" : "✅ ليس من المافيا.";
    await interaction.reply({ content: target ? `🕵️ نتيجة فحص **${target.user.username}**: ${verdict}` : "غير متاح.", flags: MessageFlags.Ephemeral });
  }
}

client.login(process.env.DISCORD_TOKEN);