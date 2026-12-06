"""Publish the National Missions page to GitHub Pages.

    python deploy.py                    commit index.html, push it and make sure Pages is on
    python deploy.py --shared-url URL   first put the Apps Script "Web app" URL (ends in /exec)
                                        into index.html, then publish

Live at https://rohith-kumar-ss.github.io/national-missions/
Repository: https://github.com/Rohith-Kumar-SS/national-missions (branch main, folder /)

GitHub authentication is the machine's git credential helper; no token is stored or printed.
apps-script/ (the Google Apps Script for the shared list) stays local and is not pushed, so an
EDIT_PASSCODE set there never ends up on GitHub.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "index.html"
GITHUB_USER = "Rohith-Kumar-SS"
REPO = "national-missions"
REMOTE = f"https://github.com/{GITHUB_USER}/{REPO}.git"
SITE_URL = f"https://{GITHUB_USER.lower()}.github.io/{REPO}/"
DESCRIPTION = "National Missions of India: shared tracker page (IIC, Amrita Vishwa Vidyapeetham, Coimbatore)"
URL_LINE = re.compile(r'window\.SHARED_LIST_URL = "[^"]*";')


def say(msg: str) -> None:
    print(f"[deploy] {msg}", flush=True)


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, check=check, text=True, capture_output=True)


def _token() -> str:
    out = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    tok = dict(line.split("=", 1) for line in out.splitlines() if "=" in line).get("password", "")
    if not tok:
        sys.exit("[deploy] no GitHub credential in the git credential helper; sign in with git first")
    return tok


def api(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(f"https://api.github.com{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "pages-deploy", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {}


def set_shared_url(url: str) -> None:
    url = url.strip()
    if not re.fullmatch(r"https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec", url):
        sys.exit("[deploy] that does not look like an Apps Script Web app URL "
                 "(https://script.google.com/macros/s/.../exec)")
    html = PAGE.read_text(encoding="utf-8")
    if len(URL_LINE.findall(html)) != 1:
        sys.exit("[deploy] could not find exactly one SHARED_LIST_URL line in index.html")
    PAGE.write_text(URL_LINE.sub(f'window.SHARED_LIST_URL = "{url}";', html), encoding="utf-8", newline="")
    say("shared-list URL written into index.html")


def ensure_repo() -> None:
    code, _ = api("GET", f"/repos/{GITHUB_USER}/{REPO}")
    if code == 404:
        code, body = api("POST", "/user/repos", {"name": REPO, "description": DESCRIPTION, "homepage": SITE_URL,
                                                 "private": False, "has_wiki": False, "has_projects": False})
        if code != 201:
            sys.exit(f"[deploy] could not create the repository: HTTP {code} {body.get('message', '')}")
        say(f"created github.com/{GITHUB_USER}/{REPO} (public)")
    elif code != 200:
        sys.exit(f"[deploy] GitHub answered HTTP {code} for the repository")


def push() -> None:
    if not (ROOT / ".git").exists():
        git("init", "-q", "-b", "main")
    if git("remote", "get-url", "origin", check=False).returncode != 0:
        git("remote", "add", "origin", REMOTE)
    git("add", "-A")
    if git("diff", "--cached", "--quiet", check=False).returncode != 0:
        git("commit", "-q", "-m", "Update the National Missions page")
        say("committed the changes")
    else:
        say("nothing new to commit")
    r = git("push", "-u", "origin", "main", check=False)
    if r.returncode != 0:
        sys.exit(f"[deploy] git push failed:\n{r.stderr}")
    say("pushed main")


def ensure_pages() -> None:
    want = {"source": {"branch": "main", "path": "/"}}
    code, body = api("GET", f"/repos/{GITHUB_USER}/{REPO}/pages")
    if code == 404:
        code, body = api("POST", f"/repos/{GITHUB_USER}/{REPO}/pages", want)
        if code not in (201, 409):
            sys.exit(f"[deploy] could not switch GitHub Pages on: HTTP {code} {body.get('message', '')}")
        say("GitHub Pages switched on (main, /)")
    elif body.get("source") != want["source"]:
        api("PUT", f"/repos/{GITHUB_USER}/{REPO}/pages", want)
        say("GitHub Pages pointed at main, /")


def main() -> None:
    ap = argparse.ArgumentParser(description="Publish the National Missions page to GitHub Pages")
    ap.add_argument("--shared-url", help='Apps Script "Web app" URL ending in /exec')
    args = ap.parse_args()
    if args.shared_url:
        set_shared_url(args.shared_url)
    ensure_repo()
    push()
    ensure_pages()
    say(f"live (after a minute or so): {SITE_URL}")


if __name__ == "__main__":
    main()
