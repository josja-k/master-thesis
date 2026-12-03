"""Reconstruct the published image splits from their CSV assignments."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('source_member', 'split', 'filename', 'sha256', 'source_group', 'original_metadata')
COUNTS = (('train', 1800), ('validation', 600), ('test', 600))


@dataclass(frozen=True)
class Dataset:
    name: str
    archive: str
    archive_sha256: str
    csv_sha256: str
    counts: tuple = COUNTS

    @property
    def records(self):
        return ROOT / 'provenance/datasets' / f'{self.name}_split'


DATASETS = {
    'mirflickr': Dataset(
        'mirflickr', 'mirflickr25k.zip',
        'e0d5b222ddd078a9be551c2a2b90e17cb3aa90d0a67f775545f31aad05787881',
        '28c4f73f0d1e9e991df88cbd586e66e361203ec0a422182607bd6692d252e746'),
    'patents': Dataset(
        'patents', 'I20200128.tar',
        '1ae42bd7fceb110a339794d2ea35ca383eb9be77f89de091ffac9d48bebaadbb',
        'fc781c377b8f46b1e4a55beb8dcbdae493c90133639610332497ced3bad74402'),
}


def file_digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_path(root, relative):
    path = PurePosixPath(relative)
    if (not relative or path.is_absolute() or '\\' in relative or ':' in relative
            or any(part in ('', '.', '..') for part in relative.split('/'))):
        raise ValueError(f'Unsafe relative path: {relative}')
    return Path(root).joinpath(*path.parts)


def image_path(row):
    return f"{row['split']}/images/{row['filename']}"


def read_csv(path):
    with Path(path).open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(FIELDS):
            raise ValueError(f'Unexpected CSV columns: {path}')
        return list(reader)


def load_assignments(dataset, index=None):
    index = Path(index) if index is not None else dataset.records / 'images.csv'
    if file_digest(index) != dataset.csv_sha256:
        raise ValueError(f'Assignment CSV checksum mismatch: {index}')
    rows = read_csv(index)
    if Counter(row['split'] for row in rows) != dict(dataset.counts):
        raise ValueError('Incorrect split counts')
    for key in ('source_member', 'sha256'):
        if len({row[key] for row in rows}) != len(rows):
            raise ValueError(f'Duplicate {key} in assignment CSV')
    if len({image_path(row) for row in rows}) != len(rows):
        raise ValueError('Duplicate destination image path')
    groups = defaultdict(set)
    for row in rows:
        if any(not row.get(field) for field in FIELDS) or None in row:
            raise ValueError('Incomplete assignment row')
        safe_path(Path('.'), row['source_member'])
        safe_path(Path('.'), image_path(row))
        if PurePosixPath(row['filename']).name != row['filename']:
            raise ValueError(f"Invalid image filename: {row['filename']}")
        if len(row['sha256']) != 64 or any(c not in '0123456789abcdef' for c in row['sha256']):
            raise ValueError('Invalid image SHA-256')
        metadata = json.loads(row['original_metadata'])
        if not isinstance(metadata, dict):
            raise ValueError('Expected an original metadata object')
        if dataset.name == 'patents':
            safe_path(Path('.'), metadata['source_archive_member'])
            if metadata['source_zip_member'] != row['source_member']:
                raise ValueError('Patent TIFF member differs from recorded source member')
            if metadata['source_archive_sha256'] != dataset.archive_sha256:
                raise ValueError('Patent source archive checksum differs from recorded archive')
        groups[row['source_group']].add(row['split'])
    if any(len(splits) > 1 for splits in groups.values()):
        raise ValueError('Source group occurs in multiple splits')
    return index, rows


def metadata_members(dataset, rows):
    """Preserve the supplied MIRFLICKR documentation and per-image metadata."""
    if dataset.name != 'mirflickr':
        return []
    members = {'mirflickr/doc/common_tags.txt', 'mirflickr/doc/owner_ids.txt', 'mirflickr/doc/readme.txt'}
    for row in rows:
        number = PurePosixPath(row['source_member']).stem.removeprefix('im')
        for category, stem in (('license', 'license'), ('exif', 'exif'), ('exif_raw', 'exif'),
                               ('tags', 'tags'), ('tags_raw', 'tags')):
            members.add(f'mirflickr/meta/{category}/{stem}{number}.txt')
    return sorted(members)


def write_csv(path, rows):
    with Path(path).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def verify_directory(directory, dataset, index=None):
    directory = Path(directory)
    _, rows = load_assignments(dataset, index)
    if file_digest(directory / 'images.csv') != dataset.csv_sha256:
        raise ValueError('Output assignment CSV checksum mismatch')
    expected = {image_path(row) for row in rows}
    actual = {path.relative_to(directory).as_posix()
              for split, _ in dataset.counts
              for path in (directory / split / 'images').rglob('*') if path.is_file()}
    if actual != expected:
        raise ValueError(f'Image inventory mismatch: missing={expected-actual}, extra={actual-expected}')
    for row in rows:
        relative = image_path(row)
        if file_digest(safe_path(directory, relative)) != row['sha256']:
            raise ValueError(f'Image checksum mismatch: {relative}')
    for split, _ in dataset.counts:
        if read_csv(directory / split / 'images.csv') != [row for row in rows if row['split'] == split]:
            raise ValueError(f'Split CSV differs from recorded assignments: {split}')
    for member in metadata_members(dataset, rows):
        if not safe_path(directory / 'source_metadata', member).is_file():
            raise ValueError(f'Missing source metadata: {member}')
    return {'images': len(rows), 'split_counts': dict(dataset.counts)}


def write_image(destination, row, data):
    if hashlib.sha256(data).hexdigest() != row['sha256']:
        raise ValueError(f"Source image checksum mismatch: {row['source_member']}")
    target = safe_path(destination, image_path(row))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def extract_patents(source, destination, rows):
    from patents.extract_vis_hash_sample import lossless_png_bytes

    required = defaultdict(list)
    for row in rows:
        metadata = json.loads(row['original_metadata'])
        required[metadata['source_archive_member']].append(row)
    seen = set()
    with tarfile.open(source, 'r:') as archive:
        for member in archive:
            if member.name not in required:
                continue
            if member.name in seen:
                raise ValueError(f'Ambiguous patent ZIP member: {member.name}')
            seen.add(member.name)
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f'Cannot read patent ZIP: {member.name}')
            with stream, zipfile.ZipFile(io.BytesIO(stream.read())) as patent:
                counts = Counter(patent.namelist())
                for row in required[member.name]:
                    tiff_member = row['source_member']
                    if counts[tiff_member] != 1:
                        raise ValueError(f'Missing or ambiguous TIFF member: {tiff_member}')
                    data = lossless_png_bytes(patent.read(tiff_member), tiff_member)
                    write_image(destination, row, data)
    if seen != required.keys():
        raise ValueError(f'Missing patent ZIPs: {set(required) - seen}')


def extract_photographs(source, destination, dataset, rows):
    metadata = metadata_members(dataset, rows)
    with zipfile.ZipFile(source) as archive:
        required = {row['source_member'] for row in rows} | set(metadata)
        counts = Counter(archive.namelist())
        if any(counts[name] != 1 for name in required):
            raise ValueError('Source archive has missing or ambiguous required members')
        for row in rows:
            write_image(destination, row, archive.read(row['source_member']))
        for member in metadata:
            target = safe_path(destination / 'source_metadata', member)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))


def replay(source, destination, dataset, index=None):
    source, destination = Path(source), Path(destination)
    index, rows = load_assignments(dataset, index)
    if file_digest(source) != dataset.archive_sha256:
        raise ValueError('Source archive checksum mismatch')
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    if dataset.name == 'patents':
        extract_patents(source, destination, rows)
    else:
        extract_photographs(source, destination, dataset, rows)
    (destination / 'images.csv').write_bytes(index.read_bytes())
    for split, _ in dataset.counts:
        (destination / split).mkdir(exist_ok=True)
        write_csv(destination / split / 'images.csv', [row for row in rows if row['split'] == split])
    readme = index.with_name('README.md')
    if readme.is_file():
        (destination / 'README.md').write_bytes(readme.read_bytes())
    return verify_directory(destination, dataset, index)


def main(name):
    dataset = DATASETS[name]
    parser = argparse.ArgumentParser(description=f'Reproduce or verify the recorded {name} image split.')
    commands = parser.add_subparsers(dest='command', required=True)
    replay_parser = commands.add_parser('replay', help='Reconstruct the exact images listed in the assignment CSV')
    replay_parser.add_argument('source', type=Path, help=f'Original {dataset.archive} archive')
    replay_parser.add_argument('destination', type=Path, help='New output directory')
    replay_parser.add_argument('--images', type=Path, default=dataset.records / 'images.csv', help='Recorded assignment CSV')
    verify_parser = commands.add_parser('verify', help='Check image hashes, assignments, and source groups')
    verify_parser.add_argument('directory', type=Path)
    verify_parser.add_argument('--images', type=Path, default=dataset.records / 'images.csv', help='Recorded assignment CSV')
    args = parser.parse_args()
    if args.command == 'replay':
        result = replay(args.source, args.destination, dataset, args.images)
    else:
        result = verify_directory(args.directory, dataset, args.images)
    print(json.dumps(result, indent=2))
