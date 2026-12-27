"""Plotly figure builders. One consistent theme; Indian rupee hover text; no truncated or misleading axes
(bars start at zero, confidence intervals are drawn, projections are visibly labelled)."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from . import fmt

NIGHT, DAY, FREE, CONTROL = "#4B3F9E", "#E8A33D", "#C2410C", "#2563A8"
GOOD, BAD, GREY, INK = "#2E7D5B", "#B42318", "#64748B", "#1F2430"
SURFACE = "#FFFFFF"
GRID = "#E2E8F0"
AXIS_LINE = "#CBD5E1"
ZERO_LINE = "#94A3B8"
CONNECTOR = "#CBD5E1"

FONT = dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", size=13, color=INK)


def _apply_ink_to_annotations(fig):
    if fig.layout.annotations:
        for ann in fig.layout.annotations:
            ann.font = dict(
                family=FONT["family"],
                size=ann.font.size if ann.font and ann.font.size else 13,
                color=INK,
            )


def _base(fig, title=None, height=380, legend=True):
    layout_kwargs = dict(
        template="plotly_white",
        font=FONT,
        height=height,
        margin=dict(l=16, r=16, t=56 if title else 32, b=16),
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        hoverlabel=dict(
            bgcolor=SURFACE,
            bordercolor=AXIS_LINE,
            font=dict(family=FONT["family"], size=12, color=INK),
        ),
        showlegend=legend,
    )
    if title:
        layout_kwargs["title"] = dict(
            text=title,
            x=0,
            xanchor="left",
            font=dict(family=FONT["family"], size=15, color=INK),
        )
    if legend:
        layout_kwargs["legend"] = dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            bgcolor=SURFACE,
            font=dict(family=FONT["family"], size=12, color=INK),
        )

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        showgrid=False,
        color=INK,
        linecolor=AXIS_LINE,
        tickfont=dict(family=FONT["family"], size=12, color=INK),
        title_font=dict(family=FONT["family"], size=13, color=INK),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=GRID,
        color=INK,
        linecolor=AXIS_LINE,
        zeroline=True,
        zerolinecolor=ZERO_LINE,
        tickfont=dict(family=FONT["family"], size=12, color=INK),
        title_font=dict(family=FONT["family"], size=13, color=INK),
    )
    _apply_ink_to_annotations(fig)
    return fig


def per_order_waterfall(night, day):
    """Per-order margin build-up for night and day side by side (observed)."""
    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Night order", "Day order"),
        shared_yaxes=True,
    )
    for i, (r, color) in enumerate([(night, NIGHT), (day, DAY)], 1):
        vals = [
            r.net_revenue_per_order,
            -r.rider_cost_per_order,
            -r.packaging_per_order,
            -r.fixed_store_cost_per_order,
        ]
        fig.add_trace(
            go.Waterfall(
                x=["Net revenue", "Rider cost", "Packaging", "Fixed store cost", "Contribution margin"],
                measure=["relative"] * 4 + ["total"],
                y=vals + [None],
                connector=dict(line=dict(color=CONNECTOR)),
                increasing=dict(marker=dict(color=GOOD)),
                decreasing=dict(marker=dict(color=BAD)),
                totals=dict(marker=dict(color=color)),
                text=[fmt.inr(v, 2) for v in vals] + [fmt.inr(r.contribution_margin_per_order, 2)],
                textposition="outside",
                textfont=dict(color=INK, size=11),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=i,
        )
    fig.update_yaxes(title_text="₹ per order", row=1, col=1)
    return _base(fig, "Where each order's money goes (observed, per delivered order)", 420, legend=False)


def city_margin_bars(city_night):
    d = city_night.sort_values("contribution_margin_per_order")
    fig = go.Figure(
        go.Bar(
            x=d.city,
            y=d.contribution_margin_per_order,
            marker_color=[BAD if v < 0 else GOOD for v in d.contribution_margin_per_order],
            text=[fmt.inr(v, 2) for v in d.contribution_margin_per_order],
            textposition="outside",
            textfont=dict(color=INK, size=12),
            customdata=np.column_stack(
                [d.orders, [("%.1f" % v) if v == v else "n/a" for v in d.orders_per_store_night]]
            ),
            hovertemplate=(
                "%{x}<br>Margin per order: %{text}<br>"
                "Orders: %{customdata[0]:,.0f}<br>Orders per store-night: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_yaxes(
        title_text="₹ per night order",
        range=[
            min(d.contribution_margin_per_order.min() * 1.25, -5),
            max(5, d.contribution_margin_per_order.max() * 1.25),
        ],
    )
    return _base(fig, "Night contribution margin per order, by city (observed)", 360, legend=False)


def cost_structure(buildup):
    d = buildup[buildup.period.isin(["Night", "Day"])]
    fig = go.Figure()
    for col, name, color in [
        ("rider_cost_per_order", "Rider cost (variable)", "#5B8DB8"),
        ("packaging_per_order", "Packaging (variable)", "#9DB9D3"),
        ("fixed_store_cost_per_order", "Fixed store cost", BAD),
    ]:
        fig.add_bar(
            x=d.period,
            y=d[col],
            name=name,
            marker_color=color,
            text=[fmt.inr(v, 2) for v in d[col]],
            textposition="inside",
            textfont=dict(color=SURFACE, size=11),
        )
    fig.add_scatter(
        x=d.period,
        y=d.net_revenue_per_order,
        mode="markers+text",
        name="Net revenue per order",
        marker=dict(symbol="diamond", size=14, color=GOOD),
        text=[fmt.inr(v, 2) for v in d.net_revenue_per_order],
        textposition="middle right",
        textfont=dict(color=INK, size=12),
    )
    fig.update_layout(barmode="stack")
    fig.update_yaxes(title_text="₹ per order")
    return _base(fig, "Cost per order vs net revenue (observed)", 380)


def break_even_chart(be):
    d = be.sort_values("scope")
    fig = go.Figure()
    fig.add_bar(
        x=d.scope,
        y=d.observed_orders_per_store_night,
        name="Observed orders per store-night",
        marker_color=NIGHT,
        text=[f"{v:.1f}" for v in d.observed_orders_per_store_night],
        textposition="outside",
        textfont=dict(color=INK, size=12),
    )
    fig.add_bar(
        x=d.scope,
        y=d.break_even_orders_per_store_night,
        name="Break-even orders per store-night (projection)",
        marker_color="#C7C2E8",
        text=[f"{v:.1f}" for v in d.break_even_orders_per_store_night],
        textposition="outside",
        textfont=dict(color=INK, size=12),
    )
    fig.update_layout(barmode="group")
    fig.update_yaxes(title_text="orders per store-night")
    return _base(fig, "Orders per store-night: observed vs needed to break even", 380)


def weekly_trend(df, metric, label, money=False, pct=False):
    """Weekly Night vs Day trend for a filtered cube (weeks on the x axis are never filtered out)."""
    fig = go.Figure()
    for name, color, members in [
        ("Night", NIGHT, ["Night 00-03"]),
        ("Day", DAY, ["Daytime 06-21", "Late 22-23", "Early 04-05"]),
    ]:
        g = df[df.hour_band.isin(members)]
        if g.empty:
            continue
        rows = [
            dict(week=w, **{metric: v})
            for w, v in ((w, _metric(gg, metric)) for w, gg in g.groupby("week"))
            if v is not None
        ]
        if not rows:
            continue
        t = pd.DataFrame(rows)
        fig.add_scatter(
            x=t.week,
            y=t[metric],
            name=name,
            mode="lines+markers",
            line=dict(color=color, width=3),
            marker=dict(color=color, size=7),
            hovertemplate="Week %{x}<br>" + label + ": %{y:,.2f}<extra>" + name + "</extra>",
        )
    fig.add_vline(
        x=8.5,
        line_dash="dot",
        line_color=GREY,
        annotation_text="night service launches (week 9)",
        annotation_position="top left",
        annotation_font=dict(color=INK, size=11),
    )
    fig.update_xaxes(title_text="challenge week", dtick=1)
    fig.update_yaxes(title_text=label)
    return _base(fig, f"{label} by week (all weeks shown; other filters applied)", 380)


def _metric(g, metric):
    from . import kpi
    return kpi.kpis(g).get(metric)


def store_scatter(store):
    fig = go.Figure()
    mx = max(store.break_even_orders_per_store_night.max(), store.orders_per_store_night.max()) * 1.1
    fig.add_scatter(
        x=[0, mx],
        y=[0, mx],
        mode="lines",
        line=dict(color=GREY, dash="dash"),
        name="break-even line",
        hoverinfo="skip",
    )
    for city, g in store.groupby("city"):
        fig.add_scatter(
            x=g.orders_per_store_night,
            y=g.break_even_orders_per_store_night,
            mode="markers+text",
            name=city,
            text=g.store_id,
            textposition="top center",
            textfont=dict(color=INK, size=11),
            marker=dict(size=13),
            hovertemplate="%{text}<br>Observed: %{x:.1f} orders/store-night<br>Needed: %{y:.1f}<extra>" + city + "</extra>",
        )
    fig.update_xaxes(title_text="observed orders per store-night", range=[0, mx])
    fig.update_yaxes(title_text="orders per store-night needed to break even", range=[0, mx])
    return _base(fig, "Stores below the dashed line need more volume than they get", 420)


def orders_hist(sn, break_even):
    fig = go.Figure(
        go.Histogram(
            x=sn.night_orders,
            nbinsx=30,
            marker_color=NIGHT,
            hovertemplate="%{x} orders: %{y} store-nights<extra></extra>",
        )
    )
    if break_even and break_even > 0:
        fig.add_vline(
            x=break_even,
            line_color=BAD,
            line_dash="dash",
            annotation_text=f"break-even ≈ {break_even:.1f} (projection)",
            annotation_position="top right",
            annotation_font=dict(color=INK, size=11),
        )
    fig.update_xaxes(title_text="night orders in the store-night")
    fig.update_yaxes(title_text="store-nights")
    return _base(fig, "How many orders do store-nights get? (observed)", 360, legend=False)


def store_night_series(sn, store, break_even):
    g = sn[sn.store_id == store].sort_values("night_date")
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(
        x=g.night_date,
        y=g.margin_after_fixed_cost,
        name="Margin after fixed cost (₹)",
        marker_color=[GOOD if v > 0 else BAD for v in g.margin_after_fixed_cost],
        secondary_y=False,
        hovertemplate="%{x}<br>%{customdata}<extra></extra>",
        customdata=[fmt.inr(v) for v in g.margin_after_fixed_cost],
    )
    fig.add_scatter(
        x=g.night_date,
        y=g.night_orders,
        name="Night orders",
        mode="lines",
        line=dict(color=NIGHT, width=2),
        secondary_y=True,
    )
    if break_even and break_even > 0:
        fig.add_hline(
            y=break_even,
            line_dash="dot",
            line_color=GREY,
            secondary_y=True,
            annotation_text="break-even orders (projection)",
            annotation_font=dict(color=INK, size=11),
        )
    fig.update_yaxes(title_text="₹ per store-night", secondary_y=False)
    fig.update_yaxes(title_text="orders", secondary_y=True, showgrid=False)
    return _base(fig, f"{store}: every night since launch (observed)", 380)


def exp_weekly(w):
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.5, 0.5],
        vertical_spacing=0.12,
        subplot_titles=(
            "Night orders per assigned customer, by group",
            "Lift of free delivery over control (95% confidence interval)",
        ),
    )
    fig.add_scatter(
        x=w.challenge_week,
        y=w.free_rate,
        name="Free delivery (₹0 night fee)",
        mode="lines+markers",
        line=dict(color=FREE, width=3),
        row=1,
        col=1,
    )
    fig.add_scatter(
        x=w.challenge_week,
        y=w.control_rate,
        name="Control (₹25 night fee)",
        mode="lines+markers",
        line=dict(color=CONTROL, width=3),
        row=1,
        col=1,
    )
    fig.add_scatter(
        x=w.challenge_week,
        y=w.lift_ci_high_pct,
        mode="lines",
        line=dict(width=0),
        showlegend=False,
        hoverinfo="skip",
        row=2,
        col=1,
    )
    fig.add_scatter(
        x=w.challenge_week,
        y=w.lift_ci_low_pct,
        mode="lines",
        line=dict(width=0),
        fill="tonexty",
        fillcolor="rgba(194,65,12,0.18)",
        name="95% CI",
        hoverinfo="skip",
        row=2,
        col=1,
    )
    fig.add_scatter(
        x=w.challenge_week,
        y=w.lift_pct,
        name="Lift %",
        mode="lines+markers",
        line=dict(color=FREE, width=3),
        row=2,
        col=1,
        hovertemplate="Week %{x}: %{y:.1f}%<extra></extra>",
    )
    fig.add_hline(y=0, line_color=INK, line_width=1, row=2, col=1)
    fig.update_xaxes(title_text="challenge week (week 9 = launch week)", dtick=1, row=2, col=1)
    fig.update_yaxes(title_text="orders / customer / week", row=1, col=1)
    fig.update_yaxes(title_text="lift (%)", row=2, col=1)
    return _base(fig, None, 560)


def dumbbell(adj):
    d = adj.copy()
    fig = go.Figure()
    for r in d.itertuples():
        fig.add_scatter(
            x=[r.unadjusted_diff, r.adjusted_diff],
            y=[r.label] * 2,
            mode="lines",
            line=dict(color=CONNECTOR, width=3),
            showlegend=False,
            hoverinfo="skip",
        )
    fig.add_scatter(
        x=d.unadjusted_diff,
        y=d.label,
        mode="markers",
        name="Unadjusted",
        marker=dict(size=12, color=CONTROL),
    )
    fig.add_scatter(
        x=d.adjusted_diff,
        y=d.label,
        mode="markers",
        name="Adjusted for baseline behaviour",
        marker=dict(size=12, color=FREE, symbol="diamond"),
        error_x=dict(
            type="data",
            symmetric=False,
            array=d.adj_ci_high - d.adjusted_diff,
            arrayminus=d.adjusted_diff - d.adj_ci_low,
            color=FREE,
        ),
    )
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return _base(fig, "Effect of free delivery: unadjusted vs baseline-adjusted (bars: 95% CI of adjusted)", 360)


def fin_waterfall(vol, fee, other, net):
    fig = go.Figure(
        go.Waterfall(
            x=["Extra orders (volume)", "Delivery fee waived", "Other mix", "Net effect on night variable margin"],
            measure=["relative", "relative", "relative", "total"],
            y=[vol, fee, other, None],
            text=[fmt.inr(vol, 0, True), fmt.inr(fee, 0, True), fmt.inr(other, 0, True), fmt.inr(net, 0, True)],
            textposition="outside",
            textfont=dict(color=INK, size=12),
            increasing=dict(marker=dict(color=GOOD)),
            decreasing=dict(marker=dict(color=BAD)),
            totals=dict(marker=dict(color=INK)),
            connector=dict(line=dict(color=CONNECTOR)),
            hoverinfo="skip",
        )
    )
    fig.update_yaxes(title_text="₹ over 8 weeks (free-delivery group)")
    return _base(fig, "Did the extra orders pay for the waived fees? (estimate, 8 weeks)", 400, legend=False)


def weekly_fin(wf):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(
        x=wf.challenge_week,
        y=wf.itt_night_variable_margin_effect_rs,
        name="Weekly effect on night variable margin",
        marker_color=BAD,
        error_y=dict(
            type="data",
            symmetric=False,
            array=wf.ci_high - wf.itt_night_variable_margin_effect_rs,
            arrayminus=wf.itt_night_variable_margin_effect_rs - wf.ci_low,
            color=INK,
        ),
        customdata=[fmt.inr(v) for v in wf.itt_night_variable_margin_effect_rs],
        hovertemplate="Week %{x}: %{customdata}<extra></extra>",
    )
    fig.add_scatter(
        x=wf.challenge_week,
        y=wf.incremental_night_orders,
        name="Extra night orders from free delivery",
        mode="lines+markers",
        line=dict(color=NIGHT, width=3),
        secondary_y=True,
    )
    fig.update_yaxes(title_text="₹ per week", secondary_y=False)
    fig.update_yaxes(title_text="extra orders per week", secondary_y=True, showgrid=False)
    fig.update_xaxes(title_text="challenge week", dtick=1)
    return _base(fig, "The fee waiver keeps costing money while the extra orders disappear (95% CI bars)", 400)


def subgroup_forest(sg, dim):
    d = sg[sg.dimension == dim]
    fig = go.Figure(
        go.Scatter(
            x=d["diff"],
            y=d.level,
            mode="markers",
            marker=dict(size=12, color=FREE),
            error_x=dict(
                type="data",
                symmetric=False,
                array=d.ci_high - d["diff"],
                arrayminus=d["diff"] - d.ci_low,
                color=FREE,
            ),
        )
    )
    fig.add_vline(x=0, line_color=INK, line_width=1)
    fig.update_xaxes(title_text="extra night orders per assigned customer (95% CI)")
    fig.update_yaxes(autorange="reversed")
    return _base(fig, f"Effect on night orders by {dim} (exploratory)", 300, legend=False)


def sim_curve(curve, current_change, current_margin):
    fig = go.Figure()
    fig.add_scatter(
        x=curve.volume_change_pct,
        y=curve.night_margin,
        mode="lines",
        line=dict(color=NIGHT, width=3),
        name="Projected night margin",
        customdata=[fmt.inr(v) for v in curve.night_margin],
        hovertemplate="Volume %{x:+.0f}%<br>%{customdata}<extra></extra>",
    )
    fig.add_scatter(
        x=[current_change],
        y=[current_margin],
        mode="markers",
        marker=dict(size=14, color=FREE, symbol="diamond"),
        name="Your scenario",
    )
    fig.add_hline(y=0, line_color=INK, line_width=1)
    fig.update_xaxes(title_text="night order volume vs observed (%)")
    fig.update_yaxes(title_text="night contribution margin, ₹ over 8 weeks")
    return _base(fig, "Projection: night margin as volume changes (all other inputs as chosen)", 380)
