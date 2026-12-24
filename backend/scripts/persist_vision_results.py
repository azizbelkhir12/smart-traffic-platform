
import argparse
import json

from app.services.vision_persistence_service import (
    vision_persistence_service,
)


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Persist computer vision traffic "
            "observations in PostgreSQL"
        )
    )

    parser.add_argument(
        "--run-id",
        required=True,
    )

    args = parser.parse_args()

    print(
        "Persisting computer vision results...",
        flush=True,
    )

    result = vision_persistence_service.persist(
        args.run_id
    )

    print(
        json.dumps(result, indent=4)
    )


if __name__ == "__main__":
    main()
