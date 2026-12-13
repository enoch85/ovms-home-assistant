#!/usr/bin/env python3
"""Regression test for metrics module consistency.

- ``UNIT_AMPERE_HOUR`` is now a single source of truth in const.py (it was
  duplicated in six metric modules; five copies were unused).
- The Smart ForTwo ``VEHICLE_NAME`` matches the canonical label used for its
  entity names (``VEHICLE_TOPIC_PREFIXES["xsq"]``).
- Definitions follow the firmware's metric types: a temperature deviation
  (unit ``CelciusDiff``) is a temperature difference, which Home Assistant must
  not convert like a temperature (2 °C is 3.6 °F, not 35.6 °F); integer counts
  and the motor speed are measurements.

Run standalone:  python3 scripts/tests/test_metrics_consistency.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory

from custom_components.ovms.const import UNIT_AMPERE_HOUR, VEHICLE_TOPIC_PREFIXES
from custom_components.ovms.metrics import get_metric_by_path
from custom_components.ovms.metrics.vehicles.smart_fortwo import (
    VEHICLE_NAME as SMART_FORTWO_NAME,
)
from custom_components.ovms.metrics.vehicles.smart_ed import (
    VEHICLE_NAME as SMART_ED_NAME,
)


def _check(name, cond, results):
    results.append(cond)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")


def main():
    print("OVMS metrics consistency regression test")
    print("-" * 55)
    results = []

    _check("UNIT_AMPERE_HOUR const is 'Ah'", UNIT_AMPERE_HOUR == "Ah", results)
    _check(
        "battery Ah metric resolves the shared constant",
        get_metric_by_path("v.b.cac")["unit"] == UNIT_AMPERE_HOUR,
        results,
    )
    _check(
        "Smart ForTwo VEHICLE_NAME matches the canonical label",
        SMART_FORTWO_NAME == VEHICLE_TOPIC_PREFIXES["xsq"] == "Smart ForTwo",
        results,
    )
    _check(
        "Smart ED VEHICLE_NAME matches the canonical label",
        SMART_ED_NAME == VEHICLE_TOPIC_PREFIXES["xse"] == "Smart ED",
        results,
    )
    _check(
        "Smart ED and Smart ForTwo are distinct cars (different prefix + name)",
        SMART_ED_NAME != SMART_FORTWO_NAME
        and VEHICLE_TOPIC_PREFIXES["xse"] != VEHICLE_TOPIC_PREFIXES["xsq"],
        results,
    )

    for metric in ("v.b.c.temp.dev.max", "v.b.p.temp.stddev", "v.b.p.temp.stddev.max"):
        _check(
            f"{metric} is a temperature difference",
            get_metric_by_path(metric).get("device_class")
            == SensorDeviceClass.TEMPERATURE_DELTA,
            results,
        )
    for metric in ("m.tasks", "s.v2.peers", "s.v3.peers", "v.m.rpm"):
        _check(
            f"{metric} is a measurement",
            get_metric_by_path(metric).get("state_class")
            == SensorStateClass.MEASUREMENT,
            results,
        )
    _check(
        "v.p.gpstime is diagnostic, like m.time.utc",
        get_metric_by_path("v.p.gpstime").get("entity_category")
        == EntityCategory.DIAGNOSTIC,
        results,
    )

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
