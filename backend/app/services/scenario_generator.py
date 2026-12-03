
import os
import sys
import shutil
import subprocess
import threading
import xml.etree.ElementTree as ET

from pathlib import Path
from tempfile import mkdtemp

from app.core.simulation_config import SCENARIOS_DIR

from app.core.scenario_config import (
    BASE_NETWORK,
    SCENARIO_PRESETS,
    SCENARIO_DURATION,
    SCENARIO_SEED,
    FRINGE_FACTOR
)


class ScenarioGenerator:

    def __init__(self):
        self.lock = threading.Lock()

    def get_presets(self):
        return [
            {
                "name": name,
                "description": preset["description"],
                "period": preset["period"],
                "duration": SCENARIO_DURATION,
                "nominal_trips": int(
                    SCENARIO_DURATION / preset["period"]
                )
            }
            for name, preset in SCENARIO_PRESETS.items()
        ]

    def generate(self, scenario_name: str):

        if scenario_name not in SCENARIO_PRESETS:
            raise ValueError("Invalid scenario name")

        with self.lock:
            return self._generate(scenario_name)

    def _generate(self, scenario_name):

        if not BASE_NETWORK.is_file():
            raise FileNotFoundError(
                "Base SUMO network not found"
            )

        sumo_home = os.environ.get("SUMO_HOME")

        if not sumo_home:
            raise RuntimeError("SUMO_HOME is not configured")

        random_trips = (
            Path(sumo_home)
            / "tools"
            / "randomTrips.py"
        )

        if not random_trips.is_file():
            raise FileNotFoundError("randomTrips.py not found")

        preset = SCENARIO_PRESETS[scenario_name]

        SCENARIOS_DIR.mkdir(
            parents=True, exist_ok=True
        )

        scenario_dir = SCENARIOS_DIR / scenario_name

        if scenario_dir.exists():
            raise FileExistsError(
                f"Scenario '{scenario_name}' already exists"
            )

        temporary_dir = Path(
            mkdtemp(
                prefix=".generating-",
                dir=SCENARIOS_DIR
            )
        )

        try:

            routes_file = temporary_dir / "osm.rou.xml"
            trips_file = temporary_dir / "trips.xml"

            command = [
                sys.executable,
                str(random_trips),

                "-n", str(BASE_NETWORK),
                "-r", str(routes_file),
                "-o", str(trips_file),

                "-b", "0",
                "-e", str(SCENARIO_DURATION),
                "-p", str(preset["period"]),

                "--vehicle-class", "passenger",
                "--fringe-factor", str(FRINGE_FACTOR),
                "--validate",
                "--seed", str(SCENARIO_SEED)
            ]

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode != 0:
                raise RuntimeError(
                    result.stderr or result.stdout
                )

            if not routes_file.is_file():
                raise RuntimeError(
                    "Route generation failed"
                )

            root = ET.parse(routes_file).getroot()

            vehicle_count = len(
                root.findall("vehicle")
            )

            if vehicle_count == 0:
                raise RuntimeError(
                    "No valid vehicles generated"
                )

            self.create_configuration(
                temporary_dir
            )

            temporary_dir.rename(scenario_dir)

            return {
                "status": "generated",
                "scenario": scenario_name,
                "duration": SCENARIO_DURATION,
                "departure_period": preset["period"],
                "nominal_trips": int(
                    SCENARIO_DURATION / preset["period"]
                ),
                "generated_vehicles": vehicle_count,
                "warnings": result.stderr.strip(),
                "data_origin": "simulated"
            }

        except Exception:
            shutil.rmtree(
                temporary_dir,
                ignore_errors=True
            )
            raise

    def create_configuration(self, scenario_dir):

        configuration = """<?xml version="1.0" encoding="UTF-8"?>
<configuration>

    <input>
        <net-file value="../tunis/osm.net.xml"/>
        <route-files value="osm.rou.xml"/>
    </input>

    <time>
        <begin value="0"/>
        <end value="1800"/>
        <step-length value="1"/>
    </time>

    <processing>
        <time-to-teleport value="300"/>
    </processing>

</configuration>
"""

        config_file = scenario_dir / "osm.sumocfg"

        config_file.write_text(
            configuration,
            encoding="utf-8"
        )


scenario_generator = ScenarioGenerator()
