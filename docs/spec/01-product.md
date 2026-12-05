# Product scope and research question
Can action-conditioned predictive HVAC control reduce simulated electricity consumption relative to a fixed thermostat and PMV-aware reactive control while maintaining occupied thermal comfort and ventilation targets? Secondary experiments: compare PV prediction accuracy and detect injected sensor/PV faults.

## P0 deliverable
Single-floor, three-zone office with 3D orbitable cutaway, door-connected rooms, 8 occupants, 15-minute default time step; synthetic summer/winter weather, reproducible schedules, heat transfer, humidity ratio, CO2, PMV/PPD, heating/cooling and ventilation, PV generation, energy ledger. Five controllers: fixed thermostat, PMV reactive, predictive linear, predictive RF, predictive MLP. Physics-only predictive controller also required as scientific reference, not one of the five headline strategies. Fault lab: residual threshold and Isolation Forest. Export CSV and JSON. CLI runs everything independently of browser. UI selects rooms/occupants, adjusts parameters while paused, runs scenarios and compares results. No RL.

## P1 after P0
More weather files/PVGIS import, optional actual feedback classifier, improved fault types, drag-and-drop rectangular room editor with geometry validation, richer walking assets, multi-step planning and cost-aware optimization. P2: solar thermal/DHW, battery, multi-floor, reference simulator calibration. No CNN, LSTM, genetic algorithm or cloud service required. No freeform CAD editor for P0.

## Acceptance
A demo must show actual simulated state changing, not hardcoded charts. Run identical scenario seeds across controllers. Display actual and sensor-observed states separately in faults, show controller reasoning, compare energy and comfort together. UI may not silently change the research objective. No claims that ML wins until experiments establish it. An occupied room with infeasible comfort must report violations, not hide them.
