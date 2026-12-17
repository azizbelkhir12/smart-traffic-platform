
import argparse
import json
import hashlib

from app.core.simulation_config import SCENARIOS_DIR

from app.core.scenario_config import (
    SCENARIO_PRESETS,
    SCENARIO_SEED,
    DATASET_SEEDS,
)

from app.services.scenario_generator import (
    scenario_generator,
)

from app.core.network_validation import validate_network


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

    args = parser.parse_args()

    generated = []
    skipped = []
    failed = []

    for split in args.splits:

        seed = DATASET_SEEDS[split]

        for scenario in args.scenarios:

            variant = (
                scenario
                if seed == SCENARIO_SEED
                else f"{scenario}_seed{seed}"
            )

            print(f"\nProcessing {variant} ({split})")

            try:

                scenario_dir = SCENARIOS_DIR / variant

                if scenario_dir.exists():

                    validate_network(variant)

                    routes_file = scenario_dir / "osm.rou.xml"

                    if not routes_file.is_file():
                        raise FileNotFoundError(
                            "Route file missing"
                        )

                    metadata_path = (
                        scenario_dir / "generation_metadata.json"
                    )

                    if metadata_path.is_file():

                        metadata = json.loads(
                            metadata_path.read_text(
                                encoding="utf-8"
                            )
                        )

                        if metadata["route_seed"] != seed:
                            raise ValueError(
                                "Route seed mismatch"
                            )

                        if "route_sha256" in metadata:

                            with routes_file.open("rb") as file:
                                digest = hashlib.file_digest(
                                    file, "sha256"
                                ).hexdigest()

                            if digest != metadata["route_sha256"]:
                                raise ValueError(
                                    "Route fingerprint mismatch"
                                )

                    elif seed != SCENARIO_SEED:
                        raise ValueError(
                            "Cannot verify existing route seed"
                        )

                    else:
                        print(
                            "WARNING: Existing scenario has "
                            "no generation metadata."
                        )

                    print("Already exists - skipped")
                    skipped.append(variant)
                    continue

                result = scenario_generator.generate(
                    scenario_name=scenario,
                    seed=seed,
                )

                validate_network(variant)

                generated.append(variant)

                print(json.dumps(result, indent=4))

            except Exception as error:

                failed.append({
                    "scenario": variant,
                    "error": str(error),
                })

                print(f"ERROR: {error}")

    print("\nGeneration summary")

    print(json.dumps({
        "generated": generated,
        "skipped": skipped,
        "failed": failed,
    }, indent=4))

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
