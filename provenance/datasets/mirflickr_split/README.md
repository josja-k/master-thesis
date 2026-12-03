# Photograph split

3,000 MIRFLICKR images: 1,800 training, 600 validation, and 600 test.
`images.csv` records the exact source image, subset, output filename, SHA-256,
photographer group, and original metadata, including licenses.

Required files (SHA-256):

| File | SHA-256 |
| --- | --- |
| `mirflickr25k.zip` (source archive) | `e0d5b222ddd078a9be551c2a2b90e17cb3aa90d0a67f775545f31aad05787881` |
| `images.csv` (this directory) | `28c4f73f0d1e9e991df88cbd586e66e361203ec0a422182607bd6692d252e746` |

From the repository root, using Python 3.11 or newer:

```sh
python data_preparation/reproduce_mirflickr_split.py replay /path/to/mirflickr25k.zip datasets/mirflickr_split
python data_preparation/reproduce_mirflickr_split.py verify datasets/mirflickr_split
```

The destination must be new. Replay copies the recorded images unchanged,
preserves the supplied documentation and image metadata under `source_metadata/`,
and writes an `images.csv` for each subset. Verification checks image hashes and
assignments against the recorded CSV.
