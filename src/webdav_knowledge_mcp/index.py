"""Persistent, explicitly synchronized text index for a single WebDAV scope."""
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .content import iter_snippets, validate_keyword
from .dav_metadata import strong_etag
from .markdown import MARKDOWN_SUFFIXES, heading_lookup
from .pdf import DEFAULT_PDF_BYTES, MAX_INDEX_PDF_CHARS, MAX_PDF_BYTES, PDF_SUFFIX, PdfExtractionError, extract_pdf
from .webdav import TEXT_SUFFIXES, NutstoreWebDAV, validate_budget, validate_path


SCHEMA = (
    """CREATE TABLE IF NOT EXISTS sync_state (
        scope TEXT PRIMARY KEY, revision INTEGER NOT NULL, synced_at TEXT NOT NULL,
        complete_at TEXT, reasons TEXT NOT NULL, index_version INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS documents (
        scope TEXT NOT NULL, path TEXT NOT NULL,
        size INTEGER, modified TEXT, etag TEXT, validator TEXT,
        digest TEXT, text TEXT, state TEXT NOT NULL, error TEXT,
        attempted_revision INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (scope, path)
    )""",
    """CREATE TABLE IF NOT EXISTS pdf_pages (
        scope TEXT NOT NULL, path TEXT NOT NULL, page INTEGER NOT NULL, text TEXT NOT NULL,
        PRIMARY KEY (scope, path, page),
        FOREIGN KEY (scope, path) REFERENCES documents (scope, path) ON DELETE CASCADE
    )""",
)
INDEX_VERSION = 2


def _is_pdf(path):
    return PurePosixPath(path).suffix.lower() == PDF_SUFFIX


def _document_hits(connection, scope, row, keyword, include_headings):
    if _is_pdf(row['path']):
        for page in connection.execute(
            'SELECT page, text FROM pdf_pages WHERE scope = ? AND path = ? ORDER BY page',
            (scope, row['path']),
        ):
            for hit in iter_snippets(page['text'], keyword):
                del hit['line']
                yield {'page': page['page'], **hit}
        return
    lookup = None
    needs_headings = include_headings and PurePosixPath(row['path']).suffix.lower() in MARKDOWN_SUFFIXES
    for hit in iter_snippets(row['text'], keyword):
        if needs_headings:
            if lookup is None:
                lookup = heading_lookup(row['text'])
            hit['heading_path'] = lookup(hit['line'])
        yield hit


def _read_pdf_for_index(
    dav, source, downloaded_bytes, max_total_bytes, max_pdf_bytes, max_pdf_pages, max_pdf_seconds, **request,
):
    outcome = dav._download_bounded(
        source, max_pdf_bytes, downloaded_bytes, max_total_bytes, check_length=True, **request,
    )
    data = outcome.pop('data', None)
    if data is None:
        return outcome
    remaining = request['remaining']
    try:
        pdf = extract_pdf(
            data, max_pages=max_pdf_pages, max_chars=MAX_INDEX_PDF_CHARS,
            timeout=min(max_pdf_seconds, remaining()), full_document=True,
        )
    except TimeoutError:
        outcome['stop_reason'] = 'max_seconds'
        return outcome
    except PdfExtractionError as exc:
        outcome['file_error'] = exc.code
        try:
            remaining()
        except TimeoutError:
            outcome['stop_reason'] = 'max_seconds'
        return outcome
    if pdf['status'] == 'no_extractable_text':
        outcome['file_error'] = 'pdf_no_extractable_text'
        return outcome
    outcome.update(
        pages=pdf['pages'], content_hash=hashlib.sha256(data).hexdigest(),
        warning='pdf_partial_text' if pdf['empty_pages'] else None,
    )
    return outcome


class DocumentIndex:
    def __init__(self, settings):
        self.settings = settings
        default_dir = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.cache')) / 'webdav-knowledge-mcp'
        directory = settings.index_dir or default_dir
        if not directory.is_absolute():
            raise ValueError('NUTSTORE_INDEX_DIR must be an absolute path.')
        # One database per WebDAV identity. The filename stores neither username nor password.
        identity = json.dumps([settings.url, settings.username]).encode()
        self.database = directory / f'index-v1-{hashlib.sha256(identity).hexdigest()}.sqlite3'

    @contextmanager
    def _connect(self, *, write=False):
        connection = None
        try:
            if write:
                self.database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                connection = sqlite3.connect(self.database, timeout=2)
            elif self.database.is_file():
                connection = sqlite3.connect(self.database.as_uri() + '?mode=ro', uri=True, timeout=2)
            if connection is not None:
                connection.row_factory = sqlite3.Row
                if write:
                    connection.execute('PRAGMA foreign_keys = ON')
                connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                if write:
                    for statement in SCHEMA:
                        connection.execute(statement)
                    columns = connection.execute('PRAGMA table_info(sync_state)')
                    if not any(column['name'] == 'index_version' for column in columns):
                        connection.execute('ALTER TABLE sync_state ADD COLUMN index_version INTEGER NOT NULL DEFAULT 1')
            yield connection
            if write:
                connection.commit()
        except (sqlite3.Error, OSError) as exc:
            # Keep paths and connection details out of MCP error messages.
            if isinstance(exc, sqlite3.OperationalError) and getattr(exc, 'sqlite_errorcode', 0) in (5, 6):
                raise RuntimeError('Local index is busy; retry after the current operation.') from None
            raise RuntimeError('Local index is unavailable; check NUTSTORE_INDEX_DIR and disk space.') from None
        finally:
            if connection is not None:
                connection.close()  # Rolls back any transaction that did not commit.

    @staticmethod
    def _scope(path):
        path = validate_path(path)
        scope = path.rstrip('/')
        if '//' in path:
            raise ValueError('Index scope must be a canonical relative directory.')
        return scope + '/' if scope else ''

    @staticmethod
    def _status(connection, scope):
        row = None if connection is None else connection.execute(
            'SELECT * FROM sync_state WHERE scope = ?', (scope,),
        ).fetchone()
        counts = {} if row is None else dict(connection.execute(
            'SELECT state, COUNT(*) FROM documents WHERE scope = ? GROUP BY state', (scope,),
        ))
        reasons = ['not_initialized'] if row is None else json.loads(row['reasons'])
        requires_pdf_sync = row is not None and (
            'index_version' not in row.keys() or row['index_version'] < INDEX_VERSION
        )
        if requires_pdf_sync:
            reasons.append('pdf_sync_required')
        partial_pdfs = 0 if row is None else connection.execute(
            "SELECT COUNT(*) FROM documents WHERE scope = ? AND state = 'ready' AND error = 'pdf_partial_text'",
            (scope,),
        ).fetchone()[0]
        return {
            'scope': scope,
            'initialized': row is not None,
            'last_synced_at': row['synced_at'] if row else None,
            'last_complete_sync_at': row['complete_at'] if row and not requires_pdf_sync else None,
            'incomplete': bool(reasons),
            'coverage_reasons': reasons,
            'indexed_documents': counts.get('ready', 0),
            'pending_documents': counts.get('pending', 0),
            'failed_documents': counts.get('failed', 0),
            'pdf_documents_with_empty_pages': partial_pdfs,
        }

    def status(self, path):
        scope = self._scope(path)
        with self._connect() as connection:
            return self._status(connection, scope)

    def search(self, keyword, path, max_results=20, max_documents=500, include_headings=False):
        scope = self._scope(path)
        validate_keyword(keyword)
        validate_budget('max_results', max_results, 1, 100)
        validate_budget('max_documents', max_documents, 1, 2000)
        with self._connect() as connection:
            status = self._status(connection, scope)
            scanned = 0
            limits = []
            matches = []
            if status['initialized']:
                rows = connection.execute(
                    "SELECT path, text FROM documents WHERE scope = ? AND state = 'ready' ORDER BY path",
                    (scope,),
                )
                for row in rows:
                    if scanned >= max_documents:
                        limits.append('max_documents')
                        break
                    scanned += 1
                    for hit in _document_hits(connection, scope, row, keyword, include_headings):
                        matches.append({'path': row['path'], **hit})
                        if len(matches) >= max_results:
                            limits.append('max_results')
                            break
                    if limits:
                        break
            return {
                **status, 'matches': matches, 'scanned_documents': scanned,
                'truncated': bool(limits), 'limit_reasons': limits,
                'incomplete': status['incomplete'] or bool(limits),
            }

    def sync(
        self, path, rebuild=False, max_depth=8, max_directories=200, max_entries=10000,
        max_files=100, max_file_bytes=262144, max_total_bytes=4194304, max_seconds=30,
        max_pdf_bytes=DEFAULT_PDF_BYTES, max_pdf_pages=100, max_pdf_seconds=10,
    ):
        scope = self._scope(path)
        for name, value, lower, upper in (
            ('max_depth', max_depth, 0, 20), ('max_directories', max_directories, 1, 500),
            ('max_entries', max_entries, 1, 20000), ('max_files', max_files, 1, 500),
            ('max_file_bytes', max_file_bytes, 1, 1048576),
            ('max_total_bytes', max_total_bytes, 1, 16777216), ('max_seconds', max_seconds, 1, 120),
            ('max_pdf_bytes', max_pdf_bytes, 1, MAX_PDF_BYTES), ('max_pdf_pages', max_pdf_pages, 1, 250),
            ('max_pdf_seconds', max_pdf_seconds, 1, 60),
        ):
            validate_budget(name, value, lower, upper)
        deadline = time.monotonic() + max_seconds

        def remaining():
            seconds = deadline - time.monotonic()
            if seconds <= 0:
                raise TimeoutError
            return seconds

        dav = NutstoreWebDAV(self.settings)
        with self._connect(write=True) as connection:
            state = connection.execute(
                'SELECT revision, complete_at, index_version FROM sync_state WHERE scope = ?', (scope,),
            ).fetchone()
            revision = state['revision'] + 1 if state else 1
            previous = {
                row['path']: row for row in connection.execute(
                    """SELECT path, size, modified, etag, validator, digest, state, attempted_revision
                    FROM documents WHERE scope = ?""",
                    (scope,),
                )
            }
            walk, entries = dav._iter_entries(
                scope, recursive=True, max_depth=max_depth, max_directories=max_directories,
                max_entries=max_entries, remaining=remaining,
            )
            seen = {}
            try:
                for entry in entries:
                    remaining()
                    suffix = PurePosixPath(entry['child']).suffix.lower()
                    if not entry['is_dir'] and (suffix in TEXT_SUFFIXES or suffix == PDF_SUFFIX):
                        seen[entry['child']] = entry
            except TimeoutError:
                walk.reasons.add('max_seconds')
            except (RuntimeError, ValueError):
                walk.reasons.add('directory_error')

            report = {'added': 0, 'updated': 0, 'unchanged': 0, 'removed': 0, 'downloaded_bytes': 0}
            candidates = []
            for source, entry in seen.items():
                old = previous.get(source)
                tag = entry['etag']
                modified = old is not None and any(
                    entry[key] is not None and old[key] is not None and entry[key] != old[key]
                    for key in ('size', 'modified', 'etag')
                )
                reusable = (
                    old is not None and old['state'] == 'ready' and not rebuild and not modified
                    and strong_etag(tag) and tag == old['validator']
                )
                saved_state = 'ready' if reusable else 'pending'
                if old is not None and not rebuild and not modified:
                    saved_state = old['state']
                connection.execute(
                    """INSERT INTO documents (scope, path, size, modified, etag, state)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT (scope, path) DO UPDATE SET size = excluded.size,
                    modified = excluded.modified, etag = excluded.etag, state = excluded.state""",
                    (scope, source, entry['size'], entry['modified'], tag, saved_state),
                )
                if reusable:
                    report['unchanged'] += 1
                else:
                    candidates.append((old['attempted_revision'] if old else 0, source))

            file_errors = []
            for opened, (_, source) in enumerate(sorted(candidates)):
                if opened >= max_files:
                    walk.reasons.add('max_files')
                    break
                if report['downloaded_bytes'] >= max_total_bytes:
                    walk.reasons.add('max_total_bytes')
                    break
                if time.monotonic() >= deadline:
                    walk.reasons.add('max_seconds')
                    break
                old = previous.get(source)
                tag = seen[source]['etag']
                conditional = old['validator'] if (
                    old is not None and old['state'] == 'ready' and not rebuild
                    and not strong_etag(tag) and (tag is None or tag == old['validator'])
                ) else None
                request = {
                    'remaining': remaining, 'if_match': tag if strong_etag(tag) and not conditional else None,
                    'if_none_match': conditional,
                }
                if _is_pdf(source):
                    outcome = _read_pdf_for_index(
                        dav, source, report['downloaded_bytes'], max_total_bytes,
                        max_pdf_bytes, max_pdf_pages, max_pdf_seconds, **request,
                    )
                else:
                    outcome = dav._read_text_bounded(
                        source, max_file_bytes, report['downloaded_bytes'], max_total_bytes, **request,
                    )
                report['downloaded_bytes'] = outcome['downloaded_bytes']
                connection.execute(
                    'UPDATE documents SET attempted_revision = ? WHERE scope = ? AND path = ?',
                    (revision, scope, source),
                )
                error = outcome['file_error']
                if error:
                    file_errors.append({'path': source, 'reason': error})
                    connection.execute(
                        "UPDATE documents SET state = 'failed', error = ? WHERE scope = ? AND path = ?",
                        (error, scope, source),
                    )
                if outcome['stop_reason']:
                    walk.reasons.add(outcome['stop_reason'])
                    break
                if error:
                    continue
                if outcome.get('not_modified'):
                    report['unchanged'] += 1
                    connection.execute(
                        "UPDATE documents SET state = 'ready' WHERE scope = ? AND path = ?",
                        (scope, source),
                    )
                    continue
                digest = outcome['content_hash']
                old_digest = old['digest'] if old else None
                change = 'added' if old_digest is None else 'unchanged' if old_digest == digest else 'updated'
                report[change] += 1
                connection.execute(
                    """UPDATE documents SET validator = ?, digest = ?, text = ?, state = 'ready', error = ?
                    WHERE scope = ? AND path = ?""",
                    (outcome['etag'], digest, outcome['text'], outcome.get('warning'), scope, source),
                )
                if 'pages' in outcome:
                    connection.execute('DELETE FROM pdf_pages WHERE scope = ? AND path = ?', (scope, source))
                    connection.executemany(
                        'INSERT INTO pdf_pages (scope, path, page, text) VALUES (?, ?, ?, ?)',
                        ((scope, source, page['page'], page['text']) for page in outcome['pages']),
                    )

            reasons = sorted(walk.reasons)
            coverage = sorted(set(reasons) | ({'file_errors'} if file_errors else set()))
            if not coverage:
                # Only a trusted, fully processed inventory can prove a deletion.
                removed = previous.keys() - seen.keys()
                connection.executemany(
                    'DELETE FROM documents WHERE scope = ? AND path = ?', ((scope, name) for name in removed),
                )
                report['removed'] = len(removed)
            now = datetime.now(timezone.utc).isoformat(timespec='seconds')
            previous_complete_at = state['complete_at'] if state and state['index_version'] >= INDEX_VERSION else None
            complete_at = previous_complete_at if coverage else now
            connection.execute(
                """INSERT INTO sync_state (scope, revision, synced_at, complete_at, reasons, index_version)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (scope) DO UPDATE SET revision = excluded.revision, synced_at = excluded.synced_at,
                complete_at = excluded.complete_at, reasons = excluded.reasons, index_version = excluded.index_version""",
                (scope, revision, now, complete_at, json.dumps(coverage), INDEX_VERSION),
            )
            return {
                **self._status(connection, scope), **report, 'file_errors': file_errors,
                'limit_reasons': [name for name in reasons if name.startswith('max_')],
                'scanned_directories': walk.scanned_directories, 'scanned_entries': walk.scanned_entries,
            }
