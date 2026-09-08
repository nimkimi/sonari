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


def _configuration_runner(listing, features='hooks stable true\nplugins stable true\n', enable_rc=0):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        if argv[0] != '/fake/codex':
            raise FileNotFoundError('unresolved executable')
        if argv[1:] == ['plugin','list','--json']:
            output, rc = json.dumps(listing), 0
        elif argv[1:] == ['features','list']:
            output, rc = features, 0
        elif argv[1:] == ['features','enable','hooks']:
            output, rc = '', enable_rc
        else:
            raise AssertionError('unexpected configuration command')
        return SimpleNamespace(returncode=rc, stdout=output if kwargs.get('text') else output.encode())
    return run, calls


@pytest.mark.parametrize('listing,state', [
    ({'installed':[]},'absent'),
    ({'installed':[{'name':'other','installed':True,'enabled':True}]},'absent'),
    ({'installed':[{'name':'sonari','installed':False,'enabled':True}]},'absent'),
    ({'installed':'invalid'},'unknown'), ({},'unknown'),
])
def test_configuration_listing_failures_never_enable_hooks(listing,state):
    from sonari.codex_setup import inspect_codex, configure_codex
    run, calls = _configuration_runner(listing)
    assert inspect_codex(executable='/fake/codex',run=run)[0] == state
    assert configure_codex(executable='/fake/codex',run=run)[0] is True
    assert all(argv[1:] == ['plugin','list','--json'] for argv in calls)


@pytest.mark.parametrize('features,state', [
    ('hooks stable true\nplugins stable false\n','disabled'),
    ('hooks stable true\n','disabled'),
    ('\nignored\nhooks stable true\nplugins stable true\n','enabled'),
])
def test_features_output_requires_effective_plugins_and_ignores_unrelated_lines(features,state):
    from sonari.codex_setup import inspect_codex
    run, _ = _configuration_runner({'installed':[{'name':'sonari','installed':True,'enabled':True}]},features)
    assert inspect_codex(executable='/fake/codex',run=run)[0] == state


def test_default_discovery_resolves_codex_for_inspection_and_enablement(monkeypatch):
    from sonari import codex_setup
    monkeypatch.setattr(codex_setup,'_default_which',lambda name: '/fake/codex' if name=='codex' else None)
    listing = {'installed':[{'name':'sonari','installed':True,'enabled':True}]}
    run, calls = _configuration_runner(listing, 'hooks stable false\nplugins stable true\n')
    assert codex_setup.inspect_codex(run=run)[0] == 'hooks_disabled'
    assert codex_setup.configure_codex(run=run)[0] is True
    assert calls[-1] == ['/fake/codex','features','enable','hooks']


def test_missing_codex_is_optional_without_any_command(monkeypatch):
    from sonari import codex_setup
    monkeypatch.setattr(codex_setup,'_default_which',lambda name: None)
    def forbidden(*args, **kwargs): raise AssertionError('no executable available')
    assert codex_setup.inspect_codex(run=forbidden)[0] == 'absent'
    assert codex_setup.configure_codex(run=forbidden)[0] is True


def test_failed_feature_enablement_reports_failure():
    from sonari.codex_setup import configure_codex
    run, _ = _configuration_runner({'installed':[{'name':'sonari','installed':True,'enabled':True}]},
                                    'hooks stable false\nplugins stable true\n',enable_rc=1)
    ok, detail = configure_codex(executable='/fake/codex',run=run)
    assert ok is False
    assert 'Could not enable' in detail
