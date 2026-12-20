# Tested ranges — Puzzle #71

Public record of the ranges **already swept**, so nobody tests the same one twice.
**No individual key is listed here** — only each range's bounds.

## Format
Each row is a range. To register a new one, add a row and open a Pull Request. Use
hexadecimal for `start` and `end`. (The program also produces these rows automatically in
`tested_ranges.csv`.)

- **status**: `done` (whole range tested) or `in_progress`.
- **start / end**: range bounds, in hex, inside `2⁷⁰ .. 2⁷¹−1`.
- **keys**: how many keys the range covers (end − start).
- **found**: `no` in 99.999…% of cases. If it ever becomes `yes`, see [RULES.md](RULES.md).
- **date**: YYYY-MM-DD.
- **contributor**: name or nickname (optional).

## Puzzle #71 bounds
- Absolute start: `0x400000000000000000` (= 2⁷⁰)
- Absolute end:   `0x7FFFFFFFFFFFFFFFFF` (= 2⁷¹ − 1)

## Registered ranges

| status | start (hex) | end (hex) | keys | found | date | contributor |
|---|---|---|---|---|---|---|
| example | `0x4000000000000f0000` | `0x4000000000000fffff` | 65536 | no | 2026-12-20 | example |

> The "example" row only shows the format — delete it when you start for real.
