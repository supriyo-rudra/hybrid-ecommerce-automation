#!/usr/bin/env python3
"""Email a QA run summary with the combined HTML reports attached.

The script is designed for the ``notify-email`` job in
``.github/workflows/ci.yml`` and only uses the Python standard library.

Required environment variables (normally GitHub Actions secrets):
  SMTP_USERNAME, SMTP_PASSWORD, MAIL_TO
Optional:
  SMTP_HOST (default: smtp.gmail.com)
  SMTP_PORT (default: 465 -> SMTPS; any other port uses STARTTLS)
  MAIL_FROM (default: SMTP_USERNAME)
  MAIL_SUBJECT_PREFIX (default: [QA])
  PAGES_BASE_URL (override; otherwise derived from GITHUB_REPOSITORY)

Run with ``--dry-run`` to render the email HTML locally without sending.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import smtplib
import ssl
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any

DEFAULT_SMTP_HOST = "smtp.gmail.com"
DEFAULT_SMTP_PORT = 465
DEFAULT_SUBJECT_PREFIX = "[QA]"
DEFAULT_MAX_ATTACHMENT_MB = 20.0

JOB_LABELS = {
    "api-pytest": "API Tests (Pytest)",
    "newman-api": "API Tests (Postman / Newman)",
    "ui-pytest": "UI & Hybrid E2E (Chrome + Firefox)",
    "bdd-pytest": "BDD Scenarios (pytest-bdd)",
    "build-report": "Build QA & Allure Report",
    "deploy-pages": "Deploy to GitHub Pages",
}
JOB_ORDER = tuple(JOB_LABELS)

SUITE_BADGES = {
    "success": ("#dcfce7", "#166534", "success"),
    "failure": ("#fee2e2", "#991b1b", "failure"),
    "cancelled": ("#fef3c7", "#92400e", "cancelled"),
    "skipped": ("#e2e8f0", "#334155", "skipped"),
}


# --------------------------------------------------------------------------- #
# Data collection helpers
# --------------------------------------------------------------------------- #
def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def human_duration(milliseconds: float | int | None) -> str:
    if not milliseconds and milliseconds != 0:
        return "n/a"
    seconds = int(milliseconds // 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes}m {seconds}s"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def default_pages_base(repo: str) -> str:
    owner, _, name = repo.partition("/")
    if not owner or not name:
        return ""
    owner_l, name_l = owner.lower(), name.lower()
    if name_l == f"{owner_l}.github.io":
        return f"https://{owner_l}.github.io/"
    return f"https://{owner_l}.github.io/{name_l}/"


def parse_needs(raw: str) -> list[dict[str, str]]:
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        return []

    suites: list[dict[str, str]] = []
    ordered_ids = [job_id for job_id in JOB_ORDER if job_id in data]
    ordered_ids += [job_id for job_id in data if job_id not in JOB_ORDER]
    for job_id in ordered_ids:
        info = data.get(job_id) or {}
        suites.append(
            {
                "id": job_id,
                "label": JOB_LABELS.get(job_id, job_id),
                "result": str(info.get("result", "unknown")),
            }
        )
    return suites


def build_context(public_dir: Path, env: dict[str, str], max_attachment_mb: float) -> dict[str, Any]:
    summary = read_json(public_dir / "allure" / "widgets" / "summary.json") or {}
    stats = summary.get("statistic") if isinstance(summary, dict) else None
    stats = stats if isinstance(stats, dict) else {}
    time_info = summary.get("time") if isinstance(summary, dict) else None
    time_info = time_info if isinstance(time_info, dict) else {}
    trend = read_json(public_dir / "allure" / "history" / "history-trend.json")
    trend = [item for item in trend if isinstance(item, dict)] if isinstance(trend, list) else []
    suites = parse_needs(env.get("NEEDS_JSON", ""))

    repo = env.get("GITHUB_REPOSITORY", "local/repo")
    server = env.get("GITHUB_SERVER_URL", "https://github.com")
    run_id = env.get("GITHUB_RUN_ID", "")
    run_url = f"{server}/{repo}/actions/runs/{run_id}" if run_id else ""
    pages_base = (env.get("PAGES_BASE_URL") or default_pages_base(repo)).rstrip("/")
    pages_base = f"{pages_base}/" if pages_base else ""

    failed_tests = int(stats.get("failed", 0) or 0) + int(stats.get("broken", 0) or 0)
    total_tests = int(stats.get("total", 0) or 0)
    failed_jobs = [
        suite
        for suite in suites
        if suite["result"] in ("failure", "cancelled")
    ]
    if not total_tests and not failed_jobs:
        overall = "no-results"
    elif failed_tests or failed_jobs:
        overall = "fail"
    else:
        overall = "pass"

    return {
        "repo": repo,
        "run_id": run_id,
        "run_number": env.get("GITHUB_RUN_NUMBER", "0"),
        "run_attempt": env.get("GITHUB_RUN_ATTEMPT", "1"),
        "workflow": env.get("GITHUB_WORKFLOW", "CI"),
        "event": env.get("GITHUB_EVENT_NAME", "manual"),
        "branch": env.get("GITHUB_REF_NAME", env.get("GITHUB_REF", "")),
        "sha": (env.get("GITHUB_SHA", "") or "")[:7],
        "actor": env.get("GITHUB_ACTOR", ""),
        "server": server,
        "run_url": run_url,
        "pages_url": pages_base,
        "allure_url": f"{pages_base}allure/" if pages_base else "",
        "summary": summary if isinstance(summary, dict) else {},
        "stats": stats,
        "time": time_info,
        "trend": trend[:7],
        "suites": suites,
        "failed_jobs": failed_jobs,
        "failed_tests": failed_tests,
        "total_tests": total_tests,
        "overall": overall,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "max_attachment_mb": max_attachment_mb,
    }


# --------------------------------------------------------------------------- #
# Email rendering
# --------------------------------------------------------------------------- #
def build_subject(ctx: dict[str, Any], prefix: str) -> str:
    stats = ctx["stats"]
    passed = int(stats.get("passed", 0) or 0)
    total = ctx["total_tests"]
    event = ctx["event"]
    run_label = f"Run #{ctx['run_number']} ({event})"
    prefix = prefix.strip()
    if ctx["overall"] == "pass":
        return f"{prefix} ✅ PASS - {passed}/{total} tests passed - {run_label}".strip()
    if ctx["overall"] == "fail":
        if ctx["failed_tests"]:
            detail = f"{ctx['failed_tests']} failed, {passed} passed"
        else:
            names = ", ".join(job["label"] for job in ctx["failed_jobs"]) or "pipeline job"
            detail = f"job failure: {names}"
        return f"{prefix} ❌ FAIL - {detail} - {run_label}".strip()
    return f"{prefix} ⚠️ NO TEST RESULTS - {run_label}".strip()


def _badge(result: str) -> str:
    bg, fg, label = SUITE_BADGES.get(result, ("#e2e8f0", "#334155", result))
    return (
        f'<span style="display:inline-block;padding:2px 10px;border-radius:999px;'
        f'background:{bg};color:{fg};font-size:12px;font-weight:700;">'
        f"{html.escape(label)}</span>"
    )


def _stat_cell(label: str, value: Any, color: str) -> str:
    return (
        '<td align="center" style="padding:10px 6px;border:1px solid #e2e8f0;'
        'border-radius:8px;background:#f8fafc;">'
        f'<div style="font-size:24px;font-weight:700;color:{color};">'
        f"{html.escape(str(value))}</div>"
        '<div style="font-size:11px;text-transform:uppercase;letter-spacing:.06em;'
        f'color:#64748b;margin-top:4px;">{html.escape(label)}</div></td>'
    )


def build_html(ctx: dict[str, Any], attachment: dict[str, Any] | None) -> str:
    stats = ctx["stats"]
    passed = int(stats.get("passed", 0) or 0)
    failed = int(stats.get("failed", 0) or 0)
    broken = int(stats.get("broken", 0) or 0)
    skipped = int(stats.get("skipped", 0) or 0)
    total = ctx["total_tests"]
    duration = human_duration(ctx["time"].get("duration"))

    if ctx["overall"] == "pass":
        header_bg, header_title = "#15803d", "✅ Pipeline PASSED"
    elif ctx["overall"] == "fail":
        header_bg, header_title = "#b91c1c", "❌ Pipeline FAILED"
    else:
        header_bg, header_title = "#b45309", "⚠️ No test results"

    def esc(value: Any) -> str:
        return html.escape(str(value if value is not None else ""))

    link = lambda url, text: (  # noqa: E731
        f'<a href="{esc(url)}" style="color:#0f766e;font-weight:600;">{esc(text)}</a>'
        if url
        else ""
    )

    # Summary cards
    cards = (
        _stat_cell("Total", total, "#0f172a")
        + _stat_cell("Passed", passed, "#15803d")
        + _stat_cell("Failed", failed, "#b91c1c")
        + _stat_cell("Broken", broken, "#b45309")
        + _stat_cell("Skipped", skipped, "#475569")
    )

    # Suite status table
    suite_rows = []
    for suite in ctx["suites"]:
        suite_rows.append(
            "<tr>"
            f'<td style="padding:7px 10px;border-bottom:1px solid #e2e8f0;">{esc(suite["label"])}</td>'
            f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #e2e8f0;">{_badge(suite["result"])}</td>'
            "</tr>"
        )
    suite_table = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="border-collapse:collapse;font-size:13px;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">'
        + "".join(suite_rows)
        + "</table>"
        if suite_rows
        else ""
    )

    # Last-7 trend table (newest first, as stored by Allure)
    trend_rows = []
    for idx, item in enumerate(ctx["trend"]):
        data = item.get("data") if isinstance(item.get("data"), dict) else {}
        build_order = item.get("buildOrder")
        label = item.get("reportName") or (f"Run #{build_order}" if build_order else None)
        if not label:
            label = "Current run" if idx == 0 else f"Previous run -{idx}"
        t_total = data.get("total", 0)
        t_failed = int(data.get("failed", 0) or 0) + int(data.get("broken", 0) or 0)
        t_color = "#b91c1c" if t_failed else "#15803d"
        weight = "font-weight:700;" if idx == 0 else ""
        trend_rows.append(
            "<tr>"
            f'<td style="padding:6px 10px;border-bottom:1px solid #e2e8f0;{weight}">{esc(label)}'
            + (" (current)" if idx == 0 and label != "Current run" else "")
            + "</td>"
            f'<td align="right" style="padding:6px 10px;border-bottom:1px solid #e2e8f0;">{esc(data.get("passed", 0))}</td>'
            f'<td align="right" style="padding:6px 10px;border-bottom:1px solid #e2e8f0;color:{t_color};{weight}">{esc(t_failed)}</td>'
            f'<td align="right" style="padding:6px 10px;border-bottom:1px solid #e2e8f0;">{esc(data.get("total", 0))}</td>'
            "</tr>"
        )
    trend_table = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="border-collapse:collapse;font-size:13px;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">'
        '<tr style="background:#f1f5f9;color:#475569;font-size:11px;text-transform:uppercase;letter-spacing:.05em;">'
        '<th align="left" style="padding:7px 10px;">Run</th>'
        '<th align="right" style="padding:7px 10px;">Passed</th>'
        '<th align="right" style="padding:7px 10px;">Failed</th>'
        '<th align="right" style="padding:7px 10px;">Total</th></tr>'
        + "".join(trend_rows)
        + "</table>"
        if trend_rows
        else ""
    )

    if attachment:
        if attachment.get("attached"):
            attachment_html = (
                f'<p style="margin:0;font-size:13px;color:#334155;">📎 Attached: '
                f'<strong>{esc(attachment["name"])}</strong> ({esc(attachment["size_mb"])} MB) '
                "— extract and open <code>index.html</code> or <code>allure/index.html</code>.</p>"
            )
        else:
            attachment_html = (
                f'<p style="margin:0;font-size:13px;color:#92400e;">📦 The report archive '
                f'({esc(attachment["size_mb"])} MB) exceeds the {esc(ctx["max_attachment_mb"])} MB '
                f'email attachment limit and was not attached. Download it from the '
                f"{link(ctx['run_url'], 'workflow run artifacts')}.</p>"
            )
    else:
        attachment_html = (
            '<p style="margin:0;font-size:13px;color:#92400e;">No combined report artifact '
            "was available for this run.</p>"
        )

    links = []
    if ctx["allure_url"]:
        links.append(link(ctx["allure_url"], "Allure Report (with last 7 runs history)"))
    if ctx["pages_url"]:
        links.append(link(ctx["pages_url"], "Reports Hub"))
    if ctx["run_url"]:
        links.append(link(ctx["run_url"], "GitHub Actions Run"))
        links.append(link(ctx["run_url"], "Artifacts / Logs"))
    links_html = "<br>".join(links) if links else "n/a"

    meta_bits = [f"Branch <code>{esc(ctx['branch'])}</code>"]
    if ctx["sha"]:
        meta_bits.append(f"Commit <code>{esc(ctx['sha'])}</code>")
    if ctx["actor"]:
        meta_bits.append(f"Triggered by <strong>{esc(ctx['actor'])}</strong>")
    meta_bits.append(f"Event <code>{esc(ctx['event'])}</code>")

    heading = lambda text: (  # noqa: E731
        '<h3 style="margin:22px 0 8px;font-size:14px;color:#0f172a;'
        f'letter-spacing:.02em;">{esc(text)}</h3>'
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(build_subject(ctx, DEFAULT_SUBJECT_PREFIX))}</title></head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="640" cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;background:#ffffff;border:1px solid #cbd5e1;border-radius:12px;overflow:hidden;">
<tr><td style="background:{header_bg};padding:20px 24px;color:#ffffff;">
<div style="font-size:20px;font-weight:700;">{esc(header_title)}</div>
<div style="font-size:13px;opacity:.92;margin-top:4px;">{esc(ctx['workflow'])} · Run #{esc(ctx['run_number'])}{' (attempt ' + esc(ctx['run_attempt']) + ')' if str(ctx['run_attempt']) != '1' else ''} · {esc(ctx['generated_at'])}</div>
</td></tr>
<tr><td style="padding:20px 24px;">
<p style="margin:0 0 14px;font-size:14px;">Repository <strong>{esc(ctx['repo'])}</strong> · {' · '.join(meta_bits)}</p>
{heading('Test Summary (Allure)')}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:separate;border-spacing:6px 0;"><tr>{cards}</tr></table>
<p style="margin:10px 0 0;font-size:12px;color:#64748b;">Allure duration: <strong>{esc(duration)}</strong>{' · Status: <strong>' + esc(ctx['summary'].get('status', 'n/a')) + '</strong>' if ctx['summary'] else ''}</p>
{heading('Pipeline Jobs') if suite_table else ''}
{suite_table}
{heading(f'Last {len(ctx["trend"])} Run(s) in Allure History') if trend_table else ''}
{trend_table}
{('<p style="margin:6px 0 0;font-size:12px;color:#64748b;">History is retained for the last 7 runs; the current run is added automatically.</p>') if trend_table else ''}
{heading('Reports & Logs')}
<p style="margin:0;font-size:13px;line-height:1.8;">{links_html}</p>
{heading('Attachments')}
{attachment_html}
</td></tr>
<tr><td style="padding:14px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:11px;color:#64748b;">
Automated notification from <strong>{esc(ctx['workflow'])}</strong> · {esc(ctx['server'])}/{esc(ctx['repo'])}
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def build_text(ctx: dict[str, Any], attachment: dict[str, Any] | None) -> str:
    stats = ctx["stats"]
    lines = [
        f"{ctx['workflow']} - Run #{ctx['run_number']} ({ctx['event']})",
        f"Repository: {ctx['repo']}",
        f"Branch: {ctx['branch']}  Commit: {ctx['sha']}  Triggered by: {ctx['actor']}",
        f"Status: {ctx['overall'].upper()}",
        "",
        "Tests (Allure):",
        f"  total={int(stats.get('total', 0) or 0)}, passed={int(stats.get('passed', 0) or 0)}, "
        f"failed={int(stats.get('failed', 0) or 0)}, broken={int(stats.get('broken', 0) or 0)}, "
        f"skipped={int(stats.get('skipped', 0) or 0)}",
        f"  duration={human_duration(ctx['time'].get('duration'))}",
    ]
    if ctx["suites"]:
        lines.append("")
        lines.append("Pipeline jobs:")
        for suite in ctx["suites"]:
            lines.append(f"  - {suite['label']}: {suite['result']}")
    if ctx["trend"]:
        lines.append("")
        lines.append(f"Last {len(ctx['trend'])} run(s) in Allure history (newest first):")
        for idx, item in enumerate(ctx["trend"]):
            data = item.get("data") if isinstance(item.get("data"), dict) else {}
            label = (
                item.get("reportName")
                or (f"Run #{item['buildOrder']}" if item.get("buildOrder") else None)
                or ("Current run" if idx == 0 else f"Previous run -{idx}")
            )
            failed = int(data.get("failed", 0) or 0) + int(data.get("broken", 0) or 0)
            lines.append(
                f"  - {label}: passed={data.get('passed', 0)}, failed={failed}, total={data.get('total', 0)}"
            )
    lines.append("")
    lines.append("Links:")
    if ctx["allure_url"]:
        lines.append(f"  Allure report: {ctx['allure_url']}")
    if ctx["pages_url"]:
        lines.append(f"  Reports hub:   {ctx['pages_url']}")
    if ctx["run_url"]:
        lines.append(f"  Workflow run:  {ctx['run_url']}")
    lines.append("")
    if attachment and attachment.get("attached"):
        lines.append(
            f"Attachment: {attachment['name']} ({attachment['size_mb']} MB) - "
            "extract and open index.html or allure/index.html"
        )
    elif attachment:
        lines.append(
            f"Report archive ({attachment['size_mb']} MB) exceeds the "
            f"{ctx['max_attachment_mb']} MB email attachment limit; download it from the workflow run artifacts."
        )
    else:
        lines.append("No combined report artifact was available for this run.")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Attachment + SMTP
# --------------------------------------------------------------------------- #
def build_report_archive(
    public_dir: Path, work_dir: Path, run_number: str, max_mb: float
) -> tuple[Path | None, dict[str, Any] | None]:
    if not public_dir.is_dir():
        return None, None
    files = [path for path in public_dir.rglob("*") if path.is_file()]
    if not files:
        return None, None

    safe_run = "".join(ch for ch in str(run_number) if ch.isalnum() or ch in "-_") or "local"
    archive = work_dir / f"qa-reports-run-{safe_run}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, path.relative_to(public_dir))

    size_mb = round(archive.stat().st_size / (1024 * 1024), 2)
    info = {
        "path": archive,
        "name": archive.name,
        "size_mb": size_mb,
        "attached": size_mb <= max_mb,
    }
    return archive, info


def send_message(
    message: EmailMessage,
    host: str,
    port: int,
    username: str,
    password: str,
    retries: int = 3,
    retry_delay: float = 5.0,
) -> None:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            context = ssl.create_default_context()
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=30, context=context) as smtp:
                    smtp.login(username, password)
                    smtp.send_message(message)
            else:
                with smtplib.SMTP(host, port, timeout=30) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=context)
                    smtp.ehlo()
                    smtp.login(username, password)
                    smtp.send_message(message)
            return
        except Exception as exc:  # noqa: BLE001 - retry any SMTP/connection error
            last_error = exc
            print(
                f"Email send attempt {attempt}/{retries} failed: {exc}",
                file=sys.stderr,
            )
            if attempt < retries:
                time.sleep(retry_delay)
    raise RuntimeError(f"Failed to send email after {retries} attempts: {last_error}")


def build_message(
    subject: str,
    sender: str,
    recipients: list[str],
    text_body: str,
    html_body: str,
    attachment_path: Path | None,
) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    if attachment_path is not None:
        message.add_attachment(
            attachment_path.read_bytes(),
            maintype="application",
            subtype="zip",
            filename=attachment_path.name,
        )
    return message


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--public-dir",
        type=Path,
        default=Path("public"),
        help="Directory containing the combined QA report (default: public)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Render the email to an HTML preview instead of sending it",
    )
    parser.add_argument(
        "--preview-out",
        type=Path,
        default=Path("qa_email_preview.html"),
        help="Path for the HTML preview when using --dry-run",
    )
    parser.add_argument(
        "--max-attachment-mb",
        type=float,
        default=DEFAULT_MAX_ATTACHMENT_MB,
        help=f"Skip attachment above this size in MB (default: {DEFAULT_MAX_ATTACHMENT_MB})",
    )
    args = parser.parse_args(argv)

    env = dict(os.environ)
    missing = [
        name
        for name in ("SMTP_USERNAME", "SMTP_PASSWORD", "MAIL_TO")
        if not env.get(name)
    ]
    if missing and not args.dry_run:
        print(
            "WARNING: Email secrets are not configured "
            f"({', '.join(missing)}); skipping email notification.",
            file=sys.stderr,
        )
        if env.get("GITHUB_ACTIONS") == "true":
            print(
                "::warning title=Email report skipped::Missing GitHub secrets: "
                f"{', '.join(missing)}. Configure SMTP_USERNAME, SMTP_PASSWORD and MAIL_TO to enable email reports."
            )
        return 0

    ctx = build_context(args.public_dir.resolve(), env, args.max_attachment_mb)
    prefix = env.get("MAIL_SUBJECT_PREFIX") or DEFAULT_SUBJECT_PREFIX
    subject = build_subject(ctx, prefix)

    work_dir = Path(tempfile.mkdtemp(prefix="qa-email-"))
    try:
        archive_path, attachment = build_report_archive(
            args.public_dir.resolve(), work_dir, ctx["run_number"], args.max_attachment_mb
        )
        attach_path = archive_path if attachment and attachment["attached"] else None
        html_body = build_html(ctx, attachment)
        text_body = build_text(ctx, attachment)

        if args.dry_run:
            args.preview_out.write_text(html_body, encoding="utf-8")
            print(f"[dry-run] Subject: {subject}")
            print(f"[dry-run] HTML preview written to {args.preview_out.resolve()}")
            if attachment:
                state = "would attach" if attachment["attached"] else "too large, would NOT attach"
                print(f"[dry-run] Archive {attachment['name']}: {attachment['size_mb']} MB ({state})")
            else:
                print("[dry-run] No report archive available")
            return 0

        username = env["SMTP_USERNAME"]
        password = env["SMTP_PASSWORD"]
        recipients = [
            addr.strip()
            for addr in env["MAIL_TO"].replace(";", ",").split(",")
            if addr.strip()
        ]
        if not recipients:
            print("ERROR: MAIL_TO does not contain any valid recipient.", file=sys.stderr)
            return 1
        sender = env.get("MAIL_FROM") or username
        host = env.get("SMTP_HOST") or DEFAULT_SMTP_HOST
        try:
            port = int(env.get("SMTP_PORT") or DEFAULT_SMTP_PORT)
        except ValueError:
            print(f"ERROR: Invalid SMTP_PORT={env.get('SMTP_PORT')!r}", file=sys.stderr)
            return 1

        message = build_message(subject, sender, recipients, text_body, html_body, attach_path)
        send_message(message, host, port, username, password)
        print(
            f"Email sent to {', '.join(recipients)} via {host}:{port} "
            f"(subject: {subject}; attachment: "
            f"{attach_path.name if attach_path else 'none'})"
        )
        return 0
    except Exception as exc:  # noqa: BLE001 - surface failure clearly in CI logs
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
