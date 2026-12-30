from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]

SIMULATION_DIR = BACKEND_DIR / "simulation"
SCENARIOS_DIR = SIMULATION_DIR / "scenarios"

DEFAULT_SCENARIO = "greater_tunis_normal"

SUMO_BINARY = "sumo"
SUMO_GUI_BINARY = "sumo-gui"

# Automatic simulation management

AUTO_START_SIMULATION = True
AUTO_START_GUI = False

AUTO_RESTART_SIMULATION = True

SIMULATION_MONITOR_INTERVAL = 2

SIMULATION_RESTART_DELAY = 5

# Simulation configuration

SIMULATION_DURATION = 1800
SIMULATION_SPEED = 1.0

# Live traffic configuration

COLLECTION_INTERVAL = 10
MAX_SNAPSHOT_AGE_SECONDS = 30

# Reproducibility

RANDOM_SEED = 42

# Database persistence

DATABASE_SAVE_INTERVAL = 300
DATABASE_BATCH_SIZE = 1000
DATABASE_QUEUE_SIZE = 2
