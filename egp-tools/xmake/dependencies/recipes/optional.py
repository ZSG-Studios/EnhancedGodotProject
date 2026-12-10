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
                          'revision': 'f7e9ce6fca475731c0a3c115ec29dcfd36886b2a',
                          'url': 'https://github.com/Auburn/FastSIMD.git',
                          'provenance': '.egp-data/cache/fastsimd-provenance/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a.json',
                          'source': '.egp-data/cache/fastsimd/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a',
                          # Exact-commit archive pins: the build extracts this itself (acquire.py).
                          'archive': '.egp-data/cache/fastsimd-archives/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a/FastSIMD.tar.gz',
                          'archive_sha256': '1bd7a8617bc6583baccad45e0e8100a2b2bcbb37e85e9fc8d9dbf226052a0b79',
                          'source_tree_sha256': '1dc84f13adc835ed419b4732be99ab0c4e7160f550801125977d933994180cb7',
                          'file_count': 62,
                          'cmake_option': 'CPM_FastSIMD_SOURCE'}],
        },
    }
