import os
import sys
import json
import shutil
import subprocess
import threading
import hashlib
import xml.etree.ElementTree as ET

from pathlib import Path
from tempfile import mkdtemp

from app.core.simulation_config import SCENARIOS_DIR

from app.core.scenario_config import (
    NETWORK_CONFIGS,
    SCENARIO_PRESETS,
    SCENARIO_DURATION,
    SCENARIO_SEED,
    FRINGE_FACTOR,
)


class ScenarioGenerator:

    def __init__(self):
        self.lock = threading.Lock()

    def get_network_config(self, network_name):

        if network_name not in NETWORK_CONFIGS:
            raise ValueError("Invalid network name")

        return NETWORK_CONFIGS[network_name]

    def get_presets(self, network_name="tunis"):

        network = self.get_network_config(network_name)

        multiplier = network["demand_multiplier"]

        return [
            {
                "name": name,
                "description": preset["description"],
                "period": preset["period"] / multiplier,
                "duration": SCENARIO_DURATION,
                "nominal_trips": int(
                    SCENARIO_DURATION
                    / (preset["period"] / multiplier)
                ),
            }
            for name, preset in SCENARIO_PRESETS.items()
        ]

    def generate(
        self,
        scenario_name: str,
        seed: int = SCENARIO_SEED,
        network_name: str = "tunis",
    ):

        if scenario_name not in SCENARIO_PRESETS:
            raise ValueError("Invalid scenario name")

        if type(seed) is not int or not 0 <= seed <= 2147483647:
            raise ValueError("Invalid random seed")

        self.get_network_config(network_name)

        with self.lock:

            return self._generate(
                scenario_name,
                seed,
                network_name,
            )

    def _generate(
        self,
        scenario_name,
        seed,
        network_name,
    ):

        network = self.get_network_config(network_name)

        network_path = network["path"]

        if not network_path.is_file():
            raise FileNotFoundError(
                f"SUMO network not found: {network_path}"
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

        period = (
            preset["period"]
            / network["demand_multiplier"]
        )

        SCENARIOS_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        base_variant = (
            f"{network['scenario_prefix']}{scenario_name}"
        )

        variant_name = (
            base_variant
            if seed == SCENARIO_SEED
            else f"{base_variant}_seed{seed}"
        )

        scenario_dir = SCENARIOS_DIR / variant_name

        if scenario_dir.exists():
            raise FileExistsError(
                f"Scenario '{variant_name}' already exists"
            )

        temporary_dir = Path(
            mkdtemp(
                prefix=".generating-",
                dir=SCENARIOS_DIR,
            )
        )

        try:

            routes_file = temporary_dir / "osm.rou.xml"
            trips_file = temporary_dir / "trips.xml"

            command = [
                sys.executable,
                str(random_trips),

                "-n", str(network_path),
                "-r", str(routes_file),
                "-o", str(trips_file),

                "-b", "0",
                "-e", str(SCENARIO_DURATION),
                "-p", str(period),

                "--vehicle-class", "passenger",
                "--fringe-factor", str(FRINGE_FACTOR),
                "--validate",
                "--seed", str(seed),
            ]

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=1800,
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
                temporary_dir,
                network_name,
            )

            with routes_file.open("rb") as file:

                route_sha256 = hashlib.file_digest(
                    file,
                    "sha256",
                ).hexdigest()

            with network_path.open("rb") as file:

                network_sha256 = hashlib.file_digest(
                    file,
                    "sha256",
                ).hexdigest()

            generation_metadata = {
                "scenario": scenario_name,
                "variant": variant_name,
                "network": network_name,
                "network_sha256": network_sha256,
                "route_seed": seed,
                "route_sha256": route_sha256,
                "duration": SCENARIO_DURATION,
                "departure_period": period,
                "demand_multiplier": (
                    network["demand_multiplier"]
                ),
                "nominal_trips": int(
                    SCENARIO_DURATION / period
                ),
                "generated_vehicles": vehicle_count,
                "data_origin": "simulated",
            }

            metadata_file = (
                temporary_dir
                / "generation_metadata.json"
            )

            metadata_file.write_text(
                json.dumps(
                    generation_metadata,
                    indent=4,
                ),
                encoding="utf-8",
            )

            temporary_dir.rename(scenario_dir)

            return {
                "status": "generated",
                "scenario": variant_name,
                "base_scenario": scenario_name,
                "network": network_name,
                "network_sha256": network_sha256,
                "route_seed": seed,
                "route_sha256": route_sha256,
                "duration": SCENARIO_DURATION,
                "departure_period": period,
                "nominal_trips": int(
                    SCENARIO_DURATION / period
                ),
                "generated_vehicles": vehicle_count,
                "warnings": result.stderr.strip(),
                "data_origin": "simulated",
            }

        except Exception:

            shutil.rmtree(
                temporary_dir,
                ignore_errors=True,
            )

            raise

    def create_configuration(
        self,
        scenario_dir,
        network_name="tunis",
    ):

        network = self.get_network_config(network_name)

        relative_network_path = os.path.relpath(
            network["path"],
            scenario_dir,
        ).replace("\\", "/")

        configuration = f"""<?xml version="1.0" encoding="UTF-8"?>
<configuration>

    <input>
        <net-file value="{relative_network_path}"/>
        <route-files value="osm.rou.xml"/>
    </input>

    <time>
        <begin value="0"/>
        <end value="{SCENARIO_DURATION}"/>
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
            encoding="utf-8",
        )


scenario_generator = ScenarioGenerator()