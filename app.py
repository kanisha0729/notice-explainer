"""Notice Explainer 2.0 — AI-powered multilingual document understanding platform.

Preserves the original warm, playful Tamil/English Notice Explainer identity while
adding PDF upload, image upload with OCR, automatic document classification & extraction,
and grounded 7-section smart information extraction powered by Sarvam AI.
"""

from __future__ import annotations

import html
import json
import os
from typing import List, Optional

import requests
import streamlit as st
from dotenv import load_dotenv

from document_processor import (
    DocumentValidationError,
    build_manual_extraction,
    preprocess_and_assess_image,
    process_image_upload,
    process_pdf_upload,
)
from sarvam_client import SarvamAPIError, SarvamClient
from schemas import (
    BULBUL_V3_SPEAKERS,
    LANGUAGE_CODES,
    MAX_ANALYSIS_CHARS,
    MAX_FILE_SIZE_MB,
    MAX_MANUAL_CHARS,
    MAX_PDF_PAGES,
    NOT_SPECIFIED,
    OCR_CONTENT_TYPES,
    OCR_LANGUAGE_OPTIONS,
    ExtractedItem,
    ExtractionResult,
    StructuredNoticeInfo,
)

load_dotenv()

API_KEY = os.getenv("SARVAM_API_KEY", "").strip()
LANGS = LANGUAGE_CODES  # Preserved name for compatibility

SECTIONS = [
    ("Home", "🏠 Home"),
    ("Paste Notice", "✍️ Paste Notice"),
    ("Upload PDF", "📄 Upload PDF"),
    ("Upload Image", "🖼️ Upload Image"),
    ("Document Summary", "📋 Document Summary"),
    ("Important Information", "⭐ Important Information"),
    ("Simple Explanation", "💡 Simple Explanation"),
    ("Listen to Explanation", "🔊 Listen to Explanation"),
]

SAMPLE = (
    "All students must pay the exam fee of Rs. 500 before 10 January "
    "at the college office. Bring your ID card."
)

STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Baloo+Thambi+2:wght@400;600;700;800&display=swap');

.stApp {
  background: #FFF6D8;
}
header[data-testid="stHeader"] {
  background: transparent;
}
.stApp, .stApp p, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp textarea, .stApp button, .stApp li, .stApp span {
  font-family: 'Baloo Thambi 2', sans-serif;
  color: #24265F;
}
.block-container {
  max-width: 980px;
  padding-top: 1.4rem;
  padding-bottom: 3rem;
}

/* Text areas & inputs */
.stApp textarea {
  background: #FFFFFF;
  caret-color: #24265F;
  font-size: 1.08rem !important;
  line-height: 1.6 !important;
  padding: 14px 16px !important;
}
.stApp textarea::placeholder {
  color: #6B6D99;
}
.stApp div[data-testid="stTextAreaRootElement"],
.stApp div[data-baseweb="textarea"] {
  border: 3px solid #2F3A8F;
  border-radius: 20px;
  background: #FFFFFF;
  box-shadow: 0 5px 0 #FFC93C;
  overflow: hidden;
}
.stApp div[data-testid="stTextAreaRootElement"] div[data-baseweb="textarea"],
.stApp div[data-baseweb="textarea"] div[data-baseweb="base-input"] {
  border: 0;
  box-shadow: none;
  background: #FFFFFF;
}

/* File uploader */
.stApp section[data-testid="stFileUploaderDropzone"] {
  background: #FFFFFF;
  border: 3px dashed #2F3A8F;
  border-radius: 22px;
  padding: 18px;
  box-shadow: 0 5px 0 #FFC93C;
}

/* Radio pills */
.stApp div[role="radiogroup"] label {
  background: #FFFFFF;
  border: 2px solid #24265F;
  border-radius: 30px;
  padding: 4px 18px;
  margin-right: 6px;
}
.stApp div[role="radiogroup"] label p {
  font-size: 1.05rem;
  font-weight: 700;
}

/* Labels */
.stApp label[data-testid="stWidgetLabel"] p {
  font-size: 1.15rem;
  font-weight: 800;
  color: #24265F;
}

/* Buttons */
.stApp .stButton button {
  background: #FFFFFF;
  border: 2.5px solid #24265F;
  border-radius: 30px;
  box-shadow: 0 3px 0 #24265F;
  transition: transform 0.08s ease;
  padding: 6px 16px;
}
.stApp .stButton button:hover {
  transform: translateY(-1px);
  background: #FFF0B3;
}
.stApp .stButton button p {
  font-size: 0.98rem;
  font-weight: 700;
  color: #24265F;
}
.stApp .stButton button[kind="primary"],
.stApp button[data-testid="stBaseButton-primary"] {
  background: #C93C1A !important;
  border: 2.5px solid #24265F !important;
  box-shadow: 0 4px 0 #24265F !important;
  padding: 8px 28px;
}
.stApp button[data-testid="stBaseButton-primary"] p {
  color: #FFFFFF !important;
  font-size: 1.1rem;
  font-weight: 800;
}
.stApp .stDownloadButton button {
  background: #12897B;
  border: 2.5px solid #24265F;
  border-radius: 30px;
  box-shadow: 0 3px 0 #24265F;
}
.stApp .stDownloadButton button p {
  color: #FFFFFF !important;
  font-weight: 700;
}

/* Custom cards */
.ne-card {
  background: #FFFFFF;
  border: 3px solid #24265F;
  border-radius: 22px;
  padding: 18px 22px;
  box-shadow: 0 6px 0 #FFC93C;
  margin-bottom: 16px;
}
.ne-card-teal {
  box-shadow: 0 6px 0 #12897B;
}
.ne-card-blue {
  box-shadow: 0 6px 0 #2F3A8F;
}
.ne-card-pink {
  box-shadow: 0 6px 0 #FF9BB0;
}
.ne-card-coral {
  box-shadow: 0 6px 0 #E4572E;
}
.ne-card-soft {
  background: #FFFDF4;
  border: 2px solid #24265F;
  border-radius: 18px;
  padding: 14px 18px;
  margin-bottom: 12px;
}
.ne-section-title {
  font-size: 1.55rem;
  font-weight: 800;
  color: #24265F;
  margin: 4px 0 8px 0;
}
.ne-card-heading {
  font-size: 1.2rem;
  font-weight: 800;
  color: #2F3A8F;
  margin: 0 0 8px 0;
}
.ne-body {
  font-size: 1.08rem;
  line-height: 1.65;
  color: #24265F;
  margin: 0;
}
.ne-explain-text {
  font-size: 1.24rem;
  line-height: 1.8;
  color: #24265F;
  margin: 0;
}
.ne-muted {
  font-size: 0.96rem;
  color: #535687;
  margin: 4px 0 0 0;
}
.ne-pill {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 999px;
  border: 2px solid #24265F;
  background: #FFF6D8;
  font-size: 0.86rem;
  font-weight: 700;
  margin: 0 6px 6px 0;
  color: #24265F;
}
.ne-pill-teal { background: #D7F5F0; }
.ne-pill-yellow { background: #FFEAA3; }
.ne-pill-pink { background: #FFE0E7; }
.ne-pill-blue { background: #DFE4FF; }
.ne-pill-red { background: #FFD8D0; }

.ne-item-row {
  background: #FFFBF0;
  border: 2px solid #E8DFC0;
  border-left: 6px solid #2F3A8F;
  border-radius: 14px;
  padding: 10px 14px;
  margin-bottom: 10px;
}
.ne-item-row.dates { border-left-color: #C93C1A; }
.ne-item-row.amounts { border-left-color: #12897B; }
.ne-item-row.actions { border-left-color: #2F3A8F; }
.ne-item-row.eligibility { border-left-color: #B07900; }
.ne-item-row.instructions { border-left-color: #C04A6E; }

.ne-item-label {
  font-size: 0.88rem;
  font-weight: 800;
  color: #535687;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
.ne-item-value {
  font-size: 1.08rem;
  font-weight: 700;
  color: #24265F;
  margin-top: 2px;
}
.ne-item-quote {
  font-size: 0.9rem;
  color: #5D608C;
  font-style: italic;
  margin-top: 4px;
}
.ne-not-specified {
  font-size: 1.02rem;
  color: #6B6D99;
  font-style: italic;
  padding: 8px 12px;
  background: #F9F5E7;
  border-radius: 12px;
  border: 1.5px dashed #B9B29A;
}
.ne-step-badge {
  display: inline-block;
  width: 28px;
  height: 28px;
  line-height: 24px;
  text-align: center;
  border-radius: 50%;
  background: #FFC93C;
  border: 2px solid #24265F;
  font-weight: 800;
  font-size: 0.92rem;
  margin-right: 6px;
}
.ne-privacy-note {
  background: #E8F6F4;
  border: 2px solid #12897B;
  border-radius: 16px;
  padding: 10px 16px;
  font-size: 0.94rem;
  color: #1A4E48;
  margin-top: 10px;
}
.ne-footer-divider {
  height: 2px;
  background: #E5DAB3;
  margin: 18px 0 12px 0;
  border-radius: 2px;
}
</style>
"""

BANNER = """<svg xmlns="http://www.w3.org/2000/svg" width="840" height="210" viewBox="0 0 840 210" font-family="sans-serif">
<rect width="840" height="210" rx="26" fill="#2F3A8F"/>
<circle cx="790" cy="36" r="76" fill="#FFC93C"/>
<circle cx="42" cy="202" r="64" fill="#12897B"/>
<rect x="38" y="28" width="66" height="26" rx="13" fill="#FF9BB0"/>
<text x="71" y="46" font-size="13" font-weight="bold" text-anchor="middle" fill="#24265F">V2.0</text>
<text x="38" y="96" font-size="42" font-weight="bold" fill="#FFFFFF">Notice Explainer</text>
<text x="38" y="132" font-size="19" fill="#FFF6D8">Paste text, upload a PDF, or snap a notice photo.</text>
<text x="38" y="160" font-size="19" fill="#FFF6D8">Get key facts, simple words, and audio in Tamil or English.</text>
<g stroke="#24265F" stroke-width="4" stroke-linecap="round">
<path d="M625 46h85l30 30v100q0 10-10 10H625q-10 0-10-10V56q0-10 10-10z" fill="#FFFFFF"/>
<path d="M710 46v30h30" fill="#FFC93C"/>
<path d="M635 151h80M635 168h55" fill="none"/>
<path d="M655 124q22 22 45 0" fill="#E4572E"/>
<path d="M615 131l-30-22M740 131l30-30" fill="none"/>
</g>
<circle cx="657" cy="103" r="8" fill="#24265F"/>
<circle cx="698" cy="103" r="8" fill="#24265F"/>
<circle cx="639" cy="122" r="8" fill="#FF9BB0"/>
<circle cx="718" cy="122" r="8" fill="#FF9BB0"/>
<rect x="748" y="50" width="68" height="40" rx="20" fill="#FF9BB0"/>
<text x="782" y="77" font-size="22" text-anchor="middle" fill="#24265F">அ A</text>
</svg>"""


def esc(text: str) -> str:
    """HTML-escape user/document content before rendering inside custom cards."""
    return html.escape(text or "")


def init_state() -> None:
    defaults = {
        "active_section": "Home",
        "language": "Tamil",
        "notice": "",
        "extraction_result": None,
        "verified_text": "",
        "analysis": None,
        "audio_bytes": None,
        "audio_meta": "",
        "last_image_preview": None,
        "last_image_quality": None,
        "last_image_name": "",
        "auto_audio": True,
        "tts_speaker": "Default (Shubh)",
        "tts_pace": 1.0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def go_to(section_name: str) -> None:
    st.session_state.active_section = section_name


def load_sample_and_open() -> None:
    st.session_state.notice = SAMPLE
    st.session_state.verified_text = SAMPLE
    st.session_state.extraction_result = build_manual_extraction(SAMPLE)
    st.session_state.active_section = "Paste Notice"


def build_client() -> SarvamClient:
    return SarvamClient(api_key=API_KEY)


def build_text_report(analysis: StructuredNoticeInfo, extraction: Optional[ExtractionResult]) -> str:
    lines: List[str] = [
        "NOTICE EXPLAINER 2.0 — DOCUMENT REPORT",
        "=" * 48,
        f"Language: {analysis.language}",
    ]
    if extraction:
        lines.append(f"Document Type: {extraction.document_type_label}")
        lines.append(f"Source File: {extraction.filename}")
        lines.append(f"Extraction Method: {extraction.extraction_method}")
        lines.append(f"Pages Processed: {extraction.processed_pages}/{extraction.total_pages}")
    lines.extend(["", "A. DOCUMENT SUMMARY", "-" * 24, analysis.document_summary, ""])

    sections = [
        ("B. IMPORTANT DATES", analysis.important_dates),
        ("C. IMPORTANT AMOUNTS", analysis.important_amounts),
        ("D. REQUIRED ACTIONS", analysis.required_actions),
        ("E. ELIGIBILITY AND REQUIREMENTS", analysis.eligibility_and_requirements),
        ("F. IMPORTANT INSTRUCTIONS", analysis.important_instructions),
    ]
    for title, items in sections:
        lines.append(title)
        lines.append("-" * 24)
        if not items:
            lines.append(NOT_SPECIFIED)
        else:
            for item in items:
                meta = f" [{item.source_page}]" if item.source_page else ""
                lines.append(f"- {item.label}: {item.value}{meta}")
                if item.source_quote:
                    lines.append(f'  Source: "{item.source_quote}"')
        lines.append("")

    lines.extend(
        [
            "G. SIMPLE EXPLANATION",
            "-" * 24,
            analysis.simple_explanation,
            "",
            "Disclaimer: AI-generated explanation. Always verify dates, amounts, and "
            "requirements against the original official document.",
        ]
    )
    return "\n".join(lines)


def run_analysis_pipeline(text_to_analyze: str, language: str) -> None:
    cleaned = (text_to_analyze or "").strip()
    if not cleaned:
        st.warning("Please enter or extract some document text before analyzing.")
        return
    if len(cleaned) > MAX_ANALYSIS_CHARS:
        st.warning(
            f"Text is {len(cleaned):,} characters long. Trimming to the first "
            f"{MAX_ANALYSIS_CHARS:,} characters for analysis."
        )
        cleaned = cleaned[:MAX_ANALYSIS_CHARS].rstrip()

    client = build_client()
    try:
        with st.spinner("Analyzing document and extracting key information with Sarvam 105B..."):
            analysis = client.extract_structured_info(cleaned, language)
        st.session_state.analysis = analysis
        st.session_state.verified_text = cleaned
        st.session_state.audio_bytes = None
        st.session_state.audio_meta = ""

        if st.session_state.auto_audio and analysis.simple_explanation != NOT_SPECIFIED:
            with st.spinner("Preparing audio explanation with Bulbul V3..."):
                speaker_id = BULBUL_V3_SPEAKERS.get(st.session_state.tts_speaker, "shubh")
                audio = client.speak(
                    analysis.simple_explanation,
                    LANGS[language],
                    speaker=speaker_id,
                    pace=st.session_state.tts_pace,
                )
                st.session_state.audio_bytes = audio
                st.session_state.audio_meta = (
                    f"{language} • {st.session_state.tts_speaker} • {st.session_state.tts_pace:.2f}×"
                )

        st.session_state.active_section = "Document Summary"
        st.rerun()
    except (SarvamAPIError, RuntimeError, requests.RequestException) as exc:
        st.error(str(exc))


def render_navigation() -> None:
    active = st.session_state.active_section
    row1 = st.columns(4, gap="small")
    for col, (key, label) in zip(row1, SECTIONS[:4]):
        btn_type = "primary" if active == key else "secondary"
        col.button(label, key=f"nav_{key}", type=btn_type, width="stretch", on_click=go_to, args=(key,))

    row2 = st.columns(4, gap="small")
    for col, (key, label) in zip(row2, SECTIONS[4:]):
        btn_type = "primary" if active == key else "secondary"
        col.button(label, key=f"nav_{key}", type=btn_type, width="stretch", on_click=go_to, args=(key,))


def render_extraction_status(result: ExtractionResult) -> None:
    status_pill_cls = {
        "ok": "ne-pill-teal",
        "warning": "ne-pill-yellow",
        "error": "ne-pill-red",
    }.get(result.status_level, "ne-pill-blue")

    status_text = {
        "ok": "Extraction Successful",
        "warning": "Extracted With Warnings",
        "error": "Extraction Needs Attention",
    }.get(result.status_level, "Status")

    st.markdown(
        f"""
        <div class="ne-card-soft">
          <span class="ne-pill {status_pill_cls}">{esc(status_text)}</span>
          <span class="ne-pill ne-pill-blue">Type: {esc(result.document_type_label)}</span>
          <span class="ne-pill ne-pill-pink">Method: {esc(result.extraction_method)}</span>
          <span class="ne-pill ne-pill-yellow">Pages: {result.processed_pages}/{result.total_pages}</span>
          <span class="ne-pill">Characters: {len(result.text):,}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for err in result.errors:
        st.error(err)
    for warn in result.warnings:
        st.warning(warn)

    if result.pages and len(result.pages) > 1:
        with st.expander(f"View page-by-page extraction status ({len(result.pages)} pages)"):
            for page in result.pages:
                badge = "✅" if page.status == "ok" else ("⚠️" if page.status in ("warning", "empty") else "❌")
                extra = f" — {page.warning}" if page.warning else ""
                st.markdown(
                    f"**{badge} Page {page.page_number}** · `{page.method}` · "
                    f"{page.char_count:,} chars{esc(extra)}"
                )


def render_info_items_card(
    title: str,
    icon: str,
    items: List[ExtractedItem],
    row_class: str,
    card_class: str = "",
) -> None:
    if not items:
        body_html = f'<div class="ne-not-specified">{esc(NOT_SPECIFIED)}</div>'
    else:
        rows = []
        for item in items:
            page_badge = (
                f'<span class="ne-pill ne-pill-blue" style="float:right;margin:0 0 0 8px;">{esc(item.source_page)}</span>'
                if item.source_page
                else ""
            )
            quote_html = (
                f'<div class="ne-item-quote">"{esc(item.source_quote)}"</div>'
                if item.source_quote
                else ""
            )
            rows.append(
                f"""
                <div class="ne-item-row {esc(row_class)}">
                  {page_badge}
                  <div class="ne-item-label">{esc(item.label)}</div>
                  <div class="ne-item-value">{esc(item.value)}</div>
                  {quote_html}
                </div>
                """
            )
        body_html = "".join(rows)

    st.markdown(
        f"""
        <div class="ne-card {esc(card_class)}">
          <div class="ne-card-heading">{esc(icon)} {esc(title)}</div>
          {body_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_analysis_quick_nav() -> None:
    c1, c2, c3, c4 = st.columns(4)
    c1.button("📋 Summary", on_click=go_to, args=("Document Summary",), width="stretch")
    c2.button("⭐ Key Info", on_click=go_to, args=("Important Information",), width="stretch")
    c3.button("💡 Explanation", on_click=go_to, args=("Simple Explanation",), width="stretch")
    c4.button("🔊 Audio", on_click=go_to, args=("Listen to Explanation",), width="stretch")


def render_home() -> None:
    st.markdown(
        """
        <div class="ne-card">
          <div class="ne-section-title">Welcome to Notice Explainer 2.0 👋</div>
          <p class="ne-body">
            Turn confusing college circulars, fee notices, exam announcements, bills, and
            official letters into clear summaries, structured facts, and natural spoken audio
            in <strong>Tamil</strong> or <strong>English</strong>.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3, gap="medium")
    with col1:
        st.markdown(
            """
            <div class="ne-card ne-card-blue" style="min-height:175px;">
              <div class="ne-card-heading">✍️ Paste Notice</div>
              <p class="ne-muted">Type or paste any notice text directly and get an instant explanation and audio.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.button("Open Paste Notice", on_click=go_to, args=("Paste Notice",), width="stretch")

    with col2:
        st.markdown(
            """
            <div class="ne-card ne-card-teal" style="min-height:175px;">
              <div class="ne-card-heading">📄 Upload PDF</div>
              <p class="ne-muted">Upload digital, multi-page, or scanned PDFs. Scanned pages are automatically processed via OCR.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.button("Open Upload PDF", on_click=go_to, args=("Upload PDF",), width="stretch")

    with col3:
        st.markdown(
            """
            <div class="ne-card ne-card-pink" style="min-height:175px;">
              <div class="ne-card-heading">🖼️ Upload Image</div>
              <p class="ne-muted">Upload a photo of a printed notice (PNG, JPG, JPEG). Preview, OCR, and edit before explaining.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.button("Open Upload Image", on_click=go_to, args=("Upload Image",), width="stretch")

    st.markdown(
        """
        <div class="ne-card ne-card-coral">
          <div class="ne-card-heading">How It Works</div>
          <p class="ne-body"><span class="ne-step-badge">1</span>Choose Paste Notice, Upload PDF, or Upload Image.</p>
          <p class="ne-body"><span class="ne-step-badge">2</span>Verify or edit the extracted text so every date, amount, and name is right.</p>
          <p class="ne-body"><span class="ne-step-badge">3</span>Select Tamil or English and run Sarvam 105B smart extraction.</p>
          <p class="ne-body"><span class="ne-step-badge">4</span>Review the summary, key facts, simple explanation, and listen via Bulbul V3.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c_sample, c_info = st.columns([1, 2])
    with c_sample:
        st.button("Try a sample notice", on_click=load_sample_and_open, type="primary", width="stretch")
    with c_info:
        st.markdown(
            """
            <div class="ne-privacy-note" style="margin-top:0;">
              <strong>Privacy & Processing Notice:</strong> When you extract scanned PDFs/images or
              run explanation & audio, the relevant content is sent to Sarvam AI APIs
              (<code>api.sarvam.ai</code>). Nothing is saved permanently on disk — temporary files are deleted automatically.
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_language_and_analyze_controls(text_value: str, context_key: str) -> None:
    language = st.radio(
        "Explain in",
        list(LANGS.keys()),
        index=list(LANGS.keys()).index(st.session_state.language),
        horizontal=True,
        key=f"lang_{context_key}",
    )
    st.session_state.language = language

    col_opt, col_btn = st.columns([2, 1])
    with col_opt:
        st.session_state.auto_audio = st.checkbox(
            "Also generate Bulbul V3 audio automatically",
            value=st.session_state.auto_audio,
            key=f"auto_audio_{context_key}",
        )
    with col_btn:
        if st.button("Explain & Extract Info", type="primary", key=f"analyze_{context_key}", width="stretch"):
            st.session_state.extraction_result = (
                st.session_state.extraction_result
                if context_key != "manual"
                else build_manual_extraction(text_value)
            )
            run_analysis_pipeline(text_value, language)


def render_paste_notice() -> None:
    st.markdown(
        """
        <div class="ne-card ne-card-blue">
          <div class="ne-section-title">✍️ Paste Notice</div>
          <p class="ne-muted">Enter or paste any official notice in English or Tamil (up to 15,000 characters).</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    def _use_sample() -> None:
        st.session_state.notice = SAMPLE
        st.session_state.verified_text = SAMPLE
        st.session_state.extraction_result = build_manual_extraction(SAMPLE)

    notice = st.text_area(
        "Paste the notice",
        height=200,
        max_chars=MAX_MANUAL_CHARS,
        key="notice",
        placeholder="Example: a fee, exam, scholarship, or electricity notice",
    )
    c1, c2 = st.columns([1, 2])
    with c1:
        st.button("Try a sample notice", on_click=_use_sample, key="sample_btn_paste", width="stretch")
    with c2:
        st.caption(f"{len(notice):,} / {MAX_MANUAL_CHARS:,} characters")

    render_language_and_analyze_controls(notice, context_key="manual")


def render_upload_pdf() -> None:
    st.markdown(
        f"""
        <div class="ne-card ne-card-teal">
          <div class="ne-section-title">📄 Upload PDF</div>
          <p class="ne-muted">
            Supports digital PDFs, multi-page PDFs (up to {MAX_PDF_PAGES} pages, {MAX_FILE_SIZE_MB} MB),
            and scanned PDFs. Digital text is extracted directly; scanned pages are routed to Sarvam Document AI OCR.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    uploaded = st.file_uploader(
        "Choose a PDF document",
        type=["pdf"],
        key="pdf_uploader",
        help=f"Maximum {MAX_FILE_SIZE_MB} MB and {MAX_PDF_PAGES} pages.",
    )

    col_lang, col_type, col_force = st.columns([1.3, 1.3, 1.1])
    with col_lang:
        ocr_lang_label = st.selectbox("OCR language hint (for scans)", list(OCR_LANGUAGE_OPTIONS.keys()), key="pdf_ocr_lang")
    with col_type:
        ocr_type_label = st.selectbox("Document text type", list(OCR_CONTENT_TYPES.keys()), key="pdf_ocr_type")
    with col_force:
        st.write("")
        force_ocr = st.checkbox("Force OCR on all pages", value=False, key="pdf_force_ocr", help="Helpful if a digital PDF uses broken or legacy Tamil fonts.")

    st.markdown(
        """
        <div class="ne-privacy-note">
          Digital PDFs are read locally with PyMuPDF. If a PDF contains scanned pages (or Force OCR is enabled),
          only those pages are uploaded to <strong>Sarvam Document AI</strong> (<code>api.sarvam.ai</code>) for OCR.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if uploaded is not None:
        st.caption(f"Selected: **{uploaded.name}** ({uploaded.size / 1024:.1f} KB)")
        if st.button("Extract Text from PDF", type="primary", key="extract_pdf_btn"):
            status_box = st.status("Starting PDF extraction...", expanded=True)
            try:
                file_bytes = uploaded.getvalue()
                result = process_pdf_upload(
                    file_bytes=file_bytes,
                    filename=uploaded.name,
                    sarvam_client=build_client(),
                    ocr_language=OCR_LANGUAGE_OPTIONS[ocr_lang_label],
                    ocr_content_type=OCR_CONTENT_TYPES[ocr_type_label],
                    force_ocr=force_ocr,
                    on_status=lambda msg: status_box.write(msg),
                )
                st.session_state.extraction_result = result
                st.session_state.verified_text = result.text
                st.session_state.pop("pdf_verified_editor", None)
                if result.has_text:
                    status_box.update(label="PDF text extraction complete!", state="complete")
                else:
                    status_box.update(label="PDF processed — no readable text extracted.", state="error")
            except DocumentValidationError as exc:
                status_box.update(label="Invalid PDF file", state="error")
                st.error(str(exc))
            except Exception as exc:
                status_box.update(label="Extraction failed", state="error")
                st.error(f"Unexpected error while processing PDF: {exc}")

    current = st.session_state.extraction_result
    if current and current.document_type in ("digital_pdf", "scanned_pdf", "hybrid_pdf"):
        st.markdown('<div class="ne-footer-divider"></div>', unsafe_allow_html=True)
        render_extraction_status(current)
        if current.has_text:
            verified = st.text_area(
                "Verify or edit extracted text before analyzing",
                value=st.session_state.verified_text,
                height=240,
                max_chars=MAX_ANALYSIS_CHARS,
                key="pdf_verified_editor",
            )
            st.session_state.verified_text = verified
            render_language_and_analyze_controls(verified, context_key="pdf")


def render_upload_image() -> None:
    st.markdown(
        f"""
        <div class="ne-card ne-card-pink">
          <div class="ne-section-title">🖼️ Upload Image</div>
          <p class="ne-muted">
            Upload a photo or scan of a printed notice (PNG, JPG, JPEG — max {MAX_FILE_SIZE_MB} MB).
            EXIF rotation is corrected automatically, and you can edit OCR text before explaining.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    uploaded = st.file_uploader(
        "Choose a notice image",
        type=["png", "jpg", "jpeg"],
        key="image_uploader",
        help="For best OCR accuracy, take a bright, sharp, straight-on photo.",
    )

    col_lang, col_type = st.columns(2)
    with col_lang:
        ocr_lang_label = st.selectbox("OCR language hint", list(OCR_LANGUAGE_OPTIONS.keys()), key="img_ocr_lang")
    with col_type:
        ocr_type_label = st.selectbox("Notice text type", list(OCR_CONTENT_TYPES.keys()), key="img_ocr_type")

    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        file_token = f"{uploaded.name}:{len(raw_bytes)}"
        if st.session_state.last_image_name != file_token:
            try:
                preview_bytes, quality = preprocess_and_assess_image(raw_bytes, uploaded.name)
                st.session_state.last_image_preview = preview_bytes
                st.session_state.last_image_quality = quality
                st.session_state.last_image_name = file_token
            except DocumentValidationError as exc:
                st.session_state.last_image_preview = None
                st.session_state.last_image_quality = None
                st.session_state.last_image_name = ""
                st.error(str(exc))
                return

        if st.session_state.last_image_preview:
            col_prev, col_meta = st.columns([1.4, 1])
            with col_prev:
                st.image(st.session_state.last_image_preview, caption=f"Preview (auto-oriented): {uploaded.name}", width="stretch")
            with col_meta:
                q = st.session_state.last_image_quality or {}
                st.markdown(
                    f"""
                    <div class="ne-card-soft">
                      <div class="ne-card-heading" style="font-size:1.05rem;">Image Check</div>
                      <p class="ne-muted"><strong>Resolution:</strong> {q.get('original_width', 0)} × {q.get('original_height', 0)} px</p>
                      <p class="ne-muted"><strong>Brightness:</strong> {q.get('brightness', 0)} / 255</p>
                      <p class="ne-muted"><strong>Contrast:</strong> {q.get('contrast', 0)}</p>
                      <p class="ne-muted"><strong>Sharpness:</strong> {q.get('sharpness_score', 0)}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if q.get("is_poor_quality"):
                    for w in q.get("warnings", []):
                        st.warning(w)
                else:
                    st.success("Image looks clear and readable for OCR.")

        st.markdown(
            """
            <div class="ne-privacy-note">
              Clicking below sends this oriented image to <strong>Sarvam Document AI</strong>
              (<code>api.sarvam.ai</code>) for OCR text extraction.
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("Extract Text with OCR", type="primary", key="extract_img_btn"):
            status_box = st.status("Running image OCR...", expanded=True)
            try:
                result = process_image_upload(
                    file_bytes=raw_bytes,
                    filename=uploaded.name,
                    sarvam_client=build_client(),
                    ocr_language=OCR_LANGUAGE_OPTIONS[ocr_lang_label],
                    ocr_content_type=OCR_CONTENT_TYPES[ocr_type_label],
                    on_status=lambda msg: status_box.write(msg),
                )
                st.session_state.extraction_result = result
                st.session_state.verified_text = result.text
                st.session_state.pop("img_verified_editor", None)
                if result.has_text:
                    status_box.update(label="Image OCR complete! Please verify the text below.", state="complete")
                else:
                    status_box.update(label="OCR could not extract readable text.", state="error")
            except DocumentValidationError as exc:
                status_box.update(label="Invalid image file", state="error")
                st.error(str(exc))
            except Exception as exc:
                status_box.update(label="OCR failed", state="error")
                st.error(f"Unexpected error while processing image: {exc}")

    current = st.session_state.extraction_result
    if current and current.document_type == "image":
        st.markdown('<div class="ne-footer-divider"></div>', unsafe_allow_html=True)
        render_extraction_status(current)
        if current.has_text:
            verified = st.text_area(
                "Verify or correct OCR text before explaining",
                value=st.session_state.verified_text,
                height=220,
                max_chars=MAX_ANALYSIS_CHARS,
                key="img_verified_editor",
            )
            st.session_state.verified_text = verified
            render_language_and_analyze_controls(verified, context_key="image")


def render_no_analysis_state(section_title: str) -> None:
    st.markdown(
        f"""
        <div class="ne-card">
          <div class="ne-section-title">{esc(section_title)}</div>
          <p class="ne-body">No document has been analyzed yet.</p>
          <p class="ne-muted">Start by pasting a notice, uploading a PDF, or uploading an image.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3 = st.columns(3)
    c1.button("✍️ Paste Notice", on_click=go_to, args=("Paste Notice",), width="stretch")
    c2.button("📄 Upload PDF", on_click=go_to, args=("Upload PDF",), width="stretch")
    c3.button("🖼️ Upload Image", on_click=go_to, args=("Upload Image",), width="stretch")


def render_document_summary() -> None:
    analysis: Optional[StructuredNoticeInfo] = st.session_state.analysis
    if not analysis:
        render_no_analysis_state("📋 Document Summary")
        return

    extraction: Optional[ExtractionResult] = st.session_state.extraction_result
    st.markdown(
        f"""
        <div class="ne-card ne-card-blue">
          <div class="ne-section-title">📋 A. Document Summary</div>
          <p class="ne-explain-text">{esc(analysis.document_summary)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if extraction:
        st.markdown(
            f"""
            <div class="ne-card-soft">
              <span class="ne-pill ne-pill-blue">Document: {esc(extraction.document_type_label)}</span>
              <span class="ne-pill ne-pill-teal">Method: {esc(extraction.extraction_method)}</span>
              <span class="ne-pill ne-pill-yellow">Pages: {extraction.processed_pages}/{extraction.total_pages}</span>
              <span class="ne-pill ne-pill-pink">Language: {esc(analysis.language)}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for w in extraction.warnings:
            st.warning(w)
        if extraction.failed_pages:
            st.error(
                f"Pages that could not be processed: {', '.join(str(p) for p in extraction.failed_pages)}"
            )

    c1, c2, c3 = st.columns(3)
    c1.metric("Important Dates", len(analysis.important_dates))
    c2.metric("Important Amounts", len(analysis.important_amounts))
    c3.metric("Required Actions", len(analysis.required_actions))

    st.caption("AI can make mistakes. Always verify dates, amounts, and requirements against the original document.")
    render_analysis_quick_nav()


def render_important_information() -> None:
    analysis: Optional[StructuredNoticeInfo] = st.session_state.analysis
    if not analysis:
        render_no_analysis_state("⭐ Important Information")
        return

    st.markdown(
        """
        <div class="ne-section-title">⭐ Important Information</div>
        <p class="ne-muted" style="margin-bottom:14px;">
          Grounded directly in your document. Missing categories are explicitly marked
          <em>"Not specified in the document."</em>
        </p>
        """,
        unsafe_allow_html=True,
    )

    col_left, col_right = st.columns(2, gap="medium")
    with col_left:
        render_info_items_card("B. Important Dates", "📅", analysis.important_dates, "dates", "ne-card-coral")
    with col_right:
        render_info_items_card("C. Important Amounts", "💰", analysis.important_amounts, "amounts", "ne-card-teal")

    render_info_items_card("D. Required Actions", "✅", analysis.required_actions, "actions", "ne-card-blue")
    render_info_items_card("E. Eligibility & Requirements", "🧾", analysis.eligibility_and_requirements, "eligibility", "")
    render_info_items_card("F. Important Instructions & Warnings", "⚠️", analysis.important_instructions, "instructions", "ne-card-pink")

    st.caption("AI can make mistakes. Check exact wording against the original document.")
    render_analysis_quick_nav()


def render_simple_explanation() -> None:
    analysis: Optional[StructuredNoticeInfo] = st.session_state.analysis
    if not analysis:
        render_no_analysis_state("💡 Simple Explanation")
        return

    st.markdown(
        f"""
        <div class="ne-card ne-card-teal">
          <span class="ne-pill ne-pill-pink">{esc(analysis.language)}</span>
          <div class="ne-section-title">💡 G. Simple Explanation</div>
          <p class="ne-explain-text">{esc(analysis.simple_explanation)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption("AI can make mistakes. Check dates and amounts against the original.")

    extraction: Optional[ExtractionResult] = st.session_state.extraction_result
    report_txt = build_text_report(analysis, extraction)
    report_json = json.dumps(analysis.to_dict(), ensure_ascii=False, indent=2)

    col_d1, col_d2 = st.columns(2)
    with col_d1:
        st.download_button(
            "Download Report (.txt)",
            data=report_txt.encode("utf-8"),
            file_name="notice_explainer_report.txt",
            mime="text/plain",
            width="stretch",
        )
    with col_d2:
        st.download_button(
            "Download Structured Data (.json)",
            data=report_json.encode("utf-8"),
            file_name="notice_explainer_data.json",
            mime="application/json",
            width="stretch",
        )

    if st.session_state.verified_text:
        with st.expander("Compare with original verified document text"):
            st.text(st.session_state.verified_text)

    render_analysis_quick_nav()


def render_listen_to_explanation() -> None:
    analysis: Optional[StructuredNoticeInfo] = st.session_state.analysis
    if not analysis:
        render_no_analysis_state("🔊 Listen to Explanation")
        return

    st.markdown(
        """
        <div class="ne-card ne-card-pink">
          <div class="ne-section-title">🔊 Listen to Explanation</div>
          <p class="ne-muted">Powered by Sarvam AI <strong>Bulbul V3</strong> text-to-speech.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    source_choice = st.radio(
        "What should be read aloud?",
        ["Simple explanation", "Document summary", "Summary + simple explanation"],
        horizontal=True,
        key="tts_source_choice",
    )

    c_speaker, c_pace = st.columns(2)
    with c_speaker:
        speaker_names = list(BULBUL_V3_SPEAKERS.keys())
        speaker_label = st.selectbox(
            "Voice",
            speaker_names,
            index=speaker_names.index(st.session_state.tts_speaker),
            key="tts_speaker_select",
        )
        st.session_state.tts_speaker = speaker_label
    with c_pace:
        pace = st.slider(
            "Speaking speed",
            min_value=0.75,
            max_value=1.50,
            value=float(st.session_state.tts_pace),
            step=0.05,
            key="tts_pace_slider",
        )
        st.session_state.tts_pace = pace

    if source_choice == "Simple explanation":
        tts_text = analysis.simple_explanation
    elif source_choice == "Document summary":
        tts_text = analysis.document_summary
    else:
        tts_text = f"{analysis.document_summary}\n\n{analysis.simple_explanation}"

    if st.button("Generate Audio with Bulbul V3", type="primary", key="generate_audio_btn"):
        if not tts_text or tts_text.strip() == NOT_SPECIFIED:
            st.warning("No text is available to convert to audio.")
        else:
            try:
                with st.spinner("Generating natural audio with Bulbul V3..."):
                    audio_bytes = build_client().speak(
                        tts_text,
                        LANGS[analysis.language],
                        speaker=BULBUL_V3_SPEAKERS[speaker_label],
                        pace=pace,
                    )
                st.session_state.audio_bytes = audio_bytes
                st.session_state.audio_meta = f"{analysis.language} • {speaker_label} • {pace:.2f}× • {source_choice}"
                st.success("Audio is ready!")
            except (SarvamAPIError, RuntimeError, requests.RequestException) as exc:
                st.error(str(exc))

    if st.session_state.audio_bytes:
        meta_line = (
            f'<p class="ne-muted">Ready to play: <strong>{esc(st.session_state.audio_meta)}</strong></p>'
            if st.session_state.audio_meta
            else ""
        )
        st.markdown(
            f'<div class="ne-card-soft">{meta_line}</div>',
            unsafe_allow_html=True,
        )
        st.audio(st.session_state.audio_bytes, format="audio/wav")
        st.download_button(
            "Download Audio (.wav)",
            data=st.session_state.audio_bytes,
            file_name="notice_explanation.wav",
            mime="audio/wav",
        )
    else:
        st.info("Click 'Generate Audio with Bulbul V3' above to create spoken audio.")

    render_analysis_quick_nav()


def main() -> None:
    st.set_page_config(
        page_title="Notice Explainer 2.0",
        page_icon="📄",
        layout="centered",
    )
    st.markdown(STYLE, unsafe_allow_html=True)
    init_state()

    st.image(BANNER, width="stretch")

    if not API_KEY:
        st.error("SARVAM_API_KEY is missing. Add it to your .env file and restart the app.")
        st.stop()

    render_navigation()
    st.markdown('<div class="ne-footer-divider"></div>', unsafe_allow_html=True)

    active = st.session_state.active_section
    if active == "Home":
        render_home()
    elif active == "Paste Notice":
        render_paste_notice()
    elif active == "Upload PDF":
        render_upload_pdf()
    elif active == "Upload Image":
        render_upload_image()
    elif active == "Document Summary":
        render_document_summary()
    elif active == "Important Information":
        render_important_information()
    elif active == "Simple Explanation":
        render_simple_explanation()
    elif active == "Listen to Explanation":
        render_listen_to_explanation()


if __name__ == "__main__":
    main()
