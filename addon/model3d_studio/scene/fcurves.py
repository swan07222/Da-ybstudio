"""Curves of objects, cameras and rigs: finding them, and changing their keys. Asks nothing of the scene."""

from __future__ import annotations

import numpy as np


def curves(o):
    """The curves that move o; others in a shared action are not its own"""
    ad = o.animation_data
    action = ad.action if ad else None
    return (
        [
            c
            for layer in action.layers
            for strip in layer.strips
            for bag in getattr(strip, 'channelbags', ())
            if bag.slot_handle == ad.action_slot_handle
            for c in bag.fcurves
        ]
        if action
        else []
    )


def own_action(o):
    """Before keys are written: when another object moves by the very same action and slot, o gets a copy of its own, so that a change
    made for one never moves the other. A camera and its lens in one action have a slot each: they are not in each other's way"""
    ad = o.animation_data
    slot = ad.action_slot if ad and ad.action else None
    if slot is None or len(slot.users()) < 2:
        return False
    name = slot.identifier
    ad.action = ad.action.copy()
    ad.action_slot = next(s for s in ad.action.slots if s.identifier == name)
    return True


def has_keys(o):
    """o moves by keys of its own. A curve whose keys were all taken away moves nothing"""
    return any(len(c.keyframe_points) for c in curves(o))


def drop_curves(o, paths):
    """Take whole curves away: those of the properties named"""
    ad = o.animation_data
    action = ad.action if ad else None
    for layer in action.layers if action else ():
        for strip in layer.strips:
            for bag in getattr(strip, 'channelbags', ()):
                if bag.slot_handle == ad.action_slot_handle:
                    for c in [c for c in bag.fcurves if c.data_path in paths]:
                        bag.fcurves.remove(c)


def by_index(owner, path):
    """{index: curve} of one property"""
    return {c.array_index: c for c in curves(owner) if c.data_path == path and len(c.keyframe_points)}


def key_frames(*owners):
    """The whole frames on which any of these has a key, in order"""
    found = set()
    for o in owners:
        for c in curves(o):
            found.update(map(round, key_times(c)))
    return sorted(found)


def key_times(curve):
    """The frame of every key of a curve, as Blender keeps it (it may lie between two frames)"""
    at = np.empty(len(curve.keyframe_points) * 2, np.float32)
    curve.keyframe_points.foreach_get('co', at)
    return at[::2].tolist()


def drop_keys(curve, gone):
    """Take away the keys whose frame gone() names. The caller updates the curve"""
    for i in reversed([i for i, x in enumerate(key_times(curve)) if gone(x)]):
        curve.keyframe_points.remove(curve.keyframe_points[i], fast=True)


def map_key(k, change):
    """Give a key and its two handles another value: change(value)"""
    for point in (k.co, k.handle_left, k.handle_right):
        point.y = change(point.y)


def set_way(owner, way, frames, path=None):
    """How the keys on some whole frames move on to the next one; path: which curves (all when not given). Every curve asked is updated"""
    for c in curves(owner):
        if path is None or path(c.data_path):
            for i, x in enumerate(key_times(c)):
                if round(x) in frames:
                    c.keyframe_points[i].interpolation = way
            c.update()
