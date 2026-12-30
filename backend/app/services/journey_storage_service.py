import threading

from copy import deepcopy
from uuid import uuid4


class JourneyStorageService:

    def __init__(self):

        self.lock = threading.Lock()

        self.journeys = {}

    def save(self, result):

        journey_id = str(uuid4())

        journey = deepcopy(result)

        journey["journey_id"] = journey_id

        with self.lock:

            self.journeys[journey_id] = journey

        return journey_id

    def get(self, journey_id):

        journey_id = str(journey_id)

        with self.lock:

            journey = self.journeys.get(journey_id)

            if journey is None:

                raise ValueError(
                    "Journey not found"
                )

            return deepcopy(journey)

    def update(
        self,
        journey_id,
        result,
        expected_previous=None,
    ):

        journey_id = str(journey_id)

        journey = deepcopy(result)

        journey["journey_id"] = journey_id

        with self.lock:

            previous = self.journeys.get(journey_id)

            if previous is None:

                raise ValueError(
                    "Journey not found"
                )

            # Prevent conflicting concurrent updates.

            if (
                expected_previous is not None
                and previous != expected_previous
            ):

                raise ValueError(
                    "Journey was updated by another request"
                )

            # Verify network compatibility.

            if (
                previous.get("network_id") is None
                or journey.get("network_id")
                != previous.get("network_id")
            ):

                raise ValueError(
                    "Journey routing network mismatch"
                )

            same_run = (
                journey["run_id"]
                == previous["run_id"]
            )

            # Prevent outdated updates within the same run.

            if (
                same_run
                and journey["simulation_time"]
                < previous["simulation_time"]
            ):

                raise ValueError(
                    "Cannot store an older journey update"
                )

            # A simulation transition requires validation.

            if not same_run and expected_previous is None:

                raise ValueError(
                    "Simulation transition requires "
                    "previous journey validation"
                )

            self.journeys[journey_id] = journey

    def delete(self, journey_id):

        with self.lock:

            self.journeys.pop(
                str(journey_id),
                None,
            )

    def clear(self):

        with self.lock:

            self.journeys.clear()


journey_storage_service = JourneyStorageService()