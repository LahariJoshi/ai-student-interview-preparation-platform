"""
Static and manifest verification tests for Step 2 Docker sandbox image definitions.
Verifies Dockerfiles, pinned digests, non-root users, build script guardrails,
and alignment with config.py without starting containers or running student code.
"""

import json
import re
from pathlib import Path

from app.core.config import Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
SANDBOX_DIR = BACKEND_DIR / "sandbox"
BUILD_SCRIPT = BACKEND_DIR / "scripts" / "build_sandbox_images.ps1"
DIGEST_MANIFEST = SANDBOX_DIR / "image-digests.json"

SANDBOX_LANGUAGES = ("python", "node", "java", "cpp")


def test_all_sandbox_dockerfiles_exist_and_are_hardened():
    """Verify all 4 Dockerfiles use immutable @sha256 digests, non-root users, and no :latest."""
    for lang in SANDBOX_LANGUAGES:
        dockerfile = SANDBOX_DIR / lang / "Dockerfile"
        assert dockerfile.is_file(), f"Missing Dockerfile for {lang}: {dockerfile}"

        content = dockerfile.read_text(encoding="utf-8")
        from_lines = [line.strip() for line in content.splitlines() if line.strip().startswith("FROM ")]
        assert len(from_lines) == 1, f"Expected single FROM in {dockerfile}"
        from_line = from_lines[0]

        assert ":latest" not in from_line.lower(), f"Forbidden :latest in {dockerfile}"
        assert re.match(r"^FROM\s+\S+@sha256:[a-f0-9]{64}$", from_line), (
            f"Base image in {dockerfile} must be pinned by @sha256 digest: {from_line}"
        )
        assert "USER 10001:10001" in content, f"Non-root USER 10001:10001 missing in {dockerfile}"
        assert "docker.sock" not in content.lower()


def test_cpp_dockerfile_pins_compiler_version():
    """Verify C++ Dockerfile pins an explicit g++ package version."""
    cpp_dockerfile = (SANDBOX_DIR / "cpp" / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r'"?g\+\+=[^"\s]+"?', cpp_dockerfile), "C++ Dockerfile must pin g++ version"


def test_build_script_exists_with_pinning_checks():
    """Verify PowerShell build script exists and validates tags and base digests."""
    assert BUILD_SCRIPT.is_file(), f"Missing build script: {BUILD_SCRIPT}"
    script_text = BUILD_SCRIPT.read_text(encoding="utf-8")
    assert ":latest" in script_text
    assert "@sha256:" in script_text
    assert "image-digests.json" in script_text


def test_digest_manifest_matches_config_and_dockerfiles():
    """Verify recorded image-digests.json aligns with config.py tags and Dockerfile digests."""
    assert DIGEST_MANIFEST.is_file(), f"Missing digest manifest: {DIGEST_MANIFEST}"
    manifest = json.loads(DIGEST_MANIFEST.read_text(encoding="utf-8"))

    assert manifest.get("schema_version") == 1
    images = manifest.get("images", {})
    assert set(images.keys()) == set(SANDBOX_LANGUAGES)

    cfg = Settings(_env_file=None)
    expected_tags = {
        "python": cfg.DOCKER_PYTHON_IMAGE,
        "node": cfg.DOCKER_NODE_IMAGE,
        "java": cfg.DOCKER_JAVA_IMAGE,
        "cpp": cfg.DOCKER_CPP_IMAGE,
    }

    for lang in SANDBOX_LANGUAGES:
        entry = images[lang]
        assert entry["tag"] == expected_tags[lang]
        assert entry["default_user"] == "10001:10001"
        assert entry["image_id"].startswith("sha256:") and len(entry["image_id"]) == 71
        assert entry["base_image_digest"].startswith("sha256:") and len(entry["base_image_digest"]) == 71
        assert entry["repo_digests"], f"Expected non-empty repo_digests for {lang}"

        dockerfile_text = (SANDBOX_DIR / lang / "Dockerfile").read_text(encoding="utf-8")
        assert entry["base_image_ref"] in dockerfile_text
