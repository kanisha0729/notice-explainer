# Notice Explainer 2.0

Official notices, college circulars, bills, and government letters can be hard for family members to follow. **Notice Explainer 2.0** upgrades the original Streamlit application into a multilingual document understanding platform powered by **Sarvam AI** — supporting pasted text, digital & scanned PDFs, and photos of printed notices, with structured fact extraction and spoken audio in **Tamil** and **English**.

## What's New in 2.0

1. **PDF Document Upload** — Extract text from single-page and multi-page digital PDFs locally via PyMuPDF while preserving reading order and page numbers. Automatically detects scanned/image-only pages and routes them to Sarvam Document AI OCR in batches (never silently drops failed or blank pages).
2. **Image Upload (PNG, JPG, JPEG)** — Preview uploaded photos with automatic EXIF orientation correction, lightweight quality diagnostics (resolution, brightness, contrast, sharpness), Sarvam Document AI OCR, and an editable verification box before explaining.
3. **Automatic Text Extraction Pipeline** — Classifies inputs as Manually Entered Notice, Digital PDF, Scanned PDF, Hybrid PDF, or Photograph / Image, tracks per-page extraction status, handles empty/corrupted/encrypted files safely, and cleans up temporary files automatically.
4. **Smart Information Extraction (Sarvam 105B)** — Generates 7 structured sections grounded strictly in the document:
   - **A. Document Summary**
   - **B. Important Dates** (deadlines, exam dates, meeting dates)
   - **C. Important Amounts** (fees, payments, fines)
   - **D. Required Actions**
   - **E. Eligibility and Requirements**
   - **F. Important Instructions**
   - **G. Simple Explanation** (in Tamil or English)
   Missing information is explicitly marked `"Not specified in the document."` Source page labels and short verbatim quotes are shown where available.
5. **Upgraded UI & Audio Studio** — Preserves the original warm pastel cartoon identity (`Baloo Thambi 2`, cream/navy/yellow/teal/coral palette, mascot banner) organized into 8 clean sections: Home, Paste Notice, Upload PDF, Upload Image, Document Summary, Important Information, Simple Explanation, and Listen to Explanation. Includes downloadable `.txt`/`.json` reports and `.wav` audio.

## Sarvam AI Services

### Integrated & Implemented
- **Sarvam 105B** (`POST /v1/chat/completions`) — Notice explanation & 7-section structured information extraction.
- **Bulbul V3** (`POST /text-to-speech`) — Natural Tamil & English text-to-speech with speaker selection, speaking speed control, and automatic WAV chunk stitching for longer explanations.
- **Sarvam Document AI — Parse** (`POST /doc-ai/v1/job/parse`) — Asynchronous OCR for scanned PDFs and notice photos (Tamil, English, and Indic scripts). Uses `GET /doc-ai/v1/job/{job_id}/status`, `/results`, and `/download-url` (20 pages per batch).

### Investigated for Potential Future Integration (Not Yet Integrated)
- **Sarvam Translate** (`POST /translate`, Mayura model) — Available for dedicated text translation; currently Sarvam 105B generates explanations directly in Tamil or English.
- **Sarvam Dictate / Speech-to-Text** (`POST /speech-to-text`, Saaras v4) — Available for voice input/follow-up questions in future releases.

## Project Structure

```text
notice-explainer/
├── app.py                   # Streamlit UI (8 sections preserving original visual identity)
├── sarvam_client.py         # Sarvam 105B, Bulbul V3, and Document AI OCR client
├── document_processor.py    # File validation, PDF detection/extraction, image EXIF & quality checks
├── schemas.py               # Shared constants, dataclasses, and JSON normalization helpers
├── tests/
│   ├── test_document_processor.py
│   ├── test_sarvam_client.py
│   └── test_app_flow.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── PLAYBOOK.md
```

## Installation & Running (Windows)

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env        # Replace paste_your_key_here with your real Sarvam API key
python -m streamlit run app.py
```

*(You can also use `py -m ...` if the Windows Python launcher is configured.)*

## Running Tests

The unit and integration test suite mocks all Sarvam AI HTTP requests so you can verify extraction, validation, error handling, and pipeline logic offline:

```powershell
python -m pytest -v
```

## Security, Privacy & Limits

- **API Key Safety:** Loaded strictly from `.env` via `python-dotenv`. Never committed to Git (`.gitignore` excludes `.env`) and redacted from error messages.
- **Upload Limits:** Max **20 MB** per file and **50 pages** per PDF. Scanned PDF OCR batches conform to Sarvam Document AI's 20-page-per-request limit.
- **Temporary File Cleanup:** Uploaded PDFs are processed via `tempfile` and deleted in `finally` blocks immediately after extraction.
- **External Processing Disclosure:** Digital PDFs are read locally with PyMuPDF. Scanned PDF pages and images are sent to `api.sarvam.ai` (Sarvam Document AI) for OCR, and verified text is sent to `api.sarvam.ai` (Sarvam 105B & Bulbul V3) for analysis and audio.
- **Accuracy Notice:** Explanations are AI-generated. Always verify exact dates, amounts, names, and eligibility rules against the original official document. Do not upload sensitive personal ID or bank account numbers.
