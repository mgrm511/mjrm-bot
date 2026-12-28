import {
  Client,
  GatewayIntentBits,
  SlashCommandBuilder,
  REST,
  Routes,
  GuildMember,
  EmbedBuilder,
  ActionRowBuilder,
  ButtonBuilder,
  ButtonStyle,
  Interaction,
  MessageFlags,
  TextChannel,
} from "discord.js";
import {
  joinVoiceChannel,
  createAudioPlayer,
  createAudioResource,
  AudioPlayerStatus,
  VoiceConnectionStatus,
  entersState,
  NoSubscriberBehavior,
  AudioResource,
} from "@discordjs/voice";
import play from "play-dl";
import "dotenv/config";

// ================= إعدادات الترحيب =================
const WELCOME_CHANNEL_ID = process.env.WELCOME_CHANNEL_ID ?? "";
const WELCOME_BANNER_URL =
  process.env.WELCOME_BANNER_URL ??
  "https://images.unsplash.com/photo-1542751371-adc38448a05e?auto=format&fit=crop&w=1400&q=85";
const SERVER_LOGO_URL =
  process.env.SERVER_LOGO_URL ??
  "https://images.unsplash.com/photo-1614680376593-902f74cf0d41?auto=format&fit=crop&w=512&q=85";

// ================= إدارة قوائم الموسيقى =================
interface Track {
  title: string;
  url: string;
  duration: string;
  requestedBy: string;
}

interface GuildMusicQueue {
  textChannelId: string;
  tracks: Track[];
  player: ReturnType<typeof createAudioPlayer>;
  connection: ReturnType<typeof joinVoiceChannel>;
  playing: boolean;
}

const queues = new Map<string, GuildMusicQueue>();

const client = new Client({
  intents: [
    GatewayIntentBits.Guilds,
    GatewayIntentBits.GuildMembers,
    GatewayIntentBits.GuildVoiceStates,
  ],
});

async function createStreamResource(url: string): Promise<AudioResource | null> {
  try {
    const stream = await play.stream(url, { discordPlayerCompatibility: true });
    return createAudioResource(stream.stream, { inputType: stream.type });
  } catch (err) {
    console.error("Stream error:", err);
    return null;
  }
}

async function playNext(guildId: string) {
  const q = queues.get(guildId);
  if (!q) return;

  const next = q.tracks.shift();
  if (!next) {
    q.playing = false;
    return;
  }

  const resource = await createStreamResource(next.url);
  if (!resource) {
    const ch = client.channels.cache.get(q.textChannelId) as TextChannel | undefined;
    if (ch) {
      await ch
        .send(`⚠️ تعذّر تشغيل **${next.title}** (قد يكون رابط يوتيوب مقيدًا أو محجوبًا على الخادم).`)
        .catch(() => null);
    }
    await playNext(guildId);
    return;
  }

  q.playing = true;
  q.player.play(resource);

  const ch = client.channels.cache.get(q.textChannelId) as TextChannel | undefined;
  if (ch) {
    const row = new ActionRowBuilder<ButtonBuilder>().addComponents(
      new ButtonBuilder().setCustomId("m_pause").setLabel("إيقاف/استئناف").setStyle(ButtonStyle.Secondary),
      new ButtonBuilder().setCustomId("m_skip").setLabel("تخطي").setStyle(ButtonStyle.Primary),
      new ButtonBuilder().setCustomId("m_stop").setLabel("خروج").setStyle(ButtonStyle.Danger)
    );

    await ch
      .send({
        embeds: [
          new EmbedBuilder()
            .setColor(0x111318)
            .setAuthor({ name: "Mjrm Server", iconURL: SERVER_LOGO_URL })
            .setTitle("🎧 جاري التشغيل الآن")
            .setDescription(
              `**[${next.title}](${next.url})**\nالمدة: \`${next.duration}\` · طلبها: <@${next.requestedBy}>`
            )
            .setFooter({ text: "Mjrm Voice Music" }),
        ],
        components: [row],
      })
      .catch(() => null);
  }
}

// ================= تسجيل أوامر السلاش =================
async function registerCommands() {
  const token = process.env.DISCORD_TOKEN;
  const clientId = process.env.CLIENT_ID;
  const guildId = process.env.GUILD_ID;
  if (!token || !clientId) {
    console.warn("Missing DISCORD_TOKEN or CLIENT_ID");
    return;
  }

  const commands = [
    new SlashCommandBuilder()
      .setName("play")
      .setDescription("تشغيل مقطع أو بحث من يوتيوب في الروم الصوتي")
      .addStringOption((o) =>
        o.setName("query").setDescription("رابط يوتيوب أو اسم المقطع").setRequired(true)
      ),
    new SlashCommandBuilder().setName("skip").setDescription("تخطي المقطع الحالي"),
    new SlashCommandBuilder().setName("stop").setDescription("إيقاف التشغيل ومغادرة الروم الصوتي"),
    new SlashCommandBuilder().setName("queue").setDescription("عرض قائمة الانتظار"),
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
  console.log(`Mjrm Voice Music & Welcome Online: ${client.user?.tag}`);
});

// ================= حدث الترحيب التلقائي =================
client.on("guildMemberAdd", async (member) => {
  if (!WELCOME_CHANNEL_ID) return;

  const channel = member.guild.channels.cache.get(WELCOME_CHANNEL_ID) as TextChannel | undefined;
  if (!channel) return;

  const avatarUrl = member.user.displayAvatarURL({ extension: "png", size: 512 });

  const embed = new EmbedBuilder()
    .setColor(0x5865f2)
    .setAuthor({ name: "Mjrm Server", iconURL: SERVER_LOGO_URL })
    .setTitle("أهلًا وسهلًا بك في Mjrm Server")
    .setDescription(
      [
        `مرحبًا <@${member.id}>، نوّرت السيرفر!`,
        `العضو رقم: **#${member.guild.memberCount}**`,
        "نتمنى لك أوقاتًا ممتعة في الرومات الصوتية والفعاليات.",
      ].join("\n")
    )
    .setThumbnail(avatarUrl)
    .setImage(WELCOME_BANNER_URL)
    .setFooter({ text: "Mjrm Server • أهلاً وسهلاً" })
    .setTimestamp();

  await channel
    .send({ content: `أهلًا وسهلًا <@${member.id}>!`, embeds: [embed] })
    .catch(() => null);
});

// ================= التفاعلات (الأوامر والأزرار) =================
client.on("interactionCreate", async (interaction: Interaction) => {
  if (interaction.isButton()) {
    const guildId = interaction.guildId;
    if (!guildId) return;
    const q = queues.get(guildId);
    if (!q) {
      await interaction.reply({ content: "لا يوجد تشغيل نشط.", flags: MessageFlags.Ephemeral });
      return;
    }

    if (interaction.customId === "m_pause") {
      if (q.player.state.status === AudioPlayerStatus.Paused) {
        q.player.unpause();
        await interaction.reply({ content: "▶️ تم الاستئناف.", flags: MessageFlags.Ephemeral });
      } else {
        q.player.pause();
        await interaction.reply({ content: "⏸️ تم الإيقاف المؤقت.", flags: MessageFlags.Ephemeral });
      }
    } else if (interaction.customId === "m_skip") {
      q.player.stop();
      await interaction.reply({ content: "⏭️ تم التخطي.", flags: MessageFlags.Ephemeral });
    } else if (interaction.customId === "m_stop") {
      q.tracks = [];
      q.connection.destroy();
      queues.delete(guildId);
      await interaction.reply({ content: "⏹️ تم الخروج من الروم الصوتي.", flags: MessageFlags.Ephemeral });
    }
    return;
  }

  if (!interaction.isChatInputCommand() || !interaction.guild) return;
  const member = interaction.member as GuildMember;
  const voiceChannel = member.voice?.channel;

  if (interaction.commandName === "play") {
    if (!voiceChannel) {
      await interaction.reply({ content: "ادخل رومًا صوتيًا أولًا.", flags: MessageFlags.Ephemeral });
      return;
    }

    const query = interaction.options.getString("query", true);
    await interaction.deferReply();

    let url = query;
    let title = query;
    let duration = "غير معروف";

    if (play.yt_validate(query) === "video") {
      const info = await play.video_info(query).catch(() => null);
      if (info) {
        title = info.video_details.title ?? title;
        duration = info.video_details.durationRaw ?? duration;
        url = info.video_details.url;
      }
    } else {
      const results = await play.search(query, { limit: 1 }).catch(() => []);
      if (!results.length) {
        await interaction.editReply("لم يتم العثور على نتيجة.");
        return;
      }
      title = results[0].title ?? title;
      duration = results[0].durationRaw ?? duration;
      url = results[0].url;
    }

    let q = queues.get(interaction.guild.id);
    if (!q) {
      const connection = joinVoiceChannel({
        channelId: voiceChannel.id,
        guildId: interaction.guild.id,
        adapterCreator: interaction.guild.voiceAdapterCreator,
      });

      await entersState(connection, VoiceConnectionStatus.Ready, 20_000).catch(() => null);

      const player = createAudioPlayer({
        behaviors: { noSubscriber: NoSubscriberBehavior.Pause },
      });
      connection.subscribe(player);

      q = {
        textChannelId: interaction.channelId,
        tracks: [],
        player,
        connection,
        playing: false,
      };
      queues.set(interaction.guild.id, q);

      player.on(AudioPlayerStatus.Idle, () => {
        void playNext(interaction.guild!.id);
      });
      player.on("error", (err) => {
        console.error("Player error:", err);
        void playNext(interaction.guild!.id);
      });
    }

    q.tracks.push({ title, url, duration, requestedBy: interaction.user.id });

    if (!q.playing) {
      await interaction.editReply(`⏳ جارٍ تجهيز **${title}**...`);
      await playNext(interaction.guild.id);
    } else {
      await interaction.editReply(`➕ أُضيف إلى القائمة: **${title}**`);
    }
    return;
  }

  const q = queues.get(interaction.guild.id);
  if (!q) {
    await interaction.reply({ content: "لا توجد قائمة تشغيل نشطة.", flags: MessageFlags.Ephemeral });
    return;
  }

  if (interaction.commandName === "skip") {
    q.player.stop();
    await interaction.reply("⏭️ تم تخطي المقطع.");
  } else if (interaction.commandName === "stop") {
    q.tracks = [];
    q.connection.destroy();
    queues.delete(interaction.guild.id);
    await interaction.reply("⏹️ تم إيقاف الموسيقى ومغادرة الروم.");
  } else if (interaction.commandName === "queue") {
    const list =
      q.tracks.map((t, i) => `**${i + 1}.** ${t.title} (\`${t.duration}\`)`).join("\n") ||
      "القائمة فارغة.";
    await interaction.reply({
      embeds: [new EmbedBuilder().setColor(0x5865f2).setTitle("📜 قائمة الانتظار").setDescription(list)],
    });
  }
});

client.login(process.env.DISCORD_TOKEN);