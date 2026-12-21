"""T4's required range of motion (added 2026-12-13): minimum joint ranges and two required poses.

Every angle is measured from the arm's own geometry, so it does not depend on where a design puts
its joint zeros. The six arm joints are the ones named a1 ... a6 in out/kinematics.json, base out;
for a geared joint that is the arm-side (output) joint.

  shoulder point  S   a2's origin          upper arm  S -> E, seen along a2's axis
  elbow point     E   a3's origin          forearm    a4's axis, pointed from E toward W
  wrist centre    W   the point on a5's axis nearest a4's axis
  tool axis           a6's axis, pointed from W toward the tool point

  elbow included angle   at E, between the directions to S and along the forearm, seen along
                         a3's axis: 180 deg with the arm straight, smaller as it folds
  wrist pitch            the forearm to the tool axis, signed about a5's axis: 0 with the tool in line

Requirements, each with the other joints at the load pose (as in the range-of-motion sweeps):

  rom_base_and_roll_spans    a1, a4 and a6 each declare at least 300 deg of range
  rom_shoulder_upright       a2 declares at least 150 deg, and inside it the upper arm points
                             straight up (within 1 deg)
  rom_wrist_pitch_both_ways  a5's declared range covers wrist pitch -90 ... +90 deg
  pose_folded                out/pour.json "poses.folded": elbow included angle 40 deg or less
  pose_top_pick              "poses.top_pick": tool axis within 5 deg of straight down, tool point
                             300 mm from a1's axis and 100 mm above the surface, each within 2 mm

Each pose must also be within every joint's limits, free of self-collision (contacts present in
the assembled pose allowed, as in the replay) and clear of the surface. The declared limits must
still sit inside the self-collision-free ranges (declared_limits_self_collision_free), so a span
here is a span the arm can actually sweep.

Pure geometry on a kinematic_replay.Arm (FK only; this module needs numpy, not fcl). The
collision test is passed in.
"""
from __future__ import annotations

import math

import numpy as np

ARM_JOINTS = ("a1", "a2", "a3", "a4", "a5", "a6")
MIN_SPAN_DEG = {"a1": 300.0, "a4": 300.0, "a6": 300.0}
SHOULDER_SPAN_DEG = 150.0
UPRIGHT_TOL_DEG = 1.0
WRIST_PITCH_DEG = 90.0
FOLD_MAX_DEG = 40.0
PICK_RADIUS_MM = 300.0
PICK_HEIGHT_MM = 100.0
PICK_TOL_MM = 2.0
PICK_AXIS_TOL_DEG = 5.0
ANGLE_EPS = 0.05     # deg; a requirement met to within float noise is met
SCAN_STEP_DEG = 0.25


def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def _perp(v, a):
    return v - a * (v @ a)


def _signed(u, v, a):
    u, v = _unit(u), _unit(v)
    return math.degrees(math.atan2(np.cross(u, v) @ a, u @ v))


def _unsigned(u, v):
    u, v = _unit(u), _unit(v)
    return math.degrees(math.acos(max(-1.0, min(1.0, float(u @ v)))))


def _nearest_on(p1, d1, p2, d2):
    """The point on line (p1, d1) nearest line (p2, d2); p1 when they are parallel."""
    w = p1 - p2
    b = d1 @ d2
    den = 1.0 - b * b
    if den < 1e-9:
        return p1
    t = (b * (d2 @ w) - (d1 @ w)) / den
    return p1 + t * d1


def apply(M, p):
    return M[:3, :3] @ np.asarray(p, float) + M[:3, 3]


def frames(arm, M, tool_point):
    """Points, axes and angles of the arm at link poses M (world frame, mm)."""
    J = arm.joints
    P, A = {}, {}
    for n in ARM_JOINTS:
        j = J[n]
        P[n] = apply(M[j["parent"]], j["origin"])
        A[n] = _unit(M[j["parent"]][:3, :3] @ np.asarray(j["axis"], float))
    T = apply(M[tool_point["link"]], tool_point["origin"])
    S, E = P["a2"], P["a3"]
    W = _nearest_on(P["a5"], A["a5"], P["a4"], A["a4"])
    fore = A["a4"] if A["a4"] @ (W - E) >= 0 else -A["a4"]
    tool = A["a6"] if A["a6"] @ (T - W) >= 0 else -A["a6"]
    upper = _perp(E - S, A["a2"])
    return {
        "tool_point": T,
        "elbow_included_deg": _unsigned(_perp(S - E, A["a3"]), _perp(fore, A["a3"])),
        "wrist_pitch_deg": _signed(_perp(fore, A["a5"]), _perp(tool, A["a5"]), A["a5"]),
        "upper_arm_from_vertical_deg": _unsigned(upper, np.array([0.0, 0.0, 1.0])),
        "tool_axis_from_down_deg": _unsigned(tool, np.array([0.0, 0.0, -1.0])),
        "tool_radius_mm": float(math.hypot(T[0], T[1])),
    }


def _scan(arm, base_q, name, lo, hi, tool_point, key):
    vals = np.arange(lo, hi + 1e-9, SCAN_STEP_DEG)
    if len(vals) == 0 or vals[-1] < hi - 1e-9:
        vals = np.append(vals, hi)
    out = []
    for v in vals:
        q = arm.values({**_given(arm, base_q, name), name: float(v)})
        out.append(frames(arm, arm.fk(q), tool_point)[key])
    return vals, np.array(out)


def _given(arm, q, moved):
    """Pose q as given joint values, leaving out the joints coupled to `moved` and every mimic."""
    groups, _ = arm.motor_groups()
    group = next((set(d) for _, d in groups if moved in d), {moved})
    return {n: v for n, v in q.items() if n not in group and not arm.joints[n].get("mimic")}


def _within_limits(arm, q):
    bad = []
    for n, j in arm.joints.items():
        lim = arm.limits(j)
        if lim and not (lim[0] - 1e-6 <= q[n] <= lim[1] + 1e-6):
            bad.append(f"{n} {q[n]:.2f} outside {lim}")
    return bad


def evaluate(arm, kin, pour, load_q, check):
    """(report, checks). check(q) -> (self-collision pairs, bodies through the surface)."""
    tp = kin["tool_point"]
    report, checks = {}, {}
    missing = [n for n in ARM_JOINTS if n not in arm.joints or arm.joints[n]["type"] != "revolute"]
    if missing:
        report["error"] = f"no revolute joint named {', '.join(missing)} in kinematics.json"
        for k in ("rom_base_and_roll_spans", "rom_shoulder_upright", "rom_wrist_pitch_both_ways",
                  "pose_folded", "pose_top_pick"):
            checks[k] = False
        return report, checks
    lim = {n: arm.limits(arm.joints[n]) or [-180.0, 180.0] for n in ARM_JOINTS}

    spans = {n: round(lim[n][1] - lim[n][0], 2) for n in MIN_SPAN_DEG}
    report["spans_deg"] = {n: {"declared": spans[n], "required": MIN_SPAN_DEG[n]} for n in MIN_SPAN_DEG}
    checks["rom_base_and_roll_spans"] = all(spans[n] >= MIN_SPAN_DEG[n] - ANGLE_EPS for n in MIN_SPAN_DEG)

    vals, up = _scan(arm, load_q, "a2", *lim["a2"], tp, "upper_arm_from_vertical_deg")
    i = int(np.argmin(up))
    sh_span = lim["a2"][1] - lim["a2"][0]
    report["shoulder"] = {"declared_span_deg": round(sh_span, 2), "required_span_deg": SHOULDER_SPAN_DEG,
                          "upper_arm_nearest_vertical_deg": round(float(up[i]), 2),
                          "at_a2_deg": round(float(vals[i]), 2)}
    checks["rom_shoulder_upright"] = bool(sh_span >= SHOULDER_SPAN_DEG - ANGLE_EPS
                                          and up[i] <= UPRIGHT_TOL_DEG + ANGLE_EPS)

    vals, pitch = _scan(arm, load_q, "a5", *lim["a5"], tp, "wrist_pitch_deg")
    pitch = np.degrees(np.unwrap(np.radians(pitch)))
    report["wrist"] = {"pitch_range_deg": [round(float(pitch.min()), 2), round(float(pitch.max()), 2)],
                       "required_deg": [-WRIST_PITCH_DEG, WRIST_PITCH_DEG],
                       "at_load_pose_deg": round(frames(arm, arm.fk(load_q), tp)["wrist_pitch_deg"], 2)}
    checks["rom_wrist_pitch_both_ways"] = bool(pitch.min() <= -WRIST_PITCH_DEG + ANGLE_EPS
                                               and pitch.max() >= WRIST_PITCH_DEG - ANGLE_EPS)

    poses = (pour or {}).get("poses") or {}
    for name, test in (("folded", _folded), ("top_pick", _top_pick)):
        p = poses.get(name)
        if not isinstance(p, dict) or not isinstance(p.get("joints"), dict):
            report[f"pose_{name}"] = {"error": f'out/pour.json has no "poses": {{"{name}": {{"joints": ...}}}}'}
            checks[f"pose_{name}"] = False
            continue
        q = arm.values(p["joints"])
        g = frames(arm, arm.fk(q), tp)
        hits, table = check(q)
        limits_bad = _within_limits(arm, q)
        ok, shape = test(g)
        report[f"pose_{name}"] = {
            **shape, "tool_point": [round(float(x), 2) for x in g["tool_point"]],
            "self_collisions": [f"{a} / {b}" for a, b in hits[:5]], "surface_contact": table[:5],
            "outside_limits": limits_bad[:5]}
        checks[f"pose_{name}"] = bool(ok and not hits and not table and not limits_bad)
    return report, checks


def _folded(g):
    e = g["elbow_included_deg"]
    return e <= FOLD_MAX_DEG + ANGLE_EPS, {"elbow_included_deg": round(e, 2), "required_max_deg": FOLD_MAX_DEG}


def _top_pick(g):
    T = g["tool_point"]
    dr, dz, ax = g["tool_radius_mm"] - PICK_RADIUS_MM, float(T[2]) - PICK_HEIGHT_MM, g["tool_axis_from_down_deg"]
    ok = abs(dr) <= PICK_TOL_MM + 1e-6 and abs(dz) <= PICK_TOL_MM + 1e-6 and ax <= PICK_AXIS_TOL_DEG + ANGLE_EPS
    return ok, {"tool_axis_from_down_deg": round(ax, 2), "required_max_deg": PICK_AXIS_TOL_DEG,
                "radius_error_mm": round(dr, 2), "height_error_mm": round(dz, 2), "tol_mm": PICK_TOL_MM}
