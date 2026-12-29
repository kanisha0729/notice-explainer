"""Data schemas and shared constants for Notice Explainer 2.0."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional

NOT_SPECIFIED = "Not specified in the document."

MAX_FILE_SIZE_MB = 20
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_PDF_PAGES = 50
SARVAM_DOC_AI_MAX_PAGES = 20
MAX_ANALYSIS_CHARS = 30_000
MAX_MANUAL_CHARS = 15_000
MIN_DIGITAL_PAGE_CHARS = 30

ALLOWED_PDF_EXTENSIONS = (".pdf",)
ALLOWED_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")

DOCUMENT_TYPE_LABELS = {
    "manual_text": "Manually Entered Notice",
    "digital_pdf": "Digital PDF",
    "scanned_pdf": "Scanned PDF",
    "hybrid_pdf": "Hybrid PDF (Digital + Scanned Pages)",
    "image": "Photograph / Image",
}

LANGUAGE_CODES = {
    "Tamil": "ta-IN",
    "English": "en-IN",
}

OCR_LANGUAGE_OPTIONS = {
    "Auto-detect (Indic + English)": None,
    "Tamil (ta-IN)": "ta-IN",
    "English (en-IN)": "en-IN",
}

OCR_CONTENT_TYPES = {
    "Printed text": "printed",
    "Mixed (printed + handwritten)": "mixed",
    "Handwritten text": "handwritten",
}

BULBUL_V3_SPEAKERS = {
    "Default (Shubh)": "shubh",
    "Ritu": "ritu",
    "Priya": "priya",
    "Kavya": "kavya",
    "Rahul": "rahul",
    "Aditya": "aditya",
    "Neha": "neha",
    "Dev": "dev",
    "Ishita": "ishita",
    "Shreya": "shreya",
}


@dataclass
class PageResult:
    """Extraction outcome for a single document page or image."""

    page_number: int
    method: str  # "digital", "ocr", "manual", "failed", "empty"
    text: str = ""
    status: str = "ok"  # "ok", "warning", "failed", "empty"
    warning: str = ""

    @property
    def char_count(self) -> int:
        return len(self.text.strip())


@dataclass
class ExtractionResult:
    """Full result returned by the document extraction pipeline."""

    document_type: str  # key of DOCUMENT_TYPE_LABELS
    extraction_method: str
    filename: str
    text: str
    pages: List[PageResult] = field(default_factory=list)
    total_pages: int = 0
    processed_pages: int = 0
    failed_pages: List[int] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    truncated: bool = False
    image_quality: Optional[dict] = None
    ocr_used: bool = False

    @property
    def document_type_label(self) -> str:
        return DOCUMENT_TYPE_LABELS.get(self.document_type, self.document_type)

    @property
    def has_text(self) -> bool:
        return bool(self.text and self.text.strip())

    @property
    def status_level(self) -> str:
        if not self.has_text:
            return "error"
        if self.failed_pages or self.errors or self.warnings:
            return "warning"
        return "ok"


@dataclass
class ExtractedItem:
    """A single structured fact extracted from a document with optional provenance."""

    label: str
    value: str
    source_page: str = ""
    source_quote: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "label": self.label,
            "value": self.value,
            "source_page": self.source_page,
            "source_quote": self.source_quote,
        }


@dataclass
class StructuredNoticeInfo:
    """All 7 required smart extraction sections from Sarvam 105B."""

    document_summary: str = NOT_SPECIFIED
    important_dates: List[ExtractedItem] = field(default_factory=list)
    important_amounts: List[ExtractedItem] = field(default_factory=list)
    required_actions: List[ExtractedItem] = field(default_factory=list)
    eligibility_and_requirements: List[ExtractedItem] = field(default_factory=list)
    important_instructions: List[ExtractedItem] = field(default_factory=list)
    simple_explanation: str = NOT_SPECIFIED
    language: str = "English"
    raw_response: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "document_summary": self.document_summary,
            "important_dates": [i.to_dict() for i in self.important_dates],
            "important_amounts": [i.to_dict() for i in self.important_amounts],
            "required_actions": [i.to_dict() for i in self.required_actions],
            "eligibility_and_requirements": [
                i.to_dict() for i in self.eligibility_and_requirements
            ],
            "important_instructions": [
                i.to_dict() for i in self.important_instructions
            ],
            "simple_explanation": self.simple_explanation,
        }


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return str(value).strip()


def _is_not_specified_text(text: str) -> bool:
    lowered = text.strip().lower().rstrip(".")
    return lowered in {
        "",
        "none",
        "null",
        "n/a",
        "na",
        "not mentioned",
        "not specified",
        "not specified in the document",
        "not available",
        "unknown",
    }


def _normalize_items(
    raw_items: Any,
    default_label: str,
    value_keys: tuple[str, ...] = ("value", "action", "item", "instruction", "description", "text"),
) -> List[ExtractedItem]:
    """Normalize a JSON array of strings or dicts into ExtractedItem objects."""
    if not isinstance(raw_items, list):
        if isinstance(raw_items, str) and not _is_not_specified_text(raw_items):
            return [ExtractedItem(label=default_label, value=raw_items.strip())]
        return []

    items: List[ExtractedItem] = []
    for entry in raw_items:
        if isinstance(entry, str):
            cleaned = entry.strip()
            if not _is_not_specified_text(cleaned):
                items.append(ExtractedItem(label=default_label, value=cleaned))
        elif isinstance(entry, dict):
            label = _clean_text(entry.get("label") or entry.get("type") or entry.get("category")) or default_label
            value = ""
            for key in value_keys:
                candidate = _clean_text(entry.get(key))
                if candidate:
                    value = candidate
                    break
            if not value or _is_not_specified_text(value):
                continue
            source_page = _clean_text(entry.get("source_page") or entry.get("page"))
            source_quote = _clean_text(entry.get("source_quote") or entry.get("quote") or entry.get("evidence"))
            items.append(
                ExtractedItem(
                    label=label,
                    value=value,
                    source_page=source_page,
                    source_quote=source_quote,
                )
            )
    return items


def parse_structured_notice_payload(
    payload: dict[str, Any],
    language: str,
    raw_response: str = "",
) -> StructuredNoticeInfo:
    """Validate and normalize a parsed JSON dictionary into StructuredNoticeInfo."""
    summary = _clean_text(payload.get("document_summary"))
    if _is_not_specified_text(summary):
        summary = NOT_SPECIFIED

    simple = _clean_text(payload.get("simple_explanation"))
    if _is_not_specified_text(simple):
        simple = NOT_SPECIFIED

    return StructuredNoticeInfo(
        document_summary=summary,
        important_dates=_normalize_items(payload.get("important_dates"), "Date"),
        important_amounts=_normalize_items(payload.get("important_amounts"), "Amount"),
        required_actions=_normalize_items(payload.get("required_actions"), "Action"),
        eligibility_and_requirements=_normalize_items(
            payload.get("eligibility_and_requirements"), "Requirement"
        ),
        important_instructions=_normalize_items(
            payload.get("important_instructions"), "Instruction"
        ),
        simple_explanation=simple,
        language=language,
        raw_response=raw_response,
    )
