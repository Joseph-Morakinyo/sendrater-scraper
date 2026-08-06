#!/usr/bin/env python3
"""Pull remittance comparison rates from Sendrater and print to terminal."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

BASE = "https://www.sendrater.com"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

# URL slug pieces Sendrater expects: CODE-Country-Name
CORRIDORS = {
    "usa-nga": ("USA-United-States", "NGA-Nigeria"),
    "gbr-nga": ("GBR-United-Kingdom", "NGA-Nigeria"),
    "can-nga": ("CAN-Canada", "NGA-Nigeria"),
}


@dataclass
class Quote:
    provider: str
    remarks: str
    wait: str
    rate: str
    fee: str
    receives: str


def labeled_value(block, label: str) -> str:
    for span in block.select("span.text-muted"):
        if span.get_text(strip=True).lower() != label.lower():
            continue
        sibling = span.find_next_sibling("span")
        if sibling:
            return sibling.get_text(strip=True)
    return ""


def parse_quotes(html: str) -> list[Quote]:
    soup = BeautifulSoup(html, "html.parser")
    quotes: list[Quote] = []
    seen: set[tuple[str, str, str]] = set()

    # Desktop rows only — mobile duplicates the same providers.
    for row in soup.select("div.transaction-item.d-none.d-lg-block, div.transaction-title.d-none.d-lg-block"):
        link = row.select_one("a.btn-link")
        if not link:
            continue
        provider = link.get_text(strip=True)
        rate = labeled_value(row, "Rate")
        fee = labeled_value(row, "Fee")
        receives = labeled_value(row, "Receives")
        remarks = labeled_value(row, "Remarks")
        wait = labeled_value(row, "Wait")

        # Drop broken / same-currency placeholder rows (e.g. rate "$1.00").
        if not rate or re.fullmatch(r"\$[\d,.]+", rate):
            continue
        if not receives or re.fullmatch(r"\$[\d,.]+", receives):
            continue

        key = (provider, rate, receives)
        if key in seen:
            continue
        seen.add(key)

        quotes.append(
            Quote(
                provider=provider,
                remarks=remarks,
                wait=wait,
                rate=rate,
                fee=fee,
                receives=receives,
            )
        )

    return quotes


def fetch(source: str, destination: str, amount: float, currency: str = "") -> str:
    url = f"{BASE}/market-rates/{source}/{destination}"
    params = {"amount": amount, "currency": currency}
    resp = requests.get(
        url,
        params=params,
        headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.text


def print_table(quotes: list[Quote], amount: float, corridor: str) -> None:
    if not quotes:
        print("No quotes parsed. Site markup may have changed.", file=sys.stderr)
        sys.exit(1)

    headers = ("#", "Provider", "Rate", "Fee", "Receives", "Wait")
    rows = [
        (
            str(i),
            q.provider,
            q.rate,
            q.fee or "—",
            q.receives,
            q.wait or "—",
        )
        for i, q in enumerate(quotes, 1)
    ]

    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt(row: tuple[str, ...]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row))

    print(f"Sendrater  |  {corridor.upper()}  |  amount={amount}")
    print(f"source: {BASE}")
    print()
    print(fmt(headers))
    print(fmt(tuple("-" * w for w in widths)))
    for row in rows:
        print(fmt(row))
    print()
    print(f"{len(quotes)} providers")


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape Sendrater remittance quotes")
    parser.add_argument(
        "--corridor",
        default="usa-nga",
        choices=sorted(CORRIDORS),
        help="Corridor key (default: usa-nga)",
    )
    parser.add_argument("--amount", type=float, default=100.0, help="Send amount (default: 100)")
    parser.add_argument(
        "--currency",
        default="",
        help="Optional receive currency override (e.g. NGN)",
    )
    args = parser.parse_args()

    source, destination = CORRIDORS[args.corridor]
    html = fetch(source, destination, args.amount, args.currency)
    quotes = parse_quotes(html)
    print_table(quotes, args.amount, args.corridor)


if __name__ == "__main__":
    main()
