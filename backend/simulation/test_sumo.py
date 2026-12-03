
from pathlib import Path
import traci

CONFIG_PATH = (
    Path(__file__).resolve().parent
    / "scenarios"
    / "tunis"
    / "osm.sumocfg"
)


def run_simulation():

    traci.start([
        "sumo-gui",
        "-c", str(CONFIG_PATH),
        "--start",
        "--delay", "20"
    ])

    try:
        edge_ids = [
            edge_id
            for edge_id in traci.edge.getIDList()
            if not edge_id.startswith(":")
        ]

        print(f"Road segments: {len(edge_ids)}")

        while (
            traci.simulation.getMinExpectedNumber() > 0
            and traci.simulation.getTime() < 1800
        ):

            traci.simulationStep()

            current_time = traci.simulation.getTime()

            if int(current_time) % 10 == 0:

                vehicle_ids = traci.vehicle.getIDList()

                vehicle_count = len(vehicle_ids)

                speeds = [
                    traci.vehicle.getSpeed(vehicle_id)
                    for vehicle_id in vehicle_ids
                ]

                average_speed = (
                    sum(speeds) / vehicle_count * 3.6
                    if vehicle_count else 0
                )

                stopped_vehicles = sum(
                    speed < 0.1 for speed in speeds
                )

                print(
                    f"Time: {current_time:.0f}s | "
                    f"Vehicles: {vehicle_count} | "
                    f"Speed: {average_speed:.2f} km/h | "
                    f"Stopped: {stopped_vehicles}"
                )

    finally:
        traci.close()


if __name__ == "__main__":
    run_simulation()

