from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from typing import Optional

from PIL import Image, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = False
Image.MAX_IMAGE_PIXELS = 25_000_000  # Decompression-bomb guard

MAX_RECEIPT_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_PDF_PAGES = 10

ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "application/pdf",
}


class ReceiptValidationError(ValueError):
    pass


@dataclass
class ValidatedReceiptFile:
    mime_type: str
    file_size_bytes: int
    file_sha256: str
    width_px: Optional[int]
    height_px: Optional[int]
    page_count: Optional[int]


def _detect_magic_mime(data: bytes) -> Optional[str]:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def validate_receipt_bytes(data: bytes, declared_mime: Optional[str] = None) -> ValidatedReceiptFile:
    if not data:
        raise ReceiptValidationError("Uploaded receipt file is empty.")
    if len(data) > MAX_RECEIPT_BYTES:
        raise ReceiptValidationError(f"Receipt file exceeds maximum allowed size of {MAX_RECEIPT_BYTES // (1024 * 1024)} MB.")

    detected = _detect_magic_mime(data)
    if not detected:
        raise ReceiptValidationError("Unsupported or corrupted file signature. Allowed formats: JPEG, PNG, WebP, PDF.")

    norm_declared = (declared_mime or "").strip().lower()
    if norm_declared == "image/jpg":
        norm_declared = "image/jpeg"
    if norm_declared and norm_declared in ALLOWED_MIME_TYPES and norm_declared != detected:
        raise ReceiptValidationError(
            f"Declared content type '{declared_mime}' does not match actual file signature '{detected}'."
        )

    sha256_hex = hashlib.sha256(data).hexdigest()

    if detected == "application/pdf":
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                page_count = len(pdf.pages)
                if page_count == 0:
                    raise ReceiptValidationError("PDF contains zero pages.")
                if page_count > MAX_PDF_PAGES:
                    raise ReceiptValidationError(f"PDF exceeds maximum allowed {MAX_PDF_PAGES} pages.")
                return ValidatedReceiptFile(
                    mime_type=detected,
                    file_size_bytes=len(data),
                    file_sha256=sha256_hex,
                    width_px=None,
                    height_px=None,
                    page_count=page_count,
                )
        except ReceiptValidationError:
            raise
        except Exception as exc:
            raise ReceiptValidationError(f"Invalid or unreadable PDF file: {exc}") from exc

    # Image validation
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img2:
            width, height = img2.size
        if width < 16 or height < 16:
            raise ReceiptValidationError("Image dimensions are too small to be a valid receipt.")
        return ValidatedReceiptFile(
            mime_type=detected,
            file_size_bytes=len(data),
            file_sha256=sha256_hex,
            width_px=int(width),
            height_px=int(height),
            page_count=None,
        )
    except ReceiptValidationError:
        raise
    except Exception as exc:
        raise ReceiptValidationError(f"Invalid or corrupted image file: {exc}") from exc
