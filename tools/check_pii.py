#!/usr/bin/env python3
"""Check the current commit and tracked files for likely personal data.

This is a guardrail, not a guarantee. It catches the common cases that have
caused accidental leaks in this project: a real name or address in Git
metadata, personal email addresses, phone numbers, public IPs, and tracked
credential files.

Run from the repository root:

    python tools/check_pii.py

Exit code 0 means no issue was found. Exit code 1 means something needs
attention. The script prints the file and line, but redacts the value.
"""

from __future__ import annotations

import ipaddress
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALLOWED_COMMIT_NAMES = {
    "quefep-bmgo",
    "github-actions[bot]",
    "dependabot[bot]",
}
ALLOWED_COMMIT_EMAILS = {
    "319049357+quefep-bmgo@users.noreply.github.com",
    "github-actions[bot]@users.noreply.github.com",
    "49699333+dependabot[bot]@users.noreply.github.com",
}
ALLOWED_EMAIL_DOMAINS = (
    "example.com",
    "example.org",
    "example.net",
    "users.noreply.github.com",
    "rongnav.com",
)
ALLOWED_EMAIL_SUFFIXES = (".example", ".test", ".invalid", ".localhost")
SENSITIVE_FILENAMES = (".env", ".sessions.json")
SENSITIVE_SUFFIXES = (".pem", ".key", ".pcap")
SKIP_FILES = {"tools/check_pii.py"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{3,4}[\s.-]\d{3,4}(?!\w)"
)
IPV4_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
SECRET_MARKERS = (
    "gho_",
    "ghp_",
    "github_pat_",
    "AKIA",
    "-----BEGIN PRIVATE KEY-----",
    "-----BEGIN RSA PRIVATE KEY-----",
)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def redact_email(value: str) -> str:
    domain = value.rsplit("@", 1)[-1]
    return f"<email at {domain}>"


def redact_line(line: str) -> str:
    redacted = EMAIL_RE.sub(lambda match: redact_email(match.group(0)), line)
    redacted = IPV4_RE.sub("<ip>", redacted)
    redacted = PHONE_RE.sub("<phone>", redacted)
    return redacted[:160]


def check_git_identity() -> list[str]:
    issues: list[str] = []
    try:
        fields = git("log", "-1", "--format=%an%n%ae%n%cn%n%ce").splitlines()
    except subprocess.CalledProcessError:
        return ["could not read the current commit"]

    labels = ("author name", "author email", "committer name", "committer email")
    for label, value in zip(labels, fields):
        if "name" in label and value not in ALLOWED_COMMIT_NAMES:
            issues.append(f"git {label}: not an allowed project identity")
        if "email" in label and value not in ALLOWED_COMMIT_EMAILS:
            issues.append(f"git {label}: not an allowed noreply address")
    return issues


def email_is_allowed(value: str) -> bool:
    domain = value.rsplit("@", 1)[-1].lower()
    for allowed in ALLOWED_EMAIL_DOMAINS:
        if domain == allowed or domain.endswith("." + allowed):
            return True
    return any(domain.endswith(suffix) for suffix in ALLOWED_EMAIL_SUFFIXES)


def ip_is_allowed(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return True
    return not address.is_global


def scan_text(path: Path, text: str) -> list[str]:
    issues: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if any(marker in line for marker in SECRET_MARKERS):
            issues.append(f"{path}:{number}: possible credential marker: {redact_line(line)}")
        for match in EMAIL_RE.finditer(line):
            if not email_is_allowed(match.group(0)):
                issues.append(f"{path}:{number}: personal-looking email: {redact_email(match.group(0))}")
        for match in IPV4_RE.finditer(line):
            if not ip_is_allowed(match.group(0)):
                issues.append(f"{path}:{number}: public IPv4 address: {redact_line(line)}")
        for match in PHONE_RE.finditer(line):
            if sum(ch.isdigit() for ch in match.group(0)) >= 10:
                issues.append(f"{path}:{number}: phone-like number: {redact_line(line)}")
    return issues


def check_files() -> list[str]:
    issues: list[str] = []
    tracked = git("ls-files", "-z").split("\0")
    for raw in tracked:
        if not raw:
            continue
        path = ROOT / raw
        name = path.name
        if raw in SKIP_FILES:
            continue
        if name in SENSITIVE_FILENAMES or path.suffix.lower() in SENSITIVE_SUFFIXES:
            issues.append(f"{raw}: credential or capture file is tracked")
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" in data:
            continue
        issues.extend(scan_text(path.relative_to(ROOT), data.decode("utf-8", errors="replace")))
    return issues


def check_local_denylist() -> list[str]:
    """Allow a gitignored .pii-denylist with project-specific terms."""
    path = ROOT / ".pii-denylist"
    if not path.exists():
        return []
    terms = [
        term.strip()
        for term in path.read_text(encoding="utf-8").splitlines()
        if term.strip() and not term.lstrip().startswith("#")
    ]
    if not terms:
        return []
    issues: list[str] = []
    tracked = git("ls-files", "-z").split("\0")
    for raw in tracked:
        if not raw:
            continue
        data_path = ROOT / raw
        try:
            text = data_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if any(term.casefold() in line.casefold() for term in terms):
                issues.append(f"{raw}:{number}: matched a local denylist term")
    return issues


def main() -> int:
    issues = check_git_identity() + check_files() + check_local_denylist()
    if not issues:
        print("PII check passed")
        return 0
    print("PII check failed:")
    for issue in dict.fromkeys(issues):
        print(f"- {issue}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
