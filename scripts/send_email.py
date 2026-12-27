#!/usr/bin/env python3
"""Send a short HTML summary email after CI runs (skips cleanly if secrets aren't set)."""

from __future__ import annotations

import html
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path


def _read_allure_counts(public_dir: Path) -> dict[str, int] | None:
    summary_file = public_dir / "allure" / "widgets" / "summary.json"
    if not summary_file.is_file():
        return None
    try:
        stats = json.loads(summary_file.read_text(encoding="utf-8")).get("statistic", {})
        return {
            "total": int(stats.get("total", 0)),
            "passed": int(stats.get("passed", 0)),
            "failed": int(stats.get("failed", 0)) + int(stats.get("broken", 0)),
            "skipped": int(stats.get("skipped", 0)),
        }
    except (OSError, json.JSONDecodeError, ValueError):
        return None


def _build_html(
    overall: str,
    job_results: dict[str, str],
    counts: dict[str, int] | None,
    pages_url: str,
    run_url: str,
) -> str:
    color = "#16a34a" if overall == "PASSED" else "#dc2626"
    event = html.escape(os.getenv("GITHUB_EVENT_NAME", "manual"))
    ref = html.escape(os.getenv("GITHUB_REF_NAME", "main"))
    run_num = html.escape(os.getenv("GITHUB_RUN_NUMBER", "local"))

    rows = "".join(
        f"<tr><td style='padding:6px 10px;border:1px solid #cbd5e1;'>{html.escape(k)}</td>"
        f"<td style='padding:6px 10px;border:1px solid #cbd5e1;font-weight:600;'>{html.escape(v)}</td></tr>"
        for k, v in job_results.items()
    )

    count_html = ""
    if counts and counts["total"] > 0:
        pct = round((counts["passed"] / counts["total"]) * 100, 1)
        count_html = (
            f"<p style='font-size:14px;'><b>Allure Summary:</b> "
            f"{counts['passed']}/{counts['total']} passed ({pct}%) · "
            f"{counts['failed']} failed · {counts['skipped']} skipped</p>"
        )

    allure_link = pages_url.rstrip("/") + "/allure/" if pages_url else ""
    buttons = ""
    if allure_link:
        buttons += (
            f"<a href='{html.escape(allure_link)}' "
            "style='background:#0f766e;color:#fff;padding:8px 14px;border-radius:5px;"
            "text-decoration:none;font-weight:bold;margin-right:8px;'>Open Allure Report</a>"
        )
    if run_url:
        buttons += (
            f"<a href='{html.escape(run_url)}' "
            "style='background:#334155;color:#fff;padding:8px 14px;border-radius:5px;"
            "text-decoration:none;font-weight:bold;'>View CI Logs</a>"
        )

    return f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;color:#0f172a;">
      <h2 style="color:{color};margin-bottom:4px;">QA Pipeline {overall} — Run #{run_num}</h2>
      <p style="margin-top:0;color:#475569;">Trigger: <b>{event}</b> · Branch: <code>{ref}</code></p>
      {count_html}
      <table style="border-collapse:collapse;width:100%;font-size:13px;margin:10px 0 16px;">
        <tr style="background:#0f172a;color:#fff;">
          <th align="left" style="padding:6px 10px;">Job</th>
          <th align="left" style="padding:6px 10px;">Status</th>
        </tr>
        {rows}
      </table>
      <p>{buttons}</p>
    </div>
    """


def main() -> None:
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    mail_to = os.getenv("MAIL_TO", "").strip()

    if not (username and password and mail_to):
        print("SMTP_USERNAME, SMTP_PASSWORD, or MAIL_TO not configured — skipping email.")
        return

    host = os.getenv("SMTP_HOST", "").strip() or "smtp.gmail.com"
    port = int(os.getenv("SMTP_PORT", "").strip() or "465")
    mail_from = os.getenv("MAIL_FROM", "").strip() or username
    prefix = os.getenv("MAIL_SUBJECT_PREFIX", "").strip() or "[QA]"
    pages_url = os.getenv("PAGES_BASE_URL", "").strip()
    server_url = os.getenv("GITHUB_SERVER_URL", "https://github.com")
    repo = os.getenv("GITHUB_REPOSITORY", "")
    run_id = os.getenv("GITHUB_RUN_ID", "")
    run_url = f"{server_url}/{repo}/actions/runs/{run_id}" if repo and run_id else ""

    raw_needs = os.getenv("NEEDS_JSON", "{}")
    try:
        needs = json.loads(raw_needs)
    except json.JSONDecodeError:
        needs = {}
    job_results = {name: str(info.get("result", "unknown")) for name, info in needs.items()}
    overall = "FAILED" if any(r in {"failure", "cancelled"} for r in job_results.values()) else "PASSED"

    counts = _read_allure_counts(Path("public"))
    subject = f"{prefix} {overall} — {os.getenv('GITHUB_EVENT_NAME', 'ci')} (#{os.getenv('GITHUB_RUN_NUMBER', 'local')})"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = ", ".join(addr.strip() for addr in mail_to.split(",") if addr.strip())
    msg.set_content(f"QA Pipeline {overall}. Jobs: {job_results}. Report: {pages_url}")
    msg.add_alternative(_build_html(overall, job_results, counts, pages_url, run_url), subtype="html")

    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20) as smtp:
            smtp.login(username, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(username, password)
            smtp.send_message(msg)

    print(f"Sent QA summary email to {msg['To']} ({subject}).")


if __name__ == "__main__":
    main()
