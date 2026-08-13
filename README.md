# Sendrater Scraper

Pull remittance comparison rates from [Sendrater](https://www.sendrater.com) and print them in the terminal (provider, rate, fee, amount received, wait time).

## Requirements

- Python 3.10+
- Network access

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

## Run

```bash
# USD → NGN, $100 (default)
python scrape_rates.py

# Custom amount
python scrape_rates.py --amount 500

# Other single corridors
python scrape_rates.py --corridor gbr-nga --amount 500
python scrape_rates.py --corridor can-nga --amount 200

# Every send → receive country pair Sendrater lists
python scrape_rates.py --all --amount 100
```

`--all` discovers the From/To country dropdowns on Sendrater, then requests each pair (skipping same-country). That is roughly **11 × 100 ≈ 1,000** pages, so expect many empty corridors and a long run. Use `--delay` to slow requests if needed. Ctrl+C stops cleanly enough mid-run.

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
```

## Notes

- Data comes from Sendrater’s comparison pages, not directly from each provider’s API.
- Rates can lag the live app quote; confirm in-app before sending money.
- Rank by **Receives**, not the headline rate alone (fees matter).
- Sendrater is country-corridor based (not a full ISO currency matrix). Many pairs return no providers.
