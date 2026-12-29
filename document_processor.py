"""Document validation, PDF detection/extraction, image preprocessing, and OCR pipeline."""

from __future__ import annotations

import io
import os
import re
import tempfile
from typing import Callable, List, Optional, Tuple

import pymupdf
from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

from sarvam_client import SarvamAPIError, SarvamClient
from schemas import (
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_PDF_EXTENSIONS,
    MAX_ANALYSIS_CHARS,
    MAX_FILE_SIZE_BYTES,
    MAX_FILE_SIZE_MB,
    MAX_PDF_PAGES,
    MIN_DIGITAL_PAGE_CHARS,
    SARVAM_DOC_AI_MAX_PAGES,
    ExtractionResult,
    PageResult,
)


class DocumentValidationError(ValueError):
    """Raised when an uploaded file fails type, size, or integrity validation."""


def _count_readable_chars(text: str) -> int:
    """Count meaningful alphanumeric and Indic script characters in extracted text."""
    return len(re.findall(r"[\w\u0B80-\u0BFF\u0900-\u0D7F]", text or ""))


def _safe_filename(filename: str, fallback: str = "document") -> str:
    """Strip directory traversal and unsafe characters from an uploaded filename."""
    base = os.path.basename(filename or fallback).strip()
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base)
    return cleaned or fallback


def validate_file_upload(
    file_bytes: bytes,
    filename: str,
    allowed_extensions: Tuple[str, ...],
    max_size_bytes: int = MAX_FILE_SIZE_BYTES,
) -> str:
    """Validate uploaded file extension, non-empty content, and size cap."""
    safe_name = _safe_filename(filename)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in allowed_extensions:
        expected = ", ".join(e.upper().lstrip(".") for e in allowed_extensions)
        raise DocumentValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Please upload: {expected}."
        )
    if not file_bytes:
        raise DocumentValidationError(
            "The uploaded file is empty (0 bytes). Please upload a valid document."
        )
    if len(file_bytes) > max_size_bytes:
        size_mb = len(file_bytes) / (1024 * 1024)
        raise DocumentValidationError(
            f"File is too large ({size_mb:.1f} MB). Maximum allowed size is {MAX_FILE_SIZE_MB} MB."
        )
    return safe_name


def format_pages_text(pages: List[PageResult], include_headers: bool = True) -> str:
    """Combine extracted page text in order, preserving page provenance labels."""
    if not pages:
        return ""
    valid_pages = [p for p in pages if p.text.strip()]
    if not valid_pages:
        return ""
    if not include_headers or len(pages) == 1:
        return "\n\n".join(p.text.strip() for p in valid_pages).strip()

    sections = [
        f"--- Page {p.page_number} ---\n{p.text.strip()}"
        for p in valid_pages
    ]
    return "\n\n".join(sections).strip()


def apply_length_limit(text: str, max_chars: int = MAX_ANALYSIS_CHARS) -> Tuple[str, bool]:
    """Check length against analysis cap; returns (text, was_truncated)."""
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars].rstrip(), True


def build_manual_extraction(text: str) -> ExtractionResult:
    """Wrap manually entered text in a uniform ExtractionResult."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ExtractionResult(
            document_type="manual_text",
            extraction_method="Manual Text Input",
            filename="manual_input.txt",
            text="",
            pages=[],
            total_pages=0,
            processed_pages=0,
            errors=["Please paste or enter notice text first."],
        )

    truncated_text, truncated = apply_length_limit(cleaned)
    warnings: List[str] = []
    if truncated:
        warnings.append(
            f"Input text exceeds {MAX_ANALYSIS_CHARS:,} characters and was trimmed for analysis."
        )

    page = PageResult(
        page_number=1,
        method="manual",
        text=truncated_text,
        status="warning" if truncated else "ok",
    )
    return ExtractionResult(
        document_type="manual_text",
        extraction_method="Manual Text Input",
        filename="manual_input.txt",
        text=truncated_text,
        pages=[page],
        total_pages=1,
        processed_pages=1,
        warnings=warnings,
        truncated=truncated,
    )


def _extract_sub_pdf_bytes(doc: pymupdf.Document, page_indices: List[int]) -> bytes:
    """Create an in-memory PDF containing only the given 0-based page indices."""
    sub_doc = pymupdf.open()
    try:
        for idx in page_indices:
            sub_doc.insert_pdf(doc, from_page=idx, to_page=idx)
        return sub_doc.tobytes(garbage=3, deflate=True)
    finally:
        sub_doc.close()


def _write_temp_and_verify_pdf(file_bytes: bytes) -> str:
    """Safely write uploaded PDF bytes to a temp file and return its path."""
    fd, temp_path = tempfile.mkstemp(prefix="notice_pdf_", suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(file_bytes)
        return temp_path
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def process_pdf_upload(
    file_bytes: bytes,
    filename: str,
    sarvam_client: Optional[SarvamClient] = None,
    ocr_language: Optional[str] = None,
    ocr_content_type: str = "printed",
    force_ocr: bool = False,
    on_status: Optional[Callable[[str], None]] = None,
) -> ExtractionResult:
    """Detect digital vs scanned PDF and extract text preserving page order.

    Never silently drops unreadable or failed pages — every page produces a PageResult.
    """
    safe_name = validate_file_upload(file_bytes, filename, ALLOWED_PDF_EXTENSIONS)

    if not file_bytes.lstrip()[:5].startswith(b"%PDF-"):
        raise DocumentValidationError(
            "This file does not appear to be a valid PDF document (missing PDF header)."
        )

    temp_path = _write_temp_and_verify_pdf(file_bytes)
    doc: Optional[pymupdf.Document] = None
    try:
        try:
            doc = pymupdf.open(temp_path)
        except Exception as exc:
            raise DocumentValidationError(
                "Could not open the PDF file. It may be corrupted or damaged."
            ) from exc

        if doc.needs_pass:
            raise DocumentValidationError(
                "This PDF is password-protected. Please unlock it before uploading."
            )

        total_pages = len(doc)
        if total_pages == 0:
            return ExtractionResult(
                document_type="digital_pdf",
                extraction_method="PyMuPDF Direct Extraction",
                filename=safe_name,
                text="",
                total_pages=0,
                processed_pages=0,
                errors=["The uploaded PDF contains 0 pages."],
            )

        if total_pages > MAX_PDF_PAGES:
            raise DocumentValidationError(
                f"This PDF has {total_pages} pages, exceeding the limit of {MAX_PDF_PAGES} pages. "
                "Please upload a smaller excerpt containing the relevant notice pages."
            )

        page_results: List[PageResult] = []
        scanned_indices: List[int] = []
        digital_count = 0
        warnings: List[str] = []
        errors: List[str] = []

        if on_status:
            on_status(f"Inspecting {total_pages} page(s) in {safe_name}...")

        for idx in range(total_pages):
            page_num = idx + 1
            try:
                page = doc[idx]
                raw_text = "" if force_ocr else page.get_text("text", sort=True)
                raw_text = (raw_text or "").strip()
                readable_count = _count_readable_chars(raw_text)
                has_images = bool(page.get_images(full=False))

                if not force_ocr and readable_count >= MIN_DIGITAL_PAGE_CHARS:
                    page_results.append(
                        PageResult(
                            page_number=page_num,
                            method="digital",
                            text=raw_text,
                            status="ok",
                        )
                    )
                    digital_count += 1
                elif force_ocr or has_images or readable_count == 0:
                    if not force_ocr and readable_count > 0:
                        # Keep partial digital text as fallback in case OCR fails
                        page_results.append(
                            PageResult(
                                page_number=page_num,
                                method="digital",
                                text=raw_text,
                                status="warning",
                                warning="Very little embedded text found; queued for OCR.",
                            )
                        )
                    else:
                        page_results.append(
                            PageResult(
                                page_number=page_num,
                                method="empty" if (not has_images and not force_ocr) else "pending_ocr",
                                text="",
                                status="empty" if (not has_images and not force_ocr) else "warning",
                                warning="" if has_images or force_ocr else "Page appears blank (no text or images).",
                            )
                        )
                    if has_images or force_ocr or readable_count > 0:
                        scanned_indices.append(idx)
                else:
                    page_results.append(
                        PageResult(
                            page_number=page_num,
                            method="digital",
                            text=raw_text,
                            status="warning",
                            warning="Short text extracted from this page.",
                        )
                    )
                    digital_count += 1
            except Exception as exc:
                msg = f"Page {page_num} could not be read: {exc}"
                page_results.append(
                    PageResult(
                        page_number=page_num,
                        method="failed",
                        text="",
                        status="failed",
                        warning=msg,
                    )
                )
                errors.append(msg)

        # Classify PDF type
        if force_ocr or (digital_count == 0 and scanned_indices):
            doc_type = "scanned_pdf"
        elif digital_count > 0 and scanned_indices:
            doc_type = "hybrid_pdf"
        else:
            doc_type = "digital_pdf"

        ocr_used = False
        if scanned_indices:
            if sarvam_client is None or not sarvam_client.api_key:
                msg = (
                    f"{len(scanned_indices)} page(s) appear to be scanned/image-based "
                    f"({', '.join(str(i + 1) for i in scanned_indices)}), "
                    "but SARVAM_API_KEY is not configured for Sarvam Document AI OCR."
                )
                warnings.append(msg)
                for idx in scanned_indices:
                    pr = page_results[idx]
                    if not pr.text:
                        pr.method = "failed"
                        pr.status = "failed"
                        pr.warning = "OCR required but API key is unavailable."
            else:
                ocr_used = True
                # Process scanned pages in batches respecting Sarvam Document AI's 20-page limit
                for start in range(0, len(scanned_indices), SARVAM_DOC_AI_MAX_PAGES):
                    batch_indices = scanned_indices[start : start + SARVAM_DOC_AI_MAX_PAGES]
                    batch_pages_label = ", ".join(str(i + 1) for i in batch_indices)
                    if on_status:
                        on_status(f"Running Sarvam Document AI OCR on page(s) {batch_pages_label}...")

                    try:
                        sub_pdf_bytes = _extract_sub_pdf_bytes(doc, batch_indices)
                        batch_filename = f"ocr_batch_{batch_indices[0] + 1}_{batch_indices[-1] + 1}.pdf"
                        ocr_result = sarvam_client.parse_document_with_sarvam_ocr(
                            file_bytes=sub_pdf_bytes,
                            filename=batch_filename,
                            mime_type="application/pdf",
                            language=ocr_language,
                            content_type=ocr_content_type,
                            on_status=on_status,
                        )
                        warnings.extend(ocr_result.get("warnings") or [])

                        ocr_pages = ocr_result.get("pages") or []
                        if len(ocr_pages) == len(batch_indices):
                            for local_pos, orig_idx in enumerate(batch_indices):
                                ocr_page = ocr_pages[local_pos]
                                ocr_text = (ocr_page.get("text") or "").strip()
                                if ocr_text:
                                    page_results[orig_idx] = PageResult(
                                        page_number=orig_idx + 1,
                                        method="ocr",
                                        text=ocr_text,
                                        status="ok",
                                    )
                                else:
                                    existing = page_results[orig_idx]
                                    if existing.text:
                                        existing.warning = "OCR returned no extra text; kept embedded text."
                                    else:
                                        page_results[orig_idx] = PageResult(
                                            page_number=orig_idx + 1,
                                            method="failed",
                                            text="",
                                            status="failed",
                                            warning=ocr_page.get("warning") or "OCR returned no readable text for this page.",
                                        )
                        elif ocr_result.get("text", "").strip():
                            # Combined markdown fallback when API did not split pages 1:1
                            first_idx = batch_indices[0]
                            page_results[first_idx] = PageResult(
                                page_number=first_idx + 1,
                                method="ocr",
                                text=ocr_result["text"].strip(),
                                status="ok",
                                warning=(
                                    f"Combined OCR output for page(s) {batch_pages_label}."
                                    if len(batch_indices) > 1
                                    else ""
                                ),
                            )
                            for extra_idx in batch_indices[1:]:
                                page_results[extra_idx] = PageResult(
                                    page_number=extra_idx + 1,
                                    method="ocr",
                                    text="",
                                    status="ok",
                                    warning=f"Included in combined OCR output on Page {first_idx + 1}.",
                                )
                        else:
                            for orig_idx in batch_indices:
                                if not page_results[orig_idx].text:
                                    page_results[orig_idx] = PageResult(
                                        page_number=orig_idx + 1,
                                        method="failed",
                                        text="",
                                        status="failed",
                                        warning="OCR completed but returned no readable text.",
                                    )
                    except SarvamAPIError as exc:
                        err_msg = f"OCR failed for page(s) {batch_pages_label}: {exc}"
                        errors.append(err_msg)
                        for orig_idx in batch_indices:
                            if not page_results[orig_idx].text:
                                page_results[orig_idx] = PageResult(
                                    page_number=orig_idx + 1,
                                    method="failed",
                                    text="",
                                    status="failed",
                                    warning=str(exc),
                                )

        # Check blank/failed pages explicitly
        failed_pages = [p.page_number for p in page_results if p.status == "failed"]
        blank_pages = [p.page_number for p in page_results if p.method == "empty"]
        if blank_pages:
            warnings.append(
                f"Blank page(s) detected with no text or images: "
                f"{', '.join(str(p) for p in blank_pages)}."
            )
        if failed_pages:
            warnings.append(
                f"Could not extract text from page(s): "
                f"{', '.join(str(p) for p in failed_pages)}."
            )

        combined_text = format_pages_text(page_results, include_headers=True)
        final_text, truncated = apply_length_limit(combined_text)
        if truncated:
            warnings.append(
                f"Extracted text is {len(combined_text):,} characters long. "
                f"Only the first {MAX_ANALYSIS_CHARS:,} characters are loaded for analysis — "
                "you can trim or edit the text below before analyzing."
            )

        processed_pages = sum(
            1 for p in page_results if p.text.strip() or "Included in combined OCR" in p.warning
        )

        if doc_type == "digital_pdf":
            method_label = "PyMuPDF Direct Text Extraction"
        elif doc_type == "scanned_pdf":
            method_label = "Sarvam Document AI OCR" if ocr_used else "OCR Required (Not Run)"
        else:
            method_label = (
                "Hybrid (PyMuPDF + Sarvam Document AI OCR)"
                if ocr_used
                else "Hybrid (PyMuPDF Direct; OCR Pending)"
            )

        if not final_text and not errors:
            errors.append(
                "No readable text could be extracted from this PDF. "
                "If it is a scanned document, check your SARVAM_API_KEY and image clarity."
            )

        return ExtractionResult(
            document_type=doc_type,
            extraction_method=method_label,
            filename=safe_name,
            text=final_text,
            pages=page_results,
            total_pages=total_pages,
            processed_pages=processed_pages,
            failed_pages=failed_pages,
            warnings=warnings,
            errors=errors,
            truncated=truncated,
            ocr_used=ocr_used,
        )
    finally:
        if doc is not None:
            doc.close()
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


def preprocess_and_assess_image(file_bytes: bytes, filename: str) -> Tuple[bytes, dict]:
    """Validate, auto-orient (EXIF), optimize, and assess readability of an image.

    Returns (oriented_png_bytes, quality_report_dict).
    """
    safe_name = validate_file_upload(file_bytes, filename, ALLOWED_IMAGE_EXTENSIONS)

    try:
        with Image.open(io.BytesIO(file_bytes)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(file_bytes)) as raw_img:
            img = ImageOps.exif_transpose(raw_img)
            if img.mode in ("RGBA", "LA", "P"):
                background = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                background.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")
            img = img.copy()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise DocumentValidationError(
            f"Could not read image '{safe_name}'. It may be corrupted or an unsupported format."
        ) from exc

    width, height = img.size
    if width < 10 or height < 10:
        raise DocumentValidationError("Image dimensions are too small to contain readable text.")

    # Assess image quality with lightweight Pillow heuristics
    gray = img.convert("L")
    gray_stat = ImageStat.Stat(gray)
    mean_brightness = float(gray_stat.mean[0])
    contrast_std = float(gray_stat.stddev[0])

    edge_sample = gray.copy()
    edge_sample.thumbnail((800, 800))
    edges = edge_sample.filter(ImageFilter.FIND_EDGES)
    edge_std = float(ImageStat.Stat(edges).stddev[0])

    warnings: List[str] = []
    if min(width, height) < 400:
        warnings.append(
            f"Low image resolution ({width}×{height} px). Text may be hard to read — try uploading a sharper photo."
        )
    if mean_brightness < 40:
        warnings.append("Image appears very dark. Better lighting can improve OCR accuracy.")
    elif mean_brightness > 240:
        warnings.append("Image appears overexposed or nearly blank.")
    if contrast_std < 18:
        warnings.append(
            "Low contrast detected (image may be faded, washed out, or blank)."
        )
    if edge_std < 18:
        warnings.append(
            "Image may be blurry or lack sharp text edges. Verify the extracted text carefully."
        )

    # Bound maximum dimension to keep OCR uploads fast & crisp
    max_dim = 2400
    if max(width, height) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

    out_buf = io.BytesIO()
    img.save(out_buf, format="PNG", optimize=True)
    png_bytes = out_buf.getvalue()

    quality_report = {
        "filename": safe_name,
        "original_width": width,
        "original_height": height,
        "processed_width": img.size[0],
        "processed_height": img.size[1],
        "brightness": round(mean_brightness, 1),
        "contrast": round(contrast_std, 1),
        "sharpness_score": round(edge_std, 1),
        "is_poor_quality": bool(warnings),
        "warnings": warnings,
    }
    return png_bytes, quality_report


def process_image_upload(
    file_bytes: bytes,
    filename: str,
    sarvam_client: Optional[SarvamClient] = None,
    ocr_language: Optional[str] = None,
    ocr_content_type: str = "printed",
    on_status: Optional[Callable[[str], None]] = None,
) -> ExtractionResult:
    """Preprocess an uploaded notice photo and extract text via Sarvam Document AI OCR."""
    if on_status:
        on_status("Validating image and checking orientation & readability...")

    png_bytes, quality = preprocess_and_assess_image(file_bytes, filename)
    warnings = list(quality["warnings"])
    errors: List[str] = []
    safe_name = quality["filename"]

    if sarvam_client is None or not sarvam_client.api_key:
        errors.append("SARVAM_API_KEY is missing. OCR requires a configured Sarvam AI API key.")
        return ExtractionResult(
            document_type="image",
            extraction_method="Sarvam Document AI OCR (Unavailable)",
            filename=safe_name,
            text="",
            pages=[
                PageResult(
                    page_number=1,
                    method="failed",
                    text="",
                    status="failed",
                    warning="SARVAM_API_KEY is missing.",
                )
            ],
            total_pages=1,
            processed_pages=0,
            failed_pages=[1],
            warnings=warnings,
            errors=errors,
            image_quality=quality,
            ocr_used=False,
        )

    try:
        ocr_name = os.path.splitext(safe_name)[0] + ".png"
        ocr_result = sarvam_client.parse_document_with_sarvam_ocr(
            file_bytes=png_bytes,
            filename=ocr_name,
            mime_type="image/png",
            language=ocr_language,
            content_type=ocr_content_type,
            on_status=on_status,
        )
        warnings.extend(ocr_result.get("warnings") or [])
        extracted = (ocr_result.get("text") or "").strip()

        if not extracted:
            msg = (
                "No readable text was detected in this image. "
                "Try taking a clearer, brighter, straight-on photo of the notice."
            )
            errors.append(msg)
            return ExtractionResult(
                document_type="image",
                extraction_method="Sarvam Document AI OCR",
                filename=safe_name,
                text="",
                pages=[
                    PageResult(
                        page_number=1,
                        method="failed",
                        text="",
                        status="failed",
                        warning=msg,
                    )
                ],
                total_pages=1,
                processed_pages=0,
                failed_pages=[1],
                warnings=warnings,
                errors=errors,
                image_quality=quality,
                ocr_used=True,
            )

        final_text, truncated = apply_length_limit(extracted)
        if truncated:
            warnings.append(
                f"Extracted text exceeds {MAX_ANALYSIS_CHARS:,} characters and was trimmed for analysis."
            )

        return ExtractionResult(
            document_type="image",
            extraction_method="Sarvam Document AI OCR",
            filename=safe_name,
            text=final_text,
            pages=[
                PageResult(
                    page_number=1,
                    method="ocr",
                    text=final_text,
                    status="warning" if warnings else "ok",
                )
            ],
            total_pages=1,
            processed_pages=1,
            failed_pages=[],
            warnings=warnings,
            errors=[],
            truncated=truncated,
            image_quality=quality,
            ocr_used=True,
        )
    except SarvamAPIError as exc:
        errors.append(str(exc))
        return ExtractionResult(
            document_type="image",
            extraction_method="Sarvam Document AI OCR",
            filename=safe_name,
            text="",
            pages=[
                PageResult(
                    page_number=1,
                    method="failed",
                    text="",
                    status="failed",
                    warning=str(exc),
                )
            ],
            total_pages=1,
            processed_pages=0,
            failed_pages=[1],
            warnings=warnings,
            errors=errors,
            image_quality=quality,
            ocr_used=True,
        )
