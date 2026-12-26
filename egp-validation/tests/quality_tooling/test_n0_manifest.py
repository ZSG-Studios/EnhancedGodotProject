"""N0 source verifier regressions over synthetic committed trees."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import n0_manifest


ROOT = Path("fixture")
ENGINE = ROOT / "egp-engine"
GDE = ROOT / "egp-gde"
ROOT_REV, ENGINE_REV, GDE_REV = ("1" * 40, "2" * 40, "3" * 40)
PATCH = "thirdparty/tinyexr/patches/0001-fixture.patch"
PATCH_CONTENT = b"sample patch bytes\n"
ADDITIVE = "n0-registry-inputs"
GDE_SOURCES = {
    "opus": "gde-opus/opus",
    "glaze": "gde-glaze/glaze",
    "fastnoise2": "gde-fastnoise2/FastNoise2",
    "limboai": "gde-limboai/limboai",
    "egp-cpp-external-headers": "godot-cpp/include/godot_cpp/thirdparty",
}
TRANSPORT = "gde-litenet/LiteNetLib"


def digest(data):
    return sha256(data).hexdigest()


def inventory_row(name, source, files):
    """Build the expected files-first inventory receipt independently."""
    ordered = sorted(files, key=lambda path: (path.split("/")[:-1], path.split("/")[-1]))
    contents = "".join(f"file\0{path}\0{digest(files[path])}\n" for path in ordered)
    return {
        "id": name,
        "source": source,
        "file_count": len(files),
        "source_sha256": digest(contents.encode()),
        "patches": [
            {"path": f"{source}/{path}", "sha256": digest(files[path])}
            for path in ordered if path.endswith(".patch")
        ],
    }


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.trees = {}
        self.objects = {}
        self.baseline = {
            "entries": [
                self.entry(f"source-{i:02d}") for i in range(44)
            ] + [self.entry("render-shader-cache-tsan", ["linux"])]
        }
        self.registry = deepcopy(self.baseline)
        self.registry["entries"].append(self.entry(ADDITIVE))
        self.inventory = {"libraries": []}
        self.add_blob(ROOT, ROOT_REV, "fixture.py", b"pass\n")
        self.add_json(ROOT, n0_manifest.BASELINE_ROOT, n0_manifest.REGISTRY, self.baseline)
        root_tree = self.tree(ROOT, ROOT_REV)
        root_tree.update({
            "egp-engine": ("160000", "commit", ENGINE_REV),
            "egp-gde": ("160000", "commit", GDE_REV),
        })
        self.seed_engine()
        self.seed_gde()

    @staticmethod
    def entry(name, platforms=None):
        return {
            "id": name,
            "kind": "source-check",
            "platforms": platforms if platforms is not None else ["linux", "windows"],
            "inputs": ["fixture.py"],
        }

    def tree(self, repo, rev):
        return self.trees.setdefault((repo, rev), {})

    def add_blob(self, repo, rev, path, data):
        oid = f"{len(self.objects) + 1:040x}"
        self.objects[oid] = data
        self.tree(repo, rev)[path] = ("100644", "blob", oid)

    def add_json(self, repo, rev, path, data):
        self.add_blob(repo, rev, path, json.dumps(data).encode())

    def seed_engine(self):
        files = {
            PATCH: PATCH_CONTENT,
            "thirdparty/vulkan/fixture.h": b"vulkan\n",
            "thirdparty/libwebp/fixture.h": b"webp\n",
            "thirdparty/libjpeg-turbo/fixture.h": b"jpeg\n",
            "thirdparty/thorvg/src/modules/jpg/external/tvgJpgLoader.cpp": b"thorvg jpeg\n",
            "thirdparty/thorvg/src/modules/webp/external/tvgWebpLoader.cpp": b"thorvg webp\n",
        }
        libraries = {}
        for path, content in files.items():
            self.add_blob(ENGINE, ENGINE_REV, path, content)
            _, library, relative = path.split("/", 2)
            libraries.setdefault(library, {})[relative] = content
        for name, inputs in libraries.items():
            self.inventory["libraries"].append(
                inventory_row("engine-" + name, "egp-engine/thirdparty/" + name, inputs)
            )
        self.add_json(ROOT, ROOT_REV, n0_manifest.DEPENDENCIES + "engine-modules.json", {
            "groups": [],
            "input_sha256": {path: digest(data) for path, data in files.items()},
        })

    def seed_gde(self):
        gde_tree = self.tree(GDE, GDE_REV)
        for index, name in enumerate(sorted(n0_manifest.GDE_GITLINKS), 10):
            rev = f"{index:040x}"
            gde_tree[name] = ("160000", "commit", rev)
            self.tree(GDE / name, rev)
        for name, source in GDE_SOURCES.items():
            owner = "godot-cpp" if name == "egp-cpp-external-headers" else source
            prefix = source.removeprefix(owner).lstrip("/")
            path = f"{prefix}/fixture.h" if prefix else "fixture.h"
            content = name.encode()
            self.add_blob(GDE / owner, gde_tree[owner][2], path, content)
            self.inventory["libraries"].append(
                inventory_row(name, "egp-gde/" + source, {"fixture.h": content})
            )
        for path in ("gde-joltln-compat/csharp/JoltLNSession.cs",
                     "gde-litenet/src/GodotLiteNet.csproj", "xmake/install.py"):
            self.add_blob(GDE, GDE_REV, path, b"fixture\n")
        transport_rev = gde_tree[TRANSPORT][2]
        self.add_blob(ROOT, ROOT_REV, "egp-tools/xmake/managed/metadata.py",
                      f'LITENET_REV = "{transport_rev}"\n'.encode())
        for path in ("LICENSE.txt", "README.md", "LNL.png"):
            self.add_blob(GDE / TRANSPORT, transport_rev, path, b"fixture\n")
        self.add_blob(GDE / TRANSPORT, transport_rev, "LiteNetLib/LiteNetLib.csproj",
                      b"<Project><PackageVersion>2.1.6</PackageVersion>"
                      b"<AssemblyVersion>2.1.6</AssemblyVersion></Project>")

    def compare(self):
        self.add_json(ROOT, ROOT_REV, n0_manifest.REGISTRY, self.registry)
        self.add_json(ROOT, ROOT_REV, n0_manifest.DEPENDENCIES + "inventory.json", self.inventory)
        with patch.object(n0_manifest, "tree_at", side_effect=lambda repo, rev: self.trees[repo, rev]), \
             patch.object(n0_manifest, "blobs", side_effect=lambda _repo, ids: (
                 (oid, self.objects[oid]) for oid in ids
             )), patch.object(n0_manifest, "git", side_effect=AssertionError("unexpected Git call")):
            return n0_manifest.compare(ROOT, ROOT_REV, ENGINE_REV, GDE_REV)

    def test_complete_control(self):
        result = self.compare()
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["registry"]["entries"], 46)
        self.assertEqual(result["registry"]["platform_counts"], {"linux": 46, "windows": 45})
        self.assertEqual(result["registry"]["resolved_references"], 46)
        self.assertEqual(len(result["library_inventory"]), 10)
        self.assertEqual(result["library_inventory"]["engine-tinyexr"]["patches"]["status"], "match")

    def test_missing_required_registry_id(self):
        original = self.registry["entries"]
        for name in ("source-00", ADDITIVE):
            with self.subTest(missing=name):
                self.registry["entries"] = [entry for entry in original if entry["id"] != name]
                result = self.compare()
                self.assertEqual(result["status"], "incomplete")
                self.assertEqual(result["registry"]["missing_ids"], [name])
                self.assertEqual(result["registry"]["missing_inputs"], [])

    def test_missing_gde_inventory_row(self):
        self.inventory["libraries"] = [row for row in self.inventory["libraries"] if row["id"] != "glaze"]
        result = self.compare()
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["gde_membership"]["missing_inventory_ids"], ["glaze"])

    def test_wrong_patch_declaration_digest(self):
        row = next(row for row in self.inventory["libraries"] if row["id"] == "engine-tinyexr")
        row["patches"][0]["sha256"] = "0" * 64
        result = self.compare()
        self.assertEqual(result["status"], "incomplete")
        actual = result["library_inventory"]["engine-tinyexr"]
        self.assertEqual(actual["sha256"], actual["expected_sha256"])
        self.assertEqual(actual["patches"]["different_digests"], {
            "egp-engine/" + PATCH: {"declared": "0" * 64, "blob": digest(PATCH_CONTENT)}
        })

    def test_wrong_platform_counts_with_all_ids_present(self):
        self.registry["entries"][0]["platforms"] = ["linux"]
        result = self.compare()
        self.assertEqual(result["status"], "incomplete")
        registry = result["registry"]
        self.assertEqual(registry["entries"], 46)
        self.assertEqual(registry["missing_ids"], [])
        self.assertEqual(registry["extra_ids"], [])
        self.assertEqual(registry["platform_counts"], {"linux": 46, "windows": 44})
        self.assertEqual(registry["expected_platform_counts"], {"linux": 46, "windows": 45})
        self.assertEqual(set(registry["changed_kind_or_platform"]), {"source-00"})


if __name__ == "__main__":
    unittest.main()
