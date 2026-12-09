#!/usr/bin/env python3
"""Rebuild the "Public agents" list in README.md from each agent repo's latest release.

An agent shows as a live line (version + install link) only when its repo is public
AND has a published release. Otherwise it shows "launching soon" with no link, so the
profile never carries a dead link. New agents are picked up two ways: listed in
agents.json, or any public repo of the owner tagged with the discovery topic.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
CONFIG = os.path.join(ROOT, "agents.json")
START, END = "<!-- AGENTS:START -->", "<!-- AGENTS:END -->"
BSTART, BEND = "<!-- BLOG:START -->", "<!-- BLOG:END -->"
FEED = "https://justinharris.ai/feed.xml"
API = "https://api.github.com"


def get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "jhai-profile-updater",
    })
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def discovered(owner, topic, known):
    found = []
    page = 1
    while True:
        repos = get(f"/users/{owner}/repos?type=owner&per_page=100&page={page}") or []
        for r in repos:
            if r.get("private") or r.get("archived") or r["name"] in known:
                continue
            if topic in (r.get("topics") or []):
                found.append({"repo": r["name"], "name": r["name"].replace("-", " ").title(),
                              "does": (r.get("description") or "").rstrip("."), "for": ""})
        if len(repos) < 100:
            return found
        page += 1


def line(owner, a):
    who = f" For {a['for']}." if a.get("for") else ""
    repo = get(f"/repos/{owner}/{a['repo']}")
    rel = None
    if repo and not repo.get("private") and not repo.get("archived"):
        rel = get(f"/repos/{owner}/{a['repo']}/releases/latest")
    if rel and rel.get("html_url"):
        tag = rel.get("tag_name", "latest")
        url = f"https://github.com/{owner}/{a['repo']}#readme"
        return (f"- **[{a['name']}]({url})** `{tag}`: {a['does']}.{who} "
                f"[Install]({url}) · [Release notes]({rel['html_url']})")
    return f"- **{a['name']}** (launching soon): {a['does']}.{who}"


def blog_block(n=3):
    """Latest blog posts from the site feed. Only /blog/ links, never /work/."""
    import xml.etree.ElementTree as ET
    req = urllib.request.Request(FEED, headers={"User-Agent": "jhai-profile-updater"})
    with urllib.request.urlopen(req, timeout=20) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.iter("item"):
        link, title = (it.findtext("link") or "").strip(), (it.findtext("title") or "").strip()
        if "/blog/" in link and title:
            out.append(f"- [{title}]({link})")
        if len(out) == n:
            break
    return "\n".join(out)


def swap(text, start, end, block):
    return re.sub(re.escape(start) + r".*?" + re.escape(end),
                  lambda m: start + "\n" + block + "\n" + end, text, flags=re.S)


def main():
    cfg = json.load(open(CONFIG))
    owner = cfg["owner"]
    agents = list(cfg["agents"])
    agents += discovered(owner, cfg["discovery_topic"], {a["repo"] for a in agents})
    block = "\n".join(line(owner, a) for a in agents)
    text = open(README).read()
    new = swap(text, START, END, block)
    try:
        posts = blog_block()
        if posts:
            new = swap(new, BSTART, BEND, posts)
    except Exception as e:  # feed down: keep the last good list
        print("Blog feed skipped:", e)
    if new == text:
        print("No change.")
        return 0
    open(README, "w").write(new)
    print("README updated:\n" + block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
