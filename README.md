# Sendrater Scraper

Pull remittance comparison rates from [Sendrater](https://www.sendrater.com) and print them in the terminal (provider, rate, fee, amount received, wait time).

Also supports an **hourly VPS job** that scrapes every corridor, writes a CSV, and emails it via Gmail SMTP.

## Requirements

- Python 3.10+
- Network access
- For email job: Gmail account with [App Password](https://myaccount.google.com/apppasswords) (2FA required)

## Clone

```bash
git clone git@github.com:Morakinyo-Joseph/sendrater-scraper.git
cd sendrater-scraper
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run (manual)

```bash
# USD → NGN, $100 (default)
python scrape_rates.py

# Custom amount
python scrape_rates.py --amount 500

# Other single corridors
python scrape_rates.py --corridor gbr-nga --amount 500
python scrape_rates.py --corridor can-nga --amount 200

# Every send → receive country pair
python scrape_rates.py --all --amount 100

# Same sweep, write flat CSV
python scrape_rates.py --all --amount 100 --csv out/rates.csv
```

`--all` discovers the From/To country dropdowns on Sendrater, then requests each pair (skipping same-country). That is roughly **10 × 100 ≈ 1,000** pages, so expect many empty corridors and a long run. Use `--delay` to slow requests if needed. Ctrl+C stops mid-run.

### Corridors

| Flag | Route |
|------|--------|
| `usa-nga` | United States → Nigeria (default) |
| `gbr-nga` | United Kingdom → Nigeria |
| `can-nga` | Canada → Nigeria |

### Options

```text
--corridor   usa-nga | gbr-nga | can-nga   (single corridor; ignored with --all)
--all        scrape every send→receive country pair
--amount     send amount (default: 100)
--currency   optional receive-currency override (e.g. NGN)
--delay      seconds between --all requests (default: 0.4)
--csv PATH   with --all: write flat CSV (quieter output)
```

CSV columns:

`timestamp, from_code, from_name, to_code, to_name, provider, rate, fee, receives, wait, amount`

## Hourly email (bare VPS + cron)

### 1. Configure Gmail

1. Enable 2-Step Verification on the Gmail account.
2. Create an [App Password](https://myaccount.google.com/apppasswords).
3. Copy `.env.example` → `.env` and fill in:

```bash
cp .env.example .env
nano .env
```

```env
GMAIL_USER=you@gmail.com
GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx
MAIL_TO=you@gmail.com
SCRAPE_AMOUNT=100
SCRAPE_DELAY=0.25
```

### 2. Smoke-test the job once

```bash
source .venv/bin/activate
python hourly_job.py
```

The job requests every direction in `Rate Scraper format.xlsx` (both ways), writes `out/rates-YYYYMMDD-HHMMSS.xlsx`, and emails the workbook. Competitor columns: LemFi, Pesa, Africhange, QuickCollect, TapTapSend, CadRemit, Revve, Zobo, Sendwave, Wise, Xe, Remitly, Other. Other stays blank. A blank cell means Sendrater had no quote for that competitor. EUR is quoted as Germany. On failure, a short failure email is attempted.

### 3. Cron (hourly, this laptop)

Runs at minute 0 of every hour in local time. The log lists the recipient, the send amount, and every direction before any request goes out. A second run will not start if the previous one is still going. If zero cells are filled, the email is not sent.

```cron
0 * * * * /home/candace/Documents/Folake/run_hourly.sh
```

Log: `out/cron.log`

Keep last N workbooks manually or with a cleanup cron if disk matters:

```cron
30 3 * * * find /path/to/sendrater-scraper/out -name 'rates-*.xlsx' -mtime +7 -delete
```

## Notes

- Data comes from Sendrater’s comparison pages, not directly from each provider’s API.
- Rates can lag the live app quote; confirm in-app before sending money.
- Rank by **Receives**, not the headline rate alone (fees matter).
- Sendrater is country-corridor based (not a full ISO currency matrix). Many pairs return no providers.
- Never commit `.env` (it is gitignored).
