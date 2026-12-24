import {
  Component,
  OnInit,
  OnDestroy,
  Output,
  EventEmitter,
} from '@angular/core';

import { Subscription } from 'rxjs';

import {
  VisionRun,
  VisionSegment,
  TrafficNetwork,
} from '../../models/traffic.model';

import { TrafficService } from '../../services/traffic.service';

@Component({
  selector: 'app-traffic-panel',
  standalone: false,
  templateUrl: './traffic-panel.component.html',
  styleUrl: './traffic-panel.component.css',
})
export class TrafficPanelComponent implements OnInit, OnDestroy {
  runs: VisionRun[] = [];
  selectedRun: VisionRun | null = null;
  segments: VisionSegment[] = [];

  loading = false;
  error = '';

  private runsRequest?: Subscription;
  private networkRequest?: Subscription;

  @Output() networkChanged = new EventEmitter<TrafficNetwork | null>();

  constructor(private trafficService: TrafficService) {}

  ngOnInit(): void {
    this.loadRuns();
  }

  loadRuns(): void {
    const previousRunId = this.selectedRun?.run_id;

    this.runsRequest?.unsubscribe();
    this.networkRequest?.unsubscribe();

    this.loading = true;
    this.error = '';
    this.runs = [];
    this.selectedRun = null;
    this.segments = [];

    this.networkChanged.emit(null);

    this.runsRequest = this.trafficService.getRuns(0, 100).subscribe({
      next: (runs) => {
        this.runs = runs.filter((run) => run.status === 'completed');

        const run =
          this.runs.find((item) => item.run_id === previousRunId) ??
          this.runs[0];

        if (run) {
          this.selectRun(run.run_id);
        } else {
          this.loading = false;
        }
      },

      error: () => {
        this.error = 'Unable to load processing runs.';
        this.loading = false;
      },
    });
  }

  selectRun(runId: string): void {
    const run = this.runs.find((item) => item.run_id === runId);

    if (!run) return;

    this.networkRequest?.unsubscribe();

    this.selectedRun = run;
    this.segments = [];
    this.loading = true;
    this.error = '';

    this.networkChanged.emit(null);

    this.networkRequest = this.trafficService.getNetwork(runId).subscribe({
      next: (network) => {
        this.segments = network.features.map((feature) => feature.properties);

        this.loading = false;

        this.networkChanged.emit(network);
      },

      error: () => {
        this.error = 'Unable to load traffic network.';
        this.loading = false;
      },
    });
  }

  onRunChange(event: Event): void {
    const select = event.target as HTMLSelectElement;

    if (select.value) {
      this.selectRun(select.value);
    }
  }

  getRunLabel(run: VisionRun): string {
    return [
      run.scenario ?? 'Unknown scenario',
      run.camera_id ?? 'Unknown camera',
      run.run_id.slice(0, 8),
    ].join(' | ');
  }

  get totalObservations(): number {
    return this.segments.reduce(
      (total, segment) => total + segment.total_observations,
      0,
    );
  }

  get validObservations(): number {
    return this.segments.reduce(
      (total, segment) => total + segment.valid_observations,
      0,
    );
  }

  get unavailableObservations(): number {
    return this.segments.reduce(
      (total, segment) => total + segment.unavailable_observations,
      0,
    );
  }

  ngOnDestroy(): void {
    this.runsRequest?.unsubscribe();
    this.networkRequest?.unsubscribe();
  }
}
