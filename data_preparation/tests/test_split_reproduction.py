import csv
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import zipfile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import split_reproduction as splits


class SplitReproductionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def fixture(self, name='patents'):
        folder = self.root / name
        folder.mkdir()
        source = folder / ('source.tar' if name == 'patents' else 'source.zip')
        index = folder / 'images.csv'
        rows, contents, tiffs = [], {}, {}
        for number, split in enumerate(('train', 'validation', 'test'), 1):
            filename = f'im{number}.jpg' if name == 'mirflickr' else f'patent{number}.png'
            member = f'mirflickr/{filename}' if name == 'mirflickr' else f'PATENT/{number}.TIF'
            data = f'original image bytes {number}'.encode()
            metadata = {'License': 'retained metadata'}
            if name == 'patents':
                image = Image.new('RGB', (4 + number, 5), (number * 20, 40, 60))
                png, tiff = io.BytesIO(), io.BytesIO()
                image.save(png, format='PNG', optimize=False)
                image.save(tiff, format='TIFF')
                data = png.getvalue()
                tiffs[member] = tiff.getvalue()
                metadata.update(source_archive_member='DESIGN/PATENT.ZIP', source_zip_member=member)
            contents[member] = data
            rows.append({'source_member': member, 'split': split, 'filename': filename,
                         'sha256': hashlib.sha256(data).hexdigest(), 'source_group': str(number),
                         'original_metadata': json.dumps(metadata)})
        dataset = replace(splits.DATASETS[name], counts=(('train', 1), ('validation', 1), ('test', 1)))
        for member in splits.metadata_members(dataset, rows):
            contents[member] = f'supplied documentation: {member}'.encode()
        if name == 'patents':
            nested = io.BytesIO()
            with zipfile.ZipFile(nested, 'w') as archive:
                for member, data in tiffs.items():
                    archive.writestr(member, data)
            with tarfile.open(source, 'w') as archive:
                member = tarfile.TarInfo('DESIGN/PATENT.ZIP')
                member.size = len(nested.getvalue())
                archive.addfile(member, io.BytesIO(nested.getvalue()))
            for row in rows:
                metadata = json.loads(row['original_metadata'])
                metadata['source_archive_sha256'] = splits.file_digest(source)
                row['original_metadata'] = json.dumps(metadata)
        else:
            with zipfile.ZipFile(source, 'w') as archive:
                for member, data in contents.items():
                    archive.writestr(member, data)
        self.write_index(index, rows)
        dataset = replace(dataset, archive_sha256=splits.file_digest(source), csv_sha256=splits.file_digest(index))
        return dataset, source, index, rows, contents

    def write_index(self, path, rows):
        with path.open('w', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames=splits.FIELDS)
            writer.writeheader()
            writer.writerows(rows)

    def test_replay_preserves_images_assignments_and_photograph_licenses(self):
        for name in ('patents', 'mirflickr'):
            with self.subTest(dataset=name):
                dataset, source, index, rows, contents = self.fixture(name)
                destination = self.root / f'{name}_output'
                result = splits.replay(source, destination, dataset, index)
                self.assertEqual(result, {'images': 3, 'split_counts': {'train': 1, 'validation': 1, 'test': 1}})
                self.assertEqual((destination / 'images.csv').read_bytes(), index.read_bytes())
                for row in rows:
                    self.assertEqual((destination / row['split'] / 'images' / row['filename']).read_bytes(),
                                     contents[row['source_member']])
                    self.assertEqual(splits.read_csv(destination / row['split'] / 'images.csv'), [row])
                for member in splits.metadata_members(dataset, rows):
                    self.assertEqual((destination / 'source_metadata' / member).read_bytes(), contents[member])
                self.assertFalse((destination / 'provenance.json').exists())
                self.assertFalse((destination / 'split_summary.json').exists())

    def test_rejects_changed_csv_and_source_archive_before_creating_destination(self):
        dataset, source, index, _, _ = self.fixture()
        destination = self.root / 'output'
        original_csv = index.read_bytes()
        index.write_bytes(original_csv + b'\n')
        with self.assertRaisesRegex(ValueError, 'CSV checksum'):
            splits.replay(source, destination, dataset, index)
        self.assertFalse(destination.exists())
        index.write_bytes(original_csv)
        source.write_bytes(b'changed source archive')
        with self.assertRaisesRegex(ValueError, 'Source archive checksum'):
            splits.replay(source, destination, dataset, index)
        self.assertFalse(destination.exists())

    def test_checks_individual_source_image_hashes(self):
        dataset, source, index, rows, _ = self.fixture()
        rows[0]['sha256'] = '0' * 64
        self.write_index(index, rows)
        dataset = replace(dataset, csv_sha256=splits.file_digest(index))
        with self.assertRaisesRegex(ValueError, 'Source image checksum'):
            splits.replay(source, self.root / 'output', dataset, index)

    def test_rejects_cross_split_source_groups_and_unsafe_paths(self):
        dataset, _, index, rows, _ = self.fixture()
        rows[1]['source_group'] = rows[0]['source_group']
        self.write_index(index, rows)
        dataset = replace(dataset, csv_sha256=splits.file_digest(index))
        with self.assertRaisesRegex(ValueError, 'Source group'):
            splits.load_assignments(dataset, index)
        rows[1]['source_group'] = '2'
        rows[0]['filename'] = '../outside.png'
        self.write_index(index, rows)
        dataset = replace(dataset, csv_sha256=splits.file_digest(index))
        with self.assertRaisesRegex(ValueError, 'Unsafe relative path'):
            splits.load_assignments(dataset, index)

    def test_verification_detects_changed_images_extra_images_and_changed_split_csv(self):
        dataset, source, index, rows, _ = self.fixture()
        destination = self.root / 'output'
        splits.replay(source, destination, dataset, index)
        image = destination / 'train/images' / rows[0]['filename']
        original = image.read_bytes()
        image.write_bytes(b'changed image')
        with self.assertRaisesRegex(ValueError, 'Image checksum'):
            splits.verify_directory(destination, dataset, index)
        image.write_bytes(original)
        extra = image.with_name('unexpected.png')
        extra.write_bytes(b'extra image')
        with self.assertRaisesRegex(ValueError, 'inventory'):
            splits.verify_directory(destination, dataset, index)
        extra.unlink()
        self.write_index(destination / 'train/images.csv', [rows[1]])
        with self.assertRaisesRegex(ValueError, 'Split CSV'):
            splits.verify_directory(destination, dataset, index)

    def test_replay_does_not_overwrite_existing_destination(self):
        dataset, source, index, _, _ = self.fixture()
        destination = self.root / 'existing'
        destination.mkdir()
        sentinel = destination / 'keep.txt'
        sentinel.write_text('keep')
        with self.assertRaises(FileExistsError):
            splits.replay(source, destination, dataset, index)
        self.assertEqual(sentinel.read_text(), 'keep')

    def test_recorded_csvs_and_readmes_agree(self):
        for dataset in splits.DATASETS.values():
            with self.subTest(dataset=dataset.name):
                _, rows = splits.load_assignments(dataset)
                self.assertEqual(len(rows), 3000)
                readme = (dataset.records / 'README.md').read_text(encoding='utf-8')
                self.assertIn(dataset.archive_sha256, readme)
                self.assertIn(dataset.csv_sha256, readme)


if __name__ == '__main__':
    unittest.main()
