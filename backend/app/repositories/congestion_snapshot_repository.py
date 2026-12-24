from sqlalchemy import text


class CongestionSnapshotRepository:

    def get_snapshot_observations(
        self,
        db,
        run_id,
        simulation_time: float,
    ):

        query = text("""
            SELECT
                rs.id AS road_segment_id,
                rs.edge_id,
                rs.network_id,
                rs.length_m,
                rs.reference_speed_kmh,

                t.vehicle_count,
                t.average_speed_kmh,
                t.occupancy,
                t.stopped_vehicles,
                t.congestion_index

            FROM traffic_observations AS t

            JOIN road_segments AS rs
                ON rs.id = t.road_segment_id

            JOIN processing_runs AS pr
                ON pr.id = t.run_id

            JOIN data_sources AS ds
                ON ds.id = pr.source_id

            WHERE pr.id = :run_id

                AND pr.status = 'completed'

                AND ds.data_origin = 'simulated'

                AND ds.acquisition_method = 'traci'

                AND t.simulation_time = :simulation_time

                AND t.observation_scope = 'full_edge'

                AND t.occupancy_method = 'sumo_lane_occupancy'

                AND t.validation_status <> 'rejected'

                AND t.congestion_index BETWEEN 0 AND 1

            ORDER BY rs.edge_id
        """)

        result = db.execute(
            query,
            {
                "run_id": run_id,
                "simulation_time": simulation_time,
            },
        )

        return [
            dict(row)
            for row in result.mappings()
        ]


congestion_snapshot_repository = (
    CongestionSnapshotRepository()
)