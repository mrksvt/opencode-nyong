#!/usr/bin/env python3
"""Detect the front-end stack of a project, so a design can be coded in its own terms.

Usage: python3 detect_stack.py <project-dir>
Output: one JSON object on stdout (nothing else, so it can be piped into jq).

Exit codes: 0 always when the directory exists; 2 when it does not.
"""

from __future__ import annotations

import json
import os
import re
import sys

SKIP_DIRS = {
    "node_modules", ".git", ".next", ".nuxt", ".svelte-kit", "dist", "build", "out",
    "target", "vendor", "coverage", ".venv", "venv", "__pycache__", ".cache", ".turbo",
}
CSS_EXT = (".css", ".scss", ".sass", ".pcss")
TAILWIND_V4 = re.compile(r'@import\s+["\']tailwindcss["\']|@import\s+["\']tailwindcss/')
TAILWIND_V3 = re.compile(r"@tailwind\s+(base|components|utilities)")
BOOTSTRAP_LINK = re.compile(r'bootstrap(\.bundle)?(\.min)?\.(css|js)', re.I)
BOOTSTRAP_SASS = re.compile(r'@(import|use)\s+["\'](~?bootstrap)/|@import\s+["\']bootstrap/scss/')


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def dep_version(pkg, name):
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        value = (pkg.get(key) or {}).get(name)
        if isinstance(value, str):
            return value
    return None


def major(version):
    if not version:
        return None
    match = re.search(r"(\d+)", version)
    return int(match.group(1)) if match else None


def walk_files(root, limit=6000):
    seen = 0
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        depth = base[len(root):].count(os.sep)
        if depth > 6:
            dirs[:] = []
        for name in files:
            seen += 1
            if seen > limit:
                return
            yield os.path.join(base, name)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: detect_stack.py <project-dir>", file=sys.stderr)
        return 2
    root = os.path.abspath(sys.argv[1])
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    pkg = read_json(os.path.join(root, "package.json"))
    signals = []

    framework = None
    for name, label in (
        ("next", "next"),
        ("nuxt", "nuxt"),
        ("@sveltejs/kit", "sveltekit"),
        ("astro", "astro"),
        ("vue", "vue"),
        ("svelte", "svelte"),
        ("solid-js", "solid"),
        ("react", "react"),
        ("preact", "preact"),
    ):
        version = dep_version(pkg, name)
        if version:
            framework = label
            signals.append(f"package.json: {name} {version}")
            break
    if framework is None and os.path.isfile(os.path.join(root, "index.html")):
        framework = "static"
        signals.append("index.html at the root (static site)")
    if framework is None and os.path.isfile(os.path.join(root, "deno.json")):
        framework = "deno"
        signals.append("deno.json present")

    tailwind_version = dep_version(pkg, "tailwindcss")
    bootstrap_version = dep_version(pkg, "bootstrap")
    tailwind_from_css = None
    bootstrap_from_files = []
    plain_css = []
    index_html = None

    for path in walk_files(root):
        name = os.path.basename(path)
        lower = name.lower()
        if name == "index.html" and index_html is None:
            index_html = path
        if not (lower.endswith(CSS_EXT) or lower.endswith(".html")):
            continue
        try:
            if os.path.getsize(path) > 2_000_000:
                continue
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
        except OSError:
            continue
        rel = os.path.relpath(path, root)
        if TAILWIND_V4.search(text):
            tailwind_from_css = f"{rel}: @import \"tailwindcss\" (v4)"
        elif TAILWIND_V3.search(text):
            tailwind_from_css = f"{rel}: @tailwind base/components/utilities (v3)"
        if BOOTSTRAP_LINK.search(text) or BOOTSTRAP_SASS.search(text):
            bootstrap_from_files.append(rel)
        if lower.endswith(CSS_EXT):
            plain_css.append(rel)

    if tailwind_version:
        signals.append(f"package.json: tailwindcss {tailwind_version}")
        major_version = major(tailwind_version)
        styling = "tailwind-v4" if major_version and major_version >= 4 else "tailwind-v3"
    elif tailwind_from_css:
        signals.append(tailwind_from_css)
        styling = "tailwind-v4" if '"tailwindcss"' in tailwind_from_css else "tailwind-v3"
    elif bootstrap_version:
        signals.append(f"package.json: bootstrap {bootstrap_version}")
        styling = "bootstrap"
    elif bootstrap_from_files:
        signals.append(f"bootstrap referenced in {len(bootstrap_from_files)} file(s): {bootstrap_from_files[:3]}")
        styling = "bootstrap"
    elif plain_css:
        signals.append(f"{len(plain_css)} stylesheet(s), no framework: {plain_css[:3]}")
        styling = "plain-css"
    else:
        styling = None

    has_build = bool(pkg.get("scripts", {}).get("build")) or framework not in (None, "static")

    backend_signals = [
        name
        for name in ("pyproject.toml", "requirements.txt", "manage.py", "go.mod", "Cargo.toml", "composer.json")
        if os.path.isfile(os.path.join(root, name))
    ]
    if backend_signals:
        signals.append(f"backend manifest(s): {backend_signals}")

    if framework is None and styling is None and backend_signals:
        stack, reason = "backend-only", "no front-end here (backend manifest only); ask where the front end lives"
    elif framework in ("next", "react", "preact", "astro", "solid") and styling in ("tailwind-v3", "tailwind-v4"):
        stack, reason = "react-tailwind", f"{framework} project already styled with {styling}"
    elif styling == "bootstrap":
        stack, reason = "bootstrap", "Bootstrap is already installed or linked"
    elif framework in ("next", "react", "preact", "astro", "solid") and styling is None:
        stack, reason = "react-css", f"{framework} project without a CSS framework"
    elif styling in ("tailwind-v3", "tailwind-v4"):
        stack, reason = "html-tailwind", f"Tailwind {styling.split('-')[1]} present, no JS framework detected"
    elif styling == "plain-css":
        stack, reason = "plain-css", "stylesheet(s) without a framework"
    else:
        stack, reason = "html-tailwind-cdn", "no project stack found; static HTML + Tailwind CDN is the default"

    result = {
        "root": root,
        "framework": framework,
        "styling": styling,
        "recommended": {
            "stack": stack,
            "reason": reason,
            "build_step": bool(has_build),
        },
        "versions": {
            "tailwindcss": tailwind_version,
            "bootstrap": bootstrap_version,
            "next": dep_version(pkg, "next"),
            "react": dep_version(pkg, "react"),
            "vue": dep_version(pkg, "vue"),
        },
        "signals": signals,
        "bootstrap_files": bootstrap_from_files[:10],
        "css_files": plain_css[:10],
        "index_html": os.path.relpath(index_html, root) if index_html else None,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
