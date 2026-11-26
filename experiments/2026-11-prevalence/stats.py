# Aggregate per-repo results -> repos.csv, results_<group>.csv, and markdown tables on stdout (pasted into REPORT.md).
# usage: uv run --directory <csearch> python -I stats.py <scratch_dir> <out_dir>   (out_dir = this folder)
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import stats

S, OUT = Path(sys.argv[1]), Path(sys.argv[2])
RNG = np.random.default_rng(0)
DUP = ["jscpd_pct", "funcs_in_pair_per_1k_0.6", "funcs_in_pair_per_1k_0.8", "funcs_in_pair_per_1k_0.95", "pairs_per_1k_0.6", "pairs_per_1k_0.8"]
METRICS = DUP + ["dedup_per_1k_commits"]
LABELS = {r["repo"]: r["label"] for r in csv.DictReader(open(OUT / "repo_labels.csv"))} if (OUT / "repo_labels.csv").exists() else {}


def load(group, res="results"):
    sel = {r["nameWithOwner"]: r for f in (OUT / "discover").glob(f"selected_{group}*.json") for r in json.loads(f.read_text())}
    rows = []
    for d in sorted((OUT / "results" / group).glob(f"{group}__*")):
        try:
            s = json.loads((d / "summary.json").read_text())
            h = json.loads((d / "history.json").read_text())
            if res != "results":
                s = json.loads((OUT / res / group / d.name / "summary.json").read_text())
        except OSError:
            continue
        name = d.name.split("__", 1)[1].replace("__", "/", 1)
        m = sel.get(name, {})
        row = {**{k: v for k, v in s.items() if k != "loc_by_lang"}, **{k: v for k, v in h.items() if k != "dedup_examples"}, "group": group, "repo": name, "dir": d.name}
        lb = s.get("loc_by_lang", {})
        row["py_share"] = round(lb.get("python", 0) / max(1, s["loc"]), 3)
        row["stars"], row["type"] = m.get("stargazerCount"), m.get("type", "")
        row["label"] = LABELS.get(name, "")
        row["age_days"] = round((h["last_commit"] - h["first_commit"]) / 86400) if h.get("first_commit") else None
        row["dedup_per_1k_commits"] = round(1000 * h["dedup_commits"] / h["commits"], 2) if h.get("commits") else None
        rows.append(row)
    return rows


def eligible(r):
    if r["loc"] < 10_000:
        return "loc<10k"
    if r["group"] == "ai" and (r["ai_commit_share"] or 0) < 0.30:
        return "ai_share<30%"
    if r["group"] == "control" and r["ai_commits"]:
        return "control has AI-tagged commits"
    if r["group"] == "recent" and (r["ai_commit_share"] or 0) >= 0.05:
        return "recent: ai_share>=5%"
    return ""


def vals(rows, m):
    return [r[m] for r in rows if r.get(m) is not None]


def q(x):
    x = np.asarray(x, float)
    return np.percentile(x, [25, 50, 75]) if len(x) else (math.nan,) * 3


def boot_median_diff(a, b, n=5000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = [np.median(RNG.choice(a, len(a))) - np.median(RNG.choice(b, len(b))) for _ in range(n)]
    return np.percentile(d, [2.5, 97.5])


def compare_table(a_rows, b_rows, a_name, b_name, metrics=METRICS):
    print(f"| metric | {a_name} median [IQR] | {b_name} median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |\n|---|---|---|---|---|")
    for m in metrics:
        a, b = vals(a_rows, m), vals(b_rows, m)
        if len(a) < 3 or len(b) < 3:
            continue
        (a1, am, a3), (b1, bm, b3) = q(a), q(b)
        lo, hi = boot_median_diff(a, b)
        p = stats.mannwhitneyu(a, b, alternative="two-sided").pvalue
        print(f"| {m} | {am:.2f} [{a1:.2f}–{a3:.2f}] (n={len(a)}) | {bm:.2f} [{b1:.2f}–{b3:.2f}] (n={len(b)}) | {am - bm:+.2f} [{lo:+.2f}, {hi:+.2f}] | {p:.3g} |")


def matched(a_rows, b_rows, b_name):
    pool, pairs = list(b_rows), []
    for r in sorted(a_rows, key=lambda r: -r["loc"]):
        same = [c for c in pool if (c["py_share"] >= 0.5) == (r["py_share"] >= 0.5)]
        if not same:
            continue
        c = min(same, key=lambda c: abs(math.log(c["loc"]) - math.log(r["loc"])))
        pool.remove(c)
        pairs.append((r, c))
    print(f"\nSize-matched AI vs {b_name}: {len(pairs)} pairs (nearest log-LOC, same Python-vs-JS/TS majority, without replacement)\n")
    print(f"| metric | AI median | matched {b_name} median | pairs AI>{b_name} | Wilcoxon p |\n|---|---|---|---|---|")
    for m in DUP:
        pr = [(a[m], c[m]) for a, c in pairs if a.get(m) is not None and c.get(m) is not None]
        w = stats.wilcoxon([p[0] for p in pr], [p[1] for p in pr]).pvalue
        print(f"| {m} | {np.median([p[0] for p in pr]):.2f} | {np.median([p[1] for p in pr]):.2f} | {sum(p[0] > p[1] for p in pr)}/{len(pr)} | {w:.3g} |")


def ols(a_rows, b_rows, b_name):
    print(f"\nAdjusted AI vs {b_name}: OLS on log1p(metric) ~ AI + log LOC + Python share + log authors + log age(days); AI effect as % change [bootstrap 95% CI]\n")
    print("| metric | AI effect |\n|---|---|")
    rows = a_rows + b_rows
    for m in DUP:
        rs = [r for r in rows if r.get(m) is not None and r.get("age_days") is not None]
        y = np.log1p([r[m] for r in rs])
        X = np.column_stack([np.ones(len(rs)), [r["group"] == "ai" for r in rs], np.log([r["loc"] for r in rs]), [r["py_share"] for r in rs],
                             np.log([max(1, r["authors"]) for r in rs]), np.log([r["age_days"] + 1 for r in rs])])
        beta = np.linalg.lstsq(X, y, rcond=None)[0][1]
        bs = []
        for _ in range(2000):
            i = RNG.integers(0, len(rs), len(rs))
            bs.append(np.linalg.lstsq(X[i], y[i], rcond=None)[0][1])
        lo, hi = np.percentile(bs, [2.5, 97.5])
        print(f"| {m} | {math.expm1(beta):+.0%} [{math.expm1(lo):+.0%}, {math.expm1(hi):+.0%}] |")


def within(ai):
    print("\n### Within-repo attribution: clone-introduction rate (distinct later copies per 1k lines), AI-tagged vs untagged commits, same repos\n")
    print("Repos need >=2,000 added source lines in each class. 'added' = lines added by those commits (git numstat, same file filter); "
          "'surv' = lines from those commits that survive at HEAD (git blame).\n")
    print("| threshold | denominator | repos | median AI-tagged | median untagged | median untagged, AI era only | repos AI>untagged | Wilcoxon p | pooled AI | pooled untagged | pooled ratio |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for th in (0.6, 0.8, 0.95):
        for den in ("added", "surv"):
            rs = [r for r in ai if r.get(f"rate_{den}_ai_{th}") is not None and r.get(f"rate_{den}_human_{th}") is not None
                  and r.get("added_ai", 0) >= 2000 and r.get("added_human", 0) >= 2000]
            if len(rs) < 5:
                continue
            a, h = [r[f"rate_{den}_ai_{th}"] for r in rs], [r[f"rate_{den}_human_{th}"] for r in rs]
            he = [r[f"rate_{den}_human_ai_era_{th}"] for r in rs if r.get(f"rate_{den}_human_ai_era_{th}") is not None]
            key = "added" if den == "added" else "surviving"
            pa = 1000 * sum(r[f"clones_ai_{th}"] for r in rs) / sum(r[f"{key}_ai"] for r in rs)
            ph = 1000 * sum(r[f"clones_human_{th}"] for r in rs) / sum(r[f"{key}_human"] for r in rs)
            print(f"| {th} | {den} | {len(rs)} | {np.median(a):.2f} | {np.median(h):.2f} | {np.median(he) if he else math.nan:.2f} | "
                  f"{sum(x > y for x, y in zip(a, h))}/{len(rs)} | {stats.wilcoxon(a, h).pvalue:.3g} | {pa:.2f} | {ph:.2f} | {pa / ph:.2f} |")


def main():
    raw = {g: load(g) for g in ("ai", "control", "recent")}
    with open(OUT / "repos.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "url", "analyzed_sha", "stars", "type", "label", "ai_commit_share", "ai_added_share", "loc", "functions", "commits", "authors",
                    "first_commit", "last_commit", "included", "excluded_reason"])
        for rows in raw.values():
            for r in rows:
                why = eligible(r)
                w.writerow([r["group"], f"https://github.com/{r['repo']}", r["head"], r["stars"], r["type"], r["label"], r["ai_commit_share"], r["ai_added_share"],
                            r["loc"], r["functions"], r["commits"], r["authors"], r["first_commit"], r["last_commit"], not why, why])
    for g, rows in raw.items():
        keys = sorted({k for r in rows for k in r})
        with open(OUT / f"results_{g}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    G = {g: [r for r in rows if not eligible(r)] for g, rows in raw.items()}
    ai, ctl, rec = G["ai"], G["control"], G["recent"]
    print("## Sample\n")
    for g, rows in raw.items():
        why = [eligible(r) for r in rows]
        print(f"- {g}: analysed {len(rows)}, included {len(G[g])}; excluded: " + ", ".join(f"{k} {why.count(k)}" for k in sorted(set(why) - {''})))
    print("\n| covariate | AI | control (pre-2022 snapshot) | recent untagged |\n|---|---|---|---|")
    for k in ("loc", "functions", "stars", "authors", "age_days", "commits", "py_share", "ai_commit_share", "ai_added_share"):
        cells = []
        for rows in (ai, ctl, rec):
            v = vals(rows, k)
            cells.append("—" if not v else "{:.3g} [{:.3g}–{:.3g}]".format(*np.percentile(v, [50, 25, 75])))
        print(f"| {k} | " + " | ".join(cells) + " |")
    print("\nTools among AI-tagged commits (AI group):", dict(sorted({t: sum((r.get("tools") or {}).get(t, 0) for r in ai) for t in
                                                                   {t for r in ai for t in (r.get("tools") or {})}}.items(), key=lambda x: -x[1])))
    for b_rows, b_name in ((ctl, "control"), (rec, "recent")):
        print(f"\n## AI vs {b_name}\n")
        compare_table(ai, b_rows, "AI", b_name)
        matched(ai, b_rows, b_name)
        ols(ai, b_rows, b_name)
    print("\n## Sensitivity\n")
    if (OUT / "results_strict").exists():
        St = {g: [r for r in load(g, "results_strict") if not eligible(r)] for g in ("ai", "control", "recent")}
        print("\n### Strict file filter (also drops configs/, integration/, demos/, samples/, egs/, recipes/, benchmarks/, templates/, playground/)\n")
        compare_table(St["ai"], St["control"], "AI", "control", DUP)
        print()
        compare_table(St["ai"], St["recent"], "AI", "recent", DUP)
    if LABELS:
        print("\n### Products only (drop repos hand-labelled 'collection' or 'research', same rule for all groups)\n")
        P = {g: [r for r in rows if r["label"] in ("", "product")] for g, rows in G.items()}
        print("n:", {g: len(v) for g, v in P.items()}, "\n")
        compare_table(P["ai"], P["control"], "AI", "control", DUP)
        print()
        compare_table(P["ai"], P["recent"], "AI", "recent", DUP)
    for lang, sel in (("JS/TS-majority", lambda r: r["py_share"] < 0.5), ("Python-majority", lambda r: r["py_share"] >= 0.5)):
        print(f"\n### {lang} repos only\n")
        compare_table([r for r in ai if sel(r)], [r for r in ctl if sel(r)], "AI", "control", DUP[:3])
        print()
        compare_table([r for r in ai if sel(r)], [r for r in rec if sel(r)], "AI", "recent", DUP[:3])
    post = [r for r in raw["ai"] + raw["recent"] if r["loc"] >= 10_000]
    print(f"\n### Dose-response across all post-2025 repos >=10k LOC (AI, AI-light and recent-untagged; n={len(post)}): Spearman rho vs AI commit share\n")
    print("| metric | rho | p |\n|---|---|---|")
    for m in DUP[:4]:
        rr = [(r["ai_commit_share"] or 0, r[m]) for r in post if r.get(m) is not None]
        rho, p = stats.spearmanr([x for x, _ in rr], [y for _, y in rr])
        print(f"| {m} | {rho:+.2f} | {p:.3g} |")
    within(ai)
    print("\n## Seriousness\n")
    for th in (0.6, 0.8):
        d, n = sum(r.get(f"diverged_{th}") or 0 for r in ai), sum(r.get(f"blamed_pairs_{th}") or 0 for r in ai)
        per = [r[f"diverged_{th}"] / r[f"blamed_pairs_{th}"] for r in ai if r.get(f"blamed_pairs_{th}")]
        print(f"- diverged pairs (ratio>={th}, copies from different commits, exactly one copy edited after the later copy appeared): "
              f"{d}/{n} = {d / max(1, n):.1%} pooled; per-repo median {np.median(per):.1%}")
    for g, rows in G.items():
        print(f"- {g}: dedup/consolidation commits {sum(r['dedup_commits'] for r in rows)} of {sum(r['commits'] for r in rows)} "
              f"({1000 * sum(r['dedup_commits'] for r in rows) / sum(r['commits'] for r in rows):.2f} per 1k commits); repos with >=1: "
              f"{sum(r['dedup_commits'] > 0 for r in rows)}/{len(rows)}")
    print(f"- AI group: AI-tagged share of dedup commits {sum(r['dedup_ai_commits'] for r in ai)}/{sum(r['dedup_commits'] for r in ai)} "
          f"(AI-tagged share of all commits {sum(r['ai_commits'] for r in ai) / sum(r['commits'] for r in ai):.0%})")


main()
