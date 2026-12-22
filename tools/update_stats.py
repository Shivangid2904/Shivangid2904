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
BG, MOON = "#0A0A1C", "#F0DEC6"
LEVELS = ["#17162F", "#3D3272", "#6653A8", "#9D87D6", "#E6D8F6"]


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


def streaks(days):
    longest = run = 0
    for _, c, _ in days:
        run = run + 1 if c else 0
        longest = max(longest, run)
    tail = days if days[-1][1] else days[:-1]  # today may simply not have happened yet
    current = 0
    for _, c, _ in reversed(tail):
        if not c:
            break
        current += 1
    return current, longest


# ------------------------------------------------------------------ drawing
def at(x, y, markup):
    return f'<g transform="translate({x:.1f} {y:.1f})">{markup}</g>'


def number(x, y, n, face):
    out = ""
    for c in f"{n:,}":
        d, w = face["digits"][c]
        out += f'<path transform="translate({x:.1f} {y})" fill="{MOON}" d="{d}"/>'
        x += w
    return out


def month(date):
    return dt.date.fromisoformat(date).strftime("%b")


def weeks_of(days):
    """Sunday-first weeks, the way GitHub draws them."""
    weeks = []
    for d in days:
        if not weeks or dt.date.fromisoformat(d[0]).weekday() == 6:
            weeks.append([])
        weeks[-1].append(d)
    return weeks


def heat(x, y, weeks, step, face, drop):
    out, size, last, last_x = "", step * .78, None, -99
    for i, w in enumerate(weeks):
        for d in w:
            row = (dt.date.fromisoformat(d[0]).weekday() + 1) % 7
            out += f'<rect x="{x + i * step:.1f}" y="{y + row * step:.1f}" width="{size:.1f}" height="{size:.1f}" rx="{size * .24:.1f}" fill="{LEVELS[d[2]]}"/>'
        m = month(w[0][0])
        if m != last and i - last_x >= 3 and i < len(weeks) - 2:
            out += at(x + i * step, y + 7 * step + drop, face["months"][m])
            last_x = i
        last = m
    return out


def picture(d, mobile):
    face = TYPE["mobile" if mobile else "desktop"]
    longest = streaks(d["days"])[1]
    active = sum(1 for x in d["days"] if x[1])
    facts = [(d["total"], "contributions this past year"), (active, "active days"), (longest, "day longest streak"), (d["repos"], "public repositories")]
    L, H, N = face["labels"], face["heads"], face["notes"]
    if mobile:
        W, HT = 600, 700
        b = at(36, 66, H["GitHub Stats"]) + ""
        facts[0] = (d["total"], "yearly contributions")
        for (n, lab), x, y in zip(facts, (36, 330, 36, 330), (160, 160, 290, 290)):
            b += number(x, y, n, face) + at(x, y + 40, L[lab])
        b += at(36, 420, H["Contribution Activity"]) + heat(36, 456, weeks_of(d["days"])[-26:], 528 / 26, face, 28)
    else:
        W, HT = 1200, 300
        b = at(60, 58, H["GitHub Stats"]) + at(660, 58, H["Contribution Activity"])
        for i, (n, lab) in enumerate(facts):
            x, y = 60 + i % 2 * 290, 134 + i // 2 * 98
            b += number(x, y, n, face) + at(x, y + 29, L[lab])
        weeks = weeks_of(d["days"])
        step = 484 / len(weeks)
        b += heat(660, 104, weeks, step, face, 24)
        b += at(660, 236, N["Less"]) + "".join(f'<rect x="{710 + i * 18}" y="223" width="13" height="13" rx="3" fill="{c}"/>' for i, c in enumerate(LEVELS)) + at(808, 236, N["More"])
    label = html.escape(f"GitHub stats: {d['total']} contributions this past year, {active} active days, {longest} day longest streak, {d['repos']} public repositories")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{HT}" viewBox="0 0 {W} {HT}" preserveAspectRatio="none" fill="none" role="img" aria-label="{label}"><title>{label}</title>'
            f'<rect width="{W}" height="{HT}" fill="{BG}"/>{b}</svg>\n')


if __name__ == "__main__":
    token = os.environ.get("GITHUB_TOKEN")
    data = from_graphql(token) if token else from_public()
    if len(data["days"]) < 360 or sum(x[1] for x in data["days"]) != data["total"]:
        sys.exit(f"Incomplete contribution data ({len(data['days'])} days); keeping the existing pictures.")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, mobile in (("activity", False), ("activity-mobile", True)):
        (OUT / f"{name}.svg").write_text(picture(data, mobile), encoding="utf-8", newline="\n")
    print({k: v for k, v in data.items() if k != "days"}, "longest streak", streaks(data["days"])[1])
