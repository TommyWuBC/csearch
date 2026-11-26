## Sample

- ai: analysed 100, included 53; excluded: ai_share<30% 31, loc<10k 16
- control: analysed 100, included 56; excluded: loc<10k 44
- recent: analysed 59, included 38; excluded: loc<10k 14, recent: ai_share>=5% 7

| covariate | AI | control (pre-2022 snapshot) | recent untagged |
|---|---|---|---|
| loc | 6.76e+04 [2.46e+04–2.25e+05] | 2.11e+04 [1.28e+04–3.35e+04] | 2.55e+04 [1.48e+04–5.91e+04] |
| functions | 1.86e+03 [679–6.21e+03] | 591 [361–930] | 814 [451–1.57e+03] |
| stars | 815 [349–1.69e+03] | 2.27e+03 [1.89e+03–2.61e+03] | 732 [443–2.34e+03] |
| authors | 13 [6–25] | 33 [14.5–54.8] | 7.5 [3–24.5] |
| age_days | 245 [95–352] | 934 [568–1.26e+03] | 164 [77–356] |
| commits | 490 [198–2.03e+03] | 890 [416–1.77e+03] | 189 [83–492] |
| py_share | 0.024 [0–0.932] | 0 [0–0.996] | 0.0315 [0–0.795] |
| ai_commit_share | 0.643 [0.418–0.824] | 0 [0–0] | 0 [0–0.00788] |
| ai_added_share | 0.705 [0.384–0.874] | — | — |

Tools among AI-tagged commits (AI group): {'claude': 37784, 'cursor': 4296, 'devin': 889, 'copilot': 220, 'codex': 90, 'other': 2}

## AI vs control

| metric | AI median [IQR] | control median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.15 [0.62–2.83] (n=53) | 5.09 [1.39–9.60] (n=56) | -3.94 [-6.71, -2.37] | 2.9e-06 |
| funcs_in_pair_per_1k_0.6 | 263.53 [202.51–345.78] (n=53) | 437.35 [343.85–557.29] (n=56) | -173.82 [-231.55, -107.64] | 6.92e-09 |
| funcs_in_pair_per_1k_0.8 | 140.02 [81.78–198.88] (n=53) | 263.02 [190.49–415.83] (n=56) | -123.00 [-182.77, -87.42] | 6.1e-09 |
| funcs_in_pair_per_1k_0.95 | 50.40 [20.44–78.48] (n=53) | 115.90 [56.91–210.88] (n=56) | -65.50 [-117.05, -32.45] | 8.93e-07 |
| pairs_per_1k_0.6 | 363.39 [233.68–627.01] (n=53) | 854.87 [516.19–1692.95] (n=56) | -491.48 [-680.29, -291.19] | 8.96e-06 |
| pairs_per_1k_0.8 | 148.53 [76.75–292.36] (n=53) | 392.66 [176.97–712.43] (n=56) | -244.13 [-384.76, -132.49] | 5.21e-06 |
| dedup_per_1k_commits | 0.00 [0.00–0.28] (n=53) | 0.00 [0.00–0.95] (n=55) | +0.00 [+0.00, +0.00] | 0.361 |

Size-matched AI vs control: 52 pairs (nearest log-LOC, same Python-vs-JS/TS majority, without replacement)

| metric | AI median | matched control median | pairs AI>control | Wilcoxon p |
|---|---|---|---|---|
| jscpd_pct | 1.14 | 5.47 | 8/52 | 7.94e-08 |
| funcs_in_pair_per_1k_0.6 | 259.05 | 444.75 | 8/52 | 2.63e-08 |
| funcs_in_pair_per_1k_0.8 | 135.55 | 264.75 | 7/52 | 3.41e-08 |
| funcs_in_pair_per_1k_0.95 | 47.64 | 124.44 | 12/52 | 3.41e-06 |
| pairs_per_1k_0.6 | 363.06 | 875.68 | 12/52 | 3.41e-06 |
| pairs_per_1k_0.8 | 147.49 | 400.55 | 13/52 | 3.26e-06 |

Adjusted AI vs control: OLS on log1p(metric) ~ AI + log LOC + Python share + log authors + log age(days); AI effect as % change [bootstrap 95% CI]

| metric | AI effect |
|---|---|
| jscpd_pct | -75% [-84%, -60%] |
| funcs_in_pair_per_1k_0.6 | -41% [-52%, -23%] |
| funcs_in_pair_per_1k_0.8 | -56% [-69%, -32%] |
| funcs_in_pair_per_1k_0.95 | -69% [-82%, -39%] |
| pairs_per_1k_0.6 | -60% [-76%, -30%] |
| pairs_per_1k_0.8 | -70% [-83%, -44%] |

## AI vs recent

| metric | AI median [IQR] | recent median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.15 [0.62–2.83] (n=53) | 1.98 [1.19–4.19] (n=38) | -0.83 [-1.46, +0.08] | 0.0426 |
| funcs_in_pair_per_1k_0.6 | 263.53 [202.51–345.78] (n=53) | 333.12 [260.57–435.05] (n=38) | -69.60 [-141.63, +11.42] | 0.0153 |
| funcs_in_pair_per_1k_0.8 | 140.02 [81.78–198.88] (n=53) | 187.69 [120.92–269.33] (n=38) | -47.66 [-113.48, +6.10] | 0.013 |
| funcs_in_pair_per_1k_0.95 | 50.40 [20.44–78.48] (n=53) | 56.78 [30.31–94.28] (n=38) | -6.38 [-40.37, +7.34] | 0.283 |
| pairs_per_1k_0.6 | 363.39 [233.68–627.01] (n=53) | 457.44 [294.26–942.35] (n=38) | -94.05 [-391.77, +71.44] | 0.0773 |
| pairs_per_1k_0.8 | 148.53 [76.75–292.36] (n=53) | 183.63 [100.13–419.08] (n=38) | -35.10 [-198.20, +27.59] | 0.0872 |
| dedup_per_1k_commits | 0.00 [0.00–0.28] (n=53) | 0.00 [0.00–0.00] (n=38) | +0.00 [+0.00, +0.00] | 0.412 |

Size-matched AI vs recent: 38 pairs (nearest log-LOC, same Python-vs-JS/TS majority, without replacement)

| metric | AI median | matched recent median | pairs AI>recent | Wilcoxon p |
|---|---|---|---|---|
| jscpd_pct | 1.35 | 1.98 | 14/38 | 0.175 |
| funcs_in_pair_per_1k_0.6 | 266.19 | 333.12 | 16/38 | 0.0719 |
| funcs_in_pair_per_1k_0.8 | 143.64 | 187.69 | 13/38 | 0.0274 |
| funcs_in_pair_per_1k_0.95 | 51.92 | 56.78 | 16/38 | 0.157 |
| pairs_per_1k_0.6 | 371.60 | 457.44 | 15/38 | 0.166 |
| pairs_per_1k_0.8 | 160.94 | 183.63 | 17/38 | 0.175 |

Adjusted AI vs recent: OLS on log1p(metric) ~ AI + log LOC + Python share + log authors + log age(days); AI effect as % change [bootstrap 95% CI]

| metric | AI effect |
|---|---|
| jscpd_pct | -29% [-45%, -8%] |
| funcs_in_pair_per_1k_0.6 | -19% [-32%, -2%] |
| funcs_in_pair_per_1k_0.8 | -29% [-45%, -5%] |
| funcs_in_pair_per_1k_0.95 | -20% [-46%, +23%] |
| pairs_per_1k_0.6 | -31% [-51%, -0%] |
| pairs_per_1k_0.8 | -38% [-58%, -2%] |

## Sensitivity


### Strict file filter (also drops configs/, integration/, demos/, samples/, egs/, recipes/, benchmarks/, templates/, playground/)

| metric | AI median [IQR] | control median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.15 [0.62–2.79] (n=53) | 4.36 [1.34–8.37] (n=54) | -3.21 [-4.77, -1.58] | 1.03e-05 |
| funcs_in_pair_per_1k_0.6 | 264.10 [202.51–341.25] (n=53) | 427.50 [337.97–543.14] (n=54) | -163.40 [-221.92, -94.64] | 2.32e-08 |
| funcs_in_pair_per_1k_0.8 | 140.02 [81.78–181.52] (n=53) | 258.69 [184.04–383.83] (n=54) | -118.66 [-172.29, -75.32] | 2.24e-08 |
| funcs_in_pair_per_1k_0.95 | 47.47 [20.44–78.06] (n=53) | 105.62 [54.22–175.64] (n=54) | -58.16 [-99.49, -23.33] | 4.07e-06 |
| pairs_per_1k_0.6 | 364.30 [233.68–627.01] (n=53) | 857.77 [481.12–1531.16] (n=54) | -493.47 [-645.03, -259.53] | 2.94e-05 |
| pairs_per_1k_0.8 | 148.94 [76.75–293.36] (n=53) | 363.50 [163.44–593.11] (n=54) | -214.56 [-348.86, -99.66] | 2.23e-05 |

| metric | AI median [IQR] | recent median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.15 [0.62–2.79] (n=53) | 1.90 [1.19–3.74] (n=38) | -0.75 [-1.34, +0.07] | 0.0421 |
| funcs_in_pair_per_1k_0.6 | 264.10 [202.51–341.25] (n=53) | 333.12 [260.57–435.05] (n=38) | -69.02 [-138.25, +8.67] | 0.013 |
| funcs_in_pair_per_1k_0.8 | 140.02 [81.78–181.52] (n=53) | 190.30 [120.92–269.33] (n=38) | -50.28 [-111.62, +6.30] | 0.0127 |
| funcs_in_pair_per_1k_0.95 | 47.47 [20.44–78.06] (n=53) | 57.47 [30.31–94.69] (n=38) | -10.00 [-39.29, +5.98] | 0.242 |
| pairs_per_1k_0.6 | 364.30 [233.68–627.01] (n=53) | 457.44 [294.26–942.35] (n=38) | -93.13 [-317.31, +67.91] | 0.0829 |
| pairs_per_1k_0.8 | 148.94 [76.75–293.36] (n=53) | 183.63 [100.13–407.86] (n=38) | -34.69 [-188.20, +23.11] | 0.0982 |

### Products only (drop repos hand-labelled 'collection' or 'research', same rule for all groups)

n: {'ai': 52, 'control': 44, 'recent': 34} 

| metric | AI median [IQR] | control median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.14 [0.62–2.80] (n=52) | 4.05 [1.08–7.96] (n=44) | -2.91 [-4.88, -0.43] | 0.000526 |
| funcs_in_pair_per_1k_0.6 | 259.05 [201.71–340.65] (n=52) | 422.94 [320.00–524.03] (n=44) | -163.90 [-216.88, -79.57] | 9.9e-07 |
| funcs_in_pair_per_1k_0.8 | 135.55 [81.41–185.86] (n=52) | 254.43 [177.78–313.38] (n=44) | -118.88 [-165.91, -63.73] | 1.09e-06 |
| funcs_in_pair_per_1k_0.95 | 47.64 [20.05–78.17] (n=52) | 100.34 [51.86–157.21] (n=44) | -52.70 [-94.75, -15.64] | 6.63e-05 |
| pairs_per_1k_0.6 | 363.06 [230.59–643.13] (n=52) | 817.19 [474.05–1471.77] (n=44) | -454.13 [-629.55, -244.62] | 0.000146 |
| pairs_per_1k_0.8 | 147.49 [76.51–294.20] (n=52) | 355.24 [156.97–572.60] (n=44) | -207.75 [-319.50, -79.04] | 0.000164 |

| metric | AI median [IQR] | recent median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.14 [0.62–2.80] (n=52) | 1.98 [1.19–3.74] (n=34) | -0.84 [-1.45, +0.08] | 0.0484 |
| funcs_in_pair_per_1k_0.6 | 259.05 [201.71–340.65] (n=52) | 333.12 [264.60–420.37] (n=34) | -74.08 [-143.19, +2.20] | 0.0132 |
| funcs_in_pair_per_1k_0.8 | 135.55 [81.41–185.86] (n=52) | 187.69 [122.18–263.72] (n=34) | -52.13 [-108.23, +1.65] | 0.0177 |
| funcs_in_pair_per_1k_0.95 | 47.64 [20.05–78.17] (n=52) | 56.78 [22.55–90.72] (n=34) | -9.14 [-40.51, +7.34] | 0.351 |
| pairs_per_1k_0.6 | 363.06 [230.59–643.13] (n=52) | 457.44 [294.26–942.35] (n=34) | -94.38 [-425.19, +59.30] | 0.0874 |
| pairs_per_1k_0.8 | 147.49 [76.51–294.20] (n=52) | 180.30 [91.52–419.08] (n=34) | -32.81 [-204.44, +30.41] | 0.139 |

### JS/TS-majority repos only

| metric | AI median [IQR] | control median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.09 [0.60–2.04] (n=35) | 4.40 [1.25–8.76] (n=39) | -3.31 [-6.97, -0.72] | 5.63e-05 |
| funcs_in_pair_per_1k_0.6 | 234.51 [187.91–321.84] (n=35) | 428.34 [315.17–577.37] (n=39) | -193.83 [-281.85, -110.11] | 5.07e-07 |
| funcs_in_pair_per_1k_0.8 | 109.95 [78.06–167.20] (n=35) | 263.61 [180.32–429.62] (n=39) | -153.66 [-196.17, -87.87] | 6.72e-07 |

| metric | AI median [IQR] | recent median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 1.09 [0.60–2.04] (n=35) | 2.10 [1.23–4.05] (n=24) | -1.01 [-2.17, -0.31] | 0.00777 |
| funcs_in_pair_per_1k_0.6 | 234.51 [187.91–321.84] (n=35) | 324.96 [253.11–401.15] (n=24) | -90.45 [-155.19, -17.93] | 0.0248 |
| funcs_in_pair_per_1k_0.8 | 109.95 [78.06–167.20] (n=35) | 187.69 [119.84–244.12] (n=24) | -77.73 [-109.00, -8.39] | 0.0151 |

### Python-majority repos only

| metric | AI median [IQR] | control median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 2.19 [0.88–3.77] (n=18) | 7.56 [2.69–11.80] (n=17) | -5.38 [-10.24, -0.45] | 0.00957 |
| funcs_in_pair_per_1k_0.6 | 337.86 [229.63–380.34] (n=18) | 446.28 [367.86–545.00] (n=17) | -108.42 [-221.39, -15.71] | 0.00253 |
| funcs_in_pair_per_1k_0.8 | 170.47 [85.81–212.25] (n=18) | 252.81 [217.54–388.74] (n=17) | -82.34 [-228.33, -16.37] | 0.00203 |

| metric | AI median [IQR] | recent median [IQR] | diff of medians [95% bootstrap CI] | Mann-Whitney p |
|---|---|---|---|---|
| jscpd_pct | 2.19 [0.88–3.77] (n=18) | 1.53 [0.80–5.70] (n=14) | +0.66 [-3.44, +2.50] | 0.909 |
| funcs_in_pair_per_1k_0.6 | 337.86 [229.63–380.34] (n=18) | 349.63 [264.60–453.26] (n=14) | -11.77 [-159.30, +91.39] | 0.372 |
| funcs_in_pair_per_1k_0.8 | 170.47 [85.81–212.25] (n=18) | 189.17 [121.21–304.25] (n=14) | -18.70 [-156.49, +78.21] | 0.352 |

### Dose-response across all post-2025 repos >=10k LOC (AI, AI-light and recent-untagged; n=129): Spearman rho vs AI commit share

| metric | rho | p |
|---|---|---|
| jscpd_pct | -0.19 | 0.0347 |
| funcs_in_pair_per_1k_0.6 | -0.24 | 0.00585 |
| funcs_in_pair_per_1k_0.8 | -0.25 | 0.0039 |
| funcs_in_pair_per_1k_0.95 | -0.14 | 0.109 |

### Within-repo attribution: clone-introduction rate (distinct later copies per 1k lines), AI-tagged vs untagged commits, same repos

Repos need >=2,000 added source lines in each class. 'added' = lines added by those commits (git numstat, same file filter); 'surv' = lines from those commits that survive at HEAD (git blame).

| threshold | denominator | repos | median AI-tagged | median untagged | median untagged, AI era only | repos AI>untagged | Wilcoxon p | pooled AI | pooled untagged | pooled ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.6 | added | 44 | 3.13 | 2.71 | 2.67 | 26/44 | 0.126 | 3.24 | 3.20 | 1.01 |
| 0.6 | surv | 44 | 4.61 | 4.31 | 4.09 | 25/44 | 0.656 | 4.60 | 4.74 | 0.97 |
| 0.8 | added | 44 | 1.53 | 1.26 | 1.18 | 28/44 | 0.107 | 1.55 | 1.75 | 0.89 |
| 0.8 | surv | 44 | 2.24 | 1.90 | 1.53 | 25/44 | 0.615 | 2.21 | 2.59 | 0.85 |
| 0.95 | added | 44 | 0.44 | 0.46 | 0.33 | 28/44 | 0.0831 | 0.50 | 0.69 | 0.73 |
| 0.95 | surv | 44 | 0.60 | 0.59 | 0.49 | 26/44 | 0.316 | 0.71 | 1.02 | 0.70 |

## Seriousness

- diverged pairs (ratio>=0.6, copies from different commits, exactly one copy edited after the later copy appeared): 7700/55981 = 13.8% pooled; per-repo median 12.6%
- diverged pairs (ratio>=0.8, copies from different commits, exactly one copy edited after the later copy appeared): 1970/21441 = 9.2% pooled; per-repo median 6.7%
- ai: dedup/consolidation commits 45 of 66515 (0.68 per 1k commits); repos with >=1: 15/53
- control: dedup/consolidation commits 55 of 74541 (0.74 per 1k commits); repos with >=1: 20/56
- recent: dedup/consolidation commits 15 of 19038 (0.79 per 1k commits); repos with >=1: 7/38
- AI group: AI-tagged share of dedup commits 36/45 (AI-tagged share of all commits 65%)
