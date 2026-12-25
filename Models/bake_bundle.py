#!/usr/bin/env python3
"""Bakes every .glb in this folder into models.bundle, the Unity asset bundle the mod ships (Drakes Asset Forge's `bake`).

  python3 Models/bake_bundle.py           after changing a model
  python3 Models/bake_bundle.py --check   is models.bundle made from the .glb files as they are now? (exit 1 if not; needs no Forge)

Needs Valheim installed and the Asset Forge app: --forge <path>, $DRAKES_ASSET_FORGE, or the copy next to this repo.
The bundle is tagged for Windows; Unity opens it on Linux too, so one file serves everyone.

Forge turns a model to Unity's axes by flipping Z and moves each part's place into its vertices. The mod wants the front to
stay at +Z and needs the place of parts that float or turn, so on the way in each model is turned half round about Y, and the
place of a moved part goes in an empty node called "@<part>" (read back by Visuals/ModelBundle.cs).
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUNDLE = HERE / "models.bundle"
STAMP = HERE / "models.bundle.json"  # the .glb files (sha256) the bundle was made from
WORKSHOP = Path("DrakesWorkshop/DrakesAssetForge/dist/linux-x64/DrakesAssetForge")


def hashes() -> dict:
    # the script too: a change here changes the bundle
    files = sorted(HERE.glob("*.glb")) + [Path(__file__).resolve()]
    return {f.name: hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n") if f.suffix == ".py" else f.read_bytes()).hexdigest() for f in files}


def for_forge(data: bytes) -> bytes:
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    start = 20 + size + 8
    blob = bytearray(data[start:start + struct.unpack_from("<I", data, 20 + size)[0]])

    turned = set()
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            turned.update(prim["attributes"][k] for k in ("POSITION", "NORMAL"))
    for index in turned:
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        assert acc["componentType"] == 5126 and acc["type"] == "VEC3" and "byteStride" not in view
        at = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        values = list(struct.unpack_from(f"<{acc['count'] * 3}f", blob, at))
        values[0::3] = [-v for v in values[0::3]]
        values[2::3] = [-v for v in values[2::3]]
        struct.pack_into(f"<{len(values)}f", blob, at, *values)
        if "min" in acc:
            lo, hi = acc["min"], acc["max"]
            acc["min"], acc["max"] = [-hi[0], lo[1], -hi[2]], [-lo[0], hi[1], -lo[2]]

    places, seen = [], set()
    for node in doc["nodes"]:
        assert "mesh" in node and not {"rotation", "scale", "matrix", "children"} & node.keys(), node
        assert node["mesh"] not in seen, "two parts share a mesh"
        seen.add(node["mesh"])
        doc["meshes"][node["mesh"]]["name"] = node["name"]
        if "translation" in node:
            x, y, z = node.pop("translation")
            places.append({"name": "@" + node["name"], "translation": [-x, y, -z]})
    scene = doc["scenes"][doc.get("scene", 0)]
    scene["nodes"] = scene["nodes"] + list(range(len(doc["nodes"]), len(doc["nodes"]) + len(places)))
    doc["nodes"] += places

    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    body = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    return struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--forge", default=os.environ.get("DRAKES_ASSET_FORGE"))
    ap.add_argument("--platform", default="windows")
    ap.add_argument("--out", default=str(BUNDLE))
    a = ap.parse_args()

    now = hashes()
    if a.check:
        made = json.loads(STAMP.read_text()) if STAMP.exists() and BUNDLE.exists() else {}
        if made != now:
            print("models.bundle is out of date: run Models/bake_bundle.py")
            return 1
        print(f"models.bundle is up to date ({len(now) - 1} models)")
        return 0

    forge = Path(a.forge) if a.forge else next((p / WORKSHOP for p in HERE.parents if (p / WORKSHOP).exists()), None)
    if forge is None or not forge.exists():
        print("Asset Forge app not found: pass --forge or set DRAKES_ASSET_FORGE")
        return 1
    with tempfile.TemporaryDirectory(prefix="teams-models-") as tmp:
        pack = Path(tmp) / "DrakesServerTeams"
        (pack / "items").mkdir(parents=True)
        (pack / "models").mkdir()
        (pack / "forgepack.json").write_text(json.dumps({"format": 1, "id": "DrakesServerTeams", "name": "DrakesServerTeams models", "version": "1.0.0", "author": "DrakeMods"}))
        for glb in sorted(HERE.glob("*.glb")):
            (pack / "models" / glb.name).write_bytes(for_forge(glb.read_bytes()))
            # Forge bakes the models its recipes use, so each gets a one-line recipe; none of them ships
            (pack / "items" / f"teams_{glb.stem}.json").write_text(json.dumps(
                {"id": f"teams_{glb.stem}", "kind": "item", "base": "Wood", "name": glb.stem, "look": {"mesh": {"file": f"models/{glb.name}"}}}))
        out = Path(a.out).resolve()
        r = subprocess.run([str(forge), "bake", str(pack), "--platform", a.platform, "--out", str(out)], text=True, capture_output=True)
        print((r.stdout + r.stderr).strip())
        if r.returncode != 0 or "not baked" in r.stdout or f"{len(now) - 1} model(s)" not in r.stdout:
            print("Bake failed.")
            return 1
    if out == BUNDLE:
        STAMP.write_text(json.dumps(now, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
