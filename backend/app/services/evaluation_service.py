
import json
import math

from collections import Counter
from itertools import zip_longest
from statistics import mean
from uuid import UUID

import cv2

from app.core.camera_config import (
    GROUND_TRUTH_DIR,
    TRAJECTORIES_DIR,
)

from app.core.vision_config import (
    VISION_RESULTS_DIR,
    EVALUATION_IOU_THRESHOLD,
    EVALUATION_MIN_BBOX_SIDE,
    EVALUATION_MIN_BBOX_AREA,
    STOPPED_SPEED_THRESHOLD_KMH,
)

from app.services.congestion_service import (
    calculate_congestion,
    get_congestion_level,
)

from app.services.vision_congestion_service import (
    vision_congestion_service,
)


class EvaluationService:

    @staticmethod
    def load_json(path):
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    @staticmethod
    def divide(numerator, denominator):
        return (
            numerator / denominator
            if denominator > 0
            else None
        )

    @staticmethod
    def rounded(value):
        return round(value, 4) if value is not None else None

    @staticmethod
    def iou(box_a, box_b):

        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b

        intersection = (
            max(0, min(ax2, bx2) - max(ax1, bx1))
            * max(0, min(ay2, by2) - max(ay1, by1))
        )

        area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
        area_b = max(0, bx2 - bx1) * max(0, by2 - by1)

        union = area_a + area_b - intersection

        return intersection / union if union > 0 else 0.0

    @staticmethod
    def sufficiently_visible(vehicle):

        x1, y1, x2, y2 = vehicle["bbox"]

        width = x2 - x1
        height = y2 - y1

        return (
            width >= EVALUATION_MIN_BBOX_SIDE
            and height >= EVALUATION_MIN_BBOX_SIDE
            and width * height >= EVALUATION_MIN_BBOX_AREA
        )

    def match_vehicles(self, predictions, ground_truth):

        candidates = []

        for pred_index, prediction in enumerate(predictions):

            for gt_index, actual in enumerate(ground_truth):

                overlap = self.iou(
                    prediction["bbox"],
                    actual["bbox"],
                )

                if overlap >= EVALUATION_IOU_THRESHOLD:
                    candidates.append(
                        (overlap, pred_index, gt_index)
                    )

        candidates.sort(reverse=True)

        matched_predictions = set()
        matched_ground_truth = set()

        matches = []

        for overlap, pred_index, gt_index in candidates:

            if pred_index in matched_predictions:
                continue

            if gt_index in matched_ground_truth:
                continue

            matched_predictions.add(pred_index)
            matched_ground_truth.add(gt_index)

            matches.append((
                pred_index,
                gt_index,
                overlap,
            ))

        return matches

    def error_metrics(self, errors):

        if not errors:
            return {
                "samples": 0,
                "mae": None,
                "rmse": None,
                "bias": None,
                "max_absolute_error": None,
            }

        return {
            "samples": len(errors),
            "mae": round(
                mean(abs(error) for error in errors), 4
            ),
            "rmse": round(
                math.sqrt(
                    mean(error ** 2 for error in errors)
                ),
                4,
            ),
            "bias": round(mean(errors), 4),
            "max_absolute_error": round(
                max(abs(error) for error in errors), 4
            ),
        }

    def detection_metrics(self, tp, fp, fn):

        precision = self.divide(tp, tp + fp)
        recall = self.divide(tp, tp + fn)

        f1 = self.divide(
            2 * tp,
            2 * tp + fp + fn,
        )

        return {
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
            "precision": self.rounded(precision),
            "recall": self.rounded(recall),
            "f1_score": self.rounded(f1),
        }

    def evaluate(self, vision_run_id):

        vision_run_id = str(UUID(vision_run_id))

        run_dir = VISION_RESULTS_DIR / vision_run_id

        metadata = self.load_json(
            run_dir / "metadata.json"
        )

        metrics_summary = self.load_json(
            run_dir / "metrics_summary.json"
        )

        congestion_summary = self.load_json(
            run_dir / "congestion_summary.json"
        )

        source_run_id = str(
            UUID(metadata["source_run_id"])
        )

        source_metadata = self.load_json(
            TRAJECTORIES_DIR
            / source_run_id
            / "metadata.json"
        )

        if metadata["data_origin"] != "simulated":
            raise ValueError(
                "Simulated ground truth is required"
            )

        for summary in (
            metrics_summary,
            congestion_summary,
        ):
            if (
                summary["status"] != "completed"
                or summary["vision_run_id"] != vision_run_id
                or summary["source_run_id"] != source_run_id
                or summary["camera_id"] != metadata["camera_id"]
            ):
                raise ValueError("Summary metadata mismatch")

        if metadata["status"] != "completed":
            raise ValueError("Vision run is incomplete")

        if (
            source_metadata["run_id"] != source_run_id
            or source_metadata["camera_id"] != metadata["camera_id"]
            or source_metadata["frame_count"] != metadata["frame_count"]
            or not math.isclose(
                source_metadata["fps"],
                metadata["fps"],
            )
        ):
            raise ValueError(
                "Ground-truth metadata mismatch"
            )

        camera = source_metadata["camera"]

        road_mask = cv2.imread(
            str(run_dir / "road_mask.png"),
            cv2.IMREAD_GRAYSCALE,
        )

        if road_mask is None:
            raise FileNotFoundError("Road mask not found")

        if road_mask.shape != (
            camera["height"],
            camera["width"],
        ):
            raise ValueError("Road mask resolution mismatch")

        road_pixels = cv2.countNonZero(road_mask)

        if road_pixels <= 0:
            raise ValueError("Empty road mask")

        reference_speed = congestion_summary[
            "reference_speed_kmh"
        ]

        ground_truth_path = (
            GROUND_TRUTH_DIR
            / source_run_id
            / "annotations.jsonl"
        )

        metrics_path = run_dir / "metrics.jsonl"
        congestion_path = run_dir / "congestion.jsonl"

        evaluation_path = run_dir / "evaluation.jsonl"
        summary_path = run_dir / "evaluation_summary.json"

        temporary_path = run_dir / "evaluation.jsonl.tmp"
        temporary_summary = run_dir / "evaluation_summary.json.tmp"

        frame_count = 0

        tp = fp = fn = 0

        visible_gt_count = 0
        visible_gt_matches = 0

        predicted_instances = 0
        actual_instances = 0

        unique_predictions = set()
        unique_ground_truth = set()

        count_errors = []
        speed_errors = []
        occupancy_errors = []
        congestion_errors = []
        stopped_ratio_errors = []
        matched_ious = []

        stopped_correct = 0
        stopped_samples = 0

        congestion_correct = 0
        congestion_samples = 0

        congestion_confusion = Counter()

        # Tracking identity evaluation
        last_track_for_vehicle = {}
        previous_matched_frame = {}
        previous_visible_frame = {}

        identity_switches = 0
        consecutive_identity_switches = 0
        fragmentation_events = 0

        vehicle_to_tracks = {}
        track_to_vehicles = {}

        matched_tracked_instances = 0
        total_speed_estimates = 0

        first_simulation_time = None

        try:

            with (
                ground_truth_path.open(
                    "r", encoding="utf-8"
                ) as gt_file,

                metrics_path.open(
                    "r", encoding="utf-8"
                ) as metrics_file,

                congestion_path.open(
                    "r", encoding="utf-8"
                ) as congestion_file,

                temporary_path.open(
                    "w", encoding="utf-8"
                ) as output
            ):

                for lines in zip_longest(
                    gt_file,
                    metrics_file,
                    congestion_file,
                ):

                    if any(line is None for line in lines):
                        raise ValueError(
                            "Input files have different frame counts"
                        )

                    gt_frame, metrics, congestion = [
                        json.loads(line)
                        for line in lines
                    ]

                    for frame in (
                        gt_frame,
                        metrics,
                        congestion,
                    ):
                        if frame["frame_index"] != frame_count:
                            raise ValueError("Frame index mismatch")

                        if frame["camera_id"] != metadata["camera_id"]:
                            raise ValueError("Camera ID mismatch")

                    simulation_time = gt_frame[
                        "simulation_time"
                    ]

                    if first_simulation_time is None:
                        first_simulation_time = simulation_time

                    timestamp = metrics[
                        "timestamp_seconds"
                    ]

                    if not math.isclose(
                        simulation_time - first_simulation_time,
                        timestamp,
                        abs_tol=0.001,
                    ):
                        raise ValueError(
                            "Ground-truth timestamp mismatch"
                        )

                    if not math.isclose(
                        timestamp,
                        congestion["timestamp_seconds"],
                        abs_tol=0.001,
                    ):
                        raise ValueError(
                            "Congestion timestamp mismatch"
                        )

                    predictions = metrics["vehicles"]

                    ground_truth = gt_frame["annotations"]

                    predicted_count = len(predictions)
                    actual_count = len(ground_truth)

                    if (
                        predicted_count != metrics["vehicle_count"]
                        or actual_count != gt_frame["vehicle_count"]
                        or predicted_count != congestion["vehicle_count"]
                    ):
                        raise ValueError("Vehicle count mismatch")

                    predicted_instances += predicted_count
                    actual_instances += actual_count

                    count_error = (
                        predicted_count - actual_count
                    )

                    count_errors.append(count_error)

                    for vehicle in predictions:

                        track_id = vehicle["track_id"]

                        if track_id is not None:
                            unique_predictions.add(track_id)

                        if vehicle["speed_kmh"] is not None:
                            total_speed_estimates += 1

                    for vehicle in ground_truth:

                        unique_ground_truth.add(
                            vehicle["vehicle_id"]
                        )

                        if self.sufficiently_visible(vehicle):
                            visible_gt_count += 1

                    matches = self.match_vehicles(
                        predictions,
                        ground_truth,
                    )

                    frame_tp = len(matches)
                    frame_fp = predicted_count - frame_tp
                    frame_fn = actual_count - frame_tp

                    tp += frame_tp
                    fp += frame_fp
                    fn += frame_fn

                    frame_speed_errors = []
                    matched_details = []

                    frame_switches = 0
                    frame_fragments = 0

                    for pred_index, gt_index, overlap in matches:

                        prediction = predictions[pred_index]
                        actual = ground_truth[gt_index]

                        track_id = prediction["track_id"]
                        vehicle_id = actual["vehicle_id"]

                        matched_ious.append(overlap)

                        if self.sufficiently_visible(actual):
                            visible_gt_matches += 1

                        if track_id is not None:

                            matched_tracked_instances += 1

                            previous_track = (
                                last_track_for_vehicle.get(
                                    vehicle_id
                                )
                            )

                            if (
                                previous_track is not None
                                and previous_track != track_id
                            ):
                                identity_switches += 1
                                frame_switches += 1

                                if previous_matched_frame.get(
                                    vehicle_id
                                ) == frame_count - 1:
                                    consecutive_identity_switches += 1

                            last_match = (
                                previous_matched_frame.get(
                                    vehicle_id
                                )
                            )

                            last_visible = (
                                previous_visible_frame.get(
                                    vehicle_id
                                )
                            )

                            # Recovered track after at least
                            # one unmatched visible frame.
                            if (
                                last_match is not None
                                and last_visible == frame_count - 1
                                and last_match < frame_count - 1
                            ):
                                fragmentation_events += 1
                                frame_fragments += 1

                            last_track_for_vehicle[
                                vehicle_id
                            ] = track_id

                            previous_matched_frame[
                                vehicle_id
                            ] = frame_count

                            vehicle_to_tracks.setdefault(
                                vehicle_id, set()
                            ).add(track_id)

                            track_to_vehicles.setdefault(
                                track_id, set()
                            ).add(vehicle_id)

                        predicted_speed = prediction[
                            "speed_kmh"
                        ]

                        actual_speed = actual["speed_kmh"]

                        speed_error = None

                        if predicted_speed is not None:

                            speed_error = (
                                predicted_speed - actual_speed
                            )

                            speed_errors.append(speed_error)

                            frame_speed_errors.append(
                                speed_error
                            )

                            predicted_stopped = (
                                predicted_speed
                                < STOPPED_SPEED_THRESHOLD_KMH
                            )

                            actual_stopped = (
                                actual_speed
                                < STOPPED_SPEED_THRESHOLD_KMH
                            )

                            stopped_samples += 1

                            if predicted_stopped == actual_stopped:
                                stopped_correct += 1

                        matched_details.append({
                            "track_id": track_id,
                            "vehicle_id": vehicle_id,
                            "iou": round(overlap, 4),
                            "predicted_speed_kmh": predicted_speed,
                            "actual_speed_kmh": actual_speed,
                            "speed_error_kmh": speed_error,
                        })

                    for vehicle in ground_truth:
                        previous_visible_frame[
                            vehicle["vehicle_id"]
                        ] = frame_count

                    # Comparable ground-truth occupancy
                    actual_occupancy, _ = (
                        vision_congestion_service.calculate_occupancy(
                            ground_truth,
                            road_mask,
                            road_pixels,
                        )
                    )

                    predicted_occupancy = congestion[
                        "occupancy_percentage"
                    ]

                    occupancy_error = (
                        predicted_occupancy - actual_occupancy
                    )

                    occupancy_errors.append(
                        occupancy_error
                    )

                    # Comparable ground-truth congestion
                    actual_average_speed = (
                        mean(
                            vehicle["speed_kmh"]
                            for vehicle in ground_truth
                        )
                        if ground_truth
                        else None
                    )

                    actual_stopped_count = sum(
                        vehicle["speed_kmh"]
                        < STOPPED_SPEED_THRESHOLD_KMH
                        for vehicle in ground_truth
                    )

                    actual_congestion = calculate_congestion(
                        vehicle_count=actual_count,
                        average_speed=(
                            actual_average_speed
                            if actual_average_speed is not None
                            else 0.0
                        ),
                        reference_speed=reference_speed,
                        occupancy=actual_occupancy,
                        stopped_vehicles=actual_stopped_count,
                    )

                    actual_level = get_congestion_level(
                        actual_congestion
                    )

                    predicted_congestion = congestion[
                        "congestion_index"
                    ]

                    predicted_level = congestion[
                        "congestion_level"
                    ]

                    congestion_error = None

                    if predicted_congestion is not None:

                        congestion_error = (
                            predicted_congestion
                            - actual_congestion
                        )

                        congestion_errors.append(
                            congestion_error
                        )

                        congestion_samples += 1

                        congestion_confusion[
                            (actual_level, predicted_level)
                        ] += 1

                        if predicted_level == actual_level:
                            congestion_correct += 1

                    actual_stopped_ratio = self.divide(
                        actual_stopped_count,
                        actual_count,
                    )

                    predicted_stopped_ratio = congestion[
                        "stopped_ratio"
                    ]

                    if (
                        actual_stopped_ratio is not None
                        and predicted_stopped_ratio is not None
                    ):
                        stopped_ratio_errors.append(
                            predicted_stopped_ratio
                            - actual_stopped_ratio
                        )

                    frame_result = {
                        "frame_index": frame_count,
                        "timestamp_seconds": timestamp,
                        "simulation_time": simulation_time,
                        "camera_id": metadata["camera_id"],
                        "predicted_vehicle_count": predicted_count,
                        "actual_vehicle_count": actual_count,
                        "count_error": count_error,
                        "true_positives": frame_tp,
                        "false_positives": frame_fp,
                        "false_negatives": frame_fn,
                        "identity_switches": frame_switches,
                        "fragmentation_events": frame_fragments,
                        "speed_mae_kmh": (
                            round(
                                mean(
                                    abs(error)
                                    for error in frame_speed_errors
                                ),
                                4,
                            )
                            if frame_speed_errors
                            else None
                        ),
                        "predicted_average_speed_kmh": metrics[
                            "average_speed_kmh"
                        ],
                        "actual_average_speed_kmh": actual_average_speed,
                        "predicted_occupancy_percentage": predicted_occupancy,
                        "actual_occupancy_percentage": actual_occupancy,
                        "occupancy_error_percentage_points": occupancy_error,
                        "predicted_congestion_index": predicted_congestion,
                        "actual_congestion_index": actual_congestion,
                        "congestion_error": congestion_error,
                        "predicted_congestion_level": predicted_level,
                        "actual_congestion_level": actual_level,
                        "matches": matched_details,
                    }

                    output.write(
                        json.dumps(
                            frame_result,
                            allow_nan=False,
                        ) + "\n"
                    )

                    frame_count += 1

                    if frame_count % 200 == 0:
                        print(
                            f"Evaluated {frame_count}/"
                            f"{metadata['frame_count']} frames",
                            flush=True,
                        )

            if frame_count == 0:
                raise RuntimeError("No frames evaluated")

            if frame_count != metadata["frame_count"]:
                raise RuntimeError("Incomplete evaluation")

            if predicted_instances != metadata["total_detections"]:
                raise RuntimeError("Prediction total mismatch")

            if len(unique_predictions) != metadata["unique_track_count"]:
                raise RuntimeError("Tracking ID total mismatch")

            if tp + fp != predicted_instances:
                raise RuntimeError("Prediction accounting mismatch")

            if tp + fn != actual_instances:
                raise RuntimeError("Ground-truth accounting mismatch")

            actual_unique = len(unique_ground_truth)
            predicted_unique = len(unique_predictions)

            unique_error = predicted_unique - actual_unique

            aggregate_count_error = self.divide(
                abs(predicted_instances - actual_instances) * 100,
                actual_instances,
            )

            unique_error_percentage = self.divide(
                abs(unique_error) * 100,
                actual_unique,
            )

            speed_coverage = self.divide(
                total_speed_estimates * 100,
                predicted_instances,
            )

            matched_speed_coverage = self.divide(
                len(speed_errors) * 100,
                tp,
            )

            detection = self.detection_metrics(
                tp, fp, fn
            )

            counting = {
                "predicted_vehicle_instances": predicted_instances,
                "actual_vehicle_instances": actual_instances,
                "aggregate_error_percentage": self.rounded(
                    aggregate_count_error
                ),
                "predicted_average_count": round(
                    predicted_instances / frame_count, 4
                ),
                "actual_average_count": round(
                    actual_instances / frame_count, 4
                ),
                "frame_count_error": self.error_metrics(
                    count_errors
                ),
                "predicted_unique_tracks": predicted_unique,
                "actual_unique_vehicles": actual_unique,
                "unique_count_error": unique_error,
                "unique_count_error_percentage": self.rounded(
                    unique_error_percentage
                ),
            }

            tracking = {
                "identity_switches": identity_switches,
                "consecutive_identity_switches": (
                    consecutive_identity_switches
                ),
                "fragmentation_events": fragmentation_events,
                "matched_tracked_instances": matched_tracked_instances,
                "matched_unique_vehicles": len(
                    vehicle_to_tracks
                ),
                "vehicles_with_multiple_track_ids": sum(
                    len(track_ids) > 1
                    for track_ids in vehicle_to_tracks.values()
                ),
                "track_ids_associated_with_multiple_vehicles": sum(
                    len(vehicle_ids) > 1
                    for vehicle_ids in track_to_vehicles.values()
                ),
                "vehicle_to_track_ids": {
                    vehicle_id: sorted(track_ids)
                    for vehicle_id, track_ids
                    in vehicle_to_tracks.items()
                },
            }

            speed = {
                "unit": "km/h",
                "measurement_coverage_percentage": self.rounded(
                    speed_coverage
                ),
                "matched_speed_coverage_percentage": self.rounded(
                    matched_speed_coverage
                ),
                "error": self.error_metrics(speed_errors),
            }

            stopped = {
                "threshold_kmh": STOPPED_SPEED_THRESHOLD_KMH,
                "matched_classification_samples": stopped_samples,
                "classification_accuracy": self.rounded(
                    self.divide(
                        stopped_correct,
                        stopped_samples,
                    )
                ),
                "stopped_ratio_error": self.error_metrics(
                    stopped_ratio_errors
                ),
            }

            occupancy = {
                "method": "bbox_road_area",
                "error_unit": "percentage_points",
                "error": self.error_metrics(
                    occupancy_errors
                ),
            }

            congestion_result = {
                "reference_speed_kmh": reference_speed,
                "valid_comparison_frames": congestion_samples,
                "unavailable_comparison_frames": (
                    frame_count - congestion_samples
                ),
                "classification_agreement": self.rounded(
                    self.divide(
                        congestion_correct,
                        congestion_samples,
                    )
                ),
                "error": self.error_metrics(
                    congestion_errors
                ),
                "confusion_matrix": {
                    actual: {
                        predicted: congestion_confusion[
                            (actual, predicted)
                        ]
                        for predicted in (
                            "free",
                            "moderate",
                            "heavy",
                            "severe",
                        )
                    }
                    for actual in (
                        "free",
                        "moderate",
                        "heavy",
                        "severe",
                    )
                },
            }

            summary = {
                "vision_run_id": vision_run_id,
                "source_run_id": source_run_id,
                "scenario": source_metadata["scenario"],
                "camera_id": metadata["camera_id"],
                "data_origin": "simulated",
                "frame_count": frame_count,
                "duration_seconds": metadata["duration_seconds"],
                "iou_threshold": EVALUATION_IOU_THRESHOLD,
                "matching_method": "greedy_one_to_one_iou",
                "detection": detection,
                "visibility_analysis": {
                    "minimum_bbox_side_pixels": (
                        EVALUATION_MIN_BBOX_SIDE
                    ),
                    "minimum_bbox_area_pixels": (
                        EVALUATION_MIN_BBOX_AREA
                    ),
                    "sufficiently_visible_instances": visible_gt_count,
                    "matched_visible_instances": visible_gt_matches,
                    "visible_vehicle_recall": self.rounded(
                        self.divide(
                            visible_gt_matches,
                            visible_gt_count,
                        )
                    ),
                    "small_bbox_instances": (
                        actual_instances - visible_gt_count
                    ),
                },
                "average_matched_iou": (
                    round(mean(matched_ious), 4)
                    if matched_ious
                    else None
                ),
                "counting": counting,
                "tracking": tracking,
                "speed": speed,
                "stopped_vehicles": stopped,
                "occupancy": occupancy,
                "congestion": congestion_result,
                "evaluation_file": str(evaluation_path),
                "status": "completed",
            }

            temporary_summary.write_text(
                json.dumps(
                    summary,
                    indent=4,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(evaluation_path)
            temporary_summary.replace(summary_path)

            return summary

        except BaseException:

            temporary_path.unlink(missing_ok=True)
            temporary_summary.unlink(missing_ok=True)

            raise


evaluation_service = EvaluationService()
