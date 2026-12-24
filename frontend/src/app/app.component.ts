import { Component, OnDestroy } from '@angular/core';
import { TrafficNetwork } from './models/traffic.model';
import { JourneyPlannerService } from './services/journey-planner.service';

@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  standalone: false,
  styleUrl: './app.component.css',
})
export class AppComponent {
  trafficNetwork: TrafficNetwork | null = null;

  constructor(public journeyPlanner: JourneyPlannerService) {}

  ngOnDestroy(): void {
    this.journeyPlanner.reset();
  }
}
