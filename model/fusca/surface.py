"""Smooth spline surfaces of the body, in the "fan" chart, with exact normals (numpy only, also used by Blender).

A FanSurface is rho(theta, phi): theta turns a half-plane around a transverse axis under the car, phi sweeps
inside that plane from the centre line (0) over the side (90 deg) and under. A point is

    P = C(theta) + rho(theta, phi) * (cos(phi) * e_r(theta) +- sin(phi) * x)

with C(theta) = pivot + r_c(theta) * e_r(theta) and e_r(theta) = (0, -cos(theta), sin(theta)).
rho is a tensor-product cubic B-spline, even in phi, so the surface is smooth across the centre plane of the car.
"""
from __future__ import annotations

import json

import numpy as np


def _basis(x, knots, degree=3, deriv=0):
    """Dense B-spline basis matrix (len(x), n) and optionally its derivative, by the Cox-de Boor recursion."""
    x = np.asarray(x, dtype=float)
    t = np.asarray(knots, dtype=float)
    n = len(t) - degree - 1
    x = np.clip(x, t[degree], t[n] - 1e-12 * max(1.0, abs(t[n])))
    span = np.clip(np.searchsorted(t, x, side="right") - 1, degree, n - 1)
    B = np.zeros((len(x), degree + 1))
    B[:, 0] = 1.0
    left = np.zeros((len(x), degree + 1))
    right = np.zeros((len(x), degree + 1))
    prev = None
    for j in range(1, degree + 1):
        if j == degree and deriv:
            prev = B[:, :degree].copy()
        left[:, j] = x - t[span + 1 - j]
        right[:, j] = t[span + j] - x
        saved = np.zeros(len(x))
        for r in range(j):
            denom = right[:, r + 1] + left[:, j - r]
            temp = np.where(denom != 0, B[:, r] / np.where(denom != 0, denom, 1.0), 0.0)
            B[:, r] = saved + right[:, r + 1] * temp
            saved = left[:, j - r] * temp
        B[:, j] = saved
    out = np.zeros((len(x), n))
    rows = np.arange(len(x))[:, None]
    cols = span[:, None] - degree + np.arange(degree + 1)[None]
    if not deriv:
        out[rows, cols] = B
        return out
    # derivative: p * (N_{i,p-1}/(t_{i+p}-t_i) - N_{i+1,p-1}/(t_{i+p+1}-t_{i+1}))
    D = np.zeros((len(x), degree + 1))
    for r in range(degree):
        i = span - degree + 1 + r                      # index of the degree-1 basis function prev[:, r]
        denom = t[i + degree] - t[i]
        val = np.where(denom != 0, degree * prev[:, r] / np.where(denom != 0, denom, 1.0), 0.0)
        D[:, r] -= val                                # contributes -N_{i,p-1} to basis i-1
        D[:, r + 1] += val                            # and +N_{i,p-1} to basis i
    out[rows, cols] = D
    return out


def clamped_knots(lo, hi, n, degree=3):
    """Open uniform knot vector for n basis functions on [lo, hi]."""
    inner = np.linspace(lo, hi, n - degree + 1)
    return np.concatenate([[lo] * degree, inner, [hi] * degree])


class FanSurface:
    def __init__(self, data):
        pv = data["pivot"]
        # a 2-number pivot (y, z) lies on the centre plane (body); a 3-number pivot (x, y, z) is offset to the side
        # of the car and mirrors with it (fenders, whose fan turns around the wheel axle)
        self.pivot = np.array([0.0, pv[-2], pv[-1]])
        self.pivot_x = float(pv[0]) if len(pv) == 3 else 0.0
        self.theta_range = tuple(data["theta_range"])
        self.phi_range = tuple(data.get("phi_range", (0.0, data.get("phi_max", 0.0))))
        self.phi_max = float(data.get("phi_max", self.phi_range[1]))
        self.rc_coef = np.array(data["rc_chebyshev"], dtype=float)
        self.rc_domain = tuple(data.get("rc_domain", data["theta_range"]))
        self.knots_theta = np.array(data["knots_theta"], dtype=float)
        self.knots_phi = np.array(data["knots_phi"], dtype=float)      # on [-phi_max, phi_max], symmetric
        self.coef = np.array(data["coef"], dtype=float)                # (n_theta, n_phi_unfolded), symmetric in phi

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as handle:
            return cls(json.load(handle))

    # ---- centre curve
    def _rc(self, theta, deriv=False):
        a, b = self.rc_domain
        u = (2 * np.asarray(theta, dtype=float) - a - b) / (b - a)
        val = np.polynomial.chebyshev.chebval(u, self.rc_coef)
        if not deriv:
            return val
        dcoef = np.polynomial.chebyshev.chebder(self.rc_coef)
        return val, np.polynomial.chebyshev.chebval(u, dcoef) * 2.0 / (b - a)

    # ---- rho and its partial derivatives
    def rho(self, theta, phi, derivs=False):
        theta = np.asarray(theta, dtype=float).ravel()
        phi = np.asarray(phi, dtype=float).ravel()
        Bt = _basis(theta, self.knots_theta)
        Bp = _basis(phi, self.knots_phi)
        r = np.einsum("ni,ij,nj->n", Bt, self.coef, Bp)
        if not derivs:
            return r
        dBt = _basis(theta, self.knots_theta, deriv=1)
        dBp = _basis(phi, self.knots_phi, deriv=1)
        return r, np.einsum("ni,ij,nj->n", dBt, self.coef, Bp), np.einsum("ni,ij,nj->n", Bt, self.coef, dBp)

    def evaluate(self, theta, phi, side=1.0, offset=0.0):
        """Points and unit outward normals for arrays theta, phi (same shape). side = +1 left half, -1 right half.
        offset moves the points along the normal (negative = inwards)."""
        shape = np.shape(theta)
        th = np.asarray(theta, dtype=float).ravel()
        ph = np.asarray(phi, dtype=float).ravel()
        rho, rho_t, rho_p = self.rho(th, ph, derivs=True)
        rc, rc_t = self._rc(th, deriv=True)
        ct, st, cp, sp = np.cos(th), np.sin(th), np.cos(ph), np.sin(ph)
        zero = np.zeros_like(th)
        er = np.stack([zero, -ct, st], axis=1)
        et = np.stack([zero, st, ct], axis=1)                 # d e_r / d theta
        ex = np.stack([np.full_like(th, side), zero, zero], axis=1)
        d = er * cp[:, None] + ex * sp[:, None]
        P = self.pivot + rc[:, None] * er + rho[:, None] * d
        P[:, 0] += side * self.pivot_x
        dP_t = rc_t[:, None] * er + rc[:, None] * et + rho_t[:, None] * d + (rho * cp)[:, None] * et
        dP_p = rho_p[:, None] * d + rho[:, None] * (-er * sp[:, None] + ex * cp[:, None])
        n = np.cross(dP_p, dP_t) * side
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-15
        if offset:
            P = P + n * offset
        return P.reshape(*shape, 3), n.reshape(*shape, 3)

    def locate(self, points, side=1.0, iterations=12):
        """(theta, phi) of the surface point on the ray from the centre curve through each given 3D point."""
        p = np.asarray(points, dtype=float).reshape(-1, 3) - self.pivot
        theta = np.arctan2(p[:, 2], -p[:, 1])           # C(theta) lies in the same plane, so theta is exact at once
        rc = self._rc(theta)
        radial = np.hypot(p[:, 1], p[:, 2]) - rc
        phi = np.arctan2(side * p[:, 0] - self.pivot_x, radial)
        return theta, phi

    def locate_xz(self, x, z, theta_lo, theta_hi, phi_hi=None, grid=220, iterations=25):
        """(theta, phi) of the surface points with the given x and z, searched between two fan planes (nose or tail,
        where the skin faces forwards or backwards and the side view cannot tell its points apart)."""
        x = np.atleast_1d(np.asarray(x, dtype=float))
        z = np.atleast_1d(np.asarray(z, dtype=float))
        phi_hi = (self.phi_max - 1e-3) if phi_hi is None else phi_hi
        tg = np.linspace(theta_lo, theta_hi, grid)
        pg = np.linspace(0.0, phi_hi, grid)
        TG, PG = np.meshgrid(tg, pg, indexing="ij")
        Pg, _ = self.evaluate(TG.ravel(), PG.ravel())
        th = np.empty(len(x))
        ph = np.empty(len(x))
        for start in range(0, len(x), 256):
            sl = slice(start, start + 256)
            d2 = (Pg[None, :, 0] - x[sl, None]) ** 2 + (Pg[None, :, 2] - z[sl, None]) ** 2
            k = d2.argmin(axis=1)
            th[sl], ph[sl] = TG.ravel()[k], PG.ravel()[k]
        e = 1e-5
        for _ in range(iterations):
            P, _ = self.evaluate(th, ph)
            Pt, _ = self.evaluate(th + e, ph)
            Pp, _ = self.evaluate(th, ph + e)
            a11, a12 = (Pt[:, 0] - P[:, 0]) / e, (Pp[:, 0] - P[:, 0]) / e
            a21, a22 = (Pt[:, 2] - P[:, 2]) / e, (Pp[:, 2] - P[:, 2]) / e
            r1, r2 = x - P[:, 0], z - P[:, 2]
            det = a11 * a22 - a12 * a21
            det = np.where(np.abs(det) > 1e-12, det, 1e-12)
            d_th = (r1 * a22 - a12 * r2) / det
            d_ph = (a11 * r2 - a21 * r1) / det
            lim = 0.02                                   # damped: never more than about one degree per step
            scale = np.minimum(1.0, lim / np.maximum(np.hypot(d_th, d_ph), 1e-12))
            th = np.clip(th + d_th * scale, theta_lo, theta_hi)
            ph = np.clip(ph + d_ph * scale, 0.0, phi_hi)
        return th, ph
