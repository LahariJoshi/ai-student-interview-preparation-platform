"""
Comprehensive tests for Step 3.1 `sandbox_runner.py` primitives.

Covers:
- Hardened Docker CLI flags & zero host secret leakage
- Host directory mount boundary validation
- Docker daemon, local image, and manifest (`image-digests.json`) verification
- Production/staging fail-closed enforcement & dev-only HostSubprocessRunner guard
- Concurrent stdout/stderr streaming, combined byte cap, and single-shot abort
- Non-blocking stdin delivery & early-exit broken-pipe tolerance
- Idempotent `docker rm -f` cleanup across timeout, overflow, failure, and unexpected exceptions
- `State.OOMKilled` inspection on exit code 137
- Distinction between Docker infrastructure errors (503) and student exit codes (126/127)
- POSIX `start_new_session=True` process-group handling
- Optional live-Docker container checks (`@pytest.mark.live_docker`) using harmless smoke commands
"""

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List
from unittest.mock import patch

import pytest

from app.core.config import Settings
from app.modules.coding.services.execution_policy import ExecutionPolicyError
from app.modules.coding.services.sandbox_runner import (
    CodeExecutionRequest,
    ContainerCleanupCoordinator,
    DockerSandboxRunner,
    HostSubprocessRunner,
    SandboxUnavailableError,
    _build_docker_cli_env,
    _inspect_container_oom_killed,
    _is_docker_infrastructure_failure,
    force_remove_docker_container,
    get_code_runner,
    run_streaming_subprocess,
    terminate_process_tree_sync,
    validate_sandbox_mount_dir,
    verify_docker_daemon_and_image,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = BACKEND_DIR / "sandbox" / "image-digests.json"


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_docker_security_flags_and_no_secret_leakage(tmp_path: Path, monkeypatch):
    """Verify exact hardened Docker flags on execute & compile stages and zero host secret leakage."""
    monkeypatch.setenv("SECRET_KEY", "TOP_SECRET_JWT_KEY_DO_NOT_LEAK")
    monkeypatch.setenv("POSTGRES_PASSWORD", "SUPER_SECRET_DB_PASS")
    monkeypatch.setenv("DEV_RECOVERY_KEY", "SECRET_DEV_KEY")

    work_dir = tmp_path / "exec_ws"
    work_dir.mkdir()
    src_dir = tmp_path / "src_dir"
    src_dir.mkdir()
    build_dir = tmp_path / "build_dir"
    build_dir.mkdir()

    cfg = make_settings(DOCKER_CPU_LIMIT="0.5", DOCKER_DEFAULT_MEMORY_MB=128, DOCKER_DEFAULT_PIDS_LIMIT=32)
    runner = DockerSandboxRunner(app_settings=cfg)

    exec_req = CodeExecutionRequest(
        language="python",
        cmd=["python3", "/workspace/runner.py"],
        work_dir=str(work_dir),
        input_data="10\n20",
        stage="execute",
    )
    exec_cmd = runner.build_docker_command(exec_req, "ir_sbx_test123")
    cmd_joined = " ".join(exec_cmd)

    assert exec_cmd[:3] == ["docker", "run", "--pull=never"]
    assert "--rm" not in exec_cmd  # Omitted intentionally so exit 137 inspect never races --rm
    assert "--network" in exec_cmd and exec_cmd[exec_cmd.index("--network") + 1] == "none"
    assert "--read-only" in exec_cmd
    assert "--cap-drop=ALL" in exec_cmd
    assert "no-new-privileges:true" in exec_cmd
    assert "--user" in exec_cmd and exec_cmd[exec_cmd.index("--user") + 1] == "10001:10001"
    assert "--memory" in exec_cmd and exec_cmd[exec_cmd.index("--memory") + 1] == "128m"
    assert "--memory-swap" in exec_cmd and exec_cmd[exec_cmd.index("--memory-swap") + 1] == "128m"
    assert "--cpus" in exec_cmd and exec_cmd[exec_cmd.index("--cpus") + 1] == "0.5"
    assert "--pids-limit" in exec_cmd and exec_cmd[exec_cmd.index("--pids-limit") + 1] == "32"
    assert "--ulimit" in exec_cmd
    assert "/tmp:rw,noexec,nosuid,nodev,size=16m" in cmd_joined
    assert f"{work_dir.resolve()}:/workspace:ro" in exec_cmd
    assert "docker.sock" not in cmd_joined

    # Secrets must never appear in docker run args or container env flags
    for secret in ("TOP_SECRET_JWT_KEY_DO_NOT_LEAK", "SUPER_SECRET_DB_PASS", "SECRET_DEV_KEY"):
        assert secret not in cmd_joined
        assert secret not in _build_docker_cli_env().values()

    # Compile stage uses /src:ro and /build:rw with 32m tmpfs
    compile_req = CodeExecutionRequest(
        language="java",
        cmd=["javac", "-d", "/build", "/src/Solution.java"],
        work_dir=str(work_dir),
        stage="compile",
        readonly_src_dir=str(src_dir),
        writable_build_dir=str(build_dir),
    )
    compile_cmd = runner.build_docker_command(compile_req, "ir_sbx_compile123")
    assert f"{src_dir.resolve()}:/src:ro" in compile_cmd
    assert f"{build_dir.resolve()}:/build:rw" in compile_cmd
    assert "/tmp:rw,noexec,nosuid,nodev,size=32m" in " ".join(compile_cmd)


def test_host_directory_mount_validation(tmp_path: Path):
    """Reject system temp root, non-existent paths, files, and arbitrary project directories."""
    sys_temp = Path(tempfile.gettempdir()).resolve()
    with pytest.raises(SandboxUnavailableError):
        validate_sandbox_mount_dir(str(sys_temp))

    with pytest.raises(SandboxUnavailableError):
        validate_sandbox_mount_dir(str(BACKEND_DIR / "app"))

    file_in_temp = tmp_path / "not_a_dir.txt"
    file_in_temp.write_text("hi", encoding="utf-8")
    with pytest.raises(SandboxUnavailableError):
        validate_sandbox_mount_dir(str(file_in_temp))

    with pytest.raises(SandboxUnavailableError):
        validate_sandbox_mount_dir(str(tmp_path / "does_not_exist"))

    valid_dir = tmp_path / "safe_workspace"
    valid_dir.mkdir()
    assert validate_sandbox_mount_dir(str(valid_dir)) == valid_dir.resolve()


def test_host_runner_strict_development_only_guard(tmp_path: Path):
    """HostSubprocessRunner must refuse direct execution outside development environments."""
    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    req = CodeExecutionRequest(
        language="python",
        cmd=[sys.executable, "-c", "print(1)"],
        work_dir=str(work_dir),
    )

    for env_name in ("production", "staging"):
        runner = HostSubprocessRunner(app_settings=make_settings(ENVIRONMENT=env_name))
        with pytest.raises(ExecutionPolicyError) as exc_info:
            runner.run_sync(req)
        assert exc_info.value.status_code == 503


def test_image_manifest_matching_and_mismatch(tmp_path: Path):
    """Verify local image inspection matches committed image-digests.json and rejects mismatches."""
    real_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    py_entry = real_manifest["images"]["python"]
    cfg = make_settings(ENVIRONMENT="production")

    def fake_run_matching(cmd, **kwargs):
        if cmd[:2] in (["docker", "info"], ["docker", "version"]):
            return subprocess.CompletedProcess(cmd, 0, stdout=b"29.8.0\n", stderr=b"")
        if cmd[:3] == ["docker", "image", "inspect"]:
            payload = f"{py_entry['image_id']}|{json.dumps(py_entry['repo_digests'])}|{py_entry['default_user']}"
            return subprocess.CompletedProcess(cmd, 0, stdout=payload.encode(), stderr=b"")
        raise AssertionError(f"Unexpected docker call (must never auto-pull): {cmd}")

    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", side_effect=fake_run_matching):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=cfg, manifest_path=MANIFEST_PATH)
        assert ok is True and msg == "ok"

    # Digest mismatch fails closed
    def fake_run_mismatch(cmd, **kwargs):
        if cmd[:2] in (["docker", "info"], ["docker", "version"]):
            return subprocess.CompletedProcess(cmd, 0, stdout=b"29.8.0\n", stderr=b"")
        if cmd[:3] == ["docker", "image", "inspect"]:
            payload = f"sha256:{'0' * 64}|[]|10001:10001"
            return subprocess.CompletedProcess(cmd, 0, stdout=payload.encode(), stderr=b"")
        return subprocess.CompletedProcess(cmd, 1, stdout=b"", stderr=b"")

    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", side_effect=fake_run_mismatch):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=cfg, manifest_path=MANIFEST_PATH)
        assert ok is False
        assert "digest mismatch" in msg.lower()

    # Missing local image fails without pulling
    def fake_run_missing_image(cmd, **kwargs):
        assert "pull" not in cmd
        if cmd[:2] in (["docker", "info"], ["docker", "version"]):
            return subprocess.CompletedProcess(cmd, 0, stdout=b"29.8.0\n", stderr=b"")
        return subprocess.CompletedProcess(cmd, 1, stdout=b"", stderr=b"Error: No such image")

    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", side_effect=fake_run_missing_image):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=cfg, manifest_path=MANIFEST_PATH)
        assert ok is False
        assert "missing" in msg.lower()


def test_concurrent_streaming_combined_limit_and_single_abort(tmp_path: Path):
    """Concurrent stdout+stderr streams enforce combined cap before retaining bytes and abort once."""
    abort_calls: List[int] = []

    script = (
        "import sys, threading\n"
        "def w(stream, ch):\n"
        "    for _ in range(40):\n"
        "        stream.write(ch * 500); stream.flush()\n"
        "t1 = threading.Thread(target=w, args=(sys.stdout, 'A'))\n"
        "t2 = threading.Thread(target=w, args=(sys.stderr, 'B'))\n"
        "t1.start(); t2.start(); t1.join(); t2.join()\n"
    )
    rc, out, err, timed_out, ole, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", script],
        cwd=str(tmp_path),
        timeout_sec=5.0,
        max_output_bytes=4096,
        on_abort=lambda: abort_calls.append(1),
    )

    assert ole is True
    assert timed_out is False
    assert rc == -1
    assert "Output Limit Exceeded" in err
    assert len(out.encode("utf-8")) <= 4096
    assert len(abort_calls) == 1


def test_stdin_delivery_and_early_exit_broken_pipe(tmp_path: Path):
    """Large stdin does not block reader threads and early child exit handles broken pipe safely."""
    # 1. Echo stdin cleanly
    rc, out, err, timed_out, ole, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", "import sys; print(sys.stdin.read().strip().upper())"],
        input_str="hello sandbox",
        cwd=str(tmp_path),
        timeout_sec=3.0,
    )
    assert rc == 0 and out.strip() == "HELLO SANDBOX" and not timed_out and not ole

    # 2. Child exits immediately without reading large stdin -> no hang or crash
    large_input = "X" * 150_000
    rc2, _, _, timed_out2, _, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", "import sys; print('done'); sys.exit(0)"],
        input_str=large_input,
        cwd=str(tmp_path),
        timeout_sec=3.0,
    )
    assert rc2 == 0 and timed_out2 is False


def test_timeout_triggers_single_container_cleanup(tmp_path: Path):
    """Timed-out Docker execution invokes `docker rm -f <cid>` and kills CLI process."""
    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    runner = DockerSandboxRunner(app_settings=make_settings(DOCKER_CONTAINER_BOOT_OVERHEAD_SEC=0.5))

    rm_calls: List[str] = []

    def fake_force_rm(cid: str, timeout_sec: float = 5.0):
        rm_calls.append(cid)
        return True

    # Simulate a hanging docker CLI subprocess via a quick python sleep
    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", side_effect=fake_force_rm),
        patch.object(DockerSandboxRunner, "build_docker_command", return_value=[sys.executable, "-c", "import time; time.sleep(5)"]),
    ):
        res = runner.run_sync(
            CodeExecutionRequest(
                language="python",
                cmd=["python3", "-c", "pass"],
                work_dir=str(work_dir),
                timeout_sec=0.1,
            )
        )

    assert res.timed_out is True
    assert len(rm_calls) == 1
    assert rm_calls[0].startswith("ir_sbx_")


def test_cleanup_after_unexpected_exception_and_already_removed(tmp_path: Path):
    """Container cleanup runs idempotently on unexpected errors and tolerates `--rm` missing errors."""
    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    runner = DockerSandboxRunner(app_settings=make_settings())

    rm_calls: List[str] = []

    def fake_rm(cid: str, timeout_sec: float = 5.0):
        rm_calls.append(cid)
        return True

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", side_effect=fake_rm),
        patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", side_effect=RuntimeError("Unexpected pipe error")),
    ):
        with pytest.raises(RuntimeError, match="Unexpected pipe error"):
            runner.run_sync(
                CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir))
            )

    assert len(rm_calls) == 1

    # Verify idempotent coordinator & graceful handling of "No such container"
    no_such_proc = subprocess.CompletedProcess(
        ["docker", "rm", "-f", "missing_cid"],
        returncode=1,
        stdout=b"",
        stderr=b"Error response from daemon: No such container: missing_cid",
    )
    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", return_value=no_such_proc) as mock_run:
        coord = ContainerCleanupCoordinator("missing_cid")
        coord.cleanup_once()
        coord.cleanup_once()  # Second call is a no-op
        assert mock_run.call_count == 1


def test_oom_detection_requires_docker_inspect_verification(tmp_path: Path):
    """Exit code 137 must verify `State.OOMKilled` via `docker inspect` rather than assuming OOM."""
    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    runner = DockerSandboxRunner(app_settings=make_settings())

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container"),
        patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", return_value=(137, "", "Killed", False, False, 50.0)),
    ):
        with patch("app.modules.coding.services.sandbox_runner._inspect_container_oom_killed", return_value=True):
            res_oom = runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
            assert res_oom.returncode == 137 and res_oom.oom_killed is True

        with patch("app.modules.coding.services.sandbox_runner._inspect_container_oom_killed", return_value=False):
            res_sigkill = runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
            assert res_sigkill.returncode == 137 and res_sigkill.oom_killed is False


def test_infrastructure_errors_vs_student_errors_and_cli_failure(tmp_path: Path):
    """Distinguish Docker 125 / daemon 126-127 infra errors from student 126-127 / 1 failures."""
    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    runner = DockerSandboxRunner(app_settings=make_settings())

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container"),
    ):
        # 1. Exit 125 -> always Docker infra 503
        with patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", return_value=(125, "", "docker: invalid flag", False, False, 10.0)):
            with pytest.raises(SandboxUnavailableError) as exc_125:
                runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
            assert exc_125.value.status_code == 503

        # 2. Exit 127 WITHOUT Docker error markers -> student failure (NOT 503)
        with patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", return_value=(127, "", "sh: 1: missing_bin: not found", False, False, 10.0)):
            res_127 = runner.run_sync(CodeExecutionRequest(language="python", cmd=["sh"], work_dir=str(work_dir)))
            assert res_127.returncode == 127

        # 3. Exit 126 WITH Docker daemon error marker -> Docker infra 503
        with patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", return_value=(126, "", "docker: Error response from daemon: oci runtime create failed", False, False, 10.0)):
            with pytest.raises(SandboxUnavailableError) as exc_126:
                runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
            assert exc_126.value.status_code == 503

        # 4. Popen FileNotFoundError -> Docker infra 503
        with patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", side_effect=FileNotFoundError("docker not found")):
            with pytest.raises(SandboxUnavailableError) as exc_fnf:
                runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
            assert exc_fnf.value.status_code == 503


def test_get_code_runner_policy_integration():
    """Verify unsupported language rejection and production fail-closed engine selection."""
    prod_cfg = make_settings(ENVIRONMENT="production", CODING_EXECUTION_ENGINE="host", ALLOW_HOST_CODE_EXECUTION_FALLBACK=True)

    # Unsupported language fails 400 before probing Docker
    with patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image") as mock_probe:
        with pytest.raises(ExecutionPolicyError) as exc_rust:
            get_code_runner("rust", app_settings=prod_cfg)
        assert exc_rust.value.status_code == 400
        mock_probe.assert_not_called()

    # Production with Docker down fails closed (503)
    with patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(False, "daemon stopped")):
        with pytest.raises(ExecutionPolicyError) as exc_prod:
            get_code_runner("python", app_settings=prod_cfg)
        assert exc_prod.value.status_code == 503


def test_posix_start_new_session_and_killpg_safety(tmp_path: Path, monkeypatch):
    """Verify POSIX mode uses `start_new_session=True` and only calls `os.killpg` when pgid differs."""
    captured_kwargs: dict = {}

    class DummyPipe:
        def read1(self, _n: int) -> bytes:
            return b""
        def read(self, _n: int) -> bytes:
            return b""
        def close(self) -> None:
            pass

    class DummyProc:
        pid = 42424
        stdout = DummyPipe()
        stderr = DummyPipe()
        stdin = None
        def wait(self, timeout=None):
            return 0
        def kill(self):
            pass

    def fake_popen(cmd, **kwargs):
        captured_kwargs.update(kwargs)
        return DummyProc()

    monkeypatch.setattr(sys, "platform", "linux")
    with patch("app.modules.coding.services.sandbox_runner.subprocess.Popen", side_effect=fake_popen):
        rc, _, _, _, _, _ = run_streaming_subprocess(["echo", "ok"], cwd=str(tmp_path), use_new_session=True)
    assert rc == 0
    assert captured_kwargs.get("start_new_session") is True

    # Safety check: if child pgid == parent pgid, terminate_process_tree_sync must NOT kill parent group
    killpg_calls: List[int] = []
    kill_calls: List[int] = []

    class DummyKillProc:
        pid = 55555
        def kill(self):
            kill_calls.append(self.pid)
        def wait(self, timeout=None):
            return -9

    monkeypatch.setattr(os, "getpgid", lambda pid: 9999, raising=False)
    monkeypatch.setattr(os, "getpgrp", lambda: 9999, raising=False)
    monkeypatch.setattr(os, "killpg", lambda pgid, sig: killpg_calls.append(pgid), raising=False)

    terminate_process_tree_sync(DummyKillProc(), new_session_used=True)
    assert killpg_calls == []
    assert kill_calls == [55555]


# ============================================================================
# STEP 3.1 REMEDIATION REGRESSION TESTS (H1-H2, M1-M3, L1-L4)
# ============================================================================

def test_h1_student_stderr_phrases_not_classified_as_docker_infra(tmp_path: Path):
    """H1: Student programs printing Docker-like error phrases with exit 0/1/127 must not raise 503."""
    ambiguous_phrases = [
        "the system cannot find the file specified",
        "unable to find image",
        "no such image",
        "pull access denied",
        "failed to create task",
        "error during connect",
        "oci runtime create failed",
    ]

    for phrase in ambiguous_phrases:
        assert _is_docker_infrastructure_failure(0, phrase) is False
        assert _is_docker_infrastructure_failure(1, phrase) is False

    # Exit 0 is NEVER a Docker infra error, even with Docker-like stderr text
    assert _is_docker_infrastructure_failure(0, "docker: Error response from daemon: simulated") is False
    # Exit 127 without `docker:` line prefix or runtime create failure is student exit 127
    assert _is_docker_infrastructure_failure(127, "sh: 1: daemon: not found") is False

    # Genuine Docker daemon/CLI errors still classify as True
    assert _is_docker_infrastructure_failure(125, "docker: unknown flag") is True
    assert _is_docker_infrastructure_failure(126, "docker: Error response from daemon: oci runtime create failed") is True
    assert _is_docker_infrastructure_failure(1, "Cannot connect to the Docker daemon at unix:///var/run/docker.sock.") is True

    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    runner = DockerSandboxRunner(app_settings=make_settings())

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")),
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", return_value=True),
    ):
        for exit_code in (0, 1):
            with patch(
                "app.modules.coding.services.sandbox_runner.run_streaming_subprocess",
                return_value=(exit_code, "", "Error: the system cannot find the file specified\nunable to find image", False, False, 5.0),
            ):
                res = runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
                assert res.returncode == exit_code


def test_h2_compile_stage_requires_distinct_non_nested_mounts(tmp_path: Path):
    """H2: Compile stage must reject missing, empty, identical, nested, or out-of-root directories."""
    exec_root = tmp_path / "exec_root"
    exec_root.mkdir()
    ws = exec_root / "ws"
    ws.mkdir()
    src = exec_root / "src"
    src.mkdir()
    build = exec_root / "build"
    build.mkdir()
    nested_inside_src = src / "sub_build"
    nested_inside_src.mkdir()
    nested_inside_build = build / "sub_src"
    nested_inside_build.mkdir()

    runner = DockerSandboxRunner(app_settings=make_settings(), allowed_mount_roots=[exec_root])

    # Missing or empty compile dirs must NOT fall back to work_dir
    for bad_src, bad_build in [(None, str(build)), (str(src), None), ("", str(build)), (str(src), "   ")]:
        req = CodeExecutionRequest(
            language="cpp",
            cmd=["g++", "/src/main.cpp", "-o", "/build/a.out"],
            work_dir=str(ws),
            stage="compile",
            readonly_src_dir=bad_src,
            writable_build_dir=bad_build,
        )
        with pytest.raises(ValueError, match="explicit non-empty"):
            runner.build_docker_command(req, "cid_bad_missing")

    # Identical src and build dirs
    with pytest.raises(ValueError, match="distinct"):
        runner.build_docker_command(
            CodeExecutionRequest(
                language="cpp",
                cmd=["g++", "/src/main.cpp"],
                work_dir=str(ws),
                stage="compile",
                readonly_src_dir=str(src),
                writable_build_dir=str(src),
            ),
            "cid_bad_same",
        )

    # Nested in either direction
    for n_src, n_build in [(src, nested_inside_src), (nested_inside_build, build)]:
        with pytest.raises(ValueError, match="nested"):
            runner.build_docker_command(
                CodeExecutionRequest(
                    language="java",
                    cmd=["javac", "/src/Main.java"],
                    work_dir=str(ws),
                    stage="compile",
                    readonly_src_dir=str(n_src),
                    writable_build_dir=str(n_build),
                ),
                "cid_bad_nested",
            )

    # Out-of-root rejected by allowed_mount_roots
    outside_src = tmp_path / "outside_src"
    outside_src.mkdir()
    with pytest.raises(SandboxUnavailableError):
        runner.build_docker_command(
            CodeExecutionRequest(
                language="cpp",
                cmd=["g++", "/src/main.cpp"],
                work_dir=str(ws),
                stage="compile",
                readonly_src_dir=str(outside_src),
                writable_build_dir=str(build),
            ),
            "cid_bad_root",
        )

    # Valid distinct non-nested dirs inside exec_root succeed
    cmd = runner.build_docker_command(
        CodeExecutionRequest(
            language="cpp",
            cmd=["g++", "/src/main.cpp", "-o", "/build/a.out"],
            work_dir=str(ws),
            stage="compile",
            readonly_src_dir=str(src),
            writable_build_dir=str(build),
        ),
        "cid_good",
    )
    assert f"{src.resolve()}:/src:ro" in cmd
    assert f"{build.resolve()}:/build:rw" in cmd


def test_m1_reliable_cleanup_retry_and_concurrency(caplog):
    """M1: Failed/timed-out cleanup logs warning, stays retryable, succeeds on absent, coalesces concurrency."""
    caplog.set_level(logging.WARNING)

    # 1. Transient failure -> warning logged, returns False; retry succeeds -> subsequent calls no-op
    responses = [
        subprocess.CompletedProcess(["docker", "rm", "-f", "cid_1"], 1, stdout=b"", stderr=b"daemon busy"),
        subprocess.CompletedProcess(["docker", "rm", "-f", "cid_1"], 0, stdout=b"cid_1\n", stderr=b""),
    ]
    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", side_effect=responses) as mock_run:
        coord = ContainerCleanupCoordinator("cid_1")
        assert coord.cleanup_once() is False
        assert "failed with rc=1" in caplog.text
        assert coord.cleanup_once() is True  # Retried because first attempt failed
        assert coord.cleanup_once() is True  # Cached now that removal succeeded
        assert mock_run.call_count == 2

    # 2. Timeout -> returns False + logs warning, retry with "No such container" -> returns True
    caplog.clear()
    timeout_then_absent = [
        subprocess.TimeoutExpired(cmd=["docker", "rm", "-f", "cid_2"], timeout=5.0),
        subprocess.CompletedProcess(
            ["docker", "rm", "-f", "cid_2"],
            1,
            stdout=b"",
            stderr=b"Error response from daemon: No such container: cid_2",
        ),
    ]
    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", side_effect=timeout_then_absent) as mock_run:
        coord2 = ContainerCleanupCoordinator("cid_2")
        assert coord2.cleanup_once() is False
        assert "timed out" in caplog.text
        assert coord2.cleanup_once() is True
        assert coord2.cleanup_once() is True
        assert mock_run.call_count == 2

    # 3. Unexpected exception -> returns False + logs warning
    caplog.clear()
    with patch("app.modules.coding.services.sandbox_runner.subprocess.run", side_effect=OSError("docker binary error")):
        assert force_remove_docker_container("cid_err") is False
        assert "unexpected error" in caplog.text

    # 4. Concurrent callers coalesce without duplicate simultaneous `docker rm -f` calls
    entered = threading.Event()
    release = threading.Event()
    call_count = 0

    def slow_rm(cid: str, timeout_sec: float = 5.0) -> bool:
        nonlocal call_count
        call_count += 1
        entered.set()
        release.wait(timeout=2.0)
        return True

    with patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", side_effect=slow_rm):
        coord_conc = ContainerCleanupCoordinator("cid_conc")
        results: List[bool] = []
        t1 = threading.Thread(target=lambda: results.append(coord_conc.cleanup_once()))
        t2 = threading.Thread(target=lambda: results.append(coord_conc.cleanup_once()))
        t1.start()
        assert entered.wait(timeout=1.0)
        t2.start()
        time.sleep(0.05)
        assert call_count == 1
        release.set()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        assert results == [True, True]
        assert call_count == 1


def test_m2_strict_manifest_enforcement_and_validation(tmp_path: Path):
    """M2: Prod/staging enforce manifest even when False; validate corrupt/non-dict/RepoDigests/root."""
    real_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    py_entry = real_manifest["images"]["python"]

    def fake_inspect(digest_val: str = "", user_val: str = "10001:10001", image_id: str = py_entry["image_id"]):
        def _side_effect(cmd, **kwargs):
            if cmd[:2] in (["docker", "info"], ["docker", "version"]):
                return subprocess.CompletedProcess(cmd, 0, stdout=b"29.8.0\n", stderr=b"")
            if cmd[:3] == ["docker", "image", "inspect"]:
                payload = f"{image_id}|{digest_val}|{user_val}"
                return subprocess.CompletedProcess(cmd, 0, stdout=payload.encode(), stderr=b"")
            raise AssertionError(f"Unexpected cmd: {cmd}")
        return _side_effect

    # Production & staging ignore verify_manifest_digest=False
    for env_name in ("production", "staging"):
        cfg = make_settings(ENVIRONMENT=env_name)
        with patch(
            "app.modules.coding.services.sandbox_runner.subprocess.run",
            side_effect=fake_inspect(digest_val=json.dumps(py_entry["repo_digests"]), image_id="sha256:bad"),
        ):
            ok, msg = verify_docker_daemon_and_image(
                "python", app_settings=cfg, verify_manifest_digest=False, manifest_path=MANIFEST_PATH
            )
            assert ok is False and "digest mismatch" in msg.lower()

        # Fail closed cleanly via get_code_runner (503) when manifest missing in prod/staging
        with patch(
            "app.modules.coding.services.sandbox_runner.subprocess.run",
            side_effect=fake_inspect(digest_val=json.dumps(py_entry["repo_digests"])),
        ):
            with pytest.raises(ExecutionPolicyError) as exc_info:
                get_code_runner(
                    "python",
                    app_settings=cfg,
                    verify_manifest_digest=False,
                    manifest_path=tmp_path / "missing.json",
                )
            assert exc_info.value.status_code == 503

    # Development allows verify_manifest_digest=False override
    dev_cfg = make_settings(ENVIRONMENT="development")
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=fake_inspect(digest_val="[]", image_id="sha256:local_dev"),
    ):
        ok, msg = verify_docker_daemon_and_image(
            "python", app_settings=dev_cfg, verify_manifest_digest=False, manifest_path=tmp_path / "missing.json"
        )
        assert ok is True and msg == "ok"

    prod_cfg = make_settings(ENVIRONMENT="production")

    # Missing & corrupt manifest fail closed
    corrupt_manifest = tmp_path / "corrupt.json"
    corrupt_manifest.write_text("{not json", encoding="utf-8")
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=fake_inspect(digest_val=json.dumps(py_entry["repo_digests"])),
    ):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=corrupt_manifest)
        assert ok is False and "invalid" in msg.lower()

        # Non-dictionary manifest entry fails gracefully (no AttributeError)
        nondict_manifest = tmp_path / "nondict.json"
        nondict_manifest.write_text(json.dumps({"images": {"python": "bad_entry"}}), encoding="utf-8")
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=nondict_manifest)
        assert ok is False and "json object" in msg.lower()

        # Missing image_id rejected
        no_id_manifest = tmp_path / "no_id.json"
        no_id_manifest.write_text(
            json.dumps({"images": {"python": {"tag": py_entry["tag"], "image_id": "", "repo_digests": []}}}),
            encoding="utf-8",
        )
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=no_id_manifest)
        assert ok is False and "image_id" in msg.lower()

    # Required RepoDigests: empty `[]`, malformed JSON, and digest mismatch despite matching image_id MUST fail
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=fake_inspect(digest_val="[]"),
    ):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=MANIFEST_PATH)
        assert ok is False and "empty repodigests" in msg.lower()

    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=fake_inspect(digest_val="{bad_json"),
    ):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=MANIFEST_PATH)
        assert ok is False and "parse local repodigests" in msg.lower()

    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=fake_inspect(digest_val=json.dumps(["interviewready/sandbox-python@sha256:" + "f" * 64])),
    ):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=MANIFEST_PATH)
        assert ok is False and "repodigests" in msg.lower()

    # Documented image-ID-only policy succeeds when manifest repo_digests is intentionally []
    id_only_manifest = tmp_path / "id_only.json"
    id_only_manifest.write_text(
        json.dumps({"images": {"python": {"tag": py_entry["tag"], "image_id": py_entry["image_id"], "repo_digests": []}}}),
        encoding="utf-8",
    )
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=fake_inspect(digest_val="[]"),
    ):
        ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=id_only_manifest)
        assert ok is True and msg == "ok"

    # Root user configs rejected
    for root_user in ("", "0", "0:0", "root", "root:10001", "10001:root"):
        with patch(
            "app.modules.coding.services.sandbox_runner.subprocess.run",
            side_effect=fake_inspect(digest_val=json.dumps(py_entry["repo_digests"]), user_val=root_user),
        ):
            ok, msg = verify_docker_daemon_and_image("python", app_settings=prod_cfg, manifest_path=MANIFEST_PATH)
            assert ok is False and "non-root" in msg.lower()


def test_m3_abort_timeout_synchronization_and_cli_termination(tmp_path: Path):
    """M3: Concurrent OLE + TimeoutExpired waits boundedly for active abort and always kills CLI."""
    abort_started = threading.Event()
    allow_abort_finish = threading.Event()
    abort_finished = threading.Event()
    terminated_pids: List[int] = []

    class OverflowPipe:
        def __init__(self, chunks: List[bytes]) -> None:
            self._chunks = list(chunks)
            self._idx = 0

        def read1(self, _n: int) -> bytes:
            if self._idx < len(self._chunks):
                val = self._chunks[self._idx]
                self._idx += 1
                return val
            return b""

        def read(self, n: int) -> bytes:
            return self.read1(n)

        def close(self) -> None:
            pass

    class ConcurrentRaceProc:
        pid = 77777

        def __init__(self) -> None:
            self.stdout = OverflowPipe([b"X" * 1024])
            self.stderr = OverflowPipe([])
            self.stdin = None
            self.killed = False
            self._first_wait = True

        def wait(self, timeout=None):
            if self._first_wait:
                self._first_wait = False
                # Barrier: guarantee TimeoutExpired fires *while* drain thread is inside on_abort()
                abort_started.wait(timeout=2.0)
                raise subprocess.TimeoutExpired(cmd=["docker", "run"], timeout=timeout or 0.1)
            return -9

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

    proc_instance = ConcurrentRaceProc()

    def fake_terminate(proc, new_session_used=True):
        terminated_pids.append(proc.pid)
        proc.kill()

    def synchronized_slow_abort():
        abort_started.set()
        allow_abort_finish.wait(timeout=2.0)
        abort_finished.set()

    result_box: List[Any] = []

    def run_target():
        with (
            patch("app.modules.coding.services.sandbox_runner.subprocess.Popen", return_value=proc_instance),
            patch("app.modules.coding.services.sandbox_runner.terminate_process_tree_sync", side_effect=fake_terminate),
        ):
            result_box.append(
                run_streaming_subprocess(
                    cmd=["docker", "run", "mock"],
                    cwd=str(tmp_path),
                    timeout_sec=0.1,
                    max_output_bytes=512,
                    on_abort=synchronized_slow_abort,
                    abort_wait_timeout_sec=2.0,
                )
            )

    runner_thread = threading.Thread(target=run_target)
    runner_thread.start()
    assert abort_started.wait(timeout=1.5)
    # Give TimeoutExpired handler time to block on abort_completed; must NOT return yet
    time.sleep(0.12)
    assert runner_thread.is_alive() is True
    assert abort_finished.is_set() is False
    # CLI process must already be terminated even before slow on_abort finishes
    assert 77777 in terminated_pids

    allow_abort_finish.set()
    runner_thread.join(timeout=2.0)
    assert not runner_thread.is_alive()
    assert abort_finished.is_set()
    rc, _, err, timed_out, ole, _ = result_box[0]
    assert ole is True
    assert timed_out is False
    assert rc == -1
    assert "Combined stdout and stderr" in err

    # Bounded wait when on_abort stalls past abort_wait_timeout_sec and then raises: CLI still killed
    unblock_hung = threading.Event()
    terminated_hung_pids: List[int] = []
    hung_proc = ConcurrentRaceProc()
    hung_proc.pid = 88888

    def fake_terminate_hung(proc, new_session_used=True):
        terminated_hung_pids.append(proc.pid)
        proc.kill()

    def hanging_failing_abort():
        abort_started.set()
        unblock_hung.wait(timeout=2.0)
        raise RuntimeError("cleanup exploded")

    abort_started.clear()
    start = time.perf_counter()
    with (
        patch("app.modules.coding.services.sandbox_runner.subprocess.Popen", return_value=hung_proc),
        patch("app.modules.coding.services.sandbox_runner.terminate_process_tree_sync", side_effect=fake_terminate_hung),
    ):
        _, _, _, _, ole2, _ = run_streaming_subprocess(
            cmd=["docker", "run", "mock"],
            cwd=str(tmp_path),
            timeout_sec=0.1,
            max_output_bytes=512,
            on_abort=hanging_failing_abort,
            abort_wait_timeout_sec=0.2,
        )
    elapsed = time.perf_counter() - start
    unblock_hung.set()
    assert ole2 is True
    assert 0.2 <= elapsed < 1.5
    assert 88888 in terminated_hung_pids


def test_l1_small_output_limit_formatting_and_strict_retention(tmp_path: Path):
    """L1: Small byte caps never report `0KB` and specify combined stdout/stderr."""
    script = "import sys; sys.stdout.write('A' * 300); sys.stdout.flush(); sys.stderr.write('B' * 500); sys.stderr.flush()"
    rc, out, err, timed_out, ole, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", script],
        cwd=str(tmp_path),
        timeout_sec=3.0,
        max_output_bytes=512,
    )
    assert ole is True
    assert timed_out is False
    assert rc == -1
    assert "0KB" not in err
    assert "512 bytes" in err
    assert "Combined stdout and stderr" in err
    assert len(out.encode("utf-8")) <= 512


def test_l2_custom_allowed_roots_and_symlink_rejection(tmp_path: Path):
    """L2: Custom allowed_roots containment works and symlink/junction targets are always rejected."""
    exec_root = tmp_path / "exec_parent"
    exec_root.mkdir()
    allowed_child = exec_root / "run_1"
    allowed_child.mkdir()
    sibling_in_temp = tmp_path / "other_temp_dir"
    sibling_in_temp.mkdir()

    assert validate_sandbox_mount_dir(str(allowed_child), allowed_roots=[exec_root]) == allowed_child.resolve()
    with pytest.raises(SandboxUnavailableError):
        validate_sandbox_mount_dir(str(sibling_in_temp), allowed_roots=[exec_root])

    # Verify symlink guard regardless of OS symlink creation privileges
    with patch.object(Path, "is_symlink", return_value=True):
        with pytest.raises(SandboxUnavailableError, match="symlink"):
            validate_sandbox_mount_dir(str(allowed_child), allowed_roots=[exec_root])


def test_l2_os_symlink_mount_target_and_escape(tmp_path: Path):
    """L2: Real OS symlinks (both internal and escaping root) are rejected when OS supports symlinks."""
    exec_root = tmp_path / "exec_parent"
    exec_root.mkdir()
    allowed_child = exec_root / "run_1"
    allowed_child.mkdir()

    symlink_escape = exec_root / "link_outside"
    symlink_internal = exec_root / "link_inside"
    try:
        os.symlink(str(BACKEND_DIR), str(symlink_escape), target_is_directory=True)
        os.symlink(str(allowed_child), str(symlink_internal), target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"OS does not allow unprivileged directory symlinks: {exc}")

    with pytest.raises(SandboxUnavailableError, match="symlink"):
        validate_sandbox_mount_dir(str(symlink_escape), allowed_roots=[exec_root])
    with pytest.raises(SandboxUnavailableError, match="symlink"):
        validate_sandbox_mount_dir(str(symlink_internal), allowed_roots=[exec_root])


def test_l2b_windows_ntfs_junction_mount_target_and_escape(tmp_path: Path):
    """L2b: Unprivileged Windows NTFS junctions (escaping and internal) are rejected and cleaned up."""
    if sys.platform != "win32":
        pytest.skip("Windows NTFS junction test applies only on win32.")

    import _winapi

    exec_root = tmp_path / "exec_parent"
    exec_root.mkdir()
    allowed_child = exec_root / "run_1"
    allowed_child.mkdir()

    junction_escape = exec_root / "junction_outside"
    junction_internal = exec_root / "junction_inside"
    try:
        _winapi.CreateJunction(str(BACKEND_DIR), str(junction_escape))
        _winapi.CreateJunction(str(allowed_child), str(junction_internal))
        assert junction_escape.is_junction() and junction_internal.is_junction()

        with pytest.raises(SandboxUnavailableError, match="junction"):
            validate_sandbox_mount_dir(str(junction_escape), allowed_roots=[exec_root])
        with pytest.raises(SandboxUnavailableError, match="junction"):
            validate_sandbox_mount_dir(str(junction_internal), allowed_roots=[exec_root])
    finally:
        for jpath in (junction_escape, junction_internal):
            if jpath.exists() or jpath.is_junction():
                jpath.rmdir()


def test_l3_empty_command_validation_for_both_runners(tmp_path: Path):
    """L3: Request construction and both Host/Docker runners enforce non-empty commands."""
    ws = tmp_path / "ws"
    ws.mkdir()

    for bad_cmd in ([], ["   "]):
        with pytest.raises(ValueError):
            CodeExecutionRequest(language="python", cmd=bad_cmd, work_dir=str(ws))

    # Duck-typed empty command bypassed construction -> both runners still raise ValueError
    bad_req = SimpleNamespace(
        language="python",
        cmd=[],
        work_dir=str(ws),
        input_data=None,
        timeout_sec=1.0,
        max_output_bytes=1024,
        stage="execute",
        readonly_src_dir=None,
        writable_build_dir=None,
        host_env=None,
    )
    host_runner = HostSubprocessRunner(app_settings=make_settings(ENVIRONMENT="development"))
    docker_runner = DockerSandboxRunner(app_settings=make_settings())

    with pytest.raises(ValueError, match="non-empty"):
        host_runner.run_sync(bad_req)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-empty"):
        docker_runner.run_sync(bad_req)  # type: ignore[arg-type]


def test_l4_oom_inspection_observability_and_error_cases(caplog):
    """L4: `_inspect_container_oom_killed` handles true, false, malformed, non-zero, and timeouts cleanly."""
    caplog.set_level(logging.WARNING)

    # true -> True
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        return_value=subprocess.CompletedProcess(["docker", "inspect"], 0, stdout=b"true\n", stderr=b""),
    ):
        assert _inspect_container_oom_killed("cid_true") is True

    # false -> False
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        return_value=subprocess.CompletedProcess(["docker", "inspect"], 0, stdout=b"false\n", stderr=b""),
    ):
        assert _inspect_container_oom_killed("cid_false") is False

    # malformed -> False + warning
    caplog.clear()
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        return_value=subprocess.CompletedProcess(["docker", "inspect"], 0, stdout=b"<no value>\n", stderr=b""),
    ):
        assert _inspect_container_oom_killed("cid_malformed") is False
        assert "Unexpected State.OOMKilled" in caplog.text

    # non-zero exit -> False + warning
    caplog.clear()
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        return_value=subprocess.CompletedProcess(["docker", "inspect"], 1, stdout=b"", stderr=b"No such object"),
    ):
        assert _inspect_container_oom_killed("cid_rc1") is False
        assert "rc=1" in caplog.text

    # timeout -> False + warning
    caplog.clear()
    with patch(
        "app.modules.coding.services.sandbox_runner.subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd=["docker", "inspect"], timeout=3.0),
    ):
        assert _inspect_container_oom_killed("cid_timeout") is False
        assert "timed out" in caplog.text


# ============================================================================
# OPTIONAL LIVE-DOCKER SMOKE VERIFICATION (Harmless Commands Only)
# ============================================================================

def _live_docker_ready() -> bool:
    ok, _ = verify_docker_daemon_and_image("python", make_settings(), verify_manifest_digest=True)
    return ok


@pytest.mark.live_docker
def test_live_docker_harmless_execution_and_isolation(tmp_path: Path):
    """When Docker Desktop is running, verify harmless container execution, stdin, network/RO blocks & WSL2 compile."""
    if not _live_docker_ready():
        pytest.skip("Docker daemon or verified sandbox images unavailable.")

    ws = tmp_path / "live_ws"
    ws.mkdir()

    cfg = make_settings(ENVIRONMENT="production")
    runner = DockerSandboxRunner(app_settings=cfg, verify_manifest_digest=True)

    # 1. Harmless stdin roundtrip inside hardened container
    res_ok = runner.run_sync(
        CodeExecutionRequest(
            language="python",
            cmd=["python3", "-c", "import sys; print('ECHO:' + sys.stdin.read().strip())"],
            work_dir=str(ws),
            input_data="ping",
            timeout_sec=3.0,
        )
    )
    assert res_ok.returncode == 0
    assert res_ok.stdout.strip() == "ECHO:ping"
    assert res_ok.engine_used == "docker"

    # 2. Verify read-only rootfs and --network none
    res_ro = runner.run_sync(
        CodeExecutionRequest(
            language="python",
            cmd=["python3", "-c", "open('/workspace/fail.txt', 'w')"],
            work_dir=str(ws),
            timeout_sec=3.0,
        )
    )
    assert res_ro.returncode != 0

    res_net = runner.run_sync(
        CodeExecutionRequest(
            language="python",
            cmd=["python3", "-c", "import socket; socket.create_connection(('1.1.1.1', 80), timeout=1)"],
            work_dir=str(ws),
            timeout_sec=3.0,
        )
    )
    assert res_net.returncode != 0

    # 3. Verify WSL2 two-stage C++ compile (/build:rw) -> execute (/workspace:ro)
    cpp_src = tmp_path / "cpp_src"
    cpp_src.mkdir()
    cpp_build = tmp_path / "cpp_build"
    cpp_build.mkdir()
    (cpp_src / "main.cpp").write_text('#include <iostream>\nint main(){ int x; if(std::cin>>x) std::cout<<x*2; }\n', encoding="utf-8")

    cpp_runner = DockerSandboxRunner(app_settings=cfg, verify_manifest_digest=True)
    comp_res = cpp_runner.run_sync(
        CodeExecutionRequest(
            language="cpp",
            cmd=["g++", "-O2", "-std=c++17", "/src/main.cpp", "-o", "/build/solution.out"],
            work_dir=str(cpp_build),
            stage="compile",
            readonly_src_dir=str(cpp_src),
            writable_build_dir=str(cpp_build),
            timeout_sec=8.0,
        )
    )
    assert comp_res.returncode == 0, f"C++ compile failed: {comp_res.stderr}"

    exec_cpp_res = cpp_runner.run_sync(
        CodeExecutionRequest(
            language="cpp",
            cmd=["/workspace/solution.out"],
            work_dir=str(cpp_build),
            input_data="21",
            stage="execute",
            timeout_sec=3.0,
        )
    )
    assert exec_cpp_res.returncode == 0
    assert exec_cpp_res.stdout.strip() == "42"

    # 4. Verify WSL2 two-stage Java compile (/build:rw) -> execute (/workspace:ro)
    java_src = tmp_path / "java_src"
    java_src.mkdir()
    java_build = tmp_path / "java_build"
    java_build.mkdir()
    (java_src / "Main.java").write_text(
        'import java.util.*; public class Main { public static void main(String[] a){ System.out.println("JAVA_OK"); } }\n',
        encoding="utf-8",
    )

    java_runner = DockerSandboxRunner(app_settings=cfg, verify_manifest_digest=True)
    j_comp = java_runner.run_sync(
        CodeExecutionRequest(
            language="java",
            cmd=["javac", "-J-Djava.io.tmpdir=/tmp", "-d", "/build", "/src/Main.java"],
            work_dir=str(java_build),
            stage="compile",
            readonly_src_dir=str(java_src),
            writable_build_dir=str(java_build),
            timeout_sec=10.0,
        )
    )
    assert j_comp.returncode == 0, f"Java compile failed: {j_comp.stderr}"

    j_exec = java_runner.run_sync(
        CodeExecutionRequest(
            language="java",
            cmd=["java", "-Xmx128m", "-XX:-UsePerfData", "-Djava.io.tmpdir=/tmp", "-cp", "/workspace", "Main"],
            work_dir=str(java_build),
            stage="execute",
            timeout_sec=5.0,
        )
    )
    assert j_exec.returncode == 0
    assert j_exec.stdout.strip() == "JAVA_OK"

    # 5. Verify live Docker execution preserves valid outputs > 10,000 chars up to 64KB cap
    out_ws = tmp_path / "out_20k"
    out_ws.mkdir()
    (out_ws / "main.py").write_text("import sys\nsys.stdout.write('A' * 20000)\n", encoding="utf-8")
    out_runner = DockerSandboxRunner(app_settings=cfg, verify_manifest_digest=True)
    res_20k = out_runner.run_sync(
        CodeExecutionRequest(
            language="python",
            cmd=["python3", "/workspace/main.py"],
            work_dir=str(out_ws),
            timeout_sec=5.0,
        )
    )
    assert res_20k.returncode == 0
    assert res_20k.output_limit_exceeded is False
    assert len(res_20k.stdout) == 20000
    assert res_20k.stdout == "A" * 20000


def test_streaming_output_preserves_full_64kb_without_10k_truncation(tmp_path: Path):
    """Verify valid outputs up to 65,536 bytes are never silently truncated at 10,000 chars."""
    # Below 10k, exact 10k, 20k, and exact 65,536-byte boundary must preserve full output
    for length in (9999, 10000, 20000, 65536):
        rc, out, err, timed_out, ole, _ = run_streaming_subprocess(
            cmd=[sys.executable, "-c", f"import sys; sys.stdout.write('X' * {length})"],
            cwd=str(tmp_path),
            timeout_sec=5.0,
            max_output_bytes=65536,
        )
        assert rc == 0 and timed_out is False and ole is False
        assert err == ""
        assert len(out) == length

    # 65,537 bytes exceeds the 65,536-byte cap -> explicit OLE
    rc_over, _, err_over, timed_over, ole_over, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", "import sys; sys.stdout.write('X' * 65537)"],
        cwd=str(tmp_path),
        timeout_sec=5.0,
        max_output_bytes=65536,
    )
    assert rc_over == -1 and timed_over is False and ole_over is True
    assert "Output Limit Exceeded" in err_over

    # UTF-8 multibyte output (3-byte CJK chars): 12,000 chars = 36,000 bytes (< 65,536)
    rc_u, out_u, _, _, ole_u, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", "import sys; sys.stdout.buffer.write(('界' * 12000).encode('utf-8'))"],
        cwd=str(tmp_path),
        timeout_sec=5.0,
        max_output_bytes=65536,
    )
    assert rc_u == 0 and ole_u is False
    assert out_u == "界" * 12000

    # Combined stdout + stderr under cap preserves both >10k; over cap triggers OLE
    rc_c, out_c, err_c, _, ole_c, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", "import sys; sys.stdout.write('A'*35000); sys.stderr.write('B'*20000)"],
        cwd=str(tmp_path),
        timeout_sec=5.0,
        max_output_bytes=65536,
    )
    assert rc_c == 0 and ole_c is False
    assert len(out_c) == 35000
    assert len(err_c) == 20000

    rc_co, _, err_co, _, ole_co, _ = run_streaming_subprocess(
        cmd=[sys.executable, "-c", "import sys; sys.stdout.write('A'*35000); sys.stderr.write('B'*31000)"],
        cwd=str(tmp_path),
        timeout_sec=5.0,
        max_output_bytes=65536,
    )
    assert rc_co == -1 and ole_co is True
    assert "Output Limit Exceeded" in err_co


def test_docker_runner_deduplicates_preflight_per_language_and_from_get_code_runner(tmp_path: Path):
    """Verify per-runner probe deduplication eliminates redundant daemon/image checks without caching failures."""
    work_dir = tmp_path / "ws"
    work_dir.mkdir()
    prod_cfg = make_settings(ENVIRONMENT="production")

    # 1. Runner from get_code_runner probes once during policy resolution and 0 extra times across 3 runs
    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")) as mock_probe,
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", return_value=True),
        patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", return_value=(0, "ok", "", False, False, 5.0)),
    ):
        runner, decision = get_code_runner("python", app_settings=prod_cfg, allowed_mount_roots=[tmp_path])
        assert decision.engine == "docker"
        assert mock_probe.call_count == 1
        for _ in range(3):
            res = runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3", "-c", "pass"], work_dir=str(work_dir)))
            assert res.returncode == 0
        assert mock_probe.call_count == 1

    # 2. Direct DockerSandboxRunner probes once per distinct language, never reusing a failed check
    direct_runner = DockerSandboxRunner(app_settings=prod_cfg, allowed_mount_roots=[tmp_path])
    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(False, "daemon busy")) as mock_fail,
    ):
        with pytest.raises(SandboxUnavailableError) as exc_fail:
            direct_runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
        assert exc_fail.value.status_code == 503
        assert mock_fail.call_count == 1

    with (
        patch("app.modules.coding.services.sandbox_runner.verify_docker_daemon_and_image", return_value=(True, "ok")) as mock_recover,
        patch("app.modules.coding.services.sandbox_runner.force_remove_docker_container", return_value=True),
        patch("app.modules.coding.services.sandbox_runner.run_streaming_subprocess", return_value=(0, "ok", "", False, False, 5.0)),
    ):
        # Prior failed probe was NOT cached -> re-probes once for python, skips repeat python, probes once for java
        direct_runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
        direct_runner.run_sync(CodeExecutionRequest(language="python", cmd=["python3"], work_dir=str(work_dir)))
        assert mock_recover.call_count == 1
        direct_runner.run_sync(CodeExecutionRequest(language="java", cmd=["java", "-version"], work_dir=str(work_dir)))
        direct_runner.run_sync(CodeExecutionRequest(language="java", cmd=["java", "-version"], work_dir=str(work_dir)))
        assert mock_recover.call_count == 2
