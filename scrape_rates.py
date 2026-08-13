#!/usr/bin/env python3
"""Pull remittance comparison rates from Sendrater and print to terminal."""

from __future__ import annotations

import argparse
import re
import sys
import time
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

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})


@dataclass(frozen=True)
class Country:
    code: str
    name: str

    @property
    def slug(self) -> str:
        return f"{self.code}-{self.name.replace(' ', '-')}"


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


def parse_select_countries(soup: BeautifulSoup, select_id: str) -> list[Country]:
    select = soup.select_one(f"#{select_id}")
    if not select:
        return []
    seen: set[str] = set()
    countries: list[Country] = []
    for option in select.find_all("option"):
        code = (option.get("value") or "").strip()
        name = option.get_text(strip=True)
        if not code or not name or code in seen:
            continue
        seen.add(code)
        countries.append(Country(code=code, name=name))
    return countries


def parse_quotes(html: str) -> list[Quote]:
    soup = BeautifulSoup(html, "html.parser")
    quotes: list[Quote] = []
    seen: set[tuple[str, str, str]] = set()

    # Desktop rows only — mobile duplicates the same providers.
    for row in soup.select(
        "div.transaction-item.d-none.d-lg-block, div.transaction-title.d-none.d-lg-block"
    ):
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
    resp = SESSION.get(url, params=params, timeout=30)
    resp.raise_for_status()
    return resp.text


def discover_matrix(seed_source: str, seed_destination: str, amount: float) -> tuple[list[Country], list[Country]]:
    """Load one page and read the From/To country dropdowns."""
    html = fetch(seed_source, seed_destination, amount)
    soup = BeautifulSoup(html, "html.parser")
    sources = parse_select_countries(soup, "source")
    destinations = parse_select_countries(soup, "destination")
    if not sources or not destinations:
        raise RuntimeError("Could not discover source/destination country lists from Sendrater")
    return sources, destinations


def print_table(quotes: list[Quote], amount: float, corridor: str) -> None:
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

    print(f"Sendrater  |  {corridor}  |  amount={amount}")
    print(f"source: {BASE}")
    print()
    print(fmt(headers))
    print(fmt(tuple("-" * w for w in widths)))
    for row in rows:
        print(fmt(row))
    print()
    print(f"{len(quotes)} providers")
    print()


def run_single(source: str, destination: str, amount: float, currency: str, label: str) -> int:
    html = fetch(source, destination, amount, currency)
    quotes = parse_quotes(html)
    if not quotes:
        print(f"No quotes for {label} (amount={amount})", file=sys.stderr)
        return 0
    print_table(quotes, amount, label)
    return len(quotes)


def run_all(amount: float, currency: str, delay: float) -> None:
    seed_source, seed_destination = CORRIDORS["usa-nga"]
    sources, destinations = discover_matrix(seed_source, seed_destination, amount)

    pairs = [
        (src, dst)
        for src in sources
        for dst in destinations
        if src.code != dst.code
    ]
    total = len(pairs)
    print(
        f"Discovered {len(sources)} send countries × {len(destinations)} destinations "
        f"= {total} corridors (amount={amount})",
        flush=True,
    )
    print("This can take a while. Ctrl+C to stop.\n", flush=True)

    with_data = 0
    empty = 0
    errors = 0
    provider_hits = 0

    for i, (src, dst) in enumerate(pairs, 1):
        label = f"{src.code}→{dst.code}"
        print(f"[{i}/{total}] {label} ({src.name} → {dst.name})", flush=True)
        try:
            html = fetch(src.slug, dst.slug, amount, currency)
            quotes = parse_quotes(html)
        except requests.RequestException as exc:
            errors += 1
            print(f"  error: {exc}", file=sys.stderr, flush=True)
        else:
            if quotes:
                with_data += 1
                provider_hits += len(quotes)
                print_table(quotes, amount, label)
            else:
                empty += 1
                print("  (no providers)", flush=True)

        if delay > 0 and i < total:
            time.sleep(delay)

    print("=" * 60)
    print(
        f"Done. corridors_with_data={with_data}  empty={empty}  "
        f"errors={errors}  provider_rows={provider_hits}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape Sendrater remittance quotes")
    parser.add_argument(
        "--corridor",
        default="usa-nga",
        choices=sorted(CORRIDORS),
        help="Single corridor key (default: usa-nga). Ignored when --all is set.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Scrape every send→receive country pair listed on Sendrater",
    )
    parser.add_argument("--amount", type=float, default=100.0, help="Send amount (default: 100)")
    parser.add_argument(
        "--currency",
        default="",
        help="Optional receive currency override (e.g. NGN)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.4,
        help="Seconds between corridor requests when using --all (default: 0.4)",
    )
    args = parser.parse_args()

    if args.all:
        run_all(args.amount, args.currency, args.delay)
        return

    source, destination = CORRIDORS[args.corridor]
    count = run_single(source, destination, args.amount, args.currency, args.corridor.upper())
    if count == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
