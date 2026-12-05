def recipes():
    return {'opus': {
        'source': 'egp-gde/gde-opus/opus', 'backend': 'cmake',
        'libraries': ['opus'], 'headers': ['include/opus/*.h'],
        'msvc_static_runtime_option': 'OPUS_STATIC_RUNTIME',
        'options': {**{f'OPUS_{name}': 'OFF' for name in (
            'BUILD_SHARED_LIBRARY', 'BUILD_TESTING', 'BUILD_PROGRAMS',
            'INSTALL_PKG_CONFIG_MODULE', 'INSTALL_CMAKE_CONFIG_MODULE',
            'STACK_PROTECTOR', 'FORTIFY_SOURCE', 'HARDENING', 'DRED',
            'OSCE', 'DEEP_PLC')}, 'OPUS_ENABLE_FLOAT_API': 'ON'},
        'allowed_options': ['OPUS_X86_MAY_HAVE_SSE', 'OPUS_X86_MAY_HAVE_SSE2',
                            'OPUS_X86_MAY_HAVE_SSE4_1', 'OPUS_X86_MAY_HAVE_AVX2'],
    }}
