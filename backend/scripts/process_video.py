import argparse
import json

from pathlib import Path
from uuid import UUID

from app.core.camera_config import RECORDINGS_DIR
from app.services.vision_service import vision_service


def main():
    parser = argparse.ArgumentParser(
        description="Process traffic video with YOLO and ByteTrack"
    )

    source = parser.add_mutually_exclusive_group(
        required=True
    )

    source.add_argument("--run-id")
    source.add_argument("--video")

    parser.add_argument("--camera")

    parser.add_argument(
        "--origin",
        choices=["real", "simulated"],
        default="real",
    )

    parser.add_argument(
        "--no-video",
        action="store_true",
    )

    args = parser.parse_args()

    if args.run_id:
        run_id = str(UUID(args.run_id))

        recording_dir = RECORDINGS_DIR / run_id

        video_path = recording_dir / "traffic.mp4"

        metadata = json.loads(
            (recording_dir / "metadata.json").read_text(
                encoding="utf-8"
            )
        )

        camera_id = metadata["camera_id"]
        data_origin = "simulated"

    else:
        run_id = None
        video_path = Path(args.video)
        camera_id = args.camera
        data_origin = args.origin

    print("Starting computer vision processing...")
    print(f"Video: {video_path}")
    print(f"Camera: {camera_id}")
    print(f"Data origin: {data_origin}")

    result = vision_service.process_video(
        video_path=video_path,
        camera_id=camera_id,
        source_run_id=run_id,
        data_origin=data_origin,
        save_video=not args.no_video,
    )

    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()