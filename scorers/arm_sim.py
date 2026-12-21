#!/usr/bin/env python3
"""Stage 2 prototype: range of motion, static and dynamic loads, from a cell's deliverables.

Takes the same inputs as kinematic_replay.py (out/kinematics.json, out/assembly,
out/pour.json, the parts, the BOM and the catalog) and goes further than its
quasi-static replay:

Range of motion (python-fcl, the exact assembly meshes). Every DOF is swept
alone from the load pose in --step-deg steps, past its declared limits, to
the first self-collision and the first table contact. Then --samples random
poses inside the declared limits are checked whole-arm. Contacts present in
the assembled pose are allowed, as in the replay.
The minimum ranges and the two required poses (folded, top_pick) are in
rom_required.py.

Model (MuJoCo). One body per link, with mass, COM and inertia tensor
integrated from the meshes at the replay's densities. Gear trains are reduced
to their output joint. A leaf link driven through a mimic coupling (a servo
pinion) is folded into its parent: its mass rides on the parent, and its spin
inertia goes to the output joint's armature through the ratio squared. So
does the servo's rotor, --rotor-inertia x 225^2 at the horn. That figure is
an assumption: ROBOTIS does not publish it. Coupled outputs that are both kept
(the two jaws) are tied by a joint equality. MuJoCo's FK and gravity torques
are checked against the replay's.

Static loads. At every collision-free sample, with the 1 kg object at the
tool point, the following are computed:
  - each motor's holding torque, against --stall-fraction of the 12 V stall;
  - each joint's reaction (axial and radial force, bending moment);
  - the gear-mesh force on each pinion;
  - the centre of pressure under the base.
A pinion with no bearing touching it in the assembled pose runs on the servo
horn alone. Its mesh force (tangential / cos 20 deg) is checked against the
horn's catalog radial rating.

Dynamic loads.
  - The trajectories: the pour waypoints, and a loaded full-range move of each
    DOF. Each is timed as rest-to-rest minimum-jerk segments, scaled by the
    fastest motor's no-load speed.
  - Inverse dynamics (gravity, inertia, Coriolis, armature) gives each
    motor's torque and speed. Utilisation is the torque over what the linear
    torque-speed line allows at that speed: stall x (1 - speed / no-load)
    when driving, and stall when braking.
  - The time scale is raised until peak utilisation is at most
    --stall-fraction. That gives each trajectory's minimum feasible duration.
  - At that timing the base reaction gives the dynamic centre of pressure,
    whose margin to the support polygon is the dynamic tipping check.
  - A forward simulation then runs the same trajectory. Each motor has a
    servo-like PD controller with torque clipped to the torque-speed line;
    the gains are an assumption, --kp-err-deg of error for full stall torque,
    critically damped. It reports tool-point tracking error and saturation.

Pour precision (the pour's forward simulation, at its fastest feasible timing):
  - The bottle mouth is followed in the simulation. At every sample where the
    planned tilt is at least the spill tilt, the error budget is the planned
    mouth's distance from the cup axis, plus the simulated mouth tracking
    error, plus backlash play at the mouth from every joint that is slack.
  - A joint is slack when its motor torque over that window changes sign or
    comes within --slack-fraction of stall of zero: nothing holds it against
    one flank. Its play is the horn backlash (catalog) divided by the gear
    reduction, plus --gear-backlash-mm at a printed gear's pitch circle.
  - Pass: the budget stays within the cup's inner radius minus the bottle
    neck's radius (the stream's edge inside the cup), and the mouth stays
    above the rim by the same error.

Not modelled: gear friction and efficiency (ideal gears, as in the replay),
backlash in the dynamics (added analytically, above), structural compliance, slosh, and contact in
the forward simulation (collisions are the fcl sweeps).

Needs numpy, python-fcl and mujoco.

Usage:
  python3 scorers/arm_sim.py out/kinematics.json out/assembly out/pour.json
      [--parts-dir out/parts] [--bom out/bom.csv] [--catalog cots/catalog.json]
      [--props cots/standins/props] [--samples 600] [--step-deg 1]
      [--rotor-inertia 1e-7] [--kp-err-deg 2] [--stall-fraction 0.8]
      [--voltage 12] [--gear-backlash-mm 0.2] [--slack-fraction 0.05]
      [--mjcf arm.xml] [--no-forward] [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kinematic_replay as kr  # noqa: E402
import rom_required  # noqa: E402

try:
    import mujoco
except ImportError:  # pragma: no cover
    sys.exit("arm_sim: needs mujoco (pip install mujoco)")

J3 = np.array([[2.0, 1.0, 1.0], [1.0, 2.0, 1.0], [1.0, 1.0, 2.0]])
PRESSURE_ANGLE = math.radians(20.0)
INTERNAL_RATIO = 225.0   # MX-106R gearbox, catalog
SEG_FLOOR_S = 0.05       # shortest trajectory segment
SPILL_TILT_DEG = 70.0    # as in the replay: from here on the bottle pours


# ---------------------------------------------------------------- mass properties

def mass_props(tris_mm, mass_kg):
    """COM (m) and inertia about the COM (kg m^2, world axes) of a closed mesh of uniform density."""
    t = tris_mm * 1e-3
    A = np.transpose(t, (0, 2, 1))          # columns are the triangle's corners
    det = np.linalg.det(A)                  # 6 x signed volume of the tetrahedron at the origin
    vol = det.sum() / 6.0
    if abs(vol) < 1e-15:
        return t.reshape(-1, 3).mean(0), np.zeros((3, 3))
    com = (det[:, None] * t.sum(1)).sum(0) / (24.0 * vol)
    C = np.einsum("n,nij,jk,nlk->il", det, A, J3, A) / 120.0 * (mass_kg / vol)
    I_o = np.trace(C) * np.eye(3) - C
    return com, I_o - mass_kg * (com @ com * np.eye(3) - np.outer(com, com))


def combine(items):
    """(mass, com, inertia about the combined COM) of [(m, c, I_c), ...]."""
    m = sum(i[0] for i in items)
    if m <= 0:
        return 0.0, np.zeros(3), np.zeros((3, 3))
    c = sum(i[0] * i[1] for i in items) / m
    I = np.zeros((3, 3))
    for mi, ci, Ii in items:
        d = ci - c
        I += Ii + mi * (d @ d * np.eye(3) - np.outer(d, d))
    return m, c, I


def cylinder_inertia(m, r, h):
    """Solid cylinder about its COM, axis z."""
    a = m * (3 * r * r + h * h) / 12.0
    return np.diag([a, a, m * r * r / 2.0])


# ---------------------------------------------------------------- the reduced model

class Sim:
    """MuJoCo model of the arm, gear trains reduced to their outputs."""

    def __init__(self, kin, arm, bodies, rotor_inertia):
        self.kin, self.arm = kin, arm
        groups, _ = arm.motor_groups()
        self.groups = groups
        children = {}
        for j in arm.order:
            children.setdefault(j["parent"], []).append(j)
        leaf = {lk["name"]: not children.get(lk["name"]) for lk in kin["links"]}
        group_of = {n: (motor, d) for motor, d in groups for n in d}

        # which joints are folded: a leaf link in a coupling that also drives a non-leaf link, or
        # that turns faster than another joint in it (a pinion on a leaf output). Leaf links that
        # turn alike (two jaws) are kept and tied by an equality.
        self.folded = set()
        for motor, d in groups:
            if len(d) < 2:
                continue
            slowest = min(abs(v) for v in d.values())
            branch = any(not leaf[arm.joints[n]["child"]] for n in d)
            self.folded |= {n for n in d if leaf[arm.joints[n]["child"]]
                            and (branch or abs(d[n]) > slowest * (1 + 1e-6))}
        owner = {arm.root: arm.root}
        self.kept = []
        for j in arm.order:
            merged = j["type"] == "fixed" or j["name"] in self.folded
            owner[j["child"]] = owner[j["parent"]] if merged else j["child"]
            if not merged:
                self.kept.append(j)
        self.owner = owner

        # mass properties per kept link, in the assembled pose (world axes)
        parts = {}
        for b in bodies:
            m = b.mass_g / 1000.0
            c, I = mass_props(b.tris, m)
            parts.setdefault(owner[b.link], []).append((m, c, I))
            b.mp = (m, c, I)
        self.link_mass = {k: combine(v) for k, v in parts.items()}

        # armature: the rotor and folded spin inertia, at the motor, reflected to the output DOF.
        # Energy: a joint turning d x the motor adds I d^2 at the motor; the motor's inertia J is
        # J / d_rep^2 at the output it drives (dq_motor = dq_rep / d_rep).
        self.armature = {j["name"]: 0.0 for j in self.kept}
        self.motor_dof = {}
        for motor, d in groups:
            kept = [n for n in d if n not in self.folded]
            rep = motor if motor in kept else kept[0]
            self.motor_dof[motor] = (rep, d, kept)
            J_motor = rotor_inertia * INTERNAL_RATIO ** 2           # at the servo output
            for n in d:
                if n in self.folded:
                    jt = arm.joints[n]
                    a = np.array(jt["axis"], float) / np.linalg.norm(jt["axis"])
                    o = np.array(jt["origin"], float) * 1e-3
                    m, c, I = combine([b.mp for b in bodies if b.link == jt["child"]])
                    r = (c - o) - ((c - o) @ a) * a
                    J_motor += (a @ I @ a + m * r @ r) * d[n] ** 2
            self.armature[rep] += J_motor / d[rep] ** 2
        self.group_of = group_of
        self.xml = self._xml()
        self.m = mujoco.MjModel.from_xml_string(self.xml)
        self.d = mujoco.MjData(self.m)
        self.dof = {j["name"]: self.m.jnt_dofadr[mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_JOINT, j["name"])]
                    for j in self.kept}
        self.qadr = {j["name"]: self.m.jnt_qposadr[mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_JOINT, j["name"])]
                     for j in self.kept}
        self.payload = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_BODY, "payload")
        self.base = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_BODY, arm.root)
        self.tool = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_SITE, "tool")

    # -- MJCF
    def origin(self, link):
        if link == self.arm.root:
            return np.zeros(3)
        j = next(j for j in self.kept if j["child"] == link)
        return np.array(j["origin"], float) * 1e-3

    def _xml(self, mesh_dir=None, body_meshes=None):
        tp = self.kin["tool_point"]
        tool_link = self.owner[tp["link"]]
        kids = {}
        for j in self.kept:
            kids.setdefault(self.owner[j["parent"]], []).append(j)

        def inertial(link):
            m, c, I = self.link_mass.get(link, (0.0, np.zeros(3), np.zeros(3)))
            if m <= 0:
                return '<inertial pos="0 0 0" mass="1e-6" diaginertia="1e-9 1e-9 1e-9"/>'
            p = c - self.origin(link)
            I = I + 1e-9 * np.eye(3)
            return (f'<inertial pos="{p[0]:.9g} {p[1]:.9g} {p[2]:.9g}" mass="{m:.9g}" '
                    f'fullinertia="{I[0,0]:.9g} {I[1,1]:.9g} {I[2,2]:.9g} {I[0,1]:.9g} {I[0,2]:.9g} {I[1,2]:.9g}"/>')

        def geoms(link):
            if not body_meshes:
                return ""
            o = self.origin(link)
            return "".join(f'<geom type="mesh" mesh="{n}" pos="{-o[0]:.9g} {-o[1]:.9g} {-o[2]:.9g}" '
                           f'contype="0" conaffinity="0" group="1" rgba="{rgba}"/>'
                           for n, rgba in body_meshes.get(link, []))

        def body(link, parent_origin, indent):
            o = self.origin(link)
            p = o - parent_origin
            out = [f'{indent}<body name="{link}" pos="{p[0]:.9g} {p[1]:.9g} {p[2]:.9g}">']
            j = next((j for j in self.kept if j["child"] == link), None)
            if j is not None:
                kind = "slide" if j["type"] == "prismatic" else "hinge"
                scale = 1e-3 if kind == "slide" else math.pi / 180
                lim = self.arm.limits(j)
                rng = f' range="{lim[0] * scale:.9g} {lim[1] * scale:.9g}" limited="true"' if lim else ""
                a = np.array(j["axis"], float) / np.linalg.norm(j["axis"])
                out.append(f'{indent}  <joint name="{j["name"]}" type="{kind}" axis="{a[0]:.9g} {a[1]:.9g} {a[2]:.9g}" '
                           f'ref="{self.arm.assembled(j) * scale:.9g}" armature="{self.armature[j["name"]]:.9g}"{rng}/>')
            out.append(f"{indent}  {inertial(link)}")
            g = geoms(link)
            if g:
                out.append(f"{indent}  {g}")
            if link == tool_link:
                t = np.array(tp["origin"], float) * 1e-3 - o
                out.append(f'{indent}  <site name="tool" pos="{t[0]:.9g} {t[1]:.9g} {t[2]:.9g}" size="0.005"/>')
                out.append(f'{indent}  <body name="payload" pos="0 0 0">'
                           '<inertial pos="0 0 0" mass="1e-9" diaginertia="1e-12 1e-12 1e-12"/></body>')
            for k in kids.get(link, []):
                out += body(k["child"], o, indent + "  ")
            out.append(f"{indent}</body>")
            return out

        eqs = []
        for motor, d in self.groups:
            kept = [n for n in d if n not in self.folded]
            rep = motor if motor in kept else kept[0]
            for n in kept:
                if n != rep:
                    eqs.append(f'<joint joint1="{n}" joint2="{rep}" polycoef="0 {d[n] / d[rep]:.9g} 0 0 0"/>')
        assets = ""
        if body_meshes:
            assets = (f'<compiler meshdir="{mesh_dir}"/><asset>' +
                      "".join(f'<mesh name="{n}" file="{n}.stl" scale="0.001 0.001 0.001"/>'
                              for v in body_meshes.values() for n, _ in v) + "</asset>")
        return "\n".join([
            '<mujoco model="cadbakeoff-arm">',
            '  <compiler angle="radian" inertiafromgeom="false" autolimits="true"/>',
            '  <option gravity="0 0 -9.81" integrator="implicitfast"/>',
            "  " + assets,
            "  <worldbody>",
            '    <geom name="table" type="plane" size="1.5 1.5 0.01" rgba="0.8 0.8 0.8 1" contype="0" conaffinity="0"/>',
            *body(self.arm.root, np.zeros(3), "    "),
            "  </worldbody>",
            "  <equality>" + "".join(eqs) + "</equality>",
            "</mujoco>"])

    def write_viewer_mjcf(self, path, assembly_dir, bodies):
        meshes = {}
        for b in bodies:
            rgba = "0.85 0.45 0.15 1" if b.kind == "printed" else ("0.15 0.15 0.15 1" if b.kind == "servo" else "0.7 0.7 0.75 1")
            meshes.setdefault(self.owner[b.link], []).append((b.name, rgba))
        xml = self._xml(os.path.abspath(assembly_dir), meshes)
        with open(path, "w") as f:
            f.write(xml)
        mujoco.MjModel.from_xml_string(xml)   # fails loudly if the viewer model does not load

    # -- state
    def qvec(self, values_deg):
        """MuJoCo qpos from full joint values (deg / mm)."""
        q = self.m.qpos0.copy()
        for j in self.kept:
            s = 1e-3 if j["type"] == "prismatic" else math.pi / 180
            q[self.qadr[j["name"]]] = values_deg[j["name"]] * s
        return q

    def set_payload(self, mass=0.0, com=None, inertia=None):
        """A rigid payload on the tool link: mass (kg), COM (m, tool-link frame), inertia about it (diag)."""
        self.m.body_sameframe[self.payload] = 0     # else MuJoCo ignores a COM set after compiling
        self.m.body_mass[self.payload] = max(mass, 1e-9)
        self.m.body_ipos[self.payload] = np.zeros(3) if com is None else com
        self.m.body_inertia[self.payload] = np.full(3, 1e-12) if inertia is None else np.maximum(inertia, 1e-12)

    def inverse(self, q, qd, qdd, reactions=False):
        """Generalized forces (per kept DOF) for the motion; with reactions, also link wrenches."""
        m, d = self.m, self.d
        m.opt.disableflags |= mujoco.mjtDisableBit.mjDSBL_CONSTRAINT
        d.qpos[:], d.qvel[:], d.qacc[:] = q, qd, qdd
        mujoco.mj_inverse(m, d)
        tau = d.qfrc_inverse.copy()
        if reactions:
            mujoco.mj_rnePostConstraint(m, d)
        return tau

    def motors(self, tau, qd):
        """{motor: (torque at the servo output N m, speed rad/s)} from per-DOF forces."""
        out = {}
        for motor, (rep, d, kept) in self.motor_dof.items():
            t = sum(tau[self.dof[n]] * d[n] for n in kept)
            out[motor] = (t, qd[self.dof[rep]] / d[rep])
        return out

    def wrench_at(self, body, point):
        """(force, moment about point) the parent exerts on body's subtree, world frame (after inverse(reactions=True))."""
        d = self.d
        c = d.subtree_com[self.m.body_rootid[body]]
        f = d.cfrc_int[body]
        M, F = f[:3], f[3:]
        return F.copy(), M + np.cross(c - point, F)


# ---------------------------------------------------------------- collisions

class Checker:
    def __init__(self, arm, bodies, allowed):
        self.arm, self.bodies, self.allowed = arm, bodies, allowed
        self.verts = [np.unique(b.tris.reshape(-1, 3), axis=0) for b in bodies]
        self.link = np.array([b.link for b in bodies])
        self.ok = np.array([[(a.name, b.name) in allowed or (b.name, a.name) in allowed
                             for b in bodies] for a in bodies])

    def check(self, M):
        """(self-collision pairs, bodies through the table) at link poses M."""
        bs = self.bodies
        for b in bs:
            b.place(M[b.link])
        lo = np.array([b.lo for b in bs])
        hi = np.array([b.hi for b in bs])
        ov = np.all(lo[:, None, :] <= hi[None, :, :], 2) & np.all(lo[None, :, :] <= hi[:, None, :], 2)
        ov &= self.link[:, None] != self.link[None, :]
        ov &= ~self.ok
        hits = []
        for i, j in zip(*np.nonzero(np.triu(ov, 1))):
            if kr.collide(bs[i], bs[j]):
                hits.append((bs[i].name, bs[j].name))
        table = []
        for n in np.nonzero(lo[:, 2] < -kr.TABLE_EPS)[0]:
            Mb = M[bs[n].link]
            if (self.verts[n] @ Mb[2, :3] + Mb[2, 3]).min() < -kr.TABLE_EPS:
                table.append(bs[n].name)
        return hits, table


# ---------------------------------------------------------------- trajectories

class Traj:
    """Rest-to-rest minimum-jerk segments through waypoints (kept-DOF qpos vectors)."""

    def __init__(self, points, durations, dofs):
        self.p, self.T, self.dofs = [np.asarray(p, float) for p in points], list(durations), dofs
        self.t0 = np.concatenate([[0.0], np.cumsum(self.T)])
        self.duration = float(self.t0[-1])

    def at(self, t):
        t = min(max(t, 0.0), self.duration)
        i = min(int(np.searchsorted(self.t0, t, side="right")) - 1, len(self.T) - 1)
        T = self.T[i]
        s = (t - self.t0[i]) / T
        a, b = self.p[i], self.p[i + 1]
        pos = s ** 3 * (10 - 15 * s + 6 * s * s)
        vel = 30 * s * s * (1 - s) ** 2 / T
        acc = 60 * s * (1 - s) * (1 - 2 * s) / T ** 2
        return a + (b - a) * pos, (b - a) * vel, (b - a) * acc


def timed(sim, points, scale, omega0):
    """Segment durations: the fastest motor at no-load speed at the min-jerk peak (1.875 x mean), times scale."""
    T = []
    for a, b in zip(points, points[1:]):
        t = SEG_FLOOR_S
        for motor, (rep, d, kept) in sim.motor_dof.items():
            dq_m = abs(b[sim.qadr[rep]] - a[sim.qadr[rep]]) / abs(d[rep])
            t = max(t, 1.875 * dq_m / omega0)
        T.append(t * scale)
    return T


def utilisation(tau_m, omega, stall, omega0):
    if tau_m * omega > 0:          # driving
        avail = stall * max(0.0, 1.0 - abs(omega) / omega0)
    else:                          # holding or braking
        avail = stall
    return abs(tau_m) / avail if avail > 0 else math.inf


# ---------------------------------------------------------------- analysis

def free_range(q0, lo, hi, lower_hit, upper_hit, revolute, step_deg):
    """The self-collision-free interval around q0, from the first hits either side (None for none).

    A revolute joint swept 180 degrees each way without a hit is free all the way round, so any
    declared range is inside it: report the declared range, and say so with the third value.
    """
    if revolute and lower_hit is None and upper_hit is None:
        return lo, hi, True
    free_hi = min(x for x in (upper_hit, q0 + 180.0) if x is not None) - step_deg
    free_lo = max(x for x in (lower_hit, q0 - 180.0) if x is not None) + step_deg
    return free_lo, free_hi, False


def pour_precision(rows, torques, play_rad, motor_output, stall, limit_mm, rim_z_mm, slack_fraction):
    """The pour's precision budget over the samples at or past the spill tilt.

    rows: per sample, (planned mouth distance from the cup axis mm, planned mouth z mm, simulated
    mouth error mm, {output dof: lever from its axis to the mouth, mm}); torques: per motor, its
    torques over the same samples; play_rad: per output dof, its backlash; motor_output: motor ->
    output dof.  A motor whose torque changes sign or comes within slack_fraction x stall of zero
    is slack, and its output's play counts at the mouth.
    """
    if not rows:
        return {"pass": False, "why": "the simulated pour never reaches the spill tilt"}
    slack = sorted(motor_output[k] for k, ts in torques.items()
                   if ts and (min(ts) < 0 < max(ts) or min(abs(t) for t in ts) < slack_fraction * stall))
    worst = None
    for d, z, err, lever in rows:
        play = sum(lever.get(n, 0.0) * play_rad.get(n, 0.0) for n in slack)
        total = d + err + play
        if worst is None or total > worst["budget_mm"]:
            worst = {"budget_mm": total, "planned_offset_mm": d, "tracking_mm": err, "backlash_mm": play,
                     "mouth_z_mm": z}
    low = min(z - err - sum(lever.get(n, 0.0) * play_rad.get(n, 0.0) for n in slack) for d, z, err, lever in rows)
    ok = worst["budget_mm"] <= limit_mm and low >= rim_z_mm
    return {"pass": bool(ok), "limit_mm": round(limit_mm, 1), "slack_joints": slack, "samples": len(rows),
            "worst": {k: round(v, 2) for k, v in worst.items()},
            "lowest_mouth_z_with_error_mm": round(low, 1), "rim_z_mm": round(rim_z_mm, 1)}


def run(kin_path, assembly_dir, pour_path, catalog_path, props_dir, parts_dir=None, bom_path=None,
        samples=600, step_deg=1.0, rotor_inertia=1e-7, kp_err_deg=2.0, stall_fraction=0.8,
        voltage=12.0, fill=0.6, mjcf=None, forward=True, seed=1, record=None,
        gear_backlash_mm=0.2, slack_fraction=0.05):
    kin = kr.load_json(kin_path)
    pour = kr.load_json(pour_path) if pour_path else {}
    catalog = kr.load_json(catalog_path)
    props = catalog["props"]
    out_dir = os.path.dirname(os.path.abspath(assembly_dir))
    parts_dir = parts_dir or os.path.join(out_dir, "parts")
    bom_path = bom_path or os.path.join(out_dir, "bom.csv")
    arm = kr.Arm(kin)
    report = {"errors": [], "warnings": [], "checks": {}}
    bodies = kr.load_bodies(kin, arm, assembly_dir, report)
    unposed = kr.unposed_links(kin, arm, bodies)
    if unposed:
        return kr.refuse_unposed(report, unposed, arm.root, [])
    groups, gwarn = arm.motor_groups()
    # The model is the spanning tree, without loop-closing joints. A geared joint that closes a
    # loop (joining two links another joint already joins, as a pinion and its output on the
    # same pair) has no joint in it to tie to its motor.
    closing = {j["name"]: j for j in arm.closing}
    looped = sorted(n for _, d in groups if len(d) > 1 for n in d if n in closing)
    if looped:
        pairs = [f"{n} ({closing[n]['parent']} -> {closing[n]['child']})" for n in looped]
        report["loop_closing_geared_joints"] = looped
        return kr.refuse(report, "geared joints that close a loop, so the model has no joint for them: "
                                 f"{pairs}; another joint already joins each pair of links. Give a pinion "
                                 "a link of its own.", [])
    kr.assign_masses(bodies, parts_dir, bom_path, catalog, fill)
    report["warnings"] += gwarn
    servo = catalog["servos"]["MX-106R"]
    stall = kr.stall_torque(catalog, voltage)["torque_Nm"]
    rpm = min(servo["no_load_speed_rpm"], key=lambda r: abs(r["voltage_V"] - voltage))["rpm"]
    omega0 = rpm * 2 * math.pi / 60
    horn_N = servo["radial_load_N"]["value"]
    limit = stall_fraction * stall

    sim = Sim(kin, arm, bodies, rotor_inertia)
    if mjcf:
        sim.write_viewer_mjcf(mjcf, assembly_dir, bodies)
    tp = kin["tool_point"]
    feet = [b.feet for b in bodies if b.link == arm.root and len(b.feet)]
    hull = kr.hull2d(np.vstack(feet)) if feet else []

    # allowed contacts, as in the replay
    M0 = arm.fk(arm.values({}))
    for b in bodies:
        b.place(M0[b.link])
    allowed = set()
    for i, a in enumerate(bodies):
        for b in bodies[i + 1:]:
            if a.link != b.link and kr.overlap(a, b) and kr.collide(a, b):
                allowed.add((a.name, b.name))
    checker = Checker(arm, bodies, allowed)

    report["model"] = {
        "dofs": [j["name"] for j in sim.kept],
        "folded_into_parent": sorted(sim.folded),
        "motors": {m: {"output_dof": rep, "dq_output_per_dq_motor": round(d[rep], 6)}
                   for m, (rep, d, kept) in sim.motor_dof.items()},
        "link_mass_kg": {k: round(v[0], 4) for k, v in sim.link_mass.items()},
        "armature_kgm2": {k: round(v, 6) for k, v in sim.armature.items()},
        "total_mass_kg": round(sum(v[0] for v in sim.link_mass.values()), 3),
    }

    # -- payloads
    load = props["test_object_1kg"]
    load_kg = load["mass_g"] / 1000.0
    load_I = np.diag(cylinder_inertia(load_kg, load["body_diameter"] / 2000.0, load["body_height"] / 1000.0))
    tool_link = sim.owner[tp["link"]]
    tool_local = np.array(tp["origin"], float) * 1e-3 - sim.origin(tool_link)

    lq = arm.values(pour.get("load_pose", {}).get("joints", {}))
    q_load = sim.qvec(lq)

    # -- consistency with the replay (FK and gravity torque at the load pose)
    sim.set_payload(load_kg, tool_local, load_I)
    tau = sim.inverse(q_load, np.zeros(sim.m.nv), np.zeros(sim.m.nv))
    mot = sim.motors(tau, np.zeros(sim.m.nv))
    LM = arm.fk(lq)
    ref, _, _ = kr.statics(arm, LM, lq, bodies, [(load["mass_g"], kr.apply(LM[tp["link"]], tp["origin"]), tp["link"])], groups)
    fk_err = float(np.linalg.norm(sim.d.site_xpos[sim.tool] * 1e3 - kr.apply(LM[tp["link"]], tp["origin"])))
    report["consistency_with_replay"] = {
        "tool_point_mm": round(fk_err, 4),
        "motor_torque_Nm": {k: [round(mot[k][0], 4), round(ref[k], 4)] for k in mot},
        "note": "[MuJoCo inverse dynamics, replay statics] at the load pose with 1 kg at the tool point"}
    worst = max(abs(mot[k][0] - ref[k]) for k in mot)
    if fk_err > 0.01 or worst > 0.01:
        report["errors"].append(f"MuJoCo model disagrees with the replay (tool {fk_err:.3f} mm, torque {worst:.4f} N m)")

    def coupled(given, n, v):
        """given with output DOF n at v, and the kept DOFs tied to it by an equality moved to match."""
        out = dict(given)
        out[n] = v
        for rep, d, kept in sim.motor_dof.values():
            if rep == n:
                for k in kept:
                    if k != rep:
                        out[k] = d[k] / d[rep] * v
        return out

    # ---------------------------------------------------------- range of motion
    # drive the output DOFs only: the replay's values() sets each motor from the output it drives
    base = {j["name"]: lq[j["name"]] for j in sim.kept}
    reps = [arm.joints[rep] for rep, _, _ in sim.motor_dof.values()]
    rom = {}
    for j in reps:
        n = j["name"]
        lo, hi = arm.limits(j) or (-180.0, 180.0)
        q0 = lq[n]
        res = {"declared": [lo, hi], "from": round(q0, 2)}
        for side, sgn, lim in (("upper", 1, hi), ("lower", -1, lo)):
            bound = q0 + sgn * 180.0 if j["type"] == "revolute" else lim
            self_hit = table_hit = None
            v = q0
            while (v - bound) * sgn < 0 and (self_hit is None or table_hit is None):
                v = v + sgn * step_deg
                hits, table = checker.check(arm.fk(arm.values(coupled(base, n, v))))
                if hits and self_hit is None:
                    self_hit = (round(v, 2), hits[:3])
                if table and table_hit is None:
                    table_hit = (round(v, 2), table[:3])
            res[side] = {
                "self_collision_at": self_hit[0] if self_hit else None, "self_pairs": self_hit[1] if self_hit else [],
                "table_contact_at": table_hit[0] if table_hit else None, "table_bodies": table_hit[1] if table_hit else []}
        free_lo, free_hi, full = free_range(q0, lo, hi, res["lower"]["self_collision_at"],
                                            res["upper"]["self_collision_at"], j["type"] == "revolute", step_deg)
        res["self_free"] = [round(free_lo, 2), round(free_hi, 2)]
        res["full_turn"] = full
        res["declared_inside_self_free"] = bool(free_lo <= lo + 1e-9 and hi <= free_hi + 1e-9)
        tlo = res["lower"]["table_contact_at"]
        thi = res["upper"]["table_contact_at"]
        res["declared_clear_of_table"] = bool((tlo is None or tlo < lo) and (thi is None or thi > hi))
        rom[n] = res
    report["rom_sweeps"] = rom

    # minimum ranges and the two required poses (rom_required.py)
    rom_req, rom_req_checks = rom_required.evaluate(arm, kin, pour, lq, lambda q: checker.check(arm.fk(q)))
    report["rom_required"] = rom_req

    # random whole-arm poses inside the declared limits (gripper held)
    rng = np.random.default_rng(seed)
    arm_dofs = [j for j in reps if j["child"] not in arm.subtree(sim.owner[tp["link"]]) or j["child"] == tool_link]
    free_poses, self_pairs, n_self, n_table = [], {}, 0, 0
    for _ in range(samples):
        given = {j["name"]: rng.uniform(*arm.limits(j)) for j in arm_dofs}
        q = arm.values(given)
        hits, table = checker.check(arm.fk(q))
        if hits:
            n_self += 1
            for a, b in hits:
                la, lb = sorted((next(x.link for x in bodies if x.name == a), next(x.link for x in bodies if x.name == b)))
                self_pairs[f"{la} / {lb}"] = self_pairs.get(f"{la} / {lb}", 0) + 1
        if table:
            n_table += 1
        if not hits and not table:
            free_poses.append(q)
    report["rom_samples"] = {
        "samples": samples, "dofs": [j["name"] for j in arm_dofs],
        "self_collision_fraction": round(n_self / samples, 3),
        "table_contact_fraction": round(n_table / samples, 3),
        "free": len(free_poses),
        "colliding_link_pairs": dict(sorted(self_pairs.items(), key=lambda kv: -kv[1])[:10])}

    # ---------------------------------------------------------- static loads
    gear = {}
    for motor, (rep, d, kept) in sim.motor_dof.items():
        for n in d:
            if n not in sim.folded:
                continue
            jf, jo = arm.joints[n], arm.joints[rep]
            af = np.array(jf["axis"], float) / np.linalg.norm(jf["axis"])
            ao = np.array(jo["axis"], float) / np.linalg.norm(jo["axis"])
            if abs(abs(af @ ao) - 1) > 1e-6:
                report["warnings"].append(f"{n}: pinion not parallel to {rep}; mesh force not computed")
                continue
            dv = np.subtract(jf["origin"], jo["origin"])
            centre = float(np.linalg.norm(dv - (dv @ af) * af))
            if centre < 0.5:   # coaxial: not a spur mesh (a planetary or harmonic stage has no pitch radius here)
                report["warnings"].append(f"{n}: pinion coaxial with {rep}; mesh force and gear backlash not computed")
                continue
            speed = abs(d[n] / d[rep])                 # pinion turns per output turn
            r_p = centre / (1 + speed)
            pin_bodies = {b.name for b in bodies if b.link == jf["child"]}
            bearings = sorted({x for pair in allowed for x in pair
                               if "bearing" in x and (set(pair) & pin_bodies)})
            gear[n] = {"output": rep, "pitch_radius_mm": round(r_p, 2), "reduction": round(speed, 4),
                       "outboard_bearings": bearings, "horn_only": not bearings,
                       "_r": r_p * 1e-3, "_dq": d[n]}

    def horn_forces(mot):
        out = {}
        for n, g in gear.items():
            motor = sim.group_of[n][0]
            t_pinion = mot[motor][0] / g["_dq"]       # torque on the pinion shaft
            ft = abs(t_pinion) / g["_r"]
            out[n] = ft / math.cos(PRESSURE_ANGLE)
        return out

    def reactions():
        out = {}
        for j in sim.kept:
            b = mujoco.mj_name2id(sim.m, mujoco.mjtObj.mjOBJ_BODY, j["child"])
            jid = mujoco.mj_name2id(sim.m, mujoco.mjtObj.mjOBJ_JOINT, j["name"])
            F, M = sim.wrench_at(b, sim.d.xanchor[jid])
            a = sim.d.xaxis[jid]
            out[j["name"]] = (abs(F @ a), float(np.linalg.norm(F - (F @ a) * a)),
                              float(np.linalg.norm(M - (M @ a) * a)))
        return out

    def cop_margin():
        F, M = sim.wrench_at(sim.base, np.zeros(3))
        if F[2] <= 0:
            return -math.inf, F
        p = np.array([-M[1] / F[2], M[0] / F[2]]) * 1e3
        return kr.hull_margin(hull, p), F

    statics = {"poses": len(free_poses) + 1, "motors": {}, "joints": {}, "horn": {}, "cop_margin_mm": None}
    worst_cop = math.inf
    sim.set_payload(load_kg, tool_local, load_I)
    zero = np.zeros(sim.m.nv)
    for q in [lq] + free_poses:
        tau = sim.inverse(sim.qvec(q), zero, zero, reactions=True)
        mot = sim.motors(tau, zero)
        M = arm.fk(q)
        radius = float(np.linalg.norm(kr.apply(M[tp["link"]], tp["origin"])[:2]))
        pose = {j["name"]: round(q[j["name"]], 1) for j in arm_dofs}
        for k, (t, _) in mot.items():
            s = statics["motors"].setdefault(k, {"max_Nm": 0.0})
            if abs(t) > s["max_Nm"]:
                s.update(max_Nm=round(abs(t), 3), pct_stall=round(100 * abs(t) / stall, 1),
                         tool_radius_mm=round(radius, 1), pose=pose)
        for k, (fa, fr, mb) in reactions().items():
            s = statics["joints"].setdefault(k, {"axial_N": 0.0, "radial_N": 0.0, "bending_Nm": 0.0})
            s["axial_N"] = round(max(s["axial_N"], fa), 1)
            s["radial_N"] = round(max(s["radial_N"], fr), 1)
            s["bending_Nm"] = round(max(s["bending_Nm"], mb), 2)
        for k, f in horn_forces(mot).items():
            s = statics["horn"].setdefault(k, {"max_N": 0.0})
            if f > s["max_N"]:
                s.update(max_N=round(f, 1), pose=pose)
        mg, _ = cop_margin()
        worst_cop = min(worst_cop, mg)
    statics["cop_margin_mm"] = round(worst_cop, 1)
    report["statics_1kg_over_workspace"] = statics
    report["gears"] = {k: {x: v for x, v in g.items() if not x.startswith("_")} for k, g in gear.items()}

    # backlash per output dof: the horn's, divided by the reduction, plus a printed gear's at its pitch circle
    horn_backlash = math.radians(servo["backlash_arcmin"] / 60.0)
    play_rad = {}
    for motor, (rep, d, kept) in sim.motor_dof.items():
        play_rad[rep] = horn_backlash * abs(d[rep])
        for g in gear.values():
            if g["output"] == rep:
                play_rad[rep] += gear_backlash_mm * 1e-3 / (g["_r"] * g["reduction"])

    # ---------------------------------------------------------- dynamics
    def evaluate(traj, payload_at, dt=0.005, detail=False):
        peak = {k: (0.0, None) for k in sim.motor_dof}
        info = {"horn_N": {}, "cop_margin_mm": math.inf, "motor_speed_frac": {}}
        cur = None
        for t in np.arange(0.0, traj.duration + 1e-9, dt):
            q, qd, qdd = traj.at(t)
            p = payload_at(t)
            if p is not cur:
                sim.set_payload(*p) if p else sim.set_payload()
                cur = p
            tau = sim.inverse(q, qd, qdd, reactions=detail)
            mot = sim.motors(tau, qd)
            for k, (tm, w) in mot.items():
                u = utilisation(tm, w, stall, omega0)
                if u > peak[k][0]:
                    peak[k] = (u, {"t_s": round(float(t), 3), "torque_Nm": round(tm, 3), "speed_rad_s": round(w, 3)})
                info["motor_speed_frac"][k] = max(info["motor_speed_frac"].get(k, 0.0), abs(w) / omega0)
            if detail:
                for k, f in horn_forces(mot).items():
                    info["horn_N"][k] = max(info["horn_N"].get(k, 0.0), f)
                mg, F = cop_margin()
                info["cop_margin_mm"] = min(info["cop_margin_mm"], mg)
        return max(u for u, _ in peak.values()), peak, info

    def fastest(points, payload_for):
        """Smallest time scale (>= 1: no-load speed at the peak) with utilisation <= stall_fraction."""
        best = None
        for s in reversed([1.06 ** k for k in range(90)]):     # slowest first
            traj = Traj(points, timed(sim, points, s, omega0), sim.kept)
            u, _, _ = evaluate(traj, payload_for(s), dt=0.01)
            if u > stall_fraction:
                break
            best = s
        return best

    def dynamic_case(points, payload_for, sim_forward, name=None, probe=None):
        s = fastest(points, payload_for)
        if s is None:
            return {"feasible": False, "why": "over the torque limit even at 1/180 of full speed (gravity-bound)"}
        traj = Traj(points, timed(sim, points, s, omega0), sim.kept)
        u, peak, info = evaluate(traj, payload_for(s), dt=0.002, detail=True)
        out = {"feasible": True, "duration_s": round(traj.duration, 2), "time_scale": round(s, 3),
               "peak_utilisation": round(u, 3),
               "limiting_motor": max(peak, key=lambda k: peak[k][0]),
               "motors": {k: {"utilisation": round(v[0], 3), **(v[1] or {}),
                              "peak_speed_frac_no_load": round(info["motor_speed_frac"][k], 3)} for k, v in peak.items()},
               "horn_peak_N": {k: round(v, 1) for k, v in info["horn_N"].items()},
               "cop_margin_mm": round(info["cop_margin_mm"], 1)}
        if sim_forward:
            out["forward"] = simulate(traj, payload_for(s), name=name, probe=probe)
        return out

    def simulate(traj, payload_at, dt=0.00025, settle=0.5, name=None, probe=None):
        """Forward-simulate traj under the servo model.  probe, for the pour: {"mouth": bottle mouth and
        "axis": its axis, both in the payload frame; "cup_xy" mm} -- fills probe["rows"] and
        probe["torques"] for pour_precision, at the samples where the bottle is carried."""
        m = mujoco.MjModel.from_xml_string(sim.xml)
        m.opt.timestep = dt
        d = mujoco.MjData(m)
        des = mujoco.MjData(m)
        q, qd, _ = traj.at(0.0)
        d.qpos[:], d.qvel[:] = q, qd
        mujoco.mj_forward(m, d)
        kp = stall / math.radians(kp_err_deg)
        gains = {}
        for motor, (rep, dd, kept) in sim.motor_dof.items():
            J = sim_mass(m, d, sim.dof[rep]) * dd[rep] ** 2
            gains[motor] = (kp, 2.0 * math.sqrt(kp * J))
        steps = int((traj.duration + settle) / dt)
        err_max, sat = 0.0, {k: 0 for k in sim.motor_dof}
        cur = None
        pay = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "payload")
        tool = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, "tool")
        pre = int(0.5 / dt)     # settle under the servos at the start pose first, so gravity droop is taken up
        if probe is not None:
            probe["rows"], probe["torques"] = [], {k: [] for k in sim.motor_dof}
            jid = {rep: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, rep) for rep, _, _ in sim.motor_dof.values()}
        for i in range(-pre, steps):
            t = i * dt
            q, qd, _ = traj.at(t)
            p = payload_at(t)
            if p is not cur:
                mass, com, inertia = p if p else (1e-9, np.zeros(3), np.full(3, 1e-12))
                m.body_sameframe[pay] = 0
                m.body_mass[pay] = max(mass, 1e-9)
                m.body_ipos[pay] = com
                m.body_inertia[pay] = np.maximum(inertia, 1e-12)
                cur = p
            d.qfrc_applied[:] = 0.0
            torques = []
            for motor, (rep, dd, kept) in sim.motor_dof.items():
                k = sim.dof[rep]
                a = sim.qadr[rep]
                e = (q[a] - d.qpos[a]) / dd[rep]
                w = d.qvel[k] / dd[rep]
                wd = qd[k] / dd[rep]
                Kp, Kd = gains[motor]
                tm = Kp * e + Kd * (wd - w)
                cap = stall * max(0.0, 1.0 - abs(w) / omega0) if tm * w > 0 else stall
                if abs(tm) > cap:
                    tm = math.copysign(cap, tm)
                    sat[motor] += t >= 0
                d.qfrc_applied[k] += tm / dd[rep]
                torques.append(tm)
            mujoco.mj_step(m, d)
            if record is not None and name and t >= 0 and i % max(1, int(round(1 / (60 * dt)))) == 0:
                record.setdefault(name, []).append((t, d.qpos.copy(), q.copy(), p is not None, np.array(torques)))
            if i % 20 == 0:
                des.qpos[:] = q
                mujoco.mj_kinematics(m, des)
                err = float(np.linalg.norm(d.site_xpos[tool] - des.site_xpos[tool])) * 1e3
                if 0 <= t <= traj.duration:
                    err_max = max(err_max, err)
                if probe is not None and p is not None and 0 <= t <= traj.duration:
                    R = des.xmat[pay].reshape(3, 3)
                    tilt = math.degrees(math.acos(max(-1.0, min(1.0, float((R @ probe["axis"])[2])))))
                    if tilt >= SPILL_TILT_DEG:
                        want = (des.xpos[pay] + R @ probe["mouth"]) * 1e3
                        got = (d.xpos[pay] + d.xmat[pay].reshape(3, 3) @ probe["mouth"]) * 1e3
                        lever = {}
                        for rep, j in jid.items():
                            a, v = des.xaxis[j], want - des.xanchor[j] * 1e3
                            lever[rep] = float(np.linalg.norm(v - (v @ a) * a))
                        probe["rows"].append((float(np.hypot(*(want[:2] - probe["cup_xy"]))), float(want[2]),
                                              float(np.linalg.norm(got - want)), lever))
                        for k, tm in zip(sim.motor_dof, torques):
                            probe["torques"][k].append(tm)
        des.qpos[:] = traj.at(traj.duration)[0]
        mujoco.mj_kinematics(m, des)
        final = float(np.linalg.norm(d.site_xpos[tool] - des.site_xpos[tool])) * 1e3
        return {"tool_error_max_mm": round(err_max, 2), "tool_error_final_mm": round(final, 2),
                "saturated_fraction": {k: round(v / steps, 4) for k, v in sat.items()},
                "gains": {k: {"kp_Nm_per_rad": round(v[0], 1), "kd_Nms_per_rad": round(v[1], 3)} for k, v in gains.items()}}

    dyn = {}
    if pour.get("waypoints"):
        wps = pour["waypoints"]
        pts = [sim.qvec(arm.values(w["joints"])) for w in wps]
        carry = pour.get("carry", {})
        carry_link = carry.get("link", tp["link"])
        gi = next((i for i, w in enumerate(wps) if w.get("name") == carry.get("grasp")), None)
        payload_for = lambda s: (lambda t: None)  # noqa: E731
        if gi is not None and carry.get("object") in pour.get("scene", {}):
            spec = pour["scene"][carry["object"]]
            prop = props[spec["prop"]]
            mass = prop.get("mass_full_g", prop.get("mass_g")) / 1000.0
            com_prop = np.array(prop.get("com_full", prop.get("com", [0, 0, 0])), float)
            yaw = math.radians(spec.get("yaw_deg", 0.0))
            Rz = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
            com_w = Rz @ com_prop + np.array(spec["at"], float)
            Mg = arm.fk(arm.values(wps[gi]["joints"]))[carry_link]
            com_asm = np.linalg.solve(Mg, np.append(com_w, 1.0))[:3]      # in assembled-pose coordinates
            if sim.owner[carry_link] != tool_link:
                report["warnings"].append("carry link is not the tool link; bottle hung on the tool link")
            com_local = com_asm * 1e-3 - sim.origin(tool_link)
            bottle = (mass, com_local, np.diag(cylinder_inertia(mass, prop["body_diameter"] / 2000.0,
                                                                prop.get("height", 2 * com_prop[2]) / 1000.0)))
            t_grasp = sum(timed(sim, pts, 1.0, omega0)[:gi])           # at scale 1; scales with the trajectory

            def payload_for(s, _b=bottle, _tg=t_grasp):
                return lambda t: _b if t >= _tg * s - 1e-9 else None
            probe = None
            cup = pour["scene"].get("cup")
            if forward and cup and cup.get("prop") in props:
                mouth_w = Rz @ np.array([0.0, 0.0, prop["height"]]) + np.array(spec["at"], float)
                Minv = np.linalg.inv(Mg)
                probe = {"mouth": (Minv @ np.append(mouth_w, 1.0))[:3] * 1e-3 - sim.origin(tool_link),
                         "axis": Minv[:3, :3] @ np.array([0.0, 0.0, 1.0]),
                         "cup_xy": np.array(cup["at"][:2], float)}
            dyn["pour"] = dynamic_case(pts, payload_for, forward, "pour", probe=probe)
            dyn["pour"]["carried_kg"] = round(mass, 3)
            if probe is not None and "rows" in probe:
                cp = props[cup["prop"]]
                rim = (cup["at"][2] if len(cup["at"]) > 2 else 0.0) + cp["height"]
                report["pour_precision"] = pour_precision(
                    probe["rows"], probe["torques"], play_rad,
                    {k: rep for k, (rep, _, _) in sim.motor_dof.items()}, stall,
                    cp["inner_diameter"] / 2 - prop["neck_diameter"] / 2, rim, slack_fraction)
                report["pour_precision"]["play_deg"] = {k: round(math.degrees(v), 3) for k, v in play_rad.items()}
        else:
            dyn["pour"] = dynamic_case(pts, payload_for, forward, "pour")

    # loaded full-range moves, one DOF at a time, from the load pose
    load_payload = (load_kg, tool_local, load_I)
    for j in arm_dofs:
        n = j["name"]
        r = rom[n]
        lo = max(r["declared"][0], r["self_free"][0]) + 5
        hi = min(r["declared"][1], r["self_free"][1]) - 5
        if r["lower"]["table_contact_at"] is not None:
            lo = max(lo, r["lower"]["table_contact_at"] + 5)
        if r["upper"]["table_contact_at"] is not None:
            hi = min(hi, r["upper"]["table_contact_at"] - 5)
        if hi <= lo:
            continue
        pts = [sim.qvec(arm.values(coupled(base, n, v))) for v in (lo, hi)]
        case = dynamic_case(pts, lambda s: (lambda t: load_payload), forward, f"move_{n}_1kg")
        case["range_deg"] = [round(lo, 1), round(hi, 1)]
        dyn[f"move_{n}_1kg"] = case
    report["dynamics"] = dyn

    # hold test: the load pose, 1 kg, servo gains as above
    if forward:
        hold = Traj([q_load, q_load], [1.0], sim.kept)
        report["hold_1kg_load_pose"] = simulate(hold, lambda t: load_payload, settle=1.0)
    lever = {}
    for motor, (rep, d, kept) in sim.motor_dof.items():
        j = arm.joints[rep]
        if j["type"] != "revolute":
            continue
        o = kr.apply(LM[j["parent"]], j["origin"])
        a = LM[j["parent"]][:3, :3] @ (np.array(j["axis"], float) / np.linalg.norm(j["axis"]))
        v = kr.apply(LM[tp["link"]], tp["origin"]) - o
        lever[rep] = float(np.linalg.norm(v - (v @ a) * a)) * play_rad[rep]
    report["backlash_tool_play_mm"] = {"per_joint": {k: round(v, 2) for k, v in lever.items()},
                                       "sum": round(sum(lever.values()), 2),
                                       "note": f"{servo['backlash_arcmin']} arcmin at each horn, divided by the gear reduction, plus "
                                               f"{gear_backlash_mm} mm at a printed gear's pitch circle; times the tool lever arm at the load pose"}

    # ---------------------------------------------------------- checks (proposed)
    st = report["statics_1kg_over_workspace"]
    c = report["checks"]
    c["declared_limits_self_collision_free"] = all(r["declared_inside_self_free"] for r in rom.values())
    c.update(rom_req_checks)
    c["static_torque_1kg_load_pose"] = all(abs(v[0]) <= limit for v in report["consistency_with_replay"]["motor_torque_Nm"].values())
    c["static_torque_1kg_whole_workspace"] = all(v["max_Nm"] <= limit for v in st["motors"].values())
    c["horn_radial_static"] = all(v["max_N"] <= horn_N for k, v in st["horn"].items() if gear[k]["horn_only"])
    c["static_tipping_whole_workspace"] = st["cop_margin_mm"] > 0
    feas = [v for v in dyn.values() if isinstance(v, dict)]
    c["dynamic_feasible"] = all(v.get("feasible") for v in feas)
    c["dynamic_tipping"] = all(v.get("cop_margin_mm", -1) > 0 for v in feas if v.get("feasible"))
    c["horn_radial_dynamic"] = all(f <= horn_N for v in feas if v.get("feasible")
                                   for k, f in v["horn_peak_N"].items() if gear[k]["horn_only"])
    if forward and "pour_precision" in report:
        c["pour_precision"] = report["pour_precision"]["pass"]
    report["limits"] = {"stall_Nm": stall, "torque_limit_Nm": round(limit, 2), "no_load_rad_s": round(omega0, 3),
                        "horn_radial_N": horn_N, "voltage_V": voltage}
    report["assumptions"] = {
        "rotor_inertia_kgm2": rotor_inertia, "reflected_at_horn_kgm2": rotor_inertia * INTERNAL_RATIO ** 2,
        "gears": "ideal (no friction, no backlash in the dynamics)",
        "backlash": f"{servo['backlash_arcmin']} arcmin at the horn, {gear_backlash_mm} mm at a printed gear's pitch circle; "
                    f"counted where the joint is slack (torque changes sign or within {slack_fraction:g} x stall of zero)",
        "servo_gains": f"PD at the horn, full stall torque at {kp_err_deg} deg of error, critically damped",
        "densities": f"PET-G 1.27 g/cm3 x {fill}, catalog servo mass, steel 7.85 g/cm3",
        "bottle": "full (520 g) from the grasp on, rigid, no slosh",
        "fill": fill}
    report["pass"] = all(c.values()) and not report["errors"]
    return report


def sim_mass(m, d, dof):
    M = np.zeros((m.nv, m.nv))
    mujoco.mj_fullM(m, d, M)
    return M[dof, dof]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kinematics")
    ap.add_argument("assembly")
    ap.add_argument("pour", nargs="?")
    ap.add_argument("--parts-dir")
    ap.add_argument("--bom")
    ap.add_argument("--catalog", default=os.path.join(kr.REPO, "cots", "catalog.json"))
    ap.add_argument("--props", default=os.path.join(kr.REPO, "cots", "standins", "props"))
    ap.add_argument("--samples", type=int, default=600)
    ap.add_argument("--step-deg", type=float, default=1.0)
    ap.add_argument("--rotor-inertia", type=float, default=1e-7, help="kg m^2 at the motor, before the 225:1 gearbox")
    ap.add_argument("--kp-err-deg", type=float, default=2.0)
    ap.add_argument("--stall-fraction", type=float, default=0.8)
    ap.add_argument("--voltage", type=float, default=12.0)
    ap.add_argument("--fill", type=float, default=0.6)
    ap.add_argument("--gear-backlash-mm", type=float, default=0.2, help="printed gear backlash at the driven gear's pitch circle")
    ap.add_argument("--slack-fraction", type=float, default=0.05, help="a joint whose torque comes within this x stall of zero is slack")
    ap.add_argument("--mjcf", help="also write a viewer model with the meshes (python -m mujoco.viewer --mjcf=...)")
    ap.add_argument("--no-forward", action="store_true", help="skip the forward simulations")
    ap.add_argument("--record", help="save each forward run's joint trajectory (60 Hz) to this .npz, for playback")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rec = {} if a.record else None
    r = run(a.kinematics, a.assembly, a.pour, a.catalog, a.props, a.parts_dir, a.bom, a.samples, a.step_deg,
            a.rotor_inertia, a.kp_err_deg, a.stall_fraction, a.voltage, a.fill, a.mjcf, not a.no_forward,
            record=rec, gear_backlash_mm=a.gear_backlash_mm, slack_fraction=a.slack_fraction)
    if a.record and "model" in r:
        np.savez_compressed(a.record, **{f"{k}.{f}": np.array([row[i] for row in v])
                                         for k, v in rec.items() for i, f in enumerate(("t", "qpos", "qpos_ref", "carrying", "motor_Nm"))},
                            motors=np.array(list(json.loads(json.dumps(r["model"]["motors"])))))
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        for k, v in r["checks"].items():
            print(f"[{'pass' if v else 'FAIL'}] {k}")
        for e in r["errors"]:
            print(f"error: {e}")
        print("=> PASS" if r["pass"] else "=> FAIL")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
