import plotly.express as px
import plotly.graph_objects as go

import config

# Enterprise palette: navy → accent blue → slate → light blues, then status hues (positive / warning / negative)
PALETTE = ["#14243A", "#3478F6", "#4A6283", "#8FB3F9", "#A9B6C8", "#1F3A5C", "#1E9E61", "#E0A030",
           "#6E8BB0", "#C9D6EA", "#D64545"]


def style(fig: go.Figure, height=320, title: str | None = None) -> go.Figure:
    t = title if title is not None else (fig.layout.title.text or "")
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=44 if t else 12, b=8),
        title=dict(text=t, x=0, xanchor="left", y=0.98, font=dict(size=13, color=config.INK, family=config.FONT)),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family=config.FONT, color="#344054", size=11.5),
        colorway=PALETTE, hoverlabel=dict(font_family=config.FONT, bgcolor="white", bordercolor=config.RULE),
        legend=dict(orientation="h", y=-0.18, x=0, font=dict(size=11), title_text=""),
        bargap=0.35)
    fig.update_xaxes(gridcolor="#EDF0F4", linecolor=config.RULE, zeroline=False, ticks="", title_font=dict(size=11))
    fig.update_yaxes(gridcolor="#EDF0F4", linecolor=config.RULE, zeroline=False, ticks="", title_font=dict(size=11), automargin=True)
    return fig


px.defaults.color_discrete_sequence = PALETTE
px.defaults.template = "plotly_white"


def donut(df, names, values, title):
    """Cost composition as a ranked horizontal bar with share labels (clearer than a pie for reviews)."""
    d = df.groupby(names, as_index=False)[values].sum().sort_values(values)
    total = d[values].sum() or 1
    d["label"] = [f"{v:,.0f}  ({v / total * 100:.1f}%)" for v in d[values]]
    fig = go.Figure(go.Bar(x=d[values], y=d[names], orientation="h", text=d["label"], textposition="outside",
                           marker_color=config.ACCENT, cliponaxis=False, hovertemplate="%{y}: %{x:,.0f}<extra></extra>"))
    fig = style(fig, height=max(240, 34 * len(d) + 70), title=title)
    fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, d[values].max() * 1.35])
    return fig
