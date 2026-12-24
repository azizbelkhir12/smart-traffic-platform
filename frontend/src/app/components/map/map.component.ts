import {
  Component,
  AfterViewInit,
  OnDestroy,
  ElementRef,
  ViewChild,
  EventEmitter,
  Input,
  Output,
  OnChanges,
  SimpleChanges,
} from '@angular/core';
import * as L from 'leaflet';
import { Location } from '../../models/location.model';
import { JourneyRoute } from '../../models/journey.model';
import {
  TrafficNetwork,
  TrafficFeatureProperties,
  CONGESTION_COLORS,
} from '../../models/traffic.model';

@Component({
  selector: 'app-map',
  standalone: false,
  templateUrl: './map.component.html',
  styleUrl: './map.component.css',
})
export class MapComponent implements AfterViewInit, OnDestroy, OnChanges {
  @ViewChild('mapContainer')
  mapContainer!: ElementRef<HTMLDivElement>;

  @Input() departure: Location | null = null;
  @Input() destination: Location | null = null;

  @Input() routes: JourneyRoute[] = [];

  @Input() trafficNetwork: TrafficNetwork | null = null;

  @Output() locationSelected = new EventEmitter<Location>();

  @Output() roadSelected = new EventEmitter<TrafficFeatureProperties>();

  private map?: L.Map;

  private trafficLayer?: L.GeoJSON;

  private routeLayer?: L.LayerGroup;

  private departureMarker?: L.CircleMarker;

  private destinationMarker?: L.CircleMarker;

  ngAfterViewInit(): void {
    this.map = L.map(this.mapContainer.nativeElement, {
      center: [36.8065, 10.1815],
      zoom: 14,
      zoomControl: true,
    });

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(this.map);

    this.map.on('click', (event: L.LeafletMouseEvent) => {
      this.locationSelected.emit({
        lat: event.latlng.lat,
        lng: event.latlng.lng,
      });
    });

    this.updateMarkers();

    this.drawTrafficNetwork();

    this.drawRoutes();
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (!this.map) return;

    if (changes['departure'] || changes['destination']) {
      this.updateMarkers();
    }

    if (
      changes['trafficNetwork'] ||
      changes['destination'] ||
      changes['routes']
    ) {
      this.drawTrafficNetwork();
    }

    if (changes['routes']) {
      this.drawRoutes();
    }
  }

  private drawRoutes(): void {
    if (!this.map) return;

    this.routeLayer?.remove();

    this.routeLayer = L.layerGroup().addTo(this.map);

    const bounds = L.latLngBounds([]);

    const orderedRoutes = [
      ...this.routes.filter((route) => !route.recommended),
      ...this.routes.filter((route) => route.recommended),
    ];

    orderedRoutes.forEach((route) => {
      const recommended = route.recommended;

      const color = recommended ? '#16a34a' : '#475569';

      const weight = recommended ? 8 : 6;

      // White outline for better visibility
      L.polyline(route.coordinates, {
        color: '#ffffff',
        weight: weight + 4,
        opacity: 1,
        interactive: false,
        lineCap: 'round',
        lineJoin: 'round',
      }).addTo(this.routeLayer!);

      // Main route
      const line = L.polyline(route.coordinates, {
        color: color,

        weight: weight,

        opacity: 1,

        lineCap: 'round',

        lineJoin: 'round',

        bubblingMouseEvents: false,
      }).addTo(this.routeLayer!);

      line.bindPopup(this.createRoutePopup(route));

      bounds.extend(line.getBounds());
    });

    if (this.departure) {
      bounds.extend([this.departure.lat, this.departure.lng]);
    }

    if (this.destination) {
      bounds.extend([this.destination.lat, this.destination.lng]);
    }

    if (this.routes.length && bounds.isValid()) {
      this.map.fitBounds(bounds, {
        paddingTopLeft: [410, 50],

        paddingBottomRight: [390, 50],

        maxZoom: 15,
      });
    }

    this.departureMarker?.bringToFront();

    this.destinationMarker?.bringToFront();
  }

  private createRoutePopup(route: JourneyRoute): HTMLElement {
    const container = document.createElement('div');

    const title = document.createElement('strong');

    title.textContent = route.recommended
      ? 'Recommended itinerary'
      : `Alternative — Rank ${route.rank ?? 'N/A'}`;

    container.appendChild(title);

    const congestion = route.traffic.congestion_score;

    const details = [
      `Distance: ${route.distance.toFixed(2)} km`,

      route.duration !== null
        ? `Estimated duration: ${route.duration.toFixed(2)} min`
        : 'Estimated duration: unavailable',

      congestion !== null
        ? `Congestion: ${(congestion * 100).toFixed(2)}%`
        : 'Congestion: unavailable',

      `Traffic coverage: ${route.traffic.coverage_percentage.toFixed(1)}%`,
    ];

    details.forEach((detail) => {
      const element = document.createElement('div');

      element.textContent = detail;

      container.appendChild(element);
    });

    return container;
  }

  private updateMarkers(): void {
    if (!this.map) return;

    this.departureMarker?.remove();

    this.destinationMarker?.remove();

    this.departureMarker = undefined;

    this.destinationMarker = undefined;

    if (this.departure) {
      this.departureMarker = L.circleMarker(
        [this.departure.lat, this.departure.lng],

        {
          radius: 9,
          color: '#ffffff',
          weight: 2,
          fillColor: '#22c55e',
          fillOpacity: 1,
          bubblingMouseEvents: false,
        },
      ).addTo(this.map);

      this.departureMarker.bindPopup('Departure');
    }

    if (this.destination) {
      this.destinationMarker = L.circleMarker(
        [this.destination.lat, this.destination.lng],

        {
          radius: 9,
          color: '#ffffff',
          weight: 2,
          fillColor: '#ef4444',
          fillOpacity: 1,
          bubblingMouseEvents: false,
        },
      ).addTo(this.map);

      this.destinationMarker.bindPopup('Destination');
    }
  }

  private drawTrafficNetwork(): void {
    if (!this.map) return;

    this.trafficLayer?.remove();

    this.trafficLayer = undefined;

    // Do not display unrelated traffic roads
    // while planning a journey.

    if (this.destination || this.routes.length > 0) {
      return;
    }

    if (!this.trafficNetwork?.features.length) {
      return;
    }

    this.trafficLayer = L.geoJSON(this.trafficNetwork, {
      style: (feature) => {
        const properties = feature?.properties as TrafficFeatureProperties;

        return {
          color:
            CONGESTION_COLORS[properties.congestion_level] ??
            CONGESTION_COLORS.unavailable,

          weight: 6,

          opacity: 0.85,

          dashArray: '8 5',

          bubblingMouseEvents: false,
        };
      },

      onEachFeature: (feature, layer) => {
        const properties = feature.properties as TrafficFeatureProperties;

        const tooltip = document.createElement('span');

        tooltip.textContent =
          `${properties.name ?? properties.edge_id} — ` +
          `${properties.congestion_level}`;

        layer.bindTooltip(tooltip, {
          sticky: true,
        });

        layer.on('click', () => {
          this.roadSelected.emit(properties);
        });
      },
    }).addTo(this.map);

    const bounds = this.trafficLayer.getBounds();

    if (bounds.isValid() && !this.departure) {
      this.map.fitBounds(bounds, {
        paddingTopLeft: [380, 50],

        paddingBottomRight: [50, 50],

        maxZoom: 17,
      });
    }
  }

  ngOnDestroy(): void {
    this.map?.remove();
  }
}
