"""Small deterministic SVG renderer. Positions come only from measured values."""
import math
from xml.etree.ElementTree import Element, SubElement, tostring
import textwrap

INK, GREY, GRID = "#142d40", "#43586a", "#d9e2e7"
BLUE, ORANGE = "#006c9e", "#bd501f"
COLORS = [BLUE, ORANGE, "#00846c", "#7849a1", "#b12e66", "#6e750b", "#44569e", "#995e12"]


def axis(values, integer=False):
    values = [x for x in values if x is not None] or [0, 1]
    lo, hi = min(values), max(values)
    if hi == lo:
        pad = 1 if integer else max(.1, abs(lo)*.05)
        lo, hi = lo-pad, hi+pad
    scale = (hi-lo)/5
    decade = 10**math.floor(math.log10(scale))
    step = next(m*decade for m in (1, 2, 2.5, 5, 10) if m*decade >= scale)
    if integer:
        step = max(1, math.ceil(step))
    a, b = math.floor(lo/step), math.ceil(hi/step)
    return a*step, b*step, [i*step for i in range(a, b+1)]


def draw(data, metrics, meta, title):
    targets = meta["target_cycles"]
    width = meta["width_mm"]
    title_lines = textwrap.wrap(title, 58) or [""]
    top = 144 + 25*((len(targets)-1)//5) + 30*(len(title_lines)-1)
    missing = [str(n) for n in targets if n not in data or not any(any(a["points"]) for a in data[n].values())]
    note = []
    if missing:
        note += textwrap.wrap("No profile for cycle " + ", ".join(missing), 75)
    if any(None in r.values() for r in metrics) or any(b["cycle"] > a["cycle"]+1 for a,b in zip(metrics,metrics[1:])):
        note.append("Gaps indicate missing cycles or unavailable values.")
    height = top + 935 + len(note)*22
    root = Element("svg", xmlns="http://www.w3.org/2000/svg", width=f"{width:g}mm",
                   height=f"{width*height/800:.7g}mm", viewBox=f"0 0 800 {height}",
                   role="img", style="font-family:Arial,Helvetica,sans-serif")
    SubElement(root, "title").text = title
    SubElement(root, "desc").text = ("Specific capacities in mAh/g, voltage in V. "+meta["ce_definition"])
    SubElement(root, "rect", width="800", height=str(height), fill="white")

    def label(x, y, msg, size=16, anchor="start", color=INK, bold=False, rot=0):
        t = SubElement(root, "text", x=str(x), y=str(y), fill=color,
                       **{"font-size": str(size), "text-anchor": anchor, "font-weight": "bold" if bold else "normal"})
        if rot:
            t.set("transform", f"rotate({rot} {x} {y})")
        t.text = str(msg)

    def line(x0, y0, x1, y1, c=GRID, w=1, style=""):
        el = SubElement(root, "line", x1=str(x0), x2=str(x1), y1=str(y0), y2=str(y1),
                        stroke=c, **{"stroke-width": str(w)})
        if style:
            el.set("stroke-dasharray", style)

    def key(x, y, text, color, dash=""):
        line(x, y-5, x+28, y-5, color, 3, dash)
        label(x+36, y, text, 16)

    def panel(y, h, code, name, xt, yt, xs, ys, integer=False):
        left, right = 110, 766
        x0, x1, ticks = axis(xs, integer)
        y0, y1, yticks = axis(ys)
        X = lambda v: left + (v-x0)*(right-left)/(x1-x0)
        Y = lambda v: y + h - (v-y0)*h/(y1-y0)
        label(24, y-20, code, 19, color=BLUE, bold=True)
        label(58, y-20, name, 19, bold=True)
        for v in ticks:
            line(X(v), y+h, X(v), y+h+6, GREY)
            label(X(v), y+h+25, f"{v:g}", 15, "middle", GREY)
        for v in yticks:
            line(left, Y(v), right, Y(v))
            label(left-10, Y(v)+5, f"{v:.7g}", 15, "end", GREY)
        line(left, y, left, y+h, INK, 1.5)
        line(left, y+h, right, y+h, INK, 1.5)
        label((left+right)/2, y+h+51, xt, 17, "middle")
        label(25, y+h/2, yt, 17, "middle", rot=-90)

        def series(name, points, color, dashed=False, dense=False):
            group = SubElement(root, "g", id=name)
            segment = []

            def flush():
                if not segment:
                    return
                coords = [(X(x), Y(y)) for x,y in segment]
                if len(coords) > 1:
                    p = SubElement(group, "polyline", fill="none", stroke=color, points=" ".join(f"{x:.4f},{y:.4f}" for x,y in coords),
                                   **{"stroke-width": "2.5", "stroke-linejoin":"round"})
                    if dashed:
                        p.set("stroke-dasharray", "8 5")
                if len(coords) == 1 or not dense:
                    for (x,y), (vx,vy) in zip(coords, segment):
                        attr = dict(stroke=color, fill="white" if dashed else color, **{"stroke-width": "1.6"})
                        if dashed:
                            marker = SubElement(group, "rect", x=str(x-3.5), y=str(y-3.5), width="7", height="7", **attr)
                        else:
                            marker = SubElement(group, "circle", cx=str(x), cy=str(y), r="3", **attr)
                        SubElement(marker, "title").text = f"{vx:g}, {vy:.7g}"
                segment.clear()

            for p in points:
                if p is None:
                    flush()
                else:
                    segment.append(p)
            flush()
        return series

    for i, row in enumerate(title_lines):
        label(24, 36+i*30, row, 23, bold=True)
    label(25, 63+i*30, f"Active mass  {meta['mass_g']*1000:.6g} mg   /   Capacity normalized to active material", 16, color=GREY)
    for j, n in enumerate(targets):
        if str(n) in missing:
            label(65+142*(j%5), 93+i*30+25*(j//5), f"Cycle {n} (N/A)", 15, color=GREY)
        else:
            key(65+142*(j%5), 93+i*30+25*(j//5), f"Cycle {n}", COLORS[j%len(COLORS)])
    points = [p for n in targets if n in data for a in data[n].values() for p in a["points"] if p]
    series = panel(top, 235, "A", "Voltage profiles", "Specific capacity (mAh/g)", "Voltage (V)",
                   [0]+[p[0] for p in points], [p[1] for p in points])
    key(480, top-20, "Charge", INK)
    key(615, top-20, "Discharge", INK, "8 5")
    for j, n in enumerate(targets):
        for s, a in data.get(n, {}).items():
            series(f"profile-{n}-{s}", a["points"], COLORS[j%len(COLORS)], s=="discharge", True)

    def metric_points(k):
        pp = []
        last = None
        for r in metrics:
            n = r["cycle"]
            if last is not None and n != last+1:
                pp.append(None)
            pp.append(None if r[k] is None else (n,r[k]))
            last = n
        return pp

    nums = [r["cycle"] for r in metrics]
    selected = meta["capacity_series"]
    keys = [s for s in ("charge", "discharge") if selected in (s, "both")]
    y = top+350
    series = panel(y, 174, "B", "Cycling capacity", "Cycle number", "Specific capacity (mAh/g)", nums,
                   [r[k+"_mAh_g"] for r in metrics for k in keys], True)
    for k in keys:
        d = k == "discharge"
        c = ORANGE if d else BLUE
        key(615 if d else 480, y-20, k.title(), c, "8 5" if d else "")
        series(k, metric_points(k+"_mAh_g"), c, d, len(metrics)>150)
    y += 289
    series = panel(y, 159, "C", "Retention and efficiency", "Cycle number", "Ratio (%)", nums,
                   [r[k] for r in metrics for k in ("retention_pct", "ce_pct")], True)
    key(433, y-20, "Retention", "#00785f")
    key(600, y-20, "CE", "#823f93", "8 5")
    series("retention", metric_points("retention_pct"), "#00785f", False, len(metrics)>150)
    series("efficiency", metric_points("ce_pct"), "#823f93", True, len(metrics)>150)
    base = meta["reference_cycle"]
    ref = meta["reference_mAh_g"]
    value = f"{ref:.7g} mAh/g" if ref else "unavailable"
    line(25, top+866, 770, top+866)
    label(25, top+891, f"Retention = {meta['retention_capacity']} capacity / cycle {base} value ({value}) × 100%", 16)
    label(25, top+914, "Coulombic efficiency (CE) = "+meta["ce_definition"], 16)
    for i, msg in enumerate(note):
        label(25, top+936+i*22, msg, 15, color=GREY)
    return tostring(root, encoding="unicode")
