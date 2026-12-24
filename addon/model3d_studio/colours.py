"""A default name for each person in Identify: the colour of the character, e.g. "red person" (红色人物).

The characters in a starter file each have their own colour, and the same colour is on the person in the video, so the colour is
enough to tell the checker who is who. The tasker can still type something else. Nothing here needs Blender except `dominant`."""

import colorsys
import re

# (hue range in degrees, name); checked after the grey and brown rules
HUES = (
    (15, 'red'),
    (40, 'orange'),
    (70, 'yellow'),
    (165, 'green'),
    (200, 'cyan'),
    (255, 'blue'),
    (290, 'purple'),
    (345, 'pink'),
    (360, 'red'),
)


def name_of(rgb):
    """English colour word for a linear-or-display RGB triple in 0..1"""
    r, g, b = (min(1.0, max(0.0, float(x))) for x in rgb[:3])
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v < 0.16:
        return 'black'
    if s < 0.14:
        return 'white' if v > 0.82 else 'grey'
    hue = h * 360
    if 15 <= hue < 50 and v < 0.6:
        return 'brown'
    if (hue < 15 or hue >= 345) and s < 0.45 and v > 0.7:
        return 'pink'
    return next(n for top, n in HUES if hue < top)


CHINESE = {
    'black': '黑色',
    'white': '白色',
    'grey': '灰色',
    'brown': '棕色',
    'red': '红色',
    'orange': '橙色',
    'yellow': '黄色',
    'green': '绿色',
    'cyan': '青色',
    'blue': '蓝色',
    'purple': '紫色',
    'pink': '粉色',
}
_ENGLISH = {zh: en for en, zh in CHINESE.items()}


def unique(words, language='en'):
    """'red person' (红色人物) for each colour; a repeated colour gets a number, so no two names are the same"""
    names = [f'{CHINESE[w]}人物' if language == 'zh' else f'{w} person' for w in words]
    count, out = {}, []
    for name in names:
        count[name] = count.get(name, 0) + 1
        out.append(name if names.count(name) == 1 else f'{name} {count[name]}')
    return out


def _to_english(name):
    match = re.fullmatch(r'(.*?)人物(?: ?(\d+))?((?: \(2\))*)', name)
    if not match or (match[1] and match[1] not in _ENGLISH) or not (match[1] or match[2]):
        return name
    colour = _ENGLISH[match[1]] + ' ' if match[1] else ''
    return f'{colour}person' + (f' {match[2]}' if match[2] else '') + match[3]


def for_checker(links):
    """{object: name} with the Chinese default names in English, so the checker reads the same whatever the language on screen. What the
    tasker typed stays, and so does everything when two people would get the same name"""
    out = {who: _to_english(str(name)) for who, name in links.items()}
    return out if len({n.casefold() for n in out.values()}) == len(out) else dict(links)


def dominant(objects):
    """The colour that covers most faces of the person's meshes, as (r, g, b), or None"""
    weight = {}
    for o in objects:
        if o.type != 'MESH' or getattr(o, 'hide_render', False):
            continue
        faces = {}
        for poly in o.data.polygons:
            faces[poly.material_index] = faces.get(poly.material_index, 0) + 1
        for slot_index, n in faces.items():
            if slot_index >= len(o.material_slots) or not o.material_slots[slot_index].material:
                continue
            c = _base(o.material_slots[slot_index].material)
            key = tuple(round(x, 2) for x in c) if c else None
            weight[key] = weight.get(key, 0) + n
    if not weight:
        return None
    # Group similar shades. Avoid assigning an arbitrary identity for a tie or textured input.
    groups = {}
    for rgb, count in weight.items():
        word = name_of(rgb) if rgb else None
        groups[word] = groups.get(word, 0) + count
    winner = max(groups, key=groups.get)
    if not winner or groups[winner] <= sum(groups.values()) / 2:
        return None
    return max((rgb for rgb in weight if rgb and name_of(rgb) == winner), key=weight.get)


def _base(material):
    """The colour as it shows on screen (sRGB): Blender keeps material colours linear, where a yellow reads as orange"""
    if material.use_nodes and material.node_tree:
        for node in material.node_tree.nodes:
            if node.type == 'BSDF_PRINCIPLED':
                base = node.inputs['Base Color']
                return None if base.is_linked else to_display(base.default_value[:3])
    return to_display(material.diffuse_color[:3])


def to_display(linear):
    return tuple(
        x * 12.92 if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055 for x in (max(0.0, float(v)) for v in linear)
    )
