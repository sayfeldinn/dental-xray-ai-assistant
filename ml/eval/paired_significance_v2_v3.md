## Paired significance: v2 vs v3

| metric | v2 | v3 | delta | 95% CI (paired bootstrap) | P(v3 > v2) |
|---|---|---|---|---|---|
| mAP@0.5 | 50.1% | 61.1% | +11.0% | [+3.2%, +19.2%] | 0.996 |
| recall | 64.3% | 74.2% | +9.9% | [+4.5%, +15.8%] | 1.000 |
| tooth (end-to-end) | 65.4% | 73.1% | +7.7% | [+2.7%, +13.0%] | 0.998 |
| joint (end-to-end) | 57.1% | 65.9% | +8.8% | [+2.8%, +14.9%] | 1.000 |

### McNemar exact test (per-lesion, paired)

| metric | v3-only correct | v2-only correct | p (two-sided) |
|---|---|---|---|
| detection | 26 | 8 | 2.94e-03 |
| tooth | 20 | 6 | 9.36e-03 |
| joint | 24 | 8 | 7.00e-03 |

### Per-class AP@0.5

| class | v2 | v3 | delta | 95% CI | P(v3 > v2) |
|---|---|---|---|---|---|
| Impacted | 72.7% | 86.2% | +13.5% | [+3.5%, +24.9%] | 0.999 |
| Caries | 31.4% | 46.9% | +15.5% | [+7.6%, +23.1%] | 1.000 |
| Periapical Lesion | 58.1% | 55.6% | -2.5% | [-23.8%, +15.6%] | 0.285 |
| Deep Caries | 38.4% | 55.9% | +17.5% | [-1.3%, +34.8%] | 0.964 |

Bootstrap: 2000 replicates, images resampled with replacement.
