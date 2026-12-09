"""The CTF yields while a nightly MLX job (feed / knowledge base) holds the GPU."""
import asyncio
import os
import subprocess

from app.services.scheduler import scheduler


def _yield_reason(monkeypatch, tmp_path):
    # conftest's autouse no_yielding stubs should_yield; this test needs the real one.
    monkeypatch.setattr(scheduler, "should_yield", type(scheduler).should_yield.__get__(scheduler))
    monkeypatch.setattr(type(scheduler), "MLX_LOCK_DIR", str(tmp_path / "mlx_model.lock.d"))
    monkeypatch.setattr(type(scheduler), "GPU_LEASE_PATH", str(tmp_path / "ctf_gpu_lease.json"))
    monkeypatch.setattr(type(scheduler), "MLX_ADDR", None)
    monkeypatch.setattr(scheduler, "_jarvis_recently_active", lambda: False)
    monkeypatch.setattr(scheduler, "_in_quiet_hours", lambda: False)

    async def no_models():
        return []
    monkeypatch.setattr(scheduler, "get_running_models", no_models)
    return lambda: asyncio.run(scheduler.should_yield())


def test_no_lock_no_yield(monkeypatch, tmp_path):
    assert _yield_reason(monkeypatch, tmp_path)() is None


def test_a_live_holder_makes_the_ctf_yield(monkeypatch, tmp_path):
    reason = _yield_reason(monkeypatch, tmp_path)
    lock = tmp_path / "mlx_model.lock.d"
    lock.mkdir()
    (lock / "pid").write_text(str(os.getpid()))
    assert "GPU" in reason()


def test_a_lock_left_by_a_dead_job_is_ignored(monkeypatch, tmp_path):
    reason = _yield_reason(monkeypatch, tmp_path)
    lock = tmp_path / "mlx_model.lock.d"
    lock.mkdir()
    dead = subprocess.Popen(["true"]); dead.wait()
    (lock / "pid").write_text(str(dead.pid))
    assert reason() is None
