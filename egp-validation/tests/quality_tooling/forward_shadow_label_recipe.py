"""Private validation recipe only. No header emission or cache lookup."""

from dataclasses import dataclass
from hashlib import sha256
from typing import ClassVar, Mapping

from forward_shadow_label_transform import instrument_fragment


BASE = "servers/rendering/renderer_rd/shaders/"
SCENE = BASE + "forward_clustered/scene_forward_clustered.glsl"
PRIVATE_SCENE = BASE + "forward_clustered/scene_forward_clustered_validation.glsl"
PRIVATE_CLASS = "SceneForwardClusteredValidationShaderRD"
SHADERS = tuple(sorted((SCENE, *(BASE + name + "_inc.glsl" for name in (
    "area_lights", "bicubic_filter", "cluster_data", "decal_data",
    "forward_clustered/scene_forward_clustered", "half", "light_data", "oct",
    "scene_data", "scene_forward_aa", "scene_forward_gi", "scene_forward_lights",
    "scene_forward_streaming", "scene_forward_vertex_lights",
)))))
INPUTS = ("glsl_builders.py", "methods.py", *SHADERS)
_CLOSURE = "fb45638250f43b3584b7e8371d1407e846217cd5adc4a5c380266a5c83410ded"
_PRIVATE = "c669840b98409eda8eea229e004cf09a8bba5ce6dbd97df9755cfdd2e1e142c7"
GUARDS = frozenset(("TESTS_ENABLED", "EGP_VALIDATE_FORWARD_SHADOW_LABELS"))


# Exact defined() exclusions in the pinned private fragment, plus the switch
# itself, which only the specialized variant may supply.
_BLOCKED = frozenset("""
    MODE_RENDER_DEPTH MODE_SEPARATE_SPECULAR MOTION_VECTORS USE_LIGHTMAP USE_MULTIVIEW
    UBERSHADER MODE_DUAL_PARABOLOID MODE_RENDER_MATERIAL MODE_RENDER_NORMAL_ROUGHNESS
    MODE_RENDER_VOXEL_GI USE_PARTICLE_TRAILS USE_OPAQUE_PREPASS PREMUL_ALPHA_USED
    ALPHA_SCISSOR_USED ALPHA_HASH_USED DISCARD_USED DEPTH_USED DEPTH_TEST_DISABLED_USED
    DEPTH_DRAW_NEVER_USED STENCIL_WRITE_USED EGP_SHADOW_RECEIVER_LABEL
""".split())


@dataclass(frozen=True)
class BaseGroup:
    """Sealed private inventory. Role order is receiver, caster. Versions may coincide.

    Each row carries all effective macro names at the private fragment guard
    excluding the slot's own define. Do not union sibling variant switches.
    """
    versions: frozenset[str]
    rows: tuple[tuple[str, frozenset[str]], ...]
    sealed: bool
    owner: str
    role_versions: tuple[str, str]
    manifest_digest: bytes  # Independent identity of the full sealed material manifest.


def _check_group(group: BaseGroup) -> None:
    if (not isinstance(group, BaseGroup) or group.sealed is not True
            or not isinstance(group.versions, frozenset) or not group.versions
            or not isinstance(group.rows, tuple)):
        raise ValueError("requires a sealed base group")
    if (group.owner != PRIVATE_CLASS or not isinstance(group.role_versions, tuple)
            or len(group.role_versions) != 2
            or any(not isinstance(v, str) or not v for v in group.role_versions)
            or frozenset(group.role_versions) != group.versions
            or not isinstance(group.manifest_digest, bytes) or len(group.manifest_digest) != 32
            or not any(group.manifest_digest)):
        raise ValueError("requires the private two-role material inventory")
    seen = set()
    for row in group.rows:
        if not isinstance(row, tuple) or len(row) != 2:
            raise ValueError("expected immutable version and macro pair")
        version, macros = row
        if not version or version not in group.versions or version in seen:
            raise ValueError("unknown or duplicate base-group version")
        if not isinstance(macros, frozenset) or any(
                not isinstance(name, str) or not name.isascii() or not name.isidentifier() for name in macros):
            raise ValueError("expected effective macro names")
        if macros & _BLOCKED:
            raise ValueError("base-group version conflicts with the private variant")
        seen.add(version)
    if seen != group.versions:
        raise ValueError("missing base-group version")


@dataclass(frozen=True)
class PrivateRecipe:
    """Logical inputs for one fresh, cache-disabled validation owner."""
    group: BaseGroup
    template: str
    extra: tuple[tuple[str, str], ...]
    name: ClassVar[str] = "shader_" + PRIVATE_SCENE
    helper: ClassVar[str] = "glsl_builders.py"
    function: ClassVar[str] = "build_rd_header"
    inputs: ClassVar[tuple[str, ...]] = (PRIVATE_SCENE,)
    shader_class: ClassVar[str] = PRIVATE_CLASS
    variant_define: ClassVar[str] = "EGP_SHADOW_RECEIVER_LABEL"
    local_variant: ClassVar[int] = 0
    abi: ClassVar[int] = 1
    template_sha256: ClassVar[str] = _PRIVATE
    product_enabled: ClassVar[bool] = False
    cache_enabled: ClassVar[bool] = False

    @property
    def namespace(self) -> str:
        return f"validation/forward-shadow/private-owner-v1/{_CLOSURE}/{_PRIVATE}/{self.group.manifest_digest.hex()}"

    @property
    def source(self) -> str:
        return f"{self.namespace}/src/{PRIVATE_SCENE}"

    @property
    def header(self) -> str:
        return f"{self.namespace}/include/egp_shadow_private/{PRIVATE_SCENE}.gen.h"


def plan_private_label(sources: Mapping[str, bytes], *, defines: frozenset[str],
                       profile: str, engine_tests: bool, group: BaseGroup,
                       source_name: str, shader_class: str,
                       validation_only: bool, cache_disabled: bool, fresh_output: bool) -> PrivateRecipe:
    """Require the exact private switches and trusted LF snapshots, never generated inputs."""
    if (defines != GUARDS or validation_only is not True or cache_disabled is not True
            or fresh_output is not True):
        raise ValueError("requires fresh isolated validation with caches disabled")
    if profile != 'editor' or engine_tests is not True:
        raise ValueError('requires the editor test profile')
    # glsl_builders.build_rd_header derives both class and setup name from the input.
    if not isinstance(source_name, str):
        raise ValueError('missing validation shader source name')
    derived = source_name.rsplit("/", 1)[-1].replace(".glsl", "").title().replace("_", "").replace(".", "")
    if source_name != PRIVATE_SCENE or shader_class != PRIVATE_CLASS or derived + "ShaderRD" != shader_class:
        raise ValueError("expected distinct validation shader identity")
    _check_group(group)
    if set(sources) != set(INPUTS):
        raise ValueError("expected exactly the reviewed scene closure and RD helpers")
    snapshot = {name: sources[name] for name in INPUTS}
    if not all(isinstance(data, bytes) for data in snapshot.values()):
        raise ValueError("expected immutable source bytes")
    digests = {name: sha256(data).hexdigest() for name, data in snapshot.items()}
    manifest = "".join(f"{name} {digest}\n" for name, digest in digests.items())
    if sha256(manifest.encode()).hexdigest() != _CLOSURE:
        raise ValueError("unreviewed shader dependency or generator")
    template = instrument_fragment(snapshot[SCENE].decode("utf-8"))
    if sha256(template.encode()).hexdigest() != _PRIVATE:
        raise ValueError("private template does not match the renderer key")
    # Keep stock provenance above. The job and its self-dependency share the
    # renamed root, with all other includes at their original relative paths.
    extra = tuple(sorted((PRIVATE_SCENE, _PRIVATE) if name == SCENE else (name, digests[name])
                         for name in SHADERS))
    return PrivateRecipe(group, template, extra)
