from pathlib import Path
from time import perf_counter
from statistics import mean

import subprocess
import traci
import traci.constants as tc


CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "scenarios/greater_tunis_normal/osm.sumocfg"
)

DURATION = 120

VARIABLES = [
    tc.LAST_STEP_VEHICLE_NUMBER,
    tc.LAST_STEP_MEAN_SPEED,
    tc.LAST_STEP_OCCUPANCY,
    tc.LAST_STEP_VEHICLE_HALTING_NUMBER,
]


def build_command():

    return [
        "sumo",
        "-c", str(CONFIG_PATH),
        "--end", str(DURATION),
        "--no-step-log", "true",
        "--duration-log.disable", "false",
    ]


def benchmark_standalone():

    print("\n--- TEST A: STANDALONE SUMO ---")

    started = perf_counter()

    result = subprocess.run(
        build_command(),
        capture_output=True,
        text=True,
        check=True,
    )

    elapsed = perf_counter() - started

    print(result.stdout)

    if result.stderr:
        print(result.stderr)

    print(f"Total execution: {elapsed:.2f}s")
    print(f"Total real-time factor: {DURATION / elapsed:.3f}x")

    return elapsed


def benchmark_traci(subscribe=False):

    test_name = (
        "C: TRACI WITH SUBSCRIPTIONS"
        if subscribe
        else "B: TRACI WITHOUT SUBSCRIPTIONS"
    )

    print(f"\n--- TEST {test_name} ---")

    started = perf_counter()

    traci.start(build_command())

    try:

        startup_time = perf_counter() - started

        print(f"Startup: {startup_time:.2f}s")

        if subscribe:

            edges = [
                edge_id
                for edge_id in traci.edge.getIDList()
                if not edge_id.startswith(":")
            ]

            print(f"Subscribing to {len(edges):,} edges...")

            subscription_start = perf_counter()

            for edge_id in edges:

                traci.edge.subscribe(
                    edge_id,
                    VARIABLES,
                )

            print(
                f"Subscription setup: "
                f"{perf_counter() - subscription_start:.2f}s"
            )

        step_times = []

        simulation_start = perf_counter()

        for second in range(1, DURATION + 1):

            step_start = perf_counter()

            traci.simulationStep()

            step_times.append(
                perf_counter() - step_start
            )

            if second % 30 == 0:

                print(
                    f"Time: {second}s | "
                    f"Vehicles: {traci.vehicle.getIDCount():,}"
                )

        elapsed = perf_counter() - simulation_start

        print(f"Execution time: {elapsed:.2f}s")

        print(
            f"Real-time factor: "
            f"{DURATION / elapsed:.3f}x"
        )

        print(
            f"Average step time: "
            f"{mean(step_times):.4f}s"
        )

        print(
            f"Maximum step time: "
            f"{max(step_times):.4f}s"
        )

        return elapsed

    finally:

        traci.close()


def main():

    standalone = benchmark_standalone()

    without_subscriptions = benchmark_traci(
        subscribe=False
    )

    with_subscriptions = benchmark_traci(
        subscribe=True
    )

    print("\n--- FINAL DIAGNOSTIC RESULTS ---")

    print(
        f"A - Standalone SUMO (including startup): "
        f"{standalone:.2f}s"
    )

    print(
        f"B - TraCI without subscriptions: "
        f"{without_subscriptions:.2f}s"
    )

    print(
        f"C - TraCI with subscriptions: "
        f"{with_subscriptions:.2f}s"
    )

    print(
        f"Subscription overhead: "
        f"{with_subscriptions - without_subscriptions:.2f}s"
    )

    print(
        f"Subscription slowdown: "
        f"{with_subscriptions / without_subscriptions:.2f}x"
    )


if __name__ == "__main__":
    main()