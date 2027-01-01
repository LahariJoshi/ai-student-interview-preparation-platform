"""
Hardened code-execution runner primitives for the Coding Assessment module.

Provides:
- `HostSubprocessRunner` (strictly restricted to local development opt-in)
- `DockerSandboxRunner` (non-root, read-only, network-disabled containers)
- Concurrent streaming stdout/stderr enforcement with configurable byte caps
- POSIX `start_new_session=True` safe process-group termination
- Idempotent Docker container cleanup (`docker rm -f`) across completion, timeout,
  output overflow, Docker errors, and unexpected exceptions
- Docker `State.OOMKilled` inspection on exit code 137
- Local image & manifest digest verification (`backend/sandbox/image-digests.json`)
"""

import asyncio
from contextvars import ContextVar
import anyio
import json
import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Protocol, Sequence, Tuple

from app.core.config import Settings, settings as default_settings
from app.modules.coding.services.execution_policy import (
    EngineType,
    ExecutionPolicyDecision,
    ExecutionPolicyError,
    get_docker_resource_profile,
    resolve_coding_execution_engine,
    validate_supported_language,
)

logger = logging.getLogger(__name__)

_DEFAULT_MANIFEST_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent.parent
    / "sandbox"
    / "image-digests.json"
)

_STRICT_DOCKER_DAEMON_MARKERS = (
    "cannot connect to the docker daemon",
    "is the docker daemon running",
    "docker: error response from daemon",
    "permission denied while trying to connect to the docker daemon socket",
    "error response from daemon:",
    "docker: error during connect",
)

_DOCKER_RUNTIME_CREATE_MARKERS = (
    "oci runtime create failed",
    "oci runtime exec failed",
    "failed to create task:",
)

_CONTAINER_EXEC_MOUNT = "/workspace"
_CONTAINER_COMPILE_SRC_MOUNT = "/src"
_CONTAINER_COMPILE_BUILD_MOUNT = "/build"


@dataclass(frozen=True)
class CodeExecutionRequest:
    """Normalized execution specification for a single compile or test-case run."""

    language: str
    cmd: List[str]
    work_dir: str
    input_data: Optional[str] = None
    timeout_sec: float = 2.0
    max_output_bytes: Optional[int] = None
    stage: Literal["execute", "compile"] = "execute"
    readonly_src_dir: Optional[str] = None
    writable_build_dir: Optional[str] = None
    host_env: Optional[Dict[str, str]] = None

    def __post_init__(self) -> None:
        if not self.cmd or not isinstance(self.cmd, (list, tuple)) or not str(self.cmd[0]).strip():
            raise ValueError("CodeExecutionRequest.cmd must be a non-empty command sequence.")


TerminationOutcome = Literal[
    "confirmed_terminated",
    "cleanup_timeout",
    "cleanup_failed",
    "unknown",
]

_cleanup_outcome_tls = threading.local()


@dataclass(eq=False)
class ExecutionAttemptTracker:
    """
    Tracks the real OS process / Docker container lifetime across `asyncio.to_thread`
    cancellation boundaries so concurrency slots and temp directories are held until
    actual termination is confirmed.
    """

    engine: EngineType
    container_name: Optional[str] = None
    proc: Any = None
    container_started: bool = False
    termination_confirmed: bool = True
    cleanup_status: TerminationOutcome = "confirmed_terminated"
    worker_done_event: threading.Event = field(default_factory=threading.Event)


_execution_attempt_observer: ContextVar[Optional[Callable[[ExecutionAttemptTracker], None]]] = ContextVar(
    "_coding_execution_attempt_observer",
    default=None,
)


def register_execution_attempt_observer(
    observer: Optional[Callable[[ExecutionAttemptTracker], None]],
):
    """Register a task-local observer receiving ExecutionAttemptTracker instances."""
    return _execution_attempt_observer.set(observer)


def reset_execution_attempt_observer(token: Any) -> None:
    """Restore previous task-local execution-attempt observer."""
    _execution_attempt_observer.reset(token)


@dataclass(frozen=True)
class CodeExecutionResult:
    """Structured outcome returned by any `CodeRunner` implementation."""

    returncode: int
    stdout: str
    stderr: str
    timed_out: bool
    output_limit_exceeded: bool
    oom_killed: bool
    elapsed_ms: float
    engine_used: EngineType
    container_id: Optional[str] = None
    cleanup_status: TerminationOutcome = "confirmed_terminated"


class SandboxUnavailableError(ExecutionPolicyError):
    """Raised when Docker infrastructure, daemon, or verified sandbox image is unavailable."""

    def __init__(self, detail: str, status_code: int = 503):
        super().__init__(detail=detail, status_code=status_code)


class CodeRunner(Protocol):
    """Protocol implemented by container and dev-only host execution adapters."""

    engine_name: EngineType

    def run_sync(self, request: CodeExecutionRequest) -> CodeExecutionResult:
        ...

    async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
        ...


class ContainerCleanupCoordinator:
    """Thread-safe, idempotent container cleanup coordinator using bounded `docker rm -f`."""

    def __init__(self, container_name: str, timeout_sec: float = 5.0) -> None:
        self.container_name = container_name
        self.timeout_sec = timeout_sec
        self._cond = threading.Condition()
        self._cleaned = False
        self._in_progress = False
        self.last_outcome: TerminationOutcome = "confirmed_terminated" if not container_name else "unknown"

    def cleanup_once(self) -> bool:
        """
        Remove the target container, coalescing concurrent callers and marking cleanup
        complete only once removal succeeds or container absence is confirmed.
        """
        with self._cond:
            while self._in_progress:
                self._cond.wait()
            if self._cleaned:
                self.last_outcome = "confirmed_terminated"
                return True
            self._in_progress = True

        removed = False
        outcome: TerminationOutcome = "unknown"
        try:
            _cleanup_outcome_tls.outcome = None
            removed = bool(force_remove_docker_container(self.container_name, timeout_sec=self.timeout_sec))
            recorded = getattr(_cleanup_outcome_tls, "outcome", None)
            if removed:
                outcome = "confirmed_terminated"
            elif recorded in ("cleanup_timeout", "cleanup_failed", "unknown"):
                outcome = recorded
            else:
                outcome = "cleanup_failed"
            return removed
        except Exception as exc:
            outcome = "unknown"
            logger.warning("Unexpected error coordinating cleanup for %s: %s", self.container_name, exc)
            return False
        finally:
            with self._cond:
                self._in_progress = False
                self.last_outcome = outcome
                if removed:
                    self._cleaned = True
                self._cond.notify_all()


def force_remove_docker_container(container_name: str, timeout_sec: float = 5.0) -> bool:
    """
    Synchronously force-remove a Docker container with bounded timeout.

    Returns True when removal succeeded or container absence is confirmed;
    returns False (and logs a warning) on timeout, daemon error, or unexpected failure.
    """
    if not container_name:
        _cleanup_outcome_tls.outcome = "confirmed_terminated"
        return True

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = subprocess.run(
            ["docker", "rm", "-f", container_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
            env=_build_docker_cli_env(),
            creationflags=creationflags,
        )
        if proc.returncode == 0:
            _cleanup_outcome_tls.outcome = "confirmed_terminated"
            return True
        err_lower = (proc.stderr or b"").decode("utf-8", errors="replace").lower()
        if "no such container" in err_lower:
            _cleanup_outcome_tls.outcome = "confirmed_terminated"
            return True
        logger.warning(
            "docker rm -f %s failed with rc=%s: %s",
            container_name,
            proc.returncode,
            err_lower.strip() or "unknown error",
        )
        _cleanup_outcome_tls.outcome = "cleanup_failed"
        return False
    except subprocess.TimeoutExpired as exc:
        logger.warning("docker rm -f %s timed out after %.1fs: %s", container_name, timeout_sec, exc)
        _cleanup_outcome_tls.outcome = "cleanup_timeout"
        return False
    except Exception as exc:
        logger.warning("docker rm -f %s encountered unexpected error: %s", container_name, exc)
        _cleanup_outcome_tls.outcome = "unknown"
        return False


def force_remove_docker_container_detailed(
    container_name: str,
    timeout_sec: float = 5.0,
) -> TerminationOutcome:
    """
    Remove a Docker container and return the explicit `TerminationOutcome` without
    conflating timeouts or daemon errors with confirmed termination.
    """
    if not container_name:
        return "confirmed_terminated"
    _cleanup_outcome_tls.outcome = None
    removed = bool(force_remove_docker_container(container_name, timeout_sec=timeout_sec))
    if removed:
        return "confirmed_terminated"
    recorded = getattr(_cleanup_outcome_tls, "outcome", None)
    if recorded in ("cleanup_timeout", "cleanup_failed", "unknown"):
        return recorded
    return "cleanup_failed"


def _build_docker_cli_env() -> Dict[str, str]:
    """Build minimal host environment needed for `docker` CLI to locate daemon context."""
    allowed_exact = (
        "PATH",
        "SYSTEMROOT",
        "COMSPEC",
        "USERPROFILE",
        "HOME",
        "LOCALAPPDATA",
        "APPDATA",
        "TEMP",
        "TMP",
        "XDG_RUNTIME_DIR",
        "XDG_CONFIG_HOME",
    )
    cli_env: Dict[str, str] = {}
    for key in allowed_exact:
        val = os.environ.get(key)
        if val is not None:
            cli_env[key] = val
    for key, val in os.environ.items():
        if key.startswith("DOCKER_"):
            cli_env[key] = val
    return cli_env


def validate_sandbox_mount_dir(
    dir_path: str,
    allowed_roots: Optional[Sequence[Path]] = None,
) -> Path:
    """
    Validate that a bind-mount directory exists, is not itself a symlink/junction,
    and resides strictly inside an approved temporary sandbox root so arbitrary
    host directories cannot be exposed to containers.
    """
    if not dir_path or not str(dir_path).strip():
        raise SandboxUnavailableError("Sandbox mount directory cannot be empty.", status_code=500)

    raw_path = Path(dir_path)
    if raw_path.is_symlink() or (hasattr(raw_path, "is_junction") and raw_path.is_junction()):
        raise SandboxUnavailableError("Sandbox mount target cannot be a symlink or junction.", status_code=500)

    resolved = raw_path.resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise SandboxUnavailableError("Sandbox mount path must be an existing directory.", status_code=500)

    roots = list(allowed_roots) if allowed_roots is not None else [Path(tempfile.gettempdir()).resolve()]
    if not roots:
        raise SandboxUnavailableError("At least one allowed sandbox mount root must be specified.", status_code=500)

    is_within_temp_root = False
    for root in roots:
        resolved_root = root.resolve()
        if resolved == resolved_root:
            # Never mount the entire system temp root itself; require an isolated subdirectory.
            raise SandboxUnavailableError(
                "Refusing to mount system temp root directly into sandbox container.",
                status_code=500,
            )
        try:
            resolved.relative_to(resolved_root)
            is_within_temp_root = True
            break
        except ValueError:
            continue

    if not is_within_temp_root:
        raise SandboxUnavailableError(
            "Sandbox bind mount must reside inside an isolated temporary directory.",
            status_code=500,
        )

    return resolved


def terminate_process_tree_sync(proc: Any, new_session_used: bool = True) -> None:
    """
    Forcefully terminate a child process and its descendant tree.
    On POSIX, only calls `os.killpg` when `new_session_used=True` to avoid signaling
    the parent FastAPI worker process group.
    """
    if proc is None:
        return
    pid = proc if isinstance(proc, int) else getattr(proc, "pid", None)
    if not pid:
        return

    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            if hasattr(proc, "kill"):
                try:
                    proc.kill()
                except Exception:
                    pass
    else:
        killed_group = False
        if new_session_used:
            try:
                pgid = os.getpgid(pid)
                if pgid != os.getpgrp():
                    os.killpg(pgid, signal.SIGKILL)
                    killed_group = True
            except Exception:
                pass
        if not killed_group and hasattr(proc, "kill"):
            try:
                proc.kill()
            except Exception:
                pass

    if hasattr(proc, "wait"):
        try:
            proc.wait(timeout=1.0)
        except Exception:
            pass


def _format_output_limit_label(max_output_bytes: int) -> str:
    if max_output_bytes >= 1024 and max_output_bytes % 1024 == 0:
        return f"{max_output_bytes // 1024}KB ({max_output_bytes} bytes)"
    if max_output_bytes >= 1024:
        return f"{max_output_bytes / 1024:.1f}KB ({max_output_bytes} bytes)"
    return f"{max_output_bytes} bytes"


def run_streaming_subprocess(
    cmd: List[str],
    input_str: Optional[str] = None,
    cwd: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    timeout_sec: float = 2.0,
    max_output_bytes: int = 65536,
    on_abort: Optional[Callable[[], None]] = None,
    use_new_session: bool = True,
    abort_wait_timeout_sec: float = 6.0,
    cancel_event: Optional[threading.Event] = None,
    proc_observer: Optional[Callable[[Any], None]] = None,
) -> Tuple[int, str, str, bool, bool, float]:
    """
    Execute a child process with concurrent stdout/stderr draining, non-blocking
    stdin thread delivery, strict combined streaming byte limit enforcement, and
    synchronized abort handling on timeout or output overflow.

    Returns:
        (returncode, stdout_str, stderr_str, timed_out, output_limit_exceeded, elapsed_ms)
    """
    start_time = time.perf_counter()
    timed_out = False
    limit_exceeded = False
    stdout_chunks: List[bytes] = []
    stderr_chunks: List[bytes] = []
    total_bytes = 0

    byte_lock = threading.Lock()
    abort_event = threading.Event()
    abort_once_lock = threading.Lock()
    abort_executed = False
    abort_completed = threading.Event()

    input_bytes = input_str.encode("utf-8") if input_str is not None else None
    popen_kwargs: Dict[str, Any] = {
        "stdin": subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "cwd": cwd,
        "env": env,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    elif use_new_session:
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **popen_kwargs)
    if proc_observer is not None:
        proc_observer(proc)
    new_session_active = sys.platform != "win32" and use_new_session

    def _trigger_abort_once(wait_for_completion: bool = True) -> None:
        nonlocal abort_executed
        is_owner = False
        with abort_once_lock:
            if not abort_executed:
                abort_executed = True
                is_owner = True

        if not is_owner:
            if wait_for_completion:
                abort_completed.wait(timeout=abort_wait_timeout_sec)
            return

        try:
            # Terminate CLI process tree immediately so slow or failing on_abort callbacks
            # cannot leave the CLI process running or stall pipe EOF teardown.
            try:
                terminate_process_tree_sync(proc, new_session_used=new_session_active)
            except Exception as exc:
                logger.warning("Process tree termination encountered error: %s", exc)

            if on_abort is not None:
                try:
                    on_abort()
                except Exception as exc:
                    logger.warning("Sandbox abort callback raised error: %s", exc)
        finally:
            abort_completed.set()

    def _drain_pipe(pipe: Any, chunks_list: List[bytes]) -> None:
        nonlocal total_bytes, limit_exceeded
        if not pipe:
            return
        read_fn = getattr(pipe, "read1", pipe.read)
        try:
            while True:
                chunk = read_fn(4096)
                if not chunk:
                    break
                should_abort = False
                with byte_lock:
                    if abort_event.is_set():
                        break
                    remaining = max_output_bytes - total_bytes
                    if remaining <= 0:
                        limit_exceeded = True
                        abort_event.set()
                        should_abort = True
                    elif len(chunk) > remaining:
                        # Enforce combined limit BEFORE retaining bytes; never exceed max_output_bytes.
                        chunks_list.append(chunk[:remaining])
                        total_bytes += remaining
                        limit_exceeded = True
                        abort_event.set()
                        should_abort = True
                    else:
                        chunks_list.append(chunk)
                        total_bytes += len(chunk)
                if should_abort:
                    _trigger_abort_once(wait_for_completion=False)
                    break
        except Exception:
            pass
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    def _feed_stdin() -> None:
        if not proc.stdin:
            return
        try:
            if input_bytes:
                proc.stdin.write(input_bytes)
                proc.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass
        finally:
            try:
                proc.stdin.close()
            except Exception:
                pass

    t_out = threading.Thread(target=_drain_pipe, args=(proc.stdout, stdout_chunks), daemon=True)
    t_err = threading.Thread(target=_drain_pipe, args=(proc.stderr, stderr_chunks), daemon=True)
    t_in: Optional[threading.Thread] = None

    t_out.start()
    t_err.start()
    if input_bytes is not None:
        t_in = threading.Thread(target=_feed_stdin, daemon=True)
        t_in.start()

    waited_for_abort = False
    cancelled_triggered = False
    try:
        if cancel_event is None:
            returncode = proc.wait(timeout=timeout_sec)
        else:
            deadline = time.perf_counter() + max(0.0, float(timeout_sec))
            while True:
                if cancel_event.is_set():
                    cancelled_triggered = True
                    break
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout_sec)
                slice_timeout = min(remaining, 0.05)
                try:
                    returncode = proc.wait(timeout=slice_timeout)
                    break
                except subprocess.TimeoutExpired:
                    continue

            if cancelled_triggered:
                abort_event.set()
                _trigger_abort_once(wait_for_completion=True)
                waited_for_abort = True
                try:
                    returncode = proc.wait(timeout=1.0)
                except Exception:
                    returncode = -1
    except subprocess.TimeoutExpired:
        with byte_lock:
            if not limit_exceeded and not abort_event.is_set():
                timed_out = True
                abort_event.set()
        _trigger_abort_once(wait_for_completion=True)
        waited_for_abort = True
        try:
            returncode = proc.wait(timeout=1.0)
        except Exception:
            returncode = -1
    except Exception:
        abort_event.set()
        _trigger_abort_once(wait_for_completion=True)
        waited_for_abort = True
        raise
    finally:
        if abort_event.is_set() and not waited_for_abort and not abort_completed.is_set():
            abort_completed.wait(timeout=abort_wait_timeout_sec)
        if abort_event.is_set() and hasattr(proc, "poll") and proc.poll() is None:
            try:
                terminate_process_tree_sync(proc, new_session_used=new_session_active)
            except Exception:
                pass
        t_out.join(timeout=1.0)
        t_err.join(timeout=1.0)
        if t_in is not None:
            t_in.join(timeout=0.5)

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    stdout_bytes = b"".join(stdout_chunks)
    stderr_bytes = b"".join(stderr_chunks)

    if limit_exceeded:
        returncode = -1
        limit_label = _format_output_limit_label(max_output_bytes)
        stderr_str = (
            f"Output Limit Exceeded: Combined stdout and stderr exceeded maximum size limit of {limit_label}."
        )
    else:
        stderr_str = stderr_bytes.decode("utf-8", errors="replace")

    stdout_str = stdout_bytes.decode("utf-8", errors="replace")
    return returncode, stdout_str, stderr_str, timed_out, limit_exceeded, elapsed_ms


def load_image_digest_manifest(manifest_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load recorded sandbox image tags and digests from `image-digests.json`."""
    target = manifest_path or _DEFAULT_MANIFEST_PATH
    if not target.is_file():
        raise SandboxUnavailableError(
            f"Sandbox image digest manifest not found at '{target}'.",
            status_code=503,
        )
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("images"), dict):
            raise ValueError("Invalid manifest structure.")
        return data
    except Exception as exc:
        raise SandboxUnavailableError(
            f"Invalid sandbox image digest manifest '{target}': {exc}",
            status_code=503,
        ) from exc


def _manifest_key_for_language(language: str) -> str:
    return "node" if language in ("javascript", "typescript") else language


def verify_docker_daemon_and_image(
    language: str,
    app_settings: Optional[Settings] = None,
    verify_manifest_digest: Optional[bool] = None,
    manifest_path: Optional[Path] = None,
) -> Tuple[bool, str]:
    """
    Verify Docker daemon reachability and local sandbox image integrity without
    automatically pulling images. Checks `image-digests.json` unconditionally outside
    development environments (even if `verify_manifest_digest=False` is supplied).

    When a manifest entry omits `repo_digests` (`[]`), an intentional image-ID-only
    verification policy applies; when `repo_digests` is populated, local `RepoDigests`
    must be present and match at least one recorded digest.
    """
    cfg = app_settings or default_settings
    lang = validate_supported_language(language)
    profile = get_docker_resource_profile(lang, cfg)
    image_tag = profile["image"]

    # Outside development, manifest verification cannot be disabled.
    enforce_manifest = (not cfg.is_development()) or (
        True if verify_manifest_digest is None else bool(verify_manifest_digest)
    )
    cli_env = _build_docker_cli_env()
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0

    daemon_res = None
    last_timeout = False
    for attempt in range(3):
        try:
            daemon_res = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=15.0,
                check=False,
                env=cli_env,
                creationflags=creationflags,
            )
            last_timeout = False
            if daemon_res.returncode == 0:
                break
        except (FileNotFoundError, OSError) as exc:
            return False, f"Docker CLI unavailable: {exc}"
        except subprocess.TimeoutExpired:
            last_timeout = True
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))

    if last_timeout or daemon_res is None:
        return False, "Docker daemon health check timed out."

    if daemon_res.returncode != 0:
        err = (daemon_res.stderr or b"").decode("utf-8", errors="replace").strip()
        return False, f"Docker daemon is not reachable: {err or 'unknown error'}"

    inspect_res = None
    for attempt in range(2):
        try:
            inspect_res = subprocess.run(
                ["docker", "image", "inspect", image_tag, "--format", "{{.Id}}|{{json .RepoDigests}}|{{.Config.User}}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=12.0,
                check=False,
                env=cli_env,
                creationflags=creationflags,
            )
            if inspect_res.returncode == 0:
                break
            inspect_err = (inspect_res.stderr or b"").decode("utf-8", errors="replace").lower()
            if "no such image" in inspect_err or attempt == 1:
                break
            time.sleep(1.5)
        except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
            if attempt == 1:
                return False, f"Failed to inspect local sandbox image '{image_tag}': {exc}"
            time.sleep(1.5)

    if inspect_res is None:
        return False, f"Failed to inspect local sandbox image '{image_tag}'."

    if inspect_res.returncode != 0:
        return False, f"Required local sandbox image '{image_tag}' is missing (auto-pull disabled)."

    raw_inspect = (inspect_res.stdout or b"").decode("utf-8", errors="replace").strip()
    parts = raw_inspect.split("|", 2)
    if len(parts) != 3:
        return False, f"Unexpected inspect metadata for '{image_tag}'."

    local_image_id, repo_digests_json, default_user = parts[0].strip(), parts[1].strip(), parts[2].strip()
    user_part, _, group_part = default_user.partition(":")
    if not default_user or user_part in ("0", "root") or group_part in ("0", "root"):
        return False, f"Sandbox image '{image_tag}' must configure a non-root user."

    if enforce_manifest:
        try:
            manifest = load_image_digest_manifest(manifest_path=manifest_path)
        except SandboxUnavailableError as exc:
            return False, exc.detail

        manifest_entry = manifest["images"].get(_manifest_key_for_language(lang))
        if manifest_entry is None:
            return False, f"Image manifest missing entry for language '{lang}'."
        if not isinstance(manifest_entry, dict):
            return False, f"Image manifest entry for language '{lang}' must be a JSON object."

        expected_tag = manifest_entry.get("tag")
        if not isinstance(expected_tag, str) or expected_tag != image_tag:
            return False, (
                f"Configured image tag '{image_tag}' does not match manifest tag "
                f"'{expected_tag}'."
            )

        expected_id = manifest_entry.get("image_id")
        if not isinstance(expected_id, str) or not expected_id.strip():
            return False, f"Image manifest entry for '{lang}' is missing a valid image_id."
        if local_image_id != expected_id:
            return False, (
                f"Local image '{image_tag}' digest mismatch "
                f"(expected {expected_id}, got {local_image_id})."
            )

        raw_expected_digests = manifest_entry.get("repo_digests")
        if raw_expected_digests is None:
            expected_digests: List[str] = []
        elif isinstance(raw_expected_digests, list) and all(
            isinstance(d, str) and bool(d.strip()) for d in raw_expected_digests
        ):
            expected_digests = list(raw_expected_digests)
        else:
            return False, f"Image manifest entry for '{lang}' has invalid repo_digests format."

        # Documented image-ID-only policy applies ONLY when manifest `repo_digests` is intentionally empty.
        if expected_digests:
            try:
                parsed_local_digests = json.loads(repo_digests_json) if repo_digests_json else []
            except json.JSONDecodeError as exc:
                return False, f"Failed to parse local RepoDigests for '{image_tag}': {exc}"

            if not isinstance(parsed_local_digests, list) or not all(
                isinstance(d, str) for d in parsed_local_digests
            ):
                return False, f"Unexpected RepoDigests structure for '{image_tag}'."

            if not parsed_local_digests:
                return False, (
                    f"Local image '{image_tag}' has empty RepoDigests, "
                    "but manifest requires repository digest verification."
                )

            if not any(d in parsed_local_digests for d in expected_digests):
                return False, f"Local RepoDigests for '{image_tag}' do not match manifest."

    return True, "ok"


def _inspect_container_oom_killed(container_name: str) -> bool:
    """Query `docker inspect State.OOMKilled` on a container before removal."""
    if not container_name:
        return False

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        res = subprocess.run(
            ["docker", "inspect", container_name, "--format", "{{.State.OOMKilled}}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=3.0,
            check=False,
            env=_build_docker_cli_env(),
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("docker inspect OOM check timed out for container %s: %s", container_name, exc)
        return False
    except Exception as exc:
        logger.warning("docker inspect OOM check failed unexpectedly for container %s: %s", container_name, exc)
        return False

    if res.returncode != 0:
        err = (res.stderr or b"").decode("utf-8", errors="replace").strip()
        logger.warning(
            "docker inspect OOM check failed for container %s (rc=%s): %s",
            container_name,
            res.returncode,
            err or "unknown error",
        )
        return False

    val = (res.stdout or b"").decode("utf-8", errors="replace").strip().lower()
    if val == "true":
        return True
    if val == "false":
        return False

    logger.warning("Unexpected State.OOMKilled inspect output for container %s: %r", container_name, val)
    return False


def _is_docker_infrastructure_failure(returncode: int, stderr_text: str) -> bool:
    """
    Distinguish Docker CLI/daemon infrastructure errors from student compilation/runtime errors.
    - Return code 0 is never treated as an infrastructure failure.
    - Return code 125 is always reserved for `docker run` CLI failures.
    - Reliable anchored Docker daemon signatures trigger 503 on non-zero exits.
    - Return codes 126/127 also check for `docker:` CLI lines or OCI runtime task creation failures.
    """
    if returncode == 0:
        return False
    if returncode == 125:
        return True

    stderr_lower = (stderr_text or "").lower()
    if any(marker in stderr_lower for marker in _STRICT_DOCKER_DAEMON_MARKERS):
        return True

    if returncode in (126, 127) and (
        any(line.lstrip().startswith("docker:") for line in stderr_lower.splitlines())
        or any(marker in stderr_lower for marker in _DOCKER_RUNTIME_CREATE_MARKERS)
    ):
        return True

    return False


class HostSubprocessRunner:
    """
    Controlled local-development host subprocess runner.
    Refuses execution if environment is not explicitly development.
    """

    engine_name: EngineType = "host"

    def __init__(
        self,
        app_settings: Optional[Settings] = None,
        allowed_mount_roots: Optional[Sequence[Path]] = None,
    ) -> None:
        self.settings = app_settings or default_settings
        self.allowed_mount_roots = allowed_mount_roots

    def run_sync(
        self,
        request: CodeExecutionRequest,
        cancel_event: Optional[threading.Event] = None,
        tracker: Optional[ExecutionAttemptTracker] = None,
    ) -> CodeExecutionResult:
        if not self.settings.is_development():
            raise ExecutionPolicyError(
                detail="Host subprocess code execution is strictly forbidden outside local development.",
                status_code=503,
            )

        validate_supported_language(request.language)
        if not request.cmd or not str(request.cmd[0]).strip():
            raise ValueError("CodeExecutionRequest.cmd must be non-empty.")
        work_path = validate_sandbox_mount_dir(request.work_dir, allowed_roots=self.allowed_mount_roots)
        max_bytes = request.max_output_bytes if request.max_output_bytes is not None else self.settings.CODING_MAX_OUTPUT_BYTES

        if cancel_event is not None and cancel_event.is_set():
            if tracker is not None:
                tracker.container_started = False
                tracker.termination_confirmed = True
                tracker.cleanup_status = "confirmed_terminated"
            return CodeExecutionResult(
                returncode=-1,
                stdout="",
                stderr="Execution cancelled before process launch.",
                timed_out=False,
                output_limit_exceeded=False,
                oom_killed=False,
                elapsed_ms=0.0,
                engine_used="host",
                cleanup_status="confirmed_terminated",
            )

        if tracker is not None:
            tracker.container_started = True
            tracker.termination_confirmed = False
            tracker.cleanup_status = "unknown"

        def _on_proc(proc: Any) -> None:
            if tracker is not None:
                tracker.proc = proc

        stream_kwargs: Dict[str, Any] = {
            "cmd": request.cmd,
            "input_str": request.input_data,
            "cwd": str(work_path),
            "env": request.host_env,
            "timeout_sec": request.timeout_sec,
            "max_output_bytes": max_bytes,
            "use_new_session": True,
        }
        if cancel_event is not None:
            stream_kwargs["cancel_event"] = cancel_event
        if tracker is not None:
            stream_kwargs["proc_observer"] = _on_proc

        cleanup_status: TerminationOutcome = "confirmed_terminated"
        try:
            rc, stdout_str, stderr_str, timed_out, ole, elapsed_ms = run_streaming_subprocess(**stream_kwargs)
        except (FileNotFoundError, OSError) as exc:
            if tracker is not None and tracker.proc is None:
                tracker.container_started = False
                tracker.termination_confirmed = True
                tracker.cleanup_status = "confirmed_terminated"
            return CodeExecutionResult(
                returncode=-1,
                stdout="",
                stderr=str(exc),
                timed_out=False,
                output_limit_exceeded=False,
                oom_killed=False,
                elapsed_ms=0.0,
                engine_used="host",
                cleanup_status="confirmed_terminated",
            )
        finally:
            if tracker is not None and tracker.proc is not None:
                proc_obj = tracker.proc
                alive = hasattr(proc_obj, "poll") and proc_obj.poll() is None
                if alive:
                    try:
                        terminate_process_tree_sync(proc_obj, new_session_used=True)
                    except Exception:
                        pass
                    alive = hasattr(proc_obj, "poll") and proc_obj.poll() is None
                if alive:
                    cleanup_status = "cleanup_failed"
                    tracker.termination_confirmed = False
                    tracker.cleanup_status = cleanup_status
                else:
                    cleanup_status = "confirmed_terminated"
                    tracker.termination_confirmed = True
                    tracker.cleanup_status = cleanup_status
            elif tracker is not None:
                tracker.termination_confirmed = True
                tracker.cleanup_status = "confirmed_terminated"

        return CodeExecutionResult(
            returncode=rc,
            stdout=stdout_str,
            stderr=stderr_str,
            timed_out=timed_out,
            output_limit_exceeded=ole,
            oom_killed=False,
            elapsed_ms=elapsed_ms,
            engine_used="host",
            cleanup_status=cleanup_status,
        )

    async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
        return await _run_cancellable_sync(
            engine="host",
            run_fn=self.run_sync,
            request=request,
        )


class DockerSandboxRunner:
    """
    Hardened Docker sandbox runner executing compile and runtime stages inside
    non-root, read-only, network-disabled containers with bounded resources.
    """

    engine_name: EngineType = "docker"

    def __init__(
        self,
        app_settings: Optional[Settings] = None,
        verify_manifest_digest: Optional[bool] = None,
        allowed_mount_roots: Optional[Sequence[Path]] = None,
        manifest_path: Optional[Path] = None,
        preverified_languages: Optional[Sequence[str]] = None,
    ) -> None:
        self.settings = app_settings or default_settings
        self.verify_manifest_digest = verify_manifest_digest
        self.allowed_mount_roots = allowed_mount_roots
        self.manifest_path = manifest_path
        self._probe_lock = threading.Lock()
        self._verified_languages = {
            validate_supported_language(lang)
            for lang in (preverified_languages or ())
        }

    def _ensure_language_verified(self, lang: str) -> None:
        """Verify Docker daemon and image at most once per verified language on this runner."""
        with self._probe_lock:
            if lang in self._verified_languages:
                return
            docker_ok, reason = verify_docker_daemon_and_image(
                language=lang,
                app_settings=self.settings,
                verify_manifest_digest=self.verify_manifest_digest,
                manifest_path=self.manifest_path,
            )
            if not docker_ok:
                raise SandboxUnavailableError(detail=reason, status_code=503)
            self._verified_languages.add(lang)

    def build_docker_command(self, request: CodeExecutionRequest, container_name: str) -> List[str]:
        lang = validate_supported_language(request.language)
        profile = get_docker_resource_profile(lang, self.settings)
        work_path = validate_sandbox_mount_dir(request.work_dir, allowed_roots=self.allowed_mount_roots)

        is_compile = request.stage == "compile"
        tmpfs_spec = "rw,noexec,nosuid,nodev,size=32m" if is_compile else "rw,noexec,nosuid,nodev,size=16m"
        fsize_limit = "10485760:10485760" if is_compile else "1048576:1048576"
        mem_limit = f"{max(profile['memory_mb'], 256) if is_compile else profile['memory_mb']}m"

        # Note: Do NOT pass `--rm` so exit 137 can deterministically inspect `State.OOMKilled`;
        # ContainerCleanupCoordinator guarantees idempotent `docker rm -f <cid>` in `finally`.
        docker_cmd: List[str] = [
            "docker",
            "run",
            "--pull=never",
            "--name",
            container_name,
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            f"/tmp:{tmpfs_spec}",
            "--user",
            "10001:10001",
            "--cap-drop=ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--memory",
            mem_limit,
            "--memory-swap",
            mem_limit,
            "--cpus",
            str(profile["cpu_limit"]),
            "--pids-limit",
            str(profile["pids_limit"]),
            "--ulimit",
            f"fsize={fsize_limit}",
            "--ulimit",
            "nofile=128:128",
            "--env",
            "HOME=/tmp",
        ]

        if lang == "python":
            docker_cmd.extend(["--env", "PYTHONDONTWRITEBYTECODE=1"])

        if is_compile:
            if (
                not request.readonly_src_dir
                or not str(request.readonly_src_dir).strip()
                or not request.writable_build_dir
                or not str(request.writable_build_dir).strip()
            ):
                raise ValueError(
                    "Compile-stage execution requires explicit non-empty 'readonly_src_dir' and 'writable_build_dir'."
                )
            src_path = validate_sandbox_mount_dir(request.readonly_src_dir, allowed_roots=self.allowed_mount_roots)
            build_path = validate_sandbox_mount_dir(request.writable_build_dir, allowed_roots=self.allowed_mount_roots)
            if src_path == build_path:
                raise ValueError("Compile-stage 'readonly_src_dir' and 'writable_build_dir' must be distinct.")
            if src_path.is_relative_to(build_path) or build_path.is_relative_to(src_path):
                raise ValueError(
                    "Compile-stage 'readonly_src_dir' and 'writable_build_dir' must not be nested inside each other."
                )
            docker_cmd.extend([
                "--env",
                "TMPDIR=/tmp",
                "-v",
                f"{src_path}:{_CONTAINER_COMPILE_SRC_MOUNT}:ro",
                "-v",
                f"{build_path}:{_CONTAINER_COMPILE_BUILD_MOUNT}:rw",
                "-w",
                _CONTAINER_COMPILE_BUILD_MOUNT,
            ])
        else:
            docker_cmd.extend([
                "-i",
                "-v",
                f"{work_path}:{_CONTAINER_EXEC_MOUNT}:ro",
                "-w",
                _CONTAINER_EXEC_MOUNT,
            ])

        docker_cmd.append(profile["image"])
        docker_cmd.extend(request.cmd)
        return docker_cmd

    def run_sync(
        self,
        request: CodeExecutionRequest,
        cancel_event: Optional[threading.Event] = None,
        tracker: Optional[ExecutionAttemptTracker] = None,
    ) -> CodeExecutionResult:
        lang = validate_supported_language(request.language)
        if not request.cmd or not str(request.cmd[0]).strip():
            raise ValueError("CodeExecutionRequest.cmd must be non-empty.")

        self._ensure_language_verified(lang)

        container_name = f"ir_sbx_{uuid.uuid4().hex[:16]}"
        docker_cmd = self.build_docker_command(request, container_name)

        if cancel_event is not None and cancel_event.is_set():
            if tracker is not None:
                tracker.container_started = False
                tracker.termination_confirmed = True
                tracker.cleanup_status = "confirmed_terminated"
            return CodeExecutionResult(
                returncode=-1,
                stdout="",
                stderr="Execution cancelled before container creation.",
                timed_out=False,
                output_limit_exceeded=False,
                oom_killed=False,
                elapsed_ms=0.0,
                engine_used="docker",
                container_id=container_name,
                cleanup_status="confirmed_terminated",
            )

        cleanup = ContainerCleanupCoordinator(container_name=container_name)
        max_bytes = request.max_output_bytes if request.max_output_bytes is not None else self.settings.CODING_MAX_OUTPUT_BYTES
        effective_timeout = max(0.2, float(request.timeout_sec) + float(self.settings.DOCKER_CONTAINER_BOOT_OVERHEAD_SEC))

        if tracker is not None:
            tracker.container_name = container_name
            tracker.container_started = True
            tracker.termination_confirmed = False
            tracker.cleanup_status = "unknown"

        def _on_proc(proc: Any) -> None:
            if tracker is not None:
                tracker.proc = proc

        stream_kwargs: Dict[str, Any] = {
            "cmd": docker_cmd,
            "input_str": request.input_data if request.stage == "execute" else None,
            "env": _build_docker_cli_env(),
            "timeout_sec": effective_timeout,
            "max_output_bytes": max_bytes,
            "on_abort": cleanup.cleanup_once,
            "use_new_session": True,
        }
        if cancel_event is not None:
            stream_kwargs["cancel_event"] = cancel_event
        if tracker is not None:
            stream_kwargs["proc_observer"] = _on_proc

        oom_killed = False
        cleanup_status: TerminationOutcome = "unknown"
        cli_not_started = False
        try:
            try:
                rc, stdout_str, stderr_str, timed_out, ole, elapsed_ms = run_streaming_subprocess(**stream_kwargs)
            except (FileNotFoundError, OSError) as exc:
                cli_not_started = True
                raise SandboxUnavailableError(f"Failed to invoke Docker CLI: {exc}", status_code=503) from exc

            if not timed_out and not ole:
                if _is_docker_infrastructure_failure(rc, stderr_str):
                    raise SandboxUnavailableError(
                        detail=f"Docker execution failed: {stderr_str.strip() or f'exit code {rc}'}",
                        status_code=503,
                    )
                if rc == 137:
                    oom_killed = _inspect_container_oom_killed(container_name)
        finally:
            if cli_not_started and tracker is not None and tracker.proc is None:
                tracker.container_started = False
                tracker.termination_confirmed = True
                tracker.cleanup_status = "confirmed_terminated"
            else:
                removed = cleanup.cleanup_once()
                cli_alive = bool(
                    tracker is not None
                    and tracker.proc is not None
                    and hasattr(tracker.proc, "poll")
                    and tracker.proc.poll() is None
                )
                if removed and not cli_alive:
                    cleanup_status = "confirmed_terminated"
                    if tracker is not None:
                        tracker.termination_confirmed = True
                        tracker.cleanup_status = cleanup_status
                else:
                    if cli_alive:
                        cleanup_status = "cleanup_failed"
                    else:
                        cleanup_status = cleanup.last_outcome
                    if tracker is not None:
                        tracker.termination_confirmed = False
                        tracker.cleanup_status = cleanup_status

        return CodeExecutionResult(
            returncode=rc,
            stdout=stdout_str,
            stderr=stderr_str,
            timed_out=timed_out,
            output_limit_exceeded=ole,
            oom_killed=oom_killed,
            elapsed_ms=elapsed_ms,
            engine_used="docker",
            container_id=container_name,
            cleanup_status=cleanup_status,
        )

    async def run(self, request: CodeExecutionRequest) -> CodeExecutionResult:
        return await _run_cancellable_sync(
            engine="docker",
            run_fn=self.run_sync,
            request=request,
        )


async def _run_cancellable_sync(
    *,
    engine: EngineType,
    run_fn: Callable[[CodeExecutionRequest, Optional[threading.Event], Optional[ExecutionAttemptTracker]], CodeExecutionResult],
    request: CodeExecutionRequest,
    cancel_drain_timeout_sec: float = 12.0,
) -> CodeExecutionResult:
    """
    Execute a synchronous runner inside a worker thread with deterministic
    cancellation propagation and bounded termination confirmation before unwinding.
    """
    tracker = ExecutionAttemptTracker(engine=engine)
    observer = _execution_attempt_observer.get()
    if observer is not None:
        observer(tracker)

    cancel_event = threading.Event()
    loop = asyncio.get_running_loop()

    def _invoke() -> CodeExecutionResult:
        try:
            return run_fn(request, cancel_event, tracker)
        finally:
            tracker.worker_done_event.set()

    thread_fut = loop.run_in_executor(None, _invoke)
    try:
        return await asyncio.shield(thread_fut)
    except asyncio.CancelledError:
        cancel_event.set()
        with anyio.CancelScope(shield=True):
            try:
                async with asyncio.timeout(cancel_drain_timeout_sec):
                    await asyncio.shield(thread_fut)
            except TimeoutError:
                tracker.termination_confirmed = False
                tracker.cleanup_status = "unknown"
            except BaseException:
                # Worker raised after cleanup/finally updated tracker.
                pass
        raise


def get_code_runner(
    language: str,
    app_settings: Optional[Settings] = None,
    verify_manifest_digest: Optional[bool] = None,
    allowed_mount_roots: Optional[Sequence[Path]] = None,
    manifest_path: Optional[Path] = None,
) -> Tuple[CodeRunner, ExecutionPolicyDecision]:
    """
    Resolve execution policy for `language` and construct the authorized `CodeRunner`.
    Unsupported languages raise `ExecutionPolicyError(400)` prior to Docker probing.
    Non-development or `docker` engine failures fail closed with HTTP 503.
    """
    cfg = app_settings or default_settings
    lang = validate_supported_language(language)

    docker_ok, reason = verify_docker_daemon_and_image(
        language=lang,
        app_settings=cfg,
        verify_manifest_digest=verify_manifest_digest,
        manifest_path=manifest_path,
    )

    decision = resolve_coding_execution_engine(
        language=lang,
        docker_available=docker_ok,
        app_settings=cfg,
    )

    if decision.engine == "docker":
        return (
            DockerSandboxRunner(
                app_settings=cfg,
                verify_manifest_digest=verify_manifest_digest,
                allowed_mount_roots=allowed_mount_roots,
                manifest_path=manifest_path,
                preverified_languages=(lang,),
            ),
            decision,
        )

    if decision.fallback_used:
        logger.warning(
            "Using HostSubprocessRunner development fallback for language '%s': %s (%s)",
            lang,
            decision.reason,
            reason,
        )

    return (
        HostSubprocessRunner(
            app_settings=cfg,
            allowed_mount_roots=allowed_mount_roots,
        ),
        decision,
    )
