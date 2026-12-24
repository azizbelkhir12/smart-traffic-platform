import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import {
  JourneyPlanRequest,
  JourneyPlanResponse,
} from '../models/journey.model';

@Injectable({
  providedIn: 'root',
})
export class JourneyService {
  private readonly apiUrl = 'http://127.0.0.1:8000/api/journeys';

  constructor(private http: HttpClient) {}

  planJourney(request: JourneyPlanRequest): Observable<JourneyPlanResponse> {
    return this.http.post<JourneyPlanResponse>(`${this.apiUrl}/plan`, request);
  }
}
