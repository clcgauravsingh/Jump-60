# Jump-60
Take your shot at 60 , pick it

Automatic Telegram BUY alerts for the **Bottom Jump Protected SL** strategy on NSE stocks (daily data).

## Strategy rules
- `bottom` = lowest LOW of the last 500 daily bars
- `entryLevel` = bottom x 1.60 (60% jump)
- **BUY** when close crosses above `entryLevel` (close > entryLevel today and close <= entryLevel yesterday)
- Initial SL = `entryLevel`
- Trailing SL = `max(entryLevel, peak high since entry - bottom)`

## Setup
1. Create a Telegram bot with @BotFather and copy the token.
2. Message your bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` to find your chat id.
3. GitHub: Settings -> Secrets and variables -> Actions -> add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
4. Actions tab -> Daily NSE Scan -> Run workflow to test.

Local test: `pip install -r requirements.txt` then `python main.py --dry-run`

Not financial advice. Data comes from Yahoo Finance and may have gaps.
