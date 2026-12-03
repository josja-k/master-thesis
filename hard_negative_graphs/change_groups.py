"""Group a completed hard-negative pair run by the edits in its graph definitions."""

import csv

import numpy as np
import yaml

from .generate import DefinitionLoader, values


FIGURE_FIELDS = {
    'Palette or paper colour': {'background', 'axes_background', 'ink'},
    'Typography': {'font_family', 'font_size', 'math_fontset'},
    'Grid styling': {'grid', 'grid_color', 'grid_width', 'grid_linestyle'},
    'Axis strokes or ticks': {'axis_width', 'tick_direction'},
    'Legend styling': {'legend_location', 'legend_frame'},
    'Margins': {'margins'}, 'Canvas size': {'size'}, 'Resolution': {'dpi'},
    'Blur': {'blur'}, 'JPEG compression': {'jpeg_quality'},
}
LAYER_STYLE_FIELDS = {
    'Palette or paper colour': {'color', 'facecolor', 'edgecolor', 'label_color', 'markeredgecolor', 'markerfacecolor'},
    'Line or outline styling': {'linewidth', 'linestyle', 'mutation_scale'},
    'Marker styling': {'marker', 'markersize', 'markeredgewidth'},
    'Typography': {'fontsize', 'fontweight', 'label_size'},
    'Annotation placement': {'ha', 'va', 'label_offset'},
    'Fill or stroke opacity': {'alpha'}, 'Hatching': {'hatch'},
}
FIGURE_DEFAULTS = {
    'background': 'white', 'axes_background': 'white', 'ink': '#222222',
    'font_family': 'DejaVu Sans', 'font_size': 10, 'math_fontset': 'dejavusans',
    'grid': False, 'grid_color': '#d8d8d8', 'grid_width': 0.6, 'grid_linestyle': '-',
    'axis_width': 0.8, 'tick_direction': 'out', 'legend_location': 'upper left', 'legend_frame': False,
    'margins': [0.15, 0.16, 0.04, 0.09], 'size': [5, 3.65], 'dpi': 120, 'blur': 0, 'jpeg_quality': None,
}
CONTENT_KINDS = {
    'points': 'Point coordinates', 'polyline': 'Line segments or guides', 'polygon': 'Polygon vertices',
    'arrow': 'Vector endpoints', 'band': 'Shaded regions', 'bars': 'Bar values or bins', 'text': 'Annotation placement',
}
AXIS_TEXT = {'title', 'xlabel', 'ylabel', 'xticklabels', 'yticklabels'}
LAYER_TEXT = {'text', 'label', 'labels'}


def edited_keys(base, patch):
    return {key for key, value in patch.items() if key not in base or base[key] != value}


def style_facets(edited, groups):
    facets = {name for name, keys in groups.items() if edited & keys}
    if edited - set().union(*groups.values()):
        facets.add('Other styling')
    return facets


def curve_facets(base, patch, edited):
    facets = {'Curve domain'} if 'domain' in edited else set()
    if not edited & {'x', 'y'}:
        return facets or {'Other curve edits'}
    new = base | patch
    lo = max(base['domain'][0], new['domain'][0])
    hi = min(base['domain'][1], new['domain'][1])
    if lo < hi:
        t = np.linspace(lo, hi, 101)
        delta = np.stack([values(new.get(axis, 't'), t) - values(base.get(axis, 't'), t) for axis in ('x', 'y')])
        delta = delta[:, np.isfinite(delta).all(axis=0)]
        if delta.shape[1] >= 10 and np.allclose(delta, delta[:, :1]) and not np.allclose(delta, 0):
            return facets | {'Curve translation'}
    return facets | {'Curve shape or slope'}


def change_facets(definition, variant):
    changes = variant['changes']
    if variant['kind'] == 'visual':
        style = FIGURE_DEFAULTS | definition.get('style', {})
        patch = changes.get('style', {})
        keys = edited_keys(style, patch)
        axes = definition['axes']
        if axes.get('mode') == 'hidden':
            keys -= FIGURE_FIELDS['Grid styling'] | FIGURE_FIELDS['Axis strokes or ticks']
        if not (style['grid'] or patch.get('grid')):
            keys -= FIGURE_FIELDS['Grid styling']
        if not axes.get('legend'):
            keys -= FIGURE_FIELDS['Legend styling']
        facets = style_facets(keys, FIGURE_FIELDS)
        for name, layer in changes.get('layers', {}).items():
            base_style = definition['layers'][name].get('style', {})
            facets.update(style_facets(edited_keys(base_style, layer['style']), LAYER_STYLE_FIELDS))
        return facets or {'Other styling'}

    axes = edited_keys(definition['axes'], changes.get('axes', {}))
    facets = {'Axis scale or layout'} if axes - AXIS_TEXT else set()
    text_changed = bool(axes & AXIS_TEXT)
    for name, patch in changes.get('layers', {}).items():
        base = definition['layers'][name]
        keys = edited_keys(base, patch)
        text_changed |= bool(keys & LAYER_TEXT)
        if keys - LAYER_TEXT:
            layer_type = base['type']
            if layer_type == 'curve':
                facets.update(curve_facets(base, patch, keys - LAYER_TEXT))
            else:
                facets.add(CONTENT_KINDS[layer_type])
    if text_changed:
        facets.add('Text with a geometry edit' if facets else 'Text only')
    return facets or {'Other content edits'}


def content_subgroups(directory):
    """Derive content-variant subgroups directly from the graph definitions."""
    groups = {}
    for source in sorted(directory.iterdir()):
        if not source.is_file() or source.suffix.lower() not in {'.yaml', '.yml'}:
            continue
        definition = yaml.load(source.read_text(encoding='utf-8-sig'), Loader=DefinitionLoader)
        for variant_id, variant in definition['variants'].items():
            if variant['kind'] != 'content':
                continue
            key = definition['id'], variant_id
            if key in groups:
                raise ValueError(f'Duplicate content variant: {key}')
            facets = change_facets(definition, variant)
            groups[key] = 'Text only' if 'Text only' in facets else 'Other content edits'
    return groups


def load_groups(pairs_bytes, directory):
    definitions, pairs = {}, {}
    for row in csv.DictReader(pairs_bytes.decode('utf-8-sig').splitlines()):
        group, variant_id = row['graph_id'], row['variant_id']
        source = directory / row['definition']
        if source not in definitions:
            definitions[source] = yaml.load(source.read_text(encoding='utf-8-sig'), Loader=DefinitionLoader)
        definition = definitions[source]
        variant = definition['variants'][variant_id]
        if definition['id'] != group or variant['kind'] != row['kind']:
            raise ValueError(f'Edited graph definition disagrees with the pair manifest: {source}/{variant_id}')
        pairs[group, variant_id] = (row, change_facets(definition, variant))
    return pairs

