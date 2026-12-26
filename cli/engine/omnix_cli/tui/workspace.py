"""Read and sanitize workspace data shared by native and Python terminal clients."""

from __future__ import annotations

import re
from pathlib import Path

from omnix_cli.core.exceptions import OmnixError
from omnix_cli.core.state_manager import StateManager
from omnix_cli.schemas.artifacts import Artifact

# Strip complete ANSI/OSC sequences, then remaining terminal control characters.
ESCAPES = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]")
CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def clean(text: str) -> str:
    return CONTROLS.sub("", ESCAPES.sub("", text.replace("\r\n", "\n")))


def artifact_snapshot(workspace: Path) -> dict[str, str]:
    """Read a bounded set of artifact bodies, never arbitrary application files."""
    result: dict[str, str] = {}
    root = workspace / ".project" / "artifacts"
    for path in sorted(root.glob("*.json"))[:256]:
        try:
            if path.is_symlink() or path.stat().st_size > 1_048_576:
                continue
            artifact = Artifact.model_validate_json(path.read_text(encoding="utf-8"))
            result[f".project/artifacts/{path.name}"] = artifact.content
        except (OSError, ValueError):
            continue
    return result


def project_context(workspace: Path) -> tuple[str, str, str]:
    """Read configuration without contacting providers or creating account state."""
    state = StateManager(workspace)
    if not state.project_dir.exists():
        details = f"Not initialized. Start with /init.\n\nPath\n{workspace}"
        return workspace.name, "Unconfigured", details
    try:
        blueprint = state.load_blueprint()
        memory = state.load_memory()
        models = state.load_models()
        model = models.master
        assignment = f"{model.provider or 'unset'}:{model.model or 'unset'}" if model else "Local"
        details = (
            f"Project\n{blueprint.project_name or workspace.name}\n\nPath\n{workspace}\n\n"
            f"Agent\nMaster\n\nModel\n{assignment}\n\n"
            f"Context\n{len(memory.goals)} goals\n{len(memory.decisions)} decisions\n"
            f"{len(memory.conversations)} messages\n\n"
            "Storage\n.project/\n\n"
            "Specialists\nModel-routed builds or explicit commands\n\n"
            "Providers\nConfiguration is not a live connection check.\n\n"
            "Account\nUse /status to check."
        )
        return clean(blueprint.project_name or workspace.name), clean(assignment), clean(details)
    except (OmnixError, OSError, ValueError) as exc:
        return workspace.name, "Invalid state", clean(str(exc))
