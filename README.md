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

# Other corridors
python scrape_rates.py --corridor gbr-nga --amount 500
python scrape_rates.py --corridor can-nga --amount 200
```

### Corridors

| Flag | Route |
|------|--------|
| `usa-nga` | United States → Nigeria (default) |
| `gbr-nga` | United Kingdom → Nigeria |
| `can-nga` | Canada → Nigeria |

### Options

```text
--corridor   usa-nga | gbr-nga | can-nga
--amount     send amount (default: 100)
--currency   optional receive-currency override (e.g. NGN)
```

## Notes

- Data comes from Sendrater’s comparison pages, not directly from each provider’s API.
- Rates can lag the live app quote; confirm in-app before sending money.
- Rank by **Receives**, not the headline rate alone (fees matter).
