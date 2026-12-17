
import json
import math

import traci
import traci.constants as tc

from app.core.camera_config import (
    SIMULATION_DIR,
    CAMERAS_DIR,
    INTERSECTIONS_PATH,
    DEFAULT_VIEW_WIDTH_M,
    DEFAULT_VIEW_HEIGHT_M,
)


SCENARIO = "tunis"
DURATION = 1800
WARMUP = 120
SAMPLE_INTERVAL = 5

OUTPUT_PATH = CAMERAS_DIR / "ranked_intersections.json"


def main():

    with INTERSECTIONS_PATH.open(
        "r", encoding="utf-8"
    ) as file:
        intersections = json.load(file)

    config_path = (
        SIMULATION_DIR
        / "scenarios"
        / SCENARIO
        / "osm.sumocfg"
    )

    command = [
        "sumo",
        "-c", str(config_path),
        "--begin", "0",
        "--end", str(DURATION),
        "--step-length", "1",
        "--seed", "42",
        "--no-step-log", "true",
        "--duration-log.disable", "true",
    ]

    statistics = {
        item["junction_id"]: {
            "unique_vehicles": set(),
            "total_vehicle_instances": 0,
            "nonempty_samples": 0,
            "max_vehicles": 0,
        }
        for item in intersections
    }

    radius = math.hypot(
        DEFAULT_VIEW_WIDTH_M / 2,
        DEFAULT_VIEW_HEIGHT_M / 2,
    ) + 20

    sample_count = 0

    traci.start(command, label="camera_analysis")
    connection = traci.getConnection("camera_analysis")

    try:

        junction_ids = set(
            connection.junction.getIDList()
        )

        for item in intersections:

            junction_id = item["junction_id"]

            if junction_id not in junction_ids:
                raise ValueError(
                    f"Unknown junction: {junction_id}"
                )

            connection.junction.subscribeContext(
                junction_id,
                tc.CMD_GET_VEHICLE_VARIABLE,
                radius,
                [
                    tc.VAR_POSITION,
                    tc.VAR_ANGLE,
                    tc.VAR_LENGTH,
                ],
            )

        connection.simulationStep(WARMUP)

        for target_time in range(
            WARMUP + SAMPLE_INTERVAL,
            DURATION + 1,
            SAMPLE_INTERVAL,
        ):

            connection.simulationStep(target_time)

            sample_count += 1

            for item in intersections:

                junction_id = item["junction_id"]

                center_x = item["position"]["x"]
                center_y = item["position"]["y"]

                results = (
                    connection.junction
                    .getContextSubscriptionResults(
                        junction_id
                    )
                    or {}
                )

                visible_vehicles = []

                for vehicle_id, data in results.items():

                    x, y = data[tc.VAR_POSITION]

                    angle = math.radians(
                        data[tc.VAR_ANGLE]
                    )

                    length = data[tc.VAR_LENGTH]

                    x -= math.sin(angle) * length / 2
                    y -= math.cos(angle) * length / 2

                    if (
                        abs(x - center_x)
                        <= DEFAULT_VIEW_WIDTH_M / 2
                        and
                        abs(y - center_y)
                        <= DEFAULT_VIEW_HEIGHT_M / 2
                    ):
                        visible_vehicles.append(vehicle_id)

                count = len(visible_vehicles)

                stats = statistics[junction_id]

                stats["unique_vehicles"].update(
                    visible_vehicles
                )

                stats["total_vehicle_instances"] += count

                stats["max_vehicles"] = max(
                    stats["max_vehicles"],
                    count,
                )

                if count > 0:
                    stats["nonempty_samples"] += 1

            if target_time % 300 == 0:

                active = connection.vehicle.getIDCount()

                print(
                    f"Simulation: {target_time}/{DURATION}s"
                    f" | Active vehicles: {active}"
                )

    finally:
        connection.close()

    ranked = []

    for item in intersections:

        stats = statistics[item["junction_id"]]

        ranked.append({
            **item,
            "traffic_statistics": {
                "unique_vehicles": len(
                    stats["unique_vehicles"]
                ),
                "average_vehicles": round(
                    stats["total_vehicle_instances"]
                    / sample_count, 2
                ),
                "max_vehicles": stats["max_vehicles"],
                "nonempty_samples": stats["nonempty_samples"],
                "activity_percentage": round(
                    stats["nonempty_samples"]
                    / sample_count * 100, 2
                ),
            },
        })

    ranked.sort(
        key=lambda item: (
            item["traffic_statistics"]["unique_vehicles"],
            item["traffic_statistics"]["average_vehicles"],
        ),
        reverse=True,
    )

    with OUTPUT_PATH.open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(ranked, file, indent=4)

    print("\nCAMERA LOCATION RANKING\n")

    for index, item in enumerate(ranked, start=1):

        stats = item["traffic_statistics"]

        print(
            f"{index}. {item['junction_id']}\n"
            f"   Unique vehicles: "
            f"{stats['unique_vehicles']}\n"
            f"   Average vehicles: "
            f"{stats['average_vehicles']}\n"
            f"   Max vehicles: "
            f"{stats['max_vehicles']}\n"
            f"   Activity: "
            f"{stats['activity_percentage']}%\n"
        )

    print(f"Results saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
