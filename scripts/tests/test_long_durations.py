#!/usr/bin/env python3
"""Regression test: a duration above 60 days is shown in whole days.

A month counts as 30.44 days, so 100 days used to read "3mo 8.68d".

Run standalone:  python3 scripts/tests/test_long_durations.py
Exits non-zero on failure.
"""

import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from custom_components.ovms.sensor.duration_formatter import format_duration

EXPECTED = {
    61: ("2mo", "2 months"),
    100: ("3mo 8d", "3 months 8 days"),
    400: ("1y 1mo 4d", "1 year 1 month 4 days"),
}


def main() -> int:
    """Format each number of days, given in seconds; return 0 if all match."""
    print("OVMS long duration test")
    print("-" * 55)
    ok = True
    for days, expected in EXPECTED.items():
        shown = tuple(
            format_duration(timedelta(days=days).total_seconds(), "s", full_names)
            for full_names in (False, True)
        )
        ok &= shown == expected
        print(f"  {'PASS' if shown == expected else 'FAIL'}  {days} days: {shown}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
