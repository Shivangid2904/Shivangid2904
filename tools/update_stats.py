"""Redraws the live statistics cards from GitHub's own data.

    python tools/update_stats.py [login]

Standard library only. In GitHub Actions it uses the workflow's built-in
GITHUB_TOKEN (GraphQL). Without a token it falls back to GitHub's public REST
API and public contribution calendar. If the data looks incomplete it exits
with an error and leaves the existing cards untouched.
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
BG, BG2, CARD = "#080D1B", "#10182B", "#111A2D"
GOLD, CHAMP = "#D6B77A", "#EAD9B5"
TEXT, SUB, MUTED, LINE = "#F3EBDD", "#B8B5B0", "#888DA0", "#66563F"
LEVELS = ["#1A2440", "#4A4350", "#7D6A50", "#B3965F", "#EAD9B5"]
SERIF = "'Palatino Linotype','Book Antiqua',Palatino,Georgia,'Noto Serif',serif"
SANS = "'Segoe UI',-apple-system,Roboto,Helvetica,Arial,'Noto Sans',sans-serif"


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
def t(x, y, s, size, fill=TEXT, fam=SANS, anchor="start", extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" {extra}>{html.escape(str(s))}</text>'


def star(x, y, r, fill="url(#gold)"):
    q, k = r * .62, r * .075
    return (f'<path fill="{fill}" d="M{x:.1f} {y - r:.1f}Q{x + k:.1f} {y - k:.1f} {x + q:.1f} {y:.1f}Q{x + k:.1f} {y + k:.1f} {x:.1f} {y + r:.1f}'
            f'Q{x - k:.1f} {y + k:.1f} {x - q:.1f} {y:.1f}Q{x - k:.1f} {y - k:.1f} {x:.1f} {y - r:.1f}Z"/>')


def head(x, y, s, size, r):
    return star(x + r * .62, y - size * .33, r) + t(x + r * 1.24 + 14, y, s, size, TEXT, SERIF, extra='font-weight="700"')


def doc(w, h, body, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" role="img" aria-label="{html.escape(label)}"><title>{html.escape(label)}</title><defs>'
            f'<linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F3E6C8"/><stop offset=".5" stop-color="{CHAMP}"/><stop offset="1" stop-color="{GOLD}"/></linearGradient>'
            f'<linearGradient id="card" x1="0" y1="0" x2=".6" y2="1"><stop offset="0" stop-color="{CARD}"/><stop offset="1" stop-color="{BG}"/></linearGradient>'
            f'<linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8A7450"/><stop offset=".5" stop-color="{LINE}"/><stop offset="1" stop-color="{GOLD}"/></linearGradient>'
            f'<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{GOLD}" stop-opacity=".34"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></linearGradient>'
            f'<radialGradient id="glow"><stop offset="0" stop-color="{CHAMP}" stop-opacity=".42"/><stop offset=".35" stop-color="{GOLD}" stop-opacity=".13"/><stop offset="1" stop-color="{GOLD}" stop-opacity="0"/></radialGradient>'
            f"</defs>{body}</svg>\n")


def card(x, y, w, h, r):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#card)" stroke="url(#edge)" stroke-width="1.300"/>'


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


def heat(x, y, weeks, step, fs):
    out, size, last, last_x = "", step * .80, None, -99
    for i, w in enumerate(weeks):
        for d in w:
            row = (dt.date.fromisoformat(d[0]).weekday() + 1) % 7
            out += f'<rect x="{x + i * step:.1f}" y="{y + row * step:.1f}" width="{size:.1f}" height="{size:.1f}" rx="{size * .22:.1f}" fill="{LEVELS[d[2]]}"/>'
        m = month(w[0][0])
        if m != last and i - last_x >= 3 and i < len(weeks) - 1:
            out += t(x + i * step, y + 7 * step + fs * 1.05, m, fs, SUB)
            last_x = i
        last = m
    return out


def stats_card(d, mobile):
    W, H, f = (600, 610, 1.42) if mobile else (408, 492, 1)
    x0 = 4 if mobile else 10
    b = card(x0, 4, W - x0 - 4, H - 8, 18 if mobile else 14) + head(x0 + 24, 62 if mobile else 48, "GitHub Stats", 38 if mobile else 28, 17 if mobile else 13)
    b += star(W - 42, 50 if mobile else 38, 15 if mobile else 12)
    cx, cy, R = (150, 190, 82) if mobile else (100, 146, 60)
    b += (f'<circle cx="{cx}" cy="{cy}" r="{R * 1.5}" fill="url(#glow)" opacity=".5"/><circle cx="{cx}" cy="{cy}" r="{R}" fill="{BG}" stroke="url(#gold)" stroke-width="{4 * f:.1f}"/>'
          f'<circle cx="{cx}" cy="{cy}" r="{R + 7 * f:.1f}" stroke="{LINE}" stroke-width=".8"/>'
          + t(cx, cy + 8 * f, f"{d['stars']:,}", 36 * f, CHAMP, SERIF, "middle") + t(cx, cy + 30 * f, "Total Star" + ("" if d["stars"] == 1 else "s"), 14.5 * f, TEXT, SANS, "middle"))
    lx, fs, gap = (278, 26, 50) if mobile else (188, 19, 38)
    for i, (n, lab) in enumerate([(d["repos"], "Public repos"), (d["followers"], "Followers"), (d["following"], "Following")]):
        y = cy - gap + i * gap + fs * .35
        b += star(lx, y - fs * .34, 8 * f) + t(lx + 17 * f, y, f"{n:,}", fs, CHAMP, SERIF, extra='font-weight="700"') + t(lx + (17 + 36) * f, y, lab, fs * .97, TEXT)
    ty = 332 if mobile else 252
    b += t(x0 + 24, ty, f"{d['total']:,} contributions in the last year", 25 if mobile else 18.5, TEXT)
    n = 22 if mobile else 18
    step = (W - x0 - 4 - 48) / n
    b += t(x0 + 24, ty + 25 * f, f"Most recent {n} weeks", 19 if mobile else 14.5, MUTED) + heat(x0 + 24, ty + 40 * f, weeks_of(d["days"])[-n:], step, 19 if mobile else 14.5)
    return doc(W, H, b, f"GitHub stats: {d['stars']} total stars, {d['repos']} public repositories, {d['followers']} followers, {d['following']} following, {d['total']} contributions in the last year")


def activity_card(d, mobile):
    W, H = (600, 640) if mobile else (1200, 290)
    cur, longest = streaks(d["days"])
    active = sum(1 for x in d["days"] if x[1])
    b = card(4, 4, W - 8, H - 8, 18 if mobile else 14) + head(28, 64 if mobile else 50, "Contribution Activity", 38 if mobile else 28, 17 if mobile else 13)
    tiles = [(cur, "Current streak", "day" + "s" * (cur != 1)), (longest, "Longest streak", "day" + "s" * (longest != 1)), (active, "Active days", "in 12 months")]
    for i, (n, lab, unit) in enumerate(tiles):
        if mobile:
            cx = 108 + i * 192
            b += t(cx, 156, n, 56, CHAMP, SERIF, "middle") + t(cx, 192, lab, 24, TEXT, SANS, "middle") + t(cx, 222, unit, 20, MUTED, SANS, "middle")
            if i:
                b += f'<path stroke="{LINE}" d="M{cx - 96} 112V218"/>'
        else:
            y = 104 + i * 62
            b += t(100, y + 16, n, 40, CHAMP, SERIF, "end") + t(118, y, lab, 18.5, TEXT) + t(118, y + 21, unit, 15, MUTED)
    weeks = weeks_of(d["days"])
    vals = [sum(x[1] for x in w) for w in weeks]
    px, py, pw, ph = (74, 290, 492, 270) if mobile else (356, 84, 806, 152)
    top = max(max(vals), 4)
    unit = next(u for u in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 5000) if top / u <= 4)
    ceil = unit * -(-top // unit)
    fs = 19 if mobile else 14.5
    for g in range(0, ceil + 1, unit):
        y = py + ph - ph * g / ceil
        b += f'<path stroke="{LINE}" stroke-width=".8" opacity="{.9 if g == 0 else .38}" d="M{px} {y:.1f}H{px + pw}"/>' + t(px - 12, y + fs * .34, g, fs, MUTED, SANS, "end")
    pts = [(px + pw * i / (len(vals) - 1), py + ph - ph * v / ceil) for i, v in enumerate(vals)]
    line = "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    b += f'<path fill="url(#area)" d="M{px} {py + ph}L{line}L{px + pw} {py + ph}Z"/><path stroke="{GOLD}" stroke-width="{2.4 if mobile else 1.8}" stroke-linejoin="round" d="M{line}"/>'
    b += "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{2.6 if mobile else 2.3}" fill="{CHAMP}"/>' for (x, y), v in zip(pts, vals) if v)
    if max(vals):
        i = vals.index(max(vals))
        b += f'<circle cx="{pts[i][0]:.1f}" cy="{pts[i][1]:.1f}" r="22" fill="url(#glow)"/>' + star(*pts[i], 14 if mobile else 11)
    last, last_i, gap = None, -99, 8 if mobile else 3
    for i, w in enumerate(weeks):
        m = month(w[0][0])
        if m != last and i - last_i >= gap and i < len(weeks) - 2:
            b += t(pts[i][0], py + ph + fs * 1.6, m, fs, SUB)
            last_i = i
        last = m
    b += t(px + pw, 262 if mobile else 48, "contributions per week, last 12 months", 20 if mobile else 15.5, MUTED, SANS, "end")
    return doc(W, H, b, f"Contribution activity: current streak {cur} days, longest streak {longest} days, {active} active days in the last 12 months")


if __name__ == "__main__":
    token = os.environ.get("GITHUB_TOKEN")
    data = from_graphql(token) if token else from_public()
    if len(data["days"]) < 360 or sum(x[1] for x in data["days"]) != data["total"]:
        sys.exit(f"Incomplete contribution data ({len(data['days'])} days); keeping the existing cards.")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, draw in (("stats", stats_card), ("activity", activity_card)):
        for mobile in (False, True):
            (OUT / f"{name}{'-mobile' if mobile else ''}.svg").write_text(draw(data, mobile), encoding="utf-8", newline="\n")
    print({k: v for k, v in data.items() if k != "days"}, "streaks", streaks(data["days"]))
