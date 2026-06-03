# BST Hyde Park Ticket Monitor

Monitors Ticketmaster and AXS resale/transfer listings for **BST Hyde Park (4 July 2026)** and sends an email when at least **2 Gold Circle** tickets appear below **£178.45**.

## How it works

- Runs every **60 minutes** via GitHub Actions (free tier friendly)
- Uses **Playwright + Chromium** with stealth settings to scrape both platforms
- Deduplicates alerts with `state.json` (24h TTL per listing)
- Sends HTML email alerts through **Gmail SMTP**

## Setup

### 1. Create a Gmail App Password

1. Enable 2FA on your Google account
2. Go to [Google App Passwords](https://myaccount.google.com/apppasswords)
3. Create a password for "Mail"

### 2. Configure GitHub Secrets

In your repo: **Settings → Secrets and variables → Actions**

| Secret | Value |
|--------|-------|
| `GMAIL_APP_PASSWORD` | Your 16-character app password |
| `RECIPIENT_EMAIL` | `viko.victor88@gmail.com` |

### 3. Push to GitHub

The workflow runs automatically every hour. You can also trigger it manually from **Actions → BST Ticket Monitor → Run workflow**.

## Local development

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
python -m playwright install chromium

copy .env.example .env
# Edit .env with your Gmail app password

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
| `GMAIL_USER` | `viko.victor88@gmail.com` | Sender Gmail account |
| `RECIPIENT_EMAIL` | same as above | Alert recipient |

## Files

- `src/monitor.py` — main orchestrator
- `src/scrapers/ticketmaster.py` — Ticketmaster scraper
- `src/scrapers/axs.py` — AXS scraper
- `src/notifier.py` — email alerts
- `src/state.py` — deduplication state
- `.github/workflows/monitor.yml` — scheduled runner

## Cost

- GitHub Actions: free (~48 min/day at hourly runs)
- Gmail SMTP: free
- **Total: £0**
