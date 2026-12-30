export type GpsCoordinate = [
  latitude: number,
  longitude: number
];

export interface LiveJourneyPlanRequest {
  start_lat: number;
  start_lng: number;
  end_lat: number;
  end_lng: number;
}

export interface JourneyPlanRequest extends LiveJourneyPlanRequest {
  run_id: string;
  simulation_time: number;
}

export interface JourneyReevaluationRequest {
  journey_id: string;
}

export interface JourneyDeleteResponse {
  journey_id: string;
  status: string;
}

export interface RouteTraffic {
  congestion_score: number | null;
  congestion_level: string | null;
  coverage_percentage: number;
  eligible_for_recommendation: boolean;
}

export interface JourneyRoute {
  id: number;
  rank: number | null;
  recommended: boolean;
  distance: number;
  duration: number | null;
  coordinates: GpsCoordinate[];
  traffic: RouteTraffic;
}

export interface SnappedLocation {
  snapped_latitude: number;
  snapped_longitude: number;
  distance_m: number;
}

export interface JourneyPlanResponse {
  routing_engine: string;

  journey_id: string | null;

  run_id: string;
  scenario: string;
  simulation_time: number;

  snapshot_source: string;

  data_origin: string;
  acquisition_method: string;
  ranking_criterion: string;

  recommendation_status: string;
  recommendation_reason: string;

  route_count: number;

  recommended_route_id: number | null;
  preferred_route_id: number | null;
  equally_congested_route_ids: number[];

  selected_departure: SnappedLocation | null;
  selected_destination: SnappedLocation | null;

  routes: JourneyRoute[];

  previous_simulation_time: number | null;

  previous_recommended_route_id: number | null;

  recommendation_changed: boolean;

  reevaluation_method: string | null;

  pathfinding_executed: boolean | null;

  reevaluation_time_ms: number | null;
}