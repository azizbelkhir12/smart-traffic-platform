import { TestBed } from '@angular/core/testing';

import { JourneyPlannerService } from './journey-planner.service';

describe('JourneyPlannerService', () => {
  let service: JourneyPlannerService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    service = TestBed.inject(JourneyPlannerService);
  });

  it('should be created', () => {
    expect(service).toBeTruthy();
  });
});
