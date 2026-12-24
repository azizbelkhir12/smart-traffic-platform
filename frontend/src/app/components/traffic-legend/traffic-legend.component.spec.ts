import { ComponentFixture, TestBed } from '@angular/core/testing';

import { TrafficLegendComponent } from './traffic-legend.component';

describe('TrafficLegendComponent', () => {
  let component: TrafficLegendComponent;
  let fixture: ComponentFixture<TrafficLegendComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      declarations: [TrafficLegendComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(TrafficLegendComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
