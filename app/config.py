import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: set[int]
    database_url: str
    support_text: str
    currency: str

def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "PASTE_BOTFATHER_TOKEN_HERE":
        raise RuntimeError("BOT_TOKEN is missing. Copy .env.example to .env and add your BotFather token.")
    raw_ids = os.getenv("ADMIN_IDS", "")
    ids = {int(x.strip()) for x in raw_ids.split(",") if x.strip().isdigit()}
    if not ids:
        raise RuntimeError("ADMIN_IDS is missing. Add your numeric Telegram user ID.")
    db = os.getenv("DATABASE_URL", "").strip()
    if not db:
        raise RuntimeError("DATABASE_URL is missing.")
    if db.startswith("postgresql://"):
        db = db.replace("postgresql://", "postgresql+asyncpg://", 1)
    return Settings(
        bot_token=token,
        admin_ids=ids,
        database_url=db,
        support_text=os.getenv("SUPPORT_TEXT", "Support-এর জন্য Admin-এর সাথে যোগাযোগ করুন।"),
        currency=os.getenv("CURRENCY", "৳"),
    )
