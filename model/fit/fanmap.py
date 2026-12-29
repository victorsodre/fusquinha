"""Geometry of the fan parametrisation shared by the fitting scripts (pure numpy)."""
import numpy as np


class Fan:
    """theta turns the half-plane around a transverse axis under the car; phi sweeps inside the plane from the
    centre line (0) to the side (90 deg) and under (towards 180 deg). Points: C(theta) + rho * dir(theta, phi)."""

    def __init__(self, pivot, theta, r_c):
        self.pivot = np.array([0.0, pivot[0], pivot[1]])
        self.theta = np.asarray(theta, dtype=float)
        self.r_c = np.asarray(r_c, dtype=float)

    def centre(self, theta):
        rc = np.interp(theta, self.theta, self.r_c)
        return self.pivot + rc[..., None] * self.er(theta)

    @staticmethod
    def er(theta):
        theta = np.asarray(theta, dtype=float)
        return np.stack([np.zeros_like(theta), -np.cos(theta), np.sin(theta)], axis=-1)

    def direction(self, theta, phi, side=1.0):
        theta, phi = np.broadcast_arrays(np.asarray(theta, dtype=float), np.asarray(phi, dtype=float))
        e = self.er(theta)
        d = e * np.cos(phi)[..., None]
        d[..., 0] = side * np.sin(phi)
        return d

    def point(self, theta, phi, rho, side=1.0):
        theta, phi, rho = np.broadcast_arrays(np.asarray(theta, dtype=float), np.asarray(phi, dtype=float), np.asarray(rho, dtype=float))
        return self.centre(theta) + rho[..., None] * self.direction(theta, phi, side)


def inside_polygon(x, y, polygon):
    """Vectorised even-odd test: which points (x, y) lie inside the closed polygon [(x0, y0), ...]."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    poly = np.asarray(polygon, dtype=float)
    inside = np.zeros(x.shape, dtype=bool)
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        crosses = ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-300) + xi)
        inside ^= crosses
        j = i
    return inside
