import sys

from pathlib import Path
from time import perf_counter
from statistics import mean
from uuid import uuid4

from sqlalchemy import select, func

BACKEND_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import SessionLocal
from app.models import TrafficObservation

from app.repositories.traffic_repository import (
    traffic_repository,
    batches,
)

from benchmark_database import (
    load_reference_observations,
    cleanup_benchmark,
)

BATCH_SIZES = [500, 1000, 2000, 5000, 10000]

REPETITIONS = 3

EXPECTED_EDGES = 50129

GREATER_TUNIS_EDGES = 208880


def benchmark_batch_size(
    batch_size,
    observations,
    segment_mapping,
    source_id,
):

    run_id = uuid4()

    traffic_repository.create_run(
        run_id=run_id,
        source_id=source_id,
        scenario="database_benchmark",
    )

    durations = []

    original_defaults = batches.__defaults__

    try:

        batches.__defaults__ = (batch_size,)

        for repetition in range(REPETITIONS):

            timestamp = float(
                (repetition + 1) * 60
            )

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
                    run_id,
                    snapshot,
                    segment_mapping,
                )
            )

            elapsed = perf_counter() - started

            if inserted != EXPECTED_EDGES:

                raise RuntimeError(
                    f"Unexpected insertion count: "
                    f"{inserted}"
                )

            durations.append(elapsed)

            print(
                f"Batch: {batch_size:,} | "
                f"Test: {repetition + 1} | "
                f"Inserted: {inserted:,} | "
                f"Time: {elapsed:.3f}s",
                flush=True,
            )

        with SessionLocal() as db:

            persisted = db.scalar(
                select(
                    func.count(TrafficObservation.id)
                ).where(
                    TrafficObservation.run_id == run_id
                )
            )

        expected = EXPECTED_EDGES * REPETITIONS

        if persisted != expected:

            raise RuntimeError(
                "Persistence validation failed"
            )

        average = mean(durations)

        throughput = expected / sum(durations)

        return {
            "batch_size": batch_size,
            "average_time": average,
            "maximum_time": max(durations),
            "throughput": throughput,
            "greater_tunis_estimate":
                GREATER_TUNIS_EDGES / throughput,
        }

    finally:

        batches.__defaults__ = original_defaults

        print(
            f"Cleaning benchmark: {run_id}",
            flush=True,
        )

        cleanup_benchmark(run_id)

        print("Cleanup completed", flush=True)


def main():

    print("--- BATCH SIZE BENCHMARK ---")

    observations, segment_mapping = (
        load_reference_observations()
    )

    source_id = traffic_repository.register_source()

    results = []

    for batch_size in BATCH_SIZES:

        print(
            f"\nTesting batch size: {batch_size:,}"
        )

        result = benchmark_batch_size(
            batch_size,
            observations,
            segment_mapping,
            source_id,
        )

        results.append(result)

    results.sort(
        key=lambda result: result["average_time"]
    )

    print("\n--- BATCH SIZE BENCHMARK RESULTS ---")

    for result in results:

        print(
            f"Batch: {result['batch_size']:>5,} | "
            f"Average: {result['average_time']:.3f}s | "
            f"Maximum: {result['maximum_time']:.3f}s | "
            f"Throughput: "
            f"{result['throughput']:,.0f} rows/s | "
            f"Greater Tunis: "
            f"{result['greater_tunis_estimate']:.3f}s"
        )

    best = results[0]

    print(
        f"\nBest batch size: "
        f"{best['batch_size']:,}"
    )

    print(
        f"Best average insertion time: "
        f"{best['average_time']:.3f}s"
    )

    print(
        f"Estimated Greater Tunis duration: "
        f"{best['greater_tunis_estimate']:.3f}s"
    )


if __name__ == "__main__":
    main()