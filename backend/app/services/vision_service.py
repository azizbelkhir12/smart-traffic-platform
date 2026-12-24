
import hashlib
import json
import math
import shutil
import time

from pathlib import Path
from uuid import uuid4

import cv2
import torch
import ultralytics

from ultralytics import YOLO

from app.core.vision_config import (
    MODEL_PATH,
    VISION_RESULTS_DIR,
    TRACKER_CONFIG,
    IMAGE_SIZE,
    CONFIDENCE_THRESHOLD,
    IOU_THRESHOLD,
    VEHICLE_CLASS_ID,
    DEFAULT_DEVICE,
    GPU_PRECISION,
    CPU_PRECISION,
)


class VisionService:

    def process_video(
        self,
        video_path,
        camera_id=None,
        source_run_id=None,
        data_origin="real",
        save_video=True,
    ):

        video_path = Path(video_path).resolve()

        if not video_path.is_file():
            raise FileNotFoundError(
                f"Video not found: {video_path}"
            )

        if not MODEL_PATH.is_file():
            raise FileNotFoundError(
                f"Model not found: {MODEL_PATH}"
            )

        if data_origin not in {"real", "simulated"}:
            raise ValueError("Invalid data origin")

        # Resolve tracker configuration
        tracker_path = Path(TRACKER_CONFIG)

        if not tracker_path.is_file():

            tracker_path = (
                Path(ultralytics.__file__).parent
                / "cfg"
                / "trackers"
                / TRACKER_CONFIG
            )

        if not tracker_path.is_file():
            raise FileNotFoundError(
                f"Tracker configuration not found: {TRACKER_CONFIG}"
            )

        tracker_config_content = tracker_path.read_bytes()

        tracker_config_sha256 = hashlib.sha256(
            tracker_config_content
        ).hexdigest()

        # Create independent processing run
        run_id = str(uuid4())

        output_dir = VISION_RESULTS_DIR / run_id

        output_dir.mkdir(
            parents=True,
            exist_ok=False,
        )

        tracking_path = output_dir / "tracking.jsonl"
        metadata_path = output_dir / "metadata.json"
        output_video_path = output_dir / "tracked.mp4"
        tracker_snapshot = output_dir / "tracker_config.yaml"

        capture = None
        writer = None
        model = None

        unique_track_ids = set()

        frame_index = 0
        total_detections = 0
        total_tracked_instances = 0
        nonempty_frames = 0
        max_vehicle_count = 0

        start_time = time.perf_counter()

        try:

            # Preserve the exact tracker configuration
            tracker_snapshot.write_bytes(
                tracker_config_content
            )

            # Open input video
            capture = cv2.VideoCapture(
                str(video_path)
            )

            if not capture.isOpened():
                raise RuntimeError(
                    "Cannot open video"
                )

            fps = float(
                capture.get(cv2.CAP_PROP_FPS)
            )

            width = int(
                capture.get(cv2.CAP_PROP_FRAME_WIDTH)
            )

            height = int(
                capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
            )

            expected_frames = int(
                capture.get(cv2.CAP_PROP_FRAME_COUNT)
            )

            if (
                not math.isfinite(fps)
                or fps <= 0
                or width <= 0
                or height <= 0
            ):
                raise ValueError(
                    "Invalid video metadata"
                )

            # Select device and inference precision
            use_cuda = torch.cuda.is_available()

            device = (
                DEFAULT_DEVICE
                if use_cuda
                else "cpu"
            )

            precision = (
                GPU_PRECISION
                if use_cuda
                else CPU_PRECISION
            )

            device_name = (
                torch.cuda.get_device_name(device)
                if use_cuda
                else "CPU"
            )

            print(f"Vision run: {run_id}", flush=True)
            print(f"Device: {device_name}", flush=True)
            print(f"Precision: FP{precision}", flush=True)
            print(f"Resolution: {width}x{height}", flush=True)
            print(f"Video FPS: {fps}", flush=True)
            print(f"Expected frames: {expected_frames}", flush=True)
            print(f"Tracker: {tracker_path.name}", flush=True)
            print(
                f"Confidence threshold: {CONFIDENCE_THRESHOLD}",
                flush=True,
            )

            # Create a fresh model for each independent video
            model = YOLO(str(MODEL_PATH))

            # Initialize annotated video writer
            if save_video:

                writer = cv2.VideoWriter(
                    str(output_video_path),
                    cv2.VideoWriter_fourcc(*"mp4v"),
                    fps,
                    (width, height),
                )

                if not writer.isOpened():
                    raise RuntimeError(
                        "Cannot create output video"
                    )

            print(
                "Starting frame processing...",
                flush=True,
            )

            with tracking_path.open(
                "w",
                encoding="utf-8",
            ) as tracking_file:

                while True:

                    success, frame = capture.read()

                    if not success:
                        break

                    # YOLO detection and persistent ByteTrack tracking
                    results = model.track(
                        source=frame,
                        persist=True,
                        tracker=str(tracker_snapshot),
                        imgsz=IMAGE_SIZE,
                        conf=CONFIDENCE_THRESHOLD,
                        iou=IOU_THRESHOLD,
                        classes=[VEHICLE_CLASS_ID],
                        device=device,
                        quantize=precision,
                        verbose=False,
                    )

                    result = results[0]

                    vehicles = self.extract_vehicles(
                        result
                    )

                    tracked_vehicles = [
                        vehicle
                        for vehicle in vehicles
                        if vehicle["track_id"] is not None
                    ]

                    # Update unique tracking IDs
                    for vehicle in tracked_vehicles:

                        unique_track_ids.add(
                            vehicle["track_id"]
                        )

                    vehicle_count = len(vehicles)

                    total_detections += vehicle_count

                    total_tracked_instances += len(
                        tracked_vehicles
                    )

                    max_vehicle_count = max(
                        max_vehicle_count,
                        vehicle_count,
                    )

                    if vehicle_count > 0:
                        nonempty_frames += 1

                    # Frame-level tracking information
                    frame_data = {
                        "frame_index": frame_index,
                        "timestamp_seconds": round(
                            frame_index / fps,
                            6,
                        ),
                        "camera_id": camera_id,
                        "vehicle_count": vehicle_count,
                        "tracked_vehicle_count": len(
                            tracked_vehicles
                        ),
                        "unique_tracks_so_far": len(
                            unique_track_ids
                        ),
                        "vehicles": vehicles,
                    }

                    tracking_file.write(
                        json.dumps(
                            frame_data,
                            allow_nan=False,
                        ) + "\n"
                    )

                    # Generate annotated video
                    if writer is not None:

                        annotated_frame = result.plot()

                        self.draw_statistics(
                            annotated_frame,
                            vehicle_count,
                            len(unique_track_ids),
                        )

                        writer.write(
                            annotated_frame
                        )

                    frame_index += 1

                    # Display processing progress
                    if frame_index % 50 == 0:

                        elapsed = (
                            time.perf_counter()
                            - start_time
                        )

                        processing_fps = (
                            frame_index
                            / max(elapsed, 0.001)
                        )

                        if expected_frames > 0:

                            percentage = (
                                frame_index
                                / expected_frames
                                * 100
                            )

                            progress = (
                                f"{frame_index}/{expected_frames}"
                                f" ({percentage:.1f}%)"
                            )

                        else:

                            progress = str(frame_index)

                        print(
                            f"Processed {progress} frames "
                            f"| {processing_fps:.2f} FPS "
                            f"| Vehicles: {vehicle_count} "
                            f"| Unique IDs: {len(unique_track_ids)}",
                            flush=True,
                        )

            # Validate processed frames
            if frame_index == 0:

                raise RuntimeError(
                    "No frames processed"
                )

            if (
                expected_frames > 0
                and frame_index != expected_frames
            ):

                raise RuntimeError(
                    f"Incomplete video processing: "
                    f"{frame_index}/{expected_frames}"
                )

            # Finalize annotated video
            if writer is not None:

                writer.release()
                writer = None

            elapsed = (
                time.perf_counter()
                - start_time
            )

            # Generate final processing metadata
            metadata = {
                "run_id": run_id,
                "source_run_id": source_run_id,
                "camera_id": camera_id,
                "data_origin": data_origin,
                "acquisition_method": "computer_vision",

                "model": MODEL_PATH.name,

                "tracker": tracker_path.name,
                "tracker_config_sha256": tracker_config_sha256,
                "tracker_config_file": str(tracker_snapshot),

                "ultralytics_version": ultralytics.__version__,

                "device": str(device),
                "device_name": device_name,
                "precision": f"FP{precision}",

                "fps": fps,
                "width": width,
                "height": height,

                "frame_count": frame_index,

                "duration_seconds": round(
                    frame_index / fps,
                    6,
                ),

                "nonempty_frames": nonempty_frames,

                "total_detections": total_detections,

                "total_tracked_instances": (
                    total_tracked_instances
                ),

                "unique_track_count": len(
                    unique_track_ids
                ),

                "average_vehicle_count": round(
                    total_detections / frame_index,
                    4,
                ),

                "max_vehicle_count": max_vehicle_count,

                "processing_time_seconds": round(
                    elapsed,
                    3,
                ),

                "processing_fps": round(
                    frame_index / max(elapsed, 0.001),
                    2,
                ),

                "confidence_threshold": (
                    CONFIDENCE_THRESHOLD
                ),

                "iou_threshold": IOU_THRESHOLD,
                "image_size": IMAGE_SIZE,

                "source_video": str(video_path),
                "tracking_file": str(tracking_path),

                "annotated_video": (
                    str(output_video_path)
                    if save_video
                    else None
                ),

                "status": "completed",
            }

            metadata_path.write_text(
                json.dumps(
                    metadata,
                    indent=4,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            print(
                "\nVideo processing completed successfully.",
                flush=True,
            )

            return metadata

        except BaseException as error:

            # Release resources before removing incomplete results
            if capture is not None:

                capture.release()
                capture = None

            if writer is not None:

                writer.release()
                writer = None

            shutil.rmtree(
                output_dir,
                ignore_errors=True,
            )

            if isinstance(error, KeyboardInterrupt):

                print(
                    "\nProcessing interrupted by user.",
                    flush=True,
                )

            else:

                print(
                    f"\nProcessing failed: {error}",
                    flush=True,
                )

            raise

        finally:

            if capture is not None:
                capture.release()

            if writer is not None:
                writer.release()

            if model is not None:
                del model

    @staticmethod
    def extract_vehicles(result):

        boxes = result.boxes

        if boxes is None or len(boxes) == 0:
            return []

        coordinates = boxes.xyxy.cpu().tolist()

        confidences = boxes.conf.cpu().tolist()

        classes = boxes.cls.cpu().tolist()

        track_ids = (
            boxes.id.int().cpu().tolist()
            if boxes.id is not None
            else [None] * len(boxes)
        )

        vehicles = []

        for bbox, confidence, class_id, track_id in zip(
            coordinates,
            confidences,
            classes,
            track_ids,
        ):

            x1, y1, x2, y2 = bbox

            vehicles.append({
                "track_id": track_id,

                "class_id": int(class_id),

                "class_name": "vehicle",

                "confidence": round(
                    confidence,
                    6,
                ),

                "bbox": [
                    round(x1, 3),
                    round(y1, 3),
                    round(x2, 3),
                    round(y2, 3),
                ],

                "center_x": round(
                    (x1 + x2) / 2,
                    3,
                ),

                "center_y": round(
                    (y1 + y2) / 2,
                    3,
                ),

                "bbox_area": round(
                    max(0, x2 - x1)
                    * max(0, y2 - y1),
                    3,
                ),
            })

        return vehicles

    @staticmethod
    def draw_statistics(
        frame,
        vehicle_count,
        unique_tracks,
    ):

        cv2.rectangle(
            frame,
            (10, 10),
            (360, 90),
            (30, 30, 30),
            -1,
        )

        cv2.putText(
            frame,
            f"Current vehicles: {vehicle_count}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
        )

        cv2.putText(
            frame,
            f"Unique track IDs: {unique_tracks}",
            (20, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2,
        )


vision_service = VisionService()
