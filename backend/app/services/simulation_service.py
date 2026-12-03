
from logging import config
from multiprocessing.dummy import connection
from multiprocessing.dummy import connection
import threading
from uuid import uuid4
import xml.etree.ElementTree as ET
import traci

from networkx import config

import logging

from app.repositories.traffic_repository import (
    traffic_repository
)

from app.core.simulation_config import (
    DATABASE_SAVE_INTERVAL
)

logger = logging.getLogger(__name__)


from app.core.simulation_config import (
    SCENARIOS_DIR,
    SUMO_BINARY,
    SUMO_GUI_BINARY,
    COLLECTION_INTERVAL,
    SIMULATION_DURATION,
    SIMULATION_DELAY,
    RANDOM_SEED
)

from app.services.traffic_collector import TrafficCollector

class SimulationService:

    def __init__(self):

        self.thread = None
        self.lock = threading.Lock()
        self.stop_event = threading.Event()

        self.status = "idle"
        self.scenario = None
        self.run_id = None
        self.simulation_time = 0.0
        self.vehicle_count = 0

        self.latest_observations = []
        self.network = []
        self.error = None

    def list_scenarios(self):

        if not SCENARIOS_DIR.exists():
            return []

        return sorted([
            folder.name
            for folder in SCENARIOS_DIR.iterdir()
            if folder.is_dir()
            and (folder / "osm.sumocfg").is_file()
        ])

    def start(self, scenario: str, gui: bool = False):

        if scenario not in self.list_scenarios():
            raise FileNotFoundError(
                f"Scenario not found: {scenario}"
            )

        with self.lock:

            if self.thread and self.thread.is_alive():
                raise RuntimeError(
                    "A simulation is already running"
                )

            config = (
                SCENARIOS_DIR
                / scenario
                / "osm.sumocfg"
            )

            self.stop_event.clear()

            self.status = "starting"
            self.scenario = scenario
            self.run_id = str(uuid4())
            self.simulation_time = 0.0
            self.vehicle_count = 0
            self.latest_observations = []
            self.network = []
            self.error = None

            self.thread = threading.Thread(
                target=self._run,
                args=(config, gui, self.run_id),
                daemon=True
            )

            self.thread.start()

            return {
                "status": "starting",
                "scenario": scenario,
                "run_id": self.run_id
            }

    
    def _run(self, config, gui, run_id):

        connection = None
        run_created = False

        final_status = "completed"
        final_error = None

        try:

            # Register the simulation execution

            source_id = (
                traffic_repository.register_source()
            )

            traffic_repository.create_run(
                run_id=run_id,
                source_id=source_id,
                scenario=self.scenario
            )

            run_created = True

            # Read the shared network path

            config_root = ET.parse(config).getroot()

            net_file = config_root.find(
                "input/net-file"
            )

            if net_file is None:
                raise RuntimeError(
                    "Network configuration missing"
                )

            network_path = (
                config.parent
                / net_file.attrib["value"]
            ).resolve()

            network_id = (
                traffic_repository.get_network_id(
                    network_path
                )
            )

            # Start SUMO

            binary = (
                SUMO_GUI_BINARY if gui else SUMO_BINARY
            )

            command = [
                binary,
                "-c", str(config),
                "--seed", str(RANDOM_SEED),
                "--no-step-log", "true"
            ]

            if gui:
                command.extend(["--start"])

            traci.start(command, label=run_id)

            connection = traci.getConnection(run_id)

            collector = TrafficCollector(
                connection,
                network_path
            )

            # Register geographical road segments

            network = collector.get_network()

            segment_mapping = (
                traffic_repository.register_network(
                    network_id,
                    network
                )
            )

            print(
                f"Registered road segments: "
                f"{len(segment_mapping)}"
            )

            traffic_repository.update_run_status(
                run_id,
                "running"
            )

            with self.lock:

                self.network = network

                self.status = (
                    "stopping"
                    if self.stop_event.is_set()
                    else "running"
                )

            next_collection = 0.0
            next_database_save = DATABASE_SAVE_INTERVAL

            # Execute simulation

            while not self.stop_event.is_set():

                connection.simulationStep()

                current_time = (
                    connection.simulation.getTime()
                )

                should_finish = (
                    current_time >= SIMULATION_DURATION
                    or
                    connection.simulation
                    .getMinExpectedNumber() == 0
                )

                should_save = (
                    current_time >= next_database_save
                    or should_finish
                )

                if (
                    current_time >= next_collection
                    or should_save
                ):

                    observations = collector.collect(
                        current_time
                    )

                    vehicle_count = (
                        connection.vehicle.getIDCount()
                    )

                    with self.lock:

                        self.simulation_time = current_time
                        self.vehicle_count = vehicle_count

                        self.latest_observations = (
                            observations
                        )

                    next_collection = (
                        current_time + COLLECTION_INTERVAL
                    )

                    # Save historical snapshots

                    if should_save:

                        inserted = (
                            traffic_repository
                            .save_observations(
                                run_id,
                                observations,
                                segment_mapping
                            )
                        )

                        print(
                            f"[DATABASE] "
                            f"Time: {current_time:.0f}s | "
                            f"Inserted: {inserted}"
                        )

                        next_database_save = (
                            current_time
                            + DATABASE_SAVE_INTERVAL
                        )

                if should_finish:
                    break

                self.stop_event.wait(
                    SIMULATION_DELAY
                )

            final_status = (
                "stopped"
                if self.stop_event.is_set()
                else "completed"
            )

        except Exception as exc:

            logger.exception(
                "Simulation execution failed"
            )

            final_error = str(exc)
            final_status = "error"

        finally:

            if connection is not None:

                try:
                    connection.close()

                except Exception as exc:

                    logger.exception(
                        "TraCI shutdown failed"
                    )

                    final_status = "error"
                    final_error = str(exc)

            if run_created:

                try:

                    traffic_repository.update_run_status(
                        run_id,
                        final_status,
                        final_error
                    )

                except Exception as exc:

                    logger.exception(
                        "Could not finalize database run"
                    )

                    final_status = "error"
                    final_error = str(exc)

            with self.lock:

                self.status = final_status
                self.error = final_error


    def stop(self):

        with self.lock:

            if not self.thread or not self.thread.is_alive():
                return {"status": self.status}

            self.stop_event.set()

            if self.status in ("starting", "running"):
                self.status = "stopping"

            return {"status": self.status}

    def get_status(self):

        with self.lock:

            return {
                "status": self.status,
                "scenario": self.scenario,
                "run_id": self.run_id,
                "simulation_time": self.simulation_time,
                "vehicle_count": self.vehicle_count,
                "road_segments": len(self.network),
                "data_origin": "simulated",
                "error": self.error
            }

    def get_traffic(self):

        with self.lock:

            return {
                "scenario": self.scenario,
                "run_id": self.run_id,
                "status": self.status,
                "simulation_time": self.simulation_time,
                "observations": list(self.latest_observations)
            }

    def get_network(self):

        with self.lock:

            return {
                "type": "FeatureCollection",
                "features": list(self.network)
            }

simulation_service = SimulationService()