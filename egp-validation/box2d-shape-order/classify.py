"""Classify preserved public shape-order evidence; never launch an engine."""

CONTROL_LABELS = {
    'initial-body-space', 'initial-shape-count', 'initial-centre',
    'grown-shape-count', 'removed-shape-count', 'body-remains-attached',
}
NEGATIVE_QUERY_DIAGNOSTIC = 'ERROR: Condition "overlap.shape->get_index() < 0" is true. Returning: 0'
EXPECTED_LABELS = CONTROL_LABELS | {
    f'{phase}-centre-{index:03d}' for phase in ('growth', 'remove') for index in range(128)
}


def classify(record):
    checks = record.get('checks', [])
    markers = record.get('markers', [])
    failures = [row for row in checks if row.get('passed') is False]
    diagnostics = record.get('diagnostics', [])
    cleanup = record.get('cleanup', {})
    commands = record.get('commands', [])
    labels = [row.get('label') for row in checks]
    full = (len(checks) == 262 and len(set(labels)) == 262 and set(labels) == EXPECTED_LABELS
            and all(type(row.get('passed')) is bool for row in checks)
            and len(markers) == 1 and markers[0].get('total') == 262
            and markers[0].get('failed') == len(failures)
            and markers[0].get('passed') == 262 - len(failures)
            and markers[0].get('physicsFramesAfterFree') == 3)
    # The 262 checks are Box2D's only if Box2D's server answered them: exactly one server line naming it.
    box2d_server = [row.get('physics2d') for row in record.get('servers', [])] == ['Box2DPhysicsServer2D']
    full = full and box2d_server
    controls = [row for row in checks if row.get('label') in CONTROL_LABELS]
    controls_pass = len(controls) == 6 and all(row['passed'] for row in controls)
    natural = (cleanup.get('state') == 'DONE' and cleanup.get('source_stable') is True
               and cleanup.get('reason') is None and cleanup.get('remaining_pids') == [])
    phases_valid = (len(commands) == 2 and commands[0].get('name') == 'import'
                    and commands[0].get('exit') == 0 and commands[1].get('name') == 'runtime')
    exit_code = commands[-1].get('exit') if phases_valid else None
    same_exit = natural and cleanup.get('root_exit') == exit_code
    zero_hits = [row for row in failures if isinstance(row.get('detail'), dict)
                 and row['detail'].get('hits') == 0 and row['detail'].get('expectedIndex', -1) >= 0]
    exact_negative_diagnostics = (
        all(line == NEGATIVE_QUERY_DIAGNOSTIC for line in diagnostics)
        and len(diagnostics) == len(zero_hits)
    )
    verdict = 'INCONCLUSIVE'
    if full and controls_pass and phases_valid and same_exit:
        if not failures and not diagnostics and exit_code == 0:
            verdict = 'SUCCESSOR_PASS' if record.get('variant') == 'successor' else 'PREDECESSOR_NONREPRODUCTION'
        elif (record.get('variant') == 'predecessor' and failures and exit_code == 1
              and all(row['label'] not in CONTROL_LABELS for row in failures)
              and exact_negative_diagnostics):
            verdict = 'PREDECESSOR_FUNCTIONAL_FAILURE'
    return dict(verdict=verdict, full_262_assertion_vector=full, box2d_server=box2d_server,
                six_controls_pass=controls_pass, natural_cleanup=natural,
                public_failures=len(failures), missing_hit_failures=len(zero_hits),
                expected_native_guard_diagnostics=len(diagnostics) if exact_negative_diagnostics else None,
                exact_negative_diagnostic_count_matches=exact_negative_diagnostics,
                all_diagnostics_retained=diagnostics,
                growth_failures=[row['label'] for row in failures if row['label'].startswith('growth-')],
                removal_failures=[row['label'] for row in failures if row['label'].startswith('remove-')])
