"""Redraws the live statistics band from GitHub's own data.

    python tools/update_stats.py [login]

Standard library only. In GitHub Actions it uses the workflow's built-in
GITHUB_TOKEN (GraphQL). Without a token it falls back to GitHub's public REST
API and public contribution calendar. If the data looks incomplete it exits
with an error and leaves the existing pictures untouched.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

LOGIN = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("GITHUB_REPOSITORY_OWNER", "Shivangid2904")
OUT = Path(__file__).resolve().parents[1] / "assets" / "stats"
TYPE = json.loads(Path(__file__).with_name("lettering.json").read_text(encoding="utf-8"))
INK = "#F4F1F6"
LEVELS = ["#2A2150", "#48377F", "#6249A6", "#7F60C6", "#A585E4"]


# ------------------------------------------------------------------ data
def fetch(url, body=None, headers=None):
    req = urllib.request.Request(url, body, {"User-Agent": "celestial-archive-stats", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def from_graphql(token):
    q = """query($l:String!,$c:String){user(login:$l){followers{totalCount} following{totalCount}
      repositories(first:100,after:$c,ownerAffiliations:OWNER,privacy:PUBLIC){totalCount pageInfo{hasNextPage endCursor} nodes{stargazerCount}}
      contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}"""
    names = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    stars, cursor = 0, None
    while True:
        res = json.loads(fetch("https://api.github.com/graphql", json.dumps({"query": q, "variables": {"l": LOGIN, "c": cursor}}).encode(),
                               {"Authorization": f"bearer {token}", "Content-Type": "application/json"}))
        if res.get("errors"):
            raise RuntimeError(res["errors"][0]["message"])
        u = res["data"]["user"]
        stars += sum(n["stargazerCount"] for n in u["repositories"]["nodes"])
        page = u["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = page["endCursor"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"], names.index(d["contributionLevel"])) for w in cal["weeks"] for d in w["contributionDays"]]
    return dict(repos=u["repositories"]["totalCount"], stars=stars, followers=u["followers"]["totalCount"],
                following=u["following"]["totalCount"], days=days, total=cal["totalContributions"])


def from_public():
    u = json.loads(fetch(f"https://api.github.com/users/{LOGIN}"))
    stars, page = 0, 1
    while True:
        repos = json.loads(fetch(f"https://api.github.com/users/{LOGIN}/repos?per_page=100&page={page}"))
        stars += sum(r["stargazers_count"] for r in repos)
        if len(repos) < 100:
            break
        page += 1
    page = fetch(f"https://github.com/users/{LOGIN}/contributions", headers={"X-Requested-With": "XMLHttpRequest"})
    counts = {i: 0 if n == "No" else int(n.replace(",", "")) for i, n in re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>\s*(No|[\d,]+) contribution', page)}
    days = []
    for td in re.findall(r"<td[^>]*data-date=[^>]*>", page):
        cid = re.search(r'id="([^"]+)"', td)[1]
        days.append((re.search(r'data-date="([^"]+)"', td)[1], counts[cid], int(re.search(r'data-level="(\d)"', td)[1])))
    days.sort()
    total = int(re.search(r"([\d,]+)\s+contributions?\s+in the last year", page)[1].replace(",", ""))
    return dict(repos=u["public_repos"], stars=stars, followers=u["followers"], following=u["following"], days=days, total=total)


# ------------------------------------------------------------------ drawing
def at(x, y, markup):
    return f'<g transform="translate({x:.1f} {y:.1f})">{markup}</g>'


def number(x, y, n, glyphs, anchor="start"):
    chars = [glyphs[c] for c in f"{n:,}"]
    w = sum(c[1] for c in chars)
    x -= {"start": 0, "middle": w / 2, "end": w}[anchor]
    out = ""
    for d, cw in chars:
        out += f'<path transform="translate({x:.1f} {y})" fill="{INK}" stroke="{INK}" stroke-width=".35" d="{d}"/>'
        x += cw
    return out, w


def squares(days, n=84):
    """January to December of the current year in 84 squares (about four days each), as in the design."""
    year = days[-1][0][:4]
    counts = dict((d[0], d[1]) for d in days if d[0][:4] == year)
    first = dt.date(int(year), 1, 1)
    size = (dt.date(int(year) + 1, 1, 1) - first).days
    return [sum(counts.get((first + dt.timedelta(k)).isoformat(), 0) for k in range(size * i // n, size * (i + 1) // n)) for i in range(n)]


def picture(d, mobile):
    f = TYPE["mobile" if mobile else "desktop"]
    sq = squares(d["days"])
    year_total = sum(sq)
    cx, cy, drop = f["ring"]
    put = {"stars": number(cx, cy, d["stars"], f["serif"], "middle")[0] + at(cx, cy + drop, f["star" if d["stars"] == 1 else "stars"])}
    nx, ys = f["nums"]
    for key, y in zip(("repos", "followers", "following"), ys):
        put[key] = number(nx, y, d[key], f["sans"], "end")[0]
    x, y = f["total"]
    txt, w = number(x, y, year_total, f["line"], "start" if f["words"] else "end")
    put["total"] = txt + (at(x + w + f["gap"], y, f["words"]) if f["words"] else "")
    gx, gy, sx, sy, size = f["grid"]
    busy = sorted(c for c in sq if c)
    cells = ""
    for i, c in enumerate(sq):
        lv = 0 if not c else 1 + sum(c > busy[int(len(busy) * q)] for q in (.25, .5, .8)) if busy else 0
        cells += f'<rect x="{gx + i // 4 * sx:.1f}" y="{gy + i % 4 * sy:.1f}" width="{size}" height="{size}" rx="{size * .16:.1f}" fill="{LEVELS[lv]}"/>'
    put["cells"] = cells
    right = gx + 20 * sx + size
    put["months"] = ""
    for i, m in enumerate(("Jan", "Apr", "Jul", "Oct", "Dec")) if f["months"] else ():
        g, w = f["months"][m]
        put["months"] += at(gx + (right - gx) * i / 4 - (0 if i == 0 else w if i == 4 else w / 2), f["foot"], g)
    put["label"] = html.escape(f"GitHub stats: {d['stars']} total star{'s' * (d['stars'] != 1)}, {d['repos']} repositories, {d['followers']} followers, {d['following']} following, {year_total} contributions this year")
    svg = f["svg"]
    for k, v in put.items():
        svg = svg.replace("{{" + k + "}}", v)
    return svg


if __name__ == "__main__":
    token = os.environ.get("GITHUB_TOKEN")
    data = from_graphql(token) if token else from_public()
    if len(data["days"]) < 360 or sum(x[1] for x in data["days"]) != data["total"]:
        sys.exit(f"Incomplete contribution data ({len(data['days'])} days); keeping the existing pictures.")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, mobile in (("activity", False), ("activity-mobile", True)):
        (OUT / f"{name}.svg").write_text(picture(data, mobile), encoding="utf-8", newline="\n")
    print({k: v for k, v in data.items() if k != "days"})
