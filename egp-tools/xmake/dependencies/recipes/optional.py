def recipes():
    return {
        'glaze': {'source': 'egp-gde/gde-glaze/glaze', 'backend': 'headers',
                  'include_source': 'include', 'headers': ['include/glaze/**/*.hpp'],
                  'libraries': [], 'options': {}},
        'fastnoise2': {
            'source': 'egp-gde/gde-fastnoise2/FastNoise2', 'backend': 'cmake',
            'libraries': ['FastNoise','FastSIMD_FastNoise','FastSIMD'], 'headers': ['include/FastNoise/**/*.h'],
            'windows_compiler': 'clang-cl',
            # Recorded patches applied to the isolated copy: they remove the vendor's warning suppressions
            # (/wd4251, -Wno-nan-infinity-disabled, #pragma warning(disable:4250)).
            'patches': ['patches/fastnoise2/0001-no-warning-suppression.patch'],
            'linux_gnu_cxx_flags': ['-fno-gnu-unique'],
            'consumer_defines': ['FASTNOISE_STATIC_LIB','FASTSIMD_STATIC_LIB','FASTSIMD_IS_RELAXED=1','FASTNOISE2_VERSION="1.1.1"'],
            'options': {'FASTNOISE2_TOOLS': 'OFF', 'FASTNOISE2_TESTS': 'OFF',
                        'FASTNOISE2_UTILITY': 'OFF'},
            'requires': [{'name': 'FastSIMD',
                          'revision': '1059f95cfda54910c252a038eb52466253a740cc',
                          'url': 'https://github.com/Auburn/FastSIMD.git',
                          'provenance': '.egp-data/cache/fastsimd-provenance/1059f95cfda54910c252a038eb52466253a740cc.json',
                          'source': '.egp-data/cache/fastsimd/1059f95cfda54910c252a038eb52466253a740cc',
                          # Exact-commit archive pins: the build extracts this itself (acquire.py).
                          'archive': '.egp-data/cache/fastsimd-archives/1059f95cfda54910c252a038eb52466253a740cc/FastSIMD.tar.gz',
                          'archive_sha256': 'd78a4dfcda72a1c8d6710f0bb0c712e2c760ccbf5d17e2d12ab640b7689c0cec',
                          'source_tree_sha256': '9b1627488c60ba5406d28aa51e88b202719242b3b31dc004dea6b7dced115436',
                          'file_count': 64,
                          'cmake_option': 'CPM_FastSIMD_SOURCE'}],
        },
    }
