from unittest import mock

from sonari.cli import install as install_cmd


def test_install_speaks_the_same_verdict_doctor_uses():
    rows = [("say", True, "ok"), ("daemon socket", False, "down")]
    with mock.patch("sonari.cli.doctor.doctor", return_value=rows), \
         mock.patch("sonari.cli.voiceout.speak") as spoken, \
         mock.patch("sys.stdout.isatty", return_value=True), \
         mock.patch("sonari.cli._platform"), \
         mock.patch("sonari.cli.install._install_body", create=True):
        install_cmd.install()
    assert "unhealthy" in spoken.call_args[0][0]
    assert "daemon socket" in spoken.call_args[0][0]


def test_install_is_silent_when_not_interactive():
    with mock.patch("sonari.cli.doctor.doctor", return_value=[("say", True, "ok")]), \
         mock.patch("sonari.cli.voiceout.speak") as spoken, \
         mock.patch("sys.stdout.isatty", return_value=False), \
         mock.patch("sonari.cli._platform"), \
         mock.patch("sonari.cli.install._install_body", create=True):
        install_cmd.install()
    spoken.assert_not_called()


def test_readiness_poll_is_bounded_and_waits_for_capabilities():
    now = [0.0]
    probes = []
    def ready(agent, timeout):
        probes.append((agent, timeout))
        return now[0] >= 0.4
    with mock.patch('sonari.client.supports_hooks', side_effect=ready):
        assert install_cmd.wait_for_daemon(clock=lambda: now[0],
                                          sleep=lambda n: now.__setitem__(0, now[0]+n))
    assert len(probes) > 1 and 0.4 <= now[0] <= 10
    now[0] = 0
    with mock.patch('sonari.client.supports_hooks', return_value=False):
        assert not install_cmd.wait_for_daemon(clock=lambda: now[0],
                                               sleep=lambda n: now.__setitem__(0, now[0]+n))
    assert now[0] <= 10


def test_install_waits_before_single_health_verdict_and_timeout_fails(capsys):
    order = []
    with mock.patch('sonari.cli.install._install_body', return_value=0), \
         mock.patch('sonari.cli.install.wait_for_daemon', create=True,
                    side_effect=lambda: order.append('wait') or False), \
         mock.patch('sonari.cli.doctor.doctor', side_effect=lambda: order.append('doctor') or [('say',True,'ok')]), \
         mock.patch('sonari.cli.doctor.should_speak', return_value=False):
        assert install_cmd.install() == 1
    assert order == ['wait', 'doctor']
    assert 'startup' in capsys.readouterr().out


def test_readiness_rejects_success_after_its_deadline():
    now = [0.0]
    def late_reply(*args, **kwargs):
        now[0] = 10.1
        return True
    with mock.patch('sonari.client.supports_hooks', side_effect=late_reply):
        assert not install_cmd.wait_for_daemon(clock=lambda: now[0])


def test_readiness_bounds_real_capability_exchange_with_dribbling_reply(monkeypatch):
    from tests.test_client_send import _timed_wire
    now, wire = _timed_wire(monkeypatch, receive=0.49, chunk_size=1)
    assert not install_cmd.wait_for_daemon(clock=lambda: now[0],
                                         sleep=lambda n: now.__setitem__(0,now[0]+n))
    assert now[0] <= 10 and wire.closed
