
import argparse
import json
import hashlib

from app.core.simulation_config import SCENARIOS_DIR
from app.core.scenario_config import (
    SCENARIO_PRESETS,
    SCENARIO_SEED,
    DATASET_SEEDS,
)
from app.core.network_validation import validate_network
from app.services.scenario_generator import scenario_generator


def get_variant_name(scenario, seed):
    return (
        scenario
        if seed == SCENARIO_SEED
        else f"{scenario}_seed{seed}"
    )


def verify_scenario(scenario, seed):

    variant = get_variant_name(scenario, seed)
    scenario_dir = SCENARIOS_DIR / variant

    validate_network(variant)

    routes_file = scenario_dir / "osm.rou.xml"

    if not routes_file.is_file():
        raise FileNotFoundError(f"Missing routes: {variant}")

    with routes_file.open("rb") as file:
        route_hash = hashlib.file_digest(
            file, "sha256"
        ).hexdigest()

    metadata_path = scenario_dir / "generation_metadata.json"

    if metadata_path.is_file():

        metadata = json.loads(
            metadata_path.read_text(encoding="utf-8")
        )

        if metadata["route_seed"] != seed:
            raise ValueError("Route seed mismatch")

        if metadata["route_sha256"] != route_hash:
            raise ValueError("Route fingerprint mismatch")

    else:

        if seed != SCENARIO_SEED:
            raise ValueError("Missing generation metadata")

        print(
            "WARNING: Legacy route seed is unverified",
            flush=True,
        )

    return route_hash


def main():

    parser = argparse.ArgumentParser(
        description="Generate independent SUMO scenarios"
    )

    parser.add_argument(
        "--scenarios",
        nargs="+",
        choices=list(SCENARIO_PRESETS),
        default=list(SCENARIO_PRESETS),
    )

    parser.add_argument(
        "--splits",
        nargs="+",
        choices=list(DATASET_SEEDS),
        default=list(DATASET_SEEDS),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    tasks = [
        (split, scenario, seed)
        for split in dict.fromkeys(args.splits)
        for seed in DATASET_SEEDS[split]
        for scenario in dict.fromkeys(args.scenarios)
    ]

    generated = []
    skipped = []
    failed = []
    fingerprints = {}

    print(f"Total scenarios: {len(tasks)}")

    for index, (split, scenario, seed) in enumerate(tasks, 1):

        variant = get_variant_name(scenario, seed)

        print(
            f"\n[{index}/{len(tasks)}] "
            f"{variant} | {split} | seed={seed}",
            flush=True,
        )

        if args.dry_run:
            continue

        try:

            scenario_dir = SCENARIOS_DIR / variant

            if scenario_dir.exists():

                route_hash = verify_scenario(scenario, seed)

                skipped.append(variant)

                print("Already exists - verified and skipped")

            else:

                result = scenario_generator.generate(
                    scenario_name=scenario,
                    seed=seed,
                )

                route_hash = verify_scenario(scenario, seed)

                generated.append(variant)

                print(json.dumps(result, indent=4))

            previous = fingerprints.get(route_hash)

            if previous is not None and previous != variant:
                raise ValueError(
                    f"Duplicate route fingerprint: "
                    f"{previous} and {variant}"
                )

            fingerprints[route_hash] = variant

        except Exception as error:

            failed.append({
                "scenario": variant,
                "split": split,
                "seed": seed,
                "error": str(error),
            })

            print(f"ERROR: {error}", flush=True)

    if args.dry_run:
        print("\nDry run completed. No files modified.")
        return

    summary = {
        "total": len(tasks),
        "generated_count": len(generated),
        "skipped_count": len(skipped),
        "failed_count": len(failed),
        "generated": generated,
        "skipped": skipped,
        "failed": failed,
    }

    print("\nGeneration summary")
    print(json.dumps(summary, indent=4))

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
