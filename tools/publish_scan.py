#!/usr/bin/env python3
"""Scan content about to be published, reporting redacted findings."""
import argparse
import codecs
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys


MAX_FILE_SIZE = 5_000_000
IDENTITY = "baleti <baleti@users.noreply.github.com>"
ALLOWED_DOMAINS = {"users.noreply.github.com", "example.invalid"}
EMAIL = re.compile(
    r"[\w.!#$%&'*+/=?^`{|}~-]+@"
    r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*",
    re.IGNORECASE,
)
IPV4 = re.compile(r"(?<![\d.])[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?!\d|\.[0-9])")
HUNK = re.compile(rb"^@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,[0-9]+)? @@")


class ScanError(Exception):
    pass


def git(*args):
    result = subprocess.run(
        ["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False
    )
    if result.returncode:
        raise ScanError(f"git {args[0]} failed (exit {result.returncode})")
    return result.stdout


def decode(data):
    return data.decode("utf-8", errors="replace")


def load_patterns(path):
    if path is None:
        return []
    patterns = []
    try:
        with path.open(encoding="utf-8") as source:
            for number, line in enumerate(source, 1):
                line = line.rstrip("\r\n")
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                try:
                    patterns.append(re.compile(line, re.IGNORECASE))
                except re.error:
                    raise ScanError(f"invalid regex on pattern-file line {number}") from None
    except (OSError, UnicodeError):
        raise ScanError("could not read the pattern file") from None
    return patterns


def private_ip(address):
    first, second, third, fourth = map(int, address.split("."))
    return max(first, second, third, fourth) <= 255 and (
        first == 10 or (first == 192 and second == 168)
        or (first == 172 and 16 <= second <= 31)
    )


def redact(line, spans):
    merged = []
    for start, end in sorted(set(spans)):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    parts = []
    cursor = 0
    for start, end in merged:
        parts.extend((line[cursor:start], "***"))
        cursor = end
    parts.append(line[cursor:])
    return "".join(parts)


def display(text):
    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in text)


class Scanner:
    def __init__(self, patterns):
        self.patterns = patterns
        self.count = 0

    def matches(self, line):
        spans = [match.span() for pattern in self.patterns for match in pattern.finditer(line)]
        spans.extend(
            match.span() for match in EMAIL.finditer(line)
            if match.group().rsplit("@", 1)[1].lower() not in ALLOWED_DOMAINS
        )
        spans.extend(match.span() for match in IPV4.finditer(line) if private_ip(match.group()))
        return spans

    def line(self, path, number, line, *, invalid_identity=False):
        spans = self.matches(line)
        if invalid_identity:
            spans.append((0, len(line)))
        if spans:
            safe_path = display(redact(path, self.matches(path)))
            preview = display(redact(line, spans)[:60])
            for _ in spans:
                print(f"{safe_path}:{number}: {preview}")
            self.count += len(spans)


def scan_diff(scanner, *args):
    patch = git(
        "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-relative",
        "--submodule=short",
        "--src-prefix=a/", "--dst-prefix=b/", "--output-indicator-new=+",
        "--output-indicator-old=-", "--output-indicator-context= ", "-U0", *args, "--"
    )
    path = ""
    number = None
    for line in patch.split(b"\n"):
        if line.startswith(b"diff --git "):
            number = None
        elif hunk := HUNK.match(line):
            number = int(hunk[1])
        elif number is not None:
            if line.startswith(b"+"):
                scanner.line(path, number, decode(line[1:]))
                number += 1
            elif line.startswith(b" "):
                number += 1
        elif line.startswith(b"+++ "):
            name = line[4:].removesuffix(b"\t")
            if name.startswith(b'"'):
                name = codecs.escape_decode(name[1:-1])[0]
            path = decode(name.removeprefix(b"b/"))


def scan_range(scanner, revision_range):
    endpoints = revision_range.split("..")
    if len(endpoints) != 2 or any(not ref or ref.startswith(".") for ref in endpoints):
        raise ScanError("expected a Git range of the form A..B")
    start, end = (
        decode(git("rev-parse", "--verify", "--end-of-options", ref + "^{object}")).strip()
        for ref in endpoints
    )
    revisions = f"{start}..{end}"
    scan_diff(scanner, revisions)
    log = git("log", "-z", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce%x00%B", revisions, "--")
    if not log:
        return
    fields = decode(log).split("\0")
    if fields[-1] or (len(fields) - 1) % 6:
        raise ScanError("unexpected Git log format")
    for index in range(0, len(fields) - 1, 6):
        sha, author, author_email, committer, committer_email, message = fields[index:index + 6]
        for role, name, email in (
            ("author", author, author_email), ("committer", committer, committer_email)
        ):
            identity = f"{name} <{email}>"
            scanner.line(f"commit/{sha}/{role}", 1, identity, invalid_identity=identity != IDENTITY)
        for number, line in enumerate(message.split("\n"), 1):
            scanner.line(f"commit/{sha}/message", number, line)


def walk_error(error):
    raise error


def scan_tree(scanner, root):
    if not root.is_dir():
        raise ScanError("tree path must be a directory")
    if root.resolve().name == ".git" or ".git" in root.resolve().parts:
        return
    for directory, dirs, files in os.walk(root, onerror=walk_error):
        dirs[:] = sorted(
            name for name in dirs if name != ".git" and not (Path(directory) / name).is_symlink()
        )
        for name in sorted(files):
            path = Path(directory) / name
            if name == ".git" or path.is_symlink() or not path.is_file():
                continue
            if path.stat().st_size > MAX_FILE_SIZE:
                continue
            with path.open("rb") as source:
                data = source.read(MAX_FILE_SIZE + 1)
            if len(data) > MAX_FILE_SIZE or b"\0" in data:
                continue
            for number, line in enumerate(decode(data).split("\n"), 1):
                scanner.line(str(path), number, line.removesuffix("\r"))


def install_hook():
    hook = Path(os.fsdecode(git("rev-parse", "--git-path", "hooks/pre-push").removesuffix(b"\n")))
    python = shlex.quote(sys.executable)
    script = shlex.quote(str(Path(__file__).resolve()))
    content = """#!/bin/sh
set -eu

scan_failed() {
    echo "Push blocked. See the publish_scan findings or error above." >&2
    exit 1
}

RVT_SCAN_PATTERNS=${RVT_SCAN_PATTERNS:-"$HOME/.config/rvt-publish/forbidden.txt"}
while read -r local_ref local_sha remote_ref remote_sha; do
    case "$local_sha" in *[!0]*) ;; *) continue ;; esac
    base=$remote_sha
    case "$remote_sha" in
        *[!0]*) ;;
        *) if ! base=$(git rev-parse --verify --quiet 'refs/remotes/origin/HEAD^{commit}'); then
               base=$(git hash-object -t tree --stdin </dev/null) || scan_failed
           fi ;;
    esac
    """ + f'{python} {script}' + """ --range "$base..$local_sha" --patterns "$RVT_SCAN_PATTERNS" </dev/null >&2 || scan_failed
done
"""
    if hook.exists() or hook.is_symlink():
        raise ScanError("a pre-push hook already exists")
    hook.parent.mkdir(parents=True, exist_ok=True)
    with hook.open("x", encoding="utf-8") as destination:
        destination.write(content)
    hook.chmod(0o755)
    print("Installed pre-push hook.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patterns", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="scan staged additions (default)")
    mode.add_argument("--range", metavar="A..B", dest="revision_range")
    mode.add_argument("--tree", type=Path)
    mode.add_argument("--install-hook", action="store_true")
    args = parser.parse_args()
    try:
        if args.install_hook:
            install_hook()
            return 0
        scanner = Scanner(load_patterns(args.patterns))
        if args.tree is not None:
            scan_tree(scanner, args.tree)
        elif args.revision_range is not None:
            scan_range(scanner, args.revision_range)
        else:
            scan_diff(scanner, "--cached")
    except (ScanError, OSError, ValueError) as error:
        message = str(error) if isinstance(error, ScanError) else "could not complete the scan or hook installation"
        print(f"publish_scan: {message}", file=sys.stderr)
        return 2
    print(f"Findings: {scanner.count}")
    return int(scanner.count != 0)


if __name__ == "__main__":
    sys.exit(main())
