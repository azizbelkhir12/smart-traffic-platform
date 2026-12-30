from app.core.simulation_config import SCENARIOS_DIR


BASE_NETWORK = (
    SCENARIOS_DIR / "tunis" / "osm.net.xml"
)

GREATER_TUNIS_NETWORK = (
    SCENARIOS_DIR / "greater_tunis" / "osm.net.xml"
)

NETWORK_CONFIGS = {
    "tunis": {
        "path": BASE_NETWORK,
        "demand_multiplier": 1.0,
        "scenario_prefix": "",
    },
    "greater_tunis": {
        "path": GREATER_TUNIS_NETWORK,
        "demand_multiplier": 4.0,
        "scenario_prefix": "greater_tunis_",
    },
}

SCENARIO_PRESETS = {
    "night": {
        "period": 4.0,
        "description": "Low nighttime traffic"
    },
    "light": {
        "period": 2.0,
        "description": "Light urban traffic"
    },
    "normal": {
        "period": 1.0,
        "description": "Normal urban traffic"
    },
    "rush_hour": {
        "period": 0.5,
        "description": "High traffic demand"
    },
    "heavy": {
        "period": 0.25,
        "description": "Very high traffic demand"
    }
}

SCENARIO_DURATION = 1800
SCENARIO_SEED = 42
FRINGE_FACTOR = 5

DATASET_SEEDS = {
    "train": [43, 44, 45, 46, 47],
    "val": [123],
    "test": [457],
}