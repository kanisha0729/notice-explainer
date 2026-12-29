"""Tests for document validation, PDF extraction, OCR routing, and image preprocessing."""

from __future__ import annotations

import io
import os
import sys
import tempfile
from unittest.mock import MagicMock

import pymupdf
import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from document_processor import (
    DocumentValidationError,
    build_manual_extraction,
    preprocess_and_assess_image,
    process_image_upload,
    process_pdf_upload,
    validate_file_upload,
)
from sarvam_client import SarvamAPIError
from schemas import MAX_ANALYSIS_CHARS, MAX_FILE_SIZE_BYTES


def _make_digital_pdf(pages_text: list[str]) -> bytes:
    doc = pymupdf.open()
    try:
        for text in pages_text:
            page = doc.new_page()
            page.insert_text((72, 72), text, fontsize=12)
        return doc.tobytes()
    finally:
        doc.close()


def _make_image_bytes(
    size: tuple[int, int] = (800, 600),
    bg: tuple[int, int, int] = (255, 255, 255),
    draw_lines: bool = True,
    fmt: str = "PNG",
    exif_orientation: int | None = None,
) -> bytes:
    img = Image.new("RGB", size, bg)
    if draw_lines:
        draw = ImageDraw.Draw(img)
        for y in range(60, size[1] - 60, 45):
            draw.rectangle((40, y, size[0] - 40, y + 12), fill=(20, 20, 20))
    buf = io.BytesIO()
    save_kwargs = {}
    if exif_orientation is not None and fmt.upper() in ("JPEG", "JPG"):
        exif = img.getexif()
        exif[274] = exif_orientation  # Orientation tag
        save_kwargs["exif"] = exif.tobytes()
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


def _make_scanned_pdf(page_count: int = 1) -> bytes:
    img_bytes = _make_image_bytes(size=(600, 800))
    doc = pymupdf.open()
    try:
        for _ in range(page_count):
            page = doc.new_page(width=595, height=842)
            page.insert_image(pymupdf.Rect(20, 20, 575, 822), stream=img_bytes)
        return doc.tobytes()
    finally:
        doc.close()


# Scenario 1 & 2: Manual English and Tamil notices
def test_manual_english_notice():
    text = "All students must pay the exam fee of Rs. 500 before 10 January at the college office. Bring your ID card."
    res = build_manual_extraction(text)
    assert res.document_type == "manual_text"
    assert res.has_text
    assert res.processed_pages == 1
    assert "Rs. 500" in res.text
    assert "10 January" in res.text


def test_manual_tamil_notice():
    text = "அனைத்து மாணவர்களும் ஜனவரி 10-க்குள் ரூ. 500 தேர்வுக் கட்டணம் செலுத்த வேண்டும்."
    res = build_manual_extraction(text)
    assert res.has_text
    assert "ரூ. 500" in res.text
    assert "ஜனவரி 10" in res.text


# Scenario 3: Digital PDF
def test_digital_pdf_extraction():
    pdf_bytes = _make_digital_pdf(
        ["College Office Notice: Pay tuition fee of Rs. 2500 before 15 February 2026."]
    )
    res = process_pdf_upload(pdf_bytes, "notice.pdf")
    assert res.document_type == "digital_pdf"
    assert res.total_pages == 1
    assert res.processed_pages == 1
    assert not res.failed_pages
    assert not res.ocr_used
    assert "Rs. 2500" in res.text
    assert "15 February 2026" in res.text


# Scenario 4: Multi-page digital PDF preserves order & page headers
def test_multipage_digital_pdf_preserves_order():
    pdf_bytes = _make_digital_pdf(
        [
            "Page one circular: Annual Sports Day registration opens on 5 March 2026.",
            "Page two instructions: Submit medical fitness certificate and pay Rs. 200.",
            "Page three schedule: Final events take place on 20 March 2026 at Main Ground.",
        ]
    )
    res = process_pdf_upload(pdf_bytes, "sports_circular.pdf")
    assert res.document_type == "digital_pdf"
    assert res.total_pages == 3
    assert res.processed_pages == 3
    assert "--- Page 1 ---" in res.text
    assert "--- Page 2 ---" in res.text
    assert "--- Page 3 ---" in res.text
    assert res.text.index("Page 1") < res.text.index("Page 2") < res.text.index("Page 3")


# Scenario 5: Scanned PDF triggers Sarvam Document AI OCR & handles partial failures
def test_scanned_pdf_routes_to_ocr_and_reports_failed_page():
    pdf_bytes = _make_scanned_pdf(page_count=2)
    mock_client = MagicMock()
    mock_client.api_key = "test-key"
    mock_client.parse_document_with_sarvam_ocr.return_value = {
        "job_id": "job-123",
        "status": "partially_completed",
        "usage": {"pages_failed": 1},
        "pages": [
            {"page_number": 1, "text": "Exam fee Rs. 500 due 10 January.", "status": "ok", "warning": ""},
            {"page_number": 2, "text": "", "status": "failed", "warning": "Blurry scan"},
        ],
        "text": "Exam fee Rs. 500 due 10 January.",
        "warnings": ["Sarvam Document AI reported 1 failed page(s)."],
    }

    res = process_pdf_upload(pdf_bytes, "scanned.pdf", sarvam_client=mock_client, ocr_language="en-IN")
    assert res.document_type == "scanned_pdf"
    assert res.ocr_used is True
    assert 2 in res.failed_pages
    assert "Exam fee Rs. 500" in res.text
    assert any("page(s): 2" in w for w in res.warnings)
    mock_client.parse_document_with_sarvam_ocr.assert_called_once()


def test_hybrid_pdf_mixes_digital_and_scanned_pages():
    img_bytes = _make_image_bytes(size=(500, 700))
    doc = pymupdf.open()
    try:
        p1 = doc.new_page()
        p1.insert_text((72, 72), "Digital page one notice: Scholarship deadline is 30 April 2026.", fontsize=12)
        p2 = doc.new_page(width=595, height=842)
        p2.insert_image(pymupdf.Rect(20, 20, 575, 822), stream=img_bytes)
        pdf_bytes = doc.tobytes()
    finally:
        doc.close()

    mock_client = MagicMock()
    mock_client.api_key = "test-key"
    mock_client.parse_document_with_sarvam_ocr.return_value = {
        "job_id": "job-456",
        "status": "completed",
        "usage": {},
        "pages": [{"page_number": 1, "text": "Scanned page two: Attach income certificate.", "status": "ok", "warning": ""}],
        "text": "Scanned page two: Attach income certificate.",
        "warnings": [],
    }

    res = process_pdf_upload(pdf_bytes, "hybrid.pdf", sarvam_client=mock_client)
    assert res.document_type == "hybrid_pdf"
    assert res.ocr_used is True
    assert "30 April 2026" in res.text
    assert "Attach income certificate" in res.text
    assert res.processed_pages == 2


# Scenario 6: Printed notice image + EXIF rotation correction
def test_printed_notice_image_and_exif_orientation():
    # Landscape 800x400 with EXIF orientation 6 (90° CW) -> should become 400x800
    jpg_bytes = _make_image_bytes(size=(800, 400), fmt="JPEG", exif_orientation=6)
    png_bytes, quality = preprocess_and_assess_image(jpg_bytes, "notice_photo.jpg")
    assert quality["original_width"] == 400
    assert quality["original_height"] == 800
    assert png_bytes.startswith(b"\x89PNG")

    mock_client = MagicMock()
    mock_client.api_key = "test-key"
    mock_client.parse_document_with_sarvam_ocr.return_value = {
        "job_id": "img-1",
        "status": "completed",
        "usage": {},
        "pages": [{"page_number": 1, "text": "Electricity bill Rs. 1250 due 12 May.", "status": "ok", "warning": ""}],
        "text": "Electricity bill Rs. 1250 due 12 May.",
        "warnings": [],
    }
    res = process_image_upload(jpg_bytes, "notice_photo.jpg", sarvam_client=mock_client)
    assert res.document_type == "image"
    assert res.has_text
    assert "Rs. 1250" in res.text


# Scenario 7: Poor-quality image generates helpful warnings without crashing
def test_poor_quality_image_warns():
    tiny_dark_bytes = _make_image_bytes(size=(200, 180), bg=(20, 20, 20), draw_lines=False)
    _, quality = preprocess_and_assess_image(tiny_dark_bytes, "blurry.png")
    assert quality["is_poor_quality"] is True
    assert any("Low image resolution" in w for w in quality["warnings"])
    assert any("dark" in w.lower() for w in quality["warnings"])
    assert any("Low contrast" in w for w in quality["warnings"])


# Scenario 8: Empty documents
def test_empty_manual_and_blank_pdf():
    manual = build_manual_extraction("   ")
    assert not manual.has_text
    assert manual.errors

    blank_pdf = _make_digital_pdf([""])
    res = process_pdf_upload(blank_pdf, "blank.pdf")
    assert not res.has_text
    assert any("Blank page" in w for w in res.warnings)


def test_empty_upload_bytes_rejected():
    with pytest.raises(DocumentValidationError, match="empty"):
        validate_file_upload(b"", "empty.pdf", (".pdf",))


# Scenario 9: Invalid files (bad extension, spoofed PDF header, corrupted image, oversized file)
def test_invalid_files_rejected():
    with pytest.raises(DocumentValidationError, match="Unsupported file type"):
        validate_file_upload(b"hello", "notes.txt", (".pdf",))

    with pytest.raises(DocumentValidationError, match="valid PDF"):
        process_pdf_upload(b"not really a pdf", "fake.pdf")

    with pytest.raises(DocumentValidationError, match="corrupted"):
        preprocess_and_assess_image(b"not an image", "broken.png")

    with pytest.raises(DocumentValidationError, match="too large"):
        validate_file_upload(b"x" * (MAX_FILE_SIZE_BYTES + 1), "huge.pdf", (".pdf",))


# Scenario 10: Long document truncation notice
def test_long_document_warns_and_trims():
    long_text = "Official clause about deadlines and rules. " * 1000
    assert len(long_text) > MAX_ANALYSIS_CHARS
    res = build_manual_extraction(long_text)
    assert res.truncated is True
    assert len(res.text) == MAX_ANALYSIS_CHARS
    assert any("trimmed" in w.lower() for w in res.warnings)


# Scenario 12 (OCR failure): Temp files cleaned up and error captured cleanly
def test_ocr_failure_returns_error_without_crash():
    pdf_bytes = _make_scanned_pdf(page_count=1)
    mock_client = MagicMock()
    mock_client.api_key = "test-key"
    mock_client.parse_document_with_sarvam_ocr.side_effect = SarvamAPIError("Service unavailable (503)")

    before_tmp = set(os.listdir(tempfile.gettempdir()))
    res = process_pdf_upload(pdf_bytes, "scan.pdf", sarvam_client=mock_client)
    after_tmp = set(os.listdir(tempfile.gettempdir()))

    assert not res.has_text
    assert 1 in res.failed_pages
    assert any("503" in e for e in res.errors)
    # No leftover notice_pdf_*.pdf temp files
    leftover = [f for f in (after_tmp - before_tmp) if f.startswith("notice_pdf_")]
    assert not leftover
