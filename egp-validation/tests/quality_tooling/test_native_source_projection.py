"""Trusted typed fixture handoff; no Git reader, Lua, writer or host access."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "egp-tools/xmake"))
import native_source_mirror as m
import native_source_projection as p


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.pins = (m.Repository("", "1"*40), m.Repository("egp-engine", "2"*40))
        self.unit = p.Identity("egp-engine/a.cpp", "egp-engine", "2"*40, "a.cpp", "3"*40, "100644", ("jpeg-8", "jpeg-12"))
        self.header = p.Identity("egp-engine/a.h", "egp-engine", "2"*40, "a.h", "4"*40, "100644", ("header",))
        self.inv = p.Inventory("a"*64, "2"*40, (self.unit,self.header), (),
            (p.Header("a.h", ("include:a.cpp",), authored=self.header),))

    def call(self, inv=None, host=None, **kw):
        return p.adapt(inv or self.inv, self.pins, kw.get("expected",self.pins),
                       (self.unit,self.header) if host is None else host)

    def test_matching_authored_header_and_shared_roles(self):
        result=self.call()
        self.assertEqual(result.request.inputs[0].roles,("jpeg-8","jpeg-12"))
        self.assertEqual(result.request.inputs[1].origin,"header")
        self.assertIn("include:a.cpp",result.request.inputs[1].roles)
        self.assertFalse(result.admitted or result.compile_eligible or result.header_closure_known)
        self.assertIn("transitive-header-observations",result.prerequisites)

    def test_generated_platform_and_compression_separate(self):
        outputs=(p.Output("core/a.gen.h","core",("core",),"b"*64,"compression/core/a.gen.h"),
                 p.Output("platform/linuxbsd/p.h","platform",("protocol",)))
        inv=replace(self.inv,outputs=outputs,headers=self.inv.headers+
                    (p.Header("core/a.gen.h",("core",),generated_origin="core",sha256="b"*64),))
        result=self.call(inv)
        self.assertEqual([r.origin for r in result.request.generated],["core","compression-stage","platform"])
        self.assertEqual(result.outputs,outputs)
        self.assertIn("generated-physical-receipts",result.prerequisites)
        self.assertEqual(len(result.request.inputs),2)

    def test_host_identity_missing_or_changed_refused(self):
        for host in ((),(self.unit,), (self.unit,replace(self.header,blob="5"*40))):
            with self.subTest(host=host),self.assertRaises(ValueError):self.call(host=host)
        with self.assertRaises(ValueError):self.call(expected=(m.Repository("","6"*40),))

    def test_nested_origin_requires_exact_owner(self):
        nested=m.Repository("egp-engine/vendor","7"*40)
        pins=self.pins+(nested,)
        row=p.Identity("egp-engine/vendor/a.h","egp-engine/vendor","7"*40,"a.h","8"*40,"100644",("vendor",))
        inv=replace(self.inv,tracked=(row,),headers=(p.Header("vendor/a.h",("include",),authored=row),))
        result=p.adapt(inv,pins,pins,(row,))
        self.assertEqual(result.request.inputs[0].path,row.path)
        bad=replace(row,repository="egp-engine",commit="2"*40,relative="vendor/a.h")
        with self.assertRaises(ValueError):p.adapt(replace(inv,tracked=(bad,)),pins,pins,(bad,))

    def test_unknown_and_mixed_header_origins_refused(self):
        for header in (replace(self.inv.headers[0],generated_origin="core"),
                       p.Header("unknown.h",("header",),generated_origin="core")):
            with self.subTest(header=header),self.assertRaises(ValueError):
                self.call(replace(self.inv,headers=(header,)))
        with self.assertRaises(ValueError):self.call(replace(self.inv,outputs=(p.Output("x","unknown",()),)))
        with self.assertRaises(ValueError):self.call(replace(self.inv,outputs=(p.Output("x","core",(),"b"*64,"wrong/x"),)))

    def test_missing_prerequisites_stay_explicit(self):
        result=self.call(replace(self.inv,unresolved=("missing-header",),issues=("module-output",),
            groups_without_headers=("harfbuzz",),missing_generated=("x.gen.h",),compression_inventory_missing=True))
        self.assertEqual(result.request.unresolved,("missing-header","module-output"))
        for gap in ("vendor-headers:harfbuzz","missing-generated:x.gen.h","compression-inventory","vendor-dependency-closure"):
            self.assertIn(gap,result.prerequisites)
        self.assertFalse(result.admitted)


if __name__ == "__main__": unittest.main()
