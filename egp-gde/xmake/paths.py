"""Generated-data selection shared by GDE build-time helpers."""
from pathlib import Path


def data_root(workspace, explicit=None):
    if explicit is None:
        return Path(workspace).resolve() / ".egp-data"
    selected = Path(explicit)
    if not selected.is_absolute():
        raise ValueError("Explicit generated root must be absolute")
    selected = selected.resolve()
    if selected.name != ".egp-data" or selected.parent == selected.parent.parent:
        raise ValueError("Generated root must name .egp-data under an isolated project directory")
    return selected


def build_env(data):
    import os
    env = os.environ.copy()
    env.update(DOTNET_CLI_HOME=str(Path(data) / "cache/dotnet-home"),
               DOTNET_EnableDiagnostics="0", DOTNET_EnableDiagnostics_IPC="0",
               DOTNET_CLI_TELEMETRY_OPTOUT="1")
    return env


def engine_tool_args():
    # Headless alone can select the real Vulkan renderer in a new native editor.
    return ["--headless", "--rendering-method", "dummy", "--rendering-driver", "dummy"]
