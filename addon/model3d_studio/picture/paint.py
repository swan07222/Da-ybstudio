"""The brushes of picture/: shapes, lines and words in pixels on a region. They know nothing of a shot or of what is drawn with them."""

from __future__ import annotations

import math

import blf
import gpu
from gpu_extras.batch import batch_for_shader

from .. import look

WHITE = (1, 1, 1, 1)
PLATE = (0.075, 0.075, 0.075, 0.9)  # behind the words over the picture


def flat(kind, points, colour):
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    shader.uniform_float('color', colour)
    batch_for_shader(shader, kind, {'pos': [(*p, 0) for p in points]}).draw(shader)


def lines(kind, points, colour, width):
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
    shader.uniform_float('lineWidth', width)
    shader.uniform_float('color', colour)
    batch_for_shader(shader, kind, {'pos': [(*p, 0) for p in points]}).draw(shader)


def fill(points, colour):
    flat('TRI_FAN', points, colour)


def line(points, colour, width, closed=False):
    points = list(points)
    lines('LINE_STRIP', points + points[:1] if closed else points, colour, width)


def tris(points, colour):
    """Many small shapes in one go; points are triangles, three after three"""
    if points:
        flat('TRIS', points, colour)


def segments(points, colour, width):
    """Many lines in one go; points are the two ends of each line, one after the other"""
    if points:
        lines('LINES', points, colour, width)


def corners(x, y, w, h):
    """A rectangle from its lower left corner, for fill and line"""
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def circle(x, y, r, n=40):
    return [(x + r * math.cos(i * math.tau / n), y + r * math.sin(i * math.tau / n)) for i in range(n)]


def width(text, size):
    blf.size(0, look.px(size))
    return blf.dimensions(0, text)[0]


def text(x, y, text, size, colour, back):
    """Text on a dark plate; x, y is the lower left corner of the plate"""
    gpu.state.blend_set('ALPHA')
    label(x, y, text, size, colour, back, pad=10, room=1.6)


def label(x, y, text, size, colour, back=(0.07, 0.075, 0.08, 0.82), pad=4, room=2):
    """Small text on a plate; x, y is the lower left corner; gives the width of the plate. room: how many pads the plate is higher
    than the text"""
    p = look.px(pad)
    w = width(text, size) + 2 * p
    fill(corners(x, y, w, look.px(size) + p * room), back)
    blf.position(0, x + p, y + p, 0)
    blf.color(0, *colour)
    blf.draw(0, text)
    return w


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y0), (x1, y1), (x0, y1)]


def cross(x, y, r):
    """The two lines of an X, for segments"""
    return [(x - r, y - r), (x + r, y + r), (x - r, y + r), (x + r, y - r)]


def sign(shape, x, y, r):
    """Triangles of a small sign. Each kind of problem has its own shape as well as its own colour, so colour is never the only difference"""
    if shape == 'bar':
        return rect(x - r * 1.3, y - r * 0.45, x + r * 1.3, y + r * 0.45)
    if shape == 'triangle':
        return [(x - r, y - r * 0.8), (x + r, y - r * 0.8), (x, y + r)]
    if shape == 'disc':
        ring = circle(x, y, r, 10)
        return [q for i in range(10) for q in ((x, y), ring[i], ring[(i + 1) % 10])]
    if shape == 'cross':
        return rect(x - r, y - r * 0.3, x + r, y + r * 0.3) + rect(x - r * 0.3, y - r, x + r * 0.3, y + r)
    return rect(x - r * 0.8, y - r * 0.8, x + r * 0.8, y + r * 0.8)
