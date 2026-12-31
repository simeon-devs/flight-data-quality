"""Building blocks for the dashboard: formatting, status badges and charts.

Every chart is generated here as an HTML or SVG string, so the page needs no
chart library and no internet connection. Colours come from CSS variables set in
dashboard_style.py; status always comes with an icon and a word, never colour alone.
"""

from __future__ import annotations

import datetime as dt
import html
import math
from typing import Optional, Sequence, Tuple

# ---------------------------------------------------------------- formatting


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def num(n) -> str:
    return f"{int(round(n)):,}"


def pct(v: float, digits: int = 2) -> str:
    return f"{v * 100:.{digits}f}%"


def plural(n: int, word: str, many: Optional[str] = None) -> str:
    return f"{num(n)} {word if n == 1 else (many or word + 's')}"


def tick_text(v: float, axis_max: float) -> str:
    """Axis numbers: in full under 10,000, compact (10K) on an axis that reaches it."""
    if v == 0:
        return "0"
    if axis_max >= 10000:
        k = v / 1000
        return f"{k:.0f}K" if k == int(k) else f"{k:.1f}K"
    return f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"


def day_short(d: dt.date) -> str:
    return f"{d.day} {d:%b}"


def day_long(d: dt.date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def when(t: dt.datetime) -> str:
    return f"{t:%H:%M} on {t.day} {t:%B %Y}"


def period(start: dt.date, end: dt.date) -> str:
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day} to {end.day} {end:%B %Y}"
    return f"{start.day} {start:%B %Y} to {end.day} {end:%B %Y}"


def first_sentence(text: str) -> str:
    text = (text or "").strip()
    cut = text.find(". ")
    return text if cut < 0 else text[:cut + 1]


def sentence(text: str) -> str:
    text = (text or "").strip()
    return text[:1].upper() + text[1:]


def nice_scale(vmax: float, ticks: int = 5) -> Tuple[float, float]:
    """A round axis maximum and tick step that covers vmax, starting at zero."""
    if vmax <= 0:
        return 1.0, 1.0
    raw = vmax / ticks
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    return math.ceil(vmax / step - 1e-9) * step, step


# ---------------------------------------------------------------- status

ICONS = {
    "good": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7.5" '
             'fill="#0aac23"/><path d="M4.7 8.3l2.2 2.2 4.4-4.7" fill="none" stroke="#fff" '
             'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'),
    "warning": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7.5" '
                'fill="#fbb315"/><path d="M8 4.2v4.9" stroke="#0b0b0b" stroke-width="1.8" '
                'stroke-linecap="round"/><circle cx="8" cy="11.6" r="1.05" fill="#0b0b0b"/></svg>'),
    "critical": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7.5" '
                 'fill="#dc3c3d"/><path d="M5.5 5.5l5 5M10.5 5.5l-5 5" stroke="#fff" '
                 'stroke-width="1.8" stroke-linecap="round"/></svg>'),
    "manual": ('<svg class="ic" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.6" '
               'fill="#fff" stroke="#666" stroke-width="1.6"/><circle cx="8" cy="8" r="1.8" '
               'fill="#666"/></svg>'),
}

# The same icons drawn inside an SVG chart, centred on (0, 0).
SVG_ICONS = {
    "good": ('<circle r="7.5" fill="#0aac23"/><path d="M-3.3 0.3l2.2 2.2 4.4-4.7" fill="none" '
             'stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'),
    "warning": ('<circle r="7.5" fill="#fbb315"/><path d="M0 -3.8v4.9" stroke="#0b0b0b" '
                'stroke-width="1.8" stroke-linecap="round"/><circle cy="3.6" r="1.05" fill="#0b0b0b"/>'),
    "critical": ('<circle r="7.5" fill="#dc3c3d"/><path d="M-2.5 -2.5l5 5M2.5 -2.5l-5 5" '
                 'stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>'),
}

STATUS = {
    "PASS": ("good", "Pass"), "WARN": ("warning", "Warning"), "FAIL": ("critical", "Fail"),
    "MANUAL": ("manual", "Needs a person"),
    "GREEN": ("good", "Green"), "AMBER": ("warning", "Amber"), "RED": ("critical", "Red"),
}
SEVERITY = {"PASS": 0, "MANUAL": 1, "WARN": 2, "FAIL": 3}


def kind_of(status: str) -> str:
    return STATUS.get(status, ("manual", ""))[0]


def word_of(status: str) -> str:
    return STATUS.get(status, ("manual", str(status).title()))[1]


def badge(status: str, label: Optional[str] = None) -> str:
    return f'<span class="st">{ICONS[kind_of(status)]}<span>{esc(label or word_of(status))}</span></span>'


def status_line(status: str, text: str, label: Optional[str] = None) -> str:
    """An icon, a status word and a sentence, laid out so long text wraps under itself."""
    return (f'<p class="line">{ICONS[kind_of(status)]}<span><b>{esc(label or word_of(status))}.</b> '
            f'{esc(text)}</span></p>')


def worst(statuses: Sequence[str]) -> Optional[str]:
    return max(statuses, key=lambda s: SEVERITY.get(s, 0)) if statuses else None


# ---------------------------------------------------------------- legend and frame


def legend(items: Sequence[Tuple[str, str, str]]) -> str:
    """items: (shape, css class, label). Shape is rect, line, ref or an icon kind."""
    out = []
    for shape, cls, label in items:
        if shape in ICONS:
            key = ICONS[shape]
        else:
            key = f'<span class="key key-{shape} {cls}" aria-hidden="true"></span>'
        out.append(f'<li>{key}<span>{esc(label)}</span></li>')
    return f'<ul class="legend">{"".join(out)}</ul>'


def figure(title: str, body: str, sub: str = "", legend_html: str = "", note: str = "",
           cls: str = "") -> str:
    head = f'<figcaption><span class="fig-title">{esc(title)}</span>'
    if sub:
        head += f'<span class="fig-sub">{esc(sub)}</span>'
    head += "</figcaption>"
    tail = f'<p class="fig-note">{esc(note)}</p>' if note else ""
    return f'<figure class="fig {cls}">{head}{legend_html}{body}{tail}</figure>'


# ---------------------------------------------------------------- horizontal bars


def bar_chart(rows: Sequence[dict], label_head: str, value_head: str, extra_head: str = "",
              axis_max: Optional[float] = None, aria: str = "") -> str:
    """Horizontal bars from a zero baseline, built in HTML so text keeps its size.

    Each row: label (HTML), value (bar length), text (the one number at the tip),
    tip (tooltip text), optional track (a lighter bar behind, for 'x of y'),
    optional extra (HTML in a right column) and optional cls (bar colour class).
    """
    vmax = max([r.get("track", r["value"]) or 0 for r in rows] + [0])
    if axis_max is None:
        axis_max, step = nice_scale(vmax)
    else:
        step = nice_scale(axis_max)[1]
    n = int(round(axis_max / step))
    ticks = "".join(
        f'<span class="tick{" first" if i == 0 else ""}" style="left:{i * 100 / n:.4f}%">'
        f'{esc(tick_text(i * step, axis_max))}</span>' for i in range(n + 1))
    grid = f"background-size:{100 / n:.4f}% 100%"
    has_extra = any(r.get("extra") for r in rows) or extra_head
    out = [f'<div class="bars{" has-extra" if has_extra else ""}" role="group" aria-label="{esc(aria)}">'
           f'<div class="bars-head"><span class="bh-label">{esc(label_head)}</span>'
           f'<span class="bh-plot"><span class="bh-title">{esc(value_head)}</span>'
           f'<span class="ticks" aria-hidden="true">{ticks}</span></span>'
           + (f'<span class="bh-extra">{esc(extra_head)}</span>' if has_extra else "") + '</div>']
    for r in rows:
        w = 100 * (r["value"] or 0) / axis_max
        track = ""
        if r.get("track") is not None:
            track = f'<span class="track" style="width:{100 * r["track"] / axis_max:.4f}%"></span>'
            tip_at = max(w, 100 * r["track"] / axis_max)
        else:
            tip_at = w
        fill = (f'<span class="fill {r.get("cls", "")}" style="width:{w:.4f}%"></span>' if w > 0 else "")
        out.append(
            f'<div class="bar-row" tabindex="0" data-tip="{esc(r["tip"])}">'
            f'<div class="bar-label">{r["label"]}</div>'
            f'<div class="bar-plot"><span class="plot" style="{grid}">{track}{fill}'
            f'<span class="val" style="left:{tip_at:.4f}%">{esc(r["text"])}</span></span></div>'
            + (f'<div class="bar-extra">{r.get("extra", "")}</div>' if has_extra else "") + '</div>')
    out.append("</div>")
    return "".join(out)


# ---------------------------------------------------------------- segmented bar


def segmented(parts: Sequence[Tuple[str, float, str, str]], aria: str, tall: bool = True) -> str:
    """One whole split into parts. parts: (name, amount, css class, printed label).
    A part at zero draws nothing. A printed label that does not fit is hidden by the
    page script, and the value stays in the legend, the tooltip and the table."""
    total = sum(p[1] for p in parts) or 1
    blocks = []
    for name, amount, cls, label in parts:
        if amount <= 0:
            continue
        share = amount / total
        tip = f"{name}\n{num(amount)} of {num(total)} ({share * 100:.0f}%)"
        lab = f'<span class="seg-lab">{esc(label)}</span>' if (tall and label) else ""
        blocks.append(f'<span class="seg {cls}" style="flex:{amount} 1 0" tabindex="0" role="img" '
                      f'aria-label="{esc(tip.replace(chr(10), ": ", 1))}" data-tip="{esc(tip)}">{lab}</span>')
    return (f'<div class="segbar{" tall" if tall else ""}" role="group" aria-label="{esc(aria)}">'
            f'{"".join(blocks)}</div>')


# ---------------------------------------------------------------- line chart


def line_chart(pts: Sequence[Tuple[dt.date, float, str, bool]], floor: float, width: int = 1000,
               height: int = 300, compact: bool = False, aria: str = "") -> str:
    """Share of the usual volume per day, with the flag threshold as a reference line.

    pts: (day, ratio, tooltip text, flagged). The y axis is a share, not a count, so it
    does not need to start at zero; the axis labels say where it starts.
    """
    n = len(pts)
    ratios = [p[1] for p in pts]
    fs = 12 if compact else 13
    L, R = (40, 64) if compact else (52, 128)
    T, B = (12, 26) if compact else (20, 36)
    W, H = width, height
    pw, ph = W - L - R, H - T - B
    lo = min(0.7, floor - 0.1, min(ratios) - 0.05)
    hi = max(1.1, max(ratios) + 0.05)
    lo, hi = math.floor(lo * 10 + 1e-9) / 10, math.ceil(hi * 10 - 1e-9) / 10
    step = 0.2 if compact and (hi - lo) > 0.5 else 0.1

    def x(i):
        return L + (pw * i / (n - 1) if n > 1 else pw / 2)

    def y(v):
        return T + ph * (hi - v) / (hi - lo)

    out = [f'<svg class="chart line-chart" viewBox="0 0 {W} {H}" role="img" tabindex="0" '
           f'aria-label="{esc(aria)}" style="--fs:{fs}px">']
    tick = lo
    while tick <= hi + 1e-9:
        yy = y(tick)
        out.append(f'<line class="grid" x1="{L}" x2="{L + pw}" y1="{yy:.1f}" y2="{yy:.1f}"/>'
                   f'<text class="tk" x="{L - 8}" y="{yy + 4:.1f}" text-anchor="end">{tick * 100:.0f}%</text>')
        tick = round(tick + step, 10)
    out.append(f'<line class="axis" x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}"/>')
    days = (1, 15, 29) if compact else (1, 8, 15, 22, 29)
    for i, p in enumerate(pts):
        if p[0].day in days:
            out.append(f'<text class="tk" x="{x(i):.1f}" y="{H - 8}" text-anchor="middle">'
                       f'{day_short(p[0])}</text>')
    fy = y(floor)
    out.append(f'<line class="ref" x1="{L}" x2="{L + pw}" y1="{fy:.1f}" y2="{fy:.1f}"/>')
    if compact:
        out.append(f'<text class="ref-label" x="{L + pw + 6}" y="{fy + 4:.1f}">{floor * 100:.0f}% flag</text>')
    else:
        out.append(f'<text class="ref-label" x="{L + pw + 10}" y="{fy - 3:.1f}">Flag below</text>'
                   f'<text class="ref-label" x="{L + pw + 10}" y="{fy + 13:.1f}">{floor * 100:.0f}% of usual</text>')
    path = " ".join(f'{"M" if i == 0 else "L"}{x(i):.1f},{y(v):.1f}' for i, v in enumerate(ratios))
    out.append(f'<path class="series" d="{path}"/>')
    low = min(range(n), key=lambda i: ratios[i])
    last = n - 1
    out.append(f'<circle class="dot" cx="{x(low):.1f}" cy="{y(ratios[low]):.1f}" r="4.5"/>')
    # Label the lowest day under its dot, unless that would sit on the threshold line.
    below = y(ratios[low]) + 18
    lab_y = below if (ratios[low] >= floor and below < fy - 6) else y(ratios[low]) - 10
    anchor = "start" if low < n * 0.15 else ("end" if low > n * 0.85 else "middle")
    out.append(f'<text class="lab" x="{x(low):.1f}" y="{lab_y:.1f}" text-anchor="{anchor}">'
               f'{day_short(pts[low][0])}, {ratios[low] * 100:.0f}%</text>')
    if last != low:
        out.append(f'<circle class="dot" cx="{x(last):.1f}" cy="{y(ratios[last]):.1f}" r="4.5"/>'
                   f'<text class="lab" x="{x(last) + 9:.1f}" y="{y(ratios[last]) - 8:.1f}">'
                   f'{ratios[last] * 100:.0f}%</text>')
    for i, p in enumerate(pts):
        if p[3]:
            out.append(f'<g transform="translate({x(i):.1f},{y(ratios[i]):.1f})">{SVG_ICONS["critical"]}</g>')
    out.append(f'<line class="cross" x1="0" x2="0" y1="{T}" y2="{T + ph}" visibility="hidden"/>'
               '<circle class="hdot" cx="0" cy="0" r="5" visibility="hidden"/>')
    stepx = pw / (n - 1) if n > 1 else pw
    for i, p in enumerate(pts):
        out.append(f'<rect class="hit" x="{x(i) - stepx / 2:.1f}" y="{T}" width="{stepx:.1f}" '
                   f'height="{ph}" data-tip="{esc(p[2])}" data-cx="{x(i):.1f}" data-cy="{y(ratios[i]):.1f}"/>')
    out.append("</svg>")
    return "".join(out)


def column_chart(pts: Sequence[Tuple[dt.date, int, float, str, bool]], width: int = 1000,
                 height: int = 260, aria: str = "") -> str:
    """Flights per day as columns from zero, with a short mark for the usual weekday count.
    pts: (day, flights, usual, tooltip text, flagged)."""
    n = len(pts)
    W, H, L, R, T, B = width, height, 52, 128, 16, 36
    pw, ph = W - L - R, H - T - B
    top, step = nice_scale(max(max(p[1] for p in pts), max(p[2] for p in pts)), 5)
    slot = pw / n
    bw = min(18.0, slot - 6)

    def y(v):
        return T + ph * (1 - v / top)

    out = [f'<svg class="chart col-chart" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}" '
           'style="--fs:13px">']
    for i in range(int(round(top / step)) + 1):
        v = i * step
        out.append(f'<line class="grid" x1="{L}" x2="{L + pw}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text class="tk" x="{L - 8}" y="{y(v) + 4:.1f}" text-anchor="end">'
                   f'{esc(tick_text(v, top))}</text>')
    lo = min(range(n), key=lambda i: pts[i][1] / pts[i][2] if pts[i][2] else 1)
    for i, (d, flights, usual, tip, flagged) in enumerate(pts):
        cx = L + slot * (i + 0.5)
        x0, y0, h = cx - bw / 2, y(flights), ph * flights / top
        r = min(4.0, h)
        cls = "col bad" if flagged else ("col low" if i == lo else "col")
        out.append(f'<path class="{cls}" d="M{x0:.1f},{T + ph:.1f}V{y0 + r:.1f}Q{x0:.1f},{y0:.1f} '
                   f'{x0 + r:.1f},{y0:.1f}H{x0 + bw - r:.1f}Q{x0 + bw:.1f},{y0:.1f} {x0 + bw:.1f},{y0 + r:.1f}'
                   f'V{T + ph:.1f}Z"/>')
        out.append(f'<line class="usual" x1="{cx - bw / 2 - 3:.1f}" x2="{cx + bw / 2 + 3:.1f}" '
                   f'y1="{y(usual):.1f}" y2="{y(usual):.1f}"/>')
        if d.day in (1, 8, 15, 22, 29):
            out.append(f'<text class="tk" x="{cx:.1f}" y="{H - 8}" text-anchor="middle">{day_short(d)}</text>')
        out.append(f'<rect class="hit" x="{cx - slot / 2:.1f}" y="{T}" width="{slot:.1f}" height="{ph}" '
                   f'data-tip="{esc(tip)}"/>')
    out.append(f'<line class="axis" x1="{L}" x2="{L + pw}" y1="{T + ph}" y2="{T + ph}"/>')
    cx = L + slot * (lo + 0.5)
    out.append(f'<text class="lab" x="{cx:.1f}" y="{min(y(pts[lo][1]), y(pts[lo][2])) - 9:.1f}" '
               f'text-anchor="middle">{day_short(pts[lo][0])}, {num(pts[lo][1])}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------- reconciliation


def number_line(source: float, shown: float, tolerance: float, ok: bool, width: int = 760,
                compact: bool = False) -> str:
    """The dashboard value against the source value and its tolerance band, on a zoomed
    scale. Dots mark positions, so the axis does not need to start at zero; the caption
    under the chart says the scale is zoomed."""
    band_lo, band_hi = source * (1 - tolerance), source * (1 + tolerance)
    pts = [source, shown, band_lo, band_hi]
    span = max(max(pts) - min(pts), 0.0005)
    raw = span * (2.4 if compact else 2.2) / 5
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    centre = (max(pts) + min(pts)) / 2
    lo = math.floor((centre - span * 0.85) / step) * step
    hi = math.ceil((centre + span * 0.85) / step) * step
    fs = 12 if compact else 13
    W = width
    H = 150 if compact else 170
    L, R = (16, 16) if compact else (24, 24)
    axis_y = H - 34
    pw = W - L - R

    def x(v):
        return L + pw * (v - lo) / (hi - lo)

    digits = max(0, -int(math.floor(math.log10(step * 100) + 1e-9)))
    out = [f'<svg class="chart num-line" viewBox="0 0 {W} {H}" role="img" style="--fs:{fs}px" '
           f'aria-label="Dashboard value {pct(shown)} against source value {pct(source)}, tolerance '
           f'{pct(tolerance)}. The axis runs from {lo * 100:.{digits}f}% to {hi * 100:.{digits}f}% only.">']
    bx0, bx1 = x(band_lo), x(band_hi)
    out.append(f'<rect class="band" x="{bx0:.1f}" y="30" width="{bx1 - bx0:.1f}" height="{axis_y - 30}"/>')
    k = 0
    while lo + k * step <= hi + step * 1e-6:
        v = lo + k * step
        out.append(f'<line class="grid" x1="{x(v):.1f}" x2="{x(v):.1f}" y1="30" y2="{axis_y}"/>'
                   f'<text class="tk" x="{x(v):.1f}" y="{axis_y + 18}" text-anchor="middle">'
                   f'{v * 100:.{digits}f}%</text>')
        k += 1
    out.append(f'<line class="axis" x1="{L}" x2="{L + pw}" y1="{axis_y}" y2="{axis_y}"/>')
    out.append(f'<text class="band-label" x="{(bx0 + bx1) / 2:.1f}" y="22" text-anchor="middle">'
               f'Tolerance band, {pct(tolerance)}</text>')
    mid = (axis_y + 30) / 2 + 4
    sx, dx = x(source), x(shown)
    right = shown >= source
    out.append(f'<line class="gapline" x1="{sx:.1f}" x2="{dx:.1f}" y1="{mid:.1f}" y2="{mid:.1f}"/>')
    gap_pts = abs(shown - source) * 100
    if abs(dx - sx) > 70:
        out.append(f'<text class="gap-label" x="{(sx + dx) / 2:.1f}" y="{mid + 22:.1f}" text-anchor="middle">'
                   f'{gap_pts:.2f} points</text>')
    kind = "good" if ok else "critical"
    out.append(f'<circle class="src-dot" cx="{sx:.1f}" cy="{mid:.1f}" r="6"/>')
    out.append(f'<g transform="translate({dx:.1f},{mid:.1f})"><circle r="10" fill="#fff"/>{SVG_ICONS[kind]}</g>')
    sa, da = ("end", "start") if right else ("start", "end")
    sox, dox = (-12, 16) if right else (12, -16)
    out.append(f'<text class="lab" x="{sx + sox:.1f}" y="{mid - 4:.1f}" text-anchor="{sa}">Source</text>'
               f'<text class="lab-sub" x="{sx + sox:.1f}" y="{mid + 12:.1f}" text-anchor="{sa}">{pct(source)}</text>'
               f'<text class="lab" x="{dx + dox:.1f}" y="{mid - 4:.1f}" text-anchor="{da}">Dashboard</text>'
               f'<text class="lab-sub" x="{dx + dox:.1f}" y="{mid + 12:.1f}" text-anchor="{da}">{pct(shown)}</text>')
    out.append(f'<rect class="hit" x="{sx - 14:.1f}" y="{mid - 14:.1f}" width="28" height="28" '
               f'data-tip="{esc("Source data gives " + pct(source))}"/>'
               f'<rect class="hit" x="{dx - 14:.1f}" y="{mid - 14:.1f}" width="28" height="28" '
               f'data-tip="{esc("Dashboard shows " + pct(shown) + chr(10) + ("Within" if ok else "Outside") + " tolerance")}"/>')
    out.append("</svg>")
    return "".join(out)


def denominator_bar(on_time: int, late: int, left_out: int, cause: Optional[str],
                    width: int = 1000) -> str:
    """The day's scheduled flights split into on time, late, and cancelled or diverted,
    with the two possible denominators bracketed underneath."""
    total = on_time + late + left_out
    W, H, L, R = width, 150, 0, 24
    pw = W - L - R
    bar_y, bar_h, gap = 34, 28, 2
    parts = [("on", on_time, f"{num(on_time)} on time", "On time"),
             ("late", late, f"{num(late)} late", "Late (15 minutes or more)"),
             ("out", left_out, "", "Cancelled or diverted")]
    out = [f'<svg class="chart denom" viewBox="0 0 {W} {H}" role="img" style="--fs:13px" '
           f'aria-label="{num(total)} scheduled flights: {num(on_time)} on time, {num(late)} late, '
           f'{num(left_out)} cancelled or diverted.">']
    xpos = float(L)
    spans = {}
    for key, amount, label, name in parts:
        w = pw * amount / total if total else 0
        if w <= 0:
            continue
        draw_w = max(w - gap, 2.0)
        out.append(f'<rect class="seg-{key}" x="{xpos:.1f}" y="{bar_y}" width="{draw_w:.1f}" height="{bar_h}" '
                   f'rx="4" data-tip="{esc(name + chr(10) + num(amount) + " flights")}"/>')
        if label and draw_w > len(label) * 7.6 + 16:
            cls = "in-dark" if key == "late" else "in-light"
            out.append(f'<text class="{cls}" x="{xpos + 10:.1f}" y="{bar_y + 19}">{esc(label)}</text>')
        spans[key] = (xpos, xpos + draw_w)
        xpos += w
    if "out" in spans:
        ox = (spans["out"][0] + spans["out"][1]) / 2
        out.append(f'<path class="leader" d="M{ox:.1f},{bar_y - 3}V{bar_y - 12}H{ox - 14:.1f}"/>'
                   f'<text class="lab" x="{ox - 18:.1f}" y="{bar_y - 8}" text-anchor="end">'
                   f'{num(left_out)} cancelled or diverted</text>')
    end_completed = spans.get("late", spans.get("on", (0, 0)))[1]
    end_all = xpos - gap

    def bracket(x0, x1, yb, text, strong):
        cls = "bracket strong" if strong else "bracket"
        return (f'<path class="{cls}" d="M{x0 + 1:.1f},{yb - 6}V{yb}H{x1 - 1:.1f}V{yb - 6}"/>'
                f'<text class="{"lab" if strong else "tk"}" x="{x0:.1f}" y="{yb + 17}">{esc(text)}</text>')

    completed = on_time + late
    out.append(bracket(L, end_completed, bar_y + bar_h + 16,
                       f"Completed: {num(completed)} flights"
                       + (". The dashboard divides by this" if cause == "completed" else ""),
                       cause == "completed"))
    out.append(bracket(L, end_all, bar_y + bar_h + 62,
                       f"Scheduled: {num(total)} flights. The agreed definition divides by this",
                       cause == "scheduled"))
    out.append("</svg>")
    return "".join(out)
