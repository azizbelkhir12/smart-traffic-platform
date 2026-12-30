import { Injectable, OnDestroy } from '@angular/core';

import { Subscription, timer, exhaustMap, catchError, EMPTY } from 'rxjs';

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
  refreshing = false;

  error = '';
  liveError = '';

  lastUpdated: Date | null = null;

  private request?: Subscription;
  private polling?: Subscription;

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
    this.stopPolling();
    this.releaseJourney();

    this.loading = true;

    this.error = '';
    this.liveError = '';

    this.routes = [];
    this.result = null;
    this.lastUpdated = null;

    this.request = this.journeyService
      .planLiveJourney({

        start_lat: this.departure.lat,
        start_lng: this.departure.lng,

        end_lat: this.destination.lat,
        end_lng: this.destination.lng,

      })
      .subscribe({

        next: (response) => {

          this.applyResponse(response);

          this.loading = false;

          if (!response.routes.length) {

            this.error =
              response.recommendation_reason ||
              'No itinerary available.';

            return;
          }

          if (!response.journey_id) {

            this.liveError =
              'Live journey identifier unavailable.';

            return;
          }

          this.startPolling(response.journey_id);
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

  private applyResponse(
    response: JourneyPlanResponse
  ): void {

    this.result = response;

    this.routes = response.routes;

    this.lastUpdated = new Date();

    this.liveError = '';
  }

  private startPolling(journeyId: string): void {

    this.stopPolling();

    this.polling = timer(
      JOURNEY_CONFIG.refreshIntervalMs,
      JOURNEY_CONFIG.refreshIntervalMs
    )
      .pipe(

        exhaustMap(() => {

          this.refreshing = true;

          return this.journeyService
            .reevaluateLiveJourney(journeyId)
            .pipe(

              catchError((error) => {

                this.refreshing = false;

                this.liveError =
                  typeof error.error?.detail === 'string'
                    ? error.error.detail
                    : 'Unable to refresh live traffic.';

                if (
                  error.status === 404 ||
                  error.status === 409
                ) {
                  this.stopPolling();
                }

                return EMPTY;
              })
            );
        })
      )
      .subscribe({

        next: (response) => {

          this.applyResponse(response);

          this.refreshing = false;
        },
      });
  }

  private stopPolling(): void {

    this.polling?.unsubscribe();

    this.polling = undefined;

    this.refreshing = false;
  }

  private releaseJourney(): void {

    const journeyId = this.result?.journey_id;

    if (!journeyId) {
      return;
    }

    this.journeyService
      .deleteJourney(journeyId)
      .subscribe({
        error: (error) => {
          console.warn(
            'Unable to release journey:',
            error
          );
        },
      });
  }

  private cancelRequest(): void {

    this.request?.unsubscribe();

    this.request = undefined;

    this.loading = false;
  }

  reset(): void {

    this.cancelRequest();

    this.stopPolling();

    this.releaseJourney();

    this.departure = null;
    this.destination = null;

    this.routes = [];
    this.result = null;

    this.error = '';
    this.liveError = '';

    this.lastUpdated = null;
  }

  ngOnDestroy(): void {

    this.reset();
  }
}
