"""
=============================================================
 システム開発チーム用 Discord サーバー構築スクリプト
=============================================================

このスクリプトは、開発チーム向けの Discord サーバーに
「ロール / カテゴリ / チャンネル」を自動で一括作成します。

--- 使い方 -------------------------------------------------
1. https://discord.com/developers/applications で Bot を作成
2. 「Bot」タブで以下の Privileged Gateway Intents を ON にする
     - SERVER MEMBERS INTENT
     - MESSAGE CONTENT INTENT
3. .env.example をコピーして .env を作成し、Bot トークンを記入:
       cp .env.example .env
       # .env を開いて DISCORD_TOKEN=... に本物のトークンを設定
4. OAuth2 URL Generator で scope=bot, 権限=Administrator を選び、
   生成された URL から Bot を「空のサーバー」に招待
5. 必要なライブラリをインストール:
       pip install -U discord.py python-dotenv
6. このスクリプトを実行:
       python setup_dev_discord.py
7. サーバー内の任意のチャンネルで次のコマンドを送信:
       !setup
   （実行できるのはサーバーオーナー or 管理者権限を持つ人のみ）
-------------------------------------------------------------
"""

import logging
import os

import discord
from discord.ext import commands

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv 未インストールでも環境変数で動作可能
    def load_dotenv(*args, **kwargs):
        return False

# ============================================================
# 設定
# ============================================================
# .env の DISCORD_TOKEN から Bot トークンを読み込む（環境変数でも可）
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# ロール定義（上にあるものほど上位ロールとして作成されます）
ROLES = [
    {"name": "👤 メンバー", "color": 0x95A5A6, "hoist": False, "mentionable": True},
]

# 管理者専用カテゴリで閲覧を許可するロール名（上の ROLES の name と一致させる）
# 空の場合は @everyone を弾くのみ。サーバーオーナーや管理者権限保持者は
# 権限の都合で引き続き閲覧できます。
ADMIN_ROLE_NAMES = []

# カテゴリ / チャンネル構成
# type は "text" / "voice" / "forum" のいずれか
# private=True を付けると @everyone を弾き、ADMIN_ROLE_NAMES のみ閲覧可能
STRUCTURE = [
    {
        "category": "📋 インフォメーション",
        "channels": [
            {"name": "ようこそ",       "type": "text", "topic": "新メンバー向けの案内チャンネル"},
            {"name": "お知らせ",       "type": "text", "topic": "全体への重要連絡"},
            {"name": "ルール",         "type": "text", "topic": "サーバー利用ルール"},
        ],
    },
    {
        "category": "💬 一般",
        "channels": [
            {"name": "雑談",           "type": "text", "topic": "自由に話す場所"},
            {"name": "自己紹介",       "type": "text", "topic": "チームメンバーの自己紹介"},
            {"name": "times",          "type": "text", "topic": "個人の作業ログ・つぶやき"},
        ],
    },
    {
        "category": "💻 開発",
        "channels": [
            {"name": "開発全般",       "type": "text",  "topic": "開発に関する全般的な議論"},
            {"name": "バックエンド",   "type": "text",  "topic": "API・サーバーサイド"},
            {"name": "フロントエンド", "type": "text",  "topic": "UI・クライアントサイド"},
            {"name": "インフラ",       "type": "text",  "topic": "サーバー・CI/CD・クラウド"},
            {"name": "データベース",   "type": "text",  "topic": "DB設計・SQL・マイグレーション"},
            {"name": "コードレビュー", "type": "text",  "topic": "PR・レビュー依頼"},
            {"name": "git-通知",       "type": "text",  "topic": "GitHub/GitLab の Webhook 用"},
        ],
    },
    {
        "category": "📌 プロジェクト管理",
        "channels": [
            {"name": "タスク",         "type": "forum", "topic": "タスク管理（スレッドで起票）"},
            {"name": "バグ報告",       "type": "forum", "topic": "バグ・不具合の起票"},
            {"name": "スプリント",     "type": "text",  "topic": "スプリント計画・振り返り"},
            {"name": "朝会",           "type": "text",  "topic": "デイリースタンドアップ"},
        ],
    },
    {
        "category": "📚 ナレッジ",
        "channels": [
            {"name": "ドキュメント",   "type": "text", "topic": "仕様書・設計ドキュメントへのリンク"},
            {"name": "資料リンク",     "type": "text", "topic": "参考記事・ツール・ライブラリ"},
        ],
    },
    {
        "category": "🔊 ボイス",
        "channels": [
            {"name": "雑談VC",         "type": "voice"},
            {"name": "会議室",         "type": "voice"},
            {"name": "ペアプロ",       "type": "voice"},
            {"name": "もくもく部屋",   "type": "voice"},
        ],
    },
]

# ============================================================
# Bot 本体
# ============================================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("setup")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    log.info("ログイン成功: %s (ID: %s)", bot.user, bot.user.id)
    log.info("サーバー内で `!setup` を実行すると構築を開始します。")


async def create_roles(guild: discord.Guild) -> dict[str, discord.Role]:
    """ROLES を作成。同名ロールが既にあれば再利用する。"""
    existing = {r.name: r for r in guild.roles}
    created: dict[str, discord.Role] = {}

    # 上位ロールを後から作ると position が上がるため、逆順で作成
    for spec in reversed(ROLES):
        name = spec["name"]
        if name in existing:
            log.info("ロール既存のためスキップ: %s", name)
            created[name] = existing[name]
            continue

        perms = discord.Permissions.all() if spec.get("admin") else discord.Permissions.none()
        role = await guild.create_role(
            name=name,
            colour=discord.Colour(spec["color"]),
            hoist=spec.get("hoist", False),
            mentionable=spec.get("mentionable", True),
            permissions=perms,
            reason="開発チームサーバー構築",
        )
        created[name] = role
        log.info("ロール作成: %s", name)

    return created


def build_overwrites(guild: discord.Guild, roles: dict[str, discord.Role]) -> dict:
    """非公開カテゴリ用の権限上書きを生成。
    @everyone を弾き、ADMIN_ROLE_NAMES に指定したロールのみ閲覧可能にする。
    （現状は非公開カテゴリ未使用）
    """
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
    }
    for role_name in ADMIN_ROLE_NAMES:
        role = roles.get(role_name)
        if role:
            overwrites[role] = discord.PermissionOverwrite(view_channel=True)
    return overwrites


async def create_channels(guild: discord.Guild, roles: dict[str, discord.Role]) -> None:
    """STRUCTURE に従ってカテゴリとチャンネルを作成する。"""
    existing_categories = {c.name for c in guild.categories}

    for block in STRUCTURE:
        cat_name = block["category"]
        if cat_name in existing_categories:
            log.info("カテゴリ既存のためスキップ: %s", cat_name)
            category = discord.utils.get(guild.categories, name=cat_name)
        else:
            kwargs = {"reason": "開発チームサーバー構築"}
            if block.get("private"):
                kwargs["overwrites"] = build_overwrites(guild, roles)
            category = await guild.create_category(cat_name, **kwargs)
            log.info("カテゴリ作成: %s", cat_name)

        existing_channels = {ch.name for ch in category.channels}

        for ch in block["channels"]:
            ch_name = ch["name"]
            if ch_name in existing_channels:
                log.info("  チャンネル既存のためスキップ: %s", ch_name)
                continue

            ch_type = ch.get("type", "text")
            topic = ch.get("topic")

            try:
                if ch_type == "voice":
                    await guild.create_voice_channel(ch_name, category=category,
                                                     reason="開発チームサーバー構築")
                elif ch_type == "forum":
                    # forum 未対応の環境ではテキストチャンネルにフォールバック
                    if hasattr(guild, "create_forum"):
                        await guild.create_forum(ch_name, category=category, topic=topic,
                                                 reason="開発チームサーバー構築")
                    else:
                        await guild.create_text_channel(ch_name, category=category, topic=topic,
                                                        reason="開発チームサーバー構築")
                else:
                    await guild.create_text_channel(ch_name, category=category, topic=topic,
                                                    reason="開発チームサーバー構築")
                log.info("  チャンネル作成: %s (%s)", ch_name, ch_type)
            except discord.Forbidden:
                log.error("  権限不足で作成できません: %s", ch_name)
            except discord.HTTPException as e:
                log.error("  作成失敗: %s (%s)", ch_name, e)


@bot.command(name="setup")
@commands.has_permissions(administrator=True)
async def setup_server(ctx: commands.Context):
    """サーバーの構造を一括構築する。"""
    await ctx.send("🚧 サーバー構築を開始します…（数十秒かかる場合があります）")
    guild = ctx.guild

    try:
        roles = await create_roles(guild)
        await create_channels(guild, roles)
    except discord.Forbidden:
        await ctx.send("❌ 権限が不足しています。Bot に管理者権限があるか、"
                       "ロールがチャンネルより上位にあるか確認してください。")
        return

    await ctx.send("✅ サーバー構築が完了しました！")


@setup_server.error
async def setup_error(ctx: commands.Context, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("⚠️ このコマンドは管理者権限を持つ人のみ実行できます。")
    else:
        log.exception("setup コマンドでエラー: %s", error)
        await ctx.send(f"❌ エラーが発生しました: {error}")


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit(
            "DISCORD_TOKEN が設定されていません。"
            ".env を作成して DISCORD_TOKEN にトークンを設定してください"
            "（cp .env.example .env）。"
        )
    bot.run(TOKEN)
