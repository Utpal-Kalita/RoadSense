---
name: RoadSense
description: Live road-safety telematics that reads like Indian national-highway signage.
colors:
  sign: "#00664f"
  sign-deep: "#004d3b"
  sign-soft: "#cfe6dd"
  route: "#0b5cad"
  route-soft: "#e3eef9"
  warn: "#c8102e"
  warn-soft: "#fbe7ea"
  caution: "#f2a900"
  caution-ink: "#6b4a00"
  caution-soft: "#fdf3d6"
  ok: "#146a37"
  ok-soft: "#e2f3e8"
  ground: "#f3f4f1"
  plate: "#ffffff"
  rule: "#d9ddd6"
  rule-strong: "#b9bfb5"
  tag-mute: "#e9ebe7"
  ink: "#18201c"
  ink-2: "#3c4741"
  mute: "#5f6b64"
  asphalt: "#3b403c"
  lane-paint: "#f2f2ea"
typography:
  display:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "clamp(40px, 6.2vw, 84px)"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "clamp(32px, 4vw, 52px)"
    fontWeight: 800
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "24px"
    fontWeight: 800
    lineHeight: 1.2
    letterSpacing: "-0.015em"
  card-title:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 800
    lineHeight: 1.3
  body:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  body-long:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    lineHeight: 1
  numeral-sign:
    fontFamily: "Overpass Mono, ui-monospace, monospace"
    fontSize: "40px"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
  numeral:
    fontFamily: "Overpass Mono, ui-monospace, monospace"
    fontSize: "16px"
    fontWeight: 700
    lineHeight: 1.3
    fontFeature: "tnum"
rounded:
  tag: "4px"
  control: "6px"
  plate: "10px"
  keyline: "7px"
  gantry: "14px"
spacing:
  xs: "6px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  panel-gap: "18px"
  xl: "24px"
  section: "120px"
components:
  button:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-go:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.plate}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-go-hover:
    backgroundColor: "{colors.sign-deep}"
  button-safe:
    backgroundColor: "{colors.ok}"
    textColor: "{colors.plate}"
    rounded: "{rounded.control}"
  tag-route:
    backgroundColor: "{colors.route-soft}"
    textColor: "{colors.route}"
    rounded: "{rounded.tag}"
    padding: "0 8px"
    height: "22px"
  tag-caution:
    backgroundColor: "{colors.caution-soft}"
    textColor: "{colors.caution-ink}"
    rounded: "{rounded.tag}"
    padding: "0 8px"
    height: "22px"
  tag-warn:
    backgroundColor: "{colors.warn-soft}"
    textColor: "{colors.warn}"
    rounded: "{rounded.tag}"
    padding: "0 8px"
    height: "22px"
  tag-ok:
    backgroundColor: "{colors.ok-soft}"
    textColor: "{colors.ok}"
    rounded: "{rounded.tag}"
    padding: "0 8px"
    height: "22px"
  tag-mute:
    backgroundColor: "{colors.tag-mute}"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.tag}"
    padding: "0 8px"
    height: "22px"
  sign-plate:
    backgroundColor: "{colors.sign}"
    textColor: "{colors.plate}"
    rounded: "{rounded.plate}"
    padding: "16px 20px 18px"
  card:
    backgroundColor: "{colors.plate}"
    rounded: "{rounded.plate}"
    padding: "16px"
  nav-item:
    textColor: "{colors.sign-soft}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "40px"
  nav-item-active:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.sign-deep}"
  input:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "48px"
---

# Design System: RoadSense

## Overview

**Creative North Star: "The National Highway Gantry"**

RoadSense reads the way a driver reads the road. The numbers that matter sit on overhead guide-sign plates in reflective NH green with white lettering and a white inset keyline; hazards are warning triangles with a red border; vehicles are route-marker blue; a crash is a white plate inside a heavy red border. The world is Indian national-highway signage, chosen by the user over a survey-sheet direction, and it is shared by all three surfaces: the dashboard and phone capture page (Operate) and the landing page (Persuade).

The ground is pale concrete, work areas are white plates with a hairline rule, and green owns the shell: the top strip, the navigation rail and the sign plates. Density is operator density on the dashboard (15px body, 12px labels, tables and feeds) and roomier on the landing (17px body, 120px section rhythm). Every coloured state carries a word. The category default this world rejects is the near-black console with a neon accent and grey cards.

**Key Characteristics:**
- Green sign plates with a white inset keyline for headline numbers and hero statements.
- State carried by road furniture: triangles for hazards, blue for vehicles, a red-bordered plate for crash.
- Overpass for lettering, Overpass Mono with tabular figures for every numeral.
- Pale concrete ground, white work plates, one soft ambient shadow.
- Colour never carries state alone: tags pair a dot with a word.

## Colors

A signage palette: one reflective green for the shell, the road's own blue, red and amber for state, on a pale concrete ground.

### Primary
- **NH Sign Green** (#00664f): the shell. Top strip, KPI and hero sign plates, primary "go" buttons, active toggles, vehicle labels on the map, text selection.
- **Gantry Deep Green** (#004d3b): the navigation rail, hover on primary buttons, ink on white-on-green active nav items.
- **Plate Tint** (#cfe6dd): secondary lettering on green (crumbs, sub-labels, inactive nav, plate captions). Never used on white.

### Secondary
- **Route-Marker Blue** (#0b5cad): vehicles (map markers, the vehicle tag), links, and the focus ring. Paired with **Route Wash** (#e3eef9) for tags and the new-row flash in the feed.

### Tertiary (road furniture state)
- **Warning Red** (#c8102e): the triangle border, confirmed hazards, the crash plate border, negative deductions, critical counts. Wash: **Warning Wash** (#fbe7ea).
- **Caution Amber** (#f2a900): the fill of a candidate-hazard triangle and the warning chip on green. Text on amber washes uses **Amber Ink** (#6b4a00) over **Amber Wash** (#fdf3d6).
- **Safe Green** (#146a37): connected, working, "braked for hazard, 0 points", alert cancelled. Wash: **Safe Wash** (#e2f3e8). Distinct from Sign Green: Safe Green is state, Sign Green is structure.

### Neutral
- **Pale Concrete** (#f3f4f1): page ground on every surface.
- **White Plate** (#ffffff): cards, inputs, drawers, legends, the crash plate face.
- **Kerb Rule** (#d9ddd6): hairline borders and row dividers. **Kerb Rule Strong** (#b9bfb5) for control borders and scrollbars.
- **Muted Tag** (#e9ebe7): background for neutral tags.
- **Road Ink** (#18201c): primary text. **Road Ink 2** (#3c4741): secondary text and table cells. **Verge Grey** (#5f6b64): captions, timestamps, table headers.
- **Asphalt** (#3b403c) and **Lane Paint** (#f2f2ea): illustrated road surfaces only (the landing's road lab and pipeline highway).

### Named Rules
**The Green Shell Rule.** Sign Green owns structure (strip, rail, sign plates, primary action) and never becomes the page ground. Work happens on white plates over concrete.

**The Road Furniture Rule.** State takes the road's own sign: a red-bordered triangle for hazards (amber fill = candidate, white fill = confirmed), blue for vehicles, a white plate inside a red border for a crash. Do not invent new state shapes or hues.

**The Word With Every Colour Rule.** Every coloured state is a tag, chip or label with text. A dot or fill alone never carries meaning.

## Typography

**Display Font:** Overpass (self-hosted variable 100–900, with system-ui fallback)
**Body Font:** Overpass
**Label/Mono Font:** Overpass Mono (self-hosted 300–700, with ui-monospace fallback)

**Character:** Overpass descends from the Highway Gothic lettering of road signs, so headings read as sign legends: heavy (800), tight, set in sentence case. Overpass Mono carries every number so figures line up like distance boards.

### Hierarchy
- **Display** (800, clamp(40px, 6.2vw, 84px), 1.02, -0.03em): the landing gantry headline only, max 15ch.
- **Headline** (800, clamp(32px, 4vw, 52px), 1.15, -0.02em): landing section heads; balanced wrap.
- **Title** (800, 24px, -0.015em): dashboard view heads. Landing sub-heads use 21px/1.3.
- **Card Title** (800, 15px): card header labels on the dashboard and capture page.
- **Body** (400, 15px/1.5): the app surfaces; capture page lifts to 16px for touch.
- **Body Long** (400, 17px/1.6): the landing; lead paragraphs 20px in Road Ink 2, max 60ch.
- **Label** (700, 12px, line-height 1): tags, chips, table headers, rail section heads. Sentence case, no tracking.
- **Numeral Sign** (Mono 700, 40px/1.05, -0.02em): KPI plate values; 32px on mobile. Large single readouts scale from here (crash countdown 42–46px, capture speed 88px at -0.04em).
- **Numeral** (Mono 700, tabular): every inline number, time, ID and coordinate (`.num`).

### Named Rules
**The Distance Board Rule.** Every numeral, time, ID and Kafka topic name is Overpass Mono with tabular figures. Words stay in Overpass.

**The Emergency Capitals Rule.** Uppercase is reserved for the crash plate legend (900 weight, 34px) and the capture page's single big action buttons (0.06em tracking). Everything else is sentence case.

## Layout

The dashboard is an Operate shell: a 60px green top strip spanning the full width, a 232px Gantry Deep Green rail on the left, and a scrolling main area padded 22px 24px. Main stacks a row of four sign plates (repeat(4, 1fr), 14px gap), then a map-and-feed grid (minmax(0, 1.9fr) / minmax(300px, 1fr), 18px gap), then tables. Cards sit 18px apart.

The landing uses a centred column of min(1200px, 100% − 48px) with 120px section spacing (88px under 960px) and 48–72px between a section's lead and its figure. The capture page is a single 480px column with 16px gutters, 12px between cards, and the primary action pinned to the bottom with safe-area padding.

Breakpoints: 1100px (dashboard grids collapse to one column, KPI row to 2×2), 960px (landing grids to one column), 760px (dashboard rail becomes a horizontal scroller under a wrapping strip), 560px (landing buttons go full width).

## Elevation & Depth

Mostly flat: depth comes from colour blocks (green shell over concrete over white plates) and hairline rules. One soft ambient shadow lifts cards, plates and floating map furniture. Borders that carry meaning are drawn as inset box-shadows (the red crash border, the green "cancelled" border), not as outer shadows.

### Shadow Vocabulary
- **Ambient Plate** (`box-shadow: 0 1px 2px rgb(24 32 28 / .06), 0 8px 24px -12px rgb(24 32 28 / .18)`): cards, KPI plates, map legend, vehicle labels.
- **Gantry Lift** (`box-shadow: 0 30px 60px -30px rgb(0 77 59 / .55)`): the landing hero gantry only.
- **Screenshot Lift** (`box-shadow: 0 40px 80px -40px rgb(24 32 28 / .45)`): the landing product screenshot.
- **Warning Border** (`box-shadow: inset 0 0 0 6px #c8102e`): alert KPI plate; 8px on the dashboard crash hero, 10px on the landing crash plate, 11px on score roundels.
- **Drawer Edge** (`box-shadow: -12px 0 30px -18px rgb(24 32 28 / .35)`): the map detail drawer.

### Named Rules
**The Inset Border Rule.** A warning or safe border is an inset ring on a white plate, never an outer glow or a coloured fill.

## Shapes

Sign geometry. Plates have gently rounded corners (10px) with a 2px white keyline inset 4–5px at 7px radius, like the retroreflective border on a real guide sign; the landing gantry scales it up (14px plate, 3px keyline inset 8px, 9px radius) and stands on two grey posts. Controls are 6px, tags and chips 4px. Hazards are triangles with rounded joins, score rules are circular roundels with a thick red ring, crash markers are octagons. Lane-paint dashes, dashed timeline dividers and dashed "off" toggles are part of the road vocabulary.

## Components

### Buttons
Plain, sturdy road-furniture controls.
- **Shape:** 6px corners, 40px min height (52px large on the landing, 68px on the capture page).
- **Default:** White plate, 1.5px Kerb Rule Strong border, Road Ink 700 14px text.
- **Go (primary):** Sign Green fill and border, white text; hover deepens to Gantry Deep Green.
- **Safe:** Safe Green fill for "I'm OK / mark safe" actions.
- **Hover / Focus / Active:** border darkens to Road Ink 2; 3px Route Blue focus outline offset 2px; 1px press-down on active; disabled at 45% opacity.
- **On green:** in the strip and rail the primary button inverts to a white plate with Gantry Deep Green text.

### Tags (status)
- **Style:** 22px tall, 4px corners, 700 12px, wash background with the full-strength hue as text, and a 7px dot in currentColor before the word.
- **Variants:** route (vehicle / live), caution (candidate), warn (confirmed / alert), ok (working / safe), mute (no reports).

### Chips (on the green strip)
- **Style:** 28px (30px on capture), 4px corners, translucent white (12–14%) on green, white text with an 8px status dot.
- **State:** connected dot #7ee2a8; warn chip goes solid Caution Amber with dark ink; bad chip goes solid Warning Red.

### Cards / Containers
- **Corner Style:** 10px.
- **Background:** White Plate on Pale Concrete.
- **Shadow Strategy:** Ambient Plate.
- **Border:** 1px Kerb Rule; header row 48px min with a bottom rule.
- **Internal Padding:** 16px.

### Inputs / Fields
- **Style:** 48px tall, 6px corners, 1.5px Kerb Rule Strong border, white, Overpass Mono 16px value; label above in 700 13.5px Road Ink 2.
- **Focus:** border turns Route Blue with a 3px Route Wash ring.

### Navigation
- **Rail (dashboard):** 40px items, 600 14.5px Plate Tint text with 18px stroked icons; hover lifts to 8% white; active is a white plate with Gantry Deep Green text. Counts sit in mono 11.5px badges (red when critical). Under 760px the rail becomes a horizontal scroller.
- **Strip (landing):** sticky 64px green bar with a 3px white bottom rule, 700 15px Plate Tint links that turn white on hover, and a white-plate CTA.

### Sign Plate (signature)
The overhead guide sign: Sign Green, 10px corners, white keyline inset, white legend, Plate Tint caption, mono numeral. Used for KPI values, the capture speed readout and the landing gantry. The alert variant is a white plate with a 6px inset Warning Red ring and the numeral in red.

### Crash Plate (signature)
A white plate inside a heavy inset Warning Red ring (8–10px), uppercase 900 legend, a mono countdown ring draining over 10 seconds, and a facts grid. Raised state darkens the ring; cancelled state turns it Safe Green.

### Hazard Triangle (signature)
Inline SVG triangle with rounded joins and a Warning Red stroke: amber fill for candidate, white fill for confirmed (larger), with a dark exclamation mark. Map markers carry a soft drop shadow.

## Do's and Don'ts

### Do:
- **Do** put headline numbers on a Sign Green plate with the white inset keyline (2px, inset 4–5px, 7px radius).
- **Do** mark hazards with the red-bordered triangle: amber fill (#f2a900) for candidate, white for confirmed.
- **Do** pair every coloured state with a word, as tags (dot + label) or chips.
- **Do** set every number, time and ID in Overpass Mono with tabular figures.
- **Do** keep the ground Pale Concrete (#f3f4f1) and work areas on white plates with a 1px Kerb Rule border.
- **Do** draw alarm and safe borders as inset rings on white plates.

### Don't:
- **Don't** use a near-black console with a neon accent and grey cards; the shell is reflective green on concrete.
- **Don't** let Sign Green fill the page ground or a body region; it is the shell and the plates only.
- **Don't** introduce hues outside the road palette (no violet: the dashboard's legacy violet alias resolves to Road Ink 2); neutral state uses Muted Tag grey.
- **Don't** set display or sign legends in uppercase except the crash plate and the capture page's big action buttons.
- **Don't** convey hazard, vehicle or alert state with colour alone.
