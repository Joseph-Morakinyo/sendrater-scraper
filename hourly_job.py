#!/usr/bin/env python3
"""Hourly job: fill the Rate Scraper workbook from Sendrater and email it via Gmail SMTP."""

from __future__ import annotations

import os
import smtplib
import sys
import traceback
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv

from benchmark_sheet import TEMPLATE, build, directions_in_sheet

ROOT = Path(__file__).resolve().parent
DEFAULT_AMOUNT = 100.0
DEFAULT_DELAY = 0.25


def env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None or value.strip() == "":
        raise RuntimeError(f"Missing required env var: {name}")
    return value.strip()


def recipients(mail_to: str) -> list[str]:
    addresses = [part.strip() for part in mail_to.split(",") if part.strip()]
    if not addresses:
        raise RuntimeError("MAIL_TO has no addresses")
    return addresses


def send_mail(
    *,
    subject: str,
    body: str,
    to_addrs: list[str],
    from_addr: str,
    app_password: str,
    attachment: Path | None = None,
) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = ", ".join(to_addrs)
    msg.set_content(body)

    if attachment is not None and attachment.exists():
        data = attachment.read_bytes()
        subtype = "csv" if attachment.suffix.lower() == ".csv" else "octet-stream"
        maintype = "text" if subtype == "csv" else "application"
        if attachment.suffix.lower() == ".xlsx":
            maintype = "application"
            subtype = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        msg.add_attachment(
            data,
            maintype=maintype,
            subtype=subtype,
            filename=attachment.name,
        )

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as smtp:
        smtp.starttls()
        smtp.login(from_addr, app_password)
        smtp.send_message(msg, to_addrs=to_addrs)


def run() -> int:
    load_dotenv(ROOT / ".env")

    amount = float(os.getenv("SCRAPE_AMOUNT", str(DEFAULT_AMOUNT)))
    delay = float(os.getenv("SCRAPE_DELAY", str(DEFAULT_DELAY)))
    gmail_user = env("GMAIL_USER")
    gmail_app_password = env("GMAIL_APP_PASSWORD")
    mail_to = recipients(env("MAIL_TO"))
    directions = directions_in_sheet(TEMPLATE)

    print(f"amount={amount:g}", flush=True)
    print(f"mail_to={', '.join(mail_to)}", flush=True)
    print(f"directions={len(directions)}", flush=True)
    for _, source, target in directions:
        print(f"  {source} -> {target}", flush=True)

    print(f"Starting benchmark sheet delay={delay}", flush=True)
    sheet_path, stats, filled = build(amount=amount, delay=delay)
    print(
        f"filled_cells={filled} directions_with_rates={stats['with_rates']} "
        f"empty={stats['empty']} errors={stats['errors']}",
        flush=True,
    )
    if filled == 0:
        raise RuntimeError("No rates were filled. Email not sent.")
    stamp = sheet_path.stem.removeprefix("rates-")
    sent_at = datetime.strptime(stamp, "%Y%m%d-%H%M%S")

    subject = f"Exchange rates — {sent_at.day} {sent_at.strftime('%b %Y, %H:%M')} UTC"
    body = (
        f"Rates for a send of {amount:g} are attached.\n"
        "\n"
        "A blank cell means that provider had no rate on that direction.\n"
    )

    send_mail(
        subject=subject,
        body=body,
        to_addrs=mail_to,
        from_addr=gmail_user,
        app_password=gmail_app_password,
        attachment=sheet_path,
    )
    print(f"Emailed {sheet_path} → {', '.join(mail_to)}", flush=True)
    return 0


def main() -> None:
    try:
        raise SystemExit(run())
    except Exception:
        tb = traceback.format_exc()
        print(tb, file=sys.stderr, flush=True)
        try:
            load_dotenv(ROOT / ".env")
            gmail_user = os.getenv("GMAIL_USER")
            gmail_app_password = os.getenv("GMAIL_APP_PASSWORD")
            mail_to = os.getenv("MAIL_TO")
            if gmail_user and gmail_app_password and mail_to:
                send_mail(
                    subject="Sendrater hourly job FAILED",
                    body=f"The hourly rates job failed.\n\n{tb}",
                    to_addrs=recipients(mail_to),
                    from_addr=gmail_user,
                    app_password=gmail_app_password,
                )
        except Exception as mail_exc:
            print(f"Also failed to send failure email: {mail_exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
