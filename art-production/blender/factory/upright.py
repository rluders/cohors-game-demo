"""Which way is up in a building made from one tilted picture. Only NumPy, so the service and Blender share it."""
import math

import numpy as np

MOST = 45  # degrees that a picture can lean


def find_up(points, faces):
    """Unit vector: the direction that most of the surface agrees with. Floors and roofs face along it, walls stand at a right
    angle to it. The ground pad alone is no guide: it is often broken, or has pipes hanging below it."""
    t = points[faces].astype(np.float64)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area = np.linalg.norm(n, axis=1)
    n, area = n[area > 0] / area[area > 0, None], area[area > 0]
    key, at = np.unique(np.round(n * 60).astype(np.int32), axis=0, return_inverse=True)  # about one degree
    weight = np.bincount(at.ravel(), area)
    n = np.stack([np.bincount(at.ravel(), area * n[:, i]) for i in range(3)], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    best, reach, step, soft = np.array([0.0, 0.0, 1.0]), math.radians(MOST), math.radians(2), math.radians(3)
    for _ in range(3):
        side = np.cross(best, [0.0, 1.0, 0.0] if abs(best[1]) < 0.9 else [1.0, 0.0, 0.0])
        side /= np.linalg.norm(side)
        other = np.cross(best, side)
        g = np.arange(-reach, reach + step / 2, step)
        u, v = (x.ravel() for x in np.meshgrid(g, g))
        inside = np.hypot(u, v) <= reach + 1e-9
        d = best + np.tan(u[inside])[:, None] * side + np.tan(v[inside])[:, None] * other
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        lean = np.arcsin(np.clip(np.abs(d @ n.T), 0, 1))  # 0 for a wall, a quarter turn for a floor
        score = (np.exp(-((math.pi / 2 - lean) / soft) ** 2) + 0.7 * np.exp(-(lean / soft) ** 2)) @ weight
        best = d[score.argmax()]
        reach, step, soft = step * 1.5, step / 5, soft / 2
    return best
