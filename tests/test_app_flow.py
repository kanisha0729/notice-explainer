"""Integration & safety checks for Notice Explainer 2.0 app helpers."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import SECTIONS, build_text_report, esc
from document_processor import build_manual_extraction
from schemas import NOT_SPECIFIED, ExtractedItem, StructuredNoticeInfo


def test_all_eight_required_sections_present():
    names = [name for name, _ in SECTIONS]
    assert names == [
        "Home",
        "Paste Notice",
        "Upload PDF",
        "Upload Image",
        "Document Summary",
        "Important Information",
        "Simple Explanation",
        "Listen to Explanation",
    ]


def test_html_escaping_prevents_xss():
    assert "&lt;script&gt;" in esc("<script>alert('x')</script>")
    assert "<script>" not in esc("<script>alert('x')</script>")


def test_text_report_includes_not_specified_for_empty_sections():
    extraction = build_manual_extraction("General meeting on Monday.")
    analysis = StructuredNoticeInfo(
        document_summary="A general meeting is scheduled on Monday.",
        important_dates=[ExtractedItem(label="Meeting", value="Monday", source_page="Page 1")],
        important_amounts=[],
        required_actions=[],
        eligibility_and_requirements=[],
        important_instructions=[],
        simple_explanation="There is a general meeting on Monday.",
        language="English",
    )
    report = build_text_report(analysis, extraction)
    assert "A. DOCUMENT SUMMARY" in report
    assert "B. IMPORTANT DATES" in report
    assert "C. IMPORTANT AMOUNTS" in report
    assert report.count(NOT_SPECIFIED) == 4
    assert "G. SIMPLE EXPLANATION" in report
    assert "Monday [Page 1]" in report
