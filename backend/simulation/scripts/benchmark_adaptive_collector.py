import sys

from pathlib import Path
from time import perf_counter
from statistics import mean

import traci


BACKEND_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(BACKEND_DIR))

from app.services.adaptive_traffic_collector import (
    AdaptiveTrafficCollector,
)


NETWORK_PATH = (
    BACKEND_DIR
    / "simulation/scenarios/greater_tunis/osm.net.xml"
)

CONFIG_PATH = (
    BACKEND_DIR
    / "simulation/scenarios/greater_tunis_normal/osm.sumocfg"
)

BENCHMARK_DURATION = 600
COLLECTION_INTERVAL = 10


def main():

    print("Starting adaptive collector benchmark...")

    started = perf_counter()

    traci.start([
        "sumo",
        "-c", str(CONFIG_PATH),
        "--no-step-log", "true",
        "--duration-log.disable", "true",
    ])

    try:

        print(
            f"SUMO startup: "
            f"{perf_counter() - started:.2f}s"
        )

        started = perf_counter()

        collector = AdaptiveTrafficCollector(
            traci.getConnection("default"),
            NETWORK_PATH,
        )

        print(
            f"Collector initialization: "
            f"{perf_counter() - started:.2f}s"
        )

        step_times = []
        collection_times = []
        query_counts = []
        reductions = []

        benchmark_start = perf_counter()

        for second in range(
            1,
            BENCHMARK_DURATION + 1,
        ):

            started = perf_counter()

            traci.simulationStep()

            step_times.append(
                perf_counter() - started
            )

            if second % COLLECTION_INTERVAL != 0:
                continue

            simulation_time = (
                traci.simulation.getTime()
            )

            started = perf_counter()

            observations = collector.collect(
                simulation_time
            )

            collection_time = (
                perf_counter() - started
            )

            collection_times.append(
                collection_time
            )

            statistics = collector.last_statistics

            query_counts.append(
                statistics["queried_edges"]
            )

            reductions.append(
                statistics[
                    "query_reduction_percentage"
                ]
            )

            if len(observations) != len(
                collector.edges
            ):
                raise RuntimeError(
                    "Incomplete traffic snapshot"
                )

            print(
                f"Time: {simulation_time:.0f}s | "
                f"Vehicles: "
                f"{statistics['active_vehicles']:,} | "
                f"Queried: "
                f"{statistics['queried_edges']:,} | "
                f"Occupied: "
                f"{statistics['occupied_edges']:,} | "
                f"Coverage: 100% | "
                f"Collection: {collection_time:.3f}s"
            )

        elapsed = perf_counter() - benchmark_start

        realtime_factor = (
            BENCHMARK_DURATION / elapsed
        )

        print("\n--- ADAPTIVE BENCHMARK RESULTS ---")

        print(
            f"Road segments: "
            f"{len(collector.edges):,}"
        )

        print(
            f"Simulated duration: "
            f"{BENCHMARK_DURATION}s"
        )

        print(
            f"Execution time: {elapsed:.2f}s"
        )

        print(
            f"Real-time factor: "
            f"{realtime_factor:.3f}x"
        )

        print(
            f"Average step time: "
            f"{mean(step_times):.4f}s"
        )

        print(
            f"Average collection time: "
            f"{mean(collection_times):.4f}s"
        )

        print(
            f"Maximum collection time: "
            f"{max(collection_times):.4f}s"
        )

        print(
            f"Average queried edges: "
            f"{mean(query_counts):,.0f}"
        )

        print(
            f"Maximum queried edges: "
            f"{max(query_counts):,}"
        )

        print(
            f"Average edge query reduction: "
            f"{mean(reductions):.2f}%"
        )

        print(
            f"Snapshot count: "
            f"{len(collection_times)}"
        )

        print(
            "Real-time benchmark: "
            + (
                "PASS"
                if realtime_factor >= 1.0
                else "FAIL"
            )
        )

    finally:

        traci.close()


if __name__ == "__main__":
    main()