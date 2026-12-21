#!/usr/bin/env python3
"""Fetch ROBOTIS's MX-106R STEP model at setup time, and optionally build the stand-in.

The repo does not redistribute ROBOTIS's CAD files, or the stand-in mesh
tessellated from them. Both are gitignored, and every machine that needs
them (a developer checkout, or the runner building a cell's `cots/`) gets
them with this script:

  python3 cots/vendor/robotis/fetch_mx106r.py              # download + verify the STEP
  python3 cots/vendor/robotis/fetch_mx106r.py --from FILE  # use a STEP (or .zip) you downloaded
  python3 cots/vendor/robotis/fetch_mx106r.py --standin    # also write cots/standins/servos/mx-106r.stl
  python3 cots/vendor/robotis/fetch_mx106r.py --from-branch [--standin]
                                       # from the repo's private orphan branch origin/vendor-cots

The file is accepted only if its sha256 matches the one recorded in
cots/catalog.json (servos.MX-106R.source.model.sha256), which is the file
every catalog measurement was taken from. A different file means ROBOTIS
changed its model, and the catalog must be re-measured before using it.

Manual download (if the automatic one fails; ROBOTIS's download endpoint
was redirecting to an error page as of 2026-11-12):
  1. Open https://emanual.robotis.com/docs/en/dxl/mx/mx-106/ and find the
     "Drawings" / CAD downloads section; download the MX-106R STEP model.
  2. Run this script with --from PATH/TO/the-download (.stp, .step or .zip).

--from-branch reads the files from the orphan branch `vendor-cots` of this
repo (`git fetch origin vendor-cots`), where the project keeps them privately
until the repo goes public (see that branch's README). It needs only git and
the read access a checkout already has. With --standin it takes the stand-in
STL stashed there too (also sha256-checked), so no OpenCascade is needed.

--standin otherwise needs build123d (OpenCascade); the STEP alone needs only Python.
Exit code: 0 ok, 1 hash mismatch or bad file, 2 download (or branch fetch) failed.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
COTS = os.path.normpath(os.path.join(HERE, "..", ".."))
DST = os.path.join(HERE, "MX-106R.stp")
STANDIN = os.path.join(COTS, "standins", "servos", "mx-106r.stl")
EMANUAL = "https://emanual.robotis.com/docs/en/dxl/mx/mx-106/"
VENDOR_BRANCH = "vendor-cots"
BRANCH_STEP = "robotis/MX-106R.stp"
BRANCH_STANDIN = "robotis/mx-106r.stl"


def _from_branch(path_in_branch: str, remote: str = "origin") -> bytes:
    """A file from the private orphan branch, fetched with the checkout's own credentials."""
    repo = os.path.normpath(os.path.join(COTS, ".."))
    fetch = subprocess.run(["git", "-C", repo, "fetch", "-q", remote, VENDOR_BRANCH],
                           capture_output=True, text=True)
    ref = f"{remote}/{VENDOR_BRANCH}"
    show = subprocess.run(["git", "-C", repo, "show", f"{ref}:{path_in_branch}"], capture_output=True)
    if show.returncode != 0:
        raise OSError(f"cannot read {ref}:{path_in_branch} "
                      f"({(fetch.stderr or '').strip() or show.stderr.decode(errors='replace').strip()})")
    return show.stdout


def _servo():
    with open(os.path.join(COTS, "catalog.json"), encoding="utf-8") as fh:
        return json.load(fh)["servos"]["MX-106R"]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _step_bytes(data: bytes, name: str) -> bytes:
    """The STEP payload of a download: the file itself, or the one STEP member of a zip."""
    if data[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            members = [m for m in zf.namelist() if m.lower().endswith((".stp", ".step"))]
            if len(members) != 1:
                raise ValueError(f"{name}: expected one .stp/.step in the zip, found {members or 'none'}")
            return zf.read(members[0])
    if not data.lstrip()[:13].upper().startswith(b"ISO-10303-21"):
        raise ValueError(f"{name}: not a STEP file (no ISO-10303-21 header); "
                         "the download may have been an error page")
    return data


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "cadbakeoff-setup"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def install(data: bytes, name: str, want: str) -> int:
    try:
        step = _step_bytes(data, name)
    except (ValueError, zipfile.BadZipFile) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    got = _sha(step)
    if got != want:
        print(f"error: {name}: sha256 {got}\n       catalog expects {want}\n"
              "       ROBOTIS may have changed the model; the catalog's measurements are from the "
              "expected file.", file=sys.stderr)
        return 1
    with open(DST, "wb") as fh:
        fh.write(step)
    print(f"wrote {os.path.relpath(DST, os.getcwd())} (sha256 verified)")
    return 0


def make_standin(want: str | None) -> int:
    rc = subprocess.run([sys.executable, os.path.join(HERE, "make_mx106r_standin.py")]).returncode
    if rc != 0:
        return rc
    with open(STANDIN, "rb") as fh:
        got = _sha(fh.read())
    if want and got != want:
        # tessellation depends on the OpenCascade version; geometry is still the STEP's
        print(f"note: stand-in sha256 {got} differs from the catalog's {want} "
              "(recorded with a different build123d/OCP); geometry comes from the same STEP",
              file=sys.stderr)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", help="a STEP (or zip holding one) downloaded by hand")
    ap.add_argument("--from-branch", action="store_true",
                    help=f"read the files from this repo's private orphan branch origin/{VENDOR_BRANCH}")
    ap.add_argument("--standin", action="store_true", help="also build the stand-in STL (needs build123d; "
                    "with --from-branch, the stashed stand-in is used instead)")
    args = ap.parse_args()

    servo = _servo()
    want = servo["source"]["model"]["sha256"]
    have_ok = False
    if os.path.exists(DST) and not args.src:
        with open(DST, "rb") as fh:
            have_ok = _sha(fh.read()) == want
        if have_ok:
            print(f"{os.path.relpath(DST, os.getcwd())} present (sha256 verified)")

    if not have_ok:
        if args.from_branch:
            try:
                rc = install(_from_branch(BRANCH_STEP), f"origin/{VENDOR_BRANCH}:{BRANCH_STEP}", want)
            except OSError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
        elif args.src:
            with open(args.src, "rb") as fh:
                rc = install(fh.read(), args.src, want)
        else:
            url = servo["source"]["drawings"]["MX-106R STEP"]
            try:
                data = _download(url)
            except OSError as exc:
                data, err = None, str(exc)
            rc = 2
            if data is not None:
                rc = install(data, url, want)
                err = "see above"
                if rc == 1 and data[:4] != b"PK\x03\x04" and \
                        data.lstrip()[:13].upper().startswith(b"ISO-10303-21"):
                    return 1  # a real STEP with the wrong hash: not a download failure
            if rc != 0:
                print(f"\nAutomatic download from {url} failed ({err}).\n"
                      f"Download the MX-106R STEP model by hand from {EMANUAL}\n"
                      f"(Drawings / CAD section), then run:\n"
                      f"  python3 {os.path.relpath(__file__, os.getcwd())} --from PATH/TO/DOWNLOAD",
                      file=sys.stderr)
                return 2
        if rc != 0:
            return rc

    if args.standin:
        want_standin = servo.get("standin", {}).get("sha256")
        if args.from_branch:
            try:
                data = _from_branch(BRANCH_STANDIN)
            except OSError as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
            if want_standin and _sha(data) != want_standin:
                print(f"error: stashed stand-in sha256 {_sha(data)} != catalog {want_standin}", file=sys.stderr)
                return 1
            os.makedirs(os.path.dirname(STANDIN), exist_ok=True)
            with open(STANDIN, "wb") as fh:
                fh.write(data)
            print(f"wrote {os.path.relpath(STANDIN, os.getcwd())} (from origin/{VENDOR_BRANCH}, sha256 verified)")
            return 0
        return make_standin(want_standin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
