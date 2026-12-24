import httpx


class RoutingUnavailableError(Exception):
    pass


class RouteNotFoundError(Exception):
    pass


class RoutingService:

    BASE_URL = "https://router.project-osrm.org"

    async def get_routes(
        self,
        start_lat: float,
        start_lng: float,
        end_lat: float,
        end_lng: float,
    ):

        coordinates = (
            f"{start_lng},{start_lat};"
            f"{end_lng},{end_lat}"
        )

        url = (
            f"{self.BASE_URL}"
            f"/route/v1/driving/{coordinates}"
        )

        params = {
            "alternatives": "true",
            "overview": "full",
            "geometries": "geojson",
            "steps": "false",
        }

        try:

            async with httpx.AsyncClient(
                timeout=15.0
            ) as client:

                response = await client.get(
                    url,
                    params=params,
                )

                response.raise_for_status()

                data = response.json()

        except (httpx.HTTPError, ValueError) as exc:

            raise RoutingUnavailableError(
                "Routing service unavailable"
            ) from exc

        if (
            data.get("code") != "Ok"
            or not data.get("routes")
        ):

            raise RouteNotFoundError(
                "No route found between these locations"
            )

        routes = []

        for index, route in enumerate(data["routes"]):

            routes.append({

                "id": index,

                "distance": round(
                    route["distance"] / 1000, 2
                ),

                "duration": round(
                    route["duration"] / 60, 1
                ),

                "coordinates": [
                    [point[1], point[0]]
                    for point in
                    route["geometry"]["coordinates"]
                ],
            })

        return routes


routing_service = RoutingService()