import { Component, Input } from '@angular/core';
import { JourneyRoute } from '../../models/journey.model';
import { CONGESTION_COLORS } from '../../models/traffic.model';

@Component({
  selector: 'app-route-card',
  standalone: false,
  templateUrl: './route-card.component.html',
  styleUrl: './route-card.component.css',
})
export class RouteCardComponent {
  @Input({ required: true })
  route!: JourneyRoute;

  get congestionPercentage(): number | null {
    const score = this.route.traffic.congestion_score;

    return score === null ? null : score * 100;
  }

  get congestionColor(): string {
    const level = this.route.traffic.congestion_level;

    switch (level) {
      case 'free':
        return CONGESTION_COLORS.free;

      case 'moderate':
        return CONGESTION_COLORS.moderate;

      case 'heavy':
        return CONGESTION_COLORS.heavy;

      case 'severe':
        return CONGESTION_COLORS.severe;

      default:
        return CONGESTION_COLORS.unavailable;
    }
  }
}
