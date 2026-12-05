"""Only vendor options; first-party bindings belong to the GDE lane."""


def recipes():
    result = {}
    for name in ('box2d', 'box3d'):
        key = name.upper()
        result[name] = {
            'source': f'egp-gde/gde-{name}/{name}', 'backend': 'cmake',
            'options': {f'{key}_{opt}': 'OFF' for opt in
                        ('SAMPLES', 'BENCHMARKS', 'DOCS', 'UNIT_TESTS',
                         'BUILD_SHADERS', 'COMPILE_WARNING_AS_ERROR', 'PROFILE')},
            'libraries': [name], 'headers': [f'include/{name}/*.h'],
            'precision_option': f'{key}_DOUBLE_PRECISION',
            'simd_option': f'{key}_DISABLE_SIMD',
            'allowed_options': [f'{key}_VALIDATE'],
        }
    return result
