"""Incremental local passage embeddings and bounded exact cosine retrieval."""
import heapq
import math
import struct
from itertools import islice
from pathlib import PurePosixPath

from .content import source_lines, validate_keyword
from .embedding import get_encoder
from .index import DocumentIndex
from .pdf import PDF_SUFFIX
from .webdav import validate_budget


CHUNK_VERSION = 'source-lines-320-v1'
CHUNK_CHARS = 320

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS semantic_state (
        scope TEXT PRIMARY KEY, model TEXT NOT NULL, revision TEXT NOT NULL,
        dimension INTEGER NOT NULL, chunk_version TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS semantic_sources (
        scope TEXT NOT NULL, path TEXT NOT NULL, digest TEXT NOT NULL,
        PRIMARY KEY (scope, path)
    )""",
    """CREATE TABLE IF NOT EXISTS semantic_attempts (
        scope TEXT NOT NULL, path TEXT NOT NULL, digest TEXT NOT NULL, attempt INTEGER NOT NULL,
        PRIMARY KEY (scope, path)
    )""",
    """CREATE TABLE IF NOT EXISTS semantic_chunks (
        scope TEXT NOT NULL, path TEXT NOT NULL, ordinal INTEGER NOT NULL,
        page INTEGER, start_line INTEGER, end_line INTEGER,
        passage TEXT NOT NULL, vector BLOB NOT NULL,
        PRIMARY KEY (scope, path, ordinal),
        FOREIGN KEY (scope, path) REFERENCES semantic_sources(scope, path) ON DELETE CASCADE
    )""",
)

# Joining the live text snapshot makes stale vectors invisible even before a
# separate embedding sync cleans them up. Scope/account isolation is inherited.
READY_JOIN = """FROM semantic_sources s JOIN documents d
    ON d.scope = s.scope AND d.path = s.path AND d.digest = s.digest AND d.state = 'ready'"""


def _chunk_source(text, page=None):
    parts = []
    size = 0
    first = last = None

    def result():
        return page, (None if page is not None else first), (None if page is not None else last), '\n'.join(parts)

    for line, raw in enumerate(source_lines(text), 1):
        raw = raw.strip()
        if not raw:
            if parts:
                yield result()
                parts = []
                size = 0
            continue
        for offset in range(0, len(raw), CHUNK_CHARS):
            piece = raw[offset:offset + CHUNK_CHARS]
            if parts and size + 1 + len(piece) > CHUNK_CHARS:
                yield result()
                parts = []
                size = 0
            if not parts:
                first = line
            size += len(piece) + bool(parts)
            parts.append(piece)
            last = line
    if parts:
        yield result()


def _document_chunks(connection, scope, document):
    if PurePosixPath(document['path']).suffix.lower() == PDF_SUFFIX:
        for row in connection.execute(
            'SELECT page, text FROM pdf_pages WHERE scope = ? AND path = ? ORDER BY page',
            (scope, document['path']),
        ):
            yield from _chunk_source(row['text'], row['page'])
    else:
        row = connection.execute(
            'SELECT text FROM documents WHERE scope = ? AND path = ?', (scope, document['path']),
        ).fetchone()
        yield from _chunk_source(row['text'] or '')


def _unit_vector(values, dimension):
    vector = tuple(float(value) for value in values)
    if len(vector) != dimension or not all(math.isfinite(value) for value in vector):
        raise RuntimeError('Embedding returned an invalid vector.')
    norm = math.hypot(*vector)
    if norm == 0 or not math.isfinite(norm):
        raise RuntimeError('Embedding returned a zero or invalid vector norm.')
    return tuple(value / norm for value in vector)


class SemanticIndex:
    def __init__(self, settings, encoder=None):
        self.index = DocumentIndex(settings)
        self.encoder = encoder

    def _encoder(self):
        return self.encoder if self.encoder is not None else get_encoder()

    @staticmethod
    def _identity(encoder):
        return encoder.model, encoder.revision, encoder.dimension, CHUNK_VERSION

    @staticmethod
    def _saved_identity(connection, scope):
        if connection is None or not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'semantic_state'",
        ).fetchone():
            return None
        row = connection.execute(
            'SELECT model, revision, dimension, chunk_version FROM semantic_state WHERE scope = ?', (scope,),
        ).fetchone()
        return tuple(row) if row else None

    @staticmethod
    def _pending(connection, scope):
        return connection.execute(
            """SELECT d.path, d.digest FROM documents d
            LEFT JOIN semantic_sources s ON s.scope = d.scope AND s.path = d.path AND s.digest = d.digest
            LEFT JOIN semantic_attempts a ON a.scope = d.scope AND a.path = d.path AND a.digest = d.digest
            WHERE d.scope = ? AND d.state = 'ready' AND d.digest IS NOT NULL AND s.path IS NULL
            ORDER BY COALESCE(a.attempt, 0), COALESCE(d.size, 0), d.path""",
            (scope,),
        )

    @staticmethod
    def _counts(connection, scope, active):
        total = connection.execute(
            "SELECT COUNT(*) FROM documents WHERE scope = ? AND state = 'ready' AND digest IS NOT NULL", (scope,),
        ).fetchone()[0] if connection is not None else 0
        valid = connection.execute('SELECT COUNT(*) ' + READY_JOIN + ' WHERE s.scope = ?', (scope,)).fetchone()[0] if active else 0
        return valid, total - valid

    @staticmethod
    def _report(status, identity, valid, pending, reasons):
        reasons = sorted(set(status['coverage_reasons']) | set(reasons))
        return {
            **status, 'incomplete': bool(reasons), 'coverage_reasons': reasons,
            'model': identity[0] if identity else None, 'model_revision': identity[1] if identity else None,
            'dimension': identity[2] if identity else None, 'chunk_version': identity[3] if identity else None,
            'embedded_ready_documents': valid, 'pending_documents': pending,
            'pending_text_documents': status['pending_documents'],
        }

    def sync(self, path, rebuild=False, max_documents=50, max_chunks=192):
        scope = self.index._scope(path)
        validate_budget('max_documents', max_documents, 1, 500)
        validate_budget('max_chunks', max_chunks, 1, 2048)
        encoder = self._encoder()
        identity = self._identity(encoder)
        pack = struct.Struct(f'<{encoder.dimension}f')
        with self.index._connect(write=True) as connection:
            status = self.index._status(connection, scope)
            if not status['initialized']:
                raise ValueError('Run sync_index for this directory before generating embeddings.')
            for statement in SCHEMA:
                connection.execute(statement)
            reset = rebuild or self._saved_identity(connection, scope) != identity
            if reset:
                removed = connection.execute('DELETE FROM semantic_sources WHERE scope = ?', (scope,)).rowcount
                connection.execute('DELETE FROM semantic_attempts WHERE scope = ?', (scope,))
                connection.execute('INSERT OR REPLACE INTO semantic_state VALUES (?, ?, ?, ?, ?)', (scope, *identity))
            else:
                removed = connection.execute(
                    """DELETE FROM semantic_sources AS s WHERE s.scope = ? AND NOT EXISTS (
                        SELECT 1 FROM documents d WHERE d.scope = s.scope AND d.path = s.path
                        AND d.digest = s.digest AND d.state = 'ready'
                    )""",
                    (scope,),
                ).rowcount
                connection.execute(
                    """DELETE FROM semantic_attempts AS a WHERE a.scope = ? AND NOT EXISTS (
                        SELECT 1 FROM documents d WHERE d.scope = a.scope AND d.path = a.path
                        AND d.digest = a.digest AND d.state = 'ready'
                    )""",
                    (scope,),
                )
            attempt = connection.execute(
                'SELECT COALESCE(MAX(attempt), 0) + 1 FROM semantic_attempts WHERE scope = ?', (scope,),
            ).fetchone()[0]
            reasons = set()
            embedded = chunks_written = 0
            # Limit the rows before iterating because this transaction writes the
            # source table used to select pending documents.
            candidates = self._pending(connection, scope).fetchmany(max_documents + 1)
            if len(candidates) > max_documents:
                reasons.add('max_documents')
            for document in candidates[:max_documents]:
                source = document['path']
                chunks = list(islice(_document_chunks(connection, scope, document), max_chunks + 1))
                if len(chunks) > max_chunks:
                    reasons.add('document_chunk_limit')
                elif chunks_written + len(chunks) > max_chunks:
                    reasons.add('max_chunks')
                else:
                    vectors = [
                        pack.pack(*_unit_vector(vector, encoder.dimension))
                        for vector in encoder.passages([chunk[-1] for chunk in chunks])
                    ] if chunks else []
                    if len(vectors) != len(chunks):
                        raise RuntimeError('Embedding returned a different number of vectors than passages.')
                    connection.execute(
                        'INSERT INTO semantic_sources VALUES (?, ?, ?)', (scope, source, document['digest']),
                    )
                    connection.executemany(
                        'INSERT INTO semantic_chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                        ((scope, source, ordinal, *chunk, vector)
                         for ordinal, (chunk, vector) in enumerate(zip(chunks, vectors))),
                    )
                    connection.execute(
                        'DELETE FROM semantic_attempts WHERE scope = ? AND path = ?', (scope, source),
                    )
                    embedded += 1
                    chunks_written += len(chunks)
                    continue
                # A document skipped because of a budget waits behind newer
                # pending work on the next call, even when max_documents is 1.
                connection.execute(
                    'INSERT OR REPLACE INTO semantic_attempts VALUES (?, ?, ?, ?)',
                    (scope, source, document['digest'], attempt),
                )
            valid, pending = self._counts(connection, scope, True)
            if pending:
                reasons.add('embeddings_pending')
            return {
                **self._report(status, identity, valid, pending, reasons),
                'embedded_documents': embedded, 'embedded_chunks': chunks_written,
                'removed_documents': removed, 'reset': reset,
            }

    def search(self, query, path, max_results=5, max_scan_chunks=5000):
        scope = self.index._scope(path)
        validate_keyword(query)
        validate_budget('max_results', max_results, 1, 50)
        validate_budget('max_scan_chunks', max_scan_chunks, 1, 20000)
        with self.index._connect() as connection:
            status = self.index._status(connection, scope)
            saved = self._saved_identity(connection, scope)
            encoder = self._encoder() if saved is not None else None
            identity = self._identity(encoder) if encoder is not None else None
            active = saved is not None and saved == identity
            valid, pending = self._counts(connection, scope, active)
            reasons = set()
            if saved is None:
                reasons.add('embeddings_not_initialized')
            elif not active:
                reasons.add('embedding_model_changed')
            if pending:
                reasons.add('embeddings_pending')
            scanned = 0
            truncated = False
            results = []
            if active and valid:
                query_vector = _unit_vector(encoder.query(query), encoder.dimension)
                unpack = struct.Struct(f'<{encoder.dimension}f')
                cursor = connection.execute(
                    """SELECT c.path, c.page, c.start_line, c.end_line, c.passage, c.vector """
                    + READY_JOIN
                    + """ JOIN semantic_chunks c ON c.scope = s.scope AND c.path = s.path
                    WHERE s.scope = ? ORDER BY c.path, c.ordinal LIMIT ?""",
                    (scope, max_scan_chunks + 1),
                )

                def scored():
                    nonlocal scanned, truncated
                    for row in cursor:
                        if scanned >= max_scan_chunks:
                            truncated = True
                            return
                        scanned += 1
                        score = math.fsum(a * b for a, b in zip(query_vector, unpack.unpack(row['vector'])))
                        yield score, row

                for score, row in heapq.nlargest(max_results, scored(), key=lambda item: item[0]):
                    locator = {'page': row['page']} if row['page'] is not None else {
                        'start_line': row['start_line'], 'end_line': row['end_line'],
                    }
                    results.append({
                        'path': row['path'], **locator, 'snippet': row['passage'],
                        'score': round(min(1.0, max(-1.0, score)), 6),
                    })
            if truncated:
                reasons.add('max_scan_chunks')
            return {
                **self._report(status, identity or saved, valid, pending, reasons),
                'matches': results, 'scanned_chunks': scanned, 'truncated': truncated,
            }
