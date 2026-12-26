"""In-memory fragment instrumentation for the private Forward+ validation variant."""

from hashlib import sha256


_STOCK = "92875f96b5f82a83e7b22d4c9d0f0b47ad575202526a9bd8bca1e90ad475e485"
_LABEL = "EGP_SHADOW_RECEIVER_LABEL"
_GUARD = """#ifdef EGP_SHADOW_RECEIVER_LABEL
#if defined(MODE_RENDER_DEPTH) || defined(MODE_SEPARATE_SPECULAR) || defined(MOTION_VECTORS) || defined(USE_LIGHTMAP) || defined(USE_MULTIVIEW) || defined(UBERSHADER)
#error Invalid receiver label variant
#endif
#if defined(MODE_DUAL_PARABOLOID) || defined(MODE_RENDER_MATERIAL) || defined(MODE_RENDER_NORMAL_ROUGHNESS) || defined(MODE_RENDER_VOXEL_GI)
#error Invalid receiver label depth mode
#endif
#if defined(USE_PARTICLE_TRAILS) || defined(USE_OPAQUE_PREPASS) || defined(PREMUL_ALPHA_USED) || defined(ALPHA_SCISSOR_USED) || defined(ALPHA_HASH_USED) || defined(DISCARD_USED)
#error Invalid receiver label material
#endif
#if defined(DEPTH_USED) || defined(DEPTH_TEST_DISABLED_USED) || defined(DEPTH_DRAW_NEVER_USED) || defined(STENCIL_WRITE_USED)
#error Invalid receiver label depth state
#endif
#endif

"""
_DECLARATION = """#ifdef EGP_SHADOW_RECEIVER_LABEL
layout(location = 1) out uint receiver_label;
#endif
"""
_WRITE = """#ifdef EGP_SHADOW_RECEIVER_LABEL
	receiver_label = instance_index_interp + 1u;
#endif
"""


def _after(text: str, left: str, right: str, addition: str) -> str:
    anchor = left + right
    if text.count(anchor) != 1:
        raise ValueError("missing or ambiguous fragment anchor")
    return text.replace(anchor, left + addition + right, 1)


def instrument_fragment(stock: str) -> str:
    """Return a private template. Only the guarded variant owner defines the switch.

    The validation context must prove two consecutive ordinary single-instance
    slots below UINT32_MAX before submission. Zero is reserved for the clear.
    """
    if stock.count("#[fragment]") != 1 or _LABEL in stock or "receiver_label" in stock:
        raise ValueError("expected one uninstrumented fragment stage")
    vertex, marker, fragment = stock.partition("#[fragment]")
    # The guard must run outside the depth/specular branches that hide frag_color.
    fragment = _after(fragment, "#GLOBALS\n\n", "#ifdef MODE_RENDER_DEPTH\n\n#ifdef MODE_RENDER_MATERIAL\n", _GUARD)
    fragment = _after(fragment, "layout(location = 0) out vec4 frag_color;\n",
                      "#endif // MODE_SEPARATE_SPECULAR\n", _DECLARATION)
    fragment = _after(fragment, "#endif //PREMUL_ALPHA_USED\n",
                      "\n#endif //MODE_SEPARATE_SPECULAR\n\n#endif //MODE_RENDER_DEPTH\n", _WRITE)
    # Also freeze the varying, indexing, discards, and enclosing branch structure.
    if sha256(stock.encode("utf-8")).hexdigest() != _STOCK:
        raise ValueError("unreviewed Forward+ scene template")
    return vertex + marker + fragment
