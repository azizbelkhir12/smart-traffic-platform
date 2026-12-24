
import argparse
import json
import math

from collections import defaultdict
from pathlib import Path

from app.core.camera_config import GROUND_TRUTH_DIR
from app.core.vision_config import VISION_RESULTS_DIR


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path):
    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def bbox_center(bbox):
    x1, y1, x2, y2 = bbox

    return (
        (x1 + x2) / 2,
        (y1 + y2) / 2,
    )


def touches_boundary(bbox, width, height, margin=3):
    x1, y1, x2, y2 = bbox

    return (
        x1 <= margin
        or y1 <= margin
        or x2 >= width - margin
        or y2 >= height - margin
    )


def analyze(run_id):

    run_dir = VISION_RESULTS_DIR / run_id

    metadata = load_json(
        run_dir / "metadata.json"
    )

    evaluation = load_jsonl(
        run_dir / "evaluation.jsonl"
    )

    ground_truth = load_jsonl(
        GROUND_TRUTH_DIR
        / metadata["source_run_id"]
        / "annotations.jsonl"
    )

    fps = metadata["fps"]
    width = metadata["width"]
    height = metadata["height"]

    if len(evaluation) != len(ground_truth):
        raise ValueError("Frame count mismatch")

    visible_frames = defaultdict(dict)
    matched_frames = defaultdict(list)

    for gt_frame, eval_frame in zip(
        ground_truth,
        evaluation,
    ):

        frame_index = gt_frame["frame_index"]

        if frame_index != eval_frame["frame_index"]:
            raise ValueError("Frame alignment mismatch")

        for vehicle in gt_frame["annotations"]:

            visible_frames[vehicle["vehicle_id"]][
                frame_index
            ] = vehicle

        for match in eval_frame["matches"]:

            if match["track_id"] is None:
                continue

            matched_frames[match["vehicle_id"]].append({
                "frame_index": frame_index,
                "track_id": match["track_id"],
                "iou": match["iou"],
            })

    events = []

    for vehicle_id, matches in matched_frames.items():

        for previous, current in zip(
            matches,
            matches[1:],
        ):

            if previous["track_id"] == current["track_id"]:
                continue

            previous_frame = previous["frame_index"]
            current_frame = current["frame_index"]

            gap_frames = (
                current_frame - previous_frame - 1
            )

            visibility = visible_frames[vehicle_id]

            visible_during_gap = sum(
                frame in visibility
                for frame in range(
                    previous_frame + 1,
                    current_frame,
                )
            )

            invisible_during_gap = (
                gap_frames - visible_during_gap
            )

            previous_bbox = visibility[
                previous_frame
            ]["bbox"]

            current_bbox = visibility[
                current_frame
            ]["bbox"]

            previous_center = bbox_center(
                previous_bbox
            )

            current_center = bbox_center(
                current_bbox
            )

            displacement = math.dist(
                previous_center,
                current_center,
            )

            previous_boundary = touches_boundary(
                previous_bbox,
                width,
                height,
            )

            current_boundary = touches_boundary(
                current_bbox,
                width,
                height,
            )

            if gap_frames == 0:

                cause = "consecutive_identity_change"

            elif invisible_during_gap == gap_frames:

                cause = "left_camera_view"

            elif invisible_during_gap > 0:

                cause = "partial_visibility_interruption"

            elif previous_boundary or current_boundary:

                cause = "boundary_tracking_interruption"

            else:

                cause = "tracking_interruption_inside_view"

            events.append({
                "vehicle_id": vehicle_id,
                "previous_track_id": previous["track_id"],
                "new_track_id": current["track_id"],
                "previous_frame": previous_frame,
                "new_frame": current_frame,
                "gap_frames": gap_frames,
                "gap_seconds": round(
                    gap_frames / fps, 3
                ),
                "visible_during_gap": visible_during_gap,
                "invisible_during_gap": invisible_during_gap,
                "previous_bbox": previous_bbox,
                "new_bbox": current_bbox,
                "previous_boundary": previous_boundary,
                "new_boundary": current_boundary,
                "displacement_pixels": round(
                    displacement, 3
                ),
                "suspected_cause": cause,
            })

    events.sort(
        key=lambda event: event["previous_frame"]
    )

    causes = defaultdict(int)

    for event in events:
        causes[event["suspected_cause"]] += 1

    summary = {
        "vision_run_id": run_id,
        "source_run_id": metadata["source_run_id"],
        "tracker": metadata["tracker"],
        "fps": fps,
        "total_identity_changes": len(events),
        "affected_vehicles": len({
            event["vehicle_id"]
            for event in events
        }),
        "maximum_gap_frames": max(
            (
                event["gap_frames"]
                for event in events
            ),
            default=0,
        ),
        "suspected_causes": dict(causes),
        "events": events,
        "status": "completed",
    }

    output_path = run_dir / "tracking_gap_analysis.json"

    output_path.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    return summary


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        required=True,
    )

    args = parser.parse_args()

    result = analyze(args.run_id)

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()
