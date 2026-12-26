import threading
import time
from concurrent.futures import ThreadPoolExecutor

from test_gork_notifications import fixture, event


def test_slow_controller_cannot_block_business_lifecycle_or_ui_snapshots(fixture, monkeypatch):
    obj, remote, clock = fixture
    entered, release = threading.Event(), threading.Event()
    original = remote.capabilities
    def slow_capabilities():
        entered.set()
        assert release.wait(3)
        return original()
    obj.enqueue(event(clock))
    monkeypatch.setattr(remote, 'capabilities', slow_capabilities)
    worker = threading.Thread(target=obj.step)
    worker.start()
    assert entered.wait(1)
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        def business_and_status():
            obj.begin('real-request')
            obj.end('real-request', cancelled=True)
            obj.platform_status()
            obj.speech_snapshot()
        pool.submit(business_and_status).result(timeout=0.15)
    finally:
        release.set()
        worker.join(3)
        pool.shutdown()
    obj.step()
    assert remote.sent == []
    assert obj.db().execute('SELECT status FROM events').fetchone()[0] == 'cancelled'


def test_cancellation_during_send_never_heartbeats_or_mirrors_late_receipt(fixture, monkeypatch):
    obj, remote, clock = fixture
    obj.begin('real-request')
    obj.settings.sound = True
    obj.settings.speech_target = 'watch'
    obj.enqueue(event(clock))
    send = remote.send
    def late_receipt(payload):
        obj.end('real-request', cancelled=True)
        return send(payload)
    monkeypatch.setattr(remote, 'send', late_receipt)
    obj.step()
    assert remote.cancelled and not remote.heartbeats
    assert obj.db().execute('SELECT status FROM events').fetchone()[0] == 'cancelled'
    assert obj.speech_snapshot()['cursor'] == 0


def test_transient_timeout_is_checking_then_error_and_success_recovers(fixture, monkeypatch):
    import httpx
    import gork_notifications as bridge
    obj, remote, clock = fixture
    def timeout(): raise httpx.ReadTimeout('private endpoint')
    monkeypatch.setattr(bridge, 'read_console_health', timeout)
    obj.step()
    assert obj.platform['state'] == 'checking' and obj.client is None
    clock[0] += 10
    obj.step()
    assert obj.platform['state'] == 'error'
    monkeypatch.setattr(bridge, 'read_console_health', lambda: {
        'app':'stopwatch-voice-companion','instance':'test','robot':{'connected':False}})
    clock[0] += 10
    obj.step()
    assert obj.platform['state'] == 'connected' and obj.probe_failures == 0
