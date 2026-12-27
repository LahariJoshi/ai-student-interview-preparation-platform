"""Pure-Python audio upload sanitization and binary signature validation helpers."""

from pathlib import Path
import re
from typing import Any, Optional, Set, Tuple
import uuid

from fastapi import HTTPException, status

MIN_AUDIO_SIZE_BYTES = 16

ALLOWED_AUDIO_EXTENSIONS: Set[str] = {
    ".webm",
    ".mp3",
    ".wav",
    ".m4a",
    ".ogg",
    ".mp4",
}

_WEBM_MAGIC_HEADER = b"\x1a\x45\xdf\xa3"
_RIFF_MAGIC_HEADER = b"RIFF"
_WAVE_FORMAT_TAG = b"WAVE"
_OGG_MAGIC_HEADER = b"OggS"
_MP3_ID3_HEADER = b"ID3"
_MP4_FTYP = b"ftyp"

_DANGEROUS_HEADERS = (
    b"MZ",
    b"%PDF",
    b"PK\x03\x04",
    b"\x7fELF",
    b"\x89PNG",
    b"GIF8",
    b"\xff\xd8\xff",
    b"<html",
    b"<!doctype",
    b"<?php",
    b"#!/bin",
    b"<script",
)


def sanitize_audio_filename(filename: Optional[str]) -> str:
    """
    Sanitize an uploaded audio filename and strictly reject path traversal attempts.
    """
    if not filename or not filename.strip():
        return "recording.webm"

    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename: path traversal characters detected.",
        )

    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", filename)
    base_name = Path(cleaned).name
    base_name = re.sub(r"[^\w.\-]", "_", base_name).strip(".")

    if not base_name or base_name in (".", ".."):
        return "recording.webm"
    return base_name


def validate_audio_extension(sanitized_filename: str) -> str:
    """Validate that the sanitized filename uses an allowed audio extension."""
    ext = Path(sanitized_filename).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported audio format '{ext or 'none'}'. "
                f"Allowed formats: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}."
            ),
        )
    return ext


def validate_audio_signature(content: bytes, ext: str) -> None:
    """
    Validate binary audio file length and magic header signatures matching `ext`,
    blocking empty uploads, disguised executables/documents, and spoofed extensions.
    """
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )

    if len(content) < MIN_AUDIO_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Audio file is too small or malformed.",
        )

    header = content[:64]
    header_lower = header.lstrip().lower()
    for dangerous in _DANGEROUS_HEADERS:
        if dangerous.islower():
            if header_lower.startswith(dangerous) or dangerous in header_lower[:32]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid file signature. File is not a valid audio format.",
                )
        elif header.startswith(dangerous) or dangerous in header[:16]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file signature. File is not a valid audio format.",
            )

    if ext == ".wav":
        if not (header.startswith(_RIFF_MAGIC_HEADER) and len(header) >= 12 and header[8:12] == _WAVE_FORMAT_TAG):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid WAV file signature.",
            )
    elif ext == ".webm":
        if not header.startswith(_WEBM_MAGIC_HEADER):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid WebM file signature.",
            )
    elif ext == ".ogg":
        if not header.startswith(_OGG_MAGIC_HEADER):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid OGG file signature.",
            )
    elif ext in (".m4a", ".mp4"):
        if _MP4_FTYP not in header[:16]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid M4A/MP4 audio file signature.",
            )
    elif ext == ".mp3":
        is_id3 = header.startswith(_MP3_ID3_HEADER)
        is_sync = len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
        if not is_id3 and not is_sync:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid MP3 file signature.",
            )


def resolve_safe_audio_path(audio_dir: str | Path, session_id: Any, sanitized_filename: str) -> Path:
    """Resolve a unique destination path strictly contained inside `audio_dir`."""
    base_dir = Path(audio_dir).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{session_id}_{uuid.uuid4().hex[:8]}_{sanitized_filename}"
    target_path = (base_dir / safe_name).resolve()
    if not target_path.is_relative_to(base_dir) or target_path.parent != base_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload destination path.",
        )
    return target_path


def validate_and_prepare_audio_upload(
    *,
    filename: Optional[str],
    content: bytes,
    max_size_mb: int,
    audio_dir: str | Path,
    session_id: Any,
) -> Tuple[Path, str]:
    """Run full audio filename, extension, size, signature, and containment validation."""
    sanitized_name = sanitize_audio_filename(filename)
    ext = validate_audio_extension(sanitized_name)

    max_bytes = max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Audio file exceeds maximum size limit of {max_size_mb}MB.",
        )

    validate_audio_signature(content, ext)
    target_path = resolve_safe_audio_path(audio_dir, session_id, sanitized_name)
    return target_path, ext
