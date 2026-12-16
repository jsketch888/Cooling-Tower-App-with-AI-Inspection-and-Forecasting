"""Plotly figures (no thermodynamics here)."""
from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

from engine import Params, humidity_ratio, moist_air_h
from tower_cad import particle_positions, particle_set

WATER_SCALE = [[0, "rgb(40,80,255)"], [1, "rgb(255,40,30)"]]
AIR_SCALE = [[0, "rgb(120,190,255)"], [1, "rgb(255,170,60)"]]


COLORWAY = ["#2B6CB0", "#14B8A6", "#F59E0B", "#E5484D", "#7C3AED", "#0B1F3A"]
CONFIG = {"displaylogo": False, "scrollZoom": True, "modeBarButtonsToRemove": ["lasso2d", "select2d"],
          "toImageButtonOptions": {"format": "png", "scale": 2}}


def style(fig):
    """Design-system theme: navy text, white plot area, soft grid, rounded hover labels."""
    fig.update_layout(font=dict(family="Inter, system-ui, sans-serif", size=12, color="#334155"),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#FFFFFF", colorway=COLORWAY, hovermode="x unified",
                      hoverlabel=dict(bgcolor="#0B1F3A", font_color="#FFFFFF", font_size=12),
                      legend=dict(orientation="h", y=-0.28, font=dict(size=11)))
    fig.update_xaxes(showline=True, linecolor="#CBD5E1", gridcolor="#EEF2F7", zeroline=False, ticks="outside", tickcolor="#CBD5E1")
    fig.update_yaxes(showline=True, linecolor="#CBD5E1", gridcolor="#EEF2F7", zeroline=False, ticks="outside", tickcolor="#CBD5E1")
    return fig


def _base(fig, title, xt, yt, height=330):
    fig.update_layout(title=dict(text=title, x=0.01, xanchor="left", font=dict(size=14, color="#0B1F3A")),
                      xaxis_title=xt, yaxis_title=yt, height=height, margin=dict(l=55, r=20, t=50, b=50))
    return style(fig)


def tower_figure(d, mesh, pr, z_water, animate=True, n_frames=24):
    """3D tower with data-coloured water droplets (falling) and air packets (rising)."""
    fig = go.Figure()
    for g in mesh.plotly_data():
        fig.add_trace(go.Mesh3d(x=g["x"], y=g["y"], z=g["z"], i=g["i"], j=g["j"], k=g["k"], color=g["color"],
                                opacity=g["opacity"], flatshading=True, hoverinfo="skip", showlegend=False,
                                lighting=dict(ambient=0.72, diffuse=0.7, specular=0.12)))
    n_static = len(fig.data)
    if pr is not None:
        ps = particle_set(d)
        p0 = particle_positions(d, ps, 0.0, pr, z_water)
        fig.add_trace(go.Scatter3d(x=p0["xw"], y=p0["yw"], z=p0["zw"], mode="markers", name="Water", hoverinfo="skip",
                                   marker=dict(size=3, color=p0["Tw"], colorscale=WATER_SCALE, cmin=float(pr["T"][0]),
                                               cmax=float(pr["T"][-1]),
                                               colorbar=dict(title="Water T [C]", x=1.02, y=0.8, len=0.35))))
        fig.add_trace(go.Scatter3d(x=p0["xa"], y=p0["ya"], z=p0["za"], mode="markers", name="Air", hoverinfo="skip",
                                   marker=dict(size=3, color=p0["ha"], colorscale=AIR_SCALE, cmin=float(pr["ha"][0]),
                                               cmax=float(pr["ha"][-1]),
                                               colorbar=dict(title="Air h [kJ/kg]", x=1.02, y=0.3, len=0.35))))
        if animate:
            frames = []
            for k in range(n_frames):
                q = particle_positions(d, ps, k / n_frames, pr, z_water)
                frames.append(go.Frame(name=str(k), traces=[n_static, n_static + 1], data=[
                    go.Scatter3d(x=q["xw"], y=q["yw"], z=q["zw"], marker=dict(color=q["Tw"])),
                    go.Scatter3d(x=q["xa"], y=q["ya"], z=q["za"], marker=dict(color=q["ha"]))]))
            fig.frames = frames
            fig.update_layout(updatemenus=[dict(
                type="buttons", showactive=False, x=0.02, y=0.98, buttons=[
                    dict(label="Play", method="animate",
                         args=[None, dict(frame=dict(duration=70, redraw=True), fromcurrent=True, transition=dict(duration=0))]),
                    dict(label="Pause", method="animate",
                         args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate", transition=dict(duration=0))])])])
    ax = dict(visible=False)
    fig.update_layout(height=720, margin=dict(l=0, r=0, t=10, b=0), showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
                      scene=dict(aspectmode="data", xaxis=ax, yaxis=ax, zaxis=ax,
                                 camera=dict(eye=dict(x=1.5, y=-1.7, z=0.8))))
    return fig


def timeseries(res, keys, labels, title, ytitle, t_mark=None, colors=None, height=300):
    fig = go.Figure()
    for k, lab in zip(keys, labels):
        fig.add_trace(go.Scatter(x=res["t"] / 60.0, y=res[k], mode="lines", name=lab))
    if t_mark is not None:
        fig.add_vline(x=t_mark, line_dash="dot", line_color="gray")
    return _base(fig, title, "t [min]", ytitle, height)


def water_profile(pr):
    fig = go.Figure(go.Scatter(x=pr["T"], y=pr["h"], mode="lines", line=dict(color="crimson", width=3)))
    return _base(fig, "Water temperature down the fill", "Water temperature [C]", "Height above fill bottom [m]")


def enthalpy_diagram(pr, p: Params):
    T = np.linspace(pr["T"][0] - 2, pr["T"][-1] + 2, 80)
    hs = moist_air_h(T, humidity_ratio(T, 1.0, p.P_atm))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=T, y=hs, name="Saturation h*", line=dict(color="green")))
    fig.add_trace(go.Scatter(x=pr["T"], y=pr["ha"], name="Air operating line", line=dict(color="royalblue", width=3),
                             fill="tonexty", fillcolor="rgba(120,140,255,0.25)"))
    fig.add_trace(go.Scatter(x=[pr["T"][0], pr["T"][-1]], y=[pr["ha"][0], pr["ha"][-1]], mode="markers+text",
                             text=["air in (bottom)", "air out (top)"], textposition=["bottom right", "top left"],
                             marker=dict(size=9, color="royalblue"), showlegend=False))
    return _base(fig, "Enthalpy diagram (driving force shaded)", "Water temperature [C]", "Air enthalpy [kJ/kg dry air]")


def psychro_path(pr, Tdb, p: Params):
    Tc = np.arange(0, 56, 1.0)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=Tc, y=1000 * humidity_ratio(Tc, 1.0, p.P_atm), name="Saturation", line=dict(color="black")))
    for rh in (0.25, 0.5, 0.75):
        fig.add_trace(go.Scatter(x=Tc, y=1000 * humidity_ratio(Tc, rh, p.P_atm), name=f"RH {int(rh * 100)} %",
                                 line=dict(color="lightgray")))
    tw = pr["tower"]
    fig.add_trace(go.Scatter(x=[Tdb, tw["Tao"]], y=[1000 * tw["Wi"], 1000 * tw["Wo"]], mode="lines+markers",
                             name="Air path (straight line, approx.)", line=dict(color="green", width=3),
                             marker=dict(size=9)))
    return _base(fig, "Air on a psychrometric chart", "Dry-bulb temperature [C]", "Humidity ratio [g/kg]")


def heat_split(pr):
    fig = go.Figure(go.Bar(x=["Latent", "Sensible"], y=[pr["Q_latent"] / 1000, pr["Q_sens"] / 1000],
                           marker_color=["steelblue", "darkorange"]))
    return _base(fig, f"Heat split (total {pr['tower']['Q_reject'] / 1000:.1f} MW)", "", "Heat rejected [MW]")


def lg_sweep(lgs, To, Thot, Twb, cur_lg, cur_To, kav):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=lgs, y=To, name="Cold water T", line=dict(color="royalblue", width=3)))
    fig.add_trace(go.Scatter(x=[lgs[0], lgs[-1]], y=[Thot, Thot], name="Hot water in", line=dict(color="black", dash="dash")))
    fig.add_trace(go.Scatter(x=[lgs[0], lgs[-1]], y=[Twb, Twb], name="Wet bulb (lower limit)", line=dict(color="gray", dash="dash")))
    fig.add_trace(go.Scatter(x=[cur_lg], y=[cur_To], mode="markers", name="Current L/G", marker=dict(size=11, color="green")))
    return _base(fig, f"Cold water T vs L/G (KaV/L = {kav:.2f})", "Water-to-air ratio, L/G", "Cold water temperature [C]")


def overlay(rA, rB, key, title, ytitle, fn=None):
    fig = go.Figure()
    for r, name, col in ((rA, "Case A", "royalblue"), (rB, "Case B", "crimson")):
        y = r[key] if fn is None else fn(r)
        fig.add_trace(go.Scatter(x=r["t"] / 60.0, y=y, mode="lines", name=name, line=dict(color=col, width=3)))
    return _base(fig, title, "t [min]", ytitle)
