"""Pre-expanded synthetic desktop link inputs. No object files are consulted."""

PROVIDERS_30 = (
    "bridge/provider/project_entry",
    "bridge/provider/session_bridge",
    "bridge/provider/editor_mixed",
    "change_set",
    "component_store",
    "document_history",
    "documents",
    "editor_session",
    "fixed_step",
    "hierarchy",
    "inspector",
    "lifecycle",
    "manipulation",
    "play_session",
    "presentation",
    "query",
    "scheduler",
    "session_host_60",
    "session_host",
    "session_pump",
    "sparse_tags",
    "standalone",
    "system_graph",
    "tag_snapshot",
    "transform",
    "type_registry",
    "viewport_controller",
    "viewport_selection",
    "world_runtime",
    "world",
)
PROVIDERS_31 = PROVIDERS_30[:3] + ("bridge/provider/editor_document_host",) + PROVIDERS_30[3:]
OBJECT_GROUP = "objects/egp-selected-world-objects"


def configured_objects(providers, extension):
    return tuple(
        (f"source/core/egp_world/{name}.cpp", f"{OBJECT_GROUP}/core/egp_world/{name}.cpp{extension}")
        for name in providers
    )


def expanded_cases(objects, other_object, extension):
    """Return named (operands, expected membership) cases for a selected link."""
    similarly_named = f"objects/egp-engine/misplaced/{objects[0].rsplit('/', 1)[-1]}"
    unexpected_selected = f"{OBJECT_GROUP}/wrong/project_entry.cpp{extension}"
    return (
        ("complete", (other_object, *objects), True),
        ("reordered operands", (*reversed(objects), other_object), True),
        ("all missing", (other_object,), False),
        ("one missing", (other_object, *objects[1:]), False),
        ("duplicate masked by missing member", (other_object, objects[1], *objects[1:]), False),
        ("extra duplicate", (other_object, *objects, objects[-1]), False),
        ("same basename outside configured directory", (other_object, similarly_named, *objects[1:]), False),
        ("substituted selected path", (other_object, unexpected_selected, *objects[1:]), False),
        ("extra unconfigured selected path", (other_object, *objects, unexpected_selected), False),
    )


def disabled_cases(objects, other_object, extension):
    return (
        ("ordinary disabled link", (other_object,), True),
        ("disabled link leaked configured path", (other_object, objects[0]), False),
        ("disabled link leaked unconfigured group object",
         (other_object, f"{OBJECT_GROUP}/unconfigured.cpp{extension}"), False),
    )


def version_cases(objects_30, objects_31, other_object):
    """Return named (selected_count, operands, expected membership) cases."""
    return (
        ("selected 30 exact", 30, (other_object, *objects_30), True),
        ("selected 31 exact", 31, (other_object, *objects_31), True),
        ("selected 31 missing document host", 31, (other_object, *objects_30), False),
        ("selected 30 unexpectedly includes document host", 30, (other_object, *objects_31), False),
    )


def identity_cases(expected, other_output):
    """Identity tuples describe consumer, profile and artifact independently."""
    consumer, profile, output = expected
    return (
        ("identity matches", expected, True),
        ("wrong consumer", ("egp-world-headless", profile, output), False),
        ("wrong profile", (consumer, "template_release", output), False),
        ("wrong output", (consumer, profile, other_output), False),
    )
