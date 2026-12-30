#!/usr/bin/env python3
"""Regression test for vehicle-specific entity naming.

Entity names do not contain the vehicle: the device carries that (issue #359).

OVMS publishes many vehicle-specific topics (xvu/*, xsq/*, …) that have no
explicit metric definition. Those fall back to a pattern in
``metrics/patterns.py`` whose ``name`` says nothing about the metric: the bare
vehicle label ("VW eUP!", "Smart ForTwo", …) or a word such as "Power". They are
named after the topic segments behind the vehicle prefix instead, so an
undefined ``xvu/b/soc`` reads "B Soc". This test drives the real
``EntityNamingService.create_friendly_name``.

Run standalone:  python3 scripts/tests/test_vehicle_entity_naming.py
Exits non-zero on failure.
"""

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.util import slugify

from custom_components.ovms.const import (
    LOCATION_ENTITY_NAME,
    LOCK_TYPES,
    STALENESS_STATUS_ENTITY_NAME,
    STATUS_ENTITY_NAME,
    SWITCH_TYPES,
    VEHICLE_TOPIC_PREFIXES,
)
from custom_components.ovms.metrics import METRIC_DEFINITIONS
from custom_components.ovms.naming_service import EntityNamingService


def _parts(topic):
    """Mimic the topic parser: segments after the vehicle id."""
    return topic.split("/eup/", 1)[-1].split("/")


def _object_ids(prefix):
    """Return the entity IDs of a vehicle that sends every metric it can.

    IDs instead of names: they drop characters such as the "+".
    """
    other_vehicles = VEHICLE_TOPIC_PREFIXES.keys() - {prefix}
    definitions = [
        *(
            metric
            for path, metric in METRIC_DEFINITIONS.items()
            if path.split(".")[0] not in other_vehicles
        ),
        *SWITCH_TYPES.values(),
        *LOCK_TYPES.values(),
    ]
    return [
        slugify(name)
        for name in (
            *(definition["name"] for definition in definitions),
            STATUS_ENTITY_NAME,
            LOCATION_ENTITY_NAME,
            STALENESS_STATUS_ENTITY_NAME,
        )
    ]


def _check(name, got, want, results):
    ok = got == want
    results.append(ok)
    print(
        f"  {'PASS' if ok else 'FAIL'}  {name}: {got!r}"
        + ("" if ok else f" != {want!r}")
    )


def main():
    print("OVMS vehicle-specific entity naming regression test")
    print("-" * 55)
    results = []
    svc = EntityNamingService({"vehicle_id": "eup"})

    # 1) Undefined xvu metric -> prefix pattern name is the bare label.
    topic = "ovms/u/eup/metric/xvu/b/soc"
    label_pattern = {"name": "VW eUP!", "category": "vw_eup"}
    _check(
        "undefined xvu metric gets a descriptor",
        svc.create_friendly_name(
            _parts(topic), label_pattern, topic, "xvu_b_soc", metric_defined=False
        ),
        "B Soc",
        results,
    )

    # 2) Another vehicle's undefined metric.
    topic2 = "ovms/u/eup/metric/xsq/bms/amps"
    _check(
        "undefined xsq metric gets a descriptor",
        svc.create_friendly_name(
            _parts(topic2),
            {"name": "Smart ForTwo"},
            topic2,
            "xsq_bms_amps",
            metric_defined=False,
        ),
        "Bms Amps",
        results,
    )

    # 3) A DEFINED vehicle metric keeps the name of its definition, plus the
    #    number of the module it is about.
    topic3 = "ovms/u/eup/metric/xvu/b/hist/soh/mod/03"
    _check(
        "defined vehicle metric keeps its name + module number",
        svc.create_friendly_name(_parts(topic3), {"name": "Module SOH"}, topic3, "x"),
        "Module SOH 03",
        results,
    )

    # ... also when it is called "status", like the integration's own topic.
    topic3b = "ovms/u/twizy/metric/xrt/v/b/status"
    _check(
        "a vehicle's status metric keeps its own name",
        svc.create_friendly_name(
            _parts(topic3b), {"name": "Battery Status"}, topic3b, "x"
        ),
        "Battery Status",
        results,
    )

    # 4) A plain (non-vehicle) metric is untouched.
    topic4 = "ovms/u/eup/metric/v/b/soc"
    _check(
        "plain metric name is returned unchanged",
        svc.create_friendly_name(_parts(topic4), {"name": "Battery SOC"}, topic4, "x"),
        "Battery SOC",
        results,
    )

    # 5) Bare label with no usable topic parts falls back to the label.
    _check(
        "bare label with no parts falls back to the label",
        svc.create_friendly_name([], {"name": "VW eUP!"}, "", ""),
        "VW eUP!",
        results,
    )

    # 6) Issue #267: an undefined vehicle metric whose last topic segment is a
    #    generic pattern word ("power", "temp", ...) used to take that
    #    pattern's name verbatim - a bare, vehicle-less "Power" that collided
    #    with every other "*.power" topic. It is described like any other
    #    undefined vehicle metric.
    topic6 = "ovms/u/eup/metric/xsq/v/charge/bcb/power"
    generic_power = {"name": "Power", "unit": "W"}
    _check(
        "undefined vehicle metric matching a generic pattern gets a descriptor",
        svc.create_friendly_name(
            _parts(topic6), generic_power, topic6, "x", metric_defined=False
        ),
        "V Charge Bcb Power",
        results,
    )

    # 7) The same pattern on a topic WITHOUT a vehicle prefix is unchanged.
    topic7 = "ovms/u/eup/metric/v/x/new/power"
    _check(
        "generic pattern on a standard metric keeps the pattern name",
        svc.create_friendly_name(
            _parts(topic7), generic_power, topic7, "x", metric_defined=False
        ),
        "Power",
        results,
    )

    # 8) A DEFINED vehicle metric is never renamed by the flag's default.
    _check(
        "defined vehicle metric is unaffected by the new parameter",
        svc.create_friendly_name(
            _parts(topic6),
            {"name": "BCB Mains Power"},
            topic6,
            "x",
            metric_defined=True,
        ),
        "BCB Mains Power",
        results,
    )

    # 9) No two entities of one vehicle share a name.
    for prefix, label in VEHICLE_TOPIC_PREFIXES.items():
        counts = Counter(_object_ids(prefix))
        _check(
            f"names used twice on a {label}",
            [object_id for object_id, count in counts.items() if count > 1],
            [],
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
