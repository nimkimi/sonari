"""Bounded supported CLI configuration probes; never edit hook or trust files."""
from __future__ import annotations

import json
import subprocess

from sonari.summarizer import _default_which


def _call(executable, args, run):
    result = run([executable, *args], capture_output=True, text=True, timeout=3)
    if result.returncode:
        raise ValueError('Codex configuration command failed')
    return result.stdout


def inspect_codex(*, executable=None, run=None):
    executable = executable or _default_which('codex')
    if not executable:
        return ('absent', 'Codex CLI not installed (optional)')
    run = run or subprocess.run
    try:
        listing = json.loads(_call(executable, ['plugin', 'list', '--json'], run))
        installed = listing['installed']
        if not isinstance(installed, list):
            raise ValueError('invalid plugin listing')
        plugins = [p for p in installed if isinstance(p, dict) and p.get('name') == 'sonari'
                   and p.get('installed') is True]
        if not plugins:
            return ('absent', 'Sonari not configured in Codex CLI (optional)')
        if not any(p.get('enabled') is True for p in plugins):
            return ('disabled', 'Sonari plugin disabled in Codex CLI')
        features = {}
        for line in _call(executable, ['features', 'list'], run).splitlines():
            fields = line.split()
            if len(fields) >= 3 and fields[-1] in ('true', 'false'):
                features[fields[0]] = fields[-1] == 'true'
        if features.get('plugins') is not True:
            return ('disabled', 'Codex plugins feature disabled or unavailable')
        if features.get('hooks') is not True:
            return ('hooks_disabled', 'native hooks disabled; run sonari install')
        return ('enabled', 'Sonari plugin and native hooks enabled; hook trust remains a Codex user control')
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return ('unknown', 'cannot verify Codex plugin configuration')


def configure_codex(*, executable=None, run=None):
    """Enable only hooks, and only for an already-enabled Sonari plugin."""
    executable = executable or _default_which('codex')
    run = run or subprocess.run
    state, detail = inspect_codex(executable=executable, run=run)
    if state != 'hooks_disabled':
        return (True, detail)
    try:
        _call(executable, ['features', 'enable', 'hooks'], run)
        return (True, 'Enabled Codex native hooks; restart Codex after setup')
    except (OSError, ValueError, subprocess.SubprocessError):
        return (False, 'Could not enable Codex hooks; run codex features enable hooks')
