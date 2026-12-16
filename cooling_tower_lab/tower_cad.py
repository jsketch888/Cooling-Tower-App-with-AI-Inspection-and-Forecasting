"""3D geometry of the induced-draft counterflow cooling tower (pure numpy, no UI).

Everything is built from triangles so the same data feeds the Plotly view, the particle
animation and the STL export. Units: metres, Z up, tower centred on the origin.
Dimensions are SIZING ESTIMATES derived from the operating point (fill face velocity 2.5 m/s,
stack velocity 7.5 m/s, basin water volume = the basin set-point); label them 'assumed' in a report.
"""
from __future__ import annotations

import numpy as np

BOX_F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                  [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


class Mesh:
    """Triangle soup grouped by (colour, opacity)."""

    def __init__(self):
        self.groups: dict = {}

    def _add(self, V, F, color, opacity=1.0):
        g = self.groups.setdefault((color, opacity), {"V": [], "F": [], "n": 0})
        g["V"].append(np.asarray(V, float))
        g["F"].append(np.asarray(F, int) + g["n"])
        g["n"] += len(V)

    def box(self, x0, x1, y0, y1, z0, z1, color, opacity=1.0):
        V = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
             [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]]
        self._add(V, BOX_F, color, opacity)

    def slab(self, center, size, R, color, opacity=1.0):
        """Box of dimensions `size` rotated by matrix R about its own centre, then placed at `center`."""
        sx, sy, sz = np.asarray(size) / 2.0
        loc = np.array([[-sx, -sy, -sz], [sx, -sy, -sz], [sx, sy, -sz], [-sx, sy, -sz],
                        [-sx, -sy, sz], [sx, -sy, sz], [sx, sy, sz], [-sx, sy, sz]])
        self._add(loc @ np.asarray(R).T + np.asarray(center), BOX_F, color, opacity)

    def frustum(self, p0, p1, r0, r1, color, opacity=1.0, n=24, caps=True):
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        a = p1 - p0
        a = a / np.linalg.norm(a)
        h = np.array([0, 0, 1.0]) if abs(a[2]) < 0.9 else np.array([1.0, 0, 0])
        u = np.cross(h, a); u /= np.linalg.norm(u)
        v = np.cross(a, u)
        th = np.linspace(0, 2 * np.pi, n, endpoint=False)
        ring = np.outer(np.cos(th), u) + np.outer(np.sin(th), v)
        A, B = p0 + r0 * ring, p1 + r1 * ring
        V = np.vstack([A, B, p0[None], p1[None]])
        F = []
        for k in range(n):
            k2 = (k + 1) % n
            F += [[k, k2, n + k2], [k, n + k2, n + k]]
            if caps:
                F += [[2 * n, k2, k], [2 * n + 1, n + k, n + k2]]
        self._add(V, F, color, opacity)

    def loft(self, ring0, ring1, color, opacity=1.0):
        n = len(ring0)
        V = np.vstack([ring0, ring1])
        F = []
        for k in range(n):
            k2 = (k + 1) % n
            F += [[k, k2, n + k2], [k, n + k2, n + k]]
        self._add(V, F, color, opacity)

    def tube(self, z0, z1, r_out, r_in, color, opacity=1.0, n=48):
        th = np.linspace(0, 2 * np.pi, n, endpoint=False)
        c, s = np.cos(th), np.sin(th)
        ring = lambda r, z: np.column_stack([r * c, r * s, np.full(n, z)])
        self.loft(ring(r_out, z0), ring(r_out, z1), color, opacity)
        self.loft(ring(r_in, z0), ring(r_in, z1), color, opacity)
        self.loft(ring(r_out, z1), ring(r_in, z1), color, opacity)

    def all_triangles(self):
        tri = []
        for g in self.groups.values():
            V, F = np.vstack(g["V"]), np.vstack(g["F"])
            tri.append(V[F])
        return np.vstack(tri) if tri else np.zeros((0, 3, 3))

    def plotly_data(self):
        """List of dicts (x, y, z, i, j, k, color, opacity) ready for go.Mesh3d."""
        out = []
        for (color, opacity), g in self.groups.items():
            V, F = np.vstack(g["V"]), np.vstack(g["F"])
            out.append(dict(x=V[:, 0], y=V[:, 1], z=V[:, 2], i=F[:, 0], j=F[:, 1], k=F[:, 2],
                            color=color, opacity=opacity))
        return out


def to_stl_ascii(mesh: Mesh, name="cooling_tower") -> str:
    """ASCII STL of all geometry (colour and opacity are not stored in STL)."""
    lines = [f"solid {name}"]
    for t in mesh.all_triangles():
        n = np.cross(t[1] - t[0], t[2] - t[0])
        nn = np.linalg.norm(n)
        n = n / nn if nn > 0 else n
        lines.append(f" facet normal {n[0]:.6g} {n[1]:.6g} {n[2]:.6g}\n  outer loop")
        lines += [f"   vertex {v[0]:.6g} {v[1]:.6g} {v[2]:.6g}" for v in t]
        lines.append("  endloop\n endfacet")
    lines.append(f"endsolid {name}")
    return "\n".join(lines)


# ----------------------------------------------------------------------------- dimensions
def tower_dims(G, L, M_set, fill_height=1.5, wall=0.15):
    """Sizing estimates from the operating point (all metres)."""
    V = G / 1.15                                   # m3/s of air
    W = max(float(np.sqrt(V / 2.5)), 1.5)          # fill plan size, 2.5 m/s face velocity
    B = W + 0.3                                    # basin outside size
    depth = M_set / 1000.0 / (B - 2 * wall) ** 2   # water depth at the set-point
    d = dict(W=W, B=B, wall=wall, basin_h=depth + 0.4, depth_set=depth, post=0.25)
    d["louver_z0"] = d["basin_h"];            d["louver_z1"] = d["louver_z0"] + 1.2
    d["fill_z0"] = d["louver_z1"];            d["fill_z1"] = d["fill_z0"] + fill_height
    d["header_z"] = d["fill_z1"] + 0.25
    d["elim_z0"] = d["fill_z1"] + 0.5;        d["elim_z1"] = d["elim_z0"] + 0.35
    d["d_stack"] = float(np.sqrt(4 * V / (np.pi * 7.5)))
    d["shroud_z0"] = d["elim_z1"];            d["shroud_z1"] = d["shroud_z0"] + 0.45 * W
    d["stack_h"] = max(0.8, 0.2 * d["d_stack"])
    d["stack_top"] = d["shroud_z1"] + d["stack_h"]
    d["fan_z"] = d["shroud_z1"] + 0.5 * d["stack_h"]
    d["d_pipe"] = float(np.sqrt(4 * (L / 1000.0) / 2.0 / np.pi))      # 2 m/s water velocity
    return d


def temp_color(T, lo=15.0, hi=45.0):
    f = float(np.clip((T - lo) / (hi - lo), 0, 1))
    return f"rgb({int(40 + 215 * f)},{int(90 - 40 * f)},{int(255 - 215 * f)})"


def build_tower(d, M_basin, Tb, cutaway=True, fan_angle=0.0, show_water=True):
    """Assemble the tower. M_basin [kg] and Tb [C] set the water level and colour."""
    m = Mesh()
    W, B, wall, bh = d["W"], d["B"], d["wall"], d["basin_h"]
    GREY, LIGHT, DARK = "rgb(150,150,155)", "rgb(215,215,220)", "rgb(60,60,65)"
    # basin shell and water
    m.box(-B/2, B/2, -B/2, B/2, 0, wall, GREY)
    m.box(-B/2, -B/2 + wall, -B/2, B/2, 0, bh, GREY)
    m.box(B/2 - wall, B/2, -B/2, B/2, 0, bh, GREY)
    m.box(-B/2 + wall, B/2 - wall, -B/2, -B/2 + wall, 0, bh, GREY)
    m.box(-B/2 + wall, B/2 - wall, B/2 - wall, B/2, 0, bh, GREY)
    if show_water:
        level = float(np.clip(M_basin / 1000.0 / (B - 2 * wall) ** 2, 0.02, bh - wall - 0.05))
        m.box(-B/2 + wall, B/2 - wall, -B/2 + wall, B/2 - wall, wall, wall + level, temp_color(Tb), 0.6)
    # posts, casing, louvers
    pc = d["post"]
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.box(sx*(B/2 - pc/2) - pc/2, sx*(B/2 - pc/2) + pc/2, sy*(B/2 - pc/2) - pc/2, sy*(B/2 - pc/2) + pc/2,
                  bh, d["shroud_z0"], LIGHT)
    off, th = B/2 - pc/2, 0.03
    for a in (0, 90, 180, 270):
        if cutaway and a == 180:
            continue
        R = rz(np.radians(a))
        n = int((d["louver_z1"] - d["louver_z0"]) / 0.18)
        for i in range(n):
            z = d["louver_z0"] + 0.09 + i * 0.18
            m.slab(R @ np.array([0, off, 0]) + [0, 0, z], (W, 0.02, 0.28), R @ rx(np.radians(45)), "rgb(235,235,240)")
        # casing panel (fill + eliminators)
        m.slab(R @ np.array([0, off, 0]) + [0, 0, (d["fill_z0"] + d["shroud_z0"]) / 2],
               (W, th, d["shroud_z0"] - d["fill_z0"]), R, LIGHT, 0.25)
    # fill and drift eliminators (translucent so the flow is visible)
    m.box(-W/2, W/2, -W/2, W/2, d["fill_z0"], d["fill_z1"], DARK, 0.45)
    m.box(-W/2, W/2, -W/2, W/2, d["elim_z0"], d["elim_z1"], "rgb(110,130,150)", 0.45)
    # water distribution (hot water): header, laterals, nozzles
    HOT, rp = "rgb(215,45,35)", d["d_pipe"] / 2
    zh = d["header_z"]
    m.frustum([-W/2, 0, zh], [B/2 + 1.5, 0, zh], rp, rp, HOT)
    n_lat = max(4, int(W / 1.2))
    for x in np.linspace(-W/2 + 0.4, W/2 - 0.4, n_lat):
        m.frustum([x, -W/2 + 0.2, zh - 0.15], [x, W/2 - 0.2, zh - 0.15], 0.06, 0.06, "rgb(170,60,50)")
        for y in np.linspace(-W/2 + 0.6, W/2 - 0.6, max(3, int(W / 1.5))):
            m.frustum([x, y, zh - 0.15], [x, y, zh - 0.4], 0.02, 0.07, "rgb(170,60,50)", n=10)
    # shroud and stack
    th_ = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    c, s = np.cos(th_), np.sin(th_)
    sq = np.column_stack([W/2 * c / np.maximum(abs(c), abs(s)), W/2 * s / np.maximum(abs(c), abs(s)),
                          np.full(48, d["shroud_z0"])])
    ci = np.column_stack([d["d_stack"]/2 * c, d["d_stack"]/2 * s, np.full(48, d["shroud_z1"])])
    m.loft(sq, ci, LIGHT, 0.9)
    m.tube(d["shroud_z1"], d["stack_top"], d["d_stack"]/2, d["d_stack"]/2 - 0.04, LIGHT, 0.95)
    # fan, hub, motor and support beams
    hub, R_f, zf = 0.12 * d["d_stack"], 0.47 * d["d_stack"], d["fan_z"]
    m.frustum([0, 0, zf - 0.15], [0, 0, zf + 0.15], hub, hub, "rgb(30,30,30)")
    m.frustum([0, 0, d["shroud_z1"] + 0.1], [0, 0, zf - 0.15], 0.5 * hub, 0.5 * hub, "rgb(45,45,50)")
    for ang in (0, 90):
        Rb = rz(np.radians(ang))
        m.slab([0, 0, d["shroud_z1"] + 0.05], (d["d_stack"] - 0.1, 0.12, 0.1), Rb, "rgb(45,45,50)")
    for i in range(6):
        a = fan_angle + i * np.pi / 3
        Rb = rz(a) @ rx(np.radians(25))
        m.slab(rz(a) @ np.array([hub + (R_f - hub) / 2, 0, 0]) + [0, 0, zf], (R_f - hub, 0.35 * hub, 0.03), Rb,
               "rgb(20,20,20)")
    # piping: cold outlet (-X), makeup (+Y), blowdown (-Y), overflow (+X)
    BLUE = "rgb(40,80,220)"
    m.frustum([-B/2 - 1.5, 0, 0.5], [-B/2 + wall + 0.3, 0, 0.5], rp, rp, BLUE)
    m.frustum([0.35*W, B/2 + 1.0, bh - 0.2], [0.35*W, B/2 - wall - 0.4, bh - 0.2], 0.05, 0.05, "rgb(60,170,220)")
    m.frustum([0, -B/2 - 1.0, 0.5], [0, -B/2 + wall + 0.3, 0.5], 0.06, 0.06, BLUE)
    m.frustum([B/2 - wall - 0.3, -0.35*W, bh - 0.12], [B/2 + 0.6, -0.35*W, bh - 0.12], 0.09, 0.09, "rgb(120,120,125)")
    m.frustum([B/2 + 0.6, -0.35*W, 0.3], [B/2 + 0.6, -0.35*W, bh - 0.12], 0.09, 0.09, "rgb(120,120,125)")
    return m


# ----------------------------------------------------------------------------- flow particles
def particle_set(d, n_w=140, n_a=110, seed=1):
    rng = np.random.default_rng(seed)
    half = d["W"] / 2 - 0.35
    return dict(xw=rng.uniform(-half, half, n_w), yw=rng.uniform(-half, half, n_w), pw=rng.uniform(0, 1, n_w),
                xa=rng.uniform(-half, half, n_a), ya=rng.uniform(-half, half, n_a), pa=rng.uniform(0, 1, n_a))


def particle_positions(d, ps, phase, pr, z_water):
    """Water droplets (fall from the header to the basin) and air packets (rise from the louvers to the stack).
    Colours come from the model profile pr (tower_profile)."""
    f = 1.0 - ((phase + ps["pw"]) % 1.0)
    zw = z_water + f * (d["header_z"] - z_water)
    T = np.interp(zw - d["fill_z0"], pr["h"], pr["T"])               # water temperature at that height
    g = (2.0 * phase + ps["pa"]) % 1.0
    za = d["louver_z0"] + 0.1 + g * (d["stack_top"] + 0.6 - d["louver_z0"] - 0.1)
    r_lim = np.where(za < d["shroud_z0"], d["W"] / 2,
                     np.where(za < d["shroud_z1"],
                              d["W"] / 2 + (d["d_stack"] / 2 - d["W"] / 2) * (za - d["shroud_z0"]) / (d["shroud_z1"] - d["shroud_z0"]),
                              d["d_stack"] / 2)) * 0.88
    half = d["W"] / 2 - 0.35
    xa, ya = ps["xa"] / half * r_lim, ps["ya"] / half * r_lim
    ha = np.interp(za - d["fill_z0"], pr["h"], pr["ha"])             # air enthalpy at that height
    return dict(xw=ps["xw"], yw=ps["yw"], zw=zw, Tw=T, xa=xa, ya=ya, za=za, ha=ha)
