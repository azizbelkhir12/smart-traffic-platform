
import json
from dataclasses import dataclass

from app.core.camera_config import (
    CAMERAS_PATH,
    INTERSECTIONS_PATH,
    RANKED_INTERSECTIONS_PATH,
    DEFAULT_WIDTH,
    DEFAULT_HEIGHT,
    DEFAULT_FPS,
    DEFAULT_VIEW_WIDTH_M,
    DEFAULT_VIEW_HEIGHT_M,
)


@dataclass(frozen=True)
class VirtualCamera:
    camera_id: str
    junction_id: str

    x: float
    y: float

    latitude: float
    longitude: float

    width: int
    height: int
    fps: int

    view_width_m: float
    view_height_m: float

    incoming_edges: list[str]
    outgoing_edges: list[str]

    def contains(self, x: float, y: float) -> bool:
        return (
            abs(x - self.x) <= self.view_width_m / 2
            and
            abs(y - self.y) <= self.view_height_m / 2
        )

    def world_to_pixel(
        self, x: float, y: float
    ) -> tuple[int, int]:

        left = self.x - self.view_width_m / 2
        top = self.y + self.view_height_m / 2

        pixel_x = (
            (x - left)
            / self.view_width_m
            * self.width
        )

        pixel_y = (
            (top - y)
            / self.view_height_m
            * self.height
        )

        return int(pixel_x), int(pixel_y)


class VirtualCameraService:

    def create_cameras(self, count: int = 1):

        source_path = (
            RANKED_INTERSECTIONS_PATH
            if RANKED_INTERSECTIONS_PATH.exists()
            else INTERSECTIONS_PATH
        )

        with source_path.open(
            "r", encoding="utf-8"
        ) as file:
            intersections = json.load(file)

        if source_path == RANKED_INTERSECTIONS_PATH:

            intersections = [
                item for item in intersections
                if item["traffic_statistics"]["unique_vehicles"] > 0
            ]

            intersections.sort(
                key=lambda item: (
                    item["traffic_statistics"]["activity_percentage"],
                    item["traffic_statistics"]["average_vehicles"],
                    item["traffic_statistics"]["unique_vehicles"],
                ),
                reverse=True,
            )

        if not 1 <= count <= len(intersections):
            raise ValueError(
                f"Invalid camera count. "
                f"Available intersections: {len(intersections)}"
            )

        cameras = []

        for index, intersection in enumerate(
            intersections[:count], start=1
        ):
            position = intersection["position"]

            camera = VirtualCamera(
                camera_id=f"CAM_{index:03d}",
                junction_id=intersection["junction_id"],
                x=position["x"],
                y=position["y"],
                latitude=position["latitude"],
                longitude=position["longitude"],
                width=DEFAULT_WIDTH,
                height=DEFAULT_HEIGHT,
                fps=DEFAULT_FPS,
                view_width_m=DEFAULT_VIEW_WIDTH_M,
                view_height_m=DEFAULT_VIEW_HEIGHT_M,
                incoming_edges=intersection["incoming_edges"],
                outgoing_edges=intersection["outgoing_edges"],
            )

            cameras.append(camera)

        CAMERAS_PATH.parent.mkdir(
            parents=True, exist_ok=True
        )

        with CAMERAS_PATH.open(
            "w", encoding="utf-8"
        ) as file:
            json.dump(
                [camera.__dict__ for camera in cameras],
                file,
                indent=4,
            )

        return cameras

    def load_cameras(self):

        with CAMERAS_PATH.open(
            "r", encoding="utf-8"
        ) as file:
            data = json.load(file)

        return [
            VirtualCamera(**item)
            for item in data
        ]


virtual_camera_service = VirtualCameraService()
