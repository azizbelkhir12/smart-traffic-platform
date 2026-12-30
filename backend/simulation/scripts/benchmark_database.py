import sys

from pathlib import Path
from uuid import UUID, uuid4
from time import perf_counter
from statistics import mean

from sqlalchemy import select, func, delete

BACKEND_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import SessionLocal

from app.models import (
    TrafficObservation,
    RoadSegment,
    ProcessingRun,
)

from app.repositories.traffic_repository import (
    traffic_repository,
)


SOURCE_RUN_ID = UUID(
    "cb830c83-bd60-46e6-8061-100da1cfdb07"
)

SOURCE_TIMESTAMP = 60.0

BENCHMARK_TIMES = [60.0, 120.0, 180.0]

EXPECTED_EDGES = 50129

GREATER_TUNIS_EDGES = 208880


def load_reference_observations():

    with SessionLocal() as db:

        rows = db.execute(
            select(
                TrafficObservation,
                RoadSegment.edge_id,
            )
            .join(
                RoadSegment,
                RoadSegment.id
                == TrafficObservation.road_segment_id,
            )
            .where(
                TrafficObservation.run_id
                == SOURCE_RUN_ID,
                TrafficObservation.simulation_time
                == SOURCE_TIMESTAMP,
            )
        ).all()

        if len(rows) != EXPECTED_EDGES:

            raise RuntimeError(
                f"Expected {EXPECTED_EDGES} observations, "
                f"found {len(rows)}"
            )

        observations = []
        segment_mapping = {}

        for observation, edge_id in rows:

            segment_mapping[edge_id] = (
                observation.road_segment_id
            )

            observations.append({
                "edge_id": edge_id,

                "simulation_time":
                    observation.simulation_time,

                "vehicle_count":
                    observation.vehicle_count,

                "average_speed_kmh":
                    observation.average_speed_kmh,

                "occupancy":
                    observation.occupancy,

                "stopped_vehicles":
                    observation.stopped_vehicles,

                "congestion_index":
                    observation.congestion_index,
            })

        return observations, segment_mapping


def cleanup_benchmark(run_id):

    with SessionLocal.begin() as db:

        db.execute(
            delete(TrafficObservation).where(
                TrafficObservation.run_id == run_id
            )
        )

        db.execute(
            delete(ProcessingRun).where(
                ProcessingRun.id == run_id
            )
        )


def main():

    print("--- DATABASE BENCHMARK ---")

    observations, segment_mapping = (
        load_reference_observations()
    )

    print(
        f"Reference observations: "
        f"{len(observations):,}"
    )

    benchmark_run_id = uuid4()

    source_id = traffic_repository.register_source()

    traffic_repository.create_run(
        run_id=benchmark_run_id,
        source_id=source_id,
        scenario="database_benchmark",
    )

    print(f"Benchmark run ID: {benchmark_run_id}")

    durations = []
    total_inserted = 0

    try:

        for timestamp in BENCHMARK_TIMES:

            snapshot = [
                {
                    **observation,
                    "simulation_time": timestamp,
                }
                for observation in observations
            ]

            started = perf_counter()

            inserted = (
                traffic_repository.save_observations(
                    benchmark_run_id,
                    snapshot,
                    segment_mapping,
                )
            )

            elapsed = perf_counter() - started

            durations.append(elapsed)

            total_inserted += inserted

            if inserted != EXPECTED_EDGES:

                raise RuntimeError(
                    f"Unexpected insertion count: "
                    f"{inserted}"
                )

            print(
                f"Snapshot: {timestamp:.0f}s | "
                f"Inserted: {inserted:,} | "
                f"Duration: {elapsed:.3f}s | "
                f"Throughput: "
                f"{inserted / elapsed:,.0f} rows/s"
            )

        with SessionLocal() as db:

            persisted = db.scalar(
                select(
                    func.count(TrafficObservation.id)
                ).where(
                    TrafficObservation.run_id
                    == benchmark_run_id
                )
            )

        expected = (
            EXPECTED_EDGES * len(BENCHMARK_TIMES)
        )

        average_duration = mean(durations)

        maximum_duration = max(durations)

        throughput = (
            total_inserted / sum(durations)
        )

        estimated_greater_tunis_duration = (
            GREATER_TUNIS_EDGES / throughput
        )

        print("\n--- DATABASE BENCHMARK RESULTS ---")

        print(
            f"Tested snapshots: {len(durations)}"
        )

        print(
            f"Total inserted observations: "
            f"{total_inserted:,}"
        )

        print(
            f"Persisted observations: "
            f"{persisted:,}"
        )

        print(
            f"Average insertion time: "
            f"{average_duration:.3f}s"
        )

        print(
            f"Maximum insertion time: "
            f"{maximum_duration:.3f}s"
        )

        print(
            f"Average throughput: "
            f"{throughput:,.0f} rows/s"
        )

        print(
            f"Estimated Greater Tunis insertion time: "
            f"{estimated_greater_tunis_duration:.3f}s"
        )

        print(
            "Persistence validation: "
            + (
                "PASS"
                if persisted == expected
                and total_inserted == expected
                else "FAIL"
            )
        )

    finally:

        print("\nCleaning temporary benchmark records...")

        cleanup_benchmark(benchmark_run_id)

        with SessionLocal() as db:

            remaining = db.scalar(
                select(
                    func.count(TrafficObservation.id)
                ).where(
                    TrafficObservation.run_id
                    == benchmark_run_id
                )
            )

            remaining_run = db.scalar(
                select(
                    func.count(ProcessingRun.id)
                ).where(
                    ProcessingRun.id
                    == benchmark_run_id
                )
            )

        print(f"Remaining benchmark rows: {remaining}")

        print(
            "Cleanup validation: "
            + (
                "PASS"
                if remaining == 0
                and remaining_run == 0
                else "FAIL"
            )
        )


if __name__ == "__main__":
    main()