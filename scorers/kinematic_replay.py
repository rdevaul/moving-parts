#!/usr/bin/env python3
"""Stage 1/2 analyser: replay a cell's pour motion through its own kinematics.

Drives the arm described by out/kinematics.json through the joint-space
waypoints of out/pour.json (schema cadbakeoff-pour/1, below), moving the
bodies in out/assembly/ with forward kinematics. At every sample it checks
collisions, joint limits, pour geometry, actuator torque and tipping, and it
checks the load case (the 1 kg object at >= 0.75 m) the same way. The agent's
own IK, collision and torque claims are not trusted: the waypoints are
replayed, and masses come from the meshes.

Forward kinematics. Joint origins and axes are in the brief's frame with the
mechanism in the assembled pose, so each link's motion is a product of
rotations (or translations) about those assembled-pose axes, applied root to
leaf: M_child = M_parent . R(origin, axis, q - q_assembled). Mimic joints
follow ratio x master + offset; joints not named in a waypoint stay at their
assembled value. A joint that closes a loop is not used for FK.

Collisions (python-fcl, mesh against mesh, boolean). Checked between bodies
on different links, between every body and the table (z < -TABLE_EPS), the
cup and the bottle. Allowed, and reported:
  - body pairs already touching in the assembled pose (gear meshes, bearing
    seats, the screw in its hole), as a MoveIt-style allowed-collision matrix;
  - the bottle against the gripper subtree from the grasp waypoint on.

Grasp. At the grasp waypoint the bottle must be within --grasp-tol of bodies
on at least two links of the gripper subtree (both jaws, or a jaw and the
palm). From then on it moves rigidly with the carry link.

Pour geometry, with the scene's bottle (prop frame: Z up, origin at the base
centre, mouth at the prop's height):
  - tilt is the angle between the bottle axis and +Z;
  - at every sample with tilt >= --spill-tilt the mouth must be within
    (cup inner radius - --rim-margin) of the cup axis and above the rim;
  - the motion must reach --min-tilt.

Mass properties. Each body's volume and centroid come from its mesh. Printed
parts (a file of that name in out/parts/) are PET-G at 1.27 g/cm^3 times
--fill (solid-equivalent fraction); a body whose BOM part_number is a catalog
servo has the catalog mass at its centroid; every other purchased body is
steel at 7.85 g/cm^3. The carried bottle has its catalog full mass and COM;
the load case hangs the catalog 1 kg object at the tool point.

Statics (quasi-static, gravity only, ideal gears). Each joint's holding
torque is axis . sum over its subtree of (com - origin) x m g. Joints coupled
by mimic form a group; the group's motor is its actuated joint, and by
virtual work it sees sum_j torque_j x dq_j/dq_motor. If a group has more than
one actuated joint (a contract violation kinematics_check reports), the
fastest-turning one is taken as the motor and a warning is given. Every motor
must stay under --stall-fraction of the catalog MX-106R stall torque at
--voltage.

Tipping. The support polygon is the convex hull of the root link's vertices
within 0.5 mm of the table. The whole system's centre of mass, payload
included, must stay inside it; the margin is its distance to the nearest
edge.

Pour file (cadbakeoff-pour/1):
  {"schema": "cadbakeoff-pour/1",
   "scene": {"bottle": {"prop": "water_bottle_500ml", "at": [x, y, 0]},
             "cup": {"prop": "cup", "at": [x, y, 0]}},
   "carry": {"object": "bottle", "link": "gripper", "grasp": "grasp"},
   "load_pose": {"joints": {...}},
   "waypoints": [{"name": "grasp", "joints": {"a1": 0, "g1": 18.8},
                  "tool_point": [x, y, z]}, ...]}
`load_pose` is optional (default: the assembled pose). `tool_point` on a
waypoint is optional: the agent's own FK claim, compared with ours.

Needs numpy and python-fcl (not stdlib, unlike the Stage 0/1 analysers).

Usage:
  python3 scorers/kinematic_replay.py out/kinematics.json out/assembly out/pour.json
      [--parts-dir out/parts] [--bom out/bom.csv]
      [--props cots/standins/props] [--catalog cots/catalog.json]
      [--substeps 8] [--spill-tilt 70] [--min-tilt 110] [--rim-margin 5]
      [--grasp-tol 1.0] [--fill 0.6] [--stall-fraction 0.8] [--voltage 12]
      [--json]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import struct
import sys

import numpy as np

import assembled_contacts

try:
    import fcl
except ImportError:  # pragma: no cover
    sys.exit("kinematic_replay: needs python-fcl (pip install python-fcl)")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TABLE_EPS = 0.05     # mm; a body resting on z = 0 is not in the table
FOOT_Z = 0.5         # mm; root-link vertices this close to the table support the arm
PETG_G_MM3 = 1.27e-3
STEEL_G_MM3 = 7.85e-3
GRAVITY = np.array([0.0, 0.0, -9.81])
LOAD_RADIUS_MM = 750.0
LOAD_RADIUS_TOL_MM = 0.01   # replayed FK lands a design aimed at 750 mm within float noise of it
MAX_ROBOT_MASS_KG = 10.0    # arm and base together, the 1 kg payload not included (added 2026-12-15)

# which replay checks make up each T4 check id (score_cell reads this)
CHECK_GROUPS = {
    "reach_and_pour": ["no_collisions", "within_limits", "grasp_contact", "pour_reaches_min_tilt",
                       "pour_mouth_over_cup"],
    "fk_from_annotations": ["fk_matches_claims"],
    "actuator_torque": ["load_at_0.75m", "torque_within_stall"],
    "static_stability": ["stable"],
    "total_mass": ["robot_mass_within_10kg"],
    "interference_assembled_pose": ["assembled_contacts_within_intent"],
}


# ---------------------------------------------------------------- meshes

def read_stl(path):
    """(n, 3, 3) float array of triangles; binary or ASCII."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + 50 * n == len(data):
            rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            return np.frombuffer(data, rec, count=n, offset=84)["v"].astype(float)
    vs = [list(map(float, ln.split()[1:4]))
          for ln in data.decode("ascii", "replace").splitlines()
          if ln.strip().startswith("vertex")]
    return np.array(vs, float).reshape(-1, 3, 3)


def volume_centroid(tris):
    """Signed volume (mm^3) and centroid of a closed triangle mesh."""
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    v = np.einsum("ij,ij->i", a, np.cross(b, c)) / 6.0
    vol = float(v.sum())
    if abs(vol) < 1e-9:
        return 0.0, tris.reshape(-1, 3).mean(0)
    return abs(vol), (v[:, None] * (a + b + c) / 4.0).sum(0) / vol


class Body:
    def __init__(self, name, link, tris):
        self.name, self.link, self.tris = name, link, tris
        verts, idx = np.unique(tris.reshape(-1, 3), axis=0, return_inverse=True)
        model = fcl.BVHModel()
        model.beginModel(len(verts), len(tris))
        model.addSubModel(verts, idx.reshape(-1, 3).astype(np.int32))
        model.endModel()
        self.obj = fcl.CollisionObject(model, fcl.Transform())
        lo, hi = verts.min(0), verts.max(0)
        self.corners = np.array([[x, y, z] for x in (lo[0], hi[0])
                                 for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        self.volume, self.centroid = volume_centroid(tris)
        self.feet = verts[verts[:, 2] <= FOOT_Z][:, :2]
        self.mass_g = 0.0

    def place(self, M):
        self.obj.setTransform(fcl.Transform(M[:3, :3], M[:3, 3]))
        c = self.corners @ M[:3, :3].T + M[:3, 3]
        self.lo, self.hi = c.min(0), c.max(0)


def overlap(a, b):
    return bool(np.all(a.lo <= b.hi) and np.all(b.lo <= a.hi))


def collide(a, b):
    return fcl.collide(a.obj, b.obj, fcl.CollisionRequest(), fcl.CollisionResult()) > 0


def distance(a, b):
    if collide(a, b):
        return 0.0
    return float(fcl.distance(a.obj, b.obj, fcl.DistanceRequest(), fcl.DistanceResult()))


# ---------------------------------------------------------------- kinematics

def axis_motion(joint, dq):
    """4x4 motion of a joint's child for a change dq (deg or mm) from the assembled value."""
    a = np.array(joint["axis"], float)
    a /= np.linalg.norm(a)
    M = np.eye(4)
    if joint["type"] == "prismatic":
        M[:3, 3] = a * dq
        return M
    t = math.radians(dq)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K
    o = np.array(joint["origin"], float)
    M[:3, :3], M[:3, 3] = R, o - R @ o
    return M


class Arm:
    def __init__(self, kin):
        self.kin = kin
        self.joints = {j["name"]: j for j in kin["joints"]}
        children = {j["child"] for j in kin["joints"]}
        self.root = kin.get("root") or next(
            lk["name"] for lk in kin["links"] if lk["name"] not in children)
        # spanning tree, root first; loop-closing joints set aside
        self.order, self.closing, seen = [], [], {self.root}
        todo = list(kin["joints"])
        while todo:
            progress = False
            for j in list(todo):
                if j["parent"] in seen and j["child"] not in seen:
                    self.order.append(j)
                    seen.add(j["child"])
                elif j["parent"] in seen and j["child"] in seen:
                    self.closing.append(j)
                else:
                    continue
                todo.remove(j)
                progress = True
            if not progress:
                break
        self.unreached = [j["name"] for j in todo]
        self.below = {lk["name"]: self.subtree(lk["name"]) for lk in kin["links"]}

    @staticmethod
    def assembled(j):
        return j.get("position_mm" if j["type"] == "prismatic" else "position_deg", 0.0)

    @staticmethod
    def limits(j):
        return j.get("limits_mm" if j["type"] == "prismatic" else "limits_deg")

    def values(self, given):
        """Every joint's value: given, else mimic of its master, else assembled.

        A given mimic joint whose master is not given sets the master (inverting
        the ratio), so a waypoint may name the arm joint of a geared pair.
        """
        given, out = dict(given), {}
        for _ in range(len(self.joints)):
            more = False
            for n, v in list(given.items()):
                m = self.joints.get(n, {}).get("mimic")
                if m and m["joint"] not in given and m.get("ratio"):
                    given[m["joint"]] = (float(v) - m.get("offset", 0.0)) / m["ratio"]
                    more = True
            if not more:
                break

        def val(name, depth=0):
            if name in out:
                return out[name]
            j = self.joints[name]
            if name in given:
                v = float(given[name])
            elif j.get("mimic") and depth < 32:
                m = j["mimic"]
                v = m.get("ratio", 1.0) * val(m["joint"], depth + 1) + m.get("offset", 0.0)
            else:
                v = self.assembled(j)
            out[name] = v
            return v

        for n in self.joints:
            val(n)
        return out

    def fk(self, q):
        M = {self.root: np.eye(4)}
        for j in self.order:
            dq = q[j["name"]] - self.assembled(j) if j["type"] != "fixed" else 0.0
            M[j["child"]] = M[j["parent"]] @ axis_motion(j, dq)
        return M

    def subtree(self, link):
        out, grow = {link}, True
        while grow:
            grow = False
            for j in self.order:
                if j["parent"] in out and j["child"] not in out:
                    out.add(j["child"])
                    grow = True
        return out

    def motor_groups(self):
        """[(motor, {joint: dq_joint/dq_motor}), ...] and warnings, from the mimic couplings."""
        movable = [n for n, j in self.joints.items() if j["type"] != "fixed"]
        adj = {n: [] for n in movable}
        for n in movable:
            m = self.joints[n].get("mimic")
            if m and m.get("joint") in adj:
                r = float(m.get("ratio", 1.0))
                adj[n].append((m["joint"], 1.0 / r if r else 0.0))  # dq_master = dq_n / r
                adj[m["joint"]].append((n, r))
        groups, seen, warnings = [], set(), []
        for start in movable:
            if start in seen:
                continue
            d, stack = {start: 1.0}, [start]
            while stack:
                cur = stack.pop()
                for nxt, r in adj[cur]:
                    if nxt not in d:
                        d[nxt] = d[cur] * r
                        stack.append(nxt)
            seen |= set(d)
            act = [n for n in d if self.joints[n].get("actuated") is True]
            if not act:
                continue
            # the motor side of a reduction turns fastest; on a tie, the side that mimics
            motor = max(act, key=lambda n: (round(abs(d[n]), 9), bool(self.joints[n].get("mimic"))))
            if len(act) > 1:
                warnings.append(f"coupled joints {sorted(act)} are all actuated; "
                                f"{motor!r} (fastest) taken as the motor")
            groups.append((motor, {n: d[n] / d[motor] for n in d}))
        return groups, warnings


def apply(M, p):
    return M[:3, :3] @ np.asarray(p, float) + M[:3, 3]


def hull2d(pts):
    """Convex hull, counter-clockwise (Andrew's monotone chain)."""
    pts = sorted(set(map(tuple, np.round(pts, 3))))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def hull_margin(hull, p):
    """Signed distance from p to the nearest edge of a CCW hull (positive inside)."""
    if len(hull) < 3:
        return -math.inf
    best = math.inf
    for i, a in enumerate(hull):
        b = hull[(i + 1) % len(hull)]
        e = np.subtract(b, a)
        n = np.array([-e[1], e[0]]) / np.linalg.norm(e)  # inward for CCW
        best = min(best, float(np.dot(np.subtract(p, a), n)))
    return best


# ---------------------------------------------------------------- statics

def statics(arm, M, q, bodies, extra, groups):
    """Holding torque per motor (N m) and the system COM, for link poses M.

    `extra` is [(mass_g, world_point, link)] for payloads.
    """
    masses = [(b.mass_g, apply(M[b.link], b.centroid), b.link) for b in bodies] + list(extra)
    total = sum(m for m, _, _ in masses)
    com = sum(m * p for m, p, _ in masses) / total if total else np.zeros(3)
    tau = {}
    for j in arm.order:
        if j["type"] == "fixed":
            continue
        P = M[j["parent"]]
        a = P[:3, :3] @ (np.array(j["axis"], float) / np.linalg.norm(j["axis"]))
        o = apply(P, j["origin"])
        sub = arm.below[j["child"]]
        if j["type"] == "prismatic":
            f = sum(m * 1e-3 * GRAVITY for m, _, lk in masses if lk in sub)
            tau[j["name"]] = -float(np.dot(a, f))
        else:
            t = sum(np.cross((p - o) * 1e-3, m * 1e-3 * GRAVITY) for m, p, lk in masses if lk in sub)
            tau[j["name"]] = -float(np.dot(a, t)) if np.ndim(t) else 0.0
    motors = {}
    for motor, d in groups:
        # ratios are in deg/deg (or mm/mm); a revolute-prismatic coupling would need units here
        motors[motor] = sum(tau.get(n, 0.0) * r for n, r in d.items())
    return motors, com, total


# ---------------------------------------------------------------- inputs

def load_json(path):
    with open(path) as f:
        return json.load(f)


def assign_masses(bodies, parts_dir, bom_path, catalog, fill):
    printed = {f[:-4] for f in os.listdir(parts_dir) if f.endswith(".stl")} if os.path.isdir(parts_dir) else set()
    part_no = {}
    if bom_path and os.path.exists(bom_path):
        with open(bom_path, newline="") as f:
            for row in csv.DictReader(f):
                part_no[row.get("item", "")] = (row.get("part_number") or "").strip()
    servo_mass = {k: v.get("mass_g") for k, v in catalog.get("servos", {}).items()}
    kinds = {"printed": 0, "servo": 0, "steel": 0}
    for b in bodies:
        item = b.name if b.name in printed or b.name in part_no else re.sub(r"-\d+$", "", b.name)
        if item in printed:
            b.mass_g, kind = b.volume * PETG_G_MM3 * fill, "printed"
        elif part_no.get(item) in servo_mass:
            b.mass_g, kind = float(servo_mass[part_no[item]]), "servo"
        else:
            b.mass_g, kind = b.volume * STEEL_G_MM3, "steel"
        b.kind = kind
        kinds[kind] += 1
    return kinds


def stall_torque(catalog, voltage):
    rows = catalog["servos"]["MX-106R"]["stall_torque"]
    return min(rows, key=lambda r: abs(r["voltage_V"] - voltage))


# ---------------------------------------------------------------- replay

def load_bodies(kin, arm, assembly_dir, report):
    """Every assembly STL as a Body on its link; problems go to report errors/warnings."""
    bodies, missing = [], []
    files = sorted(f[:-4] for f in os.listdir(assembly_dir) if f.endswith(".stl"))
    owners = {}
    for link in kin["links"]:
        for item in link.get("parts", []):
            owners.setdefault(item, set()).add(link["name"])
    for link in kin["links"]:
        names = link.get("bodies")
        if names is None:
            # no `bodies`: a part's files (item, item-N) go to the link only if no other link lists it
            names = [f for f in files for item in link.get("parts", [])
                     if len(owners[item]) == 1 and re.fullmatch(re.escape(item) + r"(-\d+)?", f)]
        for b in names:
            p = os.path.join(assembly_dir, b + ".stl")
            if os.path.exists(p):
                bodies.append(Body(b, link["name"], read_stl(p)))
            else:
                missing.append(b)
    if missing:
        report["warnings"].append(f"{len(missing)} link bodies have no STL: {missing[:8]}")
    listed = {b.name for b in bodies}
    unlisted = [f for f in files if f not in listed]
    if unlisted:
        report["errors"].append(f"{len(unlisted)} assembly STLs on no link (not moved, not checked): {unlisted[:8]}")
    dup = sorted({b.name for b in bodies if sum(c.name == b.name for c in bodies) > 1})
    if dup:
        report["errors"].append(f"bodies on more than one link: {dup[:8]}")
    if arm.unreached:
        report["errors"].append(f"joints not reachable from root: {arm.unreached}")
    return bodies


def unposed_links(kin, arm, bodies):
    """Links that carry a body or the tool point but hang from no joint reached from the root.

    The arm has no pose for them, so nothing on them can be replayed or simulated.
    """
    reached = {arm.root} | {j["child"] for j in arm.order}
    used = {b.link for b in bodies} | {kin["tool_point"]["link"]}
    return sorted(used - reached)


def refuse(report, error, checks):
    """Fill `report` for an arm that cannot be scored: the error, and every check unscored."""
    report["errors"].append(error)
    report["checks"] = {c: None for c in checks}
    report["pass"] = False
    return report


def refuse_unposed(report, unposed, root, checks):
    """`refuse` an arm with links it cannot pose."""
    report["unposed_links"] = unposed
    return refuse(report, f"links not connected to root {root!r}, so the arm cannot be posed and "
                          f"nothing was replayed: {unposed}", checks)



def run(kin_path, assembly_dir, pour_path, props_dir, catalog_path, parts_dir=None, bom_path=None,
        substeps=8, spill_tilt=70.0, min_tilt=110.0, rim_margin=5.0, grasp_tol=1.0,
        fill=0.6, stall_fraction=0.8, voltage=12.0):
    kin = load_json(kin_path)
    pour = load_json(pour_path)
    catalog = load_json(catalog_path)
    props = catalog["props"]
    out_dir = os.path.dirname(os.path.abspath(assembly_dir))
    parts_dir = parts_dir or os.path.join(out_dir, "parts")
    bom_path = bom_path or os.path.join(out_dir, "bom.csv")
    arm = Arm(kin)
    report = {"errors": [], "warnings": []}

    bodies = load_bodies(kin, arm, assembly_dir, report)
    unposed = unposed_links(kin, arm, bodies)
    if unposed:
        refuse_unposed(report, unposed, arm.root, [c for cs in CHECK_GROUPS.values() for c in cs])
        report["groups"] = {g: False for g in CHECK_GROUPS}
        report["group_checks"] = CHECK_GROUPS
        return report
    kinds = assign_masses(bodies, parts_dir, bom_path, catalog, fill)
    groups, gwarn = arm.motor_groups()
    report["warnings"] += gwarn
    stall = stall_torque(catalog, voltage)
    stall_limit = stall["torque_Nm"] * stall_fraction

    # support polygon from the root link, in the assembled (= every) pose
    feet = [b.feet for b in bodies if b.link == arm.root and len(b.feet)]
    hull = hull2d(np.vstack(feet)) if feet else []

    # scene props
    scene = {}
    for key, spec in pour["scene"].items():
        tris = read_stl(os.path.join(props_dir, spec["prop"] + ".stl"))
        body = Body(key, None, tris)
        T = np.eye(4)
        yaw = math.radians(spec.get("yaw_deg", 0.0))
        T[:3, :3] = [[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]]
        T[:3, 3] = spec["at"]
        body.place(T)
        scene[key] = {"body": body, "T": T, "Tw": T, "spec": spec, "data": props[spec["prop"]]}
    table = fcl.CollisionObject(fcl.Box(1e4, 1e4, 100.0),
                                fcl.Transform(np.array([0.0, 0.0, -50.0 - TABLE_EPS])))

    carry = pour.get("carry", {})
    carried, carry_link = carry.get("object"), carry.get("link", kin["tool_point"]["link"])
    grip_links = arm.subtree(carry_link)
    tp = kin["tool_point"]

    # allowed-collision matrix from the assembled pose
    M0 = arm.fk(arm.values({}))
    for b in bodies:
        b.place(M0[b.link])
    allowed, contact_pairs = set(), []
    for i, a in enumerate(bodies):
        for b in bodies[i + 1:]:
            if a.link != b.link and overlap(a, b) and collide(a, b):
                allowed.add((a.name, b.name))
                contact_pairs.append((a, b))
    report["allowed_contacts_assembled_pose"] = sorted(f"{a} / {b}" for a, b in allowed)
    # which of those contacts a real assembly can have (assembled_contacts.py)
    report["assembled_contacts"] = assembled_contacts.judge(contact_pairs, kin["joints"], catalog)

    rotary = {m for m, _ in groups if arm.joints[m]["type"] == "revolute"}

    def pose_statics(M, q, extra):
        """Revolute motors' torque (N m); a prismatic motor's force (N) is reported, not checked."""
        motors, com, total = statics(arm, M, q, bodies, extra, groups)
        return ({k: round(v, 3) for k, v in motors.items()},
                round(hull_margin(hull, com[:2]), 1), round(total / 1000, 3))

    def peak_torque(motors):
        return max((abs(v) for k, v in motors.items() if k in rotary), default=0.0)

    # load case: the 1 kg object at the tool point, at >= 0.75 m
    lq = arm.values(pour.get("load_pose", {}).get("joints", {}))
    LM = arm.fk(lq)
    ltp = apply(LM[tp["link"]], tp["origin"])
    load_g = float(props["test_object_1kg"]["mass_g"])
    lmot, lmargin, ltotal = pose_statics(LM, lq, [(load_g, ltp, tp["link"])])
    radius = float(np.hypot(ltp[0], ltp[1]))
    load = {"tool_point": [round(x, 1) for x in ltp], "radius_mm": round(radius, 3),
            "load_g": load_g, "motor_torque_Nm": lmot, "prismatic_motors_N": sorted(set(lmot) - rotary),
            "max_pct_stall": round(100 * peak_torque(lmot) / stall["torque_Nm"], 1),
            "stability_margin_mm": lmargin, "system_mass_kg": ltotal,
            "robot_mass_kg": round(ltotal - load_g / 1000, 3), "max_robot_mass_kg": MAX_ROBOT_MASS_KG}

    # samples: waypoints, plus joint-space interpolation between them
    wps = pour["waypoints"]
    names = [w["name"] for w in wps]
    grasp_i = names.index(carry["grasp"]) if carry.get("grasp") in names else None
    release_i = names.index(carry["release"]) if carry.get("release") in names else len(wps)
    if carried and grasp_i is None:
        report["errors"].append(f"carry.grasp {carry.get('grasp')!r} is not a waypoint")
    samples = []
    for i, w in enumerate(wps):
        q = arm.values(w["joints"])
        if i:
            qp = arm.values(wps[i - 1]["joints"])
            for s in range(1, substeps):
                f = s / substeps
                samples.append((i, f, {k: qp[k] + f * (q[k] - qp[k]) for k in q}))
        samples.append((i, 1.0, q))

    lim = {n: arm.limits(j) for n, j in arm.joints.items() if j["type"] != "fixed"}
    rel = None  # carried object in the carry link's frame, fixed at the grasp
    cup = scene.get("cup")
    rows, collisions, worst = [], {}, {"limit": [], "pour": []}
    max_tilt, grasp = 0.0, None
    peak = {"pct_stall": 0.0, "at": None, "motor": None}
    min_margin = {"mm": math.inf, "at": None}
    for wi, frac, q in samples:
        M = arm.fk(q)
        for b in bodies:
            b.place(M[b.link])
        at_wp = frac == 1.0
        holding = grasp_i is not None and grasp_i <= wi < release_i and (wi > grasp_i or at_wp)
        where = f"{names[wi]}@{frac:.2f}"
        extra = []
        if carried in scene:
            obj = scene[carried]
            if holding:
                if rel is None:
                    rel = np.linalg.inv(M[carry_link]) @ obj["T"]
                obj["Tw"] = M[carry_link] @ rel
                extra = [(float(obj["data"]["mass_full_g"]), apply(obj["Tw"], obj["data"]["com_full"]),
                          carry_link)]
            obj["body"].place(obj["Tw"])
            if holding and wi == grasp_i and at_wp:
                near = {}
                for b in bodies:
                    if b.link in grip_links:
                        d = distance(b, obj["body"]) if overlap_within(b, obj["body"], grasp_tol) else math.inf
                        if d <= grasp_tol:
                            near.setdefault(b.link, []).append(b.name)
                grasp = {"links_in_contact": sorted(near), "bodies": near, "tol_mm": grasp_tol}
        hits = []
        for i, a in enumerate(bodies):
            for b in bodies[i + 1:]:
                if a.link == b.link or (a.name, b.name) in allowed:
                    continue
                if overlap(a, b) and collide(a, b):
                    hits.append(f"{a.name} / {b.name}")
        for b in bodies:
            if b.lo[2] < -TABLE_EPS and fcl.collide(b.obj, table, fcl.CollisionRequest(), fcl.CollisionResult()):
                hits.append(f"{b.name} / table")
            for key, s in scene.items():
                if key == carried and holding and b.link in grip_links:
                    continue
                if overlap(b, s["body"]) and collide(b, s["body"]):
                    hits.append(f"{b.name} / {key}")
        if carried in scene and cup and carried != "cup":
            bb = scene[carried]["body"]
            if overlap(bb, cup["body"]) and collide(bb, cup["body"]):
                hits.append(f"{carried} / cup")
            lifted = scene[carried]["Tw"][2, 3] > 1.0
            if holding and lifted and bb.lo[2] < -TABLE_EPS and fcl.collide(
                    bb.obj, table, fcl.CollisionRequest(), fcl.CollisionResult()):
                hits.append(f"{carried} / table")
        for h in hits:
            collisions.setdefault(h, []).append(where)

        for n, lims in lim.items():
            if lims and not lims[0] - 1e-6 <= q[n] <= lims[1] + 1e-6:
                worst["limit"].append(f"{n}={q[n]:.2f} outside [{lims[0]}, {lims[1]}] at {where}")

        motors, margin, _ = pose_statics(M, q, extra)
        pct = peak_torque(motors) / stall["torque_Nm"] * 100
        if pct > peak["pct_stall"]:
            peak = {"pct_stall": round(pct, 1), "at": where,
                    "motor": max(rotary, key=lambda k: abs(motors[k]))}
        if margin < min_margin["mm"]:
            min_margin = {"mm": margin, "at": where}

        row = {"waypoint": names[wi], "frac": round(frac, 3),
               "tool_point": [round(x, 2) for x in apply(M[tp["link"]], tp["origin"])],
               "collisions": hits, "motor_torque_Nm": motors, "stability_margin_mm": margin}
        if carried in scene:
            Tw = scene[carried]["Tw"]
            tilt = math.degrees(math.acos(max(-1.0, min(1.0, Tw[2, 2]))))
            mouth = apply(Tw, [0, 0, scene[carried]["data"]["height"]])
            row["tilt_deg"], row["mouth"] = round(tilt, 2), [round(x, 1) for x in mouth]
            if holding:
                max_tilt = max(max_tilt, tilt)
            if cup and tilt >= spill_tilt:
                c = cup["data"]
                d = float(np.hypot(*(mouth[:2] - cup["T"][:2, 3])))
                row["mouth_to_cup_axis_mm"] = round(d, 1)
                rmax, rim = c["inner_diameter"] / 2 - rim_margin, cup["T"][2, 3] + c["height"]
                if not (d <= rmax and mouth[2] >= rim):
                    worst["pour"].append(f"tilt {tilt:.0f} deg at {where}: mouth {d:.1f} mm from cup axis"
                                         f" (max {rmax:.0f}), z {mouth[2]:.0f} (rim {rim:.0f})")
        if at_wp and "tool_point" in wps[wi]:
            row["tool_point_claim_error_mm"] = round(float(np.linalg.norm(
                np.array(row["tool_point"]) - wps[wi]["tool_point"])), 3)
        rows.append(row)

    claim_err = [r["tool_point_claim_error_mm"] for r in rows if "tool_point_claim_error_mm" in r]
    pour_peak = peak["pct_stall"] * stall["torque_Nm"] / 100
    lpeak = peak_torque(lmot)
    report.update({
        "bodies": len(bodies), "links": len(kin["links"]), "body_kinds": kinds,
        "fk_joints": len(arm.order), "loop_closing_joints": [j["name"] for j in arm.closing],
        "motors": {m: {k: round(v, 4) for k, v in d.items()} for m, d in groups},
        "samples": len(samples), "substeps": substeps,
        "assumptions": {"petg_g_cm3": PETG_G_MM3 * 1e3, "fill": fill, "steel_g_cm3": STEEL_G_MM3 * 1e3,
                        "stall": stall, "stall_fraction": stall_fraction, "ideal_gears": True},
        "support_polygon_mm": [list(p) for p in hull],
        "load_case": load,
        "collisions": {k: {"count": len(v), "first": v[0], "last": v[-1]} for k, v in sorted(collisions.items())},
        "limit_violations": worst["limit"],
        "grasp": grasp,
        "pour": {"max_tilt_deg": round(max_tilt, 1), "min_tilt_deg": min_tilt,
                 "spill_tilt_deg": spill_tilt, "rim_margin_mm": rim_margin,
                 "violations": worst["pour"], "peak_motor": peak,
                 "min_stability_margin": min_margin},
        "tool_point_claim_max_error_mm": max(claim_err) if claim_err else None,
        "trace": rows,
    })
    checks = {
        "no_collisions": not collisions,
        "within_limits": not worst["limit"],
        "grasp_contact": bool(grasp) and len(grasp["links_in_contact"]) >= 2,
        "pour_reaches_min_tilt": max_tilt >= min_tilt,
        "pour_mouth_over_cup": not worst["pour"],
        "fk_matches_claims": not claim_err or max(claim_err) <= 1.0,
        "load_at_0.75m": radius >= LOAD_RADIUS_MM - LOAD_RADIUS_TOL_MM,
        "torque_within_stall": lpeak <= stall_limit and pour_peak <= stall_limit,
        "stable": lmargin > 0 and min_margin["mm"] > 0,
        "robot_mass_within_10kg": load["robot_mass_kg"] <= MAX_ROBOT_MASS_KG,
        "assembled_contacts_within_intent": report["assembled_contacts"]["pass"],
    }
    report["checks"] = checks
    report["groups"] = {g: all(checks[c] for c in cs) for g, cs in CHECK_GROUPS.items()}
    report["group_checks"] = CHECK_GROUPS
    report["pass"] = all(checks.values()) and not report["errors"]
    return report


def overlap_within(a, b, tol):
    return bool(np.all(a.lo - tol <= b.hi) and np.all(b.lo - tol <= a.hi))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("kinematics")
    ap.add_argument("assembly_dir")
    ap.add_argument("pour")
    ap.add_argument("--parts-dir")
    ap.add_argument("--bom")
    ap.add_argument("--props", default=os.path.join(REPO, "cots", "standins", "props"))
    ap.add_argument("--catalog", default=os.path.join(REPO, "cots", "catalog.json"))
    ap.add_argument("--substeps", type=int, default=8)
    ap.add_argument("--spill-tilt", type=float, default=70.0)
    ap.add_argument("--min-tilt", type=float, default=110.0)
    ap.add_argument("--rim-margin", type=float, default=5.0)
    ap.add_argument("--grasp-tol", type=float, default=1.0)
    ap.add_argument("--fill", type=float, default=0.6)
    ap.add_argument("--stall-fraction", type=float, default=0.8)
    ap.add_argument("--voltage", type=float, default=12.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    r = run(a.kinematics, a.assembly_dir, a.pour, a.props, a.catalog, a.parts_dir, a.bom,
            a.substeps, a.spill_tilt, a.min_tilt, a.rim_margin, a.grasp_tol,
            a.fill, a.stall_fraction, a.voltage)
    if a.json:
        print(json.dumps(r, indent=2))
        return 0 if r["pass"] else 1
    if r.get("unposed_links"):
        for e in r["errors"]:
            print("ERROR", e)
        print("FAIL")
        return 1
    print(f"bodies {r['bodies']} on {r['links']} links {r['body_kinds']}; {r['samples']} samples "
          f"({r['substeps']} per segment); {len(r['allowed_contacts_assembled_pose'])} contacts allowed")
    for e in r["errors"]:
        print("ERROR", e)
    for w in r["warnings"]:
        print("warn ", w)
    ac = r["assembled_contacts"]
    if ac["error"]:
        print("ERROR", ac["error"])
    else:
        print(f"assembled-pose contacts: {ac['counts']}")
    for x in ac["interferences"][:12]:
        print(f"interference {x['pair']}: {x.get('volume_mm3')} mm^3, {x.get('thickness_mm')} mm thick"
              + (f", out to {x['max_r_from_axis_mm']} mm from {x['joint']}'s axis" if "max_r_from_axis_mm" in x else "")
              + (f" ({x['why']})" if "why" in x else ""))
    for k, v in r["collisions"].items():
        print(f"collision {k}: {v['count']} samples, {v['first']} .. {v['last']}")
    for v in r["limit_violations"][:10]:
        print("limit", v)
    for v in r["pour"]["violations"][:10]:
        print("pour ", v)
    lc = r["load_case"]
    print(f"load case: tool point r = {lc['radius_mm']} mm, system {lc['system_mass_kg']} kg "
          f"(robot {lc['robot_mass_kg']} kg of at most {lc['max_robot_mass_kg']}), "
          f"peak {lc['max_pct_stall']}% of stall, tipping margin {lc['stability_margin_mm']} mm")
    print(f"  motor torques (N m): {lc['motor_torque_Nm']}")
    p = r["pour"]
    print(f"pour: max tilt {p['max_tilt_deg']} deg; peak {p['peak_motor']['pct_stall']}% of stall "
          f"({p['peak_motor']['motor']} at {p['peak_motor']['at']}); min tipping margin "
          f"{p['min_stability_margin']['mm']} mm at {p['min_stability_margin']['at']}")
    print(f"grasp: {r['grasp'] and r['grasp']['links_in_contact']}; tool point vs claims: "
          f"{r['tool_point_claim_max_error_mm']} mm")
    for k, v in r["checks"].items():
        print(f"  {'PASS' if v else 'FAIL'}  {k}")
    print("PASS" if r["pass"] else "FAIL")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
