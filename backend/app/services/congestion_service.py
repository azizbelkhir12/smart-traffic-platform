def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def calculate_congestion(
    vehicle_count: int,
    average_speed: float,
    reference_speed: float,
    occupancy: float,
    stopped_vehicles: int
) -> float:

    if vehicle_count <= 0:
        return 0.0

    occupancy_score = clamp(occupancy / 100)

    speed_score = (
        clamp(1 - average_speed / reference_speed)
        if reference_speed > 0 else 0.0
    )

    stopped_score = clamp(
        stopped_vehicles / vehicle_count
    )

    congestion = (
        0.4 * occupancy_score
        + 0.4 * speed_score
        + 0.2 * stopped_score
    )

    return round(clamp(congestion), 4)


def get_congestion_level(index: float) -> str:

    if index < 0.25:
        return "free"

    if index < 0.50:
        return "moderate"

    if index < 0.75:
        return "heavy"

    return "severe"