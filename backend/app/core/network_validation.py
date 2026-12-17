import hashlib
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from app.core.camera_config import NETWORK_PATH, SIMULATION_DIR

@lru_cache(maxsize=16)
def _digest(path, size, mtime):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def fingerprint(path):
    path = Path(path).resolve(strict=True)
    stat = path.stat()
    return _digest(path, stat.st_size, stat.st_mtime_ns)

def validate_network(scenario):
    if not scenario or Path(scenario).name != scenario or scenario in (".", ".."):
        raise ValueError("Invalid scenario name")
    config = SIMULATION_DIR / "scenarios" / scenario / "osm.sumocfg"
    root = ET.parse(config).getroot()
    entry = root.find("./input/net-file")
    if entry is None or not entry.get("value"):
        raise ValueError("Missing network reference")
    network = (config.parent / entry.get("value")).resolve(strict=True)
    digest = fingerprint(network)
    if digest != fingerprint(NETWORK_PATH):
        raise ValueError("Scenario does not use the reference network")
    return config, digest
