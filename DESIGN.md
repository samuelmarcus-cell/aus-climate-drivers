---
name: Australian climate drivers
description: Weekly state of the climate drivers behind Australian rainfall and temperature, set on one shared time axis.
colors:
  ink: "#14171A"
  ink-secondary: "#50565E"
  rule: "#D5D8DC"
  grid: "#E7E9EC"
  plot-ground: "#FFFFFF"
  threshold-band: "#EEF0F2"
  axis-stroke: "#8E959D"
  link-underline: "#AEB3B9"
  muted-series: "#B9BEC4"
  no-data: "#F1F2F4"
  warm-text: "#9A2E1C"
  cool-text: "#1F4E8C"
  rdbu-cool-deep: "#253073"
  rdbu-cool-light: "#4B94BA"
  rdbu-neutral: "#F1ECEB"
  rdbu-warm-light: "#C66B4D"
  rdbu-warm-deep: "#630E23"
  brbg-dry-deep: "#6F3F06"
  brbg-dry-light: "#DFC27D"
  brbg-neutral: "#F5F5F5"
  brbg-wet-light: "#80CDC1"
  brbg-wet-deep: "#01665E"
typography:
  display:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "2rem"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
  reading:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "1.375rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  headline:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "-0.011em"
  title:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "-0.011em"
  lede:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
  body:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  data:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  caption:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "0.78125rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.5
  axis:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "10px"
    fontWeight: 400
    fontFeature: "tnum"
rounded:
  none: "0px"
spacing:
  page-gutter: "clamp(1rem, 3vw, 2.5rem)"
  xs: "0.375rem"
  sm: "0.75rem"
  md: "1.5rem"
  lg: "2.5rem"
  section-top: "2.75rem"
  section-bottom: "3rem"
  strip-height: "1.625rem"
components:
  top-bar:
    backgroundColor: "{colors.plot-ground}"
    textColor: "{colors.ink}"
    height: "2.75rem"
    padding: "0 clamp(1rem, 3vw, 2.5rem)"
  top-bar-link:
    textColor: "{colors.ink-secondary}"
    typography: "{typography.body}"
  top-bar-link-hover:
    textColor: "{colors.ink}"
  matrix-cell:
    rounded: "{rounded.none}"
    height: "{spacing.strip-height}"
  matrix-value:
    textColor: "{colors.warm-text}"
    typography: "{typography.data}"
  region-grid-cell:
    rounded: "{rounded.none}"
    height: "2rem"
    typography: "{typography.label}"
  composite-cell:
    rounded: "{rounded.none}"
    padding: "0.75rem 0.25rem"
    typography: "{typography.data}"
  data-table-row:
    textColor: "{colors.ink}"
    typography: "{typography.data}"
    padding: "0.4375rem 0.75rem 0.4375rem 0"
  figure-caption:
    textColor: "{colors.ink-secondary}"
    typography: "{typography.caption}"
---

# Design System: Australian climate drivers

## Overview

**Creative North Star: "The Hovmöller Plate"**

The page is a journal figure plate set on white: every driver laid on one shared time axis so co-evolution is seen rather than inferred. Colour is data. The single diverging blue–white–red anomaly ramp carries every anomaly and every signed state, and nothing on the page is coloured for decoration. Structure comes from hairline rules, alignment and type weight, never from boxes, shadows or tinted panels.

Density is high and deliberate: a 12-row by 36-column strip matrix, a dense values table, and small multiples with real axes, all at 13–14px with tabular figures. The reader is a climate scientist who wants the number and its date first, then the method; the visual system serves that order. Every figure is numbered and captioned in journal style (bold "Fig. n.", then what is plotted, the period, and the source), and captions do the interpretive work that labels and legends would otherwise clutter.

The one sanctioned departure from the single-ramp doctrine is rainfall: rainfall anomalies use the brown–green BrBG ramp, the convention Australian rainfall maps use, so readers carry their BoM map-reading habits straight onto the page.

**Key Characteristics:**
- White plot ground, near-black ink, one diverging anomaly ramp (cmocean balance, matching the maps), plus BrBG for rainfall only. Data cells interpolate between ramp stops, so cell colours are continuous, not tokens.
- The shared-time-axis strip matrix as the signature form; regional rain and temperature repeat its grammar.
- Hairline 1px rules and square cells; no shadows, no radii, no pills, no cards.
- One self-hosted sans (Public Sans 400–700) with tabular figures throughout.
- Numbered figure captions with index, period and source on every chart.

## Colors

A monochrome ink system with colour reserved entirely for signed data.

### Primary
- **RdBu Anomaly Ramp** (rdbu-cool-deep → rdbu-cool-light → rdbu-neutral → rdbu-warm-light → rdbu-warm-deep): cmocean balance sampled at five stops (0.06, 0.28, 0.5, 0.72, 0.94) and interpolated linearly, so page cells match the matplotlib maps. Fills every anomaly cell in the strip matrix (each row saturating at 2.2 standard deviations of its own index), the temperature region grid (saturating at ±2.5 °C), area fills in Fig. 5, SAM bars and the SST bars. Red is warm/positive, blue is cool/negative.
- **Warm Text** and **Cool Text**: the ramp's ends darkened for legible text. Used for signed values (headline reading, matrix right-column values, table state text) so sign is legible in type as well as fill.

### Secondary
- **BrBG Rainfall Ramp** (brbg-dry-deep → brbg-dry-light → brbg-neutral → brbg-wet-light → brbg-wet-deep): ColorBrewer BrBG. Rainfall only: the regional rainfall grid (Fig. 9, saturating at ±60%) and the seasonal rainfall composites (Figs 11–12). Brown is drier, green is wetter.

### Neutral
- **Ink**: all primary text, the dark data line in single-series charts, the header rule under table heads and the footer rule.
- **Secondary Ink**: lede, captions, units, dates, axis labels, nav links at rest, the dashed traditional-index line in Fig. 2.
- **Rule**: section dividers, top-bar bottom border, driver-group starts in the table.
- **Grid**: table row hairlines, chart gridlines, list separators in the methods block.
- **Plot Ground**: page and chart background; also the 2px separators between composite cells.
- **Threshold Band**: the shaded ± event-threshold band behind line charts.
- **Axis Stroke**: zero lines and tick marks.
- **Link Underline**: resting underline colour for links, which darkens to ink on hover.
- **Muted Series**: the raw monthly series behind a smoothed one (Fig. 7).
- **No Data**: anomaly cells with no value.

### Named Rules
**The Colour Is Data Rule.** No hue appears on the page unless it encodes a signed value. Chrome, headings, links and rules are ink and greys only.

**The Rainfall Exception Rule.** Rainfall anomalies use BrBG; every other anomaly, temperature included, uses RdBu. Never cross them: no BrBG for SST, no RdBu for rainfall.

**The Sign Twice Rule.** Colour never carries sign alone. Every coloured value also prints its sign (+ or the true minus "−"), and state text names the state in words.

## Typography

**Display Font:** Public Sans (self-hosted woff2, weights 400/500/600/700, SIL OFL), falling back to system-ui, sans-serif
**Body Font:** the same
**Label/Mono Font:** none distinct; tabular figures (`font-variant-numeric: tabular-nums`) are set on body and inherited everywhere

**Character:** A plain, institutional grotesque that reads like a government data publication; hierarchy comes from size and weight steps, never from a second family.

### Hierarchy
- **Display** (600, 2rem, 1.15, -0.02em; 1.625rem under 860px): the single summary headline. Balanced wrap, max 22ch. One per page.
- **Reading** (600, 1.375rem): the lead number above the headline, coloured by sign, followed by its index name and date in body size.
- **Headline** (600, 1.125rem): section titles, set in a left label column beside a secondary-ink intro line (max 78ch).
- **Title** (600, 0.875rem): figure titles above each chart.
- **Lede** (400, 0.9375rem, max 62ch): the interpretive paragraph in the first viewport, secondary ink.
- **Body** (400, 14px, 1.5): base page text.
- **Data** (400 / 600 for values, 0.8125rem): table cells, matrix row labels and values, methods lists.
- **Caption** (400, 0.78125rem, max 80ch): figure captions in secondary ink, "Fig. n." in ink at 600.
- **Label** (500, 0.75rem): table column heads, year labels, units, keys. Month initials step down to 0.625rem.
- **Axis** (400, 10px): SVG tick labels in secondary ink.

### Named Rules
**The Number First Rule.** A value and its date lead; interpretation follows in lighter, secondary-ink type. The reading sits above the headline, not inside it.

**The Fig. n. Rule.** Every chart is a `<figure>` with a caption opening "**Fig. n.**", then what is plotted, the period, and the source. Numbering runs continuously down the page.

## Layout

A single centred column, max 1320px, with a fluid gutter (`clamp(1rem, 3vw, 2.5rem)`). A sticky top bar (2.75rem) holds the title, the data date and section links. Sections stack vertically, separated by a 1px rule with 2.75rem above and 3rem below their content. Each section opens with a two-column header: a 13.5rem label column for the heading, then the intro line.

The first viewport is a two-column split (reading and headline left, lede right, 2.5rem gap) over the full-width strip matrix, sized so the whole matrix sits above the fold at 1440×900. The matrix is a CSS grid: a 17rem label column, 36 equal month columns, and a 6.5rem latest-value column. Detail figures sit in a three-column grid (2.5rem gaps) with long-record charts spanning two columns. Rain and temperature, and the history composites, are two-up. Methods use a three-column reference grid.

Responsive: at 1100px the figure grid drops to two columns; at 860px everything goes single-column, the matrix keeps a 44rem minimum width inside a horizontal scroller with its row labels sticky at the left (and scrolled to the latest month by default), group labels hide, long-record charts scroll horizontally, and the values table reflows into stacked per-index rows.

**The Shared Axis Rule.** Time-indexed strips align on one column grid and read left to right to the latest month at the right edge, where the current value is printed. A new driver joins as a new row, never as a separate card.

## Elevation & Depth

None. The system is flat: no `box-shadow` for depth, no tinted panels, no layered surfaces. Separation comes from 1px rules (rule, grid, or ink for the strongest divisions such as table heads and the footer) and from whitespace. The top bar's only distinction is a 96% white background and its bottom hairline.

The one inset shadow in the build (`inset 0 -3px 0 rgba(20,23,26,.8)` on matrix cells beyond a BoM event threshold) is a data mark, an underline, not elevation.

**The Hairline Rule.** Every division is a 1px line or space. If a boundary seems to need a box or a shadow, use a rule.

## Shapes

Square everywhere. Cells, bars, bands, tables and figures have no corner radius. Matrix cells are separated by translucent white 1px right borders, with a 1px dark hairline marking each January; region-grid cells add a matching bottom border; composite cells are separated by 2px white borders and the current combination is outlined 2px in ink. The only round forms are the MJO phase-diagram circle and its track markers, which come from the RMM convention itself.

**The No Container Rule.** No rounded containers, no cards, no pills or badges. State is set as coloured text in a table cell.

## Components

### Navigation (top bar)
Quiet and functional. Sticky, white at 96%, 1px rule below. Title in ink at 600, the "Observed, data to …" date in secondary ink, section links right-aligned in secondary ink with no underline, turning ink on hover. Under 860px the bar wraps and the links become a single horizontally scrolling row.

### Links
Inherit text colour with a 1px underline in link-underline grey (offset 0.18em), darkening to ink on hover. Focus: 2px cool-text outline, 2px offset.

### Anomaly Strip Matrix (signature component)
The page's defining form. Rows are drivers grouped under secondary-ink group labels (ENSO, Indian Ocean, Extratropics, Tropics, Decadal), with 0.5rem extra space at each group start. Columns are the last 36 months, headed by year labels over January and month initials. Cells are 1.625rem tall, filled on the RdBu ramp scaled per row at 2.2 standard deviations; threshold exceedances carry a 3px ink underline. The right column prints the latest value in sign colour with its unit (and month, if older) in secondary ink. A 12rem horizontal ramp key sits below, labelled "Below normal" / "Above normal".

### Region Grid
The strip grammar applied to Australian regions × 12 months: 2rem cells with the value printed inside, text colour (white or ink) chosen by WCAG contrast against the fill. RdBu for temperature, BrBG for rainfall.

### Composite Table
3×3 seasonal composites (ENSO state × IOD or SAM state). Each cell prints the percent anomaly large (1.125rem, 600) over a small "n = …" count; cells with fewer than five years are drawn at 45% of their value's intensity, in ink, with a dagger. The current combination is outlined in ink.

### Data Table
Dense, ruled, left-aligned. Column heads in secondary ink at label size over a 1px ink rule; rows on grid hairlines; driver groups start with a rule line and a row-spanning group header at 600. Values right-aligned and bold; units, dates and change periods in secondary ink; state text coloured warm or cool by sign.

### Charts
Inline SVG small multiples with real axes: grid lines in grid grey, zero line and ticks in axis grey, 10px secondary-ink tick labels, a threshold band behind the series. Lines are 1.6–2px; the primary series is ink or warm red, a comparison series is dashed secondary ink (3 3), a raw series behind a smoothed one is muted grey at 0.7px. Positive areas and bars fill warm-deep, negative cool-deep.

### Figure Caption
Caption type in secondary ink, max 80ch, 0.625rem below the figure; "Fig. n." in ink at 600.

## Do's and Don'ts

### Do:
- **Do** put every new time-indexed driver into the strip matrix as a row on the shared monthly axis.
- **Do** use RdBu for every anomaly except rainfall, and BrBG for rainfall, saturating each scale explicitly and stating the saturation in the key or caption.
- **Do** print the sign (+ / −) and the unit beside every coloured value, and name states in words.
- **Do** caption every figure "Fig. n." with what is plotted, the period and the source.
- **Do** separate with 1px rules (rule, grid, or ink for strongest divisions) and whitespace.
- **Do** keep tabular figures on everywhere numbers align.

### Don't:
- **Don't** use metric cards, pills, badges or sparkline tiles; the matrix and table replace them.
- **Don't** add shadows, tinted panels or rounded corners to any container.
- **Don't** introduce a hue that does not encode a signed value, or a second typeface.
- **Don't** colour rainfall with RdBu or any non-rainfall anomaly with BrBG.
- **Don't** let colour carry sign or state alone.


## Additions (maps, diagrams, outlook, tooltip)

- **Maps** are PNGs drawn by `pipeline/maps.py` with matplotlib in Public Sans (TTF copies in `pipeline/fonts/`): plain latitude–longitude axes with equal distances at the map's middle latitude, white gridlines, land #E4E6E9 with a #6B7178 0.45pt coastline traced from OISST's 0.25° mask, horizontal colourbar labelled with units and base period. SST and temperature use cmocean balance in 0.5 °C steps (±3 °C); rainfall uses discrete BrBG percent-of-mean classes with 90–110% neutral and hatching where the normal total is under 5 mm. Two maps per row at most on desktop.
- **Driver diagrams** (`site/schematics.py`) are inline SVG, two panels per driver (one per phase), 1.5px ink frame and "Now" on the panel matching the current state. Fills: warm #C66B4D / #EDB9A4, cool #4B94BA / #BBD7E6, land #D9DCE0, clouds white with secondary-ink outline, arrows ink. Schematics, never data.
- **ENSO outlook chart**: observed RONI as an ink line (45% of the width), then one column per forecast season with each strength category drawn as a band over its RONI range, shaded by its NOAA CPC probability (fill-opacity 0.08 + 0.92 × p), percent printed where p ≥ 15.
- **External NOAA CPC charts** are shown as published, at two per row, credited in the caption with a link to the source page.
- **Tooltip**: `data-tip` on any cell or mark; an ink box (white 12px text) follows the pointer on mouse and pins on tap, replacing the browser title tooltip.

- **All drivers together** (replaces the colour-strip matrix): one row per index, bars for monthly anomalies (warm up, cool down) on a shared 36-month axis, January hairlines, dashed Bureau thresholds where they exist, latest value at right. Rows in the same units share one scale, printed in the row label; no standardising.
- **Sources**: every figure caption ends with a `.src` line linking each data source; diagrams say what they were drawn after. The "This week" table has a Source column.
- **Drivers map (Fig. 1)**: the 7-day SST anomaly from 30°N to 70°S, 30°E–70°W, with each driver labelled where it acts: a bold name, then value lines in the state's colour on a white 90% box, with a thin ink leader to its box or point. Solid boxes for Niño 3.4 and the IOD poles; dashed for the monthly sea boxes; Darwin–Tahiti dashed for the SOI; a white oval for the MJO (dashed when weak); grey arrows for the westerly belt.
- **Page order**: map, indicators at a glance (table and stacked rows), indicators in detail (data only, each section linking to its background), background (diagrams, evidence, papers, history), methods.

## Additions (December 2026: tiles, chart type, sections)

- **Driver tiles.** A strip of six cells under the headline (ENSO, SOI, IOD, SAM, MJO, polar vortex), divided by 1 px rules under a 2 px ink rule: no cards, fills or shadows. Each cell: uppercase key that links to its section, index name, value at 2rem/600 tabular, state in its state colour, change with ▲/▼/▬, a 40 px sparkline (threshold band, zero line, hover/tap values) and the span it covers. Six across; three below 1100 px; two on phones.
- **Section readouts.** Each indicator section repeats its tiles as one line under the heading.
- **Chart type.** Axis labels render at 12 px at any chart width: a script sets `--k` (rendered width / viewBox width) on every `svg.ch`, and label sizes are `calc(12px / var(--k))`. Wide weekly series are full width with a right-hand axis; on phones they scroll, opened at the latest week.
- **Sections.** Top-level sections open with a 2 px ink rule, a 1.625rem heading and 4.5rem of space (2.75rem on phones). Background's sub-blocks keep the 1 px rule, so the hierarchy reads.
- **Published charts.** CPC and ECMWF images are never enlarged past their own pixels, and open full size on click.

## Content hierarchy (December 2026)

Three levels, each with one home:

1. **Key findings and numbers** — the headline, four key-finding lines (numbers first, a bold lead), the driver tiles and section readouts.
2. **Supporting information** — charts with one-line captions (25 words or fewer, saying what is plotted, plus the source line). No caption restates a chart's legend or the numbers the chart already shows; "hover or tap" is said once, in the glance intro.
3. **Technical detail** — Methods, as collapsible topics with anchors (`#m-indices`, `#m-weekly`, `#m-map`, `#m-plumes`, `#m-outlook`, `#m-mjo`, `#m-strat`, `#m-history`, `#m-sources`, `#m-gaps`). Captions end with a small "Method" link to their topic, which opens it. Every qualification, limitation and citation that is cut from a caption must land here.

Background keeps one or two sentences per driver with citations, after the history heatmap: driver state × region for summer and spring, each cell the % departure from 1991–2020 with n, † below five seasons, years and share above the median on hover, and a "now" tag whose tooltip says exactly what value it is based on. Table thresholds are short; the full note is a tooltip (ⓘ).
