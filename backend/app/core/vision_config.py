
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]

PROJECT_DIR = BACKEND_DIR.parent


# Model configuration

MODEL_PATH = PROJECT_DIR / "AI" / "traffic_yolo11n.pt"

VISION_RESULTS_DIR = (
    BACKEND_DIR / "simulation" / "vision_results"
)


# ByteTrack configuration

TRACKER_CONFIG = str(
    BACKEND_DIR
    / "app"
    / "config"
    / "trackers"
    / "bytetrack_traffic_v2.yaml"
)

CONFIDENCE_THRESHOLD = 0.25


IMAGE_SIZE = 640

IOU_THRESHOLD = 0.7

VEHICLE_CLASS_ID = 0


# GPU configuration

DEFAULT_DEVICE = 0

GPU_PRECISION = 16

CPU_PRECISION = 32


# Traffic metrics configuration

SPEED_WINDOW_SECONDS = 1.0

MIN_SPEED_HISTORY_SECONDS = 0.5

MAX_TRACK_GAP_SECONDS = 0.5

STOPPED_SPEED_THRESHOLD_KMH = 3.6

MAX_VALID_SPEED_KMH = 150.0

BOUNDARY_MARGIN_PIXELS = 3


# Vision congestion configuration

VISION_REFERENCE_SPEED_KMH = 50.0

MIN_CONGESTION_SPEED_COVERAGE = 0.70


# Scientific evaluation configuration

EVALUATION_IOU_THRESHOLD = 0.50

EVALUATION_MIN_BBOX_SIDE = 5

EVALUATION_MIN_BBOX_AREA = 100


