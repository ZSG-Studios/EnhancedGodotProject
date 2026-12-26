"""Exercise native shader header generation using only tiny local GLSL text."""

from contextlib import chdir, contextmanager
from hashlib import sha256
import importlib
from io import StringIO
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"
RD_SHADER = "servers/rendering/renderer_rd/shaders/fixture.glsl"
RAW_SHADER = "modules/betsy/fixture.glsl"


class NativeShaderGenerationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(sys.modules))
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.gen = importlib.import_module("generate")
        self.helper = importlib.import_module("native_shader_inputs")
        temporary = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = temporary / "engine"
        self.generated = temporary / ".egp-data"
        self.editor = self.generated / "native-editor"
        self.template = self.generated / "native-template-debug"
        self.caller = temporary / "caller"
        self.caller.mkdir()

        self.write_source(RD_SHADER, """#[compute]
#version 450
const int PREFIX_BEFORE = 1;
#include "local/nested.inc"
const int SUFFIX_AFTER = 3;
void main() {}
""")
        self.write_source(str(Path(RD_SHADER).parent / "local/nested.inc"), """#include "thirdparty/fixture/outer.inc"
const int LOCAL_BODY = 4;
""")
        self.write_source("thirdparty/fixture/outer.inc", '#include "deep/value.inc"\nconst int ENGINE_OUTER = 5;\n')
        self.write_source("thirdparty/fixture/deep/value.inc", "const int ENGINE_LEAF = 77;\n")
        self.write_source(RAW_SHADER, '#include "local.inc"\nconst int RAW_AFTER = 1;\n')
        self.write_source("modules/betsy/local.inc", "const int RAW_LEAF = 93;\n")

    def write_source(self, relative, text):
        path = self.source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def job(self, relative, output):
        shader = self.source / relative
        name, function = self.gen.shader_identity(shader, self.source)
        return dict(
            name="shader_" + name, helper="glsl_builders.py", function=function,
            inputs=[str(shader)], outputs=[str(output / (name + ".gen.h"))],
            values=None, extra=[str(p) for p in sorted(self.gen.shader_dependencies(shader, root=self.source))],
        )

    def test_nested_includes_order_and_separate_output_roots(self):
        # Deliberately reverse lexical order to detect receipt sorting.
        editor_jobs = [self.job(RD_SHADER, self.editor), {"name": "version"}, self.job(RAW_SHADER, self.editor)]
        template_jobs = [self.job(RD_SHADER, self.template)]
        expected_order = [RD_SHADER + ".gen.h", RAW_SHADER + ".gen.h"]
        cwd = Path.cwd()
        with chdir(self.caller):
            editor = self.helper.generate(self.source, self.editor, editor_jobs)
            self.assertEqual(Path.cwd(), self.caller)
            template = self.helper.generate(self.source, self.template, template_jobs)
            for result, paths, root in ((editor, expected_order, self.editor),
                                        (template, expected_order[:1], self.template)):
                self.assertEqual(result["generation_status"], "complete")
                self.assertIs(result["product_enabled"], False)
                self.assertEqual(result["produced_outputs"], paths)
                self.assertEqual(result["output_sha256"], {
                    path: sha256((root / path).read_bytes()).hexdigest() for path in paths
                })
                self.assertFalse(list(root.rglob("*.json")))
            self.assertEqual(Path.cwd(), self.caller)
        self.assertEqual(Path.cwd(), cwd)

        rd_header = (self.editor / expected_order[0]).read_text(encoding="utf-8")
        array = re.search(r"_code_compressed\[\] = \{([^}]+)\}", rd_header)
        self.assertIsNotNone(array)
        decoded = zlib.decompress(bytes(map(int, re.findall(r"\d+", array[1])))).decode()
        tokens = ["PREFIX_BEFORE", "ENGINE_LEAF = 77", "ENGINE_OUTER", "LOCAL_BODY", "SUFFIX_AFTER"]
        offsets = [decoded.index(token) for token in tokens]
        self.assertEqual(offsets, sorted(offsets))
        self.assertNotIn("#include", decoded)
        raw_header = (self.editor / expected_order[1]).read_text(encoding="utf-8")
        self.assertLess(raw_header.index("RAW_LEAF = 93"), raw_header.index("RAW_AFTER"))
        self.assertGreater((self.template / expected_order[0]).stat().st_size, 0)
        self.assertFalse((self.template / expected_order[1]).exists())
        self.assertFalse(list(self.source.rglob("*.gen.h")))

    def test_missing_declared_include_and_cwd_restoration(self):
        job = self.job(RD_SHADER, self.editor)
        job["extra"].append(str(self.source / "thirdparty/fixture/absent.inc"))
        with chdir(self.caller):
            with self.assertRaisesRegex(FileNotFoundError, "absent.inc"):
                self.helper.generate(self.source, self.editor, [self.job(RAW_SHADER, self.editor), job])
            self.assertEqual(Path.cwd(), self.caller)
        self.assertFalse(list(self.editor.rglob("*.gen.h")))

    def test_duplicate_and_preexisting_outputs_are_rejected(self):
        job = self.job(RD_SHADER, self.editor)
        output = Path(job["outputs"][0])
        with chdir(self.caller):
            with self.assertRaisesRegex((ValueError, RuntimeError), "(?i)duplicate"):
                self.helper.generate(self.source, self.editor, [job, dict(job)])
            self.assertEqual(Path.cwd(), self.caller)
            self.assertFalse(output.exists())
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(b"existing")
            with self.assertRaisesRegex((FileExistsError, ValueError, RuntimeError), "(?i)exist"):
                self.helper.generate(self.source, self.editor, [job])
            self.assertEqual(Path.cwd(), self.caller)
            self.assertEqual(output.read_bytes(), b"existing")

    def test_builder_that_emits_no_output_is_rejected(self):
        job = self.job(RAW_SHADER, self.editor)

        @contextmanager
        def discard_output(_path):
            self.assertEqual(Path.cwd(), self.source)
            yield StringIO()

        with chdir(self.caller), patch.object(self.gen.support, "generated_wrapper", discard_output):
            with self.assertRaisesRegex((FileNotFoundError, ValueError, RuntimeError), r"fixture\.glsl\.gen\.h"):
                self.helper.generate(self.source, self.editor, [job])
            self.assertEqual(Path.cwd(), self.caller)
        self.assertFalse(Path(job["outputs"][0]).exists())


if __name__ == "__main__":
    unittest.main()
