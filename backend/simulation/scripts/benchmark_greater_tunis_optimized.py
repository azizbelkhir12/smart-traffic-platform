from pathlib import Path
from time import perf_counter
from statistics import mean

import traci
import traci.constants as tc


CONFIG_PATH = (
    Path(__file__).resolve().parents[1]
    / "scenarios/greater_tunis_normal/osm.sumocfg"
)

BENCHMARK_DURATION = 600
COLLECTION_INTERVAL = 10

VARIABLES = [
    tc.LAST_STEP_VEHICLE_NUMBER,
    tc.LAST_STEP_MEAN_SPEED,
    tc.LAST_STEP_OCCUPANCY,
    tc.LAST_STEP_VEHICLE_HALTING_NUMBER,
]


def main():

    print("Starting optimized Greater Tunis benchmark...")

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

        edges = [
            edge_id
            for edge_id in traci.edge.getIDList()
            if not edge_id.startswith(":")
        ]

        print(f"Road segments: {len(edges):,}")

        print("Subscribing to traffic variables...")

        started = perf_counter()

        for edge_id in edges:

            traci.edge.subscribe(
                edge_id,
                VARIABLES,
            )

        print(
            f"Subscription time: "
            f"{perf_counter() - started:.2f}s"
        )

        step_times = []
        collection_times = []
        vehicle_counts = []

        benchmark_start = perf_counter()

        for target_time in range(
            COLLECTION_INTERVAL,
            BENCHMARK_DURATION + 1,
            COLLECTION_INTERVAL,
        ):

            step_start = perf_counter()

            traci.simulationStep(target_time)

            step_time = (
                perf_counter() - step_start
            )

            step_times.append(step_time)

            simulation_time = (
                traci.simulation.getTime()
            )

            active_vehicles = (
                traci.vehicle.getIDCount()
            )

            vehicle_counts.append(
                active_vehicles
            )

            collection_start = perf_counter()

            observations = (
                traci.edge.getAllSubscriptionResults()
            )

            if len(observations) != len(edges):

                raise RuntimeError(
                    "Incomplete traffic snapshot"
                )

            occupied_edges = 0
            stopped_vehicles = 0
            total_occupancy = 0.0

            for values in observations.values():

                if values[tc.LAST_STEP_VEHICLE_NUMBER] > 0:
                    occupied_edges += 1

                stopped_vehicles += values[
                    tc.LAST_STEP_VEHICLE_HALTING_NUMBER
                ]

                total_occupancy += values[
                    tc.LAST_STEP_OCCUPANCY
                ]

            collection_time = (
                perf_counter() - collection_start
            )

            collection_times.append(
                collection_time
            )

            average_occupancy = (
                total_occupancy / len(observations)
                if observations else 0
            )

            print(
                f"Time: {simulation_time:.0f}s | "
                f"Vehicles: {active_vehicles:,} | "
                f"Occupied edges: {occupied_edges:,} | "
                f"Stopped: {stopped_vehicles:,} | "
                f"Occupancy: {average_occupancy:.3f}% | "
                f"Step: {step_time:.3f}s | "
                f"Collection: {collection_time:.3f}s"
            )

        elapsed = (
            perf_counter() - benchmark_start
        )

        realtime_factor = (
            BENCHMARK_DURATION / elapsed
        )

        print("\n--- OPTIMIZED BENCHMARK RESULTS ---")

        print(f"Road segments: {len(edges):,}")

        print(
            f"Simulated duration: "
            f"{BENCHMARK_DURATION}s"
        )

        print(f"Execution time: {elapsed:.2f}s")

        print(
            f"Real-time factor: "
            f"{realtime_factor:.3f}x"
        )

        print(
            f"TraCI step calls: "
            f"{len(step_times)}"
        )

        print(
            f"Average 10s batch time: "
            f"{mean(step_times):.4f}s"
        )

        print(
            f"Maximum 10s batch time: "
            f"{max(step_times):.4f}s"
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
            f"Average sampled active vehicles: "
            f"{mean(vehicle_counts):,.0f}"
        )

        print(
            f"Maximum sampled active vehicles: "
            f"{max(vehicle_counts):,}"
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