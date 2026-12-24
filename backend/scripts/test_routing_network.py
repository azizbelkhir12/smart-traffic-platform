import sumolib

from app.core.camera_config import NETWORK_PATH


def main():

    print("Loading SUMO network...")

    assert NETWORK_PATH.exists(), "Network file not found"

    network = sumolib.net.readNet(
        str(NETWORK_PATH),
        withInternal=False,
        withConnections=True,
    )

    edges = network.getEdges()

    passenger_edges = {
        edge.getID(): edge
        for edge in edges
        if edge.allows("passenger")
    }

    connection_count = 0
    connected_edges = 0

    for edge in passenger_edges.values():

        outgoing = edge.getOutgoing()

        valid_connections = [
            target
            for target, connections in outgoing.items()
            if target.getID() in passenger_edges
            and any(
                connection.getFromLane().allows("passenger")
                and connection.getToLane().allows("passenger")
                for connection in connections
            )
        ]

        connection_count += len(valid_connections)

        if valid_connections:
            connected_edges += 1

    print("\nNETWORK STATISTICS")
    print("=" * 50)

    print("Network:", NETWORK_PATH.name)
    print("Nodes:", len(network.getNodes()))
    print("Total edges:", len(edges))
    print("Passenger edges:", len(passenger_edges))
    print("Connected passenger edges:", connected_edges)
    print("Directed edge connections:", connection_count)

    assert passenger_edges, "No passenger roads"
    assert connection_count > 0, "No valid connections"

    print("\nSAMPLE ROAD CONNECTIONS")

    for edge in list(passenger_edges.values())[:5]:

        print("\nEdge:", edge.getID())

        print(
            "Length:",
            round(edge.getLength(), 2),
            "m",
        )

        print(
            "Outgoing:",
            [
                target.getID()
                for target, connections
                in edge.getOutgoing().items()
                if target.getID() in passenger_edges
                and any(
                    connection.getFromLane().allows("passenger")
                    and connection.getToLane().allows("passenger")
                    for connection in connections
                )
            ],
        )

    print("\nALL ROUTING NETWORK CHECKS PASSED")


if __name__ == "__main__":
    main()