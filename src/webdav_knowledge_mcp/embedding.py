"""Optional CPU embeddings. Normal inference uses the local model cache only."""
import hashlib
import logging
import os
from functools import lru_cache
from importlib import import_module
from importlib.metadata import version
from pathlib import Path


MODEL = 'BAAI/bge-small-zh-v1.5'
DIMENSION = 512
QUERY_PREFIX = '为这个句子生成表示以用于检索相关文章：'


def model_cache():
    override = os.environ.get('NUTSTORE_EMBEDDING_CACHE')
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute():
            raise ValueError('NUTSTORE_EMBEDDING_CACHE must be an absolute path.')
        return path
    user_cache = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.cache'))
    return user_cache / 'webdav-knowledge-mcp' / 'embedding'


def _artifact_revision(backend):
    # FastEmbed 0.9 resolves the local snapshot here. Fingerprint actual
    # assets, so replacing the weights or tokenizer invalidates the vectors.
    model = backend.model
    directory = Path(model._model_dir)
    assets = [directory / model.model_description.model_file, *sorted(directory.glob('*.json'))]
    digest = hashlib.sha256()
    digest.update(f'fastembed {version("fastembed")}\n{QUERY_PREFIX}'.encode())
    for asset in assets:
        digest.update(asset.name.encode() + b'\0')
        with asset.open('rb') as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
    return digest.hexdigest()


class LocalEmbedding:
    model = MODEL
    dimension = DIMENSION

    def __init__(self, cache, *, download=False):
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise RuntimeError('Install webdav-knowledge-mcp[semantic] for local embeddings.') from exc
        try:
            self._backend = TextEmbedding(
                model_name=MODEL, cache_dir=str(cache), threads=2, cuda=False,
                local_files_only=not download,
            )
            self.revision = _artifact_revision(self._backend)
        except (ValueError, OSError, RuntimeError) as exc:
            if not download:
                raise RuntimeError('Local embedding model unavailable. Run python -m webdav_knowledge_mcp.embedding first.') from exc
            raise

    def passages(self, texts):
        return self._backend.embed(texts, batch_size=16)

    def query(self, text):
        return next(self._backend.embed([QUERY_PREFIX + text]))


@lru_cache(maxsize=1)
def _cached_encoder(cache):
    return LocalEmbedding(cache)


def get_encoder():
    return _cached_encoder(model_cache())


def preload_stdio_backend():
    # On Windows, the first NumPy DLL load can block while stdio reads its
    # input pipe. Import before starting that reader; keep model loading lazy.
    if os.name == 'nt':
        try:
            import_module('fastembed')
        except ImportError as exc:
            if exc.name != 'fastembed':
                logging.getLogger(__name__).warning('Optional semantic backend failed to load: %s', exc)


def main():
    os.environ.setdefault('HF_HUB_DISABLE_IMPLICIT_TOKEN', '1')
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
    encoder = LocalEmbedding(model_cache(), download=True)
    print(f'{encoder.model} ({encoder.dimension} dimensions), local revision {encoder.revision}')


if __name__ == '__main__':
    main()
