import sys
import math
import random

from pathlib import Path
from collections import Counter
from time import perf_counter

import traci


BACKEND_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(BACKEND_DIR))

from app.services.adaptive_traffic_collector import (
    AdaptiveTrafficCollector,
)

from app.services.congestion_service import (
    calculate_congestion,
    get_congestion_level,
)


NETWORK_PATH = (
    BACKEND_DIR
    / "simulation/scenarios/greater_tunis/osm.net.xml"
)

CONFIG_PATH = (
    BACKEND_DIR
    / "simulation/scenarios/greater_tunis_normal/osm.sumocfg"
)

VALIDATION_TIMES = [120, 300, 600]

EMPTY_SAMPLE_SIZE = 2000

METRICS = (
    "vehicle_count",
    "average_speed_kmh",
    "occupancy",
    "stopped_vehicles",
    "congestion_index",
    "congestion_level",
)


def read_reference(connection, collector, edge_id):

    api = connection.edge

    count = api.getLastStepVehicleNumber(edge_id)

    speed = max(
        0.0,
        api.getLastStepMeanSpeed(edge_id),
    )

    occupancy = api.getLastStepOccupancy(edge_id)

    stopped = api.getLastStepHaltingNumber(edge_id)

    congestion = calculate_congestion(
        vehicle_count=count,
        average_speed=speed,
        reference_speed=collector.edges[edge_id][
            "reference_speed"
        ],
        occupancy=occupancy,
        stopped_vehicles=stopped,
    )

    return {
        "vehicle_count": count,
        "average_speed_kmh": (
            round(speed * 3.6, 2)
            if count > 0 else None
        ),
        "occupancy": round(occupancy, 2),
        "stopped_vehicles": stopped,
        "congestion_index": congestion,
        "congestion_level": get_congestion_level(
            congestion
        ),
    }


def values_equal(first, second):

    if first is None or second is None:
        return first is second

    if isinstance(first, float) or isinstance(second, float):

        return math.isclose(
            first,
            second,
            rel_tol=0.0,
            abs_tol=1e-8,
        )

    return first == second


def validate_snapshot(connection, collector, timestamp):

    candidates, _ = collector.find_candidate_edges()

    observations = collector.collect(timestamp)

    adaptive_by_edge = {
        item["edge_id"]: item
        for item in observations
    }

    if (
        len(observations) != len(collector.edges)
        or adaptive_by_edge.keys() != collector.edges.keys()
    ):
        raise RuntimeError("Incomplete or duplicate observations")

    reconstructed_edges = sorted(
        set(collector.edges) - candidates
    )

    rng = random.Random(42 + timestamp)

    sampled_edges = rng.sample(
        reconstructed_edges,
        min(
            EMPTY_SAMPLE_SIZE,
            len(reconstructed_edges),
        ),
    )

    validation_edges = (
        sorted(candidates) + sampled_edges
    )

    mismatches = Counter()

    mismatched_edges = 0
    false_empty_edges = 0
    max_congestion_error = 0.0

    print(f"Candidate roads: {len(candidates):,}")

    print(
        f"Sampled reconstructed roads: "
        f"{len(sampled_edges):,}"
    )

    print(
        f"Validating {len(validation_edges):,} roads..."
    )

    for index, edge_id in enumerate(
        validation_edges,
        start=1,
    ):

        reference = read_reference(
            connection,
            collector,
            edge_id,
        )

        adaptive = adaptive_by_edge[edge_id]

        if (
            reference["vehicle_count"] > 0
            and adaptive["vehicle_count"] == 0
        ):
            false_empty_edges += 1

        congestion_error = abs(
            reference["congestion_index"]
            - adaptive["congestion_index"]
        )

        max_congestion_error = max(
            max_congestion_error,
            congestion_error,
        )

        edge_has_mismatch = False

        for metric in METRICS:

            if not values_equal(
                reference[metric],
                adaptive[metric],
            ):

                mismatches[metric] += 1

                edge_has_mismatch = True

                if mismatches.total() <= 15:

                    print(
                        f"Mismatch: {edge_id} | "
                        f"{metric} | "
                        f"Reference: {reference[metric]} | "
                        f"Adaptive: {adaptive[metric]}"
                    )

        if edge_has_mismatch:
            mismatched_edges += 1

        if index % 1000 == 0:

            print(
                f"Progress: {index:,}/"
                f"{len(validation_edges):,}"
            )

    total = len(validation_edges)

    matching = total - mismatched_edges

    result = {
        "total": total,
        "matching": matching,
        "mismatched_edges": mismatched_edges,
        "false_empty_edges": false_empty_edges,
        "max_congestion_error": max_congestion_error,
        "passed": mismatched_edges == 0,
    }

    print(f"Compared roads: {total:,}")
    print(f"Matching roads: {matching:,}")
    print(f"Mismatched roads: {mismatched_edges:,}")
    print(f"False empty roads: {false_empty_edges:,}")
    print(f"Accuracy: {matching / total * 100:.6f}%")

    print(
        f"Maximum congestion error: "
        f"{max_congestion_error:.8f}"
    )

    print(f"Metric mismatches: {dict(mismatches)}")

    print(
        "Validation: "
        + ("PASS" if result["passed"] else "FAIL")
    )

    return result


def main():

    started = perf_counter()

    traci.start([
        "sumo",
        "-c", str(CONFIG_PATH),
        "--no-step-log", "true",
        "--duration-log.disable", "true",
    ])

    try:

        connection = traci.getConnection("default")

        collector = AdaptiveTrafficCollector(
            connection,
            NETWORK_PATH,
        )

        results = []

        for timestamp in VALIDATION_TIMES:

            print(
                f"\n--- VALIDATION AT {timestamp}s ---"
            )

            connection.simulationStep(timestamp)

            result = validate_snapshot(
                connection,
                collector,
                timestamp,
            )

            results.append(result)

        total = sum(r["total"] for r in results)

        matching = sum(r["matching"] for r in results)

        passed = sum(r["passed"] for r in results)

        print("\n--- FINAL ACCURACY RESULTS ---")

        print(f"Validated snapshots: {len(results)}")

        print(f"Compared observations: {total:,}")

        print(f"Matching observations: {matching:,}")

        print(
            f"Overall sampled accuracy: "
            f"{matching / total * 100:.6f}%"
        )

        print(
            f"Total false empty edges: "
            f"{sum(r['false_empty_edges'] for r in results)}"
        )

        print(
            f"Passed snapshots: "
            f"{passed}/{len(results)}"
        )

        print(
            f"Execution time: "
            f"{perf_counter() - started:.2f}s"
        )

        print(
            "Final validation: "
            + (
                "PASS"
                if passed == len(results)
                else "FAIL"
            )
        )

    finally:

        traci.close()


if __name__ == "__main__":
    main()