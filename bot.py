import os
import sqlite3
from datetime import datetime, timezone
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

BOT_TOKEN = os.getenv("BOT_TOKEN")
PORT = int(os.getenv("PORT", "10000"))
PUBLIC_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "change-this-secret-123456789")
DB_PATH = os.getenv("DB_PATH", "crashbot.db")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is missing.")
if not PUBLIC_URL:
    raise RuntimeError("RENDER_EXTERNAL_URL is missing. Deploy this app as a Render Web Service.")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance REAL NOT NULL DEFAULT 1000,
            stop_loss REAL NOT NULL DEFAULT 100,
            take_profit REAL NOT NULL DEFAULT 100
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS rounds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stake REAL NOT NULL,
            target REAL NOT NULL,
            crash REAL NOT NULL,
            result TEXT NOT NULL,
            pnl REAL NOT NULL,
            created_at TEXT NOT NULL
        )""")

def ensure_user(user_id):
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (user_id,))

def get_user(user_id):
    ensure_user(user_id)
    with db() as conn:
        return conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user.id)
    await update.message.reply_text(
        "🎮 স্বাগতম Complete Crash Demo Bot-এ!\n\n"
        "এটি শুধু ডেমো হিসাব, রেকর্ড ও ক্যালকুলেটর—Crash ফলাফল পূর্বাভাস দেয় না, "
        "কোনো betting account-এ যুক্ত হয় না এবং স্বয়ংক্রিয় বাজি ধরে না।\n\n"
        "কমান্ড দেখতে /help লিখুন।"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📘 কমান্ড তালিকা\n"
        "/balance — ডেমো ব্যালেন্স\n"
        "/plan STAKE TARGET — সম্ভাব্য ডেমো লাভ/ক্ষতি হিসাব\n"
        "/record STAKE TARGET CRASH — রাউন্ডের ফল রেকর্ড\n"
        "/history — শেষ ১০টি রাউন্ড\n"
        "/stats — মোট পরিসংখ্যান\n"
        "/compound PERCENT — ব্যালেন্সের শতাংশ হিসাব\n"
        "/nextstake — আগের রেকর্ড অনুযায়ী ডেমো পরামর্শ\n"
        "/limits STOPLOSS TAKEPROFIT — সীমা সেট\n"
        "/risk — ঝুঁকি সংক্রান্ত তথ্য\n\n"
        "উদাহরণ: /plan 10 2\nউদাহরণ: /record 10 2 2.4"
    )

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = get_user(update.effective_user.id)
    await update.message.reply_text(f"💰 ডেমো ব্যালেন্স: {u['balance']:.2f}")

async def plan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        stake, target = map(float, context.args)
        if stake <= 0 or target <= 1:
            raise ValueError()
        await update.message.reply_text(
            f"🧮 ডেমো হিসাব\nস্টেক: {stake:.2f}\nটার্গেট: {target:.2f}x\n"
            f"টার্গেটে পৌঁছালে লাভ: {stake*(target-1):.2f}\n"
            f"টার্গেটের আগে ক্র্যাশ হলে ক্ষতি: {stake:.2f}\n"
            "এটি কেবল গাণিতিক হিসাব; ফলাফল অনুমান করে না।"
        )
    except Exception:
        await update.message.reply_text("ব্যবহার: /plan STAKE TARGET\nউদাহরণ: /plan 10 2")

async def record(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        stake, target, crash = map(float, context.args)
        if stake <= 0 or target <= 1 or crash < 1:
            raise ValueError()
        uid = update.effective_user.id
        u = get_user(uid)
        won = crash >= target
        pnl = stake * (target - 1) if won else -stake
        new_balance = u["balance"] + pnl
        result = "WIN" if won else "LOSS"
        with db() as conn:
            conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_balance, uid))
            conn.execute(
                "INSERT INTO rounds(user_id,stake,target,crash,result,pnl,created_at) VALUES(?,?,?,?,?,?,?)",
                (uid, stake, target, crash, result, pnl, datetime.now(timezone.utc).isoformat())
            )
        await update.message.reply_text(
            f"{'🟢 জয়' if won else '🔴 ক্ষতি'} — ডেমো রেকর্ড\n"
            f"Crash: {crash:.2f}x | Target: {target:.2f}x\n"
            f"পরিবর্তন: {pnl:+.2f}\nনতুন ডেমো ব্যালেন্স: {new_balance:.2f}"
        )
    except Exception:
        await update.message.reply_text("ব্যবহার: /record STAKE TARGET CRASH\nউদাহরণ: /record 10 2 2.4")

async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM rounds WHERE user_id=? ORDER BY id DESC LIMIT 10",
            (update.effective_user.id,)
        ).fetchall()
    if not rows:
        await update.message.reply_text("এখনো কোনো রাউন্ড রেকর্ড করা হয়নি।")
        return
    lines = ["🧾 শেষ ১০টি ডেমো রেকর্ড:"]
    for r in rows:
        lines.append(f"#{r['id']} {r['result']} | stake {r['stake']:.2f} | target {r['target']:.2f}x | crash {r['crash']:.2f}x | {r['pnl']:+.2f}")
    await update.message.reply_text("\n".join(lines))

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with db() as conn:
        r = conn.execute(
            "SELECT COUNT(*) n, SUM(CASE WHEN result='WIN' THEN 1 ELSE 0 END) w, "
            "SUM(CASE WHEN result='LOSS' THEN 1 ELSE 0 END) l, COALESCE(SUM(pnl),0) pnl "
            "FROM rounds WHERE user_id=?", (update.effective_user.id,)
        ).fetchone()
    await update.message.reply_text(
        f"📊 ডেমো পরিসংখ্যান\nমোট রাউন্ড: {r['n']}\nজয়: {r['w'] or 0}\n"
        f"ক্ষতি: {r['l'] or 0}\nনিট পরিবর্তন: {r['pnl']:+.2f}"
    )

async def compound(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        pct = float(context.args[0])
        if not 0 < pct <= 100:
            raise ValueError()
        u = get_user(update.effective_user.id)
        amount = u["balance"] * pct / 100
        await update.message.reply_text(f"🧮 ব্যালেন্সের {pct:g}% = {amount:.2f} (শুধু ডেমো হিসাব)")
    except Exception:
        await update.message.reply_text("ব্যবহার: /compound PERCENT\nউদাহরণ: /compound 3")

async def nextstake(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = get_user(uid)
    with db() as conn:
        last = conn.execute("SELECT result, stake FROM rounds WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    suggestion = min(1.0, max(0.0, u["balance"] * 0.01))
    note = "আগের ফলের ওপর ভিত্তি করে পরের ফল অনুমান করা যায় না।"
    if last:
        note += f"\nসর্বশেষ রেকর্ড: {last['result']} (স্টেক {last['stake']:.2f})।"
    await update.message.reply_text(f"ℹ️ নিরাপদ ডেমো নোট\n১% ব্যালেন্সের উদাহরণ: {suggestion:.2f}\n{note}\nএটি বাজির সুপারিশ নয়।")

async def limits(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        sl, tp = map(float, context.args)
        if sl <= 0 or tp <= 0:
            raise ValueError()
        with db() as conn:
            conn.execute("UPDATE users SET stop_loss=?, take_profit=? WHERE user_id=?",
                         (sl, tp, update.effective_user.id))
        await update.message.reply_text(f"সীমা সংরক্ষিত: Stop-loss {sl:.2f}, Take-profit {tp:.2f} (শুধু ডেমো ট্র্যাকিং)")
    except Exception:
        await update.message.reply_text("ব্যবহার: /limits STOPLOSS TAKEPROFIT\nউদাহরণ: /limits 10 15")

async def risk(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "⚠️ ঝুঁকি তথ্য\nCrash গেমের ফল অনিশ্চিত। আগের ফল পরের ফল নিশ্চিত করে না।\n"
        "এই বট কোনো signal/prediction দেয় না, স্বয়ংক্রিয় betting করে না এবং লাভের নিশ্চয়তা দেয় না। "
        "শুধু ডেমো হিসাব ও হাতে দেওয়া ফল সংরক্ষণ করে।"
    )

def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("balance", balance))
    app.add_handler(CommandHandler("plan", plan))
    app.add_handler(CommandHandler("record", record))
    app.add_handler(CommandHandler("history", history))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("compound", compound))
    app.add_handler(CommandHandler("nextstake", nextstake))
    app.add_handler(CommandHandler("limits", limits))
    app.add_handler(CommandHandler("risk", risk))

    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path="telegram",
        webhook_url=f"{PUBLIC_URL}/telegram",
        secret_token=WEBHOOK_SECRET,
        drop_pending_updates=True,
    )

if __name__ == "__main__":
    main()
