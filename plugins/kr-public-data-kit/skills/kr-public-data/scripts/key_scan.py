#!/usr/bin/env python3
"""Find data.go.kr / odcloud service keys committed to a project.

Looks for keys hard-coded in source, notebooks, configs and URLs
(serviceKey=..., ServiceKey: "...", Authorization: Infuser ...), and checks
that .env files are git-ignored. Findings are masked: only the first 3
characters and the length are printed. Exit code 1 when something is found.

Usage:
  python3 key_scan.py [path ...] [--json]

Standard library only. Reads files; never sends anything anywhere.
"""

import argparse
import json
import os
import re
import sys

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", ".mypy_cache",
             ".pytest_cache", "site-packages"}
TEXT_EXT = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
            ".env", ".md", ".txt", ".ipynb", ".sh", ".zsh", ".bash", ".html", ".java", ".kt", ".go", ".rb", ".php",
            ".cs", ".swift", ".r", ".R", ".sql", ".properties", ".xml", ".csv"}
MAX_BYTES = 2_000_000
KEY_CHARS = r"[A-Za-z0-9%+/=_-]"
PATTERNS = [
    ("url-param", re.compile(r"[?&]service_?key=(" + KEY_CHARS + r"{20,})", re.I)),
    ("assignment", re.compile(r"""service_?key['"]?\s*[:=]\s*[rbfu]?['"](""" + KEY_CHARS + r"""{20,})['"]""", re.I)),
    ("infuser-header", re.compile(r"Infuser\s+(" + KEY_CHARS + r"{20,})")),
    ("env-literal", re.compile(r"""(?:DATA_GO_KR|DATAGOKR|PUBLIC_DATA|ODCLOUD)\w*KEY\w*\s*[:=]\s*['"]?(""" + KEY_CHARS + r"""{20,})""", re.I)),
]
PLACEHOLDER = re.compile(r"(your|example|sample|dummy|placeholder|xxxx|changeme|<|\$\{|\{\{|test-key|data-portal-test-key)", re.I)


def mask(value):
    return "%s...(len=%d)" % (value[:3], len(value))


def is_text_file(path):
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1]
    return ext in TEXT_EXT or name.startswith(".env") or name in ("Dockerfile", "Makefile")


def iter_files(paths):
    for root in paths:
        if os.path.isfile(root):
            yield root
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                path = os.path.join(dirpath, name)
                if is_text_file(path):
                    yield path


def scan_text(text):
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pat in PATTERNS:
            for m in pat.finditer(line):
                value = m.group(1)
                if PLACEHOLDER.search(value) or PLACEHOLDER.search(line[max(0, m.start() - 10):m.end()]):
                    continue
                if re.fullmatch(r"[A-Z_]+", value):  # an env var name, not a key
                    continue
                hits.append({"line": lineno, "kind": kind, "value": mask(value)})
    return hits


def gitignore_covers_env(root):
    gi = os.path.join(root, ".gitignore")
    if not os.path.isfile(gi):
        return False
    with open(gi, encoding="utf-8", errors="replace") as fh:
        lines = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
    return any(re.fullmatch(r"/?\.env(\*|\.\*|\.local)?", ln) or ln in (".env*", "*.env") for ln in lines)


def scan(paths):
    findings = []
    warnings = []
    for path in iter_files(paths):
        name = os.path.basename(path)
        if name.startswith(".env") and name not in (".env.example", ".env.sample") \
                and gitignore_covers_env(os.path.dirname(path) or "."):
            continue  # keys belong here when the file is git-ignored
        try:
            if os.path.getsize(path) > MAX_BYTES:
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for hit in scan_text(text):
            hit["file"] = path
            findings.append(hit)
    for root in paths:
        if os.path.isdir(root):
            envs = [n for n in os.listdir(root) if n.startswith(".env") and n not in (".env.example", ".env.sample")]
            if envs and not gitignore_covers_env(root):
                warnings.append("%s has %s but .gitignore does not ignore .env files." % (root, ", ".join(sorted(envs))))
    return findings, warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find committed data.go.kr service keys (masked output).")
    ap.add_argument("paths", nargs="*", default=["."])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    findings, warnings = scan(args.paths)
    if args.json:
        print(json.dumps({"findings": findings, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        if not findings and not warnings:
            print("No service keys found.")
        for f in findings:
            print("%s:%d  %s  %s" % (f["file"], f["line"], f["kind"], f["value"]))
        for w in warnings:
            print("warning: %s" % w)
        if findings:
            print("Move keys to an environment variable (.env, git-ignored) and re-issue any key that was pushed.")
    return 1 if findings or warnings else 0


if __name__ == "__main__":
    sys.exit(main())
