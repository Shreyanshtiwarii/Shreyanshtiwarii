"""Refresh the marked sections and banner name from public GitHub data. Python 3.10+."""
import json
import os
import re
import time
from datetime import date
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
LOGIN = "Shreyanshtiwarii"
LINKEDIN = "https://www.linkedin.com/in/shreyansh-tiwari-a76857432/"
EMAIL = "Tshreyansh029@gmail.com"


def github(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-sync"}
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + token
    req = Request("https://api.github.com/users/" + LOGIN + path, headers=headers)
    for attempt in range(3):
        try:
            with urlopen(req, timeout=20) as res:
                return json.load(res)
        except HTTPError as err:
            if err.code < 500 or attempt == 2:
                raise
        except (TimeoutError, URLError):
            if attempt == 2:
                raise
        time.sleep(2 ** (attempt + 1))


def public_data():
    user = github("")
    repos = {}
    page = 1
    while True:
        batch = github(f"/repos?type=owner&per_page=100&sort=full_name&page={page}")
        for repo in batch:
            if not repo["private"] and repo["owner"]["login"].lower() == LOGIN.lower():
                repos[repo["id"]] = repo
        if len(batch) < 100:
            break
        page += 1
    if user["login"].lower() != LOGIN.lower() or len(repos) != user["public_repos"]:
        raise ValueError("Incomplete profile response. Keeping the last good snapshot.")
    return user, list(repos.values())


def site_link(value):
    url = (value or "").strip()
    if not url:
        return ""
    if "://" not in url:
        if ":" in url.split("/", 1)[0]:
            return ""
        url = "https://" + url
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
        if parts.port == 0:
            return ""
    except ValueError:
        return ""
    if parts.scheme not in ("https", "http") or not hostname or parts.username is not None:
        return ""
    if any(c.isspace() or c == "\\" for c in parts.netloc):
        return ""
    return quote(url, safe=":/?#&=%+@.-_")


def clean(value):
    return " ".join((value or "").split())


def profile(user):
    links = []
    if site := site_link(user.get("blog")):
        links.append(f'<a href="{escape(site)}"><strong>Portfolio</strong></a>')
    links += [f'<a href="{LINKEDIN}"><strong>LinkedIn</strong></a>',
              f'<a href="mailto:{EMAIL}"><strong>Email</strong></a>']
    line = ' &nbsp; · &nbsp; '.join(links)
    bio = clean(user.get("bio"))
    if bio:
        line += "<br>\n<em>" + escape(bio) + "</em>"
    return '<p align="center">\n' + line + '\n</p>'


def activity(user, repos):
    root = "https://github.com/" + LOGIN
    stars = sum(repo["stargazers_count"] for repo in repos)
    counts = [f'[**{len(repos):,}** public repositories]({root}?tab=repositories)',
              f'**{stars:,}** ' + ("star" if stars == 1 else "stars") + ' received']
    if n := user["followers"]:
        counts.append(f'[**{n:,}** ' + ("follower" if n == 1 else "followers")
                      + f']({root}?tab=followers)')
    lines = [' &nbsp;·&nbsp; '.join(counts)]
    recent = [r for r in repos if r["name"].lower() != LOGIN.lower() and r["pushed_at"]
              and not r["fork"] and not r["archived"] and r["size"] > 0]
    recent.sort(key=lambda r: (r["pushed_at"], r["name"]), reverse=True)
    if recent:
        lines += ["", "**Latest pushes**", ""]
    for repo in recent[:3]:
        name = repo["name"]
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", name):
            raise ValueError("Unexpected repository name")
        day = date.fromisoformat(repo["pushed_at"][:10])
        language = repo.get("language")
        detail = (" · " + escape(language)) if language else ""
        lines.append(f'- [{name}]({root}/{name}){detail} · {day:%d %b %Y}')
    return "\n".join(lines)


def section(source, key, body):
    start, end = (f"<!-- {key}:{mark} -->" for mark in ("begin", "end"))
    if source.count(start) != 1 or source.count(end) != 1 or source.index(start) > source.index(end):
        raise ValueError(f"Missing or ambiguous {key} markers")
    return source.split(start)[0] + start + "\n" + body + "\n" + end + source.split(end)[1]


def render(user, repos, readme, banner):
    name = clean(user.get("name")) or user["login"]
    label = escape(name)
    size = min(75, max(21, int(1230 / len(name))))
    banner, hits = re.subn(r'id="profile-name" font-size="\d+">[^<]*</text>',
                            lambda _: f'id="profile-name" font-size="{size}">{label}</text>', banner)
    if hits != 1:
        raise ValueError("Banner name not found")
    ElementTree.fromstring(banner)
    readme = re.sub(r'(<img src="\./assets/indore\.svg" width="100%" alt=")[^"]*? · Software developer',
                    lambda m: m[1] + label + " · Software developer", readme, count=1)
    readme = section(readme, "profile", profile(user))
    return section(readme, "activity", activity(user, repos)), banner


def main():
    files = [ROOT / "README.md", ROOT / "assets/indore.svg"]
    before = [f.read_text(encoding="utf-8") for f in files]
    after = render(*public_data(), *before)
    for path, old, new in zip(files, before, after):
        if old != new:
            path.write_text(new, encoding="utf-8", newline="\n")
            print("Updated", path.name)


if __name__ == "__main__":
    main()
