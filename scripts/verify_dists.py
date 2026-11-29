"""Check release archives against project metadata and write their SHA-256 manifest."""
import argparse
import hashlib
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath


def check_members(names):
    forbidden_dirs = {'.git', '.venv', '.cursor', '.nutstore-embedding', '.nutstore-index'}
    present = set()
    for name in names:
        path = PurePosixPath(name)
        present.add(path.name)
        if (forbidden_dirs.intersection(path.parts) or path.name.startswith(('.env', 'index-v1-'))
                or path.suffix in {'.onnx', '.sqlite', '.sqlite3', '.db'}):
            raise ValueError(f'Runtime data in distribution: {name}')
    missing = {'LICENSE', 'NOTICE'} - present
    if missing:
        raise ValueError(f'Missing attribution files: {", ".join(sorted(missing))}')


def read_metadata(path):
    if path.suffix == '.whl':
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            check_members(names)
            [metadata] = [name for name in names if name.endswith('.dist-info/METADATA')]
            return BytesParser().parsebytes(archive.read(metadata))

    with tarfile.open(path, 'r:gz') as archive:
        names = archive.getnames()
        check_members(names)
        [metadata] = [name for name in names if len(PurePosixPath(name).parts) == 2 and name.endswith('/PKG-INFO')]
        return BytesParser().parsebytes(archive.extractfile(metadata).read())


def verify(directory, project):
    [wheel] = directory.glob('*.whl')
    [sdist] = directory.glob('*.tar.gz')
    lines = []
    for artifact in sorted((wheel, sdist)):
        metadata = read_metadata(artifact)
        for field, expected in (('Name', project['name']), ('Version', project['version']),
                                ('License-Expression', project['license'])):
            if metadata[field] != expected:
                raise ValueError(f'{artifact.name} has an unexpected {field}: {metadata[field]!r}')
        with artifact.open('rb') as handle:
            digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        lines.append(f'{digest}  {artifact.name}\n')
        print(f'Verified {artifact.name}')
    (directory / 'SHA256SUMS').write_text(''.join(lines), encoding='ascii', newline='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, default=Path('dist'), nargs='?')
    args = parser.parse_args()
    with Path('pyproject.toml').open('rb') as handle:
        verify(args.directory, tomllib.load(handle)['project'])
