import json

from functools import lru_cache

import sumolib

from app.core.camera_config import (
    CAMERAS_PATH,
    NETWORK_PATH,
)


class CameraCoverageService:

    @lru_cache(maxsize=1)
    def get_network(self):

        return sumolib.net.readNet(
            str(NETWORK_PATH)
        )

    def get_camera(self, camera_id: str):

        with CAMERAS_PATH.open(
            "r",
            encoding="utf-8",
        ) as file:

            cameras = json.load(file)

        for camera in cameras:

            if camera["camera_id"] == camera_id:
                return camera

        raise ValueError(
            f"Unknown camera: {camera_id}"
        )

    def get_coverage(self, camera_id: str):

        camera = self.get_camera(camera_id)

        network = self.get_network()

        x = camera["x"]
        y = camera["y"]

        half_width = camera["view_width_m"] / 2
        half_height = camera["view_height_m"] / 2

        corners = [
            (x - half_width, y - half_height),
            (x + half_width, y - half_height),
            (x + half_width, y + half_height),
            (x - half_width, y + half_height),
            (x - half_width, y - half_height),
        ]

        coordinates = []

        for corner_x, corner_y in corners:

            longitude, latitude = (
                network.convertXY2LonLat(
                    corner_x,
                    corner_y,
                )
            )

            coordinates.append(
                [longitude, latitude]
            )

        return {
            "type": "Polygon",
            "coordinates": [coordinates],
        }


camera_coverage_service = CameraCoverageService()