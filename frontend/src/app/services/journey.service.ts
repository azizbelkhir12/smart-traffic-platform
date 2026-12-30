import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import {
  JourneyPlanRequest,
  LiveJourneyPlanRequest,
  JourneyPlanResponse,
  JourneyReevaluationRequest,
  JourneyDeleteResponse,
} from '../models/journey.model';

@Injectable({
  providedIn: 'root',
})
export class JourneyService {
  private readonly apiUrl = 'http://127.0.0.1:8000/api/journeys';

  constructor(private http: HttpClient) {}

  // Historical journey planning.

  planJourney(request: JourneyPlanRequest): Observable<JourneyPlanResponse> {
    return this.http.post<JourneyPlanResponse>(`${this.apiUrl}/plan`, request);
  }

  // Initial live journey planning.

  planLiveJourney(
    request: LiveJourneyPlanRequest,
  ): Observable<JourneyPlanResponse> {
    return this.http.post<JourneyPlanResponse>(
      `${this.apiUrl}/plan/live`,
      request,
    );
  }

  // Reevaluate existing routes.

  reevaluateLiveJourney(journeyId: string): Observable<JourneyPlanResponse> {
    const request: JourneyReevaluationRequest = {
      journey_id: journeyId,
    };

    return this.http.post<JourneyPlanResponse>(
      `${this.apiUrl}/reevaluate/live`,
      request,
    );
  }

  // Release stored journey.

  deleteJourney(journeyId: string): Observable<JourneyDeleteResponse> {
    return this.http.delete<JourneyDeleteResponse>(
      `${this.apiUrl}/${journeyId}`,
    );
  }
}
