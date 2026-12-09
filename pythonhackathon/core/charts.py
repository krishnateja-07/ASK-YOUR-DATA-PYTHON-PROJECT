"""
Pure-Python Chart Data & SVG Generator
Computes exact aggregated chart series, histogram bins, and linear regression lines
in pure Python, returning BOTH:
  - chart_spec: JSON spec for crisp interactive Chart.js rendering in the browser
  - svg_b64: Crisp base64-encoded SVG fallback/export image (zero matplotlib bloat)
Supported chart types: bar, line, pie, histogram, scatter
"""

from __future__ import annotations

import base64
import html
import math
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from core.dataset import Dataset

PALETTE = [
    "#38bdf8",  # sky cyan
    "#818cf8",  # indigo
    "#34d399",  # emerald
    "#fb923c",  # amber/orange
    "#f472b6",  # rose
    "#a78bfa",  # violet
    "#2dd4bf",  # teal
    "#facc15",  # gold
]

MAX_BAR_CATEGORIES = 18
MAX_PIE_SLICES = 10
MAX_LINE_POINTS = 250
MAX_SCATTER_POINTS = 600


def _resolve_axes(
    dataset: Dataset,
    chart_type: str,
    x_col: Optional[str],
    y_col: Optional[str],
    cols: List[str],
) -> Tuple[Optional[str], Optional[str]]:
    num_cols = dataset.numeric_columns()
    cat_cols = dataset.categorical_columns()
    dt_cols = dataset.datetime_columns()

    if x_col and x_col not in dataset.columns:
        x_col = None
    if y_col and y_col not in dataset.columns:
        y_col = None

    for c in cols:
        if c in dataset.columns:
            if x_col is None:
                x_col = c
            elif y_col is None and c != x_col:
                y_col = c

    if chart_type == "histogram":
        if x_col is None:
            x_col = num_cols[0] if num_cols else (cat_cols[0] if cat_cols else dataset.columns[0])
        return x_col, None

    if chart_type == "scatter":
        if x_col is None or x_col not in num_cols:
            x_col = num_cols[0] if num_cols else None
        if y_col is None or y_col not in num_cols or y_col == x_col:
            y_col = next((c for c in num_cols if c != x_col), x_col)
        return x_col, y_col

    if chart_type == "line":
        if x_col is None:
            x_col = dt_cols[0] if dt_cols else (cat_cols[0] if cat_cols else dataset.columns[0])
        if y_col is None or y_col == x_col:
            y_col = num_cols[0] if num_cols else None
        return x_col, y_col

    # Bar / Pie
    # Prefer categorical/datetime on X and numeric on Y if user said "plot revenue by region"
    if x_col in num_cols and y_col in (cat_cols + dt_cols):
        x_col, y_col = y_col, x_col
    if x_col is None:
        x_col = cat_cols[0] if cat_cols else (dt_cols[0] if dt_cols else dataset.columns[0])
    if y_col is None:
        y_col = next((c for c in num_cols if c != x_col), None)
    elif y_col == x_col and x_col in num_cols and cat_cols:
        x_col = cat_cols[0]
    return x_col, y_col


def generate_chart(
    plan: Dict[str, Any],
    dataset: Dataset,
    rows_override: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[Dict[str, Any], str, str]:
    """
    Build chart specification + base64 SVG image + pandas-equivalent work_shown string.
    Returns (chart_spec, svg_base64, work_shown).
    """
    chart_type = (plan.get("chart_type") or "bar").lower()
    if chart_type == "doughnut":
        chart_type = "pie"
    x_col, y_col = _resolve_axes(
        dataset,
        chart_type,
        plan.get("x_col"),
        plan.get("y_col"),
        plan.get("columns") or [],
    )
    agg_func = (plan.get("agg_func") or "sum").lower()
    rows = rows_override if rows_override is not None else dataset.rows

    if chart_type == "line":
        spec, work = _build_line(dataset, rows, x_col, y_col, agg_func)
    elif chart_type == "pie":
        spec, work = _build_pie(dataset, rows, x_col, y_col, agg_func)
    elif chart_type == "histogram":
        spec, work = _build_histogram(dataset, rows, x_col)
    elif chart_type == "scatter":
        spec, work = _build_scatter(dataset, rows, x_col, y_col)
    else:
        spec, work = _build_bar(dataset, rows, x_col, y_col, agg_func)

    svg_str = _render_svg(spec)
    svg_b64 = base64.b64encode(svg_str.encode("utf-8")).decode("utf-8")
    return spec, svg_b64, work


def _agg_values(vals: List[float], func: str) -> float:
    if not vals:
        return 0.0
    if func in ("mean", "avg"):
        return sum(vals) / len(vals)
    if func == "min":
        return min(vals)
    if func == "max":
        return max(vals)
    if func == "count":
        return float(len(vals))
    return sum(vals)


def _build_bar(
    dataset: Dataset,
    rows: List[Dict[str, Any]],
    x_col: Optional[str],
    y_col: Optional[str],
    agg_func: str,
) -> Tuple[Dict[str, Any], str]:
    if x_col and y_col and dataset.dtypes.get(y_col) in ("integer", "float"):
        buckets: Dict[str, List[float]] = defaultdict(list)
        for r in rows:
            xv = r.get(x_col)
            yv = r.get(y_col)
            if xv is not None and yv is not None:
                buckets[str(xv)].append(float(yv))
        agg_pairs = [(k, round(_agg_values(v, agg_func), 2)) for k, v in buckets.items()]
        agg_pairs.sort(key=lambda item: item[1], reverse=True)
        agg_pairs = agg_pairs[:MAX_BAR_CATEGORIES]
        label = f"{agg_func.upper()}({y_col})" if agg_func != "sum" else y_col
        return (
            {
                "type": "bar",
                "title": f"{label} by {x_col}",
                "x_label": x_col,
                "y_label": label,
                "labels": [p[0] for p in agg_pairs],
                "datasets": [{"label": label, "data": [p[1] for p in agg_pairs]}],
            },
            f"df.groupby('{x_col}')['{y_col}'].{agg_func}().sort_values(ascending=False).head({MAX_BAR_CATEGORIES})",
        )

    if x_col:
        counts = Counter(str(r[x_col]) for r in rows if r.get(x_col) is not None)
        top = counts.most_common(MAX_BAR_CATEGORIES)
        return (
            {
                "type": "bar",
                "title": f"Count by {x_col}",
                "x_label": x_col,
                "y_label": "Count",
                "labels": [k for k, _ in top],
                "datasets": [{"label": "Count", "data": [c for _, c in top]}],
            },
            f"df['{x_col}'].value_counts().head({MAX_BAR_CATEGORIES})",
        )

    return {"type": "bar", "title": "No chart data", "labels": [], "datasets": []}, "# No axes resolved"


def _build_line(
    dataset: Dataset,
    rows: List[Dict[str, Any]],
    x_col: Optional[str],
    y_col: Optional[str],
    agg_func: str,
) -> Tuple[Dict[str, Any], str]:
    if x_col and y_col and dataset.dtypes.get(y_col) in ("integer", "float"):
        # Group by month if date column has many points, else exact x value
        is_date = dataset.dtypes.get(x_col) == "datetime"
        buckets: Dict[str, List[float]] = defaultdict(list)
        for r in rows:
            xv = r.get(x_col)
            yv = r.get(y_col)
            if xv is not None and yv is not None:
                key = str(xv)[:7] if is_date and len({str(rr.get(x_col)) for rr in rows if rr.get(x_col)}) > 35 else str(xv)
                buckets[key].append(float(yv))

        ordered_keys = sorted(buckets.keys())[:MAX_LINE_POINTS]
        vals = [round(_agg_values(buckets[k], agg_func), 2) for k in ordered_keys]
        label = f"{agg_func.upper()}({y_col})" if agg_func != "sum" else y_col
        return (
            {
                "type": "line",
                "title": f"{label} over {x_col}",
                "x_label": x_col,
                "y_label": label,
                "labels": ordered_keys,
                "datasets": [{"label": label, "data": vals}],
            },
            f"df.groupby('{x_col}')['{y_col}'].{agg_func}().sort_index()",
        )

    return _build_bar(dataset, rows, x_col, y_col, agg_func)


def _build_pie(
    dataset: Dataset,
    rows: List[Dict[str, Any]],
    x_col: Optional[str],
    y_col: Optional[str],
    agg_func: str,
) -> Tuple[Dict[str, Any], str]:
    if x_col and y_col and dataset.dtypes.get(y_col) in ("integer", "float"):
        buckets: Dict[str, List[float]] = defaultdict(list)
        for r in rows:
            xv = r.get(x_col)
            yv = r.get(y_col)
            if xv is not None and yv is not None:
                buckets[str(xv)].append(float(yv))
        pairs = [(k, round(_agg_values(v, agg_func), 2)) for k, v in buckets.items()]
        pairs = [p for p in pairs if p[1] > 0]
        pairs.sort(key=lambda item: item[1], reverse=True)
        pairs = pairs[:MAX_PIE_SLICES]
        return (
            {
                "type": "doughnut",
                "title": f"{y_col} share by {x_col}",
                "labels": [p[0] for p in pairs],
                "datasets": [{"label": y_col, "data": [p[1] for p in pairs]}],
            },
            f"df.groupby('{x_col}')['{y_col}'].{agg_func}().head({MAX_PIE_SLICES})",
        )

    if x_col:
        counts = Counter(str(r[x_col]) for r in rows if r.get(x_col) is not None)
        top = counts.most_common(MAX_PIE_SLICES)
        return (
            {
                "type": "doughnut",
                "title": f"Distribution of {x_col}",
                "labels": [k for k, _ in top],
                "datasets": [{"label": "Count", "data": [c for _, c in top]}],
            },
            f"df['{x_col}'].value_counts().head({MAX_PIE_SLICES})",
        )

    return {"type": "doughnut", "title": "No chart data", "labels": [], "datasets": []}, "# No axes resolved"


def _build_histogram(
    dataset: Dataset,
    rows: List[Dict[str, Any]],
    x_col: Optional[str],
) -> Tuple[Dict[str, Any], str]:
    if not x_col:
        return {"type": "bar", "title": "No column", "labels": [], "datasets": []}, "# No column"

    if dataset.dtypes.get(x_col) in ("integer", "float"):
        vals = [float(r[x_col]) for r in rows if r.get(x_col) is not None]
        if not vals:
            return {"type": "bar", "title": f"No numeric data in {x_col}", "labels": [], "datasets": []}, "# Empty"
        lo, hi = min(vals), max(vals)
        if math.isclose(lo, hi):
            return (
                {
                    "type": "bar",
                    "title": f"Distribution of {x_col}",
                    "x_label": x_col,
                    "y_label": "Frequency",
                    "labels": [f"{lo:.2f}"],
                    "datasets": [{"label": "Frequency", "data": [len(vals)]}],
                },
                f"df['{x_col}'].hist(bins=1)",
            )
        n_bins = min(16, max(6, int(math.sqrt(len(vals)))))
        width = (hi - lo) / n_bins
        counts = [0] * n_bins
        for v in vals:
            idx = min(n_bins - 1, int((v - lo) / width))
            counts[idx] += 1
        labels = [f"{lo + i * width:,.1f}–{lo + (i + 1) * width:,.1f}" for i in range(n_bins)]
        return (
            {
                "type": "bar",
                "title": f"Distribution of {x_col}",
                "x_label": x_col,
                "y_label": "Frequency",
                "labels": labels,
                "datasets": [{"label": "Frequency", "data": counts}],
            },
            f"df['{x_col}'].hist(bins={n_bins})",
        )

    counts = Counter(str(r[x_col]) for r in rows if r.get(x_col) is not None).most_common(MAX_BAR_CATEGORIES)
    return (
        {
            "type": "bar",
            "title": f"Frequency of {x_col}",
            "x_label": x_col,
            "y_label": "Count",
            "labels": [k for k, _ in counts],
            "datasets": [{"label": "Count", "data": [c for _, c in counts]}],
        },
        f"df['{x_col}'].value_counts()",
    )


def _build_scatter(
    dataset: Dataset,
    rows: List[Dict[str, Any]],
    x_col: Optional[str],
    y_col: Optional[str],
) -> Tuple[Dict[str, Any], str]:
    if not x_col or not y_col:
        return {"type": "scatter", "title": "Scatter requires two numeric columns", "points": []}, "# Insufficient columns"

    points = []
    for r in rows:
        xv = r.get(x_col)
        yv = r.get(y_col)
        if xv is not None and yv is not None:
            try:
                points.append({"x": round(float(xv), 4), "y": round(float(yv), 4)})
            except (TypeError, ValueError):
                continue
        if len(points) >= MAX_SCATTER_POINTS:
            break

    return (
        {
            "type": "scatter",
            "title": f"{y_col} vs {x_col}",
            "x_label": x_col,
            "y_label": y_col,
            "labels": [],
            "datasets": [{"label": f"{y_col} vs {x_col}", "data": points}],
        },
        f"df.plot(kind='scatter', x='{x_col}', y='{y_col}')",
    )


def _render_svg(spec: Dict[str, Any]) -> str:
    """Render a crisp, standalone SVG chart from a chart_spec (for fallback or download)."""
    w, h = 680, 340
    pad_l, pad_r, pad_t, pad_b = 64, 24, 44, 58
    pw = w - pad_l - pad_r
    ph = h - pad_t - pad_b
    title = html.escape(str(spec.get("title", "Chart")))
    ctype = spec.get("type", "bar")

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" style="background:#0f172a;font-family:Inter,system-ui,sans-serif;">',
        f'<text x="{w / 2}" y="26" fill="#e2e8f0" font-size="15" font-weight="600" text-anchor="middle">{title}</text>',
    ]

    datasets = spec.get("datasets") or []
    labels = spec.get("labels") or []
    if not datasets or (not labels and ctype != "scatter"):
        parts.append(
            f'<text x="{w / 2}" y="{h / 2}" fill="#94a3b8" font-size="13" text-anchor="middle">No data to plot</text></svg>'
        )
        return "".join(parts)

    if ctype == "scatter":
        pts = datasets[0].get("data") or []
        if not pts:
            parts.append("</svg>")
            return "".join(parts)
        xs = [p["x"] for p in pts]
        ys = [p["y"] for p in pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        dx = (max_x - min_x) or 1.0
        dy = (max_y - min_y) or 1.0
        parts.append(f'<line x1="{pad_l}" y1="{pad_t + ph}" x2="{pad_l + pw}" y2="{pad_t + ph}" stroke="#334155"/>')
        parts.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + ph}" stroke="#334155"/>')
        for p in pts[:300]:
            cx = pad_l + ((p["x"] - min_x) / dx) * pw
            cy = pad_t + ph - ((p["y"] - min_y) / dy) * ph
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" fill="#38bdf8" fill-opacity="0.72"/>')
        parts.append("</svg>")
        return "".join(parts)

    data = [float(v) for v in (datasets[0].get("data") or [])]
    if not data:
        parts.append("</svg>")
        return "".join(parts)

    if ctype in ("pie", "doughnut"):
        total = sum(max(0.0, v) for v in data) or 1.0
        cx, cy, r = w * 0.36, h * 0.54, min(pw, ph) * 0.42
        angle = -math.pi / 2
        for idx, (lbl, val) in enumerate(zip(labels, data)):
            frac = max(0.0, val) / total
            sweep = frac * 2 * math.pi
            x1 = cx + r * math.cos(angle)
            y1 = cy + r * math.sin(angle)
            x2 = cx + r * math.cos(angle + sweep)
            y2 = cy + r * math.sin(angle + sweep)
            large = 1 if sweep > math.pi else 0
            col = PALETTE[idx % len(PALETTE)]
            if frac >= 0.9999:
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{col}"/>')
            else:
                parts.append(
                    f'<path d="M {cx:.1f} {cy:.1f} L {x1:.1f} {y1:.1f} A {r:.1f} {r:.1f} 0 {large} 1 {x2:.1f} {y2:.1f} Z" fill="{col}" stroke="#0f172a" stroke-width="1.5"/>'
                )
            ly = 68 + idx * 22
            if ly < h - 20:
                short_lbl = html.escape(str(lbl)[:18])
                parts.append(f'<rect x="{w * 0.65}" y="{ly - 10}" width="12" height="12" rx="2" fill="{col}"/>')
                parts.append(f'<text x="{w * 0.65 + 18}" y="{ly}" fill="#cbd5e1" font-size="11">{short_lbl} ({frac * 100:.1f}%)</text>')
            angle += sweep
        parts.append("</svg>")
        return "".join(parts)

    # Bar or Line
    max_v = max(data) if max(data) > 0 else 1.0
    min_v = min(0.0, min(data))
    span = (max_v - min_v) or 1.0

    for step in range(5):
        gy = pad_t + ph - (step / 4) * ph
        gv = min_v + (step / 4) * span
        parts.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + pw}" y2="{gy:.1f}" stroke="#1e293b" stroke-dasharray="4 4"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" fill="#94a3b8" font-size="10" text-anchor="end">{gv:,.1f}</text>')

    n = len(data)
    if ctype == "line":
        coords = []
        for i, val in enumerate(data):
            px = pad_l + (i / max(1, n - 1)) * pw
            py = pad_t + ph - ((val - min_v) / span) * ph
            coords.append((px, py))
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        parts.append(f'<polyline fill="none" stroke="#38bdf8" stroke-width="2.5" points="{poly}"/>')
        for px, py in coords[:60]:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="#38bdf8"/>')
    else:
        slot = pw / max(1, n)
        bw = max(6.0, slot * 0.66)
        for i, (lbl, val) in enumerate(zip(labels, data)):
            bx = pad_l + i * slot + (slot - bw) / 2
            bh = ((val - min_v) / span) * ph
            by = pad_t + ph - bh
            col = PALETTE[i % len(PALETTE)]
            parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{max(1.0, bh):.1f}" rx="3" fill="{col}"/>')
            if n <= 12:
                short_lbl = html.escape(str(lbl)[:10])
                parts.append(f'<text x="{bx + bw / 2:.1f}" y="{pad_t + ph + 16}" fill="#94a3b8" font-size="10" text-anchor="middle">{short_lbl}</text>')

    parts.append("</svg>")
    return "".join(parts)
