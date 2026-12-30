## Paired significance: v3 vs v4

| metric | v3 | v4 | delta | 95% CI (paired bootstrap) | P(v4 > v3) |
|---|---|---|---|---|---|
| mAP@0.5 | 61.1% | 60.7% | -0.5% | [-5.7%, +5.0%] | 0.460 |
| recall | 74.2% | 71.4% | -2.7% | [-8.6%, +3.4%] | 0.159 |
| tooth (end-to-end) | 73.1% | 70.3% | -2.7% | [-7.7%, +2.6%] | 0.130 |
| joint (end-to-end) | 65.9% | 60.4% | -5.5% | [-11.3%, +0.6%] | 0.029 |

### McNemar exact test (per-lesion, paired)

| metric | v4-only correct | v3-only correct | p (two-sided) |
|---|---|---|---|
| detection | 9 | 14 | 4.05e-01 |
| tooth | 6 | 11 | 3.32e-01 |
| joint | 8 | 18 | 7.55e-02 |

### Per-class AP@0.5

| class | v3 | v4 | delta | 95% CI | P(v4 > v3) |
|---|---|---|---|---|---|
| Impacted | 86.2% | 82.3% | -3.9% | [-14.2%, +5.3%] | 0.265 |
| Caries | 46.9% | 40.6% | -6.3% | [-14.4%, +1.7%] | 0.058 |
| Periapical Lesion | 55.6% | 61.6% | +6.1% | [+0.0%, +25.0%] | 0.647 |
| Deep Caries | 55.9% | 58.2% | +2.3% | [-13.3%, +17.2%] | 0.555 |

Bootstrap: 2000 replicates, images resampled with replacement.
