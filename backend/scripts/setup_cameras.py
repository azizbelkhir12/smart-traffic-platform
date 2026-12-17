
import argparse

from app.services.virtual_camera_service import (
    virtual_camera_service
)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--count",
        type=int,
        default=1
    )

    args = parser.parse_args()

    cameras = virtual_camera_service.create_cameras(
        count=args.count
    )

    for camera in cameras:

        center = camera.world_to_pixel(
            camera.x,
            camera.y
        )

        assert center == (
            camera.width // 2,
            camera.height // 2
        )

        assert camera.contains(camera.x, camera.y)

        assert not camera.contains(
            camera.x + camera.view_width_m,
            camera.y
        )

        print(f"Camera: {camera.camera_id}")
        print(f"Junction: {camera.junction_id}")
        print(f"GPS: {camera.latitude}, {camera.longitude}")
        print(f"Resolution: {camera.width}x{camera.height}")
        print(f"FPS: {camera.fps}")
        print(f"Center pixel: {center}")
        print("Camera validation: PASSED")
        print("-" * 40)


if __name__ == "__main__":
    main()
