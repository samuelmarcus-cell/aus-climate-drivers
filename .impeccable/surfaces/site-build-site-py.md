---
version: 1
slug: "site-build-site-py"
primary_target: "site/build_site.py"
related_targets: []
---

# Surface: weekly drivers page (site/build_site.py → _site/index.html)

Mode: operate (desktop-first; readable on phone). Audience: 21CW / Weather Cafe climate scientists; job: this week's driver state in under a minute, then detail, history and method.

## Direction contract

THESIS: Every driver on one shared time axis, Hovmöller-style, so co-evolution is seen, not inferred. Refuses the category default of a grid of metric cards with pills and sparklines.

OWN-WORLD: White plot ground; near-black ink; one diverging blue–white–red anomaly ramp is the only hue family, used for data (warm/positive red, cool/negative blue) and for state text; hairline 1px rules, no shadows, no rounded containers, no pills. One sans (system UI stack) with tabular figures; small-caps-free uppercase only for axis labels. Captions in figure style: "Fig. n." + index, period, source.

STORY: Reader sees date and one-sentence summary, reads the anomaly strip matrix to see how ENSO, IOD, SAM, SPCZ, ITCZ, Tasman, IPO moved together over the last 36 months (monthly: the only cadence all 12 indices share; weekly ENSO and IOD lines are Figs 2–3), checks exact values and agency thresholds in the dense table, then drops to Australian rain/temperature (same strip grammar), history composites, outlooks and methods.

FIRST VIEWPORT: Thin top bar (title, data date, section links). Left: a data line first (weekly relative Niño 3.4 value and its week, change, BoM threshold), then the summary headline; right: the lede. Below, full width: the driver × month anomaly matrix, rows labelled, latest month's value at the right edge. Amended at review: the 52-week line is left to Fig. 2 and the matrix row, so the first viewport keeps the whole matrix above the fold at 1440×900. Signature move: the shared-time-axis strip matrix.

FORM: candidate 3 of 7 (Hovmöller / time–longitude diagram tradition); seed:1e3720c6d746f496. Raise from declined pick (journal figure plates): every figure carries a numbered caption with index, period and source.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
