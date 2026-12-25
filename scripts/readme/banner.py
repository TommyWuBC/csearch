"""Animated README banner: two real csearch runs, typed, searched and marked, looping.

The commands, results and timings are copied from real runs on 2026-12-25 (fixture repo; csearch's own
code). Re-run them and update SCENES if the code they point at changes; the asserts catch moved lines.

python3 scripts/readme/banner.py REPO [preview_seconds ...]
Writes REPO/.github/assets/banner-{light,dark}.svg; with preview times, writes paused frames next to this script.
"""
import sys
from html import escape
from pathlib import Path

repo = Path(sys.argv[1])
previews = [float(x) for x in sys.argv[2:]]
SCENE, TOTAL = 9.0, 18.0
CW = 8.4  # 14px monospace advance, enforced with textLength
PITCH, ANCHOR_Y = 16, 140

SCENES = [
    dict(
        cmd='csearch query "where do we validate the checkout form"',
        file="checkout.py",
        src=(repo / "tests/fixture_repo/checkout.py").read_text().splitlines(),
        results=["checkout.py:6-15", "checkout.py:1-3", "checkout.py:18-21"],
        spans=[(6, 15), (1, 3), (18, 21)],
        status="3 results in 0.27 s, on your machine",
        scroll_from=None,
    ),
    dict(
        cmd='csearch ask "how are keyword and vector results merged?"',
        file="src/csearch/core/search/fuse.py",
        src=(repo / "src/csearch/core/search/fuse.py").read_text().splitlines(),
        results=["src/csearch/core/search/fuse.py:53-104", "src/csearch/core/engine.py:185-249",
                 "src/csearch/core/search/fuse.py:107-110", "src/csearch/core/search/retrieve.py:23-44",
                 "src/csearch/ask.py:195-218"],
        spans=[(53, 104), (107, 110)],
        status="5 results in 5.0 s with Claude, 3¢",
        scroll_from=4,
    ),
]
assert SCENES[0]["src"][5].startswith("def checkCheckoutFields")
assert SCENES[1]["src"][52].startswith("def reciprocal_rank_fuse")

THEMES = {
    "light": dict(paper="#F4F6F8", ink="#1D2733", muted="#55626E", faint="#6E7A86", gutter="#A3ADB6",
                  hl="#FFE24A", onhl="#1D2733", cand=".32"),
    "dark": dict(paper="#161E27", ink="#E8EEF3", muted="#A7B3BE", faint="#8592A0", gutter="#4F5D6A",
                 hl="#E9C93B", onhl="#1A1F24", cand=".16"),
}

def pct(t):
    return f"{t / TOTAL * 100:.3f}%"
T_IN, T_TYPE0, T_TYPE1, T_ENTER = 0.4, 0.4, 2.0, 2.2
T_SEARCH1, T_BAND1, T_RES0, T_STATUS, T_OUT0 = 3.0, 3.5, 3.3, 4.2, 8.5


def keyframes(t):
    """Shared timeline (one scene = first half of the loop)."""
    res = "".join(
        f"@keyframes res{i}{{0%,{pct(T_RES0 + .15 * i)}{{opacity:0;transform:translateX(-6px)}}"
        f"{pct(T_RES0 + .15 * i + .25)},100%{{opacity:1;transform:none}}}}"
        for i in range(5))
    typing = "".join(
        f"@keyframes type{k}{{0%,{pct(T_TYPE0)}{{transform:translateX(0);animation-timing-function:steps({len(s['cmd'])},end)}}"
        f"{pct(T_TYPE1)},100%{{transform:translateX({len(s['cmd']) * CW:.1f}px)}}}}"
        f"@keyframes caret{k}{{0%,{pct(T_TYPE0)}{{opacity:1;transform:translateX(0);animation-timing-function:steps({len(s['cmd'])},end)}}"
        f"{pct(T_TYPE1)},{pct(T_ENTER - .01)}{{opacity:1;transform:translateX({len(s['cmd']) * CW:.1f}px)}}"
        f"{pct(T_ENTER)},100%{{opacity:0;transform:translateX({len(s['cmd']) * CW:.1f}px)}}}}"
        for k, s in enumerate(SCENES))
    scroll = "".join(
        f"@keyframes scroll{k}{{0%,{pct(T_ENTER)}{{transform:translateY({(53 - s['scroll_from']) * PITCH}px);"
        f"animation-timing-function:cubic-bezier(.65,0,.25,1)}}{pct(T_SEARCH1)},100%{{transform:none}}}}"
        for k, s in enumerate(SCENES) if s["scroll_from"])
    return (
        f"@keyframes scene{{0%{{opacity:0}}{pct(T_IN)},{pct(T_OUT0)}{{opacity:1}}50%,100%{{opacity:0}}}}"
        f"@keyframes cand{{0%,{pct(T_ENTER)}{{opacity:0}}{pct(T_SEARCH1 - .2)},100%{{opacity:var(--cand)}}}}"
        f"@keyframes band{{0%,{pct(T_SEARCH1)}{{transform:scaleX(0);animation-timing-function:cubic-bezier(.2,.7,.2,1)}}"
        f"{pct(T_BAND1)},100%{{transform:scaleX(1)}}}}"
        f"@keyframes draw{{0%,{pct(T_RES0)}{{stroke-dashoffset:var(--len)}}{pct(T_RES0 + .5)},100%{{stroke-dashoffset:0}}}}"
        f"@keyframes status{{0%,{pct(T_STATUS)}{{opacity:0}}{pct(T_STATUS + .3)},100%{{opacity:1}}}}"
        "@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}"
        + res + typing + scroll)


def svg(t, preview=None):
    def anim(name, k, timing="linear"):
        delay = k * SCENE
        if preview is None:
            return f' style="animation:{name} {TOTAL}s {timing} {delay}s infinite both"'
        return (f' style="animation:{name} {TOTAL}s {timing} {delay - preview}s infinite both;'
                f'animation-play-state:paused"')

    out = []
    for k, s in enumerate(SCENES):
        width = len(s["cmd"]) * CW
        anchor = s["spans"][0][0]
        def ly(n, anchor=anchor):
            return ANCHOR_Y + (n - anchor) * PITCH

        last = len(s["results"]) - 1
        g = [f'<g class="scene s{k}"{anim("scene", k)}>']
        g.append(f'<text class="mono label" x="672" y="36">{escape(s["file"])}</text>')
        # code panel
        g.append(f'<g clip-path="url(#panel)"><g{anim(f"scroll{k}", k) if s["scroll_from"] else ""}>')
        for i, (a, b) in enumerate(s["spans"]):
            top, bottom = ly(a) - 13, ly(b) + 5
            g.append(f'<rect class="cand" x="657" y="{top}" width="567" height="{bottom - top}" rx="3"{anim("cand", k)}/>')
            if i == 0:
                g.append(f'<rect class="band" x="657" y="{top}" width="567" height="{bottom - top}" rx="3"{anim("band", k)}/>')
        a, b = s["spans"][0]
        for n, line in enumerate(s["src"], 1):
            shift = (53 - s["scroll_from"]) * PITCH if s["scroll_from"] else 0
            if not (ly(n) < 460 and ly(n) + shift > -40):
                continue
            line = line if len(line) <= 68 else line[:66] + "…"  # stay inside the marked band
            text = escape(line).replace(" ", " ")
            g.append(f'<text class="mono code num" x="644" y="{ly(n)}" text-anchor="end">{n}</text>'
                     f'<text class="mono code {"on" if a <= n <= b else "off"}" x="672" y="{ly(n)}"'
                     + (f' textLength="{len(line) * 7.8:.1f}" lengthAdjust="spacingAndGlyphs"' if line.strip() else "")
                     + f'>{text}</text>')
        g.append('</g></g>')
        # prompt: "$ " then the command, revealed by a sliding cover clipped to the command's box
        g.append('<text class="mono prompt" x="64" y="238">$</text>')
        g.append(f'<text class="mono cmd" x="82" y="238" textLength="{width:.1f}" lengthAdjust="spacingAndGlyphs">{escape(s["cmd"])}</text>')
        g.append(f'<g clip-path="url(#type{k})"><rect class="cover c{k}" x="82" y="222" width="{width + 12:.1f}" height="22"{anim(f"type{k}", k)}/></g>')
        g.append(f'<g class="caret"{anim(f"caret{k}", k)}><rect class="caretbar" x="82" y="225" width="8" height="17"/></g>')
        # results, the first one tied to the marked span
        for i, r in enumerate(s["results"]):
            g.append(f'<text class="mono {"top" if i == 0 else "res"}" x="64" y="{270 + 24 * i}" textLength="{len(r) * CW:.1f}" lengthAdjust="spacingAndGlyphs"{anim(f"res{i}", k)}>{escape(r)}</text>')
        x0 = 64 + len(s["results"][0]) * CW + 14
        g.append(f'<path class="link" d="M{x0:.1f} 265.5 H656" style="--len:{656 - x0:.1f};stroke-dasharray:{656 - x0:.1f};'
                 f'{anim("draw", k)[8:-1]}"/>')
        g.append(f'<circle class="dot" cx="{x0:.1f}" cy="265.5" r="3"{anim("res0", k)}/>')
        g.append(f'<text class="sans status" x="64" y="{270 + 24 * last + 34}"{anim("status", k)}>{escape(s["status"])}</text>')
        g.append('</g>')
        out.append("\n".join(g))

    clips = "".join(f'<clipPath id="type{k}"><rect x="82" y="222" width="{len(s["cmd"]) * CW + 12:.1f}" height="22"/></clipPath>'
                    for k, s in enumerate(SCENES))
    covers = "".join(f".c{k}{{transform:translateX({len(s['cmd']) * CW + 12:.1f}px)}}" for k, s in enumerate(SCENES))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 420" width="1280" height="420" role="img" aria-labelledby="t d">
  <title id="t">csearch: find code by what it does</title>
  <desc id="d">Two real runs. csearch query "where do we validate the checkout form" returns checkout.py lines 6 to 15 in 0.27 seconds on your machine. csearch ask "how are keyword and vector results merged?" returns fuse.py lines 53 to 104, the function reciprocal_rank_fuse, in 5.0 seconds with Claude. Each answer is highlighted in its file.</desc>
  <defs><clipPath id="panel"><rect x="600" y="50" width="624" height="356"/></clipPath>{clips}</defs>
  <style>
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 14px; }}
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .code {{ font-size: 13px; }}
    .label {{ font-size: 12px; fill: {t["muted"]}; }}
    .num {{ fill: {t["gutter"]}; }}
    .off {{ fill: {t["faint"]}; }}
    .on {{ fill: {t["onhl"]}; }}
    .band, .cand {{ fill: {t["hl"]}; transform-box: fill-box; transform-origin: left center; }}
    svg {{ --cand: {t["cand"]}; }}
    .cand {{ opacity: var(--cand); }}
    .prompt, .res {{ fill: {t["muted"]}; }}
    .cmd {{ fill: {t["ink"]}; }}
    .top {{ fill: {t["ink"]}; font-weight: 700; }}
    .status {{ font-size: 15px; fill: {t["muted"]}; }}
    .cover {{ fill: {t["paper"]}; }}
    {covers}
    .caret {{ opacity: 0; }}
    .caretbar {{ fill: {t["ink"]}; animation: blink 1s steps(1) infinite; }}
    .link {{ fill: none; stroke: {t["ink"]}; stroke-width: 1.5; }}
    .dot {{ fill: {t["ink"]}; }}
    .s1 {{ opacity: 0; }}
    {keyframes(t)}
    @media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
  </style>
  <rect width="1280" height="420" rx="12" fill="{t["paper"]}"/>
  <text class="mono" x="62" y="100" style="font-size:60px;font-weight:700" fill="{t["ink"]}">csearch</text>
  <text class="sans" x="64" y="146" font-size="26" fill="{t["ink"]}">Find code by what it does.</text>
  <text class="sans" x="64" y="176" font-size="16" fill="{t["muted"]}">Ask in plain English; get back the file and the exact lines.</text>
  <path d="M656.5 52 V404" stroke="{t["gutter"]}" stroke-width="1"/>
{chr(10).join(out)}
</svg>
'''


here = Path(__file__).parent  # preview frames land next to this script
for name, t in THEMES.items():
    (repo / f".github/assets/banner-{name}.svg").write_text(svg(t))
    for p in previews:
        (here / f"frame-{name}-{p:g}.svg").write_text(svg(t, p))
print("ok")
