"""
Explanatory diagrams of each climate driver, drawn as inline SVG for the page.

Each function returns an <svg> string. They are schematics, not data: positions and sizes
show the mechanism (where water is warm, where air rises and sinks, which way the wind
blows), as in the Bureau of Meteorology's climate driver explainers. The `now` argument
outlines the panel that matches the current state.
"""

INK, INK2, LAND, CLOUD = "#14171A", "#50565E", "#D9DCE0", "#FFFFFF"
WARM, WARM2, COOL, COOL2 = "#C66B4D", "#EDB9A4", "#4B94BA", "#BBD7E6"

DEFS = ('<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M0 0 L10 5 L0 10 z" fill="{INK}"/></marker>'
        '<marker id="ahw" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M0 0 L10 5 L0 10 z" fill="{INK2}"/></marker></defs>')


def _txt(x, y, s, size=10.5, anchor="middle", weight=400, color=INK):
    size = max(11, round(size * 1.2, 1))       # legible at the width the diagrams are shown (about 650 px)
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" fill="{color}">{s}</text>'


def _cloud(x, y, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})" fill="{CLOUD}" stroke="{INK2}" stroke-width="1">'
            '<path d="M-26 8 a12 12 0 0 1 4 -18 a15 15 0 0 1 26 -6 a12 12 0 0 1 20 10 a9 9 0 0 1 -2 14 z"/></g>')


def _panel(x, title, now, body, w=300, h=230):
    frame = (f'<rect x="{x + .5}" y=".5" width="{w - 1}" height="{h - 1}" fill="none" stroke="{INK}" stroke-width="1.5"/>'
             + _txt(x + w - 10, 18, "Now", 10, "end", 600) if now else "")
    return f'<g>{_txt(x + 10, 18, title, 11, "start", 600)}{body}{frame}</g>'


# ---------------------------------------------------------------------------
def enso(state):
    """Equatorial Pacific cross-section, neutral and El Niño (La Niña is an exaggerated neutral)."""
    def body(x, el):
        sea = 112
        th_w, th_e = (165, 160) if el else (195, 128)
        warm = (f'<path d="M{x + 40} {sea} L{x + 260} {sea} L{x + 260} {th_e} L{x + 40} {th_w} Z" fill="{WARM2}"/>')
        cold = (f'<path d="M{x + 40} {th_w} L{x + 260} {th_e} L{x + 260} 215 L{x + 40} 215 Z" fill="{COOL2}"/>')
        hot = (f'<path d="M{x + 40} {sea} L{x + (205 if el else 130)} {sea} Q{x + (190 if el else 115)} {sea + 22} {x + 40} {sea + 30} Z" fill="{WARM}" opacity=".75"/>'
               if not el else f'<path d="M{x + 120} {sea} L{x + 260} {sea} L{x + 260} {sea + 28} Q{x + 190} {sea + 30} {x + 120} {sea} Z" fill="{WARM}" opacity=".75"/>')
        land = (f'<path d="M{x + 1} {sea - 18} Q{x + 22} {sea - 26} {x + 40} {sea - 14} L{x + 40} 229 L{x + 1} 229 Z" fill="{LAND}" stroke="{INK2}" stroke-width=".8"/>'
                f'<path d="M{x + 260} {sea - 14} Q{x + 280} {sea - 34} {x + 299} {sea - 40} L{x + 299} 229 L{x + 260} 229 Z" fill="{LAND}" stroke="{INK2}" stroke-width=".8"/>')
        th = f'<line x1="{x + 40}" y1="{th_w}" x2="{x + 260}" y2="{th_e}" stroke="{INK}" stroke-width="1" stroke-dasharray="4 3"/>'
        if not el:
            loop = (f'<path d="M{x + 75} {sea - 30} C{x + 80} 40 {x + 210} 40 {x + 228} {sea - 30}" fill="none" stroke="{INK}" stroke-width="1.4" marker-end="url(#ah)"/>'
                    f'<path d="M{x + 235} {sea - 8} L{x + 85} {sea - 8}" fill="none" stroke="{INK}" stroke-width="2.4" marker-end="url(#ah)"/>'
                    + _cloud(x + 75, 66) + _txt(x + 160, sea - 14, "Strong trade winds", 9.5, color=INK)
                    + _txt(x + 228, 44, "Sinking, dry", 9, color=INK2))
        else:
            loop = (f'<path d="M{x + 185} {sea - 30} C{x + 160} 40 {x + 70} 40 {x + 55} {sea - 30}" fill="none" stroke="{INK}" stroke-width="1.4" marker-end="url(#ah)"/>'
                    f'<path d="M{x + 200} {sea - 8} L{x + 150} {sea - 8}" fill="none" stroke="{INK}" stroke-width="1.2" marker-end="url(#ah)"/>'
                    + _cloud(x + 190, 66) + _txt(x + 175, sea - 14, "Weak trades", 9.5, color=INK)
                    + _txt(x + 46, 34, "Sinking: drier Australia", 9, "start", color=INK2))
        labels = (_txt(x + 20, 229 - 6, "Aus", 8.5, color=INK2) + _txt(x + 280, 229 - 6, "S Am", 8.5, color=INK2)
                  + _txt(x + 150, (th_w + th_e) / 2 + 14, "thermocline", 8.5, color=INK2))
        return land + warm + cold + hot + th + loop + labels

    el_now, ne_now = state == "El Niño", state != "El Niño"
    svg = (f'<svg viewBox="0 0 620 232" role="img" class="sch" aria-label="Schematic of the equatorial Pacific in neutral and El Niño conditions">{DEFS}'
           + _panel(0, "Neutral (La Niña: stronger still)", ne_now, body(0, False))
           + _panel(320, "El Niño", el_now, body(320, True)) + "</svg>")
    return svg


# ---------------------------------------------------------------------------
def iod(state):
    """Equatorial Indian Ocean cross-section, positive and negative IOD."""
    def body(x, pos):
        sea = 112
        th_w, th_e = (185, 140) if pos else (150, 185)
        w_col, e_col = (WARM, COOL) if pos else (COOL, WARM)
        ocean = (f'<path d="M{x + 40} {sea} L{x + 260} {sea} L{x + 260} {th_e} L{x + 40} {th_w} Z" fill="{WARM2}"/>'
                 f'<path d="M{x + 40} {th_w} L{x + 260} {th_e} L{x + 260} 215 L{x + 40} 215 Z" fill="{COOL2}"/>'
                 f'<rect x="{x + 50}" y="{sea}" width="70" height="22" fill="{w_col}" opacity=".75"/>'
                 f'<rect x="{x + 180}" y="{sea}" width="70" height="22" fill="{e_col}" opacity=".75"/>')
        land = (f'<path d="M{x + 1} {sea - 30} Q{x + 25} {sea - 34} {x + 40} {sea - 12} L{x + 40} 229 L{x + 1} 229 Z" fill="{LAND}" stroke="{INK2}" stroke-width=".8"/>'
                f'<path d="M{x + 260} {sea - 12} Q{x + 280} {sea - 26} {x + 299} {sea - 22} L{x + 299} 229 L{x + 260} 229 Z" fill="{LAND}" stroke="{INK2}" stroke-width=".8"/>')
        th = f'<line x1="{x + 40}" y1="{th_w}" x2="{x + 260}" y2="{th_e}" stroke="{INK}" stroke-width="1" stroke-dasharray="4 3"/>'
        if pos:
            air = (_cloud(x + 85, 66) + f'<path d="M{x + 235} {sea - 8} L{x + 105} {sea - 8}" stroke="{INK}" stroke-width="2" marker-end="url(#ah)"/>'
                   + _txt(x + 170, sea - 14, "Easterly anomaly", 9.5) + _txt(x + 215, 44, "Sinking: less rain", 9, color=INK2)
                   + _txt(x + 215, 56, "for Australia", 9, color=INK2))
        else:
            air = (_cloud(x + 215, 66) + f'<path d="M{x + 65} {sea - 8} L{x + 195} {sea - 8}" stroke="{INK}" stroke-width="2" marker-end="url(#ah)"/>'
                   + _txt(x + 130, sea - 14, "Westerly anomaly", 9.5) + _txt(x + 215, 44, "Moisture toward Australia", 9, color=INK2))
        labels = (_txt(x + 20, 223, "Africa", 8.5, color=INK2) + _txt(x + 297, 223, "Indonesia", 8.5, "end", color=INK2)
                  + _txt(x + 87, sea + 18, "west pole", 8.5, color="#fff", weight=600) + _txt(x + 213, sea + 18, "east pole", 8.5, color="#fff", weight=600))
        return land + ocean + th + air + labels

    svg = (f'<svg viewBox="0 0 620 232" role="img" class="sch" aria-label="Schematic of positive and negative Indian Ocean Dipole">{DEFS}'
           + _panel(0, "Positive IOD", state == "Positive IOD", body(0, True))
           + _panel(320, "Negative IOD", state == "Negative IOD", body(320, False)) + "</svg>")
    return svg


# ---------------------------------------------------------------------------
def sam(state):
    """Looking down on Antarctica: the belt of westerlies contracts (positive) or expands (negative)."""
    def body(x, pos):
        cx, cy = x + 150, 128
        r = 58 if pos else 86
        aus = (f'<path d="M{cx - 34} {cy - 96} q20 -14 48 -6 q16 10 6 24 q-18 10 -40 4 q-18 -6 -14 -22 z" fill="{LAND}" stroke="{INK2}" stroke-width=".8"/>'
               + _txt(cx - 8, cy - 112, "Australia", 8.5, color=INK2))
        ant = f'<circle cx="{cx}" cy="{cy}" r="26" fill="{CLOUD}" stroke="{INK2}" stroke-width="1"/>' + _txt(cx, cy + 4, "Antarctica", 8, color=INK2)
        belt = (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{COOL}" stroke-width="16" opacity=".35"/>'
                + "".join(f'<path d="M{cx + r * __import__("math").cos(a):.1f} {cy + r * __import__("math").sin(a):.1f} '
                          f'A{r} {r} 0 0 1 {cx + r * __import__("math").cos(a + .55):.1f} {cy + r * __import__("math").sin(a + .55):.1f}" '
                          f'fill="none" stroke="{INK}" stroke-width="1.6" marker-end="url(#ah)"/>'
                          for a in [k * 1.0472 for k in range(6)]))
        note = (_txt(cx, 222, "Westerlies and fronts held south", 9, color=INK2) if pos
                else _txt(cx, 222, "Westerlies and fronts reach southern Australia", 9, color=INK2))
        return aus + belt + ant + note

    svg = (f'<svg viewBox="0 0 620 232" role="img" class="sch" aria-label="Schematic of positive and negative Southern Annular Mode">{DEFS}'
           + _panel(0, "Positive SAM", state == "Positive SAM", body(0, True))
           + _panel(320, "Negative SAM", state == "Negative SAM", body(320, False)) + "</svg>")
    return svg


# ---------------------------------------------------------------------------
def mjo(phase, amp):
    """The MJO's convective envelope moving east along the equator; the eight phases mark where it is."""
    W, sea = 620, 120
    # approximate longitude of the active convection for each RMM phase (Wheeler and Hendon 2004)
    lon_of = {1: 20, 2: 70, 3: 90, 4: 115, 5: 130, 6: 150, 7: 165, 8: 200}
    X = lambda lon: 20 + (lon - 0) / 220 * (W - 40)
    parts = [f'<svg viewBox="0 0 {W} 190" role="img" class="sch" aria-label="Schematic of the MJO: active convection now near phase {phase}">{DEFS}',
             f'<line x1="20" y1="{sea}" x2="{W - 20}" y2="{sea}" stroke="{INK2}" stroke-width="1"/>']
    for name, a, b in [("Africa", 10, 42), ("Maritime Continent", 95, 150), ("S. America", 280, 300)]:
        if a < 220:
            parts.append(f'<rect x="{X(a):.0f}" y="{sea}" width="{X(min(b, 220)) - X(a):.0f}" height="16" fill="{LAND}"/>'
                         + _txt((X(a) + X(min(b, 220))) / 2, sea + 30, name, 8.5, color=INK2))
    parts.append(_txt(X(70), sea + 30, "Indian Ocean", 8.5, color=INK2) + _txt(X(175), sea + 30, "Western Pacific", 8.5, color=INK2))
    for p, lon in lon_of.items():
        parts.append(f'<circle cx="{X(lon):.0f}" cy="{sea + 52}" r="9" fill="{"#14171A" if p == phase else "#FFFFFF"}" stroke="{INK}" stroke-width="1"/>'
                     + _txt(X(lon), sea + 56, str(p), 9, color="#FFFFFF" if p == phase else INK, weight=600))
    cx = X(lon_of.get(phase, 120))
    s = 1.2 if amp >= 1 else 0.85
    parts.append(f'<ellipse cx="{cx:.0f}" cy="{sea - 34}" rx="{70 * s:.0f}" ry="{30 * s:.0f}" fill="{COOL2}" opacity=".6"/>'
                 + _cloud(cx - 10, sea - 40, s) + _cloud(cx + 22, sea - 30, s * .8)
                 + f'<path d="M{cx + 60:.0f} {sea - 70} L{cx + 120:.0f} {sea - 70}" stroke="{INK}" stroke-width="1.6" marker-end="url(#ah)"/>'
                 + _txt(cx + 90, sea - 78, "moves east, 30–60 days", 9, color=INK2)
                 + _txt(20, 18, f"Active convection now: phase {phase}, {'active' if amp >= 1 else 'weak'} (amplitude {amp:.2f})", 11, "start", 600))
    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
def stratosphere():
    """Pole-to-equator slice: the polar vortex jet, upward planetary waves, and downward coupling to SAM."""
    W, H = 620, 232
    trop = 150
    p = [f'<svg viewBox="0 0 {W} {H}" role="img" class="sch" aria-label="Schematic of the Antarctic polar vortex and its link to the surface">{DEFS}',
         f'<rect x="20" y="30" width="{W - 40}" height="{trop - 30}" fill="#F4F5F6"/>',
         f'<path d="M20 {trop} Q{W / 2} {trop - 30} {W - 20} {trop - 45}" fill="none" stroke="{INK2}" stroke-width="1" stroke-dasharray="4 3"/>',
         _txt(330, 110, "tropopause", 8.5, "start", color=INK2),
         _txt(30, 46, "Stratosphere (10–50 km)", 9.5, "start", 600), _txt(30, trop + 22, "Troposphere", 9.5, "start", 600),
         f'<rect x="20" y="{H - 20}" width="{W - 40}" height="6" fill="{LAND}"/>',
         _txt(28, H - 26, "South Pole", 8.5, "start", color=INK2), _txt(W - 28, H - 26, "Equator", 8.5, "end", color=INK2),
         # vortex jet core near 60S, ~30 km
         f'<ellipse cx="190" cy="82" rx="46" ry="26" fill="{COOL2}" stroke="{COOL}" stroke-width="1.2"/>',
         f'<circle cx="190" cy="82" r="7" fill="none" stroke="{INK}" stroke-width="1.4"/><circle cx="190" cy="82" r="1.8" fill="{INK}"/>',
         _txt(172, 124, "Polar vortex jet (~60°S)", 9, color=INK),
         # ozone hole over the pole inside the vortex
         f'<ellipse cx="80" cy="86" rx="40" ry="16" fill="none" stroke="{WARM}" stroke-width="1.2" stroke-dasharray="3 2"/>',
         _txt(80, 66, "Ozone hole (spring)", 9, color=WARM),
         # planetary waves propagating up from the troposphere
         f'<path d="M480 {trop + 40} q10 -12 0 -24 q-10 -12 0 -24 q10 -12 0 -24 q-10 -12 0 -24 q8 -10 -14 -22" fill="none" stroke="{INK}" stroke-width="1.4" marker-end="url(#ah)"/>',
         _txt(498, 56, "Planetary waves", 9, "start", 600),
         _txt(498, 69, "(heat flux) rise and", 9, "start", color=INK2),
         _txt(498, 82, "weaken the vortex", 9, "start", color=INK2),
         # downward coupling
         f'<path d="M248 98 L248 {trop + 36}" fill="none" stroke="{INK}" stroke-width="1.6" marker-end="url(#ah)"/>',
         _txt(260, trop + 28, "Strong late vortex → positive SAM;", 9, "start"),
         _txt(260, trop + 41, "weak or early breakdown → negative SAM", 9, "start", color=INK2),
         _txt(260, trop + 54, "(spring to early summer, weeks to months later)", 9, "start", color=INK2),
         "</svg>"]
    return "".join(p)
