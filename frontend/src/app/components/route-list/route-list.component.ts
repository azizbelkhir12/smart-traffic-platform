import { Component, Input } from '@angular/core';
import { JourneyRoute } from '../../models/journey.model';

@Component({
  selector: 'app-route-list',
  standalone: false,
  templateUrl: './route-list.component.html',
  styleUrl: './route-list.component.css'
})
export class RouteListComponent {
  @Input() routes: JourneyRoute[] = [];
}
