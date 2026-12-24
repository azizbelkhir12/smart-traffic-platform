import { Injectable, OnDestroy } from '@angular/core';
import { Subscription } from 'rxjs';

import { Location } from '../models/location.model';

import { JourneyRoute, JourneyPlanResponse } from '../models/journey.model';

import { JOURNEY_CONFIG } from '../models/journey.config';
import { JourneyService } from './journey.service';

@Injectable({
  providedIn: 'root',
})
export class JourneyPlannerService implements OnDestroy {
  departure: Location | null = null;
  destination: Location | null = null;

  routes: JourneyRoute[] = [];

  result: JourneyPlanResponse | null = null;

  loading = false;
  error = '';

  private request?: Subscription;

  constructor(private journeyService: JourneyService) {}

  selectLocation(location: Location): void {
    if (!this.departure || this.destination) {
      this.reset();

      this.departure = location;

      return;
    }

    this.destination = location;

    this.loadRoutes();
  }

  loadRoutes(): void {
    if (!this.departure || !this.destination) {
      return;
    }

    this.cancelRequest();

    this.loading = true;
    this.error = '';
    this.routes = [];
    this.result = null;

    this.request = this.journeyService
      .planJourney({
        start_lat: this.departure.lat,
        start_lng: this.departure.lng,

        end_lat: this.destination.lat,
        end_lng: this.destination.lng,

        run_id: JOURNEY_CONFIG.runId,

        simulation_time: JOURNEY_CONFIG.simulationTime,
      })
      .subscribe({
        next: (response) => {
          this.result = response;
          this.routes = response.routes;
          this.loading = false;

          if (!response.routes.length) {
            this.error =
              response.recommendation_reason || 'No itinerary available.';
          }
        },

        error: (error) => {
          this.error =
            typeof error.error?.detail === 'string'
              ? error.error.detail
              : 'Unable to calculate routes.';

          this.loading = false;
        },
      });
  }

  reset(): void {
    this.cancelRequest();

    this.departure = null;
    this.destination = null;
    this.routes = [];
    this.result = null;
    this.error = '';
  }

  private cancelRequest(): void {
    this.request?.unsubscribe();
    this.request = undefined;
    this.loading = false;
  }

  ngOnDestroy(): void {
    this.cancelRequest();
  }
}
