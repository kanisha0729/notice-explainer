"""Tests for SarvamClient: 105B extraction, Bulbul V3 TTS, Document AI OCR, and error handling."""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import wave
import zipfile
from unittest.mock import MagicMock, patch

import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sarvam_client import (
    SarvamAPIError,
    SarvamClient,
    _concat_wav_chunks,
    _extract_json_object,
    _split_text_for_tts,
)
from schemas import NOT_SPECIFIED


def _make_wav_bytes(frames: bytes = b"\x00\x00" * 100, rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(frames)
    return buf.getvalue()


def _mock_response(status_code: int = 200, json_data: dict | None = None, text: str = "", content: bytes = b"") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.text = text or (json.dumps(json_data) if json_data is not None else "")
    resp.content = content
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON")
    return resp


def test_explain_preserves_original_contract():
    client = SarvamClient(api_key="secret-test-key")
    payload = {"choices": [{"message": {"content": "Pay Rs. 500 before 10 January with your ID card."}}]}
    with patch("sarvam_client.requests.post", return_value=_mock_response(200, payload)) as mock_post:
        out = client.explain("Sample notice", "English")
    assert "Rs. 500" in out
    assert mock_post.call_args[0][0].endswith("/v1/chat/completions")
    assert mock_post.call_args[1]["json"]["model"] == "sarvam-105b"


# Scenario 11: Missing dates or amounts explicitly normalized
def test_structured_extraction_handles_missing_dates_and_amounts():
    client = SarvamClient(api_key="secret-test-key")
    model_json = {
        "document_summary": "The library hours are extended until 8 PM on weekdays.",
        "important_dates": [],
        "important_amounts": [],
        "required_actions": [
            {"label": "Visit", "value": "Use your college ID card to enter after 6 PM.", "source_page": "Page 1", "source_quote": "Use ID card after 6 PM."}
        ],
        "eligibility_and_requirements": [{"label": "Note", "value": "Not specified in the document."}],
        "important_instructions": [],
        "simple_explanation": "The library will now stay open until 8 PM on weekdays. Bring your ID card if visiting after 6 PM.",
    }
    resp_data = {"choices": [{"message": {"content": f"```json\n{json.dumps(model_json)}\n```"}}]}
    with patch("sarvam_client.requests.post", return_value=_mock_response(200, resp_data)):
        info = client.extract_structured_info("Library hours extended until 8 PM.", "English")

    assert info.important_dates == []
    assert info.important_amounts == []
    assert info.eligibility_and_requirements == []
    assert len(info.required_actions) == 1
    assert info.required_actions[0].source_page == "Page 1"
    assert info.simple_explanation.startswith("The library will now stay open")


def test_extract_json_object_rejects_non_json():
    with pytest.raises(SarvamAPIError, match="parsed as structured JSON"):
        _extract_json_object("Sorry, I cannot help with that.")


def test_tts_splits_long_text_and_stitches_wav():
    long_text = " ".join([f"Sentence number {i} explains a notice rule clearly." for i in range(60)])
    chunks = _split_text_for_tts(long_text, max_chars=500)
    assert len(chunks) >= 3
    assert all(len(c) <= 500 for c in chunks)

    wav1 = _make_wav_bytes(b"\x01\x00" * 50)
    wav2 = _make_wav_bytes(b"\x02\x00" * 50)
    combined = _concat_wav_chunks([wav1, wav2])
    with wave.open(io.BytesIO(combined), "rb") as wf:
        assert wf.getnframes() == 100

    client = SarvamClient(api_key="secret-test-key")
    b64_wav = base64.b64encode(wav1).decode("ascii")
    with patch("sarvam_client.requests.post", return_value=_mock_response(200, {"audios": [b64_wav]})):
        audio = client.speak(long_text, "en-IN", speaker="shubh", pace=1.0)
    assert audio[:4] == b"RIFF"


def test_doc_ai_async_poll_and_results():
    client = SarvamClient(api_key="secret-test-key")
    submit_resp = _mock_response(200, {"job_id": "abc-123", "status": "pending"})
    status_resp = _mock_response(200, {"job_id": "abc-123", "status": "completed"})
    results_resp = _mock_response(
        200,
        {
            "job_id": "abc-123",
            "status": "completed",
            "usage": {"pages_total": 1, "pages_processed": 1, "pages_succeeded": 1, "pages_failed": 0},
            "documents": [
                {
                    "pages": [
                        {
                            "page_number": 1,
                            "status": "completed",
                            "blocks": [{"text": "Fee Rs. 500"}, {"text": "Due 10 January"}],
                        }
                    ]
                }
            ],
        },
    )
    with patch("sarvam_client.requests.post", return_value=submit_resp), patch(
        "sarvam_client.requests.get", side_effect=[status_resp, results_resp]
    ), patch("sarvam_client.time.sleep"):
        result = client.parse_document_with_sarvam_ocr(b"fake", "scan.png", "image/png", language="en-IN")

    assert result["status"] == "completed"
    assert "Fee Rs. 500" in result["text"]
    assert "Due 10 January" in result["text"]


def test_doc_ai_zip_fallback():
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("page_01.md", "# Official Notice\n\nPay Rs. 750.")
    zip_bytes = zip_buf.getvalue()

    client = SarvamClient(api_key="secret-test-key")
    submit_resp = _mock_response(200, {"job_id": "zip-1", "status": "completed"})
    empty_results = _mock_response(200, {"documents": [], "usage": {}})
    dl_url_resp = _mock_response(200, {"url": "https://storage.example/out.zip", "headers": {}})
    zip_resp = _mock_response(200, content=zip_bytes)

    with patch("sarvam_client.requests.post", return_value=submit_resp), patch(
        "sarvam_client.requests.get", side_effect=[empty_results, dl_url_resp, zip_resp]
    ):
        result = client.parse_document_with_sarvam_ocr(b"fake", "scan.png", "image/png")

    assert "Pay Rs. 750" in result["text"]


# Scenario 12: Sarvam API failure redacts API key & raises clear error
def test_api_failure_redacts_key():
    secret = "sk_super_secret_98765"
    client = SarvamClient(api_key=secret)
    err_resp = _mock_response(401, text=f"Invalid key: {secret}")
    with patch("sarvam_client.requests.post", return_value=err_resp):
        with pytest.raises(SarvamAPIError) as exc_info:
            client.explain("Notice text", "English")
    assert "401" in str(exc_info.value)
    assert secret not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


def test_api_timeout_raises_friendly_error():
    client = SarvamClient(api_key="secret-test-key", timeout=5)
    with patch("sarvam_client.requests.post", side_effect=requests.Timeout("timed out")):
        with pytest.raises(SarvamAPIError, match="timed out"):
            client.explain("Notice text", "English")
