"""A version change must not leave the old packages beside the new ones in a reused build folder."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import metadata


class OtherVersions(unittest.TestCase):
    def test_only_own_packages_of_other_versions_go(self):
        keep = ["GodotSharp.4.9.0-dev.nupkg", "GodotSharp.4.9.0-dev.snupkg", "GodotSharpEditor.4.9.0-dev.nupkg",
                "Godot.NET.Sdk.4.9.0-dev.nupkg", "Friflo.Engine.ECS.3.4.0.nupkg", "GodotSharp.Extras.1.0.0.nupkg"]
        gone = ["GodotSharp.4.8.0-rc.nupkg", "GodotSharp.4.8.0-rc.snupkg", "GodotSharpEditor.4.8.0-rc.nupkg",
                "Godot.NET.Sdk.4.8.0-rc.nupkg", "Godot.SourceGenerators.4.8.0-rc.nupkg"]
        with tempfile.TemporaryDirectory() as folder:
            for name in keep + gone:
                (Path(folder) / name).write_bytes(b"x")
            metadata.remove_other_versions(Path(folder), "4.9.0-dev")
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), sorted(keep))

    def test_a_missing_folder_is_fine(self):
        metadata.remove_other_versions(Path("does-not-exist"), "4.9.0-dev")


if __name__ == "__main__":
    unittest.main()
