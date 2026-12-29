# Notice Explainer 2.0 — Setup, Testing & Release Playbook

## 1. Environment Setup (10 min)
1. Open the `notice-explainer` project folder in PowerShell.
2. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Get your API key from https://indus.sarvam.ai/key-management (or your Sarvam dashboard).
4. Create `.env`:
   ```powershell
   copy .env.example .env
   notepad .env
   ```
   Replace `paste_your_key_here` with your key and save. Never commit `.env`.

## 2. Run Automated Tests (2 min)
Run the offline test suite (uses synthetic PDFs/images and mocked HTTP responses):
```powershell
python -m pytest -v
```
This covers:
- Manual English & Tamil notice wrapping
- Single-page & multi-page digital PDFs
- Scanned PDF detection, OCR batching, and partial page failures
- Image upload (EXIF orientation, poor-quality warnings, corrupted files)
- Empty documents, invalid file extensions, oversized files, password-protected/corrupted PDFs
- Long documents (truncation warning & TTS chunking/WAV stitching)
- Missing dates/amounts normalized to `"Not specified in the document."`
- Sarvam API failures (HTTP errors, timeouts, malformed JSON, key redaction)

## 3. Manual End-to-End Verification Checklist (15 min)
Start the app:
```powershell
python -m streamlit run app.py
```

Verify each scenario against the live Sarvam AI API:
1. **Manual English Notice:** Go to **Paste Notice** → click **Try a sample notice** → choose **English** → click **Explain & Extract Info**. Verify summary, `Rs. 500`, `10 January`, `ID card`, simple explanation, and audio playback.
2. **Manual Tamil Notice:** Repeat with **Tamil** selected (and also test pasting a Tamil notice directly). Verify accurate Tamil text and Bulbul V3 Tamil audio.
3. **Digital PDF:** Go to **Upload PDF** → upload a text-based PDF → verify type badge says `Digital PDF` and `PyMuPDF Direct Text Extraction`. Edit a word if needed, then analyze.
4. **Multi-page PDF:** Upload a 2+ page PDF → open **View page-by-page extraction status** → verify every page is listed and source page pills (`Page 1`, `Page 2`, ...) appear in **Important Information**.
5. **Scanned PDF:** Upload an image-only PDF → verify type badge says `Scanned PDF` and OCR runs through Sarvam Document AI. Verify any failed/blank pages are reported explicitly.
6. **Printed Notice Image:** Go to **Upload Image** → upload a clear PNG/JPG notice photo → verify upright preview, OCR text, editing box, and analysis.
7. **Poor-quality Image:** Upload a blurry, dark, or tiny (<400px) image → verify quality warning appears without crashing.
8. **Empty Document:** Upload a 0-byte file or blank PDF, or submit empty text → verify clear error/warning message.
9. **Invalid File:** Try uploading a `.txt` or renamed non-PDF file (`.pdf` without `%PDF-` header) → verify validation error.
10. **Long Document:** Paste or upload a long notice (>2,000 chars for audio, >30,000 chars for analysis) → verify truncation warning (when >30,000 chars) and multi-chunk WAV audio synthesis.
11. **Missing Dates / Amounts:** Test a notice with no fee or no deadline → verify **Important Dates** / **Important Amounts** explicitly displays `"Not specified in the document."`
12. **API Failure:** Temporarily set an invalid key in `.env`, restart, and trigger analysis → verify clear sanitized error message without exposing the key.

## 4. Pushing Changes Safely to GitHub
```powershell
git status
```
Confirm `.env` is **not** listed (only `.env.example` should be tracked). Then commit and push:
```powershell
git add .
git commit -m "Upgrade Notice Explainer to 2.0"
git push origin main
```

## 5. Short Demo Flow (~3 minutes)
1. **Home** — Show the preserved Notice Explainer identity and 3 input paths (Paste, PDF, Image).
2. **Paste Notice** — Run the sample notice in Tamil, show **Important Information** cards + **Listen to Explanation**.
3. **Upload PDF** — Demonstrate multi-page digital PDF extraction + page provenance badges.
4. **Upload Image** — Demonstrate auto-oriented preview + quality check + Sarvam Document AI OCR + edit-before-explain.
5. Mention the 3 integrated Sarvam AI services: **Sarvam 105B**, **Bulbul V3**, and **Sarvam Document AI**.
