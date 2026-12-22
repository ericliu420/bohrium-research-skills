"""Two-draw recourse for monotone breakthrough forecasts. No fitted test parameters."""
import numpy as np
from scipy.special import ndtri


def _ensemble(curve, n=1536, skip=0, spread=1.0):
    """Deterministic Halton integration of smooth forecast discrepancies.

    Independent log SDs of 12% in front arrival, 20% in relative front
    width and 10% in concentration exponent are assumptions, not fitted
    confidence intervals. A time-power warp changes the width without
    moving the origin or shifting the half-height anchor independently.
    """
    def axis(base):
        i = np.arange(skip + 1, skip + n + 1)
        u = np.zeros(n)
        f = 1.
        while i[-1]:
            f /= base
            u += (i % base) * f
            i //= base
        return spread * np.clip(ndtri(u), -2.8, 2.8)[:, None]

    x = np.arange(321)
    t50 = np.interp(.5, curve, x)
    t = t50 * (x / (t50 * np.exp(.12 * axis(2)))) ** np.exp(-.20 * axis(3))
    y = np.interp(t, x, curve) ** np.exp(.10 * axis(5))
    return np.ascontiguousarray(y.T)


def _values(y, limit):
    k = np.arange(1, len(y))[:, None]
    ratio = np.cumsum(y[1:] + y[:-1], axis=0) / (2 * limit * k)
    oracle = np.maximum(1, (ratio <= 1).sum(axis=0))
    value = np.minimum(k / oracle, 1.) * np.exp(-np.maximum(0., ratio - 1.))
    return np.vstack((np.zeros_like(y[:1]), value)), oracle


def _solve(y, limit):
    # This is a smooth surrogate. Assume a sample at each tick and round
    # its value to ppm. Here earlier timestamps never give larger signals.
    # Extreme lags and calibration extremes bound the stop, and smooth
    # surrogate utility is unimodal. Neither assumption is used to score
    # raw traces. Integer cutoffs in [0,600] are histogram bins.
    val, oracle = _values(y, limit)
    n = y.shape[1]
    thresholds = np.arange(1, 601) * 100000
    ppm = np.floor(y * 1e6 + 0.5).astype(np.int64)
    stale = ppm[np.maximum(0, np.arange(len(y))-2)]
    low = np.searchsorted(thresholds, 94 * stale - 600000, side="right")
    high = np.searchsorted(thresholds, 106 * ppm + 600000, side="right")

    def split(t, left, cross, right):
        # Bins strictly below integer threshold h fail the test; equality
        # triggers. Score changes twice per scenario as h increases.
        delta = np.bincount(low[t], cross - left, minlength=601)
        delta += np.bincount(high[t], right - cross, minlength=601)
        gains = np.cumsum(delta)[9:600]
        best = int(np.argmax(gains))
        return left.sum() + gains[best], best + 10

    def first(a, e, m, l, b, j):
        left = val[e]
        late = np.where(low[b] < j, val[l], val[m])
        early = np.where(high[b] < j, val[l], val[m])
        return split(a, left, np.minimum(left, late), np.minimum(early, late))

    def second(b, e, m, l, a, h):
        me = np.where(high[a] < h, val[m], val[e])
        ml = np.where(low[a] < h, val[m], val[e])
        le = np.where(high[a] < h, val[l], val[e])
        ll = np.where(low[a] < h, val[l], val[e])
        return split(b, np.minimum(me, ml), np.minimum(me, ll), np.minimum(le, ll))

    def trials(start, stop, step):
        return np.unique(np.r_[np.arange(start, stop, step), stop])

    # A coarse dynamic program shares intermediate stop m. Add gains
    # of the two adjacent binary trees for screening only. Re-evaluate
    # and optimize the actual coupled policy below, including overlaps.
    center = int(np.median(oracle))
    stride = max(1, round(.014 * center))
    starts = []
    for m in trials(max(9, round(.81 * center)), min(320, max(9, round(1.10 * center))), stride):
        u = val[m]
        ve, h, e = max(
            (*split(e-4, val[e], np.minimum(val[e], u), u), e)
            for e in trials(min(m-4, max(5, round(.66 * center))), m-4, stride)
        )
        vl, j, l = max(
            (*split(m-4, u, np.minimum(u, val[l]), val[l]), l)
            for l in trials(m, min(320, max(m, round(1.21 * center))), stride)
        )
        starts.append((ve + vl - u.sum(), e, m, l, h, j))

    best = None
    # Alternate exact threshold searches with local time searches. Include
    # earlier sampling when integrals and front widths vary together.
    for _, e, m, l, h, j in sorted(starts, reverse=True)[:4]:
        a, b = e-4, m-4
        for step in (stride+1, 1, 1):
            # Optimize the early action and read, then the late action.
            _, h, e, a = max(
                (*first(aa, ee, m, l, b, j), ee, aa)
                for ee in range(max(5, e-2*step), min(m-4, e+2*step)+1)
                for aa in range(max(1, min(a, ee-4-2*step)), min(ee-4, b-4)+1)
            )
            _, j, l = max(
                (*second(b, e, m, ll, a, h), ll)
                for ll in range(max(m, l-2*step), min(320, l+2*step)+1)
            )
            _, j, m, b = max(
                (*second(bb, e, mm, l, a, h), mm, bb)
                for mm in range(max(e+4, m-2*step), min(l, m+2*step)+1)
                for bb in range(max(a+4, min(b, mm-4-2*step)), mm-3)
            )
            score, h = first(a, e, m, l, b, j)
            candidate = (score / n, a, b, h, j, e, m, l)
            if best is None or candidate > best:
                best = candidate
    return list(map(int, best[1:]))


def policies(curve):
    """Return [a,b,h,j,e,m,l] for pooled limits 0.01 and 0.05, in order."""
    curve = np.asarray(curve, dtype=float)
    # Allow forecasts closer to nominal as well as the broad errors above.
    y = np.concatenate((_ensemble(curve), _ensemble(curve, n=768, skip=1920, spread=.40)), axis=1)
    return [_solve(y, limit) for limit in (.01, .05)]
