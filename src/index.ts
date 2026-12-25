import {
  Client,
  GatewayIntentBits,
  ActivityType,
  EmbedBuilder,
  ActionRowBuilder,
  ButtonBuilder,
  ButtonStyle,
  Interaction,
  ComponentType,
  ColorResolvable,
} from "discord.js";
import * as dotenv from "dotenv";
import { BOT_CONFIG } from "./config";

const {
  TicTacToe,
  Connect4,
  Snake,
  Minesweeper,
  RockPaperScissors,
  Wordle,
} = require("discord-gamecord");

dotenv.config();

const client = new Client({
  intents: [
    GatewayIntentBits.Guilds,
    GatewayIntentBits.GuildMessages,
    GatewayIntentBits.MessageContent,
  ],
});

const scores = new Map<string, number>();
const activeGames = new Set<string>();

function addScore(userId: string, amount: number) {
  const current = scores.get(userId) ?? 0;
  scores.set(userId, current + amount);
}

client.once("ready", async () => {
  console.log(`🤖 تم تشغيل البوت بنجاح: ${client.user?.tag}`);
  client.user?.setPresence({
    activities: [
      {
        name: `🎮 ${BOT_CONFIG.identity.serverName} | /games`,
        type: ActivityType.Playing,
      },
    ],
    status: "online",
  });

  try {
    await client.application?.commands.set([
      { name: "games", description: "🎯 لوحة الألعاب الجماعية والفردية" },
      { name: "leaderboard", description: "🏆 قائمة المتصدرين في السيرفر" },
      { name: "balance", description: "🪙 عرض رصيدك من النقاط" },
      { name: "help", description: "ℹ️ دليل الأوامر ومعلومات البوت" },
    ]);
    console.log("✅ تم تسجيل أوامر السلاش بنجاح.");
  } catch (error) {
    console.error("خطأ في تسجيل الأوامر:", error);
  }
});

client.on("interactionCreate", async (interaction: Interaction) => {
  if (!interaction.isChatInputCommand()) return;

  const { commandName, user, channelId } = interaction;
  const embedColor = BOT_CONFIG.identity.color as ColorResolvable;

  try {
    if (commandName === "games") {
      const mainEmbed = new EmbedBuilder()
        .setTitle(`🎮 ${BOT_CONFIG.identity.name} — ${BOT_CONFIG.identity.serverName}`)
        .setDescription(
          `أهلاً **${user.username}**! اختر اللعبة من الأزرار بالأسفل:\n\n` +
            `🏆 **جماعية:** XO • Connect 4 • حجر ورقة مقص\n` +
            `🎯 **فردية:** الثعبان • كاسحة الألغام • Wordle`
        )
        .setColor(embedColor)
        .setFooter({ text: BOT_CONFIG.identity.footerText });

      if (BOT_CONFIG.identity.logoUrl) mainEmbed.setThumbnail(BOT_CONFIG.identity.logoUrl);
      if (BOT_CONFIG.identity.bannerUrl) mainEmbed.setImage(BOT_CONFIG.identity.bannerUrl);

      const row1 = new ActionRowBuilder<ButtonBuilder>().addComponents(
        new ButtonBuilder().setCustomId("game_xo").setLabel("❌ XO").setStyle(ButtonStyle.Primary),
        new ButtonBuilder().setCustomId("game_c4").setLabel("🔴 Connect 4").setStyle(ButtonStyle.Primary),
        new ButtonBuilder().setCustomId("game_rps").setLabel("✂️ RPS").setStyle(ButtonStyle.Primary)
      );

      const row2 = new ActionRowBuilder<ButtonBuilder>().addComponents(
        new ButtonBuilder().setCustomId("game_snake").setLabel("🐍 الثعبان").setStyle(ButtonStyle.Secondary),
        new ButtonBuilder().setCustomId("game_mines").setLabel("💣 الألغام").setStyle(ButtonStyle.Secondary),
        new ButtonBuilder().setCustomId("game_wordle").setLabel("📝 Wordle").setStyle(ButtonStyle.Secondary)
      );

      const response = await interaction.reply({ embeds: [mainEmbed], components: [row1, row2] });
      const collector = response.createMessageComponentCollector({
        componentType: ComponentType.Button,
        time: 60000,
      });

      collector.on("collect", async (i) => {
        if (i.user.id !== user.id) {
          await i.reply({ content: "❌ هذه اللوحة خاصة بصاحب الأمر فقط.", ephemeral: true });
          return;
        }
        const gameKey = `${channelId}-${i.customId}`;
        if (activeGames.has(gameKey)) {
          await i.reply({ content: "⚠️ هذه اللعبة قيد التشغيل حاليًا في هذه القناة.", ephemeral: true });
          return;
        }
        activeGames.add(gameKey);
        await i.deferUpdate();
        const cleanup = setTimeout(() => activeGames.delete(gameKey), 120000);

        try {
          if (i.customId === "game_xo") {
            const g = new TicTacToe({
              message: i.message, isSlashGame: true, opponent: null,
              embed: { title: "🎮 XO", color: BOT_CONFIG.identity.color, statusTitle: "الحالة", overTitle: "انتهت" },
              emojis: { xButton: "❌", oButton: "⭕", blankButton: "⬛" },
              mentionUser: true, timeoutTime: 60000, xButtonStyle: "DANGER", oButtonStyle: "PRIMARY",
              turnMessage: "الدور على: {turn}", winMessage: "🎉 فاز {player}!", tieMessage: "🤝 تعادل!",
              timeoutMessage: "⏱️ انتهى الوقت.", playerOnlyMessage: "خاص باللاعبين فقط.",
            });
            g.on("gameOver", (res: any) => { if (res?.winner) addScore(res.winner, BOT_CONFIG.economy.winReward); });
            g.startGame();
          } else if (i.customId === "game_c4") {
            new Connect4({
              message: i.message, isSlashGame: true, opponent: null,
              embed: { title: "🔴 Connect 4", color: BOT_CONFIG.identity.color, statusTitle: "الحالة", overTitle: "انتهت" },
              emojis: { board: "⬛", player1: "🔴", player2: "🟡" }, timeoutTime: 60000,
              turnMessage: "الدور على: {turn}", winMessage: "🎉 فاز {player}!", tieMessage: "🤝 تعادل!",
              timeoutMessage: "⏱️ انتهى الوقت.", playerOnlyMessage: "غير مسموح.",
            }).startGame();
          } else if (i.customId === "game_rps") {
            new RockPaperScissors({
              message: i.message, isSlashGame: true, opponent: null,
              embed: { title: "✂️ RPS", color: BOT_CONFIG.identity.color, description: "اختر!" },
              buttons: { rock: "✊ حجر", paper: "✋ ورقة", scissors: "✌️ مقص" }, timeoutTime: 60000,
              winMessage: "🎉 فاز {player}!", tieMessage: "🤝 تعادل!", timeoutMessage: "⏱️ انتهى الوقت.",
              playerOnlyMessage: "غير مسموح.",
            }).startGame();
          } else if (i.customId === "game_snake") {
            const g = new Snake({
              message: i.message, isSlashGame: true,
              embed: { title: "🐍 الثعبان", color: BOT_CONFIG.identity.color, overTitle: "انتهت", scoreText: "النقاط: {score}" },
              emojis: { empty: "⬛", snakeBody: "🟢", snakeHead: "🐍", apple: "🍎", up: "⬆️", down: "⬇️", left: "⬅️", right: "➡️" },
              timeoutTime: 60000, buttonStyle: "PRIMARY",
            });
            g.on("gameOver", (res: any) => { if (res?.score > 0) addScore(user.id, Math.min(res.score * 5, BOT_CONFIG.economy.winReward)); });
            g.startGame();
          } else if (i.customId === "game_mines") {
            new Minesweeper({
              message: i.message, isSlashGame: true,
              embed: { title: "💣 الألغام", color: BOT_CONFIG.identity.color, description: "تجنب الألغام." },
              emojis: { flag: "🚩", mine: "💣" }, mines: 5, timeoutTime: 60000,
              winMessage: "🎉 فزت!", loseMessage: "💥 انفجر لغم!", playerOnlyMessage: "خاص بك فقط.",
            }).startGame();
          } else if (i.customId === "game_wordle") {
            new Wordle({
              message: i.message, isSlashGame: true,
              embed: { title: "📝 Wordle", color: BOT_CONFIG.identity.color, customWord: null },
              timeoutTime: 60000, winMessage: "🎉 خمنت `{word}`!", loseMessage: "💔 الكلمة `{word}`.",
              playerOnlyMessage: "خاص بك فقط.",
            }).startGame();
          }
        } catch (err) {
          console.error(err);
          clearTimeout(cleanup);
          activeGames.delete(gameKey);
        }
      });
    } else if (commandName === "leaderboard") {
      const sorted = [...scores.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10);
      await interaction.reply({
        embeds: [
          new EmbedBuilder()
            .setTitle(`🏆 المتصدرون — ${BOT_CONFIG.identity.serverName}`)
            .setColor(embedColor)
            .setDescription(
              sorted.length
                ? sorted.map(([id, pts], i) => `**#${i + 1}** <@${id}> — **${pts}** ${BOT_CONFIG.economy.currencySymbol}`).join("\n")
                : "لا توجد نقاط بعد."
            )
            .setFooter({ text: BOT_CONFIG.identity.footerText }),
        ],
      });
    } else if (commandName === "balance") {
      const pts = scores.get(user.id) ?? 0;
      await interaction.reply({
        embeds: [
          new EmbedBuilder()
            .setTitle("🪙 رصيدك")
            .setDescription(`رصيدك الحالي: **${pts}** ${BOT_CONFIG.economy.currencySymbol}`)
            .setColor(embedColor)
            .setFooter({ text: BOT_CONFIG.identity.footerText }),
        ],
        ephemeral: true,
      });
    } else if (commandName === "help") {
      await interaction.reply({
        embeds: [
          new EmbedBuilder()
            .setTitle(`ℹ️ ${BOT_CONFIG.identity.name}`)
            .setDescription("• `/games` — الألعاب\n• `/leaderboard` — المتصدرون\n• `/balance` — رصيدك\n• `/help` — المساعدة")
            .setColor(embedColor)
            .setFooter({ text: BOT_CONFIG.identity.footerText }),
        ],
      });
    }
  } catch (err) {
    console.error(err);
  }
});

process.on("unhandledRejection", (err) => console.error(err));
process.on("uncaughtException", (err) => console.error(err));

client.login(process.env.DISCORD_TOKEN);
