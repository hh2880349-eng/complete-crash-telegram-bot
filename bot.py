import os
import sqlite3
from datetime import datetime, date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TOKEN = os.getenv("BOT_TOKEN")
DB_PATH = os.getenv("DB_PATH", "crash_bot.db")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, balance REAL NOT NULL DEFAULT 100.0,
        stop_loss REAL NOT NULL DEFAULT 20.0, take_profit REAL NOT NULL DEFAULT 20.0,
        compound_pct REAL NOT NULL DEFAULT 5.0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS rounds (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL, stake REAL NOT NULL, target REAL NOT NULL,
        crash REAL NOT NULL, pnl REAL NOT NULL
    )""")
    conn.commit()
    return conn

def ensure_user(user_id):
    conn = db()
    conn.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (user_id,))
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return row

def money(x):
    return f"{x:.2f}"

def daily_totals(user_id):
    conn = db()
    row = conn.execute(
        "SELECT COALESCE(SUM(pnl),0) AS pnl, COUNT(*) AS n FROM rounds "
        "WHERE user_id=? AND date(created_at)=date('now','localtime')",
        (user_id,)
    ).fetchone()
    conn.close()
    return float(row["pnl"]), int(row["n"])

def limit_status(user_id):
    u = ensure_user(user_id)
    pnl, _ = daily_totals(user_id)
    if pnl <= -abs(u["stop_loss"]):
        return "STOP LOSS reached"
    if pnl >= abs(u["take_profit"]):
        return "TAKE PROFIT reached"
    return "Within configured daily limits"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user.id)
    keyboard = [
        [InlineKeyboardButton("💰 Balance", callback_data="balance"),
         InlineKeyboardButton("📊 Stats", callback_data="stats")],
        [InlineKeyboardButton("🧮 Plan a round", callback_data="plan"),
         InlineKeyboardButton("⚙️ Risk settings", callback_data="risk")]
    ]
    await update.message.reply_text(
        "🎮 COMPLETE CRASH BOT\\n\\n"
        "Demo tracker ও calculator প্রস্তুত। এটি Crash ফলাফল predict করে না "
        "এবং কোনো real-money bet place করে না।\\n\\n"
        "কমান্ড দেখতে /help লিখুন।",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = (
        "📚 COMMANDS\\n"
        "/balance — বর্তমান demo balance\\n"
        "/plan STAKE TARGET — stake/cashout হিসাব\\n"
        "/record STAKE TARGET CRASH — একটি round record\\n"
        "/history — শেষ 10টি round\\n"
        "/stats — win/loss ও P/L summary\\n"
        "/compound PERCENT — compounding rate সেট\\n"
        "/nextstake — balance অনুযায়ী stake estimate\\n"
        "/limits STOPLOSS TAKEPROFIT — দৈনিক সীমা সেট\\n"
        "/risk — risk settings ও daily status\\n"
        "/help — এই তালিকা\\n\\n"
        "উদাহরণ: /record 2 2 2.5\\n"
        "অর্থ: stake 2, target 2x, crash result 2.5x।"
    )
    await update.message.reply_text(msg)

async def balance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = ensure_user(update.effective_user.id)
    pnl, n = daily_totals(update.effective_user.id)
    await update.message.reply_text(
        f"💰 Demo balance: ${money(u['balance'])}\\n"
        f"আজকের round: {n}\\nআজকের P/L: ${money(pnl)}"
    )

async def plan_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_user(update.effective_user.id)
    if len(context.args) != 2:
        await update.message.reply_text("ব্যবহার: /plan STAKE TARGET\\nউদাহরণ: /plan 2 1.8")
        return
    try:
        stake, target = map(float, context.args)
        if stake <= 0 or target <= 1:
            raise ValueError()
    except ValueError:
        await update.message.reply_text("Stake অবশ্যই 0-এর বেশি এবং target 1x-এর বেশি হতে হবে।")
        return
    profit = stake * (target - 1)
    await update.message.reply_text(
        f"🧮 ROUND PLAN (demo)\\nStake: ${money(stake)}\\n"
        f"Target cashout: {target:.2f}x\\n"
        f"সম্ভাব্য gross profit: ${money(profit)}\\n"
        f"Target-এর আগে crash হলে সম্ভাব্য loss: ${money(stake)}\\n"
        "এটি কেবল হিসাব; জয়ের সম্ভাবনা বা ফলাফলের পূর্বাভাস নয়।"
    )

async def record_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = ensure_user(uid)
    if len(context.args) != 3:
        await update.message.reply_text("ব্যবহার: /record STAKE TARGET CRASH\\nউদাহরণ: /record 2 1.8 2.4")
        return
    try:
        stake, target, crash = map(float, context.args)
        if stake <= 0 or target <= 1 or crash <= 0 or stake > u["balance"]:
            raise ValueError()
    except ValueError:
        await update.message.reply_text("ইনপুট ভুল। Stake balance-এর বেশি হতে পারবে না; সব সংখ্যা সঠিক দিন।")
        return

    # Simplified crash-game accounting: target reached if crash >= target.
    pnl = stake * (target - 1) if crash >= target else -stake
    new_balance = max(0.0, float(u["balance"]) + pnl)
    conn = db()
    conn.execute("UPDATE users SET balance=? WHERE user_id=?", (new_balance, uid))
    conn.execute(
        "INSERT INTO rounds(user_id,created_at,stake,target,crash,pnl) VALUES (?,?,?,?,?,?)",
        (uid, datetime.now().isoformat(timespec="seconds"), stake, target, crash, pnl)
    )
    conn.commit()
    conn.close()
    daily_pnl, _ = daily_totals(uid)
    result = "WIN (demo)" if pnl > 0 else "LOSS (demo)" if pnl < 0 else "BREAK EVEN"
    await update.message.reply_text(
        f"🧾 ROUND RECORDED — {result}\\n"
        f"Crash: {crash:.2f}x | Target: {target:.2f}x\\n"
        f"Round P/L: ${money(pnl)}\\n"
        f"New demo balance: ${money(new_balance)}\\n"
        f"Today's P/L: ${money(daily_pnl)}\\n"
        f"Risk status: {limit_status(uid)}"
    )

async def history_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ensure_user(uid)
    conn = db()
    rows = conn.execute(
        "SELECT * FROM rounds WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)
    ).fetchall()
    conn.close()
    if not rows:
        await update.message.reply_text("এখনো কোনো round record করা হয়নি।")
        return
    lines = ["📜 LAST 10 ROUNDS"]
    for r in rows:
        lines.append(
            f"#{r['id']} | stake ${money(r['stake'])} | target {r['target']:.2f}x "
            f"| crash {r['crash']:.2f}x | P/L ${money(r['pnl'])}"
        )
    await update.message.reply_text("\\n".join(lines))

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = ensure_user(uid)
    conn = db()
    r = conn.execute(
        "SELECT COUNT(*) n, SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END) wins, "
        "SUM(CASE WHEN pnl<0 THEN 1 ELSE 0 END) losses, COALESCE(SUM(pnl),0) pnl "
        "FROM rounds WHERE user_id=?", (uid,)
    ).fetchone()
    conn.close()
    wins, losses = int(r["wins"] or 0), int(r["losses"] or 0)
    total = int(r["n"] or 0)
    rate = (wins / total * 100) if total else 0
    await update.message.reply_text(
        f"📊 ALL-TIME STATS\\nRounds: {total}\\nWins: {wins}\\nLosses: {losses}\\n"
        f"Win rate: {rate:.1f}%\\nNet P/L: ${money(float(r['pnl']))}\\n"
        f"Demo balance: ${money(u['balance'])}"
    )

async def compound_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    u = ensure_user(uid)
    if len(context.args) != 1:
        await update.message.reply_text("ব্যবহার: /compound PERCENT\\nউদাহরণ: /compound 3")
        return
    try:
        pct = float(context.args[0])
        if pct < 0 or pct > 20:
            raise ValueError()
    except ValueError:
        await update.message.reply_text("0 থেকে 20-এর মধ্যে percentage দিন।")
        return
    conn = db()
    conn.execute("UPDATE users SET compound_pct=? WHERE user_id=?", (pct, uid))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"Compounding rate সেট হয়েছে: {pct:.2f}%")

async def nextstake_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = ensure_user(update.effective_user.id)
    stake = float(u["balance"]) * float(u["compound_pct"]) / 100
    await update.message.reply_text(
        f"🧮 Suggested demo stake: ${money(stake)} "
        f"({u['compound_pct']:.2f}% of demo balance)\\n"
        "এটি কোনো betting recommendation নয়। হারানোর সামর্থ্যের বাইরে ঝুঁকি নেবেন না।"
    )

async def limits_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ensure_user(uid)
    if len(context.args) != 2:
        await update.message.reply_text("ব্যবহার: /limits STOPLOSS TAKEPROFIT\\nউদাহরণ: /limits 10 15")
        return
    try:
        sl, tp = map(float, context.args)
        if sl <= 0 or tp <= 0:
            raise ValueError()
    except ValueError:
        await update.message.reply_text("দুটি সীমাই 0-এর বেশি হতে হবে।")
        return
    conn = db()
    conn.execute("UPDATE users SET stop_loss=?, take_profit=? WHERE user_id=?", (sl, tp, uid))
    conn.commit()
    conn.close()
    await update.message.reply_text(f"Daily stop loss: ${money(sl)}\\nDaily take profit: ${money(tp)}")

async def risk_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = ensure_user(update.effective_user.id)
    pnl, n = daily_totals(update.effective_user.id)
    await update.message.reply_text(
        f"🛡️ RISK SETTINGS\\nDaily stop loss: ${money(u['stop_loss'])}\\n"
        f"Daily take profit: ${money(u['take_profit'])}\\n"
        f"Compounding rate: {u['compound_pct']:.2f}%\\n"
        f"Today's rounds: {n}\\nToday's P/L: ${money(pnl)}\\n"
        f"Status: {limit_status(update.effective_user.id)}\\n\\n"
        "এই সীমাগুলো সতর্কবার্তা/ট্র্যাকিংয়ের জন্য; এগুলো কোনো গেম বা বাজি স্বয়ংক্রিয়ভাবে বন্ধ করে না।"
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "balance":
        u = ensure_user(q.from_user.id)
        await q.message.reply_text(f"Demo balance: ${money(u['balance'])}")
    elif q.data == "stats":
        fake_update = update
        uid = q.from_user.id
        conn = db()
        r = conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(pnl),0) pnl FROM rounds WHERE user_id=?", (uid,)
        ).fetchone()
        conn.close()
        await q.message.reply_text(f"Rounds: {r['n']} | Net P/L: ${money(float(r['pnl']))}")
    elif q.data == "plan":
        await q.message.reply_text("হিসাব: /plan STAKE TARGET\nউদাহরণ: /plan 2 1.8")
    elif q.data == "risk":
        u = ensure_user(q.from_user.id)
        await q.message.reply_text(
            f"Stop loss ${money(u['stop_loss'])} | Take profit ${money(u['take_profit'])}\\n"
            f"Compounding {u['compound_pct']:.2f}%"
        )

def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing. Add your Telegram bot token securely.")
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("balance", balance_cmd))
    app.add_handler(CommandHandler("plan", plan_cmd))
    app.add_handler(CommandHandler("record", record_cmd))
    app.add_handler(CommandHandler("history", history_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("compound", compound_cmd))
    app.add_handler(CommandHandler("nextstake", nextstake_cmd))
    app.add_handler(CommandHandler("limits", limits_cmd))
    app.add_handler(CommandHandler("risk", risk_cmd))
    app.add_handler(CallbackQueryHandler(buttons))
    print("Crash assistant bot is running (demo tracker only).")
    app.run_polling()

if __name__ == "__main__":
    main()
