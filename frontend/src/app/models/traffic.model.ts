export type CongestionLevel =
  | 'free'
  | 'moderate'
  | 'heavy'
  | 'severe'
  | 'unavailable';

export interface VisionRun {
  run_id: string;
  source_recording_id: string | null;
  scenario: string | null;
  camera_id: string | null;
  status: string;
  data_origin: string;
  acquisition_method: string;
  started_at: string;
  finished_at: string | null;
  error: string | null;
}

export interface VisionObservation {
  id: number;
  road_segment_id: number;
  edge_id: string;
  video_timestamp_seconds: number;
  vehicle_count: number;
  average_speed_kmh: number | null;
  speed_measurement_count: number | null;
  occupancy: number | null;
  stopped_vehicles: number | null;
  congestion_index: number | null;
  congestion_level: CongestionLevel;
  observation_scope: string;
  occupancy_method: string;
  validation_status: string;
  recorded_at: string;
}

export interface VisionObservationsResponse {
  run_id: string;
  data_origin: string;
  acquisition_method: string;
  offset: number;
  limit: number;
  total: number;
  observations: VisionObservation[];
}

export interface VisionSegment {
  road_segment_id: number;
  edge_id: string;
  name: string | null;
  reference_speed_kmh: number;

  total_observations: number;
  valid_observations: number;
  unavailable_observations: number;

  average_vehicle_count: number;
  average_speed_kmh: number | null;
  average_occupancy: number | null;
  average_congestion: number | null;

  congestion_level: CongestionLevel;
  observation_scope: string;
  occupancy_method: string;
}

export interface TrafficFeatureProperties extends VisionSegment {
  data_origin: string;
  acquisition_method: string;
  camera_id: string | null;
  geometry_scope: string;
}

export interface TrafficFeature {
  type: 'Feature';
  id: number;

  geometry: {
    type: 'LineString';
    coordinates: [number, number][];
  };

  properties: TrafficFeatureProperties;
}

export interface TrafficNetwork {
  type: 'FeatureCollection';
  features: TrafficFeature[];

  metadata: {
    run_id: string;
    scenario: string | null;
    camera_id: string | null;
    data_origin: string;
    acquisition_method: string;
    segment_count: number;
    geometry_scope: string;
    observation_scope: string;
  };
}

export const CONGESTION_COLORS: Record<CongestionLevel, string> = {
  free: '#16a34a',
  moderate: '#eab308',
  heavy: '#ea580c',
  severe: '#dc2626',
  unavailable: '#94a3b8',
};
