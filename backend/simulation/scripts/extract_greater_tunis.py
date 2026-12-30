from pathlib import Path

import osmium


SIMULATION_DIR = Path(__file__).resolve().parents[1]

INPUT_PATH = (
    SIMULATION_DIR / "maps/tunisia-261201.osm.pbf"
)

OUTPUT_PATH = (
    SIMULATION_DIR / "maps/greater_tunis.osm"
)

# Greater Tunis bounding box

MIN_LON = 9.75
MIN_LAT = 36.55

MAX_LON = 10.40
MAX_LAT = 37.10


class GreaterTunisExtractor(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()

        self.selected_nodes = set()
        self.selected_ways = set()

    def node(self, node):

        if not node.location.valid():
            return

        if (
            MIN_LON <= node.location.lon <= MAX_LON
            and MIN_LAT <= node.location.lat <= MAX_LAT
        ):
            self.selected_nodes.add(node.id)

    def way(self, way):

        if "highway" not in way.tags:
            return

        if any(
            node.ref in self.selected_nodes
            for node in way.nodes
        ):
            self.selected_ways.add(way.id)


def main():

    if not INPUT_PATH.exists():
        raise FileNotFoundError(INPUT_PATH)

    if OUTPUT_PATH.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT_PATH}"
        )

    print("Scanning Tunisia OSM dataset...")

    extractor = GreaterTunisExtractor()

    extractor.apply_file(str(INPUT_PATH))

    print(
        f"Nodes inside area: "
        f"{len(extractor.selected_nodes):,}"
    )

    print(
        f"Selected highway ways: "
        f"{len(extractor.selected_ways):,}"
    )

    if not extractor.selected_ways:
        raise RuntimeError("No roads found.")

    print("Writing complete road ways...")

    with osmium.BackReferenceWriter(
        str(OUTPUT_PATH),
        ref_src=str(INPUT_PATH),
        overwrite=False,
    ) as writer:

        for obj in osmium.FileProcessor(
            str(INPUT_PATH)
        ):

            if obj.is_way():

                if obj.id in extractor.selected_ways:
                    writer.add(obj)

            elif obj.is_relation():

                if obj.tags.get("type") != "restriction":
                    continue

                if any(
                    member.type == "w"
                    and member.ref in extractor.selected_ways
                    for member in obj.members
                ):
                    writer.add(obj)

    print("\nExtraction completed successfully.")

    print(f"Output: {OUTPUT_PATH}")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1024**2:.2f} MB"
    )


if __name__ == "__main__":
    main()