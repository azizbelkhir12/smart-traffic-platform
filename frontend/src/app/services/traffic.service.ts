import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';

import { Observable } from 'rxjs';

import {
  VisionRun,
  VisionSegment,
  VisionObservationsResponse,
  TrafficNetwork,
} from '../models/traffic.model';

@Injectable({
  providedIn: 'root',
})
export class TrafficService {
  private readonly apiUrl = 'http://127.0.0.1:8000/vision';

  constructor(private http: HttpClient) {}

  getRuns(offset = 0, limit = 20): Observable<VisionRun[]> {
    const params = new HttpParams().set('offset', offset).set('limit', limit);

    return this.http.get<VisionRun[]>(`${this.apiUrl}/runs`, { params });
  }

  getRun(runId: string): Observable<VisionRun> {
    return this.http.get<VisionRun>(`${this.apiUrl}/runs/${runId}`);
  }

  getObservations(
    runId: string,
    offset = 0,
    limit = 100,
    edgeId?: string,
  ): Observable<VisionObservationsResponse> {
    let params = new HttpParams().set('offset', offset).set('limit', limit);

    if (edgeId) {
      params = params.set('edge_id', edgeId);
    }

    return this.http.get<VisionObservationsResponse>(
      `${this.apiUrl}/runs/${runId}/observations`,
      { params },
    );
  }

  getSegments(runId: string): Observable<VisionSegment[]> {
    return this.http.get<VisionSegment[]>(
      `${this.apiUrl}/runs/${runId}/segments`,
    );
  }

  getNetwork(runId: string): Observable<TrafficNetwork> {
    return this.http.get<TrafficNetwork>(
      `${this.apiUrl}/runs/${runId}/network`,
    );
  }
}
