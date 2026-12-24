export type GpsCoordinate = [
  latitude: number,
  longitude: number
];

export interface JourneyPlanRequest {
  start_lat: number;
  start_lng: number;
  end_lat: number;
  end_lng: number;
  run_id: string;
  simulation_time: number;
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
  run_id: string;
  scenario: string;
  simulation_time: number;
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
}