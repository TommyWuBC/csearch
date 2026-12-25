"""Set-5 scorecard: csearch ask vs Claude Code grep, four small multiples, bars grow once on load.

python3 scripts/readme/chart.py REPO -> REPO/.github/assets/results-{light,dark}.svg
Numbers: experiments/2026-11-research/LOG.md "Set-5 result" (73 held-out questions, blind judging).
"""
import sys
from pathlib import Path

repo = Path(sys.argv[1])
SERIES = ["csearch ask", "Claude Code with grep (Sonnet)"]
PANELS = [  # title, better, max, (ask, grep), label format
    ("Right code in the top five", "higher is better", 100, (63 / 73 * 100, 61 / 73 * 100), lambda v: f"{v:.0f}%"),
    ("Right code ranked first", "higher is better", 100, (45 / 73 * 100, 41 / 73 * 100), lambda v: f"{v:.0f}%"),
    ("Median time per search", "lower is better", 10, (8.98, 8.0), lambda v: f"{v:.0f} s"),
    ("Cost per search", "lower is better", 0.12, (0.048, 0.109), lambda v: f"${v:.3f}"),
]
assert round(PANELS[0][3][0]) == 86 and round(PANELS[0][3][1]) == 84
THEMES = {  # series colors validated with the dataviz palette script (CVD, contrast, lightness band)
    "light": dict(paper="#F4F6F8", ink="#1D2733", muted="#55626E", rule="#D5DCE3", s=("#A27A00", "#3F78C8")),
    "dark": dict(paper="#161E27", ink="#E8EEF3", muted="#A7B3BE", rule="#2C3A47", s=("#B8941A", "#4E8DDE")),
}
W, H, PX, PW, BAR, MAXW = 1280, 246, 48, 296, 18, 196


def bar(x, y, w, h=BAR, r=4):
    w = max(w, r + 1)  # square at the baseline, 4px rounded data end
    return f"M{x} {y}h{w - r:.1f}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - r:.1f}z"


def svg(t):
    parts = []
    for p, (title, better, top, vals, fmt) in enumerate(PANELS):
        x = PX + p * PW
        parts.append(f'<text class="title" x="{x}" y="112">{title}</text>'
                     f'<text class="note" x="{x}" y="132">{better}</text>'
                     f'<path d="M{x - .5} 150V218" class="rule"/>')
        for i, v in enumerate(vals):
            y, w = 154 + i * 34, v / top * MAXW
            delay = .15 + p * .12 + i * .06
            parts.append(f'<path class="bar" d="{bar(x, y, w)}" fill="{t["s"][i]}" style="animation-delay:{delay:.2f}s"/>'
                         f'<text class="value" x="{x + w + 8:.1f}" y="{y + 14}" style="animation-delay:{delay + .45:.2f}s">{fmt(v)}</text>')
    legend = "".join(
        f'<rect x="{PX + i * 150}" y="40" width="12" height="12" rx="3" fill="{t["s"][i]}"/>'
        f'<text class="legend" x="{PX + i * 150 + 20}" y="51">{name}</text>' for i, name in enumerate(SERIES))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
  <title id="t">csearch ask vs Claude Code with grep on 73 unseen questions</title>
  <desc id="d">Right code in the top five: csearch ask 86%, Claude grep 84%. Right code ranked first: 62% vs 56%. Median time per search: 9 s vs 8 s. Cost per search: $0.048 vs $0.109.</desc>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-variant-numeric: tabular-nums; }}
    .title {{ font-size: 16px; fill: {t["ink"]}; }}
    .note, .caption {{ font-size: 13px; fill: {t["muted"]}; }}
    .legend {{ font-size: 14px; fill: {t["ink"]}; }}
    .value {{ font-size: 14px; fill: {t["ink"]}; }}
    .rule {{ stroke: {t["rule"]}; stroke-width: 1; fill: none; }}
    .bar {{ transform-box: fill-box; transform-origin: left center; }}
    @media (prefers-reduced-motion: no-preference) {{
      .bar {{ animation: grow .9s cubic-bezier(.2,.7,.2,1) both; }}
      .value {{ animation: show .4s ease-out both; }}
      @keyframes grow {{ from {{ transform: scaleX(0); }} }}
      @keyframes show {{ from {{ opacity: 0; }} }}
    }}
  </style>
  <rect width="{W}" height="{H}" rx="12" fill="{t["paper"]}"/>
  {legend}
  <text class="caption" x="{W - PX}" y="51" text-anchor="end">73 questions from 36 repos that no part of csearch was tuned on, judged blind</text>
  {"".join(parts)}
</svg>
'''


for name, t in THEMES.items():
    (repo / f".github/assets/results-{name}.svg").write_text(svg(t))
print("ok")
