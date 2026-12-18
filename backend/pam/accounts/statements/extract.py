"""Bounded, in-memory transport. No PDF content in command arguments or errors."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import signal
import subprocess
import sys

from . import pdf_worker as worker
from .parsers import RawStatementDocument

MAX_BYTES = worker.MAX_BYTES


class ExtractionError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def extract_pdf(raw: bytes, *, channel='PDF_UPLOAD') -> RawStatementDocument:
    if len(raw) > MAX_BYTES:
        raise ExtractionError('STATEMENT_TOO_LARGE')
    if not raw.startswith(b'%PDF-'):
        raise ExtractionError('INVALID_PDF')
    try:
        result = subprocess.run(
            [sys.executable, '-I', '-B', str(Path(worker.__file__).resolve())],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=False,
        )
    except subprocess.TimeoutExpired:
        raise ExtractionError('EXTRACTION_TIMEOUT') from None
    except OSError:
        raise ExtractionError('INVALID_PDF') from None
    if result.returncode:
        if result.returncode == -getattr(signal, 'SIGXCPU', 24):
            raise ExtractionError('EXTRACTION_TIMEOUT')
        raise ExtractionError(worker.ERRORS.get(result.returncode, 'INVALID_PDF'))
    if len(result.stdout) > worker.MAX_OUTPUT:
        raise ExtractionError('STATEMENT_TOO_LARGE')
    if not result.stdout.startswith(worker.PREFIX):
        raise ExtractionError('INVALID_PDF')
    try:
        pages = json.loads(result.stdout[len(worker.PREFIX):])['pages']
        if not isinstance(pages, list) or not 1 <= len(pages) <= worker.MAX_PAGES:
            raise ValueError
        return RawStatementDocument(channel=channel, source_digest=sha256(raw).hexdigest(),
                                    positioned_pages=pages)
    except (TypeError, KeyError, ValueError, OverflowError, RecursionError):
        raise ExtractionError('INVALID_PDF') from None


def extract_statement(raw: bytes, *, channel='PDF_UPLOAD') -> RawStatementDocument:
    if raw.startswith(b'%PDF-'):
        return extract_pdf(raw, channel=channel)
    if len(raw) > MAX_BYTES:
        raise ExtractionError('STATEMENT_TOO_LARGE')
    try:
        text = raw.decode('utf-8-sig')
        if not text.strip() or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', text):
            raise ValueError
        # Bound even a comma-only line before allocating the reader's cell list.
        for number, line in enumerate(StringIO(text, newline=''), 1):
            if number > 5000 or len(line) > 12 * (2 * 256 + 3) + 2:
                raise ValueError
        for row in csv.reader(StringIO(text, newline=''), strict=True):
            if len(row) > 12 or any(len(cell) > 256 for cell in row):
                raise ValueError
    except (ValueError, csv.Error):
        raise ExtractionError('INVALID_STATEMENT') from None
    return RawStatementDocument(channel=channel, source_digest=sha256(raw).hexdigest(),
                                source_bytes=raw, text_pages=(text,))
