-- Standalone configuration probe. Never include this in the product graph.
set_project("egp-zstd-native-kind")
set_xmakever("3.0.0")
set_allowedplats("linux")

local source = "../../egp-engine/thirdparty/zstd/decompress/huf_decompress_amd64.S"

rule("egp.observe-zstd-kind")
    after_load(function (target)
        assert(target:plat() == "linux" and target:arch() == "x86_64", "Expected Linux x86_64")
        local expected = path.absolute(source, os.projectdir())
        assert(os.isfile(expected), "Missing committed Zstandard assembly source")
        local observed
        for _, batch in pairs(target:sourcebatches()) do
            for _, file in ipairs(batch.sourcefiles) do
                assert(path.absolute(file, os.projectdir()) == expected, "Unexpected probe input")
                assert(not observed, "Ambiguous assembly batch membership")
                assert(type(batch.sourcekind) == "string" and batch.sourcekind ~= "", "Missing source kind")
                observed = batch.sourcekind
            end
        end
        assert(observed, "No assembly batch")
        print("egp-zstd-native-kind linux x86_64 sourcekind=" .. observed)
    end)
rule_end()

target("egp-zstd-native-kind")
    set_default(false)
    set_kind("object")
    add_rules("egp.observe-zstd-kind")
    add_files(source)
    on_build(function ()
        raise("Configuration-only Zstandard source-kind probe")
    end)
target_end()
