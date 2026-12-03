#!/usr/bin/env python3
"""Fill Rate Scraper format.xlsx from Sendrater quotes and write a workbook."""

from __future__ import annotations

import argparse
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from copy import copy

from openpyxl import load_workbook
from openpyxl.styles import PatternFill

from scrape_rates import Country, fetch, parse_quotes, rate_number

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "Rate Scraper format.xlsx"
OUT_DIR = ROOT / "out"

# Competitor columns filled from Sendrater when a matching quote exists.
# Other stays on the sheet but is never auto-filled.
KEEP_COMPETITORS = (
    "LemFi",
    "Pesa",
    "Africhange",
    "QuickCollect",
    "TapTapSend",
    "CadRemit",
    "Revve",
    "Zobo",
    "Sendwave",
    "Wise",
    "Xe",
    "Remitly",
)

# Sendrater quotes countries. EUR has no single country; Germany is the euro send country they list.
CURRENCY_COUNTRY = {
    "USD": Country("USA", "United States"),
    "CAD": Country("CAN", "Canada"),
    "EUR": Country("DEU", "Germany"),
    "GBP": Country("GBR", "United Kingdom"),
    "GHS": Country("GHA", "Ghana"),
    "NGN": Country("NGA", "Nigeria"),
}


def directions_in_sheet(template: Path) -> list[tuple[int, str, str]]:
    """Return (row, source_currency, target_currency) for each 'X to Y' label in column B."""
    workbook = load_workbook(template, data_only=True)
    sheet = workbook.active
    found: list[tuple[int, str, str]] = []
    for row in range(3, sheet.max_row + 1):
        label = sheet.cell(row, 2).value
        if not label or " to " not in str(label):
            continue
        source, _, target = str(label).strip().partition(" to ")
        source, target = source.strip().upper(), target.strip().upper()
        if source not in CURRENCY_COUNTRY or target not in CURRENCY_COUNTRY:
            raise RuntimeError(f"Template row {row} has unknown currencies: {label}")
        found.append((row, source, target))
    if not found:
        raise RuntimeError("Template has no 'X to Y' direction rows")
    return found


def provider_columns(template: Path) -> dict[str, int]:
    """Map kept provider name (lowercase) to column index in the template."""
    keep = {name.lower() for name in KEEP_COMPETITORS}
    workbook = load_workbook(template, data_only=True)
    sheet = workbook.active
    columns: dict[str, int] = {}
    for col in range(3, sheet.max_column + 1):
        name = sheet.cell(2, col).value
        if not name:
            continue
        label = str(name).strip()
        if label.lower() not in keep:
            continue
        columns[label.lower()] = col
    missing = keep - set(columns)
    if missing:
        raise RuntimeError(f"Template is missing competitor columns: {sorted(missing)}")
    return columns


def collect_direction_rates(
    directions: list[tuple[int, str, str]],
    amount: float,
    delay: float,
) -> tuple[dict[tuple[str, str], dict[str, float]], dict[str, int]]:
    """Fetch each direction once. Value is provider-name-lower → numeric rate."""
    quotes_by_direction: dict[tuple[str, str], dict[str, float]] = {}
    stats = {"directions": len(directions), "with_rates": 0, "empty": 0, "errors": 0, "cells": 0}

    # Unique corridors only; the sheet lists each direction once.
    seen: set[tuple[str, str]] = set()
    ordered: list[tuple[str, str]] = []
    for _, source, target in directions:
        key = (source, target)
        if key not in seen:
            seen.add(key)
            ordered.append(key)

    total = len(ordered)
    for index, (source, target) in enumerate(ordered, 1):
        src = CURRENCY_COUNTRY[source]
        dst = CURRENCY_COUNTRY[target]
        label = f"{source}→{target}"
        print(f"[{index}/{total}] {label} ({src.name} → {dst.name})", flush=True)
        try:
            html = fetch(src.slug, dst.slug, amount)
            quotes = parse_quotes(html)
        except requests.RequestException as exc:
            stats["errors"] += 1
            quotes_by_direction[(source, target)] = {}
            print(f"  error: {exc}", flush=True)
        else:
            keep = {name.lower() for name in KEEP_COMPETITORS}
            rates: dict[str, float] = {}
            for quote in quotes:
                key = quote.provider.lower()
                if key not in keep:
                    continue
                number = rate_number(quote.rate)
                if number is None or number == 0:
                    continue
                rates.setdefault(key, number)
            quotes_by_direction[(source, target)] = rates
            if rates:
                stats["with_rates"] += 1
                print(f"  {len(rates)} competitors: {', '.join(sorted(rates))}", flush=True)
            else:
                stats["empty"] += 1
                print("  (no competitors)", flush=True)
        if delay > 0 and index < total:
            time.sleep(delay)

    stats["cells"] = sum(len(rates) for rates in quotes_by_direction.values())
    return quotes_by_direction, stats


def write_workbook(
    template: Path,
    destination: Path,
    directions: list[tuple[int, str, str]],
    columns: dict[str, int],
    quotes_by_direction: dict[tuple[str, str], dict[str, float]],
) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(template, destination)
    workbook = load_workbook(destination)
    sheet = workbook.active
    header_fill = PatternFill(fill_type="solid", fgColor="FFFFFFFF")
    for row in (1, 2):
        for col in range(1, sheet.max_column + 1):
            cell = sheet.cell(row, col)
            if cell.value is None:
                continue
            font = copy(cell.font)
            font.color = "FF000000"
            font.bold = True
            cell.font = font
            if row == 2:
                cell.fill = header_fill
    filled = 0
    for row, source, target in directions:
        rates = quotes_by_direction.get((source, target), {})
        for provider, number in rates.items():
            column = columns.get(provider)
            if column is None:
                continue
            cell = sheet.cell(row, column, number)
            cell.number_format = "#,##0.00"
            filled += 1

    workbook.save(destination)
    return filled


def build(amount: float = 100.0, delay: float = 0.25, destination: Path | None = None) -> tuple[Path, dict[str, int], int]:
    if not TEMPLATE.exists():
        raise FileNotFoundError(f"Missing template: {TEMPLATE}")
    directions = directions_in_sheet(TEMPLATE)
    columns = provider_columns(TEMPLATE)
    quotes, stats = collect_direction_rates(directions, amount, delay)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = destination or (OUT_DIR / f"rates-{stamp}.xlsx")
    filled = write_workbook(TEMPLATE, path, directions, columns, quotes)
    stats["filled_cells"] = filled
    return path, stats, filled


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the Rate Scraper workbook from Sendrater")
    parser.add_argument("--amount", type=float, default=100.0)
    parser.add_argument("--delay", type=float, default=0.25)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    path, stats, filled = build(args.amount, args.delay, args.output)
    print(
        f"Wrote {path}  filled_cells={filled}  "
        f"directions_with_rates={stats['with_rates']}  empty={stats['empty']}  errors={stats['errors']}"
    )


if __name__ == "__main__":
    main()
