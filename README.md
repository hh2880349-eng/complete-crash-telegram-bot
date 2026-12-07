# Complete Crash Telegram Bot (Demo Assistant)

This is a Telegram bot for demo bookkeeping and calculations. It does **not** predict crash outcomes, place bets, connect to gambling accounts, or guarantee profit.

## Features
- Demo balance and round ledger (SQLite)
- Stake / target cashout calculator
- Manual round recording
- Win/loss history and statistics
- Compounding percentage calculator
- Daily stop-loss / take-profit tracking alerts

## Deploy
1. Create a Telegram bot with `@BotFather` and copy its token.
2. Create a GitHub repository and upload these files.
3. Deploy as a background worker on a Python hosting provider (for example Render).
4. Add environment variable `BOT_TOKEN` in the hosting dashboard. Never commit the token to GitHub.
5. Start the worker.

## Commands
- `/start`
- `/help`
- `/balance`
- `/plan 2 1.8`
- `/record 2 1.8 2.4`
- `/history`
- `/stats`
- `/compound 3`
- `/nextstake`
- `/limits 10 15`
- `/risk`

The `/record STAKE TARGET CRASH` command records a historical/demo outcome. If crash multiplier >= target, it books stake × (target − 1) as demo profit; otherwise it books a loss equal to stake. Actual games may have different rules, fees, rounding, or payout handling.

## Important
Daily limits only display warnings; they cannot stop gambling activity on an external site. Use only demo credits for testing. Do not use this as a predictor or betting instruction.
