---
version: 1
slug: "web-dashboard-html"
primary_target: "web/dashboard.html"
related_targets: ["web/capture.html","web/index.html"]
---

# RoadSense app surfaces

Scope: the dashboard (/dashboard, Operate), the capture page (/capture, Operate, phone before a ride) and the landing page (/, Persuade). One world across all three.
Audience and task: judges evaluating real fleet software; an operator must see where vehicles are, where hazards are, and who is at risk, in ten seconds. Keep every honesty label (simulated rides, bus type, alerts never sent, rule-based).

## Direction contract

THESIS: Road-safety telematics read the way a driver reads the road: overhead route signs for the numbers that matter, warning triangles for hazards. Refuses the category default of a near-black console with a neon accent and grey cards.

OWN-WORLD: Indian national-highway signage. Reflective sign green #00664F owns the shell (header strip and rail) with white Overpass lettering; ground is pale concrete #F3F4F1; state is carried by the road's own signs: warning triangles with a red #C8102E border on white for hazards (amber #F2A900 fill for candidate, red for confirmed), route-blue #0B5CAD for vehicles, a red-bordered panel for crash alerts. Numerals in Overpass Mono. Panels have a white inset keyline like a real sign plate.

STORY: The visitor sees live vehicles move on the map, a candidate triangle appear, turn confirmed after more trips, sees a driver's score hold at 0 points for braking before it, and sees a crash alert count down 10 s. They press Run simulated trips and watch it happen.

FIRST VIEWPORT: Dashboard: green top strip (name, Live monitoring, bus and source chips, connected, updated time); green left rail of navigation; a row of four overhead-sign KPI plates (vehicles, hazards, confirmed, alerts); the map at about 65% width with the legend; the live activity feed at right; recent trips table below. Primary action: Run simulated trips, top of the rail. Landing: a full-width gantry sign as the hero headline over the live dashboard screenshot.

FORM: Operate shell (left rail, top strip, map + feed + table) with route-sign plates as the signature move; candidate 1 of my ordered list (my top-ranked pick, chosen by the user over the assigned survey-sheet direction); seed:32c369ba922c074f.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
