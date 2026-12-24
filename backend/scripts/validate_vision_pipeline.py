
import json
import time
import traceback

from pathlib import Path
from uuid import uuid4

from app.core.camera_config import (
    SIMULATION_DIR,
    TRAJECTORIES_DIR,
    RECORDINGS_DIR,
)

from app.core.simulation_config import SCENARIOS_DIR

from app.core.vision_config import (
    TRACKER_CONFIG,
    CONFIDENCE_THRESHOLD,
)

from app.services.scenario_generator import (
    scenario_generator,
)

from app.services.trajectory_exporter import (
    trajectory_exporter,
)

from app.services.synthetic_video_service import (
    synthetic_video_service,
)

from app.services.vision_service import (
    vision_service,
)

from app.services.traffic_metrics_service import (
    traffic_metrics_service,
)

from app.services.vision_congestion_service import (
    vision_congestion_service,
)

from app.services.evaluation_service import (
    evaluation_service,
)


SEED = 789
DURATION = 120
WARMUP = 300

VALIDATION_CASES = [
    ("night", "CAM_001"),
    ("light", "CAM_002"),
    ("normal", "CAM_003"),
    ("rush_hour", "CAM_002"),
    ("heavy", "CAM_001"),
    ("heavy", "CAM_003"),
]


def load_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def save_report(path, report):

    temporary_path = path.with_suffix(".json.tmp")

    temporary_path.write_text(
        json.dumps(
            report,
            indent=4,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    temporary_path.replace(path)


def prepare_scenario(scenario):

    variant = f"{scenario}_seed{SEED}"

    scenario_dir = SCENARIOS_DIR / variant

    if not scenario_dir.exists():

        print(
            f"Generating scenario: {variant}",
            flush=True,
        )

        scenario_generator.generate(
            scenario,
            seed=SEED,
        )

    metadata = load_json(
        scenario_dir / "generation_metadata.json"
    )

    if metadata["route_seed"] != SEED:
        raise ValueError("Invalid scenario seed")

    return variant


def check_metric(value, threshold, minimum=True):

    if value is None:
        return None

    if minimum:
        return value >= threshold

    return value <= threshold


def evaluate_acceptance(evaluation, vision):

    detection = evaluation["detection"]
    counting = evaluation["counting"]
    tracking = evaluation["tracking"]
    speed = evaluation["speed"]
    occupancy = evaluation["occupancy"]
    congestion = evaluation["congestion"]

    return {
        "precision": check_metric(
            detection["precision"], 0.90
        ),

        "recall": check_metric(
            detection["recall"], 0.90
        ),

        "counting_mae": check_metric(
            counting["frame_count_error"]["mae"],
            1.0,
            minimum=False,
        ),

        "unique_count_error": check_metric(
            counting["unique_count_error_percentage"],
            10.0,
            minimum=False,
        ),

        "incorrect_identity_associations": (
            tracking[
                "track_ids_associated_with_multiple_vehicles"
            ] == 0
        ),

        "speed_mae": check_metric(
            speed["error"]["mae"],
            5.0,
            minimum=False,
        ),

        "speed_coverage": check_metric(
            speed["measurement_coverage_percentage"],
            85.0,
        ),

        "occupancy_mae": check_metric(
            occupancy["error"]["mae"],
            2.0,
            minimum=False,
        ),

        "congestion_mae": check_metric(
            congestion["error"]["mae"],
            0.10,
            minimum=False,
        ),

        "congestion_agreement": check_metric(
            congestion["classification_agreement"],
            0.85,
        ),

        "processing_fps": check_metric(
            vision["processing_fps"],
            10.0,
        ),
    }


def validate_case(scenario, camera_id):

    start = time.perf_counter()

    variant = prepare_scenario(scenario)

    # 1. Record ground-truth trajectories

    trajectory = trajectory_exporter.export(
        scenario=variant,
        camera_id=camera_id,
        duration=DURATION,
        warmup=WARMUP,
        seed=SEED,
    )

    source_run_id = trajectory["run_id"]

    # 2. Generate synthetic video

    synthetic_video_service.generate(
        source_run_id
    )

    video_path = (
        RECORDINGS_DIR
        / source_run_id
        / "traffic.mp4"
    )

    # 3. Computer vision processing

    vision = vision_service.process_video(
        video_path=video_path,
        camera_id=camera_id,
        source_run_id=source_run_id,
        data_origin="simulated",
        save_video=False,
    )

    vision_run_id = vision["run_id"]

    # 4. Traffic metrics

    traffic_metrics_service.calculate(
        vision_run_id
    )

    # 5. Congestion estimation

    vision_congestion_service.calculate(
        vision_run_id
    )

    # 6. Scientific evaluation

    evaluation = evaluation_service.evaluate(
        vision_run_id
    )

    acceptance = evaluate_acceptance(
        evaluation,
        vision,
    )

    return {
        "scenario": variant,
        "camera_id": camera_id,
        "source_run_id": source_run_id,
        "vision_run_id": vision_run_id,

        "frame_count": vision["frame_count"],
        "processing_fps": vision["processing_fps"],

        "precision": evaluation["detection"]["precision"],
        "recall": evaluation["detection"]["recall"],
        "f1_score": evaluation["detection"]["f1_score"],

        "visible_vehicle_recall": (
            evaluation["visibility_analysis"][
                "visible_vehicle_recall"
            ]
        ),

        "counting_mae": (
            evaluation["counting"][
                "frame_count_error"
            ]["mae"]
        ),

        "actual_unique_vehicles": (
            evaluation["counting"][
                "actual_unique_vehicles"
            ]
        ),

        "predicted_unique_tracks": (
            evaluation["counting"][
                "predicted_unique_tracks"
            ]
        ),

        "unique_count_error_percentage": (
            evaluation["counting"][
                "unique_count_error_percentage"
            ]
        ),

        "identity_switches": (
            evaluation["tracking"]["identity_switches"]
        ),

        "fragmentation_events": (
            evaluation["tracking"]["fragmentation_events"]
        ),

        "incorrect_identity_associations": (
            evaluation["tracking"][
                "track_ids_associated_with_multiple_vehicles"
            ]
        ),

        "speed_mae_kmh": (
            evaluation["speed"]["error"]["mae"]
        ),

        "speed_coverage_percentage": (
            evaluation["speed"][
                "measurement_coverage_percentage"
            ]
        ),

        "occupancy_mae_pp": (
            evaluation["occupancy"]["error"]["mae"]
        ),

        "congestion_mae": (
            evaluation["congestion"]["error"]["mae"]
        ),

        "congestion_agreement": (
            evaluation["congestion"][
                "classification_agreement"
            ]
        ),

        "acceptance": acceptance,

        "failed_criteria": [
            name
            for name, passed in acceptance.items()
            if passed is False
        ],

        "unavailable_criteria": [
            name
            for name, passed in acceptance.items()
            if passed is None
        ],

        "elapsed_seconds": round(
            time.perf_counter() - start, 2
        ),

        "status": "completed",
    }


def main():

    # Verify final tracker configuration

    if Path(TRACKER_CONFIG).name != (
        "bytetrack_traffic_v2.yaml"
    ):
        raise ValueError(
            "ByteTrack V2 must be selected"
        )

    if CONFIDENCE_THRESHOLD != 0.25:
        raise ValueError(
            "Unexpected confidence threshold"
        )

    validation_id = str(uuid4())

    output_dir = (
        SIMULATION_DIR
        / "validation"
        / validation_id
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    report_path = (
        output_dir / "validation_report.json"
    )

    report = {
        "validation_id": validation_id,
        "data_origin": "simulated",
        "seed": SEED,
        "duration_seconds": DURATION,
        "warmup_seconds": WARMUP,
        "tracker": Path(TRACKER_CONFIG).name,
        "expected_cases": len(VALIDATION_CASES),
        "completed_cases": 0,
        "failed_cases": 0,
        "results": [],
        "errors": [],
        "status": "running",
    }

    save_report(report_path, report)

    start = time.perf_counter()

    for index, (scenario, camera_id) in enumerate(
        VALIDATION_CASES,
        start=1,
    ):

        print(
            f"\n{'=' * 60}\n"
            f"VALIDATION {index}/{len(VALIDATION_CASES)}\n"
            f"Scenario: {scenario}\n"
            f"Camera: {camera_id}\n"
            f"{'=' * 60}",
            flush=True,
        )

        try:

            result = validate_case(
                scenario,
                camera_id,
            )

            report["results"].append(result)

            report["completed_cases"] += 1

            print(
                json.dumps(result, indent=4),
                flush=True,
            )

        except Exception as error:

            report["failed_cases"] += 1

            report["errors"].append({
                "scenario": scenario,
                "camera_id": camera_id,
                "error": str(error),
            })

            traceback.print_exc()

        finally:

            save_report(report_path, report)

    # Consolidate acceptance results

    criteria_summary = {}

    for result in report["results"]:

        for name, passed in result["acceptance"].items():

            counts = criteria_summary.setdefault(
                name,
                {
                    "passed": 0,
                    "failed": 0,
                    "unavailable": 0,
                },
            )

            if passed is True:
                counts["passed"] += 1

            elif passed is False:
                counts["failed"] += 1

            else:
                counts["unavailable"] += 1

    report["criteria_summary"] = criteria_summary

    report["total_processed_frames"] = sum(
        result["frame_count"]
        for result in report["results"]
    )

    report["elapsed_seconds"] = round(
        time.perf_counter() - start,
        2,
    )

    report["status"] = (
        "completed"
        if report["failed_cases"] == 0
        else "completed_with_errors"
    )

    save_report(report_path, report)

    print("\nFINAL VALIDATION REPORT")

    print(
        json.dumps(report, indent=4)
    )

    print(f"\nReport saved to: {report_path}")

    if report["failed_cases"] > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
