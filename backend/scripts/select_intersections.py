
import json
from pathlib import Path

import sumolib


BACKEND_DIR = Path(__file__).resolve().parents[1]

NETWORK_PATH = (
    BACKEND_DIR
    / "simulation/scenarios/tunis/osm.net.xml"
)

OUTPUT_PATH = (
    BACKEND_DIR
    / "simulation/cameras/intersections.json"
)


def select_intersections():
    network = sumolib.net.readNet(str(NETWORK_PATH))

    candidates = []

    for node in network.getNodes():

        incoming = [
            edge for edge in node.getIncoming()
            if edge.allows("passenger")
        ]

        outgoing = [
            edge for edge in node.getOutgoing()
            if edge.allows("passenger")
        ]

        if len(incoming) < 3 or len(outgoing) < 3:
            continue

        if node.getType() not in {
            "traffic_light",
            "traffic_light_right_on_red"
        }:
            continue

        x, y = node.getCoord()

        longitude, latitude = network.convertXY2LonLat(x, y)

        candidates.append({
            "junction_id": node.getID(),
            "junction_type": node.getType(),
            "position": {
                "x": round(x, 2),
                "y": round(y, 2),
                "latitude": latitude,
                "longitude": longitude
            },
            "incoming_edges": [
                edge.getID() for edge in incoming
            ],
            "outgoing_edges": [
                edge.getID() for edge in outgoing
            ],
            "incoming_lanes": sum(
                len(edge.getLanes())
                for edge in incoming
            ),
            "outgoing_lanes": sum(
                len(edge.getLanes())
                for edge in outgoing
            )
        })

    candidates.sort(
        key=lambda item: (
            item["incoming_lanes"]
            + item["outgoing_lanes"]
        ),
        reverse=True
    )

    return candidates[:20]


def main():
    intersections = select_intersections()

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(intersections, file, indent=4)

    print(f"Selected intersections: {len(intersections)}")
    print(f"Output: {OUTPUT_PATH}")

    for index, item in enumerate(intersections, start=1):
        position = item["position"]

        print(
            f"{index}. Junction: {item['junction_id']} | "
            f"Incoming lanes: {item['incoming_lanes']} | "
            f"Outgoing lanes: {item['outgoing_lanes']} | "
            f"GPS: {position['latitude']:.6f}, "
            f"{position['longitude']:.6f}"
        )


if __name__ == "__main__":
    main()

