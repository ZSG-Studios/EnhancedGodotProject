"""Compare trusted authored-graph observations for the native export fixture."""

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class NodeRole(StrEnum):
    SCENE_ROOT = "scene-root"
    BEHAVIOR_PLAYER = "behavior-player"


class ResourceRole(StrEnum):
    BEHAVIOR_TREE = "behavior-tree"
    SEQUENCE = "sequence"


@dataclass(frozen=True)
class NodeObservation:
    identity: str
    name: str
    role: NodeRole
    parent_id: str | None = None
    behavior_tree_id: str | None = None


@dataclass(frozen=True)
class ResourceObservation:
    identity: str
    role: ResourceRole
    root_task_id: str | None = None
    child_ids: tuple[str, ...] = ()
    override_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class SceneObservation:
    nodes: tuple[NodeObservation, ...]
    resources: tuple[ResourceObservation, ...]


@dataclass(frozen=True)
class SceneIdentities:
    """Expected authored IDs, with support for a pinned native identity mapping."""

    game: str = "Game"
    player: str = "Player"
    tree: str = "tree"
    sequence: str = "seq"


@dataclass(frozen=True)
class Issue:
    code: str
    identity: str


@dataclass(frozen=True)
class Comparison:
    issues: tuple[Issue, ...]

    @property
    def matches(self) -> bool:
        return not self.issues

    @property
    def runtime_status(self) -> Literal["runtime-pending"]:
        return "runtime-pending"


def compare_scene(
    observed: SceneObservation, *, identities: SceneIdentities = SceneIdentities(),
) -> Comparison:
    """Check the two authored nodes and their two embedded resources.

    The observer supplies only authored records and stable identities. Runtime
    internal children, transport and provenance belong to the capture adapter.
    """
    game, player, tree, sequence = identities.game, identities.player, identities.tree, identities.sequence
    expected_nodes = {game: ("Game", NodeRole.SCENE_ROOT), player: ("Player", NodeRole.BEHAVIOR_PLAYER)}
    expected_resources = {tree: ResourceRole.BEHAVIOR_TREE, sequence: ResourceRole.SEQUENCE}
    expected_ids = set(expected_nodes) | set(expected_resources)
    if len(expected_ids) != 4 or any(not identity.strip() for identity in expected_ids):
        raise ValueError("expected scene identities must be nonempty and distinct")

    counts = Counter(item.identity for item in (*observed.nodes, *observed.resources))
    issues = [
        Issue("missing-identity" if not identity.strip() else "duplicate-identity", identity)
        for identity, count in sorted(counts.items())
        if count > 1 or not identity.strip()
    ]
    nodes = {node.identity: node for node in observed.nodes if counts[node.identity] == 1}
    resources = {
        resource.identity: resource for resource in observed.resources if counts[resource.identity] == 1
    }

    for identity, (name, role) in expected_nodes.items():
        node = nodes.get(identity)
        if node is None:
            issues.append(Issue("missing-node", identity))
            continue
        if node.name != name or node.role != role:
            issues.append(Issue("wrong-node-name-or-role", identity))
        if node.parent_id != (game if identity == player else None):
            issues.append(Issue("wrong-parent", identity))
        expected_link = tree if identity == player else None
        if node.behavior_tree_id != expected_link or (identity == player and tree not in resources):
            issues.append(Issue("wrong-behavior-link", identity))

    for identity, role in expected_resources.items():
        resource = resources.get(identity)
        if resource is None:
            issues.append(Issue("missing-resource", identity))
            continue
        if resource.role != role:
            issues.append(Issue("wrong-resource-role", identity))
        if identity == tree:
            if resource.root_task_id != sequence or sequence not in resources:
                issues.append(Issue("wrong-root-task-link", identity))
            if resource.child_ids:
                issues.append(Issue("extra-tree-child", identity))
        if identity == sequence and (resource.child_ids or resource.override_names or resource.root_task_id is not None):
            issues.append(Issue("nonempty-sequence", identity))

    issues.extend(Issue("extra-node", identity) for identity in sorted(nodes.keys() - expected_nodes.keys()))
    issues.extend(
        Issue("extra-resource", identity)
        for identity in sorted(resources.keys() - expected_resources.keys())
    )
    return Comparison(tuple(issues))
