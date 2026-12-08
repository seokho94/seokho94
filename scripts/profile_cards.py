#!/usr/bin/env python3
"""프로필 README에 들어가는 Activity / Languages 카드(SVG)를 만든다.

외부 통계 서비스 없이 GitHub GraphQL API만 사용한다.
.github/workflows/profile-cards.yml 이 매일 실행해서 output 브랜치에 올린다.

로컬 실행:
    GITHUB_TOKEN=<token> GH_USER=seokho94 python scripts/profile_cards.py dist
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

API = "https://api.github.com/graphql"

# 언어 점수 = (코드 크기 ^ SIZE_WEIGHT) * (사용한 저장소 수 ^ COUNT_WEIGHT)
# 한 저장소의 큰 코드가 전체를 덮지 않도록 둘을 섞는다.
SIZE_WEIGHT = 0.5
COUNT_WEIGHT = 0.5
TOP_LANGS = 6

THEMES = {
    "light": {
        "bg": "#ffffff", "border": "#e4e2f3", "text": "#1e2032", "muted": "#6a6e8c",
        "a1": "#7c5cff", "a2": "#e0459b", "track": "#efedf8",
    },
    "dark": {
        "bg": "#12141f", "border": "#272b44", "text": "#e7e8f7", "muted": "#8a8fb3",
        "a1": "#a78bfa", "a2": "#f472b6", "track": "#1f2236",
    },
}

SANS = ("'Segoe UI',-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo',"
        "'Malgun Gothic','Noto Sans KR',Helvetica,Arial,sans-serif")
MONO = "ui-monospace,SFMono-Regular,'Cascadia Code',Consolas,Menlo,monospace"
W, H = 480, 220


def gql(query, token, **variables):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
    if body.get("errors"):
        sys.exit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]


CALENDAR = "contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }"


def fetch(login, token):
    user = gql(
        """query($login: String!) {
          user(login: $login) {
            createdAt
            contributionsCollection { contributionYears %s }
            repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
              totalCount
              nodes { languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
                edges { size node { name color } } } }
            }
          }
        }""" % CALENDAR, token, login=login)

    years = user["contributionsCollection"]["contributionYears"]
    fields = " ".join(
        f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") {{ {CALENDAR} }}'
        for y in years)
    by_year = gql(f"query($login: String!) {{ user(login: $login) {{ {fields} }} }}", token, login=login)
    return user, by_year


def days_of(calendar):
    return [(d["date"], d["contributionCount"]) for w in calendar["weeks"] for d in w["contributionDays"]]


def activity_stats(user, by_year):
    last_year = user["contributionsCollection"]["contributionCalendar"]
    recent = days_of(last_year)

    all_days = {}
    total_all = 0
    for coll in by_year.values():
        cal = coll["contributionCalendar"]
        total_all += cal["totalContributions"]
        all_days.update(days_of(cal))
    all_days.update(recent)
    series = [c for _, c in sorted(all_days.items())]

    longest = run = 0
    for c in series:
        run = run + 1 if c else 0
        longest = max(longest, run)

    current = 0
    tail = [c for _, c in recent]
    if tail and tail[-1] == 0:  # 오늘 아직 기여가 없으면 어제부터 센다
        tail = tail[:-1]
    for c in reversed(tail):
        if not c:
            break
        current += 1

    weekly = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in last_year["weeks"]]
    return {
        "year_total": last_year["totalContributions"],
        "all_total": total_all,
        "current": current,
        "longest": longest,
        "weekly": weekly,
        "since": user["createdAt"][:4],
    }


def language_stats(user):
    sizes, counts, colors = {}, {}, {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + edge["size"]
            counts[name] = counts.get(name, 0) + 1
            colors[name] = edge["node"]["color"] or "#8b8fa8"
    scores = {n: sizes[n] ** SIZE_WEIGHT * counts[n] ** COUNT_WEIGHT for n in sizes}
    total = sum(scores.values()) or 1
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

    if len(ranked) > TOP_LANGS:
        top = ranked[:TOP_LANGS - 1]
        rest = sum(s for _, s in ranked[TOP_LANGS - 1:])
        langs = [(n, s / total, colors[n]) for n, s in top] + [("Other", rest / total, "#8b8fa8")]
    else:
        langs = [(n, s / total, colors[n]) for n, s in ranked]
    return {"langs": langs, "repos": user["repositories"]["totalCount"]}


def head(title, t):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}">
<title>{escape(title)}</title>
<style>
  text{{font-family:{SANS};fill:{t['text']}}}
  .mono{{font-family:{MONO}}}
  .lbl{{font-size:11px;font-weight:600;letter-spacing:1.6px;fill:{t['muted']}}}
  .muted{{fill:{t['muted']}}}
  .fade{{animation:fade .7s ease-out both}}
  .grow{{animation:grow .9s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:50% 100%}}
  .wide{{animation:wide 1s cubic-bezier(.2,.8,.2,1) both;transform-box:fill-box;transform-origin:0 50%}}
  @keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
  @keyframes grow{{from{{transform:scaleY(0)}}to{{transform:scaleY(1)}}}}
  @keyframes wide{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
  @media (prefers-reduced-motion:reduce){{.fade,.grow,.wide{{animation:none}}}}
</style>
<defs>
  <linearGradient id="g" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{t['a1']}"/><stop offset="1" stop-color="{t['a2']}"/>
  </linearGradient>
  <linearGradient id="gs" x1="24" y1="0" x2="{W - 24}" y2="0" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="{t['a1']}"/><stop offset="1" stop-color="{t['a2']}"/>
  </linearGradient>
</defs>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="14" fill="{t['bg']}" stroke="{t['border']}"/>
"""


def activity_svg(s, t, login):
    out = [head(f"{login}'s GitHub activity", t)]
    out.append(f'<text x="24" y="36" class="lbl mono">ACTIVITY</text>')
    out.append(f'<text x="{W - 24}" y="36" text-anchor="end" class="lbl mono">SINCE {s["since"]}</text>')
    out.append(f'<g class="fade"><text x="22" y="94" font-size="46" font-weight="800" letter-spacing="-1" fill="url(#g)" style="fill:url(#g)">{s["year_total"]:,}</text>')
    out.append(f'<text x="24" y="117" font-size="13" class="muted">지난 1년간의 기여</text></g>')

    stats = [("전체 기여", f'{s["all_total"]:,}', ""), ("현재 연속", str(s["current"]), "일"),
             ("최장 연속", str(s["longest"]), "일")]
    for i, (label, value, unit) in enumerate(stats):
        x = 214 + i * 88
        out.append(f'<g class="fade" style="animation-delay:{.15 + i * .1:.2f}s">'
                   f'<text x="{x}" y="84" font-size="22" font-weight="700">{value}'
                   f'<tspan font-size="12" font-weight="500" class="muted" dx="2">{unit}</tspan></text>'
                   f'<text x="{x}" y="106" font-size="12" class="muted">{label}</text></g>')

    weekly = s["weekly"]
    top, bottom, left, width = 140, 192, 24, W - 48
    step = width / len(weekly)
    bw = max(step * .62, 2)
    peak = max(weekly) or 1
    for i, c in enumerate(weekly):
        x = left + i * step + (step - bw) / 2
        if c:
            h = max(3.0, c / peak * (bottom - top))
            out.append(f'<rect x="{x:.1f}" y="{bottom - h:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="1.5" '
                       f'fill="url(#gs)" class="grow" style="animation-delay:{.3 + i * .012:.3f}s"/>')
        else:
            out.append(f'<rect x="{x:.1f}" y="{bottom - 2}" width="{bw:.1f}" height="2" rx="1" fill="{t["track"]}"/>')
    out.append(f'<text x="24" y="209" font-size="10" class="muted mono">52주 전</text>')
    out.append(f'<text x="{W - 24}" y="209" font-size="10" text-anchor="end" class="muted mono">이번 주</text>')
    out.append("</svg>\n")
    return "\n".join(out)


def languages_svg(s, t, login):
    out = [head(f"{login}'s most used languages", t)]
    out.append(f'<text x="24" y="36" class="lbl mono">TOP LANGUAGES</text>')
    out.append(f'<text x="{W - 24}" y="36" text-anchor="end" class="lbl mono">{s["repos"]} PUBLIC REPOS</text>')

    langs = s["langs"]
    bx, by, bwid, bh = 24, 58, W - 48, 12
    out.append(f'<clipPath id="bar"><rect x="{bx}" y="{by}" width="{bwid}" height="{bh}" rx="6"/></clipPath>')
    out.append(f'<g clip-path="url(#bar)"><g class="wide"><rect x="{bx}" y="{by}" width="{bwid}" height="{bh}" fill="{t["track"]}"/>')
    x = bx
    for _, pct, color in langs:
        w = pct * bwid
        out.append(f'<rect x="{x:.2f}" y="{by}" width="{max(w - 2, 0):.2f}" height="{bh}" fill="{color}"/>')
        x += w
    out.append("</g></g>")

    best = langs[0][1] if langs else 1
    col_w = (W - 48 - 24) / 2
    for i, (name, pct, color) in enumerate(langs):
        cx = 24 + (i % 2) * (col_w + 24)
        cy = 108 + (i // 2) * 38
        out.append(f'<g class="fade" style="animation-delay:{.2 + i * .08:.2f}s">'
                   f'<circle cx="{cx + 5}" cy="{cy - 5}" r="5" fill="{color}"/>'
                   f'<text x="{cx + 18}" y="{cy}" font-size="14" font-weight="600">{escape(name)}</text>'
                   f'<text x="{cx + col_w}" y="{cy}" font-size="12.5" text-anchor="end" class="muted mono">{pct * 100:.1f}%</text>'
                   f'<rect x="{cx}" y="{cy + 9}" width="{col_w:.1f}" height="3" rx="1.5" fill="{t["track"]}"/>'
                   f'<rect x="{cx}" y="{cy + 9}" width="{col_w * pct / best:.1f}" height="3" rx="1.5" fill="{color}" class="wide" '
                   f'style="animation-delay:{.3 + i * .08:.2f}s"/></g>')
    out.append("</svg>\n")
    return "\n".join(out)


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "dist"
    token = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN 이 필요합니다.")
    login = os.environ.get("GH_USER", "seokho94")

    user, by_year = fetch(login, token)
    act, lang = activity_stats(user, by_year), language_stats(user)

    os.makedirs(out_dir, exist_ok=True)
    for theme, t in THEMES.items():
        for name, svg in (("activity", activity_svg(act, t, login)), ("languages", languages_svg(lang, t, login))):
            with open(os.path.join(out_dir, f"{name}-{theme}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(svg)

    print(f"[{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC] {login}: "
          f"{act['year_total']} contributions (all {act['all_total']}), streak {act['current']}/{act['longest']}, "
          f"langs {[n for n, _, _ in lang['langs']]}")


if __name__ == "__main__":
    main()
