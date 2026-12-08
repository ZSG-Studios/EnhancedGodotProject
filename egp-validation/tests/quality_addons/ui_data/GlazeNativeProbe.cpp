#include "glaze_json.h"
#include "glaze_beve.h"
#include <godot_cpp/godot.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <godot_cpp/classes/ref.hpp>
#include <cstdio>
using namespace godot;
namespace {
void check(const char *name, bool ok) { std::printf("GLAZE_CHECK|%s|%d\n", name, int(ok)); }
void keys(const char *name, const Variant &value, const String &key) {
 Dictionary dict = value;
 check(name, dict.size() == 2 && dict.has(key) && dict.has("x") && int64_t(dict[key]) == 1 && int64_t(dict["x"]) == 2);
}
void initialize(ModuleInitializationLevel level) {
 if (level != MODULE_INITIALIZATION_LEVEL_SCENE) return;
 GDREGISTER_CLASS(GlazeJSON); GDREGISTER_CLASS(GlazeBEVE);
 Ref<GlazeJSON> json; json.instantiate(); Ref<GlazeBEVE> beve; beve.instantiate();
 String text = String::chr(0xFEFF) + "x";
 check("json-leading", String(json->parse("\"\\uFEFFx\"")) == text);
 check("plain-control", String(json->parse("\"plain\"")) == "plain");
 check("empty-control", String(json->parse("\"\"")) == "");
 check("interior-control", String(json->parse("\"x\\uFEFFy\"")) == String("x") + String::chr(0xFEFF) + "y");
 check("json-roundtrip", String(json->parse(json->stringify(text))) == text);
 check("jsonb-roundtrip", String(json->decode_jsonb(json->encode_jsonb(text))) == text);
 check("beve-roundtrip", String(beve->decode(beve->encode(text))) == text);
 Dictionary dict; dict[text] = 1; dict["x"] = 2;
 keys("json-keys", json->parse(json->stringify(dict)), text);
 keys("jsonb-keys", json->decode_jsonb(json->encode_jsonb(dict)), text);
 keys("beve-keys", beve->decode(beve->encode(dict)), text);
 std::fflush(stdout);
}
}
extern "C" GDExtensionBool GDE_EXPORT gde_glaze_probe_init(GDExtensionInterfaceGetProcAddress get_proc, GDExtensionClassLibraryPtr lib, GDExtensionInitialization *init) {
 GDExtensionBinding::InitObject obj(get_proc, lib, init); obj.register_initializer(initialize);
 obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE); return obj.init();
}
