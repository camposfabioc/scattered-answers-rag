"""Uncertainty around the hand-verdict counts (Chapter 4): Wilson 95% intervals and
exact McNemar tests, development and test sets. Inputs are the hand verdicts reported in
Chapter 4; the per-question pairs come from phase2/results/step5-tables.md.

Run:  python analysis/uncertainty.py   (prints a Markdown table)"""
from math import comb, sqrt

def wilson(k, n, z=1.959964):
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)

def mcnemar_exact(b, c):
    n = b + c
    if n == 0: return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)

print("| Set | Measure | VI-c | R2 | Wilson 95% VI-c | Wilson 95% R2 | discordant (VI-c only / R2 only) | exact McNemar p |")
print("|---|---|---|---|---|---|---|---|")
for s, m, a, b, n, d1, d2 in [
    ("Development", "complete", 7, 3, 10, 4, 0),
    ("Development", "unsafe", 0, 7, 10, 0, 7),
    ("Test", "complete", 3, 2, 4, 1, 0),
    ("Test", "unsafe", 1, 2, 4, 0, 1)]:
    w1 = wilson(a, n); w2 = wilson(b, n)
    print(f"| {s} | {m} | {a}/{n} | {b}/{n} | {w1[0]:.0f}–{w1[1]:.0f}% | {w2[0]:.0f}–{w2[1]:.0f}% | {d1} / {d2} | {mcnemar_exact(d1, d2):.3f} |")
