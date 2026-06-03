# BST Hyde Park Ticket Monitor

Monitors Ticketmaster and AXS resale/transfer listings for **BST Hyde Park (4 July 2026)** and sends a **Telegram** alert when at least **2 Gold Circle** tickets appear below **£178.45**.

## How it works

- Runs every **60 minutes** via GitHub Actions (free tier friendly)
- Uses **Playwright + Chromium** with stealth settings to scrape both platforms
- Deduplicates alerts with `state.json` (24h TTL per listing)
- Sends instant push notifications via **Telegram Bot API**

## Setup

### 1. Create a Telegram bot (2 minutes)

1. Open Telegram and message [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and follow the prompts
3. Copy the **bot token** (looks like `123456789:ABCdef...`)

### 2. Get your chat ID

1. Send any message to your new bot (e.g. `hola`)
2. Open in the browser (replace `TOKEN`):
   ```
   https://api.telegram.org/botTOKEN/getUpdates
   ```
3. Copy the `"chat":{"id":123456789}` value — that's your **chat ID**

### 3. Configure GitHub Secrets

In [your repo](https://github.com/victorvila92/bst-hyde-park-tickets): **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Value |
|--------|-------|
| `TELEGRAM_BOT_TOKEN` | Token from BotFather |
| `TELEGRAM_CHAT_ID` | Your numeric chat ID |

### 4. Push and run

```bash
git remote add origin https://github.com/victorvila92/bst-hyde-park-tickets.git
git push -u origin master
```

The workflow runs automatically every hour. You can also trigger it manually from **Actions → BST Ticket Monitor → Run workflow**.

## Local development

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
python -m playwright install chromium

copy .env.example .env
# Edit .env with your Telegram token and chat ID

python -m src.monitor --dry-run
python -m src.monitor
python -m src.monitor --headed   # visible browser for debugging
```

## Windows Task Scheduler fallback

If GitHub Actions gets blocked by Ticketmaster anti-bot:

1. Configure `.env` locally
2. Create a scheduled task that runs hourly:
   ```
   python -m src.monitor
   ```
3. Working directory: this repo folder

## Configuration

Environment variables (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_PRICE` | `178.45` | Alert threshold |
| `MIN_QUANTITY` | `2` | Minimum tickets required |
| `TELEGRAM_BOT_TOKEN` | — | Bot token from BotFather |
| `TELEGRAM_CHAT_ID` | — | Your Telegram chat ID |

## Files

- `src/monitor.py` — main orchestrator
- `src/scrapers/ticketmaster.py` — Ticketmaster scraper
- `src/scrapers/axs.py` — AXS scraper
- `src/notifier.py` — Telegram alerts
- `src/state.py` — deduplication state
- `.github/workflows/monitor.yml` — scheduled runner

## Cost

- GitHub Actions: free (~48 min/day at hourly runs)
- Telegram Bot API: free
- **Total: £0**
