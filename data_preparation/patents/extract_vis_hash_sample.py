from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import re
import shutil
import sys
import tarfile
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ARCHIVE = SCRIPT_DIR / "I20200128.tar"
DEFAULT_OUTPUT = SCRIPT_DIR / "vis_hash_sample_1000"
EXPECTED_VIS_HASH_PATENTS = 560
EXPECTED_VIS_HASH_DRAWINGS = 4276

CSV_FIELDS = [
    "sample_rank",
    "is_selected",
    "patent_number",
    "grant_date",
    "grant_date_raw",
    "application_number",
    "application_type",
    "publication_country",
    "publication_kind",
    "figure_number",
    "figure_xml_num",
    "figure_id",
    "image_id",
    "drawing_filename",
    "image_format",
    "image_width_mm",
    "image_height_mm",
    "source_archive",
    "source_archive_sha256",
    "source_archive_member",
    "source_zip_member",
    "source_xml_member",
    "source_xml_file",
    "output_relative_path",
    "image_sha256",
    "image_size_bytes",
]


@dataclass(frozen=True)
class DrawingCandidate:
    patent_number: str
    grant_date: str
    grant_date_raw: str
    application_number: str
    application_type: str
    publication_country: str
    publication_kind: str
    figure_number: str
    figure_xml_num: str
    figure_id: str
    image_id: str
    drawing_filename: str
    image_format: str
    image_width_mm: str
    image_height_mm: str
    source_archive_member: str
    source_zip_member: str
    source_xml_member: str
    source_xml_file: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract a random, provenance-preserving VisHash image sample."
    )
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument(
        "--all",
        action="store_true",
        help="Extract every eligible drawing in the validated VisHash population.",
    )
    parser.add_argument(
        "--output-format",
        choices=("tif", "png"),
        default="tif",
        help="Format written to the output directory (default: tif).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20200128,
        help="Seed for random.sample (default: 20200128).",
    )
    parser.add_argument(
        "--expected-patents",
        type=int,
        default=EXPECTED_VIS_HASH_PATENTS,
        help="Expected design-patent count; use 0 to disable the check.",
    )
    parser.add_argument(
        "--expected-drawings",
        type=int,
        default=EXPECTED_VIS_HASH_DRAWINGS,
        help="Expected drawing count; use 0 to disable the check.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace files previously generated in the exact output directory.",
    )
    return parser.parse_args()


def local_name(tag: str) -> str:
    """Return an XML tag name without a namespace prefix."""

    return tag.rsplit("}", 1)[-1].casefold()


def child_text(element: ElementTree.Element | None, name: str) -> str:
    if element is None:
        return ""
    for child in element:
        if local_name(child.tag) == name.casefold():
            return (child.text or "").strip()
    return ""


def first_descendant(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    for descendant in element.iter():
        if local_name(descendant.tag) == name.casefold():
            return descendant
    return None


def iso_date(raw_date: str) -> str:
    if not raw_date:
        return ""
    try:
        return datetime.strptime(raw_date, "%Y%m%d").date().isoformat()
    except ValueError:
        return raw_date


def is_design_application(root: ElementTree.Element) -> tuple[str, str] | None:
    """Return (application type, application number) for a design grant."""

    for reference in root.iter():
        if local_name(reference.tag) != "application-reference":
            continue
        application_type = reference.attrib.get("appl-type", "").strip().casefold()
        if application_type != "design":
            continue
        document_id = first_descendant(reference, "document-id")
        application_number = child_text(document_id, "doc-number")
        return application_type, application_number
    return None


def publication_fields(root: ElementTree.Element) -> tuple[str, str, str, str]:
    reference = first_descendant(root, "publication-reference")
    document_id = first_descendant(reference, "document-id") if reference is not None else None
    country = child_text(document_id, "country")
    number = child_text(document_id, "doc-number")
    kind = child_text(document_id, "kind")
    raw_date = child_text(document_id, "date")
    if not raw_date:
        raw_date = root.attrib.get("date-publ", "").strip()
    return country, number, kind, raw_date


def figure_number(raw_number: str) -> str:
    if not raw_number:
        return ""
    try:
        return str(int(raw_number) + 1)
    except ValueError:
        return raw_number


def zip_member_for_filename(zip_names: list[str], filename: str) -> str:
    """Resolve XML's basename to the exact member path stored in the ZIP."""

    target = filename.replace("\\", "/").casefold()
    exact = [name for name in zip_names if name.replace("\\", "/").casefold() == target]
    if len(exact) == 1:
        return exact[0]

    basename = Path(filename).name.casefold()
    matches = [name for name in zip_names if Path(name).name.casefold() == basename]
    if len(matches) != 1:
        raise ValueError(
            f"Could not resolve XML drawing file {filename!r}; matches={matches}"
        )
    return matches[0]


def drawing_elements(root: ElementTree.Element) -> Iterable[tuple[ElementTree.Element | None, ElementTree.Element]]:
    """Yield each drawing image together with its XML figure parent."""

    drawings_sections = [
        element for element in root.iter() if local_name(element.tag) == "drawings"
    ]
    for drawings in drawings_sections:
        figures = [
            child for child in drawings if local_name(child.tag) == "figure"
        ]
        if figures:
            for figure in figures:
                for image in figure.iter():
                    if local_name(image.tag) == "img":
                        yield figure, image
        else:
            for image in drawings.iter():
                if local_name(image.tag) == "img":
                    yield None, image


def parse_patent_zip(
    archive_member: str,
    zip_bytes: bytes,
) -> list[DrawingCandidate]:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as patent_zip:
        zip_names = [name for name in patent_zip.namelist() if not name.endswith("/")]
        xml_names = [name for name in zip_names if name.casefold().endswith(".xml")]
        if len(xml_names) != 1:
            raise ValueError(f"Expected one XML member in {archive_member}, found {xml_names}")
        xml_member = xml_names[0]
        xml_bytes = patent_zip.read(xml_member)

    root = ElementTree.fromstring(xml_bytes)
    design = is_design_application(root)
    if design is None:
        return []
    application_type, application_number = design
    publication_country, patent_number, publication_kind, grant_date_raw = publication_fields(root)
    if not patent_number:
        raise ValueError(f"No publication doc-number in {archive_member}")

    candidates: list[DrawingCandidate] = []
    for figure, image in drawing_elements(root):
        if image.attrib.get("img-content", "").strip().casefold() != "drawing":
            continue
        drawing_filename = image.attrib.get("file", "").strip()
        if not drawing_filename:
            raise ValueError(f"Drawing image without file attribute in {xml_member}")
        zip_member = zip_member_for_filename(zip_names, drawing_filename)
        raw_figure_num = figure.attrib.get("num", "").strip() if figure is not None else ""
        candidates.append(
            DrawingCandidate(
                patent_number=patent_number,
                grant_date=iso_date(grant_date_raw),
                grant_date_raw=grant_date_raw,
                application_number=application_number,
                application_type=application_type,
                publication_country=publication_country,
                publication_kind=publication_kind,
                figure_number=figure_number(raw_figure_num),
                figure_xml_num=raw_figure_num,
                figure_id=figure.attrib.get("id", "").strip() if figure is not None else "",
                image_id=image.attrib.get("id", "").strip(),
                drawing_filename=Path(drawing_filename.replace("\\", "/")).name,
                image_format=image.attrib.get("img-format", "").strip(),
                image_width_mm=image.attrib.get("wi", "").strip(),
                image_height_mm=image.attrib.get("he", "").strip(),
                source_archive_member=archive_member,
                source_zip_member=zip_member,
                source_xml_member=xml_member,
                source_xml_file=root.attrib.get("file", "").strip(),
            )
        )
    return candidates


def is_design_zip(member_name: str) -> bool:
    normalized = member_name.replace("\\", "/")
    return "/DESIGN/" in normalized.upper() and normalized.casefold().endswith(".zip")


def scan_population(archive_path: Path) -> tuple[list[DrawingCandidate], dict[str, int]]:
    candidates: list[DrawingCandidate] = []
    stats = Counter()
    with tarfile.open(archive_path, mode="r") as source_tar:
        for member in source_tar:
            if not member.isfile() or not is_design_zip(member.name):
                continue
            stats["design_zip_members"] += 1
            extracted = source_tar.extractfile(member)
            if extracted is None:
                raise ValueError(f"Could not read tar member {member.name}")
            try:
                patent_candidates = parse_patent_zip(member.name, extracted.read())
            except (ElementTree.ParseError, OSError, ValueError, zipfile.BadZipFile) as error:
                raise ValueError(f"Could not parse {member.name}: {error}") from error
            if patent_candidates:
                stats["design_patents"] += 1
            candidates.extend(patent_candidates)
    candidates.sort(
        key=lambda item: (
            item.patent_number,
            item.drawing_filename.casefold(),
            item.source_archive_member,
            item.source_zip_member,
        )
    )
    stats["drawing_images"] = len(candidates)
    return candidates, dict(stats)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def normalise_relative_path(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def prepare_output(output_dir: Path, overwrite: bool) -> None:
    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Output directory is not empty: {output_dir}. "
                "Choose another --output-dir or pass --overwrite."
            )
        images_dir = output_dir / "images"
        if images_dir.is_dir():
            shutil.rmtree(images_dir)
        for filename in (
            "sample_manifest.csv",
            "population_manifest.csv",
            "selection_summary.json",
        ):
            (output_dir / filename).unlink(missing_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "images").mkdir(parents=True, exist_ok=True)


def candidate_row(
    candidate: DrawingCandidate,
    *,
    sample_rank: int = 0,
    is_selected: bool = False,
    source_archive: str,
    archive_sha256: str,
    output_relative_path: str = "",
    image_sha256: str = "",
    image_size_bytes: int = 0,
) -> dict[str, object]:
    row = asdict(candidate)
    row.update(
        {
            "sample_rank": sample_rank or "",
            "is_selected": int(is_selected),
            "source_archive": source_archive,
            "source_archive_sha256": archive_sha256,
            "output_relative_path": output_relative_path,
            "image_sha256": image_sha256,
            "image_size_bytes": image_size_bytes or "",
        }
    )
    return row


def write_csv(path: Path, rows: Iterable[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def safe_filename_component(value: str, label: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]", "_", value)
    if not value or value in {".", ".."}:
        raise ValueError(f"Unsafe {label} for output filename: {value!r}")
    return value


def flat_output_filename(candidate: DrawingCandidate) -> str:
    patent = safe_filename_component(candidate.patent_number, "patent number")
    drawing = safe_filename_component(candidate.drawing_filename, "drawing filename")
    return f"{patent}__{drawing}"


def output_filename(candidate: DrawingCandidate, output_format: str) -> str:
    if output_format == "tif":
        return flat_output_filename(candidate)
    if output_format == "png":
        source_name = Path(flat_output_filename(candidate))
        return f"{source_name.stem}.png"
    raise ValueError(f"Unsupported output format: {output_format}")


def lossless_png_bytes(tiff_bytes: bytes, source_name: str) -> bytes:
    """Encode TIFF pixels as PNG and verify the decoded pixels are unchanged."""

    try:
        from PIL import Image, ImageChops
    except ImportError as error:
        raise ValueError("PNG output requires Pillow; install pillow==12.3.0 from requirements.txt") from error

    with Image.open(io.BytesIO(tiff_bytes)) as source_image:
        source_image.load()
        source_rgba = source_image.convert("RGBA")
        png_stream = io.BytesIO()
        source_image.save(png_stream, format="PNG", optimize=False)
    png_bytes = png_stream.getvalue()

    with Image.open(io.BytesIO(png_bytes)) as round_trip:
        round_trip.load()
        difference = ImageChops.difference(source_rgba, round_trip.convert("RGBA"))
        if difference.getbbox() is not None:
            raise ValueError(f"PNG conversion changed pixels for {source_name}")
    return png_bytes


def extract_selected(
    archive_path: Path,
    output_dir: Path,
    selected: list[DrawingCandidate],
    output_format: str,
) -> dict[DrawingCandidate, tuple[str, str, int]]:
    by_archive: dict[str, list[DrawingCandidate]] = defaultdict(list)
    for candidate in selected:
        by_archive[candidate.source_archive_member].append(candidate)

    extracted: dict[DrawingCandidate, tuple[str, str, int]] = {}
    with tarfile.open(archive_path, mode="r") as source_tar:
        for member in source_tar:
            if member.name not in by_archive:
                continue
            tar_file = source_tar.extractfile(member)
            if tar_file is None:
                raise ValueError(f"Could not read selected tar member {member.name}")
            with zipfile.ZipFile(io.BytesIO(tar_file.read())) as patent_zip:
                for candidate in by_archive[member.name]:
                    source_data = patent_zip.read(candidate.source_zip_member)
                    if len(source_data) < 4 or source_data[:4] not in (b"II*\x00", b"MM\x00*"):
                        raise ValueError(
                            f"Selected image is not a classic TIFF: {candidate.source_zip_member}"
                        )
                    data = (
                        lossless_png_bytes(source_data, candidate.source_zip_member)
                        if output_format == "png"
                        else source_data
                    )
                    output_path = output_dir / "images" / output_filename(candidate, output_format)
                    output_path.write_bytes(data)
                    extracted[candidate] = (
                        normalise_relative_path(output_path, output_dir),
                        hashlib.sha256(data).hexdigest(),
                        len(data),
                    )
    missing = [candidate for candidate in selected if candidate not in extracted]
    if missing:
        raise ValueError(f"Did not extract {len(missing)} selected images")
    return extracted


def run(args: argparse.Namespace) -> int:
    archive_path = args.archive.resolve()
    output_dir = args.output_dir.resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(f"PTGRDT tar does not exist: {archive_path}")
    if args.count < 1:
        raise ValueError("--count must be positive")

    print(f"Scanning design ZIPs in {archive_path}...", flush=True)
    candidates, population_stats = scan_population(archive_path)
    patent_count = population_stats.get("design_patents", 0)
    drawing_count = population_stats.get("drawing_images", 0)
    if args.expected_patents and patent_count != args.expected_patents:
        raise ValueError(
            f"VisHash patent check failed: found {patent_count}, "
            f"expected {args.expected_patents}"
        )
    if args.expected_drawings and drawing_count != args.expected_drawings:
        raise ValueError(
            f"VisHash drawing check failed: found {drawing_count}, "
            f"expected {args.expected_drawings}"
        )
    if args.all:
        args.count = drawing_count
    if args.count > drawing_count:
        raise ValueError(f"Requested {args.count} images, but only {drawing_count} exist")

    archive_sha256 = sha256_file(archive_path)
    rng = random.Random(args.seed)
    selected = rng.sample(candidates, args.count)
    selected.sort(
        key=lambda item: (
            item.patent_number,
            item.drawing_filename.casefold(),
            item.source_archive_member,
            item.source_zip_member,
        )
    )

    prepare_output(output_dir, args.overwrite)
    print(f"Extracting {len(selected):,} selected TIFFs...", flush=True)
    extracted = extract_selected(archive_path, output_dir, selected, args.output_format)
    source_archive = normalise_relative_path(archive_path, SCRIPT_DIR.parent)

    sample_rows = []
    selected_set = set(selected)
    for sample_rank, candidate in enumerate(selected, start=1):
        output_relative_path, image_sha256, image_size = extracted[candidate]
        sample_rows.append(
            candidate_row(
                candidate,
                sample_rank=sample_rank,
                is_selected=True,
                source_archive=source_archive,
                archive_sha256=archive_sha256,
                output_relative_path=output_relative_path,
                image_sha256=image_sha256,
                image_size_bytes=image_size,
            )
        )
    population_rows = [
        candidate_row(
            candidate,
            sample_rank=(
                next(
                    (index + 1 for index, selected_candidate in enumerate(selected) if selected_candidate == candidate),
                    0,
                )
                if candidate in selected_set
                else 0
            ),
            is_selected=candidate in selected_set,
            source_archive=source_archive,
            archive_sha256=archive_sha256,
            output_relative_path=extracted[candidate][0] if candidate in selected_set else "",
            image_sha256=extracted[candidate][1] if candidate in selected_set else "",
            image_size_bytes=extracted[candidate][2] if candidate in selected_set else 0,
        )
        for candidate in candidates
    ]
    write_csv(output_dir / "sample_manifest.csv", sample_rows)
    write_csv(output_dir / "population_manifest.csv", population_rows)

    patent_sample_counts = Counter(candidate.patent_number for candidate in selected)
    summary = {
        "source": {
            "archive": source_archive,
            "archive_sha256": archive_sha256,
            "archive_size_bytes": archive_path.stat().st_size,
            "design_prefix": "DESIGN",
            "xml_filter": "application-reference/@appl-type = 'design'",
            "image_filter": "drawings//img/@img-content = 'drawing'",
        },
        "vis_hash_population_check": {
            "design_patents": patent_count,
            "drawing_images": drawing_count,
            "expected_design_patents": args.expected_patents or None,
            "expected_drawing_images": args.expected_drawings or None,
            "matches_expected": (
                (not args.expected_patents or patent_count == args.expected_patents)
                and (not args.expected_drawings or drawing_count == args.expected_drawings)
            ),
        },
        "sampling": {
            "method": "uniform sampling without replacement",
            "python_random_generator": "random.Random",
            "seed": args.seed,
            "sample_size": len(selected),
            "patents_represented": len(patent_sample_counts),
            "images_per_patent_in_sample": dict(sorted(patent_sample_counts.items())),
        },
        "outputs": {
            "sample_manifest": "sample_manifest.csv",
            "population_manifest": "population_manifest.csv",
            "image_root": f"images/<patent_number>__<drawing_stem>.{args.output_format}",
            "output_format": args.output_format,
        },
        "validation": {
            "selected_files_extracted": len(extracted),
            "sample_manifest_rows": len(sample_rows),
            "population_manifest_rows": len(population_rows),
            "source_images_are_tiff": True,
            "output_files_match_requested_format": True,
            "png_pixel_round_trip_verified": args.output_format == "png",
        },
    }
    with (output_dir / "selection_summary.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, indent=2, sort_keys=True)
        stream.write("\n")

    print(
        f"Done: {len(selected):,} images from {len(patent_sample_counts):,} patents "
        f"under {output_dir}",
        flush=True,
    )
    print(f"Population: {patent_count:,} patents, {drawing_count:,} drawings", flush=True)
    return 0


def main() -> int:
    try:
        return run(parse_args())
    except (FileExistsError, FileNotFoundError, ValueError, OSError, tarfile.TarError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
