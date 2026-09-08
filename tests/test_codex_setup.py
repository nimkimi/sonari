"""Supported Codex setup command boundary, with no live CLI/auth/config."""
import json
from types import SimpleNamespace

import pytest


def _runner(enabled=True, hooks=False):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        assert kwargs['timeout'] <= 3 and kwargs['capture_output']
        if argv[1:3] == ['plugin', 'list']:
            out = json.dumps({'installed': [{'name':'sonari', 'installed':True, 'enabled':enabled}]})
        else:
            out = 'hooks stable ' + str(hooks).lower() + '\nplugins stable true\n'
        return SimpleNamespace(returncode=0, stdout=out)
    return run, calls


def test_setup_enables_only_hooks_for_enabled_sonari_plugin():
    from sonari.codex_setup import configure_codex
    run, calls = _runner()
    assert configure_codex(executable='/fake/codex', run=run)[0]
    assert calls == [['/fake/codex','plugin','list','--json'],
                     ['/fake/codex','features','list'],
                     ['/fake/codex','features','enable','hooks']]


@pytest.mark.parametrize('enabled,hooks,state', [(False,False,'disabled'),(True,False,'hooks_disabled'),(True,True,'enabled')])
def test_doctor_reports_effective_enabled_state_without_writing(enabled, hooks, state):
    from sonari.codex_setup import inspect_codex
    run, calls = _runner(enabled, hooks)
    assert inspect_codex(executable='/fake/codex', run=run)[0] == state
    assert not any('enable' in c or 'add' in c for c in calls)


def test_disabled_plugin_is_never_enabled_by_setup():
    from sonari.codex_setup import configure_codex
    run, calls = _runner(False)
    assert configure_codex(executable='/fake/codex', run=run)[0]
    assert len(calls) == 1


def test_unknown_optional_codex_never_mutates_or_blocks_shared_setup():
    from sonari.codex_setup import configure_codex
    calls = []
    def broken(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1,stdout='')
    ok, detail = configure_codex(executable='/old/codex',run=broken)
    assert ok and 'cannot verify' in detail
    assert len(calls) == 1
