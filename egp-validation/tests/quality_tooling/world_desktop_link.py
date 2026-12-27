"""Compare trusted, already expanded desktop link and configuration inputs."""

from collections import Counter
from dataclasses import dataclass
import re
from typing import Literal


@dataclass(frozen=True)
class LinkContext:
    consumer: str
    profile: str
    output: str
    revisions: tuple[str, str, str]  # root, engine, GDE
    workspace_id: str
    case_sensitive_paths: bool


@dataclass(frozen=True)
class ProviderSource:
    path: str
    git_blob: str


@dataclass(frozen=True)
class ProviderObject:
    source: ProviderSource
    object_path: str


@dataclass(frozen=True)
class UnrelatedObject:
    owner: str
    source: ProviderSource
    object_path: str


@dataclass(frozen=True)
class ConfiguredLink:
    context: LinkContext
    enabled: bool
    provider_count: Literal[30, 31]
    expected_sources: tuple[ProviderSource, ...]
    provider_objects: tuple[ProviderObject, ...]
    selected_object_directory: str
    unrelated_objects: tuple[UnrelatedObject, ...] = ()


@dataclass(frozen=True)
class ObservedLink:
    context: LinkContext
    object_paths: tuple[str, ...]


@dataclass(frozen=True)
class LinkMembership:
    status: Literal["membership_match", "incomplete"]
    reason: str | None = None
    missing: tuple[str, ...] = ()
    duplicate: tuple[str, ...] = ()
    unexpected: tuple[str, ...] = ()
    unclassified: tuple[str, ...] = ()


def _relative_path(path):
    return (
        type(path) is str and not any(char in path for char in (chr(92), ":", chr(0), "\n", "\r"))
        and not path.startswith("@")
        and all(part not in ("", ".", "..") for part in path.split("/"))
    )


def _git_id(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def _source_identity(row):
    return type(row) is ProviderSource and _relative_path(row.path) and _git_id(row.git_blob)


def _context_key(context):
    if (
        type(context) is not LinkContext
        or not all(type(value) is str and value.strip()
                   for value in (context.consumer, context.profile, context.workspace_id))
        or not _relative_path(context.output)
        or type(context.revisions) is not tuple or len(context.revisions) != 3
        or not all(_git_id(value) for value in context.revisions)
        or type(context.case_sensitive_paths) is not bool
    ):
        return None
    output = context.output if context.case_sensitive_paths else context.output.casefold()
    return (context.consumer, context.profile, output, context.revisions,
            context.workspace_id, context.case_sensitive_paths)


def compare_desktop_link(configured: ConfiguredLink, observed: ObservedLink | None) -> LinkMembership:
    """Require a matched expanded observation and exact selected-object multiplicity.

    Expected source identities are independent of the configured source/object
    mapping. All paths are canonical, workspace-relative slash paths supplied
    in the same identity namespace. Unrelated rows require positive configured
    ownership; a path outside the selected directory is insufficient.
    """
    if type(configured) is not ConfiguredLink:
        return LinkMembership("incomplete", "configuration_invalid")
    context = _context_key(configured.context)
    if context is None:
        return LinkMembership("incomplete", "configuration_context_invalid")
    if type(observed) is not ObservedLink:
        return LinkMembership("incomplete", "link_observation_missing")
    if _context_key(observed.context) != context:
        return LinkMembership("incomplete", "link_context_mismatch")
    if type(observed.object_paths) is not tuple or not all(_relative_path(p) for p in observed.object_paths):
        return LinkMembership("incomplete", "link_paths_invalid")
    if (
        type(configured.enabled) is not bool
        or type(configured.provider_count) is not int or configured.provider_count not in (30, 31)
        or not _relative_path(configured.selected_object_directory)
    ):
        return LinkMembership("incomplete", "configuration_invalid")

    key = str if configured.context.case_sensitive_paths else str.casefold
    directory = key(configured.selected_object_directory)
    prefix = directory + "/"
    expected = configured.expected_sources
    mapping = configured.provider_objects
    if (
        type(expected) is not tuple or len(expected) != configured.provider_count
        or not all(_source_identity(row) for row in expected)
        or len({key(row.path) for row in expected}) != len(expected)
    ):
        return LinkMembership("incomplete", "expected_roster_invalid")
    if type(mapping) is not tuple or len(mapping) != len(expected) or any(
        type(row) is not ProviderObject or type(row.source) is not ProviderSource
        or not _relative_path(row.object_path) or not key(row.object_path).startswith(prefix)
        for row in mapping
    ):
        return LinkMembership("incomplete", "provider_mapping_invalid")
    if tuple(row.source for row in mapping) != expected:
        return LinkMembership("incomplete", "provider_mapping_source_mismatch")
    expected_objects = {key(row.object_path) for row in mapping}
    if len(expected_objects) != len(mapping):
        return LinkMembership("incomplete", "provider_mapping_alias")

    unrelated = configured.unrelated_objects
    if type(unrelated) is not tuple or any(
        type(row) is not UnrelatedObject or not _source_identity(row.source)
        or type(row.owner) is not str or not row.owner.strip() or row.owner != row.owner.strip()
        or not _relative_path(row.object_path)
        for row in unrelated
    ):
        return LinkMembership("incomplete", "unrelated_ownership_invalid")

    unrelated_paths = {key(row.object_path) for row in unrelated}
    if len(unrelated_paths) != len(unrelated):
        return LinkMembership("incomplete", "unrelated_ownership_alias")
    selected_sources = {key(row.path) for row in expected}
    selected_blobs = {row.git_blob for row in expected}

    def in_selected_directory(path):
        return path == directory or path.startswith(prefix)

    if (
        any(in_selected_directory(path) for path in unrelated_paths)
        or any(row.owner.casefold() == "egp-selected-world-objects"
               or key(row.source.path) in selected_sources or row.source.git_blob in selected_blobs
               for row in unrelated)
    ):
        return LinkMembership("incomplete", "unrelated_selected_conflict")

    observed_counts = Counter(map(key, observed.object_paths))
    selected = {path: count for path, count in observed_counts.items() if in_selected_directory(path)}
    unclassified = tuple(sorted(observed_counts.keys() - selected.keys() - unrelated_paths))
    required = expected_objects if configured.enabled else set()
    missing = tuple(sorted(required - selected.keys()))
    duplicate = tuple(sorted(path for path, count in selected.items() if path in required and count > 1))
    unexpected = tuple(sorted(selected.keys() - required))
    if missing or duplicate or unexpected:
        return LinkMembership("incomplete", "selected_object_mismatch", missing, duplicate, unexpected, unclassified)
    if unclassified:
        return LinkMembership("incomplete", "object_ownership_unclassified", unclassified=unclassified)
    return LinkMembership("membership_match")
