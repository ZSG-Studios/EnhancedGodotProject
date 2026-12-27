"""Project the Status macro through the selected desktop's Linux include paths."""

from pathlib import Path
import re
import unittest


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"
MAIN = "main/main.h"
OS = "platform/linuxbsd/os_linuxbsd.cpp"
X11 = "platform/linuxbsd/x11/display_server_x11.cpp"
DISPLAY = "platform/linuxbsd/x11/display_server_x11.h"
WRAPPER = "platform/linuxbsd/x11/dynwrappers/xlib-so_wrap.h"
XLIB = "thirdparty/linuxbsd_headers/X11/Xlib.h"

INCLUDES = {
    "main/main.h": MAIN,
    "display_server_x11.h": DISPLAY,
    "x11/display_server_x11.h": DISPLAY,
    "x11/dynwrappers/xlib-so_wrap.h": WRAPPER,
    "thirdparty/linuxbsd_headers/X11/Xlib.h": XLIB,
    "X11/Xlib.h": XLIB,
}
PUSH = '#pragma push_macro("Status")'
UNDEF = "#undef Status"
POP = '#pragma pop_macro("Status")'


class StatusProjection:
    """Follow the local include edges and track only the Status macro."""

    def __init__(self, sources, flags):
        self.sources = sources
        self.defines = dict.fromkeys(flags)
        self.saved = []
        self.once = set()
        self.events = []
        self.lines = []

    def visit(self, path):
        if path in self.once:
            return
        self.events.append(("enter", path, self.defines.get("Status")))
        frames = []
        active = True
        depth = len(self.saved)
        code = re.sub(r"/\*[\s\S]*?\*/", "", self.sources[path])
        for raw in code.splitlines():
            line = raw.partition("//")[0].strip()
            directive = re.fullmatch(r"#\s*(\w+)\s*(.*)", line)
            if not directive:
                if active and line:
                    expanded = re.sub(r"\bStatus\b", self.defines.get("Status", "Status"), line)
                    self.lines.append((path, expanded))
                continue
            kind, arg = directive.groups()
            if kind in ("if", "ifdef", "ifndef", "elif", "else"):
                if kind in ("elif", "else"):
                    parent, taken = frames.pop()
                else:
                    parent, taken = active, False
                match = re.fullmatch(r"(!?)defined\((\w+)\)", arg)
                if kind == "else":
                    enabled = True
                elif kind in ("ifdef", "ifndef"):
                    enabled = (arg in self.defines) == (kind == "ifdef")
                elif match:
                    enabled = (match[2] in self.defines) != bool(match[1])
                else:
                    # Unrelated platform expressions are outside this projection.
                    enabled = arg == "1"
                active = parent and not taken and enabled
                frames.append((parent, taken or enabled))
            elif kind == "endif":
                active, _ = frames.pop()
            elif active:
                self.apply(path, depth, kind, arg)

        if frames or len(self.saved) != depth:
            raise AssertionError(f"unbalanced conditional or Status stack in {path}")
        self.events.append(("leave", path, self.defines.get("Status")))

    def apply(self, path, depth, kind, arg):
        name, _, value = arg.partition(" ")
        if kind == "define":
            if name == "Status":
                if path != XLIB or value.strip() != "int":
                    raise AssertionError(f"unexpected Status definition in {path}")
                self.events.append(("define", path, "int"))
            self.defines[name] = value.strip() or None
        elif kind == "include":
            target = INCLUDES.get(arg.strip('<>"'))
            if target:
                self.visit(target)
        elif kind == "pragma" and arg == "once":
            self.once.add(path)
        elif kind == "pragma" and arg == 'push_macro("Status")':
            self.events.append(("push", path, self.defines.get("Status")))
            self.saved.append(self.defines.get("Status"))
        elif kind == "undef" and arg == "Status":
            self.events.append(("undef", path, self.defines.get("Status")))
            self.defines.pop("Status", None)
        elif kind == "pragma" and arg == 'pop_macro("Status")':
            if len(self.saved) == depth:
                raise AssertionError(f"Status stack underflow in {path}")
            previous = self.saved.pop()
            self.events.append(("pop", path, previous))
            self.defines.pop("Status", None)
            if previous is not None:
                self.defines["Status"] = previous


class DesktopX11StatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {path: (ENGINE / path).read_text(encoding="utf-8")
                       for path in (MAIN, OS, X11, DISPLAY, WRAPPER, XLIB)}
        for path, source in cls.sources.items():
            if path != XLIB and re.search(r"(?m)^\s*#\s*define\s+Status\b", source):
                raise AssertionError(f"ambient Status definition in {path}")

    def verify(self, sources, entry, *, selected=True, x11=True, sowrap=True):
        flags = {"LINUXBSD_ENABLED", "__linux__"}
        flags.update(name for name, enabled in (("EGP_SELECTED_DESKTOP", selected),
                     ("X11_ENABLED", x11), ("SOWRAP_ENABLED", sowrap)) if enabled)
        projection = StatusProjection(sources, flags)
        projection.visit(entry)
        initial = "int" if x11 and entry == X11 else None
        final = "int" if x11 else None
        expected_entries = [entry]
        x11_headers = [DISPLAY] + ([WRAPPER] if sowrap else []) + [XLIB]
        if entry == OS:
            expected_entries += [MAIN] + (x11_headers if x11 else [])
        elif x11:
            expected_entries += x11_headers + [MAIN]
        else:
            expected_entries += [DISPLAY]
        self.assertEqual([path for event, path, _ in projection.events if event == "enter"], expected_entries)
        self.assertEqual([event for event in projection.events if event[0] == "define"],
                         [("define", XLIB, "int")] if x11 else [])
        self.assertEqual(projection.defines.get("Status"), final)

        actions = [(event, path, macro) for event, path, macro in projection.events
                   if event in ("push", "undef", "pop")]
        expected_actions = []
        if selected and MAIN in expected_entries:
            expected_actions += [(event, MAIN, initial) for event in ("push", "undef", "pop")]
        if selected and entry == OS:
            expected_actions += [(event, OS, final) for event in ("push", "undef", "pop")]
        self.assertEqual(actions, expected_actions)

        main = "\n".join(line for path, line in projection.lines if path == MAIN)
        os = "\n".join(line for path, line in projection.lines if path == OS)
        x11_body = "\n".join(line for path, line in projection.lines if path == X11)
        declarations = [
            "enum class Status : std::uint32_t;",
            "iteration_impl(egp::bridge::Status *pass)",
            "egp::bridge::Status begin_selected(",
            "desktop_iteration(egp::bridge::Status &status)",
        ]
        for declaration in declarations:
            self.assertEqual(declaration in main, selected and MAIN in expected_entries)
        self.assertNotRegex(main, r"enum class int\b|egp::bridge::int\b")
        if entry == OS and selected:
            self.assertIn("egp::bridge::Status status{};", os)
            self.assertIn("egp::bridge::Status::Ok", os)
            self.assertNotIn("if (Main::iteration())", os)
        elif entry == OS:
            self.assertIn("if (Main::iteration())", os)
            self.assertNotIn("Main::desktop_iteration(status)", os)
        if entry == X11 and x11:
            self.assertIn("\nint status;\n", x11_body)

    def test_both_include_orders_with_wrapped_and_direct_x11(self):
        for entry in (OS, X11):
            for sowrap in (True, False):
                with self.subTest(entry=entry, sowrap=sowrap):
                    self.verify(self.sources, entry, sowrap=sowrap)

    def test_selection_disabled_and_x11_disabled(self):
        for entry in (OS, X11):
            for selected, x11 in ((False, True), (True, False), (False, False)):
                with self.subTest(entry=entry, selected=selected, x11=x11):
                    self.verify(self.sources, entry, selected=selected, x11=x11)

    def test_unguarded_predecessor_and_incomplete_guards_are_rejected(self):
        for target, entry in ((MAIN, X11), (OS, OS)):
            for removed in ((PUSH,), (UNDEF,), (POP,), (PUSH, UNDEF, POP)):
                with self.subTest(target=target, removed=removed):
                    self.verify(self.sources, entry)
                    candidate = self.sources.copy()
                    for line in removed:
                        self.assertEqual(candidate[target].count(line), 1)
                        candidate[target] = candidate[target].replace(line, "", 1)
                    if PUSH in removed and UNDEF in removed and POP in removed:
                        projection = StatusProjection(candidate, {"EGP_SELECTED_DESKTOP", "X11_ENABLED",
                                                                  "SOWRAP_ENABLED", "__linux__"})
                        projection.visit(entry)
                        expanded = "\n".join(line for path, line in projection.lines if path == target)
                        for token in (("enum class int", "egp::bridge::int &status") if target == MAIN
                                      else ("egp::bridge::int status", "egp::bridge::int::Ok")):
                            self.assertIn(token, expanded)
                    with self.assertRaises(AssertionError):
                        self.verify(candidate, entry)

    def test_missing_xlib_define_and_ambient_replacement_are_rejected(self):
        self.verify(self.sources, X11)
        candidate = self.sources.copy()
        line = "#define Status int"
        self.assertEqual(candidate[XLIB].count(line), 1)
        candidate[XLIB] = candidate[XLIB].replace(line, "", 1)
        with self.assertRaises(AssertionError):
            self.verify(candidate, X11)
        candidate[DISPLAY] += "\n#define Status int\n"
        with self.assertRaises(AssertionError):
            self.verify(candidate, X11)


if __name__ == "__main__":
    unittest.main()
