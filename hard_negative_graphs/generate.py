"""Render YAML graph definitions and write a labelled original/variant pair index."""

import argparse
import ast
import csv
import hashlib
import operator
import re
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib as mpl
import numpy as np
import yaml
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch
from PIL import Image, ImageFilter


AXES_REQUIRED = {"xlim", "ylim"}
AXES_OPTIONAL = {
    "title", "xlabel", "ylabel", "xticks", "yticks", "xticklabels",
    "yticklabels", "mode", "equal_aspect", "legend",
}
FIGURE_STYLE = {
    "size", "dpi", "background", "axes_background", "ink", "font_family",
    "font_size", "math_fontset", "grid", "grid_color", "grid_width", "grid_linestyle",
    "axis_width", "tick_direction", "legend_location", "legend_frame", "margins",
    "blur", "jpeg_quality",
}
STROKE = {"color", "linewidth", "linestyle", "alpha"}
FILL = {"facecolor", "edgecolor", "linewidth", "linestyle", "alpha", "hatch"}
TEXT_STYLE = {"color", "fontsize", "fontweight", "ha", "va"}
# Required content keys, optional content keys, and permitted style keys.
LAYERS = {
    "curve": ({"domain", "y"}, {"x", "samples", "label"}, STROKE),
    "polyline": ({"xy"}, {"label"}, STROKE),
    "points": (
        {"xy"}, {"labels", "label"},
        {"color", "marker", "markersize", "markeredgecolor", "markeredgewidth",
         "markerfacecolor", "alpha", "label_offset", "label_color", "label_size"},
    ),
    "polygon": ({"xy"}, {"label"}, FILL),
    "band": ({"domain", "upper"}, {"lower", "samples", "label"}, FILL),
    "bars": ({"x", "height"}, {"width", "bottom", "label"}, FILL),
    "text": ({"at", "text"}, set(), TEXT_STYLE),
    "arrow": ({"start", "end"}, set(), STROKE | {"mutation_scale"}),
}
OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow,
    ast.UAdd: operator.pos, ast.USub: operator.neg,
}
FUNCTIONS = {
    "sin": np.sin, "cos": np.cos, "tan": np.tan, "exp": np.exp, "log": np.log,
    "log10": np.log10, "sqrt": np.sqrt, "abs": np.abs, "floor": np.floor,
    "ceil": np.ceil, "arcsin": np.arcsin, "arccos": np.arccos, "arctan": np.arctan,
}


class DefinitionLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise ValueError(f"duplicate YAML key on or after line {node.start_mark.line + 1}")
        return mapping


def check_keys(mapping, where, required=(), optional=()):
    if not isinstance(mapping, dict) or any(not isinstance(key, str) for key in mapping):
        raise ValueError(f"{where} must be a mapping with string keys")
    missing = set(required) - mapping.keys()
    unknown = mapping.keys() - set(required) - set(optional)
    if missing or unknown:
        raise ValueError(f"{where}: missing keys {sorted(missing)}, unknown keys {sorted(unknown)}")


def check_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
        raise ValueError(f"invalid ID {value!r}, use lowercase letters, digits, hyphens and underscores")


def interval(value, name):
    bounds = np.asarray(value, dtype=float)
    if bounds.shape != (2,) or not np.isfinite(bounds).all() or bounds[0] >= bounds[1]:
        raise ValueError(f"{name} must contain two increasing finite numbers")
    return bounds


def evaluate(node, t):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return np.float64(node.value)
    if isinstance(node, ast.Name) and node.id in {"t", "pi", "e"}:
        return {"t": t, "pi": np.float64(np.pi), "e": np.float64(np.e)}[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.left, t), evaluate(node.right, t))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.operand, t))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in FUNCTIONS and len(node.args) == 1 and not node.keywords):
        return FUNCTIONS[node.func.id](evaluate(node.args[0], t))
    raise ValueError(f"unsupported expression element: {ast.unparse(node)}")


def values(expression, t):
    if type(expression) in (int, float):
        return np.full_like(t, expression)
    if not isinstance(expression, str):
        raise ValueError("an expression must be a number or a string")
    try:
        with np.errstate(all="ignore"):
            result = evaluate(ast.parse(expression, mode="eval").body, t)
    except SyntaxError as exc:
        raise ValueError(f"invalid expression {expression!r}") from exc
    result = np.broadcast_to(result, t.shape)
    return np.where(np.isfinite(result), result, np.nan)


def coordinates(layer):
    xy = np.asarray(layer["xy"], dtype=float)
    if xy.ndim != 2 or xy.shape[1] != 2 or not np.isfinite(xy).all():
        raise ValueError("xy must be a list of finite [x, y] pairs")
    return xy.T


def draw_layer(ax, layer, name):
    if not isinstance(layer, dict):
        raise ValueError("layer must be a mapping")
    kind = layer.get("type")
    if not isinstance(kind, str) or kind not in LAYERS:
        raise ValueError(f"{name}: unknown layer type {kind!r}")
    required, optional, style_keys = LAYERS[kind]
    check_keys(layer, name, required | {"type"}, optional | {"style"})
    style = layer.get("style", {})
    check_keys(style, f"{name}.style", optional=style_keys)
    style = style.copy()
    if "label" in layer:
        style["label"] = layer["label"]

    if kind in {"curve", "band"}:
        samples = layer.get("samples", 801)
        if type(samples) is not int or samples < 2:
            raise ValueError("samples must be an integer of at least 2")
        t = np.linspace(*interval(layer["domain"], "domain"), samples)
        if kind == "curve":
            x, y = values(layer.get("x", "t"), t), values(layer["y"], t)
            if not (np.isfinite(x) & np.isfinite(y)).any():
                raise ValueError("curve has no finite points")
            ax.plot(x, y, **style)
        else:
            upper, lower = values(layer["upper"], t), values(layer.get("lower", 0), t)
            if not (np.isfinite(upper) & np.isfinite(lower)).any():
                raise ValueError("band has no finite points")
            ax.fill_between(t, lower, upper, **style)
    elif kind == "polyline":
        ax.plot(*coordinates(layer), **style)
    elif kind == "polygon":
        ax.fill(*coordinates(layer), **style)
    elif kind == "points":
        x, y = coordinates(layer)
        offset = style.pop("label_offset", (6, 5))
        color = style.pop("label_color", mpl.rcParams["text.color"])
        size = style.pop("label_size", mpl.rcParams["font.size"])
        style.setdefault("marker", "o")
        ax.plot(x, y, linestyle="none", **style)
        if "labels" in layer:
            labels = layer["labels"]
            if not isinstance(labels, list) or len(labels) != len(x):
                raise ValueError("points.labels must have one entry per point")
            for px, py, label in zip(x, y, labels):
                if label is not None:
                    ax.annotate(label, (px, py), xytext=offset, textcoords="offset points",
                                color=color, fontsize=size)
    elif kind == "bars":
        ax.bar(layer["x"], layer["height"], width=layer.get("width", 0.8),
               bottom=layer.get("bottom", 0), **style)
    elif kind == "text":
        ax.text(*layer["at"], layer["text"], clip_on=True, **style)
    elif kind == "arrow":
        style.setdefault("mutation_scale", 12)
        ax.add_patch(FancyArrowPatch(layer["start"], layer["end"], arrowstyle="-|>",
                                     shrinkA=0, shrinkB=0, **style))


def configure_axes(ax, axes, style):
    xlim, ylim = interval(axes["xlim"], "xlim"), interval(axes["ylim"], "ylim")
    for axis_name in ("x", "y"):
        ticks = axes.get(f"{axis_name}ticks")
        labels = axes.get(f"{axis_name}ticklabels")
        if labels is not None and ticks is None:
            raise ValueError(f"{axis_name}ticklabels requires {axis_name}ticks")
        if ticks is not None:
            getattr(ax, f"set_{axis_name}ticks")(ticks, labels=labels)
    ax.set(xlim=xlim, ylim=ylim, title=axes.get("title", ""))
    if axes.get("equal_aspect", False):
        ax.set_aspect("equal")
    mode = axes.get("mode", "box")
    xlabel, ylabel = axes.get("xlabel", ""), axes.get("ylabel", "")
    if mode == "origin":
        if not (xlim[0] < 0 < xlim[1] and ylim[0] < 0 < ylim[1]):
            raise ValueError("origin axes require zero inside both axis limits")
        for spine in ("left", "bottom"):
            ax.spines[spine].set_position("zero")
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        if "yticklabels" not in axes:
            for position, tick in zip(ax.get_yticks(), ax.yaxis.get_major_ticks()):
                if position == 0:
                    tick.label1.set_visible(False)
        ax.annotate(xlabel, (1, 0), xycoords=("axes fraction", "data"),
                    xytext=(-2, 6), textcoords="offset points", ha="right", va="bottom")
        ax.annotate(ylabel, (0, 1), xycoords=("data", "axes fraction"),
                    xytext=(6, -1), textcoords="offset points", va="top")
    elif mode in {"box", "hidden"}:
        ax.set(xlabel=xlabel, ylabel=ylabel)
        if mode == "hidden":
            ax.set_axis_off()
    else:
        raise ValueError(f"unknown axes.mode {mode!r}")
    ax.set_axisbelow(True)
    if style.get("grid", False):
        ax.grid(True, color=style.get("grid_color", "#d8d8d8"),
                linewidth=style.get("grid_width", 0.6), linestyle=style.get("grid_linestyle", "-"))
    ax.tick_params(direction=style.get("tick_direction", "out"))


def save_png(canvas, destination, style):
    blur = float(style.get("blur", 0))
    quality = style.get("jpeg_quality")
    if not 0 <= blur < float("inf"):
        raise ValueError("style.blur must be a finite, non-negative radius in pixels")
    if quality is not None and (type(quality) is not int or not 1 <= quality <= 100):
        raise ValueError("style.jpeg_quality must be an integer from 1 to 100")

    if blur == 0 and quality is None:
        canvas.print_png(destination)
        pixels = canvas.buffer_rgba()
    else:
        canvas.draw()
        image = Image.fromarray(np.asarray(canvas.buffer_rgba()))
        if blur:
            image = image.filter(ImageFilter.GaussianBlur(blur))
        if quality is not None:
            alpha = image.getchannel("A")
            with BytesIO() as encoded:
                image.convert("RGB").save(encoded, format="JPEG", quality=quality)
                encoded.seek(0)
                with Image.open(encoded) as decoded:
                    image = decoded.convert("RGBA")
            image.putalpha(alpha)
        dpi = canvas.figure.dpi
        image.save(destination, dpi=(dpi, dpi))
        pixels = image.tobytes()

    digest = hashlib.sha256(str(canvas.get_width_height()).encode())
    digest.update(pixels)
    return digest.digest()


def render(graph, destination):
    axes, layers, style = graph["axes"], graph["layers"], graph.get("style", {})
    check_keys(axes, "axes", AXES_REQUIRED, AXES_OPTIONAL)
    check_keys(style, "style", optional=FIGURE_STYLE)
    ink = style.get("ink", "#222222")
    rc = {
        **mpl.rcParamsDefault,
        "font.family": style.get("font_family", "DejaVu Sans"),
        "font.size": style.get("font_size", 10),
        "mathtext.fontset": style.get("math_fontset", "dejavusans"),
        "text.color": ink, "axes.labelcolor": ink, "axes.edgecolor": ink,
        "xtick.color": ink, "ytick.color": ink, "axes.linewidth": style.get("axis_width", 0.8),
        "axes.formatter.useoffset": False, "text.usetex": False,
    }
    with mpl.rc_context(rc):
        figure = Figure(figsize=style.get("size", [5, 3.65]), dpi=style.get("dpi", 120),
                        facecolor=style.get("background", "white"))
        canvas = FigureCanvasAgg(figure)
        # Keep the data rectangle fixed when a label, title, or legend changes.
        plot_box = (0.15, 0.16, 0.81, 0.75)
        if "margins" in style:
            left, bottom, right, top = style["margins"]
            width, height = 1 - left - right, 1 - bottom - top
            if not (min(left, bottom, right, top) >= 0 and width > 0 and height > 0):
                raise ValueError("style.margins must leave a positive plot area inside the figure")
            plot_box = (left, bottom, width, height)
        ax = figure.add_axes(plot_box, facecolor=style.get("axes_background", "white"))
        for name, layer in layers.items():
            try:
                draw_layer(ax, layer, name)
            except (TypeError, ValueError, AttributeError, OverflowError) as exc:
                raise ValueError(f"layer {name!r}: {exc}") from exc
        configure_axes(ax, axes, style)
        if axes.get("legend", False):
            ax.legend(loc=style.get("legend_location", "upper left"),
                      frameon=style.get("legend_frame", False))
        digest = save_png(canvas, destination, style)
        figure.clear()
        return digest


def apply_variant(graph, variant):
    check_keys(variant, "variant", required={"kind", "changes"})
    kind, changes = variant["kind"], variant["changes"]
    if kind == "content":
        section, section_keys = "axes", AXES_REQUIRED | AXES_OPTIONAL
    elif kind == "visual":
        section, section_keys = "style", FIGURE_STYLE
    else:
        raise ValueError("kind must be content or visual")
    check_keys(changes, "changes", optional={section, "layers"})
    result = {**graph, "layers": graph["layers"].copy()}
    if section in changes:
        check_keys(changes[section], f"changes.{section}", optional=section_keys)
        result[section] = {**graph.get(section, {}), **changes[section]}

    layer_changes = changes.get("layers", {})
    check_keys(layer_changes, "changes.layers", optional=graph["layers"])
    for name, patch in layer_changes.items():
        layer = graph["layers"][name]
        required, optional, style_keys = LAYERS[layer["type"]]
        if kind == "content":
            check_keys(patch, f"changes.layers.{name}", optional=required | optional)
            result["layers"][name] = {**layer, **patch}
        else:
            check_keys(patch, f"changes.layers.{name}", required={"style"})
            check_keys(patch["style"], f"changes.layers.{name}.style", optional=style_keys)
            style = {**layer.get("style", {}), **patch["style"]}
            result["layers"][name] = {**layer, "style": style}
    return result


def render_definition(source, output, graph_ids):
    definition = yaml.load(source.read_text(encoding="utf-8-sig"), Loader=DefinitionLoader)
    check_keys(definition, "definition", {"id", "axes", "layers", "variants"}, {"style"})
    graph_id = definition["id"]
    check_id(graph_id)
    if graph_id in graph_ids:
        raise ValueError(f"duplicate graph ID {graph_id!r}")
    graph_ids.add(graph_id)
    variants = definition.pop("variants")
    layers = definition["layers"]
    for name, mapping in (("layers", layers), ("variants", variants)):
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError(f"{name} must be a non-empty mapping")
        for item_id in mapping:
            check_id(item_id)

    folder = Path("images") / graph_id
    (output / folder).mkdir(parents=True)
    original = folder / "base.png"
    seen = {render(definition, output / original): "base"}
    for variant_id, variant in variants.items():
        try:
            if variant_id == "base":
                raise ValueError("base is reserved for the original image")
            destination = folder / f"{variant_id}.png"
            digest = render(apply_variant(definition, variant), output / destination)
            if digest in seen:
                raise ValueError(f"renders the same pixels as {seen[digest]!r}")
            seen[digest] = variant_id
        except (TypeError, ValueError, AttributeError, OverflowError) as exc:
            raise ValueError(f"variant {variant_id!r}: {exc}") from exc
        kind = variant["kind"]
        yield (graph_id, variant_id, kind, int(kind == "visual"), original.as_posix(),
               destination.as_posix(), source.name)


def generate(source, output):
    definitions = [source] if source.is_file() else sorted(
        path for path in source.glob("*") if path.is_file() and path.suffix.lower() in {".yaml", ".yml"}
    )
    if not definitions:
        raise ValueError(f"no YAML definitions found at {source}")
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    graph_ids = set()
    pair_count = 0
    with TemporaryDirectory(dir=output.parent, prefix=".graphs-") as temporary:
        staging = Path(temporary) / "dataset"
        staging.mkdir()
        with (staging / "pairs.csv").open("w", encoding="utf-8", newline="") as manifest:
            writer = csv.writer(manifest)
            writer.writerow(("graph_id", "variant_id", "kind", "same_content", "original", "variant", "definition"))
            for definition in definitions:
                try:
                    for pair in render_definition(definition, staging, graph_ids):
                        writer.writerow(pair)
                        pair_count += 1
                except (yaml.YAMLError, TypeError, ValueError, AttributeError, OverflowError) as exc:
                    raise ValueError(f"{definition}: {exc}") from exc
        staging.rename(output)
    return len(graph_ids), pair_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("definitions", type=Path, help="YAML file or directory of YAML files")
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    try:
        graphs, pairs = generate(args.definitions, args.output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Wrote {graphs} original images and {pairs} variants to {args.output}")


if __name__ == "__main__":
    main()
