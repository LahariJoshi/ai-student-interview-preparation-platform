"""Tests for Milestone 2: Document Verification, PII Redaction, Concurrency, and Migration 009."""

import asyncio
import io
import uuid
import zipfile
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.db.models.resume import Resume
from app.modules.resume.services.document_verifier import (
    VERIFICATION_STATUS_NEEDS_REVIEW,
    VERIFICATION_STATUS_REJECTED,
    VERIFICATION_STATUS_VERIFIED,
    check_file_integrity,
    verify_resume_document,
)
from app.modules.resume.services.ollama_concurrency import (
    DuplicateResumeAnalysisError,
    OllamaQueueTimeoutError,
    ResumeOllamaConcurrencyCoordinator,
)
from app.modules.resume.services.pii_redactor import (
    prepare_llm_resume_context,
    redact_resume_pii,
)


VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    from docx import Document

    buf = io.BytesIO()
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    doc.save(buf)
    return buf.getvalue()


def test_verify_valid_fresher_resume_without_work_experience():
    fresher_resume = """
    Priya Sharma
    priya.sharma@example.com | +91 9876543210 | linkedin.com/in/priyasharma | github.com/priyasharma

    SUMMARY
    Final-year B.Tech Computer Science student passionate about backend APIs and distributed systems.

    EDUCATION
    B.Tech in Computer Science and Engineering, Anna University, 2022 - 2026, CGPA: 8.7

    SKILLS
    Python, FastAPI, PostgreSQL, Docker, React, Git

    PROJECTS
    Smart Campus Bus Tracker
    - Built a FastAPI backend with PostgreSQL and JWT authentication for student route updates.
    - Containerized services with Docker and tested endpoints with pytest.
    """
    result = verify_resume_document(fresher_resume)
    assert result["verification_status"] == VERIFICATION_STATUS_VERIFIED
    assert result["is_valid_resume"] is True
    assert result["document_classification"] == "valid_resume"
    assert result["signals"]["fresher_friendly_passed"] is True


def test_verify_rejects_non_resume_invoice_empty_and_insufficient():
    invoice_text = """
    TAX INVOICE
    Invoice Number: INV-2026-0091
    Bill To: Acme Logistics Pvt Ltd
    Ship To: Warehouse 4, Industrial Estate
    Subtotal: 45000
    Grand Total: 53100
    Payment Terms: Net 30 days
    Purchase Order: PO-8821
    """
    inv_res = verify_resume_document(invoice_text)
    assert inv_res["verification_status"] == VERIFICATION_STATUS_REJECTED
    assert inv_res["document_classification"] == "non_resume_document"
    assert inv_res["is_valid_resume"] is False

    empty_res = verify_resume_document("   \n\t  ")
    assert empty_res["verification_status"] == VERIFICATION_STATUS_REJECTED
    assert empty_res["document_classification"] == "empty_document"

    short_res = verify_resume_document("Hello world test document.")
    assert short_res["verification_status"] == VERIFICATION_STATUS_REJECTED
    assert short_res["document_classification"] == "insufficient_text"


def test_verify_flags_ambiguous_document_as_needs_review():
    ambiguous_text = (
        "Alex Kumar\n"
        "alex@example.com\n"
        "Working with Python and SQL tools on various internal tasks and coursework assignments "
        "during the academic semester while documenting notes and team progress updates."
    )
    res = verify_resume_document(ambiguous_text)
    assert res["verification_status"] == VERIFICATION_STATUS_NEEDS_REVIEW
    assert res["document_classification"] == "ambiguous_document"
    assert res["is_valid_resume"] is False


def test_alembic_migration_009_upgrade_and_downgrade(tmp_path):
    """Verify Migration 009 upgrades cleanly from 008 and downgrades cleanly back to 008."""
    import sqlite3
    from pathlib import Path
    from alembic import command
    from alembic.config import Config

    db_file = tmp_path / "mig_test.db"
    alembic_ini = Path(__file__).resolve().parent.parent / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))

    # Use synchronous sqlite driver via patching env URL? Instead test migration functions directly on sqlite
    # with alembic MigrationContext so we don't depend on asyncpg/aiosqlite URL rewriting in env.py.
    import importlib.util
    mig_path = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "009_add_resume_verification_fields.py"
    spec = importlib.util.spec_from_file_location("mig009", mig_path)
    mig009 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig009)

    assert mig009.revision == "009"
    assert mig009.down_revision == "008"

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    engine = sa.create_engine(f"sqlite:///{db_file}")
    with engine.begin() as conn:
        conn.execute(sa.text(
            "CREATE TABLE resumes (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, original_filename TEXT NOT NULL, "
            "stored_filename TEXT NOT NULL, file_path TEXT NOT NULL, file_size INTEGER NOT NULL, "
            "mime_type TEXT NOT NULL, raw_text TEXT, extraction_status TEXT NOT NULL DEFAULT 'pending')"
        ))
        conn.execute(sa.text(
            "INSERT INTO resumes (id, user_id, original_filename, stored_filename, file_path, file_size, mime_type, raw_text, extraction_status) "
            "VALUES ('r1', 'u1', 'legacy.pdf', 's1.pdf', '/tmp/s1.pdf', 100, 'application/pdf', 'Legacy text', 'completed')"
        ))

        ctx = MigrationContext.configure(conn)
        op_orig = mig009.op
        mig009.op = Operations(ctx)
        try:
            mig009.upgrade()
            cols = {row[1] for row in conn.execute(sa.text("PRAGMA table_info(resumes)"))}
            assert "verification_status" in cols
            assert "verification_details_json" in cols
            row = conn.execute(sa.text("SELECT verification_status, raw_text FROM resumes WHERE id='r1'")).fetchone()
            assert row[0] == "pending"
            assert row[1] == "Legacy text"

            mig009.downgrade()
            cols_after = {row[1] for row in conn.execute(sa.text("PRAGMA table_info(resumes)"))}
            assert "verification_status" not in cols_after
            assert "verification_details_json" not in cols_after
            row_after = conn.execute(sa.text("SELECT raw_text FROM resumes WHERE id='r1'")).fetchone()
            assert row_after[0] == "Legacy text"
        finally:
            mig009.op = op_orig
    engine.dispose()


def test_check_file_integrity_corrupted_pdf_and_docx(tmp_path):
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"%PDF-1.4\nnot-a-valid-pdf-body")
    err = check_file_integrity(bad_pdf, "application/pdf")
    assert err is not None
    assert "corrupted" in err.lower()

    bad_docx = tmp_path / "bad.docx"
    with zipfile.ZipFile(bad_docx, "w") as zf:
        zf.writestr("random.txt", "hello")
    err_docx = check_file_integrity(
        bad_docx,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert err_docx is not None
    assert "corrupted" in err_docx.lower()


def test_pii_redaction_preserves_original_and_year_ranges():
    original = (
        "Johnathan Doe\n"
        "john.doe@university.edu | +91 9876543210 | linkedin.com/in/johndoe | github.com/johndoe\n"
        "Address: 42 MG Road, Bengaluru 560001\n\n"
        "EDUCATION\n"
        "B.Tech Computer Science, 2021 - 2025\n\n"
        "PROJECTS\n"
        "Built a Python and FastAPI expense tracker with PostgreSQL.\n"
    )
    snapshot = str(original)
    redacted = redact_resume_pii(original)

    # Original string untouched
    assert original == snapshot
    assert "john.doe@university.edu" not in redacted.redacted_text
    assert "9876543210" not in redacted.redacted_text
    assert "linkedin.com/in/johndoe" not in redacted.redacted_text
    assert "github.com/johndoe" not in redacted.redacted_text
    assert "42 MG Road" not in redacted.redacted_text
    assert "Johnathan Doe" not in redacted.redacted_text
    assert "[REDACTED_EMAIL]" in redacted.redacted_text
    assert "[REDACTED_PHONE]" in redacted.redacted_text
    assert "[REDACTED_ADDRESS]" in redacted.redacted_text
    # Education year range must NOT be mistakenly redacted as a phone number
    assert "2021 - 2025" in redacted.redacted_text
    assert len(redacted.limitations) >= 1

    ctx = prepare_llm_resume_context(original)
    assert "john.doe@university.edu" not in ctx["redacted_context"]
    assert "PROJECTS" in ctx["redacted_context"]


@pytest.mark.asyncio
async def test_concurrency_coordinator_limits_duplicate_and_queue_timeout():
    coordinator = ResumeOllamaConcurrencyCoordinator(
        max_concurrent=2,
        queue_wait_seconds=0.15,
        model_timeout_seconds=5.0,
    )

    entered_1 = asyncio.Event()
    release_all = asyncio.Event()

    async def worker_hold(resume_id: str, op: str = "resume_quality"):
        async with coordinator.acquire_resume_slot(resume_id, operation=op):
            entered_1.set()
            await release_all.wait()

    task1 = asyncio.create_task(worker_hold("r1"))
    await entered_1.wait()

    # Same-resume duplicate concurrent analysis must raise DuplicateResumeAnalysisError
    with pytest.raises(DuplicateResumeAnalysisError):
        async with coordinator.acquire_resume_slot("r1", operation="resume_quality"):
            pass

    # Second distinct resume acquires the 2nd slot
    entered_2 = asyncio.Event()

    async def worker_hold_2():
        async with coordinator.acquire_resume_slot("r2"):
            entered_2.set()
            await release_all.wait()

    task2 = asyncio.create_task(worker_hold_2())
    await entered_2.wait()

    # Third distinct resume exceeds max_concurrent=2 and times out after 0.15s -> OllamaQueueTimeoutError
    with pytest.raises(OllamaQueueTimeoutError):
        async with coordinator.acquire_resume_slot("r3"):
            pass

    release_all.set()
    await asyncio.gather(task1, task2)

    snap = await coordinator.snapshot()
    assert snap["active_requests"] == 0
    assert snap["waiting_requests"] == 0
    assert snap["in_flight_count"] == 0


@pytest.mark.asyncio
async def test_extract_and_verification_blocks_rejected_document_from_analysis(
    async_client: AsyncClient, db_session
):
    reg = await async_client.post(
        "/api/v1/auth/register",
        json={"email": "verify_guard@example.com", "password": "Password123!", "full_name": "Guard User"},
    )
    assert reg.status_code == 201
    cookies = dict(reg.cookies)

    # Upload an actual DOCX invoice (non-resume)
    invoice_docx = _make_docx_bytes(
        [
            "TAX INVOICE",
            "Invoice Number: INV-1002",
            "Bill To: Global Retail Corp",
            "Subtotal: $4200",
            "Grand Total: $4956",
            "Payment Terms: Net 30 Days",
            "Purchase Order: PO-9921",
        ]
    )
    up_res = await async_client.post(
        "/api/v1/resume/upload",
        files={
            "file": (
                "invoice.docx",
                io.BytesIO(invoice_docx),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        cookies=cookies,
    )
    assert up_res.status_code == 201
    resume_id = up_res.json()["id"]
    assert up_res.json()["verification_status"] == "pending"

    ext_res = await async_client.post(f"/api/v1/resume/{resume_id}/extract-text", cookies=cookies)
    assert ext_res.status_code == 200
    ext_data = ext_res.json()
    assert ext_data["extraction_status"] == "completed"
    assert ext_data["verification_status"] == "rejected"
    assert ext_data["verification_details_json"]["document_classification"] == "non_resume_document"

    # Attempting resume analysis or ATS analysis on rejected document must be blocked (422)
    ana_res = await async_client.post(f"/api/v1/resume/{resume_id}/analyze", cookies=cookies)
    assert ana_res.status_code == 422
    assert "rejected" in ana_res.json()["detail"].lower()

    jd_res = await async_client.post(
        "/api/v1/ats/job-descriptions",
        json={"title": "Python Dev", "description_text": "Need Python, FastAPI, PostgreSQL, Docker."},
        cookies=cookies,
    )
    jd_id = jd_res.json()["id"]

    ats_res = await async_client.post(
        "/api/v1/ats/analyze",
        json={"resume_id": resume_id, "job_description_id": jd_id},
        cookies=cookies,
    )
    assert ats_res.status_code == 422

    # Valid DOCX resume passes verification and allows analysis
    valid_docx = _make_docx_bytes(
        [
            "Ananya Verma",
            "ananya@example.com | +91 9876543210 | linkedin.com/in/ananya | github.com/ananya",
            "SUMMARY",
            "Computer Science undergraduate building full-stack web apps with Python and React.",
            "EDUCATION",
            "B.Tech Computer Science, NIT Trichy, 2022 - 2026, CGPA 8.9",
            "SKILLS",
            "Python, FastAPI, PostgreSQL, React, Docker, Git",
            "PROJECTS",
            "InterviewPrep Tracker - Built REST API with FastAPI and PostgreSQL serving 200+ users.",
        ]
    )
    up_ok = await async_client.post(
        "/api/v1/resume/upload",
        files={
            "file": (
                "ananya_resume.docx",
                io.BytesIO(valid_docx),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        cookies=cookies,
    )
    assert up_ok.status_code == 201
    ok_id = up_ok.json()["id"]

    ext_ok = await async_client.post(f"/api/v1/resume/{ok_id}/extract-text", cookies=cookies)
    assert ext_ok.status_code == 200
    assert ext_ok.json()["verification_status"] == "verified"

    ana_ok = await async_client.post(f"/api/v1/resume/{ok_id}/analyze", cookies=cookies)
    assert ana_ok.status_code == 200
    assert ana_ok.json()["analysis_status"] == "completed"
