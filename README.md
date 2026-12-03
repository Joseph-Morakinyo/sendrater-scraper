# Sendrater Scraper

Pull remittance comparison rates from [Sendrater](https://www.sendrater.com) and print them in the terminal (provider, rate, fee, amount received, wait time).

Also supports an **hourly job** that fills an Excel workbook (`out/rates-*.xlsx`) with rates for every direction in `Rate Scraper format.xlsx` and emails it via Gmail SMTP.

## Requirements

- Python 3.10+
- Network access
- For the email job: a Gmail account with 2-Step Verification and an [App Password](https://myaccount.google.com/apppasswords)
- For the cron wrapper (`run_hourly.sh`): Linux with `flock` (part of `util-linux`, installed on most distros; not on macOS by default)

## Clone

```bash
# HTTPS (works without SSH keys)
git clone https://github.com/Morakinyo-Joseph/sendrater-scraper.git
# or SSH
git clone git@github.com:Morakinyo-Joseph/sendrater-scraper.git

cd sendrater-scraper
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create the virtual environment at `.venv` inside the project folder, as above: `run_hourly.sh` runs `.venv/bin/python` from there.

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

## Hourly email (Linux server or laptop + cron)

### 1. Build the workbook once (no email needed)

Check that scraping works before setting up Gmail:

```bash
source .venv/bin/activate
python benchmark_sheet.py --output out/test.xlsx
```

Options: `--amount` (default 100), `--delay` seconds between requests (default 0.25), `--output PATH` (default `out/rates-YYYYMMDD-HHMMSS.xlsx`, UTC time). It prints how many cells were filled; open the file to check it.

### 2. Configure Gmail

1. Enable 2-Step Verification on the Gmail account that will send the mail.
2. Create an [App Password](https://myaccount.google.com/apppasswords). Your normal Gmail password will not work.
3. Copy `.env.example` → `.env` and fill it in:

```bash
cp .env.example .env
nano .env
```

| Variable | Required | Meaning |
|----------|----------|---------|
| `GMAIL_USER` | yes | Gmail address that sends the email |
| `GMAIL_APP_PASSWORD` | yes | The 16-character App Password (spaces are fine) |
| `MAIL_TO` | yes | Recipient(s); separate several with commas: `a@x.com, b@y.com` |
| `SCRAPE_AMOUNT` | no | Send amount to quote (default 100) |
| `SCRAPE_DELAY` | no | Seconds between Sendrater requests (default 0.25) |

### 3. Run the full job once

```bash
source .venv/bin/activate
python hourly_job.py
```

The job requests every direction in `Rate Scraper format.xlsx`, writes `out/rates-YYYYMMDD-HHMMSS.xlsx`, and emails the workbook. A blank cell means Sendrater had no quote for that competitor. EUR is quoted as Germany. If no cells are filled, no email is sent and the run counts as failed. On any failure, a short failure email with the error is sent to `MAIL_TO`.

### 4. Schedule it with cron

Open your crontab:

```bash
crontab -e
```

Add this line, replacing the path with where you cloned the repo (run `pwd` inside the folder to get it):

```cron
0 * * * * /path/to/sendrater-scraper/run_hourly.sh
```

This runs at minute 0 of every hour in the machine's local time. `run_hourly.sh` works from any location, uses `.venv/bin/python`, and skips a run if the previous one is still going.

Log: `out/cron.log`. Each run logs the recipients, the send amount and every direction before any request goes out, then the result.

Optional: delete workbooks older than 7 days every night:

```cron
30 3 * * * find /path/to/sendrater-scraper/out -name 'rates-*.xlsx' -mtime +7 -delete
```

## Changing the workbook template

`Rate Scraper format.xlsx` controls what the hourly job fetches:

- **Directions** are read from column B, row 3 down, as `XXX to YYY` (e.g. `USD to NGN`). Supported currencies: USD, CAD, EUR, GBP, GHS, NGN. Any other currency stops the job with an error.
- **Competitor columns** are read from row 2, column C onward. These must all be present: LemFi, Pesa, Africhange, QuickCollect, TapTapSend, CadRemit, Revve, Zobo, Sendwave, Wise, Xe, Remitly. Other columns (such as "Other") are left blank.

To add a currency or competitor, update `CURRENCY_COUNTRY` or `KEEP_COMPETITORS` in `benchmark_sheet.py` as well.

## Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| `Missing required env var: GMAIL_USER` (or another) | `.env` is missing, or the variable is empty. It must be in the project folder. |
| `SMTPAuthenticationError` / `Username and Password not accepted` | Not using an App Password, or 2-Step Verification is off. |
| `No rates were filled. Email not sent.` | Sendrater returned nothing (site down, blocked, or its page layout changed). Try `python scrape_rates.py` to check one corridor. |
| `Missing template` / `Template is missing competitor columns` | `Rate Scraper format.xlsx` was moved, renamed or edited. See [Changing the workbook template](#changing-the-workbook-template). |
| Cron never runs | Check the path in `crontab -l`, that `run_hourly.sh` is executable (`chmod +x run_hourly.sh`), and look at `out/cron.log`. |
| `skip: previous run still active` in the log | The last run took more than an hour. Raise the cron interval or lower `SCRAPE_DELAY`. |

## Notes

- Data comes from Sendrater’s comparison pages, not directly from each provider’s API.
- Rates can lag the live app quote; confirm in-app before sending money.
- Rank by **Receives**, not the headline rate alone (fees matter).
- Sendrater is country-corridor based (not a full ISO currency matrix). Many pairs return no providers.
- Never commit `.env` (it is gitignored).
