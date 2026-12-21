#!/usr/bin/env python3
"""Render arm_sim.py forward runs to video: the meshes, the props, and each motor's torque.

Plays a run recorded with `arm_sim.py --record runs.npz` through the viewer
model written with `--mjcf arm.xml`, at real time. The carried prop rides
rigidly on the carry link from the first carrying frame. The panel on the
right shows each motor's torque as a fraction of stall, with the 80% line.

Needs mujoco, numpy, pillow and imageio-ffmpeg. On macOS set MUJOCO_GL=cgl.

Usage:
  MUJOCO_GL=cgl python3 scorers/arm_sim_render.py arm.xml runs.npz out.mp4
      --case pour [--pour out/pour.json] [--carry-body gripper] [--stall 8.4]
      [--title "..."]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re

import imageio.v2 as imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PROPS = os.path.join(os.path.dirname(HERE), "cots", "standins", "props")
W, H, PANEL = 960, 720, 320
FPS = 60


def scene_xml(arm_xml, props):
    """The viewer model plus lighting, a floor, and a mocap body per prop."""
    xml = open(arm_xml).read()
    assets = "".join(f'<mesh name="prop_{n}" file="{os.path.join(PROPS, p)}.stl" scale="0.001 0.001 0.001"/>'
                     for n, p, _ in props)
    assets += ('<texture name="grid" type="2d" builtin="checker" rgb1=".92 .92 .9" rgb2=".84 .84 .82" '
               'width="512" height="512"/><material name="grid" texture="grid" texrepeat="12 12"/>'
               '<texture type="skybox" builtin="gradient" rgb1=".96 .97 .98" rgb2=".78 .82 .86" width="64" height="64"/>')
    xml = xml.replace("</asset>", assets + "</asset>", 1)
    xml = xml.replace('<compiler meshdir=', '<visual><global offwidth="1280" offheight="720"/>'
                      '<headlight ambient=".45 .45 .45" diffuse=".55 .55 .55" specular=".1 .1 .1"/>'
                      '<quality shadowsize="4096"/></visual><compiler meshdir=', 1)
    xml = re.sub(r'<geom name="table"[^>]*/>',
                 '<geom name="table" type="plane" size="1.5 1.5 0.01" material="grid" contype="0" conaffinity="0"/>'
                 '<light pos="0.6 -1.0 2.2" dir="-0.2 0.4 -1" diffuse=".5 .5 .5" castshadow="true"/>', xml)
    bodies = "".join(f'<body name="prop_{n}" mocap="true"><geom type="mesh" mesh="prop_{n}" rgba="{rgba}" '
                     'contype="0" conaffinity="0"/></body>' for n, _, rgba in props)
    return xml.replace("  </worldbody>", bodies + "  </worldbody>", 1)


def quat(R):
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.ascontiguousarray(R).reshape(-1))
    return q


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mjcf")
    ap.add_argument("runs")
    ap.add_argument("out")
    ap.add_argument("--case", default="pour")
    ap.add_argument("--pour", help="pour.json, for the bottle and cup")
    ap.add_argument("--carry-body", default="gripper")
    ap.add_argument("--load-prop", default="test_object_1kg", help="prop shown on the tool when the case has no pour scene")
    ap.add_argument("--tool-site", default="tool")
    ap.add_argument("--stall", type=float, default=8.4)
    ap.add_argument("--limit", type=float, default=0.8)
    ap.add_argument("--title", default="")
    ap.add_argument("--camera", default="0.42,-0.1,0.2,1.35,-128,-18", help="lookat x,y,z, distance, azimuth, elevation")
    ap.add_argument("--stills", default="0.5", help="fractions of the run to also save as PNG")
    a = ap.parse_args(argv)

    rec = np.load(a.runs)
    t = rec[f"{a.case}.t"]
    qpos = rec[f"{a.case}.qpos"]
    carrying = rec[f"{a.case}.carrying"]
    torque = rec[f"{a.case}.motor_Nm"]
    motors = [str(m) for m in rec["motors"]]

    # props: (name, prop file, colour), and where each starts
    props, start = [], {}
    if a.pour:
        pour = json.load(open(a.pour))
        carried = pour.get("carry", {}).get("object")
        for key, spec in pour["scene"].items():
            rgba = "0.25 0.6 0.95 1" if key == carried else "0.95 0.95 0.95 1"
            props.append((key, spec["prop"], rgba))
            yaw = math.radians(spec.get("yaw_deg", 0.0))
            T = np.eye(4)
            T[:3, :3] = [[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]]
            T[:3, 3] = np.array(spec["at"], float) * 1e-3
            start[key] = T
    else:
        carried = "load"
        props.append(("load", a.load_prop, "0.3 0.3 0.35 1"))

    m = mujoco.MjModel.from_xml_string(scene_xml(a.mjcf, props))
    d = mujoco.MjData(m)
    carry = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, a.carry_body)
    tool = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, a.tool_site)
    mocap = {n: m.body_mocapid[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, f"prop_{n}")] for n, _, _ in props}
    r = mujoco.Renderer(m, H, W)
    cam = mujoco.MjvCamera()
    lx, ly, lz, dist, az, el = map(float, a.camera.split(","))
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = [lx, ly, lz], dist, az, el
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 18)
        small = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 15)
    except OSError:
        font = small = ImageFont.load_default()

    rel = None
    stills = [float(x) for x in a.stills.split(",") if x]
    peak = np.zeros(len(motors))
    writer = imageio.get_writer(a.out, fps=FPS, codec="libx264", quality=8, macro_block_size=8)
    for i in range(len(t)):
        d.qpos[:] = qpos[i]
        mujoco.mj_kinematics(m, d)
        X = np.eye(4)
        X[:3, :3], X[:3, 3] = d.xmat[carry].reshape(3, 3), d.xpos[carry]
        for n, _, _ in props:
            T = start.get(n)
            if n == carried:
                if a.pour is None:
                    if rel is None:     # held by its handle (z 60..160) at the tool point, upright in the assembled pose
                        d0 = mujoco.MjData(m)
                        mujoco.mj_kinematics(m, d0)
                        X0 = np.eye(4)
                        X0[:3, :3], X0[:3, 3] = d0.xmat[carry].reshape(3, 3), d0.xpos[carry]
                        T0 = np.eye(4)
                        T0[:3, 3] = d0.site_xpos[tool] - [0, 0, 0.110]
                        rel = np.linalg.solve(X0, T0)
                    T = X @ rel
                elif carrying[i]:
                    if rel is None:
                        rel = np.linalg.solve(X, start[n])
                    T = X @ rel
            d.mocap_pos[mocap[n]] = T[:3, 3]
            d.mocap_quat[mocap[n]] = quat(T[:3, :3])
        mujoco.mj_kinematics(m, d)
        r.update_scene(d, cam)
        img = Image.new("RGB", (W + PANEL, H), (248, 248, 246))
        img.paste(Image.fromarray(r.render()), (0, 0))
        g = ImageDraw.Draw(img)
        x0 = W + 24
        g.text((x0, 22), a.title or a.case, fill=(20, 20, 20), font=font)
        g.text((x0, 50), f"t = {t[i]:5.2f} s" + ("   carrying" if carrying[i] else ""), fill=(70, 70, 70), font=small)
        g.text((x0, 86), "motor torque / stall (12 V)", fill=(70, 70, 70), font=small)
        bw = PANEL - 48 - 58
        peak = np.maximum(peak, np.abs(torque[i]))
        for k, name in enumerate(motors):
            y = 116 + k * 62
            frac = abs(torque[i][k]) / a.stall
            g.text((x0, y), name.removesuffix("_motor"), fill=(20, 20, 20), font=font)
            bx = x0 + 52
            g.rectangle([bx, y + 2, bx + bw, y + 22], fill=(228, 228, 224))
            col = (200, 70, 50) if frac > a.limit else (60, 120, 200)
            g.rectangle([bx, y + 2, bx + int(bw * min(frac, 1.0)), y + 22], fill=col)
            pk = bx + int(bw * min(peak[k] / a.stall, 1.0))
            g.line([pk, y, pk, y + 24], fill=(30, 30, 30), width=2)
            lx_ = bx + int(bw * a.limit)
            g.line([lx_, y - 2, lx_, y + 26], fill=(200, 70, 50), width=3)
            g.text((bx, y + 26), f"{torque[i][k]:+5.2f} N m   peak {peak[k]:4.2f}", fill=(90, 90, 90), font=small)
        g.text((x0, H - 52), "red line: 80% of stall; black tick: peak so far", fill=(110, 110, 110), font=small)
        g.text((x0, H - 30), "MuJoCo forward simulation, real time", fill=(110, 110, 110), font=small)
        writer.append_data(np.asarray(img))
        for f in stills:
            if i == min(int(f * (len(t) - 1)), len(t) - 1):
                img.save(f"{os.path.splitext(a.out)[0]}-{int(round(100 * f)):02d}.png")
    writer.close()
    print(f"{a.out}: {len(t)} frames, {t[-1]:.2f} s")


if __name__ == "__main__":
    main()
