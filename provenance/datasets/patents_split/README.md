# Patent split

3,000 patent drawings: 1,800 training, 600 validation, and 600 test.
`images.csv` records the exact TIFF member, subset, output PNG filename, PNG
SHA-256, patent group, and original metadata, including the ZIP member within
the original USPTO archive.

Required files (SHA-256):

| File | SHA-256 |
| --- | --- |
| `I20200128.tar` (original USPTO PTGRDT release) | `1ae42bd7fceb110a339794d2ea35ca383eb9be77f89de091ffac9d48bebaadbb` |
| `images.csv` (this directory) | `fc781c377b8f46b1e4a55beb8dcbdae493c90133639610332497ced3bad74402` |

From the repository root, using Python 3.11 or newer and Pillow 12.3.0
(`pip install pillow==12.3.0`, also pinned in `requirements.txt`):

```sh
python data_preparation/reproduce_patents_split.py replay /path/to/I20200128.tar datasets/patents_split
python data_preparation/reproduce_patents_split.py verify datasets/patents_split
```

The destination must be new. Replay extracts the recorded TIFFs from the nested
patent ZIPs, converts them losslessly to PNG, checks every PNG against its saved
SHA-256, and writes an `images.csv` for each subset. Verification checks image
hashes and assignments using only the Python standard library.
