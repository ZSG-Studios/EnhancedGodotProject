"""Offline regression for the reviewed native compression subset."""

from hashlib import sha256
import importlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from test_native_core_inputs import COMMIT, INVENTORY, OUTPUT, platform_selection
from test_native_generate import GRAPHICAL_CASES
from test_native_profiles import ENGINE


INTERFACE = "core/extension/gdextension_interface_dump.gen.h"
DOCS = "editor/doc/doc_data_compressed.gen.h"
EDITOR = [DOCS] + [
    f"editor/translations/{kind}_translations.gen.{suffix}"
    for kind in ("editor", "property", "doc", "extractable")
    for suffix in ("h", "cpp")
]


def compressed_bytes(path, symbol):
    match = re.search(rf"\b{re.escape(symbol)}\[\]\s*=\s*\{{([^}}]+)\}};",
                      path.read_text(encoding="utf-8"))
    if not match:
        raise ValueError(f"Missing generated array {symbol}: {path.name}")
    return bytes(int(value) for value in match[1].split(",") if value.strip())


class NativeCompressionInputsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.enterContext(patch.dict(sys.modules))
        self.subject = importlib.import_module("native_compression_inputs")
        self.planner = importlib.import_module("native_core_inputs")
        self.scratch = Path(self.enterContext(TemporaryDirectory(prefix="native-compression-test-", dir=OUTPUT.parent)))

    def decompress_with_installed_provider(self):
        try:
            from compression import zstd
        except ImportError:
            try:
                import zstandard as zstd
            except ImportError:
                self.skipTest("No installed Zstandard provider; positive compression remains unverified")
            return zstd.__name__, zstd.ZstdDecompressor().decompress
        return zstd.__name__, zstd.decompress

    def test_real_profile_outputs_and_round_trip(self):
        provider, decompress = self.decompress_with_installed_provider()
        for name, mode, extras in GRAPHICAL_CASES:
            with self.subTest(profile=name, mode=mode):
                selection = platform_selection(name, mode, extras, "windows")
                output = self.scratch / f"{name}-{mode}"
                jobs, _, _ = self.planner.plan(ENGINE, output, selection, COMMIT, INVENTORY)
                by_name = {job["name"]: job for job in jobs}
                receipt = self.subject.generate(ENGINE, output, selection, COMMIT, INVENTORY)
                tools = name == "native_editor"
                expected = [INTERFACE, *EDITOR] if tools else [INTERFACE]
                self.assertEqual(receipt["name"], name)
                self.assertEqual(receipt["mode"], mode)
                self.assertEqual(receipt["platform"], "windows")
                self.assertEqual(receipt["commit"], COMMIT)
                self.assertIs(receipt["product_enabled"], False)
                self.assertEqual(receipt["provider"]["module"], provider)
                self.assertTrue(receipt["provider"]["version"])
                self.assertTrue(receipt["provider"]["library"])
                self.assertEqual(receipt["compression_status"], "complete")
                self.assertEqual(receipt["compression_outputs"], expected)
                self.assertEqual(receipt["produced_outputs"], expected)
                self.assertEqual(receipt["omitted_outputs"], [] if tools else EDITOR)
                self.assertEqual(receipt["missing_outputs"], [])
                self.assertEqual(receipt["output_sha256"], {
                    path: sha256((output / path).read_bytes()).hexdigest() for path in expected
                })
                self.assertEqual(json.loads((output / "compression-generation.json").read_text(encoding="utf-8")),
                                 receipt)
                self.assertCountEqual([path.relative_to(output).as_posix() for path in output.rglob("*")
                                       if path.is_file()], ["compression-generation.json", *expected])

                interface = compressed_bytes(output / INTERFACE, "_gdextension_interface_data_compressed")
                self.assertEqual(decompress(interface), Path(by_name["gdextension_interface_dump"]["inputs"][0]).read_bytes())
                if tools:
                    docs = compressed_bytes(output / DOCS, "_doc_data_compressed")
                    self.assertEqual(decompress(docs), b"".join(Path(path).read_bytes()
                                                               for path in by_name["documentation"]["inputs"]))
                    translations = compressed_bytes(output / "editor/translations/editor_translations.gen.cpp",
                                                    "_editor_translation_compressed")
                    inputs = sorted(map(Path, by_name["editor_translations"]["inputs"]), key=lambda path: path.stem)
                    self.assertEqual(decompress(translations), b"".join(path.read_bytes() for path in inputs))

    def test_missing_provider_fails_before_publishing_receipt(self):
        selection = platform_selection(*GRAPHICAL_CASES[3], "linux")
        output = self.scratch / "missing-provider"
        with patch.dict(sys.modules, {"compression": None, "compression.zstd": None, "zstandard": None}):
            with self.assertRaisesRegex(RuntimeError, "native compression requires compression.zstd or zstandard"):
                self.subject.generate(ENGINE, output, selection, COMMIT, INVENTORY)
        self.assertFalse(output.exists())

    def test_existing_leaf_is_rejected_without_touching_contents(self):
        selection = platform_selection(*GRAPHICAL_CASES[3], "linux")
        output = self.scratch / "existing"
        output.mkdir()
        sentinel = output / "sentinel"
        sentinel.write_text("existing", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.subject.generate(ENGINE, output, selection, COMMIT, INVENTORY)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "existing")
        self.assertEqual(list(output.iterdir()), [sentinel])


if __name__ == "__main__":
    unittest.main()
