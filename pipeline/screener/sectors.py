"""Broad sector groups from SEC SIC codes, so users can hide industries outside their
circle of competence. The groups loosely follow the usual 11 market sectors."""
from __future__ import annotations

SECTORS = [
    "Technology", "Health Care", "Financials", "Consumer Discretionary", "Consumer Staples",
    "Industrials", "Energy", "Materials", "Communication", "Utilities", "Real Estate", "Other",
]


def sector_group(sic: int | None) -> str:
    if sic is None:
        return "Other"
    s = int(sic)
    two = s // 100
    if 2830 <= s <= 2836 or 3840 <= s <= 3851 or s == 5122 or two == 80:
        return "Health Care"
    if 3570 <= s <= 3579 or two == 36 and not 3630 <= s <= 3639 or 7370 <= s <= 7379 or 3820 <= s <= 3829 or s == 3861:
        return "Technology"
    if 7810 <= s <= 7841 or two in (27, 48):
        return "Communication"
    if two == 49:
        return "Utilities"
    if two == 65 or s == 6798:
        return "Real Estate"
    if 60 <= two <= 64 or two == 67:
        return "Financials"
    if two in (13, 29):
        return "Energy"
    if two in (10, 12, 14, 24, 26, 32, 33) or two == 28:
        return "Materials"
    if two in (20, 21, 54) or two == 1 or two == 2 or 5140 <= s <= 5149 or s == 2844:
        return "Consumer Staples"
    if two in (22, 23, 25, 31, 39, 52, 53, 55, 56, 57, 58, 59, 70, 72, 79) or 3630 <= s <= 3639 \
            or 3711 <= s <= 3716 or s == 3751 or two == 37 and s in (3714, 3715, 3716):
        return "Consumer Discretionary"
    if two in (15, 16, 17, 30, 34, 35, 37, 38, 40, 41, 42, 44, 45, 46, 47, 50, 51, 73, 75, 76, 87):
        return "Industrials"
    return "Other"
