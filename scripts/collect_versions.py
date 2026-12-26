#!/usr/bin/env python3
"""Collect runtime, browser and library versions into a small JSON file.

The script only uses the Python standard library so it can run in any CI job
(API, Newman, UI, BDD or report-build) before or after installing project
dependencies. Missing tools are skipped rather than failing the job.

Examples:
  python3 scripts/collect_versions.py --output reports/newman/versions.json --node --newman
  python3 scripts/collect_versions.py --browser chrome --output reports/versions-chrome.json
  python3 scripts/collect_versions.py --allure-version 2.46.2 --output public/software/build.json
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

# Display labels for pinned packages from requirements.txt.
PACKAGE_LABELS = {
    "pytest": "pytest",
    "pytest-xdist": "pytest-xdist",
    "pytest-html": "pytest-html",
    "pytest-rerunfailures": "pytest-rerunfailures",
    "allure-pytest": "allure-pytest",
    "pytest-bdd": "pytest-bdd",
    "selenium": "Selenium",
    "requests": "requests",
    "jsonschema": "jsonschema",
    "python-dotenv": "python-dotenv",
    "Faker": "Faker",
}

PREFERRED_ORDER = [
    "Python",
    "OS",
    "Allure CLI",
    "Java",
    "Chrome",
    "Firefox",
    "Node.js",
    "Newman",
    "newman-reporter-htmlextra",
    "pytest",
    "pytest-xdist",
    "pytest-html",
    "pytest-rerunfailures",
    "allure-pytest",
    "pytest-bdd",
    "Selenium",
    "requests",
    "jsonschema",
    "python-dotenv",
    "Faker",
]


def run_cmd(args: list[str], timeout: int = 15) -> str:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    output = (proc.stdout or proc.stderr or "").strip()
    return output.splitlines()[0].strip() if output else ""


def read_requirements() -> dict[str, str]:
    """Return {package_name: pinned_version} from requirements.txt."""
    req = REPO_ROOT / "requirements.txt"
    pins: dict[str, str] = {}
    try:
        lines = req.read_text(encoding="utf-8").splitlines()
    except OSError:
        return pins
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)\s*==\s*([^\s;]+)", line)
        if match:
            pins[match.group(1)] = match.group(2)
    return pins


def installed_version(dist_name: str) -> str | None:
    try:
        from importlib import metadata

        return metadata.version(dist_name)
    except Exception:  # noqa: BLE001 - metadata can raise several error types
        return None


def package_versions() -> dict[str, str]:
    pins = read_requirements()
    versions: dict[str, str] = {}
    for dist_name, label in PACKAGE_LABELS.items():
        version = installed_version(dist_name) or pins.get(dist_name)
        if version:
            versions[label] = version
    # Include any extra pinned package not in the label map.
    for name, version in pins.items():
        if name in PACKAGE_LABELS:
            continue
        versions.setdefault(name, version)
    return versions


def os_version() -> str:
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.platform()


def java_version() -> str | None:
    if not shutil.which("java"):
        return None
    first_line = run_cmd(["java", "-version"])
    if not first_line:
        return None
    match = re.search(r'version\s+"([^"]+)"', first_line)
    if match:
        return match.group(1)
    # e.g. "openjdk 17.0.15 2026-04-21"
    parts = first_line.split()
    return parts[1] if len(parts) > 1 else first_line


def browser_version(browser: str) -> str | None:
    candidates: list[str]
    if browser == "firefox":
        candidates = ["firefox", "firefox-esr"]
    else:
        candidates = [
            "google-chrome",
            "google-chrome-stable",
            "chrome",
            "chromium",
            "chromium-browser",
        ]
    for candidate in candidates:
        path = shutil.which(candidate)
        if not path:
            continue
        version = run_cmd([path, "--version"])
        if version:
            return version
    return None


def node_version() -> str | None:
    if not shutil.which("node"):
        return None
    return run_cmd(["node", "--version"]).lstrip("v") or None


def newman_version() -> str | None:
    if not shutil.which("newman"):
        return None
    return run_cmd(["newman", "--version"]) or None


def npm_global_version(package: str) -> str | None:
    if not shutil.which("npm"):
        return None
    try:
        proc = subprocess.run(
            ["npm", "ls", "-g", "--depth=0", "--json"],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    # npm prints multi-line JSON (and may prepend warnings); slice from first '{'.
    raw = proc.stdout or ""
    start = raw.find("{")
    if start == -1:
        return None
    try:
        data: Any = json.loads(raw[start:])
    except json.JSONDecodeError:
        return None
    deps = data.get("dependencies") if isinstance(data, dict) else None
    info = deps.get(package) if isinstance(deps, dict) else None
    if isinstance(info, dict):
        version = info.get("version")
        if version:
            return str(version)
    return None


def merged_versions_from_dir(directory: Path | None) -> dict[str, str]:
    """Load ``*versions*.json`` files produced by the other CI jobs.

    Test jobs upload small files such as ``versions-ui-chrome.json`` or
    ``versions-newman.json`` so the report-build job can display the exact
    browser / Node / Newman versions that executed the tests even though those
    tools are not installed in the report job itself.
    """
    merged: dict[str, str] = {}
    if not directory or not directory.is_dir():
        return merged
    for path in sorted(directory.rglob("*versions*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        for key, value in data.items():
            if isinstance(key, str) and value not in (None, ""):
                merged.setdefault(key, str(value))
    return merged


def collect(
    browser: str | None,
    with_node: bool,
    with_newman: bool,
    allure_version: str | None,
    merge_dir: Path | None = None,
) -> dict[str, str]:
    versions: dict[str, str] = {
        "Python": platform.python_version(),
        "OS": os_version(),
    }
    java = java_version()
    if java:
        versions["Java"] = java
    if allure_version:
        versions["Allure CLI"] = allure_version
    if browser:
        detected = browser_version(browser)
        if detected:
            versions["Chrome" if browser == "chrome" else "Firefox"] = detected
    if with_node:
        node = node_version()
        if node:
            versions["Node.js"] = node
    if with_newman:
        newman = newman_version()
        if newman:
            versions["Newman"] = newman
        extra = npm_global_version("newman-reporter-htmlextra")
        if extra:
            versions["newman-reporter-htmlextra"] = extra
    versions.update(package_versions())

    combined = merged_versions_from_dir(merge_dir)
    combined.update(versions)

    ordered: dict[str, str] = {}
    for key in PREFERRED_ORDER:
        if key in combined:
            ordered[key] = combined[key]
    for key, value in combined.items():
        if key not in ordered:
            ordered[key] = value
    return ordered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", choices=("chrome", "firefox"), default=None)
    parser.add_argument("--node", action="store_true", help="Detect Node.js version")
    parser.add_argument("--newman", action="store_true", help="Detect Newman versions")
    parser.add_argument("--allure-version", default=None)
    parser.add_argument(
        "--merge-dir",
        type=Path,
        default=None,
        help="Merge *versions*.json files produced by test jobs under this directory",
    )
    args = parser.parse_args(argv)

    versions = collect(
        browser=args.browser,
        with_node=args.node,
        with_newman=args.newman,
        allure_version=args.allure_version,
        merge_dir=args.merge_dir,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(versions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote software versions to {args.output}:")
    for name, version in versions.items():
        print(f"  - {name}: {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
