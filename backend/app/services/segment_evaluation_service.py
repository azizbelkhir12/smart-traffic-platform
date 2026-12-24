
import json

from collections import Counter
from itertools import zip_longest
from uuid import UUID

from app.core.camera_config import GROUND_TRUTH_DIR
from app.core.vision_config import VISION_RESULTS_DIR

from app.core.segment_config import (
    MIN_ASSOCIATION_ACCURACY,
)

from app.services.evaluation_service import (
    evaluation_service,
)


class SegmentEvaluationService:

    @staticmethod
    def load_json(path):

        return json.loads(
            path.read_text(encoding="utf-8")
        )

    @staticmethod
    def ratio(numerator, denominator):

        if denominator == 0:
            return None

        return round(
            numerator / denominator,
            6,
        )

    def evaluate(self, vision_run_id):

        vision_run_id = str(
            UUID(str(vision_run_id))
        )

        run_dir = (
            VISION_RESULTS_DIR / vision_run_id
        )

        summary = self.load_json(
            run_dir / "road_association_summary.json"
        )

        if summary["status"] != "completed":
            raise ValueError(
                "Road association is incomplete"
            )

        if summary["vision_run_id"] != vision_run_id:
            raise ValueError("Vision run mismatch")

        source_run_id = str(
            UUID(summary["source_run_id"])
        )

        ground_truth_path = (
            GROUND_TRUTH_DIR
            / source_run_id
            / "annotations.jsonl"
        )

        associations_path = (
            run_dir / "road_associations.jsonl"
        )

        evaluation_path = (
            run_dir
            / "road_association_evaluation.jsonl"
        )

        temporary_path = evaluation_path.with_suffix(
            ".jsonl.tmp"
        )

        summary_path = (
            run_dir
            / "road_association_evaluation_summary.json"
        )

        summary_temp = summary_path.with_suffix(
            ".json.tmp"
        )

        totals = Counter()
        errors = Counter()
        edge_statistics = {}

        frame_count = 0

        try:

            with (
                ground_truth_path.open(
                    encoding="utf-8"
                ) as ground_truth_file,

                associations_path.open(
                    encoding="utf-8"
                ) as association_file,

                temporary_path.open(
                    "w", encoding="utf-8"
                ) as output_file,
            ):

                for gt_line, prediction_line in zip_longest(
                    ground_truth_file,
                    association_file,
                ):

                    if gt_line is None or prediction_line is None:
                        raise ValueError(
                            "Frame count mismatch"
                        )

                    gt_frame = json.loads(gt_line)

                    prediction_frame = json.loads(
                        prediction_line
                    )

                    if (
                        gt_frame["frame_index"] != frame_count
                        or prediction_frame["frame_index"]
                        != frame_count
                    ):
                        raise ValueError(
                            "Invalid frame sequence"
                        )

                    if (
                        gt_frame["camera_id"]
                        != prediction_frame["camera_id"]
                        or gt_frame["camera_id"]
                        != summary["camera_id"]
                    ):
                        raise ValueError(
                            "Camera mismatch"
                        )

                    ground_truth = gt_frame["annotations"]

                    predictions = prediction_frame[
                        "vehicles"
                    ]

                    if (
                        len(predictions)
                        != prediction_frame["vehicle_count"]
                        or len(ground_truth)
                        != gt_frame["vehicle_count"]
                    ):
                        raise ValueError(
                            "Vehicle count mismatch"
                        )

                    # Reuse IoU to match detections
                    # with ground-truth vehicles.

                    candidates = []

                    for p_index, prediction in enumerate(
                        predictions
                    ):

                        for g_index, actual in enumerate(
                            ground_truth
                        ):

                            iou = evaluation_service.iou(
                                prediction["bbox"],
                                actual["bbox"],
                            )

                            if iou >= 0.50:

                                candidates.append(
                                    (iou, p_index, g_index)
                                )

                    candidates.sort(reverse=True)

                    matched_predictions = set()
                    matched_ground_truth = set()

                    frame_results = []
                    frame_counts = Counter()

                    totals["predicted_instances"] += len(
                        predictions
                    )

                    totals["actual_instances"] += len(
                        ground_truth
                    )

                    for iou, p_index, g_index in candidates:

                        if p_index in matched_predictions:
                            continue

                        if g_index in matched_ground_truth:
                            continue

                        matched_predictions.add(p_index)
                        matched_ground_truth.add(g_index)

                        prediction = predictions[p_index]
                        actual = ground_truth[g_index]

                        actual_edge = actual["edge_id"]

                        predicted_edge = prediction[
                            "edge_id"
                        ]

                        actual_internal = (
                            actual_edge.startswith(":")
                        )

                        stats = edge_statistics.setdefault(
                            actual_edge,
                            {
                                "matched": 0,
                                "correct": 0,
                                "incorrect": 0,
                                "unassigned": 0,
                            },
                        )

                        stats["matched"] += 1

                        totals["matched_instances"] += 1

                        if actual_internal:
                            totals["actual_internal"] += 1
                        else:
                            totals["actual_normal"] += 1

                        if predicted_edge is None:

                            result = "unassigned"

                        elif predicted_edge == actual_edge:

                            result = "correct"

                            totals["resolved"] += 1

                            if actual_internal:
                                totals["correct_internal"] += 1
                            else:
                                totals["correct_normal"] += 1

                            if (
                                prediction["lane_id"]
                                == actual["lane_id"]
                            ):
                                totals["correct_lane"] += 1

                        else:

                            result = "incorrect"

                            totals["resolved"] += 1

                            predicted_internal = (
                                predicted_edge.startswith(":")
                            )

                            if (
                                actual_internal
                                and not predicted_internal
                            ):
                                error_type = "internal_to_normal"

                            elif (
                                not actual_internal
                                and predicted_internal
                            ):
                                error_type = "normal_to_internal"

                            elif actual_internal:
                                error_type = "wrong_internal_edge"

                            else:
                                error_type = "wrong_normal_edge"

                            errors[error_type] += 1

                        if (
                            predicted_edge is not None
                            and not predicted_edge.startswith(":")
                        ):
                            totals["predicted_normal"] += 1

                        totals[result] += 1
                        frame_counts[result] += 1
                        stats[result] += 1

                        frame_results.append({
                            "track_id": prediction["track_id"],
                            "vehicle_id": actual["vehicle_id"],
                            "iou": round(iou, 4),
                            "actual_edge_id": actual_edge,
                            "predicted_edge_id": predicted_edge,
                            "actual_lane_id": actual["lane_id"],
                            "predicted_lane_id":
                                prediction["lane_id"],
                            "association_result": result,
                        })

                    unmatched_predictions = (
                        len(predictions)
                        - len(matched_predictions)
                    )

                    unmatched_ground_truth = (
                        len(ground_truth)
                        - len(matched_ground_truth)
                    )

                    totals["unmatched_predictions"] += (
                        unmatched_predictions
                    )

                    totals["unmatched_ground_truth"] += (
                        unmatched_ground_truth
                    )

                    totals["unmatched_normal_assignments"] += sum(
                        prediction["association_status"]
                        == "assigned"
                        for index, prediction
                        in enumerate(predictions)
                        if index not in matched_predictions
                    )

                    output_file.write(
                        json.dumps({
                            "frame_index": frame_count,
                            "camera_id": summary["camera_id"],
                            "matched_instances": len(
                                matched_predictions
                            ),
                            "correct": frame_counts["correct"],
                            "incorrect": frame_counts["incorrect"],
                            "unassigned": frame_counts["unassigned"],
                            "unmatched_predictions":
                                unmatched_predictions,
                            "unmatched_ground_truth":
                                unmatched_ground_truth,
                            "matches": frame_results,
                        }, allow_nan=False) + "\n"
                    )

                    frame_count += 1

                    if frame_count % 200 == 0:

                        print(
                            f"Evaluated {frame_count}/"
                            f"{summary['frame_count']} frames",
                            flush=True,
                        )

            if frame_count != summary["frame_count"]:
                raise ValueError(
                    "Incomplete evaluation"
                )

            if (
                totals["predicted_instances"]
                != summary["total_vehicle_instances"]
            ):
                raise ValueError(
                    "Prediction total mismatch"
                )

            accuracy = self.ratio(
                totals["correct"],
                totals["resolved"],
            )

            normal_precision = self.ratio(
                totals["correct_normal"],
                totals["predicted_normal"]
                + totals["unmatched_normal_assignments"],
            )

            result = {
                "vision_run_id": vision_run_id,
                "source_run_id": source_run_id,
                "scenario": summary["scenario"],
                "camera_id": summary["camera_id"],
                "frame_count": frame_count,

                "predicted_instances":
                    totals["predicted_instances"],

                "actual_instances":
                    totals["actual_instances"],

                "matched_instances":
                    totals["matched_instances"],

                "correct_associations":
                    totals["correct"],

                "incorrect_associations":
                    totals["incorrect"],

                "unassigned_instances":
                    totals["unassigned"],

                "association_accuracy": accuracy,

                "matched_association_coverage": self.ratio(
                    totals["resolved"],
                    totals["matched_instances"],
                ),

                "overall_correct_association_rate": self.ratio(
                    totals["correct"],
                    totals["matched_instances"],
                ),

                "end_to_end_correct_association_rate": self.ratio(
                    totals["correct"],
                    totals["actual_instances"],
                ),

                "normal_road_precision":
                    normal_precision,

                "normal_road_recall_matched": self.ratio(
                    totals["correct_normal"],
                    totals["actual_normal"],
                ),

                "internal_edge_recall_matched": self.ratio(
                    totals["correct_internal"],
                    totals["actual_internal"],
                ),

                "lane_accuracy_on_correct_edges": self.ratio(
                    totals["correct_lane"],
                    totals["correct"],
                ),

                "unmatched_predictions":
                    totals["unmatched_predictions"],

                "unmatched_ground_truth":
                    totals["unmatched_ground_truth"],

                "error_distribution": dict(errors),

                "edge_statistics": edge_statistics,

                "minimum_accuracy":
                    MIN_ASSOCIATION_ACCURACY,

                "accuracy_target_passed": (
                    accuracy >= MIN_ASSOCIATION_ACCURACY
                    if accuracy is not None
                    else None
                ),

                "evaluation_file": str(evaluation_path),

                "status": "completed",
            }

            summary_temp.write_text(
                json.dumps(
                    result,
                    indent=4,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(evaluation_path)
            summary_temp.replace(summary_path)

            return result

        except Exception:

            temporary_path.unlink(missing_ok=True)
            summary_temp.unlink(missing_ok=True)

            raise


segment_evaluation_service = SegmentEvaluationService()
