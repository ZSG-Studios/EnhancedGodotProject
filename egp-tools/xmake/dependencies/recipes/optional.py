def recipes():
    return {
        'glaze': {'source': 'egp-gde/gde-glaze/glaze', 'backend': 'headers',
                  'include_source': 'include', 'headers': ['include/glaze/**/*.hpp'],
                  'libraries': [], 'options': {}},
        'fastnoise2': {
            'source': 'egp-gde/gde-fastnoise2/FastNoise2', 'backend': 'cmake',
            'libraries': ['FastNoise','FastSIMD_FastNoise','FastSIMD'], 'headers': ['include/FastNoise/**/*.h'],
            'windows_compiler': 'clang-cl',
            'linux_gnu_cxx_flags': ['-fno-gnu-unique'],
            'consumer_defines': ['FASTNOISE_STATIC_LIB','FASTSIMD_STATIC_LIB','FASTSIMD_IS_RELAXED=1','FASTNOISE2_VERSION="1.1.1"'],
            'options': {'FASTNOISE2_TOOLS': 'OFF', 'FASTNOISE2_TESTS': 'OFF',
                        'FASTNOISE2_UTILITY': 'OFF'},
            'requires': [{'name': 'FastSIMD',
                          'revision': 'f7e9ce6fca475731c0a3c115ec29dcfd36886b2a',
                          'url': 'https://github.com/Auburn/FastSIMD.git',
                          'provenance': '.egp-data/cache/fastsimd-provenance/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a.json',
                          'source': '.egp-data/cache/fastsimd/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a',
                          'cmake_option': 'CPM_FastSIMD_SOURCE'}],
        },
    }
