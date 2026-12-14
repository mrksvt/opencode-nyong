#!/usr/bin/env python3
"""
WhatsVault release MCP server.

Kelola rilis WhatsVault: cek status repo, preflight, draf changelog, buat GitHub
Release dari 4 APK, lalu kirim changelog + link ke channel Telegram.

Semua operasi shell memakai argumen list (tanpa shell=True). Token Telegram
dibaca dari environment, tidak pernah ditulis ke file konfigurasi.

Environment:
  WV_REPO                      root repo WhatsVault (default cwd)
  WV_TELEGRAM_CHANNEL          channel tujuan (default @whatsvault_ch)
  TELEGRAM_BOT_TOKEN_WHATSVAULT  token bot admin channel
  TELEGRAM_BOT_TOKEN           fallback token
"""

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("whatsvault-release")

DEFAULT_REPO = "/home/mrksvt/Documents/Coding/Android/WhatsVault"
DEFAULT_CHANNEL = "@whatsvault_ch"
TELEGRAM_LIMIT = 4000
APK_GLOB = "app/build/outputs/apk/*/*/WhatsVault*.apk"


class ReleaseError(RuntimeError):
    pass


def repo_path() -> str:
    root = os.environ.get("WV_REPO", DEFAULT_REPO)
    root = os.path.expanduser(root)
    if not os.path.isdir(root):
        raise ReleaseError(f"repo tidak ada: {root}")
    return root


def run(cmd, cwd=None, timeout=120, check=True):
    proc = subprocess.run(
        cmd,
        cwd=cwd or repo_path(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        raise ReleaseError(
            f"perintah gagal ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()}"
        )
    return proc


def git(*args, check=True):
    return run(["git", *args], check=check).stdout.strip()


def head_hash() -> str:
    return git("rev-parse", "--short=8", "HEAD").upper()


def current_branch() -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD")


def supported_versions() -> dict:
    path = os.path.join(repo_path(), "app/src/main/res/values/arrays.xml")
    with open(path, encoding="utf-8") as handle:
        content = handle.read()

    def items(name):
        match = re.search(
            rf'<string-array name="{name}">(.*?)</string-array>', content, re.S
        )
        if not match:
            return []
        return re.findall(r"<item>(.*?)</item>", match.group(1))

    wpp = items("supported_versions_wpp")
    business = items("supported_versions_business")
    return {"whatsapp": wpp, "business": business, "latest": wpp[-1] if wpp else ""}


def module_version() -> dict:
    path = os.path.join(repo_path(), "app/build.gradle.kts")
    with open(path, encoding="utf-8") as handle:
        content = handle.read()
    version_name = re.search(r'versionName\s*=\s*"([^"]+)"', content)
    version_code = re.search(r"versionCode\s*=\s*(\d+)", content)
    return {
        "versionName": version_name.group(1) if version_name else "",
        "versionCode": int(version_code.group(1)) if version_code else 0,
    }


def apk_artifacts() -> list:
    root = repo_path()
    found = []
    for path in sorted(glob.glob(os.path.join(root, APK_GLOB))):
        flavor = "business" if os.path.basename(path).startswith("WhatsVault-Business") else "whatsapp"
        build_type = "release" if "-release" in os.path.basename(path) else "debug"
        found.append(
            {
                "path": path,
                "name": os.path.basename(path),
                "flavor": flavor,
                "type": build_type,
                "size": os.path.getsize(path),
                "mtime": int(os.path.getmtime(path)),
            }
        )
    return found


def release_lookup(tag: str) -> dict:
    proc = run(
        [
            "gh",
            "release",
            "view",
            tag,
            "--json",
            "tagName,name,body,url,isDraft,isPrerelease,targetCommitish,assets,publishedAt",
        ],
        check=False,
    )
    if proc.returncode != 0:
        return {"exists": False, "tag": tag, "error": proc.stderr.strip()}
    data = json.loads(proc.stdout)
    data["exists"] = True
    data["assets"] = [
        {"name": a["name"], "size": a["size"], "state": a["state"]}
        for a in data.get("assets", [])
    ]
    return data


def preflight(tag: str = "") -> dict:
    root = repo_path()
    problems = []
    branch = current_branch()

    if git("status", "--porcelain"):
        problems.append("working tree tidak bersih")

    unpushed = git("log", f"origin/{branch}..HEAD", "--oneline", check=False)
    if unpushed:
        problems.append(f"ada commit belum push: {unpushed.splitlines()[0]}")

    if run(["gh", "auth", "status"], check=False).returncode != 0:
        problems.append("gh belum login")

    head = head_hash()
    artifacts = apk_artifacts()
    if len(artifacts) != 4:
        problems.append(f"APK tidak lengkap: {len(artifacts)}/4 (build 4 varian dulu)")
    missing_hash = [a["name"] for a in artifacts if head not in a["name"]]
    if missing_hash:
        problems.append(f"APK tidak memuat hash {head}: {', '.join(missing_hash)}")

    versions = supported_versions()
    if len(versions["whatsapp"]) != 3:
        problems.append(f"supported_versions_wpp tidak 3 entri: {len(versions['whatsapp'])}")
    if len(versions["business"]) != 3:
        problems.append(f"supported_versions_business tidak 3 entri: {len(versions['business'])}")

    existing = release_lookup(tag) if tag else {"exists": False}
    if tag and existing.get("exists"):
        problems.append(f"release {tag} sudah ada")

    if tag and run(["git", "tag", "-l", tag], check=False).stdout.strip():
        problems.append(f"tag {tag} sudah ada secara lokal")

    return {
        "ok": not problems,
        "problems": problems,
        "repo": root,
        "branch": branch,
        "head": head,
        "dirty": bool(git("status", "--porcelain")),
        "versions": versions,
        "module": module_version(),
        "artifacts": artifacts,
        "release": existing,
    }


def notes_draft(prev_tag: str = "", limit: int = 60) -> dict:
    if not prev_tag:
        prev_tag = git("describe", "--tags", "--abbrev=0", "HEAD^", check=False)
    if not prev_tag:
        return {"previousTag": "", "commits": [], "note": "tag sebelumnya tidak ditemukan"}

    log = git(
        "log",
        f"{prev_tag}..HEAD",
        "--pretty=format:%h%x09%s",
        check=False,
    )
    commits = []
    for line in log.splitlines():
        if not line.strip():
            continue
        sha, _, subject = line.partition("\t")
        lowered = subject.lower()
        if lowered.startswith("chore"):
            continue
        if lowered.startswith(("fix", "feat", "perf")):
            bucket = "FIXED" if lowered.startswith("fix") else "ADDED"
        else:
            bucket = "UPDATED"
        commits.append({"sha": sha, "subject": subject, "bucket": bucket})

    return {"previousTag": prev_tag, "commits": commits[:limit], "count": len(commits)}


def stage_assets(destination: str) -> list:
    staged = []
    for artifact in apk_artifacts():
        safe = artifact["name"].replace(" (", ".").replace(")", ".").replace(" ", "")
        target = os.path.join(destination, safe)
        shutil.copy2(artifact["path"], target)
        staged.append(target)
    return staged


def token_file() -> str:
    return os.environ.get(
        "WV_TELEGRAM_TOKEN_FILE",
        os.path.expanduser("~/.config/opencode/mcp/whatsvault-release/telegram.token"),
    )


def telegram_token() -> str:
    path = token_file()
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            value = handle.read().strip()
        if value:
            return value
    for name in ("TELEGRAM_BOT_TOKEN_WHATSVAULT", "TELEGRAM_BOT_TOKEN"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise ReleaseError(
        "token kosong: isi " + token_file() + " atau set TELEGRAM_BOT_TOKEN_WHATSVAULT"
    )


def telegram_api(token: str, method: str, params: dict) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params).encode()
    request = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def telegram_identity(token: str) -> str:
    try:
        with urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/getMe", timeout=20
        ) as response:
            payload = json.load(response)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
        return f"unknown ({error})"
    result = payload.get("result", {})
    return "@" + result.get("username", "unknown")


def send_telegram(text: str, channel: str) -> dict:
    token = telegram_token()

    chunks = []
    remaining = text
    while remaining:
        if len(remaining) <= TELEGRAM_LIMIT:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n", 0, TELEGRAM_LIMIT)
        if cut <= 0:
            cut = TELEGRAM_LIMIT
        chunks.append(remaining[:cut])
        remaining = remaining[cut:].lstrip("\n")

    sent = []
    for index, chunk in enumerate(chunks, start=1):
        try:
            payload = telegram_api(
                token,
                "sendMessage",
                {
                    "chat_id": channel,
                    "text": chunk,
                    "disable_web_page_preview": "false",
                },
            )
        except urllib.error.HTTPError as error:
            detail = error.read().decode()
            try:
                detail = json.loads(detail).get("description", detail)
            except json.JSONDecodeError:
                pass
            raise ReleaseError(
                f"Telegram HTTP {error.code} sebagai {telegram_identity(token)}: {detail}"
            ) from error
        if not payload.get("ok"):
            raise ReleaseError(f"Telegram: {payload.get('description', 'unknown')}")
        sent.append({"part": index, "messageId": payload["result"]["message_id"]})

    return {"channel": channel, "parts": len(sent), "messages": sent}


@mcp.tool()
def wv_release_telegram_status(channel: str = "") -> str:
    """Cek identitas bot WhatsVault dan status keanggotaannya di channel tanpa
    mengirim pesan. Berguna sebelum publish atau notify."""
    try:
        token = telegram_token()
        target = channel or os.environ.get("WV_TELEGRAM_CHANNEL", DEFAULT_CHANNEL)
        identity = telegram_api(token, "getMe", {})["result"]
        chat = telegram_api(token, "getChat", {"chat_id": target})["result"]
        member = telegram_api(
            token,
            "getChatMember",
            {"chat_id": target, "user_id": identity["id"]},
        )["result"]
        return json.dumps(
            {
                "ok": True,
                "bot": "@" + identity.get("username", "unknown"),
                "channel": "@" + chat.get("username", target.lstrip("@")),
                "title": chat.get("title", ""),
                "memberStatus": member.get("status", "unknown"),
                "canPostMessages": member.get("can_post_messages", False),
                "ready": member.get("status") in ("administrator", "creator")
                and member.get("can_post_messages", member.get("status") == "creator"),
            },
            indent=2,
            ensure_ascii=False,
        )
    except (ReleaseError, urllib.error.HTTPError, urllib.error.URLError) as error:
        detail = str(error)
        if isinstance(error, urllib.error.HTTPError):
            try:
                detail = json.loads(error.read().decode()).get("description", detail)
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        return json.dumps({"ok": False, "error": detail}, indent=2)


@mcp.tool()
def wv_release_status() -> str:
    """Ringkasan repo dan rilis: branch, HEAD, versi modul, versi WA didukung,
    APK yang sudah dibangun, dan rilis GitHub terbaru."""
    try:
        root = repo_path()
        artifacts = apk_artifacts()
        latest = run(
            ["gh", "release", "list", "--limit", "5", "--json", "tagName,name,isPrerelease,publishedAt"],
            check=False,
        )
        return json.dumps(
            {
                "ok": True,
                "repo": root,
                "branch": current_branch(),
                "head": head_hash(),
                "dirty": bool(git("status", "--porcelain")),
                "module": module_version(),
                "versions": supported_versions(),
                "artifacts": artifacts,
                "recentReleases": json.loads(latest.stdout) if latest.returncode == 0 else [],
                "tags": git("tag", "--sort=-creatordate").splitlines()[:8],
            },
            indent=2,
            ensure_ascii=False,
        )
    except ReleaseError as error:
        return json.dumps({"ok": False, "error": str(error)}, indent=2)


@mcp.tool()
def wv_release_preflight(tag: str = "") -> str:
    """Cek kesiapan rilis: tree bersih, commit ter-push, gh login, 4 APK dengan
    hash HEAD, array versi 3 entri, dan tag/release belum dipakai."""
    try:
        return json.dumps(preflight(tag), indent=2, ensure_ascii=False)
    except ReleaseError as error:
        return json.dumps({"ok": False, "error": str(error)}, indent=2)


@mcp.tool()
def wv_release_notes_draft(previous_tag: str = "") -> str:
    """Draf bahan changelog dari commit sejak tag sebelumnya, dikelompokkan
    FIXED/ADDED/UPDATED. Hasil ini bahan mentah, bukan teks rilis final."""
    try:
        return json.dumps(notes_draft(previous_tag), indent=2, ensure_ascii=False)
    except ReleaseError as error:
        return json.dumps({"ok": False, "error": str(error)}, indent=2)


@mcp.tool()
def wv_release_create(
    tag: str,
    title: str,
    notes: str = "",
    notes_file: str = "",
    latest: bool = True,
    prerelease: bool = False,
    force: bool = False,
) -> str:
    """Buat GitHub Release dengan 4 APK hasil build. Gagal bila preflight tidak
    lulus kecuali force=true. notes atau notes_file wajib diisi."""
    try:
        check = preflight(tag)
        if not check["ok"] and not force:
            return json.dumps(
                {"ok": False, "blocked": True, "preflight": check}, indent=2, ensure_ascii=False
            )
        if not notes and not notes_file:
            raise ReleaseError("isi notes atau notes_file")
        if not check["artifacts"]:
            raise ReleaseError("tidak ada APK untuk diunggah")

        workdir = tempfile.mkdtemp(prefix="wv-release-")
        staged = stage_assets(workdir)
        if notes_file:
            notes_path = notes_file
        else:
            notes_path = os.path.join(workdir, "notes.md")
            with open(notes_path, "w", encoding="utf-8") as handle:
                handle.write(notes)

        cmd = [
            "gh",
            "release",
            "create",
            tag,
            "--target",
            check["branch"],
            "--title",
            title,
            "--notes-file",
            notes_path,
        ]
        if latest:
            cmd.append("--latest")
        if prerelease:
            cmd.append("--prerelease")
        cmd.extend(staged)

        proc = run(cmd, timeout=1800, check=False)
        if proc.returncode != 0:
            raise ReleaseError(f"gh release create gagal: {proc.stderr.strip()}")
        return json.dumps(
            {
                "ok": True,
                "tag": tag,
                "url": release_lookup(tag).get("url", ""),
                "assets": [os.path.basename(p) for p in staged],
                "stdout": proc.stdout.strip(),
            },
            indent=2,
            ensure_ascii=False,
        )
    except ReleaseError as error:
        return json.dumps({"ok": False, "error": str(error)}, indent=2)


@mcp.tool()
def wv_release_notify(tag: str, channel: str = "", extra: str = "") -> str:
    """Kirim changelog rilis dan link ke channel Telegram. Teks diambil dari body
    release, dipotong otomatis bila melebihi batas Telegram."""
    try:
        release = release_lookup(tag)
        if not release.get("exists"):
            raise ReleaseError(f"release {tag} tidak ditemukan di GitHub")
        body = (release.get("body") or "").strip()
        if not body:
            raise ReleaseError(f"release {tag} tidak punya body changelog")
        text = f"{body}\n\n{release['url']}"
        if extra.strip():
            text = f"{extra.strip()}\n\n{text}"
        target = channel or os.environ.get("WV_TELEGRAM_CHANNEL", DEFAULT_CHANNEL)
        result = send_telegram(text, target)
        result.update({"ok": True, "tag": tag, "bot": telegram_identity(telegram_token())})
        return json.dumps(result, indent=2, ensure_ascii=False)
    except ReleaseError as error:
        return json.dumps({"ok": False, "error": str(error)}, indent=2)


@mcp.tool()
def wv_release_publish(
    tag: str,
    title: str,
    notes: str = "",
    notes_file: str = "",
    latest: bool = True,
    prerelease: bool = False,
    notify: bool = True,
    force: bool = False,
) -> str:
    """Alur penuh: buat rilis lalu kirim changelog + link ke Telegram. Bila
    pengiriman Telegram gagal, rilis tetap ada dan hasilnya melaporkan error."""
    created = json.loads(
        wv_release_create(
            tag=tag,
            title=title,
            notes=notes,
            notes_file=notes_file,
            latest=latest,
            prerelease=prerelease,
            force=force,
        )
    )
    if not created.get("ok"):
        return json.dumps({"ok": False, "stage": "create", "create": created}, indent=2)
    if not notify:
        return json.dumps({"ok": True, "stage": "create", "create": created}, indent=2)

    notified = json.loads(wv_release_notify(tag=tag))
    return json.dumps(
        {
            "ok": bool(notified.get("ok")),
            "stage": "notify" if not notified.get("ok") else "done",
            "create": created,
            "notify": notified,
        },
        indent=2,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run()
