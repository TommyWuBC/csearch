"""How-it-works diagram: query lane (local) and ask lane (Claude), pulses trace one question through.

python3 scripts/readme/diagram.py REPO -> REPO/.github/assets/how-{light,dark}.svg
"""
import sys
from html import escape
from pathlib import Path

repo = Path(sys.argv[1])
C = 7.0  # loop seconds
THEMES = {
    "light": dict(paper="#F4F6F8", lane="#E9EDF2", node="#FFFFFF", ink="#1D2733", muted="#55626E",
                  rule="#B9C3CC", hl="#FFE24A", onhl="#1D2733", pulse="#1D2733"),
    "dark": dict(paper="#161E27", lane="#1C2733", node="#202C39", ink="#E8EEF3", muted="#A7B3BE",
                 rule="#4A5968", hl="#E9C93B", onhl="#1A1F24", pulse="#E8EEF3"),
}
# id: (x, y, w, h, title, sub)
NODES = {
    "q": (48, 96, 150, 48, "Your question", ""),
    "k": (244, 58, 196, 54, "Keyword index", "SQLite FTS5, BM25"),
    "v": (244, 128, 196, 54, "Vector index", "Granite embeddings, sqlite-vec"),
    "f": (490, 93, 176, 54, "Rank fusion", "RRF and a path prior"),
    "t": (716, 96, 160, 48, "Top 5 results", ""),
    "p": (490, 240, 176, 54, "Haiku picks 5", "from the top 100"),
    "o": (716, 240, 176, 54, "Sonnet orders them", ""),
    "a": (244, 316, 196, 54, "Claude Code agent", "Read, Grep, Glob; 30 s cap"),
    "vote": (942, 262, 112, 54, "Vote", "agreement first"),
    "ans": (1100, 264, 132, 50, "Answer", ""),
}
# path, start, end (seconds into the loop)
EDGES = [
    ("M198 120 C221 120 221 85 244 85", 0.0, 0.5),
    ("M198 120 C221 120 221 155 244 155", 0.0, 0.5),
    ("M440 85 C465 85 465 120 490 120", 0.5, 1.0),
    ("M440 155 C465 155 465 120 490 120", 0.5, 1.0),
    ("M666 120 H716", 1.0, 1.4),
    ("M578 147 V240", 1.0, 1.5),
    ("M666 267 H716", 1.5, 2.3),
    ("M892 267 C917 267 917 280 942 280", 2.3, 2.8),
    ("M123 144 V323 Q123 343 143 343 H244", 0.0, 1.2),
    ("M440 343 H902 C922 343 922 300 942 300", 1.2, 3.3),
    ("M1054 289 H1100", 3.3, 3.7),
]
def pct(t):
    return f"{t / C * 100:.2f}%"


def svg(t):
    edges, pulses, kf = [], [], []
    for i, (d, s, e) in enumerate(EDGES):
        edges.append(f'<path class="edge" d="{d}"/>')
        kf.append(f"@keyframes p{i}{{0%,{pct(s)}{{offset-distance:0%;opacity:0}}{pct(s + .01)}{{opacity:1}}"
                  f"{pct(e - .01)}{{opacity:1}}{pct(e)},100%{{offset-distance:100%;opacity:0}}}}")
        pulses.append(f'<circle class="pulse" r="4" style="offset-path:path(\'{d}\');animation:p{i} {C}s linear infinite"/>')
    nodes = []
    for key, (x, y, w, h, title, sub) in NODES.items():
        cls = "ans" if key == "ans" else "node"
        nodes.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}" rx="8"/>')
        if key == "ans":
            nodes.append(f'<rect class="mark" x="{x}" y="{y}" width="{w}" height="{h}" rx="8"/>')
        ty = y + h / 2 + (5 if not sub else -3)
        nodes.append(f'<text class="title{" onhl" if key == "ans" else ""}" x="{x + 14}" y="{ty:.0f}">{escape(title)}</text>')
        if sub:
            nodes.append(f'<text class="sub" x="{x + 14}" y="{ty + 18:.0f}">{escape(sub)}</text>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 400" width="1280" height="400" role="img" aria-labelledby="t d">
  <title id="t">How csearch answers a question</title>
  <desc id="d">csearch query, on your machine: the question goes to a keyword index (SQLite FTS5, BM25) and a vector index (Granite embeddings in sqlite-vec); rank fusion merges them into the top 5 results. csearch ask adds Claude: Haiku picks 5 of the top 100 and Sonnet orders them, while a Claude Code agent searches the repo with Read, Grep and Glob; a vote puts places both found first.</desc>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .lanelabel {{ font-size: 14px; fill: {t["muted"]}; }}
    .lanelabel tspan {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; fill: {t["ink"]}; }}
    .node {{ fill: {t["node"]}; stroke: {t["rule"]}; stroke-width: 1; }}
    .ans {{ fill: {t["node"]}; stroke: {t["rule"]}; stroke-width: 1; }}
    .mark {{ fill: {t["hl"]}; transform-box: fill-box; transform-origin: left center; }}
    .title {{ font-size: 15px; fill: {t["ink"]}; }}
    .onhl {{ fill: {t["onhl"]}; font-weight: 600; }}
    .sub {{ font-size: 12px; fill: {t["muted"]}; }}
    .note {{ font-size: 13px; fill: {t["muted"]}; }}
    .edge {{ fill: none; stroke: {t["rule"]}; stroke-width: 1.5; }}
    .pulse {{ fill: {t["pulse"]}; opacity: 0; }}
    @media (prefers-reduced-motion: no-preference) {{
      .mark {{ animation: mark {C}s cubic-bezier(.2,.7,.2,1) infinite; }}
      @keyframes mark {{ 0%,{pct(3.7)} {{ transform: scaleX(0); opacity: 1; }} {pct(4.2)},{pct(C - .3)} {{ transform: scaleX(1); opacity: 1; }} 100% {{ transform: scaleX(1); opacity: 0; }} }}
      {"".join(kf)}
    }}
    @media (prefers-reduced-motion: reduce) {{ .pulse {{ display: none; }} }}
  </style>
  <rect width="1280" height="400" rx="12" fill="{t["paper"]}"/>
  <rect x="24" y="212" width="1232" height="172" rx="10" fill="{t["lane"]}"/>
  <text class="lanelabel" x="48" y="44"><tspan>csearch query</tspan> runs on your machine</text>
  <text class="lanelabel" x="48" y="240"><tspan>csearch ask</tspan> adds Claude</text>
  <text class="note" x="892" y="125">about 0.3 s, no API key</text>
  <text class="note" x="1100" y="338">about 5 to 9 s, 3 to 5¢</text>
  {"".join(edges)}
  {"".join(nodes)}
  {"".join(pulses)}
</svg>
'''


for name, t in THEMES.items():
    (repo / f".github/assets/how-{name}.svg").write_text(svg(t))
print("ok")
