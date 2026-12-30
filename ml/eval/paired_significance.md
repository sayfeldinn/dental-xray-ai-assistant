## Paired significance: v1 vs v2

| metric | v1 | v2 | delta | 95% CI (paired bootstrap) | P(v2 > v1) |
|---|---|---|---|---|---|
| mAP@0.5 | 45.3% | 50.1% | +4.8% | [-3.9%, +14.5%] | 0.880 |
| recall | 56.6% | 64.3% | +7.7% | [+0.0%, +15.4%] | 0.970 |
| tooth (end-to-end) | 48.4% | 65.4% | +17.0% | [+7.0%, +28.3%] | 1.000 |
| joint (end-to-end) | 42.3% | 57.1% | +14.8% | [+5.4%, +24.7%] | 0.999 |

### McNemar exact test (per-lesion, paired)

| metric | v2-only correct | v1-only correct | p (two-sided) |
|---|---|---|---|
| detection | 33 | 19 | 7.04e-02 |
| tooth | 49 | 18 | 1.94e-04 |
| joint | 45 | 18 | 8.98e-04 |

### Per-class AP@0.5

| class | v1 | v2 | delta | 95% CI | P(v2 > v1) |
|---|---|---|---|---|---|
| Impacted | 78.1% | 72.7% | -5.4% | [-20.9%, +6.0%] | 0.179 |
| Caries | 22.2% | 31.4% | +9.1% | [+1.0%, +16.9%] | 0.986 |
| Periapical Lesion | 33.3% | 58.1% | +24.7% | [+0.0%, +64.6%] | 0.956 |
| Deep Caries | 47.4% | 38.4% | -9.0% | [-27.2%, +10.3%] | 0.189 |

Bootstrap: 2000 replicates, images resampled with replacement.
