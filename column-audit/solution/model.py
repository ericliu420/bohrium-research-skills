"""Single-solute breakthrough extrapolation using only the supplied public data.

Quantile transport with a finite column model.  Each temperature/pressure pair
has just one observed feed, so the concentration law is an assumption.  No
calculated outlet values, private times or external property files are used.
"""
import csv
from pathlib import Path

import numpy as np
from scipy.optimize import isotonic_regression


def _read(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _condition(r):
    return r["VOC"], float(r["T_K"]), float(r["P_MPa"])


def _reference(path):
    settings = _read(path/"settings.csv")
    mass, = [float(r["value"])*1e-3 for r in _read(path/"column.csv")
             if r["property"].startswith("Loaded mass")]
    obs = {}
    for r in _read(path/"calibration.csv"):
        obs.setdefault(r["run"], []).append((float(r["t_min"]), float(r["C_over_C0"])))
    anchors = {}
    for r in settings:
        if r["set"] != "train":
            continue
        t, raw = np.array(sorted(obs[r["run"]])).T
        y = isotonic_regression(raw).x.clip(0, 1)
        # First moment of the outlet step. Extend by a plateau at unity.
        area = np.sum(np.diff(t)*(1 - 0.5*(y[:-1]+y[1:])))
        w = np.diff(np.interp([0.10, 0.90], y, t))[0]
        anchors[_condition(r)] = r, t, y, area, w
    return mass, anchors, [s for s in settings if s["set"] == "test"]


def _front(K, n, a, levels, cells=160):
    """Dimensionless breakthrough times for a vector of beds.

    In retarded time s (units of adsorption area), x = z/L, c = C/Cin,
    v = q/qeq(Cin), solve  c_x = -v_s = -K (c - h(v)).
    h is the inverse normalized isotherm. Use a Henry tangent below
    d log(v)/d log(c) = 1 to avoid unphysical low-concentration convexity.
    K is the fitted overall transfer number including film/pore resistance.
    """
    K, n, a = [np.asarray(v, dtype=float).reshape(-1, 1) for v in (K, n, a)]
    ds = 1/np.ceil(1.2*np.max(K/n))
    length = int(np.ceil(2.8/ds))
    trans = np.exp(-K/cells)
    prod = np.exp(-K*np.arange(1, cells+1)/cells)
    v = np.zeros_like(prod)
    v_low = np.exp((n*n-1)/(4*a))
    henry = np.exp((1-n)**2/(4*a))
    out = np.empty((length, len(K)))
    for j in range(length):
        lv = np.log(np.maximum(v, v_low))
        h = np.exp((n-np.sqrt(n*n-4*a*lv))/(2*a))
        h = np.where(v < v_low, v/henry, h)
        # Exact gas-phase update with each cell's h frozen over ds.
        # Recurrence c_i = trans*c_(i-1) + (1-trans)*h_i, inlet c_0=1.
        c = prod*(1+np.cumsum((1-trans)*h/prod, axis=1))
        out[j] = c[:, -1]
        v[:, 0] += (cells*ds)*(1-c[:, 0])
        v[:, 1:] += (cells*ds)*(c[:, :-1]-c[:, 1:])
    ts = np.arange(length)*ds
    return np.array([np.interp(levels, y, ts) for y in out.T])


def _fit_transfer(n, a, width):
    lo, hi = np.full_like(n, 3.), np.full_like(n, 70.)
    for _ in range(13):
        K = np.sqrt(lo*hi)
        low, high = _front(K, n, a, [0.1, 0.9]).T
        broad = (high-low > width)
        lo = np.where(broad, K, lo)
        hi = np.where(broad, hi, K)
    return np.sqrt(lo*hi)


def _predict(path, hold_up, alpha, cells=160):
    mass, anchors, tests = _reference(Path(path))
    def values(field):
        return np.array([float(info[0][field]) for info in anchors.values()])
    T = values("T_K")
    # u is superficial velocity.  If the subtraction of dead time removed
    # all mobile storage, hold_up=0. The other limit retains bed voids.
    column = _read(Path(path)/"column.csv")
    def prop(name):
        value, = [float(e["value"]) for e in column if e["property"].startswith(name)]
        return value
    mobile = prop("Void fraction")*prop("Column length")*1e-3 / (60*values("u_m_s"))
    h = hold_up*mobile
    L = np.array([r[3] for r in anchors.values()])-h
    width = np.array([r[4] for r in anchors.values()])/L
    # Liquid-equivalent uptake in cm3/kg. alpha is an optional effective
    # thermal expansion correction from the 278 K pump to the adsorbed phase.
    W = L*values("feed_cm3_min")/mass*np.exp(alpha*(T-278.))
    a = (0.008314462618*T/values("E_kJ_mol"))**2
    # D-R filling law W/W0 = exp[-a log(C*/C)^2]. Eliminate unobserved
    # saturation C* at the calibration feed and keep a fixed per condition.
    n = 2*np.sqrt(-a*np.log(W/values("W0_cm3_kg")))
    K = _fit_transfer(n, a, width)
    keys = list(anchors)
    idx = np.array([keys.index(_condition(s)) for s in tests])
    dlog = np.log(np.array([float(s["feed_cm3_min"]) for s in tests])
                  / values("feed_cm3_min")[idx])
    target_n = n[idx]-2*a[idx]*dlog
    ratio = np.exp((n[idx]-1)*dlog-a[idx]*dlog*dlog)
    grid = np.linspace(0, 16, 321)
    levels = np.arange(.001, 1, .002)
    ref = _front(K, n, a, levels, cells)
    tar = _front(K[idx], target_n, a[idx], levels, cells)
    # Anchor shape to observations. Only use changes in simulated quantiles.
    # A fraction of the observed spreading may be non-kinetic (e.g. axial
    # dispersion); average predicted changes with shape-preserving scaling.
    result = {}
    for j, r in enumerate(tests):
        i = idx[j]
        _, t, y, area, _ = anchors[keys[i]]
        baseline = (np.interp(levels, y, t)-area)/L[i]
        perturbation = tar[j]-ref[i]
        shape = np.sort(baseline + .75*perturbation)
        # Quantile mean must agree with the first moment from mass balance.
        qt = h[i] + L[i]*ratio[j]*(1+shape-shape.mean())
        result[r["run"]] = np.interp(grid, qt, levels, left=0., right=1.)
    return result


def predict(path):
    """Return native Python float lists on the prescribed 0.05 min grid."""
    # Sensitivity average over ambiguous void correction and effective volume.
    estimates = [_predict(path, hold, expansion)
                 for hold, expansion in [(0., 0.), (.5, .00065), (1., .0013)]]
    result = {}
    for run in estimates[0]:
        y = np.mean([x[run] for x in estimates], axis=0)
        y[0], y[-1] = 0., 1.
        result[run] = np.maximum.accumulate(y.clip(0., 1.)).tolist()
    return result
