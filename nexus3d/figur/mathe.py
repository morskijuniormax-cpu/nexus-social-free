"""Small 3D math helpers (numpy): rotations, quaternions, bases, easing."""
import math

import numpy as np


def v(*a):
    return np.array(a, dtype=float)


def norm(a):
    n = np.linalg.norm(a)
    return a / n if n > 1e-12 else a * 0.0


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=float)


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=float)


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def euler(p, y, r, reihenfolge="zxy"):
    """Degrees. pitch about X, yaw about Z, roll about Y. Default order: yaw, then pitch, then roll."""
    R = {"x": rx(math.radians(p)), "y": ry(math.radians(r)), "z": rz(math.radians(y))}
    M = np.eye(3)
    for k in reihenfolge:
        M = M @ R[k]
    return M


def achse_winkel(achse, a):
    achse = norm(np.asarray(achse, dtype=float))
    x, y, z = achse
    c, s = math.cos(a), math.sin(a)
    C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]], dtype=float)


def von_nach(a, b):
    """Smallest rotation turning direction a into direction b."""
    a, b = norm(np.asarray(a, float)), norm(np.asarray(b, float))
    c = float(np.dot(a, b))
    if c > 1 - 1e-9:
        return np.eye(3)
    if c < -1 + 1e-9:
        o = np.cross(a, [1, 0, 0])
        if np.linalg.norm(o) < 1e-6:
            o = np.cross(a, [0, 1, 0])
        return achse_winkel(o, math.pi)
    return achse_winkel(np.cross(a, b), math.acos(c))


def basis(achse_ziel, vor_ziel, achse_rest, vor_rest):
    """Rotation that maps the rest frame (bone axis, forward hint) onto the target frame."""
    a1 = norm(np.asarray(achse_ziel, float))
    f1 = np.asarray(vor_ziel, float) - a1 * np.dot(vor_ziel, a1)
    if np.linalg.norm(f1) < 1e-9:
        return von_nach(achse_rest, achse_ziel)
    f1 = norm(f1)
    a0 = norm(np.asarray(achse_rest, float))
    f0 = norm(np.asarray(vor_rest, float) - a0 * np.dot(vor_rest, a0))
    B1 = np.column_stack([a1, f1, np.cross(a1, f1)])
    B0 = np.column_stack([a0, f0, np.cross(a0, f0)])
    return B1 @ B0.T


def quat(M):
    m = M
    t = m[0, 0] + m[1, 1] + m[2, 2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s]
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s]
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s]
    return np.array(q)


def quat_mat(q):
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp_mat(A, B, w):
    qa, qb = quat(A), quat(B)
    if np.dot(qa, qb) < 0:
        qb = -qb
    c = float(np.clip(np.dot(qa, qb), -1, 1))
    if c > 0.9995:
        q = qa + (qb - qa) * w
    else:
        th = math.acos(c)
        q = (math.sin((1 - w) * th) * qa + math.sin(w * th) * qb) / math.sin(th)
    return quat_mat(q)


def glatt(x):
    """Smoothstep 0..1."""
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def glatt5(x):
    """Minimum-jerk (quintic) ease 0..1: zero velocity and acceleration at both ends."""
    x = min(1.0, max(0.0, x))
    return x * x * x * (10 - 15 * x + 6 * x * x)


def mix(a, b, w):
    return a + (b - a) * w


def winkel_diff(a, b):
    return (b - a + math.pi) % (2 * math.pi) - math.pi
