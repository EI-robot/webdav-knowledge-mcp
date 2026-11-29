"""Bounded text-layer extraction in a short-lived local PDF worker."""
import io
import json
import logging
import subprocess
import sys


PDF_SUFFIX = '.pdf'
DEFAULT_PDF_BYTES = 4 * 1024 * 1024
MAX_PDF_BYTES = 16 * 1024 * 1024
MAX_INDEX_PDF_CHARS = 262144

ERROR_MESSAGES = {
    'pdf_encrypted': 'Encrypted PDF files are not supported.',
    'pdf_invalid': 'Invalid or unreadable PDF.',
    'pdf_page_range': 'The requested page is outside the PDF page count.',
    'pdf_page_limit': 'PDF exceeds the page limit for a complete index.',
    'pdf_text_limit': 'PDF text exceeds the character limit.',
    'pdf_parser_limit': 'PDF exceeds the parser resource limits.',
    'pdf_timeout': 'PDF extraction exceeded the time limit.',
}


class PdfExtractionError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(ERROR_MESSAGES[code])


def extract_pdf(
    data: bytes, *, start_page=1, max_pages=10, max_chars=65536, timeout=10, full_document=False,
) -> dict:
    """Read a bounded page window. Index callers require an entire document."""
    if b'%PDF-' not in data[:1024]:
        raise PdfExtractionError('pdf_invalid')
    if timeout <= 0:
        raise PdfExtractionError('pdf_timeout')
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'webdav_knowledge_mcp.pdf', str(start_page), str(max_pages),
             str(max_chars), str(int(full_document))],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=timeout, check=True,
        )
        outcome = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise PdfExtractionError('pdf_timeout') from None
    except (OSError, subprocess.CalledProcessError, ValueError):
        raise PdfExtractionError('pdf_invalid') from None
    if 'error' in outcome:
        raise PdfExtractionError(outcome['error'])
    return outcome


def _extract(data, start_page, max_pages, max_chars, full_document):
    from pypdf import PdfReader, apply_configuration
    from pypdf.errors import LimitReachedError, PyPdfError

    try:
        with apply_configuration(
            maximum_declared_stream_length=MAX_PDF_BYTES,
            array_based_stream_maximum_output_length=MAX_PDF_BYTES,
            zlib_maximum_output_length=MAX_PDF_BYTES,
            lzw_maximum_output_length=MAX_PDF_BYTES,
            run_length_maximum_output_length=MAX_PDF_BYTES,
            brotli_maximum_output_length=MAX_PDF_BYTES,
            stream_decoding_work_maximum_length=64 * 1024 * 1024,
            stream_parsing_work_maximum_count=500000,
            page_tree_maximum_page_entries=10000,
            jbig2dec_binary=None,
        ):
            reader = PdfReader(
                io.BytesIO(data), xref_stream_maximum_entries=200000, xref_rebuild_maximum_entries=200000,
            )
            if reader.is_encrypted:
                raise PdfExtractionError('pdf_encrypted')
            return _extract_pages(reader, start_page, max_pages, max_chars, full_document)
    except LimitReachedError:
        raise PdfExtractionError('pdf_parser_limit') from None
    except PdfExtractionError:
        raise
    except (PyPdfError, ValueError, OSError, TypeError, KeyError, IndexError, RecursionError):
        raise PdfExtractionError('pdf_invalid') from None


def _extract_pages(reader, start_page, max_pages, max_chars, full_document):
    total_pages = len(reader.pages)
    if total_pages == 0 or start_page > total_pages:
        raise PdfExtractionError('pdf_page_range')
    if full_document and total_pages > max_pages:
        raise PdfExtractionError('pdf_page_limit')

    extracted = []
    empty_pages = []
    remaining_chars = max_chars
    page_number = start_page
    while page_number <= total_pages and len(extracted) < max_pages:
        text = (reader.pages[page_number - 1].extract_text() or '').strip()
        if len(text) > remaining_chars:
            if full_document or not extracted:
                raise PdfExtractionError('pdf_text_limit')
            break
        text = text.encode('utf-8', errors='replace').decode('utf-8')
        if not text:
            empty_pages.append(page_number)
        extracted.append({'page': page_number, 'text': text})
        remaining_chars -= len(text)
        page_number += 1
    if len(empty_pages) == len(extracted):
        status = 'no_extractable_text'
    elif empty_pages:
        status = 'partial_text'
    else:
        status = 'ok'
    return {
        'status': status, 'pages': extracted, 'total_pages': total_pages, 'empty_pages': empty_pages,
        'next_page': page_number if page_number <= total_pages else None,
        'truncated': page_number <= total_pages,
    }


def _worker():
    # PDF internals can contain private text. Only emit the result or a stable reason.
    logging.disable(logging.CRITICAL)
    start_page, max_pages, max_chars, full_document = map(int, sys.argv[1:])
    data = sys.stdin.buffer.read(MAX_PDF_BYTES + 1)
    try:
        if len(data) > MAX_PDF_BYTES:
            raise PdfExtractionError('pdf_parser_limit')
        outcome = _extract(data, start_page, max_pages, max_chars, bool(full_document))
    except PdfExtractionError as exc:
        outcome = {'error': exc.code}
    print(json.dumps(outcome))


if __name__ == '__main__':
    _worker()
