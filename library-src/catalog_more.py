"""More ready-made models, as lists of simple solids (make_library.py builds them). Metres; the middle on 0, 0, the front
towards -Y, standing on 0 unless the model is in MOUNTED.

A part is one of
    box(x0, x1, y0, y1, z0, z1)
    cyl(x, y, z0, z1, radius, top radius)      standing
    ball(x, y, z, radius, squash)
    rod(a, b, radius)                          a round bar from point a to point b
    wheel(x, y, z, radius, width)              a disc that rolls along Y
    disc(x, y, z, radius, depth)               a disc that faces the front
    gable(w, d, z0, z1)                        a ridge roof: w wide at z0, its ridge along Y at z1
"""


def box(x0, x1, y0, y1, z0, z1):
    return ('box', x0, x1, y0, y1, z0, z1)


def cyl(x, y, z0, z1, r, r2=None):
    return ('cyl', x, y, z0, z1, r, r if r2 is None else r2)


def ball(x, y, z, r, squash=1.0):
    return ('ball', x, y, z, r, squash)


def rod(a, b, r=0.02):
    return ('rod', a, b, r)


def wheel(x, y, z, r, width):
    return ('wheel', x, y, z, r, width)


def disc(x, y, z, r, depth):
    return ('disc', x, y, z, r, depth)


def gable(w, d, z0, z1):
    return ('gable', w, d, z0, z1)


def block(w, d, z0, z1, x=0.0, y=0.0):
    """A box given by its width, depth and middle"""
    return box(x - w / 2, x + w / 2, y - d / 2, y + d / 2, z0, z1)


def legs(w, d, h, t=0.04, inset=0.02, z0=0.0):
    """Four square legs under a top of w × d"""
    xs, ys = (-w / 2 + inset, w / 2 - inset - t), (-d / 2 + inset, d / 2 - inset - t)
    return [box(x, x + t, y, y + t, z0, h) for x in xs for y in ys]


def table(w, d, h, top=0.04, t=0.05):
    return [block(w, d, h - top, h), *legs(w, d, h - top, t)]


def cabinet(w, d, h, doors=2, drawers=0, plinth=0.06):
    """A closed cupboard with door gaps and handles, or with drawer fronts"""
    parts = [block(w, d, plinth, h), block(w - 0.06, d - 0.06, 0, plinth)]
    for i in range(drawers):
        z = plinth + 0.02 + i * (h - plinth - 0.04) / drawers
        tall = (h - plinth - 0.04) / drawers - 0.02
        parts.append(box(-w / 2 + 0.02, w / 2 - 0.02, -d / 2 - 0.012, -d / 2, z, z + tall))
        parts.append(box(-0.06, 0.06, -d / 2 - 0.035, -d / 2 - 0.012, z + tall * 0.62, z + tall * 0.72))
    for i in range(doors if not drawers else 0):
        x0 = -w / 2 + 0.01 + i * (w - 0.02) / doors
        x1 = x0 + (w - 0.02) / doors - 0.012
        parts.append(box(x0, x1, -d / 2 - 0.012, -d / 2, plinth + 0.02, h - 0.02))
        near = x1 - 0.05 if i % 2 == 0 else x0 + 0.03
        parts.append(box(near, near + 0.02, -d / 2 - 0.035, -d / 2 - 0.012, h * 0.5, h * 0.5 + 0.12))
    return parts


def screen(w, h, z, depth=0.03, y=0.0):
    return [box(-w / 2, w / 2, y - depth / 2, y + depth / 2, z, z + h)]


def bowl(r, h, z=0.0, x=0.0, y=0.0):
    return [cyl(x, y, z, z + h, r * 0.55, r)]


def bottle(x=0.0, y=0.0, r=0.04, h=0.28, z=0.0):
    return [
        cyl(x, y, z, z + h * 0.62, r),
        cyl(x, y, z + h * 0.62, z + h * 0.76, r, r * 0.38),
        cyl(x, y, z + h * 0.76, z + h, r * 0.38),
    ]


def ring(x, y, z, r, tube, seg=12, plane='xz'):
    """A ring made of short bars"""
    import math

    def at(a):
        u, v = math.cos(a) * r, math.sin(a) * r
        return {'xz': (x + u, y, z + v), 'yz': (x, y + u, z + v), 'xy': (x + u, y + v, z)}[plane]

    return [rod(at(i * math.tau / seg), at((i + 1) * math.tau / seg), tube) for i in range(seg)]


def car_wheels(width, length, r, thick=0.22, at=0.32):
    return [
        wheel(x, y, r, r, thick)
        for x in (-width / 2 + thick / 2, width / 2 - thick / 2)
        for y in (-length * at, length * at)
    ]


# (key, Chinese name, English name, shelf, parts)
MODELS = [
    # ---------- Furniture ----------
    (
        'loveseat',
        '双人沙发',
        'Two-seat sofa',
        'furniture',
        [
            block(1.5, 0.9, 0.1, 0.42),
            box(-0.75, 0.75, 0.25, 0.45, 0.1, 0.85),
            box(-0.75, -0.57, -0.45, 0.45, 0.1, 0.62),
            box(0.57, 0.75, -0.45, 0.45, 0.1, 0.62),
            box(-0.56, -0.01, -0.43, 0.25, 0.42, 0.52),
            box(0.01, 0.56, -0.43, 0.25, 0.42, 0.52),
            *legs(1.5, 0.9, 0.1, 0.05),
        ],
    ),
    (
        'l_sofa',
        '转角沙发',
        'L-shaped sofa',
        'furniture',
        [
            box(-1.3, 1.3, -0.1, 0.8, 0.05, 0.42),
            box(-1.3, 1.3, 0.6, 0.8, 0.42, 0.85),
            box(0.45, 1.3, -0.9, -0.1, 0.05, 0.42),
            box(1.1, 1.3, -0.9, 0.6, 0.42, 0.85),
            box(-1.3, -1.12, -0.1, 0.6, 0.42, 0.62),
        ],
    ),
    ('ottoman', '脚凳', 'Ottoman', 'furniture', [block(0.6, 0.6, 0.08, 0.42), *legs(0.6, 0.6, 0.08, 0.05)]),
    (
        'recliner',
        '躺椅',
        'Recliner',
        'furniture',
        [
            box(-0.42, 0.42, -0.35, 0.35, 0.1, 0.45),
            box(-0.42, 0.42, 0.3, 0.55, 0.3, 1.05),
            box(-0.42, -0.28, -0.35, 0.4, 0.45, 0.62),
            box(0.28, 0.42, -0.35, 0.4, 0.45, 0.62),
            box(-0.28, 0.28, -0.75, -0.35, 0.28, 0.42),
            *legs(0.84, 0.7, 0.1, 0.05),
        ],
    ),
    (
        'rocking_chair',
        '摇椅',
        'Rocking chair',
        'furniture',
        [
            box(-0.28, 0.28, -0.25, 0.25, 0.4, 0.45),
            box(-0.28, 0.28, 0.2, 0.25, 0.45, 1.05),
            *[rod((x, y, 0.08), (x, y, 0.4)) for x in (-0.25, 0.25) for y in (-0.2, 0.2)],
            *[rod((x, -0.45, 0.09), (x, -0.15, 0.03), 0.025) for x in (-0.25, 0.25)],
            *[rod((x, -0.15, 0.03), (x, 0.2, 0.03), 0.025) for x in (-0.25, 0.25)],
            *[rod((x, 0.2, 0.03), (x, 0.5, 0.11), 0.025) for x in (-0.25, 0.25)],
        ],
    ),
    (
        'wheelchair',
        '轮椅',
        'Wheelchair',
        'furniture',
        [
            box(-0.24, 0.24, -0.22, 0.2, 0.46, 0.52),
            box(-0.24, 0.24, 0.18, 0.23, 0.52, 0.95),
            *[wheel(x, 0.1, 0.31, 0.31, 0.04) for x in (-0.31, 0.31)],
            *[wheel(x, -0.35, 0.09, 0.09, 0.04) for x in (-0.24, 0.24)],
            *[rod((x, -0.35, 0.09), (x, -0.22, 0.48)) for x in (-0.24, 0.24)],
            *[box(x - 0.03, x + 0.03, -0.2, 0.18, 0.66, 0.69) for x in (-0.27, 0.27)],
            box(-0.2, 0.2, -0.48, -0.36, 0.12, 0.14),
        ],
    ),
    ('long_table', '长会议桌', 'Long meeting table', 'furniture', table(3.2, 1.2, 0.75, 0.05, 0.1)),
    ('square_table', '方桌', 'Square table', 'furniture', table(0.8, 0.8, 0.75)),
    (
        'side_table',
        '边几',
        'Side table',
        'furniture',
        [cyl(0, 0, 0.52, 0.55, 0.25), cyl(0, 0, 0.02, 0.52, 0.025), cyl(0, 0, 0, 0.02, 0.18)],
    ),
    ('console_table', '玄关桌', 'Console table', 'furniture', table(1.2, 0.35, 0.8)),
    (
        'dressing_table',
        '梳妆台',
        'Dressing table',
        'furniture',
        [*table(1.1, 0.45, 0.75), box(-0.5, 0.5, -0.2, 0.2, 0.6, 0.71), box(-0.35, 0.35, 0.18, 0.21, 0.75, 1.5)],
    ),
    ('tv_cabinet_long', '长电视柜', 'Long TV cabinet', 'furniture', cabinet(2.0, 0.4, 0.5, doors=4)),
    ('chest_drawers', '五斗柜', 'Chest of drawers', 'furniture', cabinet(0.8, 0.45, 1.2, drawers=5)),
    ('sideboard', '餐边柜', 'Sideboard', 'furniture', cabinet(1.6, 0.45, 0.85, doors=4)),
    ('shoe_cabinet', '鞋柜', 'Shoe cabinet', 'furniture', cabinet(1.0, 0.35, 1.0, doors=2)),
    (
        'display_cabinet',
        '展示柜',
        'Display cabinet',
        'furniture',
        [
            *cabinet(0.9, 0.4, 0.8, doors=2),
            *[box(x, x + 0.03, -0.2, 0.2, 0.8, 1.9) for x in (-0.45, 0.42)],
            box(-0.45, 0.45, 0.17, 0.2, 0.8, 1.9),
            *[block(0.9, 0.4, z, z + 0.025) for z in (1.15, 1.5, 1.875)],
        ],
    ),
    (
        'crib',
        '婴儿床',
        'Baby cot',
        'furniture',
        [
            block(1.2, 0.65, 0.35, 0.45),
            *legs(1.24, 0.69, 0.95, 0.04, 0.0),
            *[
                box(x, x + 0.02, y, y + 0.02, 0.45, 0.9)
                for y in (-0.33, 0.31)
                for x in [i / 10 - 0.5 for i in range(11)]
            ],
            *[box(-0.62, 0.62, y, y + 0.03, 0.88, 0.92) for y in (-0.34, 0.31)],
        ],
    ),
    (
        'coat_rack',
        '衣帽架',
        'Coat stand',
        'furniture',
        [
            cyl(0, 0, 0, 0.03, 0.25),
            cyl(0, 0, 0.03, 1.75, 0.025),
            *[rod((0, 0, 1.6), (x * 0.2, y * 0.2, 1.75), 0.012) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1))],
        ],
    ),
    (
        'clothes_rail',
        '挂衣杆',
        'Clothes rail',
        'furniture',
        [
            *[rod((x, 0, 0.05), (x, 0, 1.6)) for x in (-0.65, 0.65)],
            rod((-0.7, 0, 1.6), (0.7, 0, 1.6)),
            *[rod((x, -0.25, 0.02), (x, 0.25, 0.02)) for x in (-0.65, 0.65)],
            *[block(0.04, 0.45, 0.7, 1.52, x=i * 0.13) for i in range(-3, 4)],
        ],
    ),
    # ---------- Home ----------
    (
        'mirror',
        '穿衣镜',
        'Standing mirror',
        'home',
        [box(-0.3, 0.3, -0.02, 0.02, 0.1, 1.75), block(0.5, 0.4, 0, 0.03), box(-0.02, 0.02, -0.02, 0.02, 0.03, 0.1)],
    ),
    (
        'curtain',
        '窗帘',
        'Curtain',
        'home',
        [*[cyl(i * 0.11, 0, 0.03, 2.4, 0.07) for i in range(-6, 7)], rod((-0.8, 0, 2.43), (0.8, 0, 2.43))],
    ),
    ('rug', '地毯', 'Rug', 'home', [block(2.0, 1.4, 0, 0.012)]),
    ('pillow', '枕头', 'Pillow', 'home', [ball(0, 0, 0.09, 0.32, 0.28)]),
    (
        'wall_clock',
        '挂钟',
        'Wall clock',
        'home',
        [
            disc(0, 0, 2.1, 0.18, 0.05),
            box(-0.008, 0.008, -0.035, -0.025, 2.1, 2.23),
            box(0, 0.09, -0.035, -0.025, 2.092, 2.108),
        ],
    ),
    (
        'picture_frame',
        '挂画',
        'Framed picture',
        'home',
        [
            box(-0.4, 0.4, -0.015, 0.015, 1.3, 1.9),
            *[box(-0.43, 0.43, -0.03, 0.02, z, z + 0.04) for z in (1.27, 1.89)],
            *[box(x, x + 0.04, -0.03, 0.02, 1.27, 1.93) for x in (-0.43, 0.39)],
        ],
    ),
    (
        'air_conditioner',
        '壁挂空调',
        'Wall air conditioner',
        'home',
        [box(-0.45, 0.45, -0.11, 0.11, 2.1, 2.4), box(-0.4, 0.4, -0.13, -0.11, 2.11, 2.15)],
    ),
    (
        'floor_ac',
        '立式空调',
        'Standing air conditioner',
        'home',
        [block(0.45, 0.35, 0, 1.75), box(-0.18, 0.18, -0.19, -0.175, 1.2, 1.6)],
    ),
    (
        'radiator',
        '暖气片',
        'Radiator',
        'home',
        [
            *[block(0.07, 0.1, 0.1, 0.7, x=i * 0.09) for i in range(-5, 6)],
            *[box(-0.49, 0.49, -0.02, 0.02, z, z + 0.04) for z in (0.14, 0.62)],
        ],
    ),
    (
        'floor_fan',
        '落地扇',
        'Standing fan',
        'home',
        [
            cyl(0, 0, 0, 0.04, 0.2),
            cyl(0, 0, 0.04, 1.05, 0.02),
            cyl(0, 0.02, 1.0, 1.12, 0.06),
            *ring(0, -0.05, 1.22, 0.2, 0.008, 16),
            disc(0, -0.04, 1.22, 0.05, 0.05),
            *[
                rod((0, -0.05, 1.22), (x * 0.2, -0.05, 1.22 + z * 0.2), 0.006)
                for x, z in ((1, 0), (-1, 0), (0, 1), (0, -1))
            ],
        ],
    ),
    ('heater', '取暖器', 'Heater', 'home', [block(0.5, 0.18, 0.06, 0.55), *legs(0.5, 0.18, 0.06, 0.04)]),
    (
        'vacuum',
        '吸尘器',
        'Vacuum cleaner',
        'home',
        [
            block(0.28, 0.32, 0, 0.1),
            rod((0, 0, 0.08), (0, 0.25, 1.05), 0.02),
            cyl(0, 0.08, 0.3, 0.65, 0.09),
            rod((-0.08, 0.25, 1.05), (0.08, 0.25, 1.05), 0.022),
        ],
    ),
    (
        'mop_bucket',
        '拖把和水桶',
        'Mop and bucket',
        'home',
        [
            cyl(-0.15, 0, 0, 0.3, 0.14, 0.17),
            rod((0.2, 0, 0.08), (0.3, 0.1, 1.4), 0.015),
            cyl(0.2, 0, 0, 0.1, 0.12, 0.05),
        ],
    ),
    ('broom', '扫帚', 'Broom', 'home', [block(0.35, 0.08, 0, 0.18), rod((0, 0, 0.18), (0, 0, 1.3), 0.015)]),
    (
        'ironing_board',
        '熨衣板',
        'Ironing board',
        'home',
        [
            box(-0.6, 0.6, -0.18, 0.18, 0.86, 0.9),
            *[rod((-0.4, y, 0.01), (0.4, y, 0.86), 0.015) for y in (-0.12,)],
            *[rod((0.4, y, 0.01), (-0.4, y, 0.86), 0.015) for y in (0.12,)],
        ],
    ),
    (
        'drying_rack',
        '晾衣架',
        'Drying rack',
        'home',
        [
            *[rod((x, y, 0.0), (x, 0, 1.0), 0.012) for x in (-0.6, 0.6) for y in (-0.3, 0.3)],
            *[rod((-0.6, y, 1.0), (0.6, y, 1.0), 0.012) for y in (-0.2, 0.0, 0.2)],
            *[rod((x, -0.2, 1.0), (x, 0.2, 1.0), 0.012) for x in (-0.6, 0.6)],
        ],
    ),
    (
        'suitcase',
        '行李箱',
        'Suitcase',
        'home',
        [
            block(0.45, 0.25, 0.07, 0.72),
            *[ball(x, y, 0.035, 0.035) for x in (-0.18, 0.18) for y in (-0.08, 0.08)],
            *[rod((x, 0.05, 0.72), (x, 0.05, 0.98), 0.01) for x in (-0.1, 0.1)],
            rod((-0.11, 0.05, 0.98), (0.11, 0.05, 0.98), 0.018),
        ],
    ),
    ('cardboard_box', '纸箱', 'Cardboard box', 'home', [block(0.5, 0.4, 0, 0.35)]),
    ('basket', '收纳筐', 'Laundry basket', 'home', [cyl(0, 0, 0, 0.5, 0.18, 0.24), cyl(0, 0, 0.5, 0.53, 0.26)]),
    (
        'wash_basin',
        '洗手台',
        'Wash basin',
        'home',
        [
            *cabinet(0.8, 0.5, 0.8, doors=2),
            block(0.84, 0.54, 0.8, 0.84),
            *bowl(0.2, 0.13, 0.84),
            rod((0, 0.18, 0.84), (0, 0.18, 1.02), 0.018),
            rod((0, 0.18, 1.02), (0, 0.05, 1.02), 0.015),
        ],
    ),
    (
        'shower',
        '淋浴间',
        'Shower',
        'home',
        [
            block(0.9, 0.9, 0, 0.08),
            rod((0, 0.4, 0.08), (0, 0.4, 2.1), 0.015),
            rod((0, 0.4, 2.1), (0, 0.15, 2.1), 0.015),
            cyl(0, 0.15, 2.05, 2.1, 0.1),
            *[box(x, x + 0.03, y, y + 0.03, 0.08, 2.0) for x in (-0.45, 0.42) for y in (-0.45,)],
            box(-0.45, 0.45, -0.45, -0.43, 1.97, 2.0),
        ],
    ),
    # ---------- Kitchen and table ----------
    (
        'stove',
        '燃气灶台',
        'Cooker',
        'kitchen',
        [
            block(0.6, 0.6, 0, 0.86),
            block(0.62, 0.62, 0.86, 0.89),
            *[cyl(x, y, 0.89, 0.91, 0.09) for x in (-0.15, 0.15) for y in (-0.14, 0.14)],
            box(-0.25, 0.25, -0.315, -0.3, 0.2, 0.65),
            rod((-0.22, -0.34, 0.68), (0.22, -0.34, 0.68), 0.012),
        ],
    ),
    (
        'range_hood',
        '抽油烟机',
        'Cooker hood',
        'kitchen',
        [block(0.9, 0.5, 1.6, 1.75), block(0.3, 0.3, 1.75, 2.5, y=0.1)],
    ),
    (
        'counter_straight',
        '直台面',
        'Straight counter',
        'kitchen',
        [*cabinet(1.8, 0.6, 0.86, doors=4), block(1.84, 0.64, 0.86, 0.9)],
    ),
    ('island', '中岛台', 'Kitchen island', 'kitchen', [*cabinet(1.6, 0.8, 0.88, doors=3), block(1.8, 1.0, 0.88, 0.93)]),
    (
        'microwave',
        '微波炉',
        'Microwave',
        'kitchen',
        [
            block(0.5, 0.36, 0, 0.3),
            box(-0.23, 0.1, -0.19, -0.18, 0.03, 0.27),
            box(0.13, 0.22, -0.19, -0.18, 0.05, 0.25),
        ],
    ),
    (
        'rice_cooker',
        '电饭煲',
        'Rice cooker',
        'kitchen',
        [cyl(0, 0, 0, 0.2, 0.15), ball(0, 0, 0.2, 0.15, 0.5), box(-0.05, 0.05, -0.17, -0.14, 0.06, 0.14)],
    ),
    (
        'kettle',
        '水壶',
        'Kettle',
        'kitchen',
        [
            cyl(0, 0, 0, 0.2, 0.09, 0.07),
            cyl(0, 0, 0.2, 0.23, 0.04),
            rod((0.07, 0, 0.04), (0.15, 0, 0.1), 0.012),
            rod((0.15, 0, 0.1), (0.07, 0, 0.19), 0.012),
            rod((-0.07, 0, 0.12), (-0.14, 0, 0.2), 0.014),
        ],
    ),
    (
        'water_dispenser',
        '饮水机',
        'Water dispenser',
        'kitchen',
        [
            block(0.32, 0.32, 0, 1.0),
            *bottle(0, 0, 0.13, 0.4, 1.0),
            box(-0.08, -0.04, -0.2, -0.16, 0.78, 0.84),
            box(0.04, 0.08, -0.2, -0.16, 0.78, 0.84),
        ],
    ),
    (
        'pot',
        '锅',
        'Cooking pot',
        'kitchen',
        [
            cyl(0, 0, 0, 0.14, 0.13),
            cyl(0, 0, 0.14, 0.16, 0.135),
            ball(0, 0, 0.175, 0.022),
            *[box(x - 0.03, x + 0.03, -0.025, 0.025, 0.1, 0.125) for x in (-0.15, 0.15)],
        ],
    ),
    (
        'frying_pan',
        '平底锅',
        'Frying pan',
        'kitchen',
        [cyl(0, 0, 0, 0.05, 0.12, 0.15), rod((0.13, 0, 0.04), (0.38, 0, 0.06), 0.015)],
    ),
    ('plate', '盘子', 'Plate', 'kitchen', [cyl(0, 0, 0, 0.022, 0.08, 0.13)]),
    ('rice_bowl', '碗', 'Bowl', 'kitchen', bowl(0.075, 0.065)),
    (
        'cup',
        '杯子',
        'Cup',
        'kitchen',
        [
            cyl(0, 0, 0, 0.1, 0.035, 0.042),
            rod((0.038, 0, 0.075), (0.07, 0, 0.055), 0.007),
            rod((0.07, 0, 0.055), (0.036, 0, 0.025), 0.007),
        ],
    ),
    (
        'wine_glass',
        '高脚杯',
        'Wine glass',
        'kitchen',
        [cyl(0, 0, 0, 0.006, 0.035), cyl(0, 0, 0.006, 0.09, 0.005), cyl(0, 0, 0.09, 0.19, 0.02, 0.042)],
    ),
    ('wine_bottle', '酒瓶', 'Bottle', 'kitchen', bottle(r=0.04, h=0.3)),
    (
        'teapot',
        '茶壶',
        'Teapot',
        'kitchen',
        [
            ball(0, 0, 0.07, 0.09, 0.78),
            cyl(0, 0, 0.13, 0.155, 0.04),
            ball(0, 0, 0.165, 0.015),
            rod((0.07, 0, 0.07), (0.15, 0, 0.13), 0.013),
            *ring(-0.1, 0, 0.075, 0.04, 0.008, 10),
        ],
    ),
    (
        'tray',
        '托盘',
        'Tray',
        'kitchen',
        [
            block(0.45, 0.3, 0, 0.015),
            *[block(0.45, 0.012, 0.015, 0.04, y=y) for y in (-0.144, 0.144)],
            *[block(0.012, 0.276, 0.015, 0.04, x=x) for x in (-0.219, 0.219)],
        ],
    ),
    ('chopping_board', '砧板', 'Chopping board', 'kitchen', [block(0.4, 0.28, 0, 0.03)]),
    (
        'knife',
        '菜刀',
        'Kitchen knife',
        'kitchen',
        [box(-0.14, 0.06, -0.003, 0.003, 0.0, 0.08), block(0.11, 0.022, 0.045, 0.07, x=0.11)],
    ),
    # ---------- Office and school ----------
    (
        'monitor',
        '显示器',
        'Monitor',
        'office',
        [*screen(0.55, 0.32, 0.12), cyl(0, 0.03, 0.01, 0.16, 0.018), block(0.22, 0.16, 0, 0.012)],
    ),
    (
        'laptop',
        '笔记本电脑',
        'Laptop',
        'office',
        [block(0.34, 0.24, 0, 0.018), box(-0.17, 0.17, 0.11, 0.125, 0.018, 0.25)],
    ),
    ('keyboard', '键盘', 'Keyboard', 'office', [block(0.44, 0.14, 0, 0.022)]),
    ('mouse', '鼠标', 'Computer mouse', 'office', [ball(0, 0, 0.018, 0.045, 0.4)]),
    ('pc_tower', '电脑主机', 'Computer tower', 'office', [block(0.2, 0.45, 0, 0.45)]),
    (
        'printer',
        '打印机',
        'Printer',
        'office',
        [block(0.45, 0.38, 0, 0.22), block(0.3, 0.02, 0.22, 0.38, y=0.16), block(0.3, 0.14, 0.05, 0.07, y=-0.24)],
    ),
    (
        'copier',
        '复印机',
        'Copier',
        'office',
        [
            block(0.65, 0.65, 0.05, 0.95),
            block(0.62, 0.55, 0.95, 1.12),
            *[ball(x, y, 0.04, 0.04) for x in (-0.28, 0.28) for y in (-0.28, 0.28)],
        ],
    ),
    ('desk_phone', '座机', 'Desk phone', 'office', [block(0.2, 0.2, 0, 0.05), block(0.055, 0.2, 0.05, 0.09, x=-0.065)]),
    ('book', '书', 'Book', 'office', [block(0.16, 0.23, 0, 0.035)]),
    (
        'book_stack',
        '一摞书',
        'Stack of books',
        'office',
        [
            block(0.2, 0.27, 0, 0.045),
            block(0.18, 0.25, 0.045, 0.085),
            block(0.19, 0.24, 0.085, 0.14),
            block(0.15, 0.22, 0.14, 0.17),
        ],
    ),
    ('folder', '文件夹', 'Folder', 'office', [block(0.24, 0.32, 0, 0.04)]),
    ('pen', '笔', 'Pen', 'office', [rod((-0.07, 0, 0.006), (0.07, 0, 0.006), 0.006)]),
    ('filing_cabinet', '文件柜', 'Filing cabinet', 'office', cabinet(0.45, 0.6, 1.32, drawers=4)),
    ('locker', '储物柜', 'Lockers', 'office', cabinet(1.2, 0.45, 1.8, doors=4)),
    (
        'whiteboard',
        '白板',
        'Whiteboard',
        'office',
        [
            box(-0.75, 0.75, -0.02, 0.02, 0.85, 1.85),
            *[rod((x, 0, 0.05), (x, 0, 0.85)) for x in (-0.7, 0.7)],
            *[rod((x, -0.25, 0.02), (x, 0.25, 0.02)) for x in (-0.7, 0.7)],
        ],
    ),
    (
        'blackboard',
        '黑板',
        'Blackboard',
        'office',
        [box(-1.5, 1.5, -0.02, 0.02, 0.9, 2.1), box(-1.5, 1.5, -0.09, 0.0, 0.86, 0.9)],
    ),
    (
        'projector_screen',
        '投影幕',
        'Projector screen',
        'office',
        [box(-1.0, 1.0, -0.01, 0.01, 0.8, 2.3), rod((-1.05, 0, 2.33), (1.05, 0, 2.33), 0.04)],
    ),
    ('lectern', '讲台', 'Lectern', 'office', [block(0.6, 0.45, 0, 1.05), block(0.7, 0.55, 1.05, 1.1)]),
    (
        'school_desk',
        '课桌',
        'School desk',
        'office',
        [*table(0.6, 0.4, 0.76, 0.03, 0.03), block(0.54, 0.34, 0.6, 0.63)],
    ),
    (
        'cubicle',
        '办公隔断',
        'Cubicle screen',
        'office',
        [box(-0.8, 0.8, -0.025, 0.025, 0.05, 1.3), *[block(0.06, 0.4, 0, 0.05, x=x) for x in (-0.7, 0.7)]],
    ),
    # ---------- Things held in the hand ----------
    ('smartphone', '手机', 'Mobile phone', 'props', [block(0.075, 0.01, 0, 0.16)]),
    ('tablet', '平板电脑', 'Tablet', 'props', [block(0.19, 0.01, 0, 0.26)]),
    (
        'camera_prop',
        '相机',
        'Camera',
        'props',
        [block(0.14, 0.07, 0, 0.09), disc(0, -0.06, 0.045, 0.033, 0.05), block(0.04, 0.04, 0.09, 0.11)],
    ),
    ('microphone', '话筒', 'Microphone', 'props', [cyl(0, 0, 0, 0.14, 0.015, 0.022), ball(0, 0, 0.17, 0.035)]),
    (
        'mic_stand',
        '立式话筒架',
        'Microphone stand',
        'props',
        [
            cyl(0, 0, 0, 0.03, 0.18),
            cyl(0, 0, 0.03, 1.45, 0.012),
            rod((0, 0, 1.45), (0, -0.12, 1.55), 0.012),
            ball(0, -0.14, 1.57, 0.035),
        ],
    ),
    ('handbag', '手提包', 'Handbag', 'props', [block(0.32, 0.12, 0, 0.22), *ring(0, 0, 0.22, 0.09, 0.009, 14)]),
    (
        'backpack',
        '双肩包',
        'Backpack',
        'props',
        [
            block(0.3, 0.17, 0, 0.42),
            block(0.24, 0.06, 0.04, 0.22, y=-0.11),
            *[rod((x, 0.09, 0.05), (x, 0.12, 0.38), 0.018) for x in (-0.08, 0.08)],
        ],
    ),
    (
        'briefcase',
        '公文包',
        'Briefcase',
        'props',
        [
            block(0.42, 0.1, 0, 0.3),
            rod((-0.07, 0, 0.3), (-0.05, 0, 0.35), 0.01),
            rod((-0.05, 0, 0.35), (0.05, 0, 0.35), 0.01),
            rod((0.05, 0, 0.35), (0.07, 0, 0.3), 0.01),
        ],
    ),
    (
        'shopping_bag',
        '购物袋',
        'Shopping bag',
        'props',
        [block(0.3, 0.13, 0, 0.36), *ring(0, 0, 0.36, 0.07, 0.006, 14)],
    ),
    (
        'umbrella_open',
        '撑开的伞',
        'Open umbrella',
        'props',
        [cyl(0, 0, 0, 0.9, 0.01), cyl(0, 0, 0.75, 0.93, 0.55, 0.03), rod((0, 0, 0.0), (0.05, 0, -0.04), 0.014)],
    ),
    (
        'walking_stick',
        '拐杖',
        'Walking stick',
        'props',
        [cyl(0, 0, 0, 0.88, 0.014), rod((0, 0, 0.88), (0.12, 0, 0.9), 0.018)],
    ),
    (
        'crutch',
        '腋下拐',
        'Crutch',
        'props',
        [
            rod((0, 0, 0), (0, 0, 0.45), 0.018),
            rod((0, 0, 0.45), (-0.06, 0, 1.3), 0.015),
            rod((0, 0, 0.45), (0.06, 0, 1.3), 0.015),
            block(0.18, 0.05, 1.3, 1.34),
            block(0.12, 0.03, 0.85, 0.88),
        ],
    ),
    (
        'glasses',
        '眼镜',
        'Glasses',
        'props',
        [
            *ring(-0.035, 0, 0.022, 0.022, 0.003),
            *ring(0.035, 0, 0.022, 0.022, 0.003),
            rod((-0.013, 0, 0.022), (0.013, 0, 0.022), 0.003),
            *[rod((x, 0, 0.022), (x, 0.13, 0.022), 0.003) for x in (-0.057, 0.057)],
        ],
    ),
    ('hat', '帽子', 'Hat', 'props', [cyl(0, 0, 0, 0.012, 0.17), cyl(0, 0, 0.012, 0.12, 0.1, 0.085)]),
    ('helmet', '头盔', 'Helmet', 'props', [ball(0, 0, 0.1, 0.15, 0.82), cyl(0, -0.03, 0.03, 0.06, 0.155)]),
    (
        'gift_box',
        '礼盒',
        'Gift box',
        'props',
        [block(0.25, 0.25, 0, 0.18), block(0.27, 0.04, 0, 0.19), block(0.04, 0.27, 0, 0.19), ball(0, 0, 0.21, 0.035)],
    ),
    (
        'flower_bouquet',
        '花束',
        'Bouquet',
        'props',
        [
            cyl(0, 0, 0, 0.3, 0.025, 0.09),
            *[ball(x, y, 0.35, 0.06) for x, y in ((0, 0), (0.07, 0.02), (-0.07, 0.01), (0.01, 0.07), (0.0, -0.07))],
        ],
    ),
    (
        'toy_bear',
        '玩具熊',
        'Teddy bear',
        'props',
        [
            ball(0, 0, 0.13, 0.11, 1.15),
            ball(0, 0, 0.33, 0.09),
            *[ball(x, 0, 0.41, 0.035) for x in (-0.07, 0.07)],
            *[ball(x, -0.02, 0.18, 0.045) for x in (-0.12, 0.12)],
            *[ball(x, -0.07, 0.05, 0.055) for x in (-0.07, 0.07)],
        ],
    ),
    (
        'flashlight',
        '手电筒',
        'Torch',
        'props',
        [rod((-0.09, 0, 0.03), (0.05, 0, 0.03), 0.022), rod((0.05, 0, 0.03), (0.1, 0, 0.03), 0.03)],
    ),
    (
        'hammer',
        '锤子',
        'Hammer',
        'props',
        [rod((-0.15, 0, 0.02), (0.13, 0, 0.02), 0.016), block(0.05, 0.13, 0, 0.045, x=0.14)],
    ),
    (
        'pistol_prop',
        '道具手枪',
        'Prop pistol',
        'props',
        [
            box(-0.09, 0.09, -0.016, 0.016, 0.1, 0.14),
            box(0.02, 0.075, -0.015, 0.015, 0.0, 0.1),
            box(-0.01, 0.02, -0.006, 0.006, 0.07, 0.08),
        ],
    ),
    (
        'sword_prop',
        '道具剑',
        'Prop sword',
        'props',
        [
            box(-0.03, 0.03, -0.005, 0.005, 0.22, 1.0),
            block(0.2, 0.03, 0.19, 0.22),
            cyl(0, 0, 0.02, 0.19, 0.018),
            ball(0, 0, 0.02, 0.028),
        ],
    ),
    # ---------- Street ----------
    (
        'traffic_light',
        '红绿灯',
        'Traffic lights',
        'street',
        [
            cyl(0, 0, 0, 3.2, 0.07),
            block(0.3, 0.22, 3.2, 4.1),
            *[disc(0, -0.13, z, 0.09, 0.04) for z in (3.38, 3.65, 3.92)],
        ],
    ),
    ('road_sign', '路牌', 'Road sign', 'street', [cyl(0, 0, 0, 2.3, 0.03), disc(0, -0.04, 2.3, 0.3, 0.04)]),
    (
        'direction_sign',
        '指示牌',
        'Direction sign',
        'street',
        [*[cyl(x, 0, 0, 2.0, 0.04) for x in (-0.55, 0.55)], box(-0.7, 0.7, -0.05, -0.03, 1.5, 2.1)],
    ),
    (
        'bus_stop',
        '公交站台',
        'Bus shelter',
        'street',
        [
            *[cyl(x, 0.6, 0, 2.4, 0.04) for x in (-1.5, 1.5)],
            box(-1.6, 1.6, -0.4, 0.75, 2.4, 2.5),
            box(-1.5, 1.5, 0.6, 0.64, 0.5, 2.0),
            box(-1.0, 1.0, 0.2, 0.55, 0.42, 0.47),
            *[box(x, x + 0.06, 0.3, 0.45, 0, 0.42) for x in (-0.9, 0.84)],
        ],
    ),
    (
        'fire_hydrant',
        '消防栓',
        'Fire hydrant',
        'street',
        [
            cyl(0, 0, 0, 0.6, 0.12),
            ball(0, 0, 0.6, 0.12, 0.7),
            rod((-0.19, 0, 0.42), (0.19, 0, 0.42), 0.06),
            cyl(0, 0, 0, 0.05, 0.17),
        ],
    ),
    (
        'mailbox',
        '邮筒',
        'Post box',
        'street',
        [cyl(0, 0, 0, 1.15, 0.25), ball(0, 0, 1.15, 0.27, 0.5), box(-0.12, 0.12, -0.27, -0.24, 0.9, 0.95)],
    ),
    (
        'phone_booth',
        '电话亭',
        'Phone booth',
        'street',
        [
            block(0.95, 0.95, 0, 0.08),
            block(1.0, 1.0, 2.3, 2.45),
            *[box(x, x + 0.07, y, y + 0.07, 0.08, 2.3) for x in (-0.47, 0.4) for y in (-0.47, 0.4)],
            box(-0.4, 0.4, 0.42, 0.45, 0.08, 2.3),
            block(0.25, 0.12, 1.1, 1.5, y=0.36),
        ],
    ),
    ('bollard', '隔离桩', 'Bollard', 'street', [cyl(0, 0, 0, 0.8, 0.08), ball(0, 0, 0.8, 0.09)]),
    (
        'barrier',
        '路障',
        'Road barrier',
        'street',
        [
            box(-0.9, 0.9, -0.04, 0.04, 0.65, 0.9),
            box(-0.9, 0.9, -0.03, 0.03, 0.3, 0.45),
            *[block(0.08, 0.45, 0, 0.06, x=x) for x in (-0.75, 0.75)],
            *[block(0.06, 0.06, 0.06, 0.65, x=x) for x in (-0.75, 0.75)],
        ],
    ),
    (
        'crowd_barrier',
        '铁马护栏',
        'Crowd barrier',
        'street',
        [
            rod((-1.0, 0, 1.05), (1.0, 0, 1.05), 0.022),
            rod((-1.0, 0, 0.2), (1.0, 0, 0.2), 0.022),
            *[rod((i * 0.2, 0, 0.2), (i * 0.2, 0, 1.05), 0.012) for i in range(-5, 6)],
            *[rod((x, -0.25, 0.02), (x, 0.25, 0.02), 0.022) for x in (-0.9, 0.9)],
            *[rod((x, 0, 0.02), (x, 0, 0.2), 0.022) for x in (-0.9, 0.9)],
        ],
    ),
    (
        'dumpster',
        '大垃圾箱',
        'Skip',
        'street',
        [
            block(1.6, 0.9, 0.2, 1.1),
            block(1.7, 1.0, 1.1, 1.18),
            *[ball(x, y, 0.1, 0.1) for x in (-0.65, 0.65) for y in (-0.3, 0.3)],
            *[block(0.06, 0.06, 0.14, 0.2, x=x, y=y) for x in (-0.65, 0.65) for y in (-0.3, 0.3)],
        ],
    ),
    (
        'vending_machine',
        '自动售货机',
        'Vending machine',
        'street',
        [
            block(0.9, 0.75, 0, 1.85),
            box(-0.38, 0.18, -0.39, -0.375, 0.6, 1.7),
            box(0.24, 0.4, -0.39, -0.375, 0.9, 1.4),
            box(-0.35, 0.15, -0.4, -0.375, 0.25, 0.4),
        ],
    ),
    (
        'atm',
        '取款机',
        'Cash machine',
        'street',
        [
            block(0.65, 0.6, 0, 1.0),
            block(0.65, 0.35, 1.0, 1.55, y=0.125),
            box(-0.2, 0.2, -0.06, -0.05, 1.12, 1.45),
            block(0.4, 0.18, 1.0, 1.04, y=-0.18),
        ],
    ),
    (
        'billboard',
        '广告牌',
        'Billboard',
        'street',
        [*[cyl(x, 0.05, 0, 2.0, 0.08) for x in (-1.2, 1.2)], box(-1.8, 1.8, -0.05, 0.02, 1.8, 3.8)],
    ),
    (
        'utility_pole',
        '电线杆',
        'Utility pole',
        'street',
        [cyl(0, 0, 0, 7.0, 0.17, 0.11), block(1.4, 0.08, 6.5, 6.6), block(1.0, 0.08, 6.0, 6.1)],
    ),
    (
        'kiosk',
        '售货亭',
        'Kiosk',
        'street',
        [
            block(2.0, 1.4, 0, 1.0),
            *[block(0.1, 0.1, 1.0, 2.2, x=x, y=y) for x in (-0.94, 0.94) for y in (-0.64, 0.64)],
            box(-1.0, 1.0, 0.6, 0.7, 1.0, 2.2),
            block(2.4, 1.8, 2.2, 2.35),
        ],
    ),
    ('manhole', '井盖', 'Manhole cover', 'street', [cyl(0, 0, 0, 0.012, 0.38)]),
    # ---------- Shops, restaurants, hospitals ----------
    (
        'shop_counter',
        '收银台',
        'Shop counter',
        'shop',
        [
            block(1.8, 0.6, 0, 1.0),
            block(1.9, 0.7, 1.0, 1.05),
            block(0.35, 0.3, 1.05, 1.15, x=0.5),
            block(0.3, 0.03, 1.15, 1.38, x=0.5, y=0.05),
        ],
    ),
    (
        'bar_counter',
        '吧台',
        'Bar counter',
        'shop',
        [
            block(2.6, 0.55, 0, 1.05),
            block(2.8, 0.75, 1.05, 1.11),
            rod((-1.3, -0.36, 0.2), (1.3, -0.36, 0.2), 0.025),
            *[rod((x, -0.36, 0.2), (x, -0.27, 0.2), 0.02) for x in (-1.2, 0, 1.2)],
        ],
    ),
    (
        'store_shelf',
        '超市货架',
        'Shop shelving',
        'shop',
        [
            *[block(0.04, 0.5, 0, 1.8, x=x) for x in (-0.9, 0.9)],
            *[block(1.8, 0.5, z, z + 0.035) for z in (0.1, 0.55, 1.0, 1.45)],
            *[block(0.16, 0.25, z + 0.035, z + 0.3, x=i * 0.24) for z in (0.1, 0.55, 1.0, 1.45) for i in range(-3, 4)],
        ],
    ),
    (
        'shopping_cart',
        '购物车',
        'Shopping trolley',
        'shop',
        [
            box(-0.28, 0.28, -0.4, 0.4, 0.5, 0.54),
            *[box(x, x + 0.015, -0.4, 0.4, 0.54, 0.9) for x in (-0.28, 0.265)],
            *[box(-0.28, 0.28, y, y + 0.015, 0.54, 0.9) for y in (-0.4, 0.385)],
            rod((-0.28, 0.52, 1.0), (0.28, 0.52, 1.0), 0.018),
            *[rod((x, 0.39, 0.88), (x, 0.52, 1.0), 0.012) for x in (-0.28, 0.28)],
            *[rod((x, y, 0.12), (x, y * 0.85, 0.52), 0.012) for x in (-0.25, 0.25) for y in (-0.35, 0.35)],
            *[wheel(x, y, 0.07, 0.07, 0.04) for x in (-0.25, 0.25) for y in (-0.35, 0.35)],
        ],
    ),
    (
        'mannequin_bust',
        '半身模特架',
        'Dress form',
        'shop',
        [
            cyl(0, 0, 0, 0.03, 0.22),
            cyl(0, 0, 0.03, 0.95, 0.02),
            cyl(0, 0, 0.95, 1.2, 0.14, 0.12),
            cyl(0, 0, 1.2, 1.5, 0.12, 0.2),
            ball(0, 0, 1.5, 0.2, 0.35),
            cyl(0, 0, 1.5, 1.66, 0.055),
        ],
    ),
    (
        'dining_booth',
        '卡座',
        'Booth seat',
        'shop',
        [block(1.3, 0.55, 0, 0.45), box(-0.65, 0.65, 0.18, 0.32, 0.45, 1.15)],
    ),
    (
        'menu_board',
        '立式菜单牌',
        'Menu board',
        'shop',
        [
            box(-0.3, 0.3, -0.02, 0.02, 0.35, 1.2),
            *[rod((x, -0.2, 0.01), (x, 0, 0.4), 0.015) for x in (-0.26, 0.26)],
            *[rod((x, 0.2, 0.01), (x, 0, 0.4), 0.015) for x in (-0.26, 0.26)],
        ],
    ),
    (
        'hospital_bed',
        '病床',
        'Hospital bed',
        'shop',
        [
            block(0.95, 2.05, 0.45, 0.55),
            block(0.9, 1.95, 0.55, 0.68),
            box(-0.48, 0.48, 1.0, 1.06, 0.2, 1.05),
            box(-0.48, 0.48, -1.06, -1.0, 0.2, 0.85),
            *legs(0.95, 2.05, 0.45, 0.05),
            *[rod((x, -0.5, 0.82), (x, 0.5, 0.82), 0.015) for x in (-0.49, 0.49)],
            *[rod((x, y, 0.55), (x, y, 0.82), 0.012) for x in (-0.49, 0.49) for y in (-0.5, 0.5)],
        ],
    ),
    (
        'iv_stand',
        '输液架',
        'Drip stand',
        'shop',
        [
            *[rod((0, 0, 0.06), (x * 0.25, y * 0.25, 0.03), 0.015) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1))],
            cyl(0, 0, 0.03, 1.9, 0.012),
            rod((-0.15, 0, 1.9), (0.15, 0, 1.9), 0.01),
            block(0.1, 0.03, 1.6, 1.82, x=0.14),
        ],
    ),
    (
        'stretcher',
        '担架',
        'Stretcher',
        'shop',
        [
            box(-0.28, 0.28, -0.95, 0.95, 0.08, 0.14),
            *[rod((x, -1.15, 0.11), (x, 1.15, 0.11), 0.022) for x in (-0.3, 0.3)],
            *legs(0.56, 1.7, 0.08, 0.04),
        ],
    ),
    (
        'waiting_bench',
        '候诊排椅',
        'Waiting-room seats',
        'shop',
        [
            *[block(0.5, 0.48, 0.42, 0.47, x=x) for x in (-0.55, 0, 0.55)],
            *[box(x - 0.25, x + 0.25, 0.2, 0.25, 0.52, 0.9) for x in (-0.55, 0, 0.55)],
            box(-0.82, 0.82, 0.0, 0.08, 0.36, 0.42),
            *[block(0.05, 0.4, 0, 0.36, x=x) for x in (-0.75, 0.75)],
            *[box(x - 0.02, x + 0.02, 0.18, 0.23, 0.45, 0.55) for x in (-0.55, 0, 0.55)],
        ],
    ),
    # ---------- Sport and music ----------
    ('basketball', '篮球', 'Basketball', 'sport', [ball(0, 0, 0.12, 0.12)]),
    ('football', '足球', 'Football', 'sport', [ball(0, 0, 0.11, 0.11)]),
    ('small_ball', '网球', 'Tennis ball', 'sport', [ball(0, 0, 0.033, 0.033)]),
    (
        'basketball_hoop',
        '篮球架',
        'Basketball hoop',
        'sport',
        [
            block(0.8, 1.0, 0, 0.2, y=0.5),
            cyl(0, 0.5, 0.2, 3.0, 0.08),
            rod((0, 0.5, 2.95), (0, 0.0, 3.2), 0.06),
            box(-0.9, 0.9, -0.04, 0.0, 2.9, 3.95),
            *ring(0, -0.27, 3.05, 0.23, 0.012, 16, 'xy'),
        ],
    ),
    (
        'goal',
        '球门',
        'Football goal',
        'sport',
        [
            *[rod((x, 0, 0), (x, 0, 2.0), 0.05) for x in (-1.5, 1.5)],
            rod((-1.5, 0, 2.0), (1.5, 0, 2.0), 0.05),
            *[rod((x, 0, 2.0), (x, 0.9, 0.03), 0.025) for x in (-1.5, 1.5)],
            rod((-1.5, 0.9, 0.03), (1.5, 0.9, 0.03), 0.03),
        ],
    ),
    ('racket', '球拍', 'Racket', 'sport', [*ring(0, 0, 0.53, 0.14, 0.012, 16), rod((0, 0, 0), (0, 0, 0.39), 0.016)]),
    (
        'bat',
        '球棒',
        'Baseball bat',
        'sport',
        [cyl(0, 0, 0, 0.03, 0.026), cyl(0, 0, 0.03, 0.35, 0.013), cyl(0, 0, 0.35, 0.82, 0.013, 0.033)],
    ),
    (
        'dumbbell',
        '哑铃',
        'Dumbbell',
        'sport',
        [
            rod((-0.12, 0, 0.07), (0.12, 0, 0.07), 0.018),
            rod((-0.16, 0, 0.07), (-0.09, 0, 0.07), 0.07),
            rod((0.09, 0, 0.07), (0.16, 0, 0.07), 0.07),
        ],
    ),
    (
        'barbell',
        '杠铃',
        'Barbell',
        'sport',
        [
            rod((-1.05, 0, 0.22), (1.05, 0, 0.22), 0.016),
            *[rod((x, 0, 0.22), (x + 0.06, 0, 0.22), 0.22) for x in (-0.82, 0.76)],
        ],
    ),
    (
        'treadmill',
        '跑步机',
        'Treadmill',
        'sport',
        [
            block(0.75, 1.7, 0.05, 0.2),
            *[rod((x, -0.7, 0.2), (x, -0.8, 1.2), 0.03) for x in (-0.34, 0.34)],
            block(0.75, 0.15, 1.15, 1.35, y=-0.8),
            *[rod((x, -0.78, 1.0), (x, -0.35, 1.0), 0.022) for x in (-0.34, 0.34)],
            *legs(0.75, 1.7, 0.05, 0.08),
        ],
    ),
    (
        'weight_bench',
        '健身凳',
        'Weight bench',
        'sport',
        [
            block(0.3, 1.2, 0.42, 0.5),
            *[block(0.4, 0.07, 0, 0.05, y=y) for y in (-0.45, 0.45)],
            *[block(0.07, 0.07, 0.05, 0.42, y=y) for y in (-0.45, 0.45)],
        ],
    ),
    (
        'punching_bag',
        '沙袋',
        'Punching bag',
        'sport',
        [
            cyl(0, 0, 0.7, 1.7, 0.18),
            rod((0, 0, 1.7), (0, 0, 2.3), 0.01),
            cyl(0, 0, 0, 0.04, 0.4),
            rod((0, 0.35, 0.04), (0, 0.35, 2.3), 0.035),
            rod((0, 0.35, 2.3), (0, 0, 2.3), 0.035),
        ],
    ),
    ('yoga_mat', '瑜伽垫', 'Yoga mat', 'sport', [block(0.62, 1.8, 0, 0.01)]),
    (
        'skateboard',
        '滑板',
        'Skateboard',
        'sport',
        [
            block(0.2, 0.8, 0.08, 0.1),
            *[wheel(x, y, 0.03, 0.03, 0.035) for x in (-0.08, 0.08) for y in (-0.27, 0.27)],
            *[block(0.18, 0.04, 0.05, 0.08, y=y) for y in (-0.27, 0.27)],
        ],
    ),
    (
        'scooter',
        '滑板车',
        'Kick scooter',
        'sport',
        [
            block(0.14, 0.6, 0.11, 0.14),
            *[wheel(0, y, 0.09, 0.09, 0.05) for y in (-0.4, 0.38)],
            rod((0, -0.4, 0.09), (0, -0.33, 1.0), 0.022),
            rod((-0.22, -0.33, 1.0), (0.22, -0.33, 1.0), 0.02),
            rod((0, 0.3, 0.12), (0, 0.38, 0.09), 0.02),
        ],
    ),
    (
        'guitar',
        '吉他',
        'Guitar',
        'sport',
        [
            disc(0, 0, 0.2, 0.2, 0.1),
            disc(0, 0, 0.45, 0.15, 0.1),
            box(-0.028, 0.028, -0.04, 0.0, 0.55, 1.0),
            block(0.085, 0.04, 1.0, 1.14, y=-0.02),
        ],
    ),
    (
        'piano',
        '立式钢琴',
        'Upright piano',
        'sport',
        [
            block(1.5, 0.35, 0, 1.25, y=0.12),
            box(-0.75, 0.75, -0.3, -0.05, 0.66, 0.76),
            *[block(0.09, 0.09, 0, 0.66, x=x, y=-0.23) for x in (-0.68, 0.68)],
            box(-0.6, 0.6, -0.07, -0.05, 0.9, 1.1),
        ],
    ),
    (
        'drum_kit',
        '架子鼓',
        'Drum kit',
        'sport',
        [
            disc(0, 0, 0.28, 0.28, 0.4),
            cyl(-0.45, 0.1, 0.55, 0.7, 0.17),
            cyl(0.45, 0.15, 0.4, 0.75, 0.2),
            *[cyl(x, y, 0, 0.55 if x < 0 else 0.4, 0.02) for x, y in ((-0.45, 0.1), (0.45, 0.15))],
            *[cyl(x, -0.05, 0, 1.1, 0.012) for x in (-0.75, 0.75)],
            *[cyl(x, -0.05, 1.1, 1.115, 0.22) for x in (-0.75, 0.75)],
        ],
    ),
    # ---------- Outdoor ----------
    ('hedge', '树篱', 'Hedge', 'outdoor', [block(2.0, 0.5, 0, 0.9)]),
    (
        'flower_bed',
        '花坛',
        'Flower bed',
        'outdoor',
        [block(1.6, 0.6, 0, 0.3), *[ball(i * 0.25, 0, 0.38, 0.13) for i in range(-3, 4)]],
    ),
    (
        'palm_tree',
        '棕榈树',
        'Palm tree',
        'outdoor',
        [
            cyl(0, 0, 0, 3.6, 0.17, 0.1),
            ball(0, 0, 3.65, 0.22),
            *[
                rod((0, 0, 3.7), (x * 1.4, y * 1.4, 3.35), 0.07)
                for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7))
            ],
        ],
    ),
    (
        'bamboo',
        '竹丛',
        'Bamboo',
        'outdoor',
        [
            *[
                cyl(x, y, 0, h, 0.03)
                for x, y, h in (
                    (0, 0, 3.0),
                    (0.2, 0.1, 2.6),
                    (-0.18, 0.12, 2.8),
                    (0.08, -0.16, 2.3),
                    (-0.12, -0.1, 3.2),
                )
            ],
            *[
                ball(x, y, z, 0.25, 0.6)
                for x, y, z in ((0, 0, 3.0), (0.2, 0.1, 2.5), (-0.18, 0.12, 2.7), (-0.12, -0.1, 3.2))
            ],
        ],
    ),
    ('boulder', '大岩石', 'Boulder', 'outdoor', [ball(0, 0, 0.6, 0.9, 0.75), ball(0.6, 0.2, 0.4, 0.6, 0.75)]),
    ('tent', '帐篷', 'Tent', 'outdoor', [gable(2.2, 2.2, 0, 1.4)]),
    (
        'patio_umbrella',
        '遮阳伞',
        'Parasol',
        'outdoor',
        [cyl(0, 0, 0, 0.08, 0.28), cyl(0, 0, 0.08, 2.3, 0.025), cyl(0, 0, 2.0, 2.4, 1.25, 0.05)],
    ),
    (
        'swing',
        '秋千',
        'Swing',
        'outdoor',
        [
            *[rod((x, y, 0), (x, 0, 2.2), 0.04) for x in (-0.9, 0.9) for y in (-0.6, 0.6)],
            rod((-0.95, 0, 2.2), (0.95, 0, 2.2), 0.05),
            *[rod((x, 0, 0.5), (x, 0, 2.2), 0.01) for x in (-0.25, 0.25)],
            block(0.6, 0.2, 0.46, 0.5),
        ],
    ),
    (
        'slide',
        '滑梯',
        'Slide',
        'outdoor',
        [
            box(-0.3, 0.3, 0.3, 0.9, 1.3, 1.36),
            *[rod((x, y, 0), (x, y, 1.3), 0.03) for x in (-0.28, 0.28) for y in (0.35, 0.85)],
            *[box(-0.28, 0.28, 0.9 + i * 0.12, 1.0 + i * 0.12, 1.08 - i * 0.22, 1.12 - i * 0.22) for i in range(5)],
            *[rod((x, 0.3, 1.33), (x, -1.4, 0.2), 0.03) for x in (-0.3, 0.3)],
            rod((0, 0.3, 1.3), (0, -1.4, 0.17), 0.09),
            *[rod((x, 0.92, 1.3), (x, 1.5, 0.02), 0.025) for x in (-0.28, 0.28)],
        ],
    ),
    (
        'fountain',
        '喷泉',
        'Fountain',
        'outdoor',
        [
            cyl(0, 0, 0, 0.35, 1.2),
            cyl(0, 0, 0.35, 1.0, 0.14),
            cyl(0, 0, 1.0, 1.15, 0.2, 0.55),
            cyl(0, 0, 1.15, 1.6, 0.05),
            ball(0, 0, 1.65, 0.12),
        ],
    ),
    (
        'gazebo',
        '凉亭',
        'Pavilion',
        'outdoor',
        [
            cyl(0, 0, 0, 0.15, 1.7),
            *[cyl(x, y, 0.15, 2.4, 0.08) for x in (-1.0, 1.0) for y in (-1.0, 1.0)],
            cyl(0, 0, 2.4, 3.3, 1.9, 0.05),
        ],
    ),
    (
        'dog',
        '狗',
        'Dog',
        'outdoor',
        [
            block(0.24, 0.62, 0.3, 0.56),
            ball(0, -0.38, 0.66, 0.13),
            block(0.1, 0.14, 0.58, 0.66, y=-0.5),
            *[cyl(x, y, 0, 0.32, 0.04) for x in (-0.08, 0.08) for y in (-0.23, 0.23)],
            rod((0, 0.3, 0.52), (0, 0.5, 0.68), 0.025),
            *[ball(x, -0.36, 0.79, 0.04) for x in (-0.08, 0.08)],
        ],
    ),
    (
        'cat',
        '猫',
        'Cat',
        'outdoor',
        [
            ball(0, 0.03, 0.14, 0.12, 0.9),
            ball(0, -0.11, 0.27, 0.075),
            *[cyl(x, -0.11, 0.32, 0.37, 0.025, 0.002) for x in (-0.04, 0.04)],
            *[cyl(x, -0.05, 0, 0.12, 0.022) for x in (-0.05, 0.05)],
            rod((0, 0.13, 0.1), (0.06, 0.27, 0.22), 0.02),
        ],
    ),
    (
        'horse',
        '马',
        'Horse',
        'outdoor',
        [
            block(0.55, 1.5, 0.95, 1.55),
            rod((0, -0.65, 1.4), (0, -1.05, 1.95), 0.17),
            block(0.24, 0.55, 1.85, 2.1, y=-1.2),
            *[cyl(x, y, 0, 1.0, 0.08) for x in (-0.18, 0.18) for y in (-0.6, 0.6)],
            rod((0, 0.75, 1.45), (0, 1.0, 0.7), 0.07),
            *[ball(x, -1.0, 2.14, 0.06) for x in (-0.08, 0.08)],
        ],
    ),
    (
        'campfire',
        '篝火',
        'Campfire',
        'outdoor',
        [
            *[rod((x * 0.4, y * 0.4, 0.05), (0, 0, 0.2), 0.05) for x, y in ((1, 0), (-0.5, 0.87), (-0.5, -0.87))],
            cyl(0, 0, 0.12, 0.65, 0.16, 0.01),
        ],
    ),
    (
        'well',
        '水井',
        'Well',
        'outdoor',
        [
            cyl(0, 0, 0, 0.75, 0.7),
            *[block(0.1, 0.1, 0.75, 1.9, x=x) for x in (-0.6, 0.6)],
            block(1.6, 0.9, 1.9, 2.0),
            rod((-0.6, 0, 1.5), (0.6, 0, 1.5), 0.04),
        ],
    ),
    # ---------- Vehicles ----------
    (
        'suv',
        '越野车',
        'SUV',
        'vehicles',
        [block(1.95, 4.6, 0.45, 1.1), block(1.85, 2.8, 1.1, 1.8, y=0.5), *car_wheels(1.95, 4.6, 0.4, 0.26)],
    ),
    (
        'taxi',
        '出租车',
        'Taxi',
        'vehicles',
        [
            block(1.8, 4.5, 0.35, 0.9),
            block(1.7, 2.3, 0.9, 1.45, y=0.25),
            block(0.5, 0.25, 1.45, 1.6, y=0.1),
            *car_wheels(1.8, 4.5, 0.34),
        ],
    ),
    (
        'truck',
        '货车',
        'Lorry',
        'vehicles',
        [
            block(2.3, 1.9, 0.7, 2.7, y=-2.3),
            block(2.4, 4.4, 0.95, 3.2, y=1.0),
            block(1.2, 6.2, 0.6, 0.95, y=-0.1),
            *[wheel(x, y, 0.52, 0.52, 0.32) for x in (-1.05, 1.05) for y in (-2.4, 1.6, 2.6)],
        ],
    ),
    (
        'pickup',
        '皮卡',
        'Pickup truck',
        'vehicles',
        [
            block(1.9, 5.2, 0.5, 0.9),
            block(1.85, 1.9, 0.9, 1.8, y=-0.4),
            *[box(x, x + 0.08, 0.55, 2.6, 0.9, 1.25) for x in (-0.95, 0.87)],
            box(-0.95, 0.95, 2.52, 2.6, 0.9, 1.25),
            *car_wheels(1.9, 5.2, 0.42, 0.28, 0.31),
        ],
    ),
    (
        'police_car',
        '警车',
        'Police car',
        'vehicles',
        [
            block(1.8, 4.6, 0.35, 0.92),
            block(1.7, 2.3, 0.92, 1.47, y=0.25),
            block(1.1, 0.3, 1.47, 1.6, y=0.15),
            *car_wheels(1.8, 4.6, 0.34),
        ],
    ),
    (
        'ambulance',
        '救护车',
        'Ambulance',
        'vehicles',
        [
            block(2.1, 1.6, 0.55, 2.0, y=-2.0),
            block(2.2, 3.8, 0.55, 2.7, y=0.7),
            block(1.0, 0.3, 2.0, 2.15, y=-2.2),
            *[wheel(x, y, 0.42, 0.42, 0.28) for x in (-0.96, 0.96) for y in (-1.9, 1.7)],
        ],
    ),
    (
        'electric_bike',
        '电动车',
        'Electric scooter bike',
        'vehicles',
        [
            wheel(0, -0.6, 0.23, 0.23, 0.09),
            wheel(0, 0.6, 0.23, 0.23, 0.09),
            block(0.3, 0.55, 0.25, 0.32),
            block(0.32, 0.55, 0.32, 0.72, y=0.45),
            block(0.26, 0.6, 0.72, 0.82, y=0.4),
            rod((0, -0.6, 0.23), (0, -0.45, 0.95), 0.04),
            rod((-0.28, -0.45, 1.0), (0.28, -0.45, 1.0), 0.022),
            block(0.3, 0.12, 0.32, 0.85, y=-0.42),
        ],
    ),
    (
        'tricycle',
        '三轮车',
        'Cargo tricycle',
        'vehicles',
        [
            wheel(0, -0.85, 0.3, 0.3, 0.1),
            *[wheel(x, 0.6, 0.3, 0.3, 0.1) for x in (-0.55, 0.55)],
            block(1.0, 1.3, 0.55, 0.62, y=0.55),
            *[box(x, x + 0.04, -0.1, 1.2, 0.62, 0.95) for x in (-0.5, 0.46)],
            box(-0.5, 0.5, 1.16, 1.2, 0.62, 0.95),
            rod((0, -0.85, 0.3), (0, -0.7, 1.0), 0.03),
            rod((-0.3, -0.7, 1.02), (0.3, -0.7, 1.02), 0.022),
            rod((0, -0.75, 0.55), (0, 0.0, 0.55), 0.03),
            block(0.22, 0.3, 0.78, 0.84, y=-0.3),
            cyl(0, -0.3, 0.55, 0.78, 0.025),
        ],
    ),
    (
        'stroller',
        '婴儿车',
        'Pushchair',
        'vehicles',
        [
            block(0.4, 0.55, 0.55, 0.75),
            box(-0.2, 0.2, 0.2, 0.3, 0.75, 1.0),
            *[wheel(x, y, 0.11, 0.11, 0.05) for x in (-0.23, 0.23) for y in (-0.3, 0.3)],
            *[rod((x, y, 0.11), (x, -y * 0.5, 0.56), 0.014) for x in (-0.2, 0.2) for y in (-0.3, 0.3)],
            *[rod((x, 0.27, 0.75), (x, 0.5, 1.02), 0.014) for x in (-0.18, 0.18)],
            rod((-0.18, 0.5, 1.02), (0.18, 0.5, 1.02), 0.018),
        ],
    ),
    (
        'hand_cart',
        '手推车',
        'Hand truck',
        'vehicles',
        [
            *[rod((x, 0.1, 0.1), (x, 0.3, 1.2), 0.018) for x in (-0.2, 0.2)],
            rod((-0.2, 0.3, 1.2), (0.2, 0.3, 1.2), 0.018),
            rod((-0.2, 0.18, 0.55), (0.2, 0.18, 0.55), 0.015),
            box(-0.25, 0.25, -0.22, 0.1, 0.02, 0.05),
            rod((-0.2, 0.1, 0.04), (-0.2, 0.1, 0.1), 0.02),
            rod((0.2, 0.1, 0.04), (0.2, 0.1, 0.1), 0.02),
            *[wheel(x, 0.15, 0.11, 0.11, 0.06) for x in (-0.28, 0.28)],
        ],
    ),
    (
        'boat',
        '小船',
        'Rowing boat',
        'vehicles',
        [
            block(1.2, 2.4, 0, 0.12),
            *[box(x, x + 0.08, -1.2, 1.2, 0.12, 0.55) for x in (-0.68, 0.6)],
            box(-0.68, 0.68, 1.2, 1.3, 0.0, 0.55),
            box(-0.45, 0.45, -1.55, -1.2, 0.05, 0.55),
            box(-0.2, 0.2, -1.75, -1.55, 0.15, 0.55),
            *[block(1.2, 0.2, 0.32, 0.36, y=y) for y in (-0.55, 0.45)],
        ],
    ),
    # ---------- Building parts ----------
    ('wall_long', '长墙', 'Long wall', 'building', [block(4.0, 0.2, 0, 2.7)]),
    (
        'wall_with_door',
        '带门洞的墙',
        'Wall with a doorway',
        'building',
        [box(-1.5, -0.45, -0.1, 0.1, 0, 2.7), box(0.45, 1.5, -0.1, 0.1, 0, 2.7), box(-0.45, 0.45, -0.1, 0.1, 2.1, 2.7)],
    ),
    (
        'wall_with_window',
        '带窗洞的墙',
        'Wall with a window',
        'building',
        [
            box(-1.5, -0.6, -0.1, 0.1, 0, 2.7),
            box(0.6, 1.5, -0.1, 0.1, 0, 2.7),
            box(-0.6, 0.6, -0.1, 0.1, 0, 0.9),
            box(-0.6, 0.6, -0.1, 0.1, 2.1, 2.7),
            box(-0.02, 0.02, -0.02, 0.02, 0.9, 2.1),
        ],
    ),
    (
        'glass_partition',
        '玻璃隔断',
        'Glass partition',
        'building',
        [
            *[block(0.05, 0.08, 0, 2.4, x=x) for x in (-1.0, 0, 1.0)],
            *[block(2.05, 0.08, z, z + 0.05) for z in (0, 1.1, 2.35)],
        ],
    ),
    (
        'double_door',
        '双开门',
        'Double doors',
        'building',
        [
            *[box(x, x + 0.08, -0.07, 0.07, 0, 2.18) for x in (-0.98, 0.9)],
            box(-0.98, 0.98, -0.07, 0.07, 2.1, 2.18),
            box(-0.9, -0.005, -0.025, 0.025, 0, 2.1),
            box(0.005, 0.9, -0.025, 0.025, 0, 2.1),
            *[rod((x, -0.06, 0.95), (x, -0.06, 1.25), 0.015) for x in (-0.08, 0.08)],
        ],
    ),
    (
        'elevator_door',
        '电梯门',
        'Lift doors',
        'building',
        [
            *[box(x, x + 0.18, -0.1, 0.1, 0, 2.3) for x in (-0.78, 0.6)],
            box(-0.78, 0.78, -0.1, 0.1, 2.15, 2.45),
            box(-0.6, -0.003, -0.03, 0.03, 0, 2.15),
            box(0.003, 0.6, -0.03, 0.03, 0, 2.15),
        ],
    ),
    (
        'escalator',
        '自动扶梯',
        'Escalator',
        'building',
        [
            *[box(-0.5, 0.5, -2.4 + i * 0.3, -2.1 + i * 0.3, 0, (i + 1) * 0.17) for i in range(16)],
            *[rod((x, -2.4, 1.0), (x, 2.4, 3.6), 0.06) for x in (-0.6, 0.6)],
            *[
                rod((x, y, z), (x, y, z + 0.95), 0.03)
                for x in (-0.6, 0.6)
                for y, z in ((-2.3, 0.1), (0.0, 1.35), (2.3, 2.6))
            ],
        ],
    ),
    (
        'gate',
        '铁门',
        'Iron gate',
        'building',
        [
            *[block(0.25, 0.25, 0, 2.3, x=x) for x in (-1.4, 1.4)],
            *[rod((i * 0.18, 0, 0.1), (i * 0.18, 0, 1.9), 0.015) for i in range(-6, 7)],
            *[rod((-1.28, 0, z), (1.28, 0, z), 0.025) for z in (0.3, 1.7)],
        ],
    ),
    (
        'balcony_rail',
        '阳台栏杆',
        'Balcony rail',
        'building',
        [
            rod((-1.2, 0, 1.1), (1.2, 0, 1.1), 0.035),
            rod((-1.2, 0, 0.1), (1.2, 0, 0.1), 0.02),
            *[rod((i * 0.15, 0, 0.0), (i * 0.15, 0, 1.1), 0.014) for i in range(-8, 9)],
        ],
    ),
    (
        'ladder',
        '梯子',
        'Ladder',
        'building',
        [
            *[rod((x, -0.35, 0), (x, 0.05, 2.0), 0.025) for x in (-0.22, 0.22)],
            *[rod((x, 0.45, 0), (x, 0.05, 2.0), 0.022) for x in (-0.22, 0.22)],
            *[
                rod((-0.22, -0.35 + z * 0.2, z), (0.22, -0.35 + z * 0.2, z), 0.02)
                for z in (0.3, 0.6, 0.9, 1.2, 1.5, 1.8)
            ],
        ],
    ),
    ('beam', '横梁', 'Beam', 'building', [block(3.0, 0.25, 2.45, 2.7)]),
    ('platform', '平台', 'Platform', 'building', [block(2.0, 1.5, 0, 0.4)]),
    ('chimney', '烟囱', 'Chimney', 'building', [block(0.6, 0.6, 0, 1.4), block(0.72, 0.72, 1.4, 1.52)]),
    ('roof', '屋顶', 'Roof', 'building', [gable(4.6, 4.0, 0, 1.3)]),
    (
        'house_front',
        '房屋外墙',
        'House front',
        'building',
        [
            box(-3.0, -0.55, -0.15, 0.15, 0, 3.0),
            box(0.55, 3.0, -0.15, 0.15, 0, 3.0),
            box(-0.55, 0.55, -0.15, 0.15, 2.2, 3.0),
            block(6.4, 0.6, 3.0, 3.15),
            *[box(x - 0.55, x + 0.55, -0.19, -0.15, z, z + 0.07) for x in (-1.9, 1.9) for z in (0.95, 2.1)],
            *[
                box(x - 0.035, x + 0.035, -0.19, -0.15, 0.95, 2.17)
                for x0 in (-1.9, 1.9)
                for x in (x0 - 0.52, x0, x0 + 0.52)
            ],
        ],
    ),
]

# these hang at their height, as the window does: they are not dropped to the floor
MOUNTED = {
    'window',
    'wall_clock',
    'picture_frame',
    'air_conditioner',
    'range_hood',
    'blackboard',
    'projector_screen',
    'beam',
}
