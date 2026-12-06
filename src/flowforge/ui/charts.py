"""Plotly figures for the app. Pure functions: data in, ``go.Figure`` out.

Accessibility: nothing relies on colour alone (labels, dashes, markers), every figure has a
title and axis titles, and ``*_alt_text`` helpers return a textual summary that the pages show
next to the figure together with the underlying data table.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

import pandas as pd
import plotly.graph_objects as go

from flowforge.core.schemas import FlowForgeDataset
from flowforge.geometry.layout import layout_slots
from flowforge.ui.theme import Theme, load_theme

_DEPT_ID = re.compile(r"\bD\d+\b")


def style_figure(fig: go.Figure, th: Theme, height: int | None = None) -> go.Figure:
    """Apply the shared chart style: serif left-aligned title, mono ticks, rows-only grid."""
    axis = {
        "linecolor": th.context,
        "tickcolor": th.context,
        "ticks": "outside",
        "tickfont": {"family": th.font_mono, "size": 11, "color": th.muted},
        "title": {"font": {"family": th.font_family, "size": 12, "color": th.muted}},
    }
    fig.update_layout(
        font={"family": th.font_family, "size": 13, "color": th.text},
        paper_bgcolor=th.background,
        plot_bgcolor=th.background,
        title={
            "x": 0,
            "xref": "paper",
            "xanchor": "left",
            "font": {"family": th.font_serif, "size": 16, "color": th.primary},
        },
        legend={
            "orientation": "h",
            "x": 1,
            "xanchor": "right",
            "y": 1.04,
            "yanchor": "bottom",
            "font": {"size": 12, "color": th.muted},
        },
        hoverlabel={"font": {"family": th.font_family}},
        margin={"l": 60, "r": 20, "t": 80, "b": 55},
    )
    fig.update_xaxes(showgrid=False, zeroline=False, **axis)
    fig.update_yaxes(
        showgrid=True, gridcolor=th.grid, zeroline=True, zerolinecolor=th.context, **axis
    )
    _wrap_title(fig)
    if height:
        fig.update_layout(height=height)
    return fig


def _wrap_title(fig: go.Figure, limit: int = 46) -> None:
    """Break a long title in two lines at the space nearest its middle (plotly does not wrap)."""
    text = fig.layout.title.text
    if not text or "<br>" in text or len(text) <= limit:
        return
    spaces = [i for i, ch in enumerate(text) if ch == " "]
    if not spaces:
        return
    cut = min(spaces, key=lambda i: abs(i - len(text) / 2))
    fig.update_layout(title_text=text[:cut] + "<br>" + text[cut + 1 :])


def departments_in_messages(messages: Iterable[str]) -> set[str]:
    """Department ids mentioned in validation messages (to outline violations in the plan)."""
    return {m for msg in messages for m in _DEPT_ID.findall(msg)}


def layout_figure(
    ds: FlowForgeDataset,
    layout_id: str,
    *,
    baseline_layout_id: str | None = None,
    flows: pd.DataFrame | None = None,
    violations: Iterable[str] = (),
    title: str | None = None,
    theme: Theme | None = None,
    height: int = 520,
) -> go.Figure:
    """2D plan: corridors, obstacles, departments, access points, flows and violations.

    ``flows`` has columns ``from_id``, ``to_id``, ``units_per_day`` (line width follows the flow).
    Departments that moved with respect to ``baseline_layout_id`` are labelled ``(moved)``.
    """
    th = theme or load_theme()
    placed = layout_slots(ds, layout_id)
    base = layout_slots(ds, baseline_layout_id) if baseline_layout_id else {}
    bad = set(violations)
    dept = {d.department_id: d for d in ds.departments}
    fig = go.Figure()
    p = ds.plant
    shapes: list[dict[str, object]] = [
        {
            "type": "rect",
            "x0": 0,
            "y0": 0,
            "x1": p.width_m,
            "y1": p.height_m,
            "line": {"color": th.text, "width": 2},
            "fillcolor": "rgba(0,0,0,0)",
            "layer": "below",
        }
    ]
    for c in p.corridors:
        shapes.append(
            {
                "type": "rect",
                "x0": c.x_m,
                "y0": c.y_m,
                "x1": c.x2_m,
                "y1": c.y2_m,
                "line": {"width": 0},
                "fillcolor": th.grid,
                "layer": "below",
            }
        )
    for o in p.obstacles:
        shapes.append(
            {
                "type": "rect",
                "x0": o.x_m,
                "y0": o.y_m,
                "x1": o.x2_m,
                "y1": o.y2_m,
                "line": {"color": th.border_strong, "width": 1, "dash": "dot"},
                "fillcolor": th.context,
            }
        )
    occupied = {s.slot_id for s in placed.values()}
    for s in ds.slots:
        if s.slot_id not in occupied:
            shapes.append(
                {
                    "type": "rect",
                    "layer": "below",
                    "x0": s.x_m,
                    "y0": s.y_m,
                    "x1": s.x_m + s.width_m,
                    "y1": s.y_m + s.height_m,
                    "line": {"color": th.context, "width": 1, "dash": "dash"},
                    "fillcolor": "rgba(0,0,0,0)",
                }
            )
    xs: list[float] = []
    ys: list[float] = []
    texts: list[str] = []
    text_colors: list[str] = []
    hover: list[str] = []
    for did, s in sorted(placed.items()):
        moved = bool(base) and base[did].slot_id != s.slot_id
        fixed = dept[did].fixed
        fill = th.grid if fixed else (th.primary if moved else th.background)
        broken = did in bad
        shapes.append(
            {
                "type": "rect",
                "layer": "below",
                "x0": s.x_m,
                "y0": s.y_m,
                "x1": s.x_m + s.width_m,
                "y1": s.y_m + s.height_m,
                "line": {
                    "color": th.unfavorable
                    if broken
                    else (th.primary if moved else th.border_strong),
                    "width": 4 if broken else 1,
                    "dash": "solid",
                },
                "fillcolor": fill,
            }
        )
        tag = " (moved)" if moved else (" (fixed)" if fixed else "")
        tag += " [violation]" if broken else ""
        xs.append(s.x_m + s.width_m / 2)
        ys.append(s.y_m + s.height_m / 2)
        texts.append(f"{did}<br>{tag.strip()}" if tag.strip() else did)
        text_colors.append(th.unfavorable if broken else (th.background if moved else th.text))
        hover.append(
            f"{did} {dept[did].name}<br>slot {s.slot_id}<br>"
            f"{s.width_m:.0f} x {s.height_m:.0f} m = {dept[did].area_m2:.0f} m2{tag}"
        )
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="text",
            text=texts,
            textfont={"color": text_colors, "size": 10, "family": th.font_family},
            hovertext=hover,
            hoverinfo="text",
            name="Departments",
            showlegend=False,
        )
    )
    ax = [placed[d].access_x_m for d in sorted(placed)]
    ay = [placed[d].access_y_m for d in sorted(placed)]
    fig.add_trace(
        go.Scatter(
            x=ax,
            y=ay,
            mode="markers",
            marker={"symbol": "diamond", "size": 8, "color": th.text},
            hovertext=[f"access point of {d}" for d in sorted(placed)],
            hoverinfo="text",
            name="Access points",
        )
    )
    if flows is not None and len(flows):
        top = float(flows["units_per_day"].astype(float).max())
        for r in flows.to_dict("records"):
            a, b = placed.get(str(r["from_id"])), placed.get(str(r["to_id"]))
            if a is None or b is None:
                continue
            units = float(r["units_per_day"])
            width = 1.0 + 5.0 * units / top
            fig.add_trace(
                go.Scatter(
                    x=[a.access_x_m, b.access_x_m],
                    y=[a.access_y_m, b.access_y_m],
                    mode="lines",
                    line={"color": th.border_strong, "width": width},
                    opacity=0.7,
                    hovertext=f"{r['from_id']} to {r['to_id']}: {units:.0f} units/day",
                    hoverinfo="text",
                    showlegend=False,
                )
            )
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines",
                line={"color": th.border_strong, "width": 3},
                name="Material flow (width = units/day)",
            )
        )
    fig.update_layout(
        title=title or f"Layout {layout_id}",
        shapes=shapes,
        xaxis={"title": "x (m)", "range": [-2, p.width_m + 2], "constrain": "domain"},
        yaxis={
            "title": "y (m)",
            "range": [-2, p.height_m + 2],
            "scaleanchor": "x",
            "constrain": "domain",
        },
        height=height,
        margin={"l": 40, "r": 10, "t": 50, "b": 40},
        legend={"orientation": "h", "y": -0.15},
    )
    style_figure(fig, th)
    fig.update_layout(
        margin={"l": 50, "r": 20, "t": 70, "b": 80},
        legend={"orientation": "h", "x": 0, "xanchor": "left", "y": -0.14, "yanchor": "top"},
    )
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(showgrid=False, zeroline=False)
    return fig


def layout_alt_text(
    ds: FlowForgeDataset, layout_id: str, baseline_layout_id: str | None, violations: set[str]
) -> str:
    placed = layout_slots(ds, layout_id)
    base = layout_slots(ds, baseline_layout_id) if baseline_layout_id else {}
    moved = sorted(d for d, s in placed.items() if base and base[d].slot_id != s.slot_id)
    return (
        f"Plan of layout {layout_id} on a {ds.plant.width_m:.0f} x {ds.plant.height_m:.0f} m "
        f"plant with {len(placed)} departments. Relocated departments: "
        f"{', '.join(moved) if moved else 'none'}. Constraint violations: "
        f"{', '.join(sorted(violations)) if violations else 'none'}."
    )


def scenario_cost_figure(scenarios: pd.DataFrame, theme: Theme | None = None) -> go.Figure:
    th = theme or load_theme()
    colors = [th.primary if bool(s) else th.context for s in scenarios["selected"]]
    labels = [
        f"{c:,.1f}" + (" (selected)" if bool(s) else "")
        for c, s in zip(scenarios["handling_cost_per_day"], scenarios["selected"], strict=True)
    ]
    fig = go.Figure(
        go.Bar(
            x=scenarios["scenario_id"],
            y=scenarios["handling_cost_per_day"],
            marker_color=colors,
            text=labels,
            textposition="outside",
        )
    )
    fig.update_layout(
        title="Planned handling cost per day by scenario (synthetic data)",
        xaxis_title="Scenario",
        yaxis_title="Handling cost (currency/day)",
        showlegend=False,
    )
    fig.update_traces(textfont={"family": th.font_mono, "size": 11, "color": th.muted})
    return style_figure(fig, th, 420)


def frontier_figure(scenarios: pd.DataFrame, theme: Theme | None = None) -> go.Figure:
    """Relocation/cost frontier: area moved vs planned cost for every scenario."""
    th = theme or load_theme()
    fig = go.Figure(
        go.Scatter(
            x=scenarios["relocated_area_m2"],
            y=scenarios["handling_cost_per_day"],
            mode="markers+text",
            text=scenarios["scenario_id"],
            textposition="top center",
            marker={
                "size": [18 if bool(s) else 10 for s in scenarios["selected"]],
                "symbol": ["star" if bool(s) else "circle" for s in scenarios["selected"]],
                "color": [th.primary if bool(s) else th.sage for s in scenarios["selected"]],
            },
        )
    )
    fig.update_layout(
        title="Relocation / cost frontier (star = selected S3 point)",
        xaxis_title="Relocated floor area (m2)",
        yaxis_title="Planned handling cost (currency/day)",
        showlegend=False,
    )
    fig.update_traces(textfont={"family": th.font_mono, "size": 11, "color": th.muted})
    return style_figure(fig, th, 420)


def payback_figure(fin: pd.DataFrame, theme: Theme | None = None) -> go.Figure:
    """Investment against planned saving per year for every scenario with a relocation."""
    th = theme or load_theme()
    d = fin[fin["departments_moved"] > 0]
    fig = go.Figure()
    fig.add_bar(
        x=d["scenario_id"],
        y=d["investment"],
        name="Investment (one-off)",
        marker_color=th.sage,
    )
    fig.add_bar(
        x=d["scenario_id"],
        y=d["saving_per_year"],
        name="Planned saving per year",
        marker_color=th.primary,
    )
    fig.update_layout(
        title="Investment and annual saving by scenario (payback = investment / saving)",
        xaxis_title="Scenario",
        yaxis_title="Currency (investment) and currency/year (saving)",
        barmode="group",
    )
    return style_figure(fig, th, 400)


def ci_figure(
    summary: pd.DataFrame, metric: str, unit: str, theme: Theme | None = None
) -> go.Figure:
    """Mean with confidence interval per scenario for one simulation metric."""
    th = theme or load_theme()
    d = summary[summary["metric"] == metric].sort_values("scenario_id")
    fig = go.Figure(
        go.Scatter(
            x=d["scenario_id"],
            y=d["mean"],
            mode="markers",
            marker={"size": 10, "color": th.primary},
            error_y={
                "color": th.border_strong,
                "type": "data",
                "symmetric": False,
                "array": (d["ci_high"] - d["mean"]).tolist(),
                "arrayminus": (d["mean"] - d["ci_low"]).tolist(),
            },
        )
    )
    fig.update_layout(
        title=f"{metric}: mean and confidence interval",
        xaxis_title="Scenario",
        yaxis_title=f"{metric} ({unit})",
        showlegend=False,
    )
    return style_figure(fig, th, 400)


def paired_figure(paired: pd.DataFrame, metric: str, theme: Theme | None = None) -> go.Figure:
    """Paired difference vs the reference scenario, with interval; zero line shown."""
    th = theme or load_theme()
    d = paired[paired["metric"] == metric].sort_values("scenario_id")
    colors = [th.primary if bool(x) else th.context for x in d["ci_excludes_zero"]]
    fig = go.Figure(
        go.Scatter(
            x=d["scenario_id"],
            y=d["mean_diff"],
            mode="markers",
            marker={
                "size": 10,
                "color": colors,
                "symbol": ["diamond" if bool(x) else "circle" for x in d["ci_excludes_zero"]],
            },
            error_y={
                "type": "data",
                "symmetric": False,
                "array": (d["ci_high"] - d["mean_diff"]).tolist(),
                "arrayminus": (d["mean_diff"] - d["ci_low"]).tolist(),
            },
        )
    )
    ref = str(d["reference"].iloc[0]) if len(d) else "reference"
    fig.add_hline(y=0, line_dash="dash", line_color=th.border_strong)
    fig.update_layout(
        title=f"{metric}: difference vs {ref} (diamond = interval excludes 0)",
        xaxis_title="Scenario",
        yaxis_title=f"difference in {metric}",
        showlegend=False,
    )
    return style_figure(fig, th, 400)


def from_to_figure(frame: pd.DataFrame, title: str, theme: Theme | None = None) -> go.Figure:
    th = theme or load_theme()
    fig = go.Figure(
        go.Heatmap(
            z=frame.to_numpy(),
            x=list(frame.columns),
            y=list(frame.index),
            colorscale=[[i / (len(th.sequential) - 1), c] for i, c in enumerate(th.sequential)],
            colorbar={"title": "per day"},
            hovertemplate="from %{y} to %{x}: %{z:.1f}<extra></extra>",
        )
    )
    fig.update_layout(title=title, xaxis_title="To", yaxis_title="From", yaxis_autorange="reversed")
    style_figure(fig, th, 480)
    fig.update_yaxes(showgrid=False, zeroline=False)
    return fig


def utilization_figure(load: pd.DataFrame, theme: Theme | None = None) -> go.Figure:
    """Offered load vs simulated utilization per department (columns: department_id, ...)."""
    th = theme or load_theme()
    fig = go.Figure()
    fig.add_bar(
        x=load["department_id"], y=load["offered_load"], name="Offered load", marker_color=th.sage
    )
    fig.add_bar(
        x=load["department_id"],
        y=load["machine_utilization"],
        name="Simulated utilization",
        marker_color=th.primary,
    )
    fig.add_hline(
        y=1.0,
        line_dash="dash",
        line_color=th.unfavorable,
        annotation_text="capacity",
        annotation_font_color=th.unfavorable,
    )
    fig.update_layout(
        title="Offered load and simulated machine utilization (as-is layout)",
        xaxis_title="Department",
        yaxis_title="fraction of capacity",
        barmode="group",
    )
    return style_figure(fig, th, 420)
