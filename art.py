"""رسومات SVG: ألواح الخشب (شكل مختلف لكل صنف) وأيقونات المشاريع."""
import random

KINDS = ["أوضة نوم", "مطبخ", "دريسنج", "أخرى"]

# (سطح اللوح، الواجهة، الجنب، لون العروق)
PALETTES = {
    "oak": ("#D9A864", "#B98545", "#9B6B33", "#A9742F"),
    "walnut": ("#8B5A3C", "#6E4329", "#573420", "#4E301C"),
    "beech": ("#EBC891", "#CFA76E", "#B58B55", "#C08F4C"),
    "mdf": ("#C8A27A", "#A98259", "#8F6C48", "#A98259"),
    "hdf": ("#7A5535", "#5F3F26", "#4C311E", "#573A22"),
    "ply": ("#E4C48E", "#CFAE72", "#B9985D", "#C79B58"),
    "pine": ("#EDCF92", "#D4B26F", "#BA9654", "#C9A056"),
    "cherry": ("#B5654A", "#934A33", "#783A27", "#8A432E"),
}
KEYWORDS = [("زان", "beech"), ("ابلكاش", "ply"), ("أبلكاش", "ply"), ("بلوط", "oak"), ("اوك", "oak"),
            ("جوز", "walnut"), ("hdf", "hdf"), ("اتش دي", "hdf"), ("mdf", "mdf"), ("ام دي", "mdf"),
            ("صنوبر", "pine"), ("كرز", "cherry")]

A, B, C, D = (26, 92), (158, 46), (220, 70), (88, 116)   # سطح اللوح
H = 14                                                     # سمك اللوح في الرسم
LONG, SHORT = (132, -46), (62, 24)


def _pt(u, v):
    return A[0] + u * LONG[0] + v * SHORT[0], A[1] + u * LONG[1] + v * SHORT[1]


def _poly(points, fill, stroke="#00000033"):
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1" stroke-linejoin="round"/>'


def palette_for(name, seed):
    low = name.lower()
    for key, pal in KEYWORDS:
        if key in low:
            return pal
    return list(PALETTES)[seed % len(PALETTES)]


def board_svg(name, seed):
    pal = palette_for(name, seed)
    top, front, side, grain = PALETTES[pal]
    rng = random.Random(seed * 7919 + 13)
    variant = seed % 4
    out = ['<svg viewBox="0 0 246 146" xmlns="http://www.w3.org/2000/svg" '
           'style="width:100%;max-height:150px;display:block">',
           '<ellipse cx="124" cy="134" rx="104" ry="6" fill="#000" opacity=".22"/>',
           _poly([A, D, (D[0], D[1] + H), (A[0], A[1] + H)], front),
           _poly([D, C, (C[0], C[1] + H), (D[0], D[1] + H)], side),
           _poly([A, B, C, D], top)]
    if pal == "ply":  # طبقات الأبلكاش على حرف اللوح
        for k in range(1, 4):
            y = k * H / 4
            out.append(f'<path d="M{A[0]},{A[1]+y} L{D[0]},{D[1]+y} L{C[0]},{C[1]+y}" '
                       f'stroke="{grain}" stroke-width="1" fill="none" opacity=".7"/>')
    if pal in ("mdf", "hdf"):  # سطح ناعم منقط
        for _ in range(45):
            x, y = _pt(rng.uniform(.04, .96), rng.uniform(.06, .94))
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(.5, 1.1):.1f}" fill="{grain}" opacity=".45"/>')
    else:
        n = (7, 9, 6, 14)[variant]
        for i in range(n):
            v = (i + 1) / (n + 1)
            x0, y0 = _pt(0, v)
            x1, y1 = _pt(1, v)
            amp = (0, 5, 2, 1)[variant]
            c1x, c1y = _pt(.33, v + rng.uniform(-.08, .08) * amp / 3)
            c2x, c2y = _pt(.66, v + rng.uniform(-.08, .08) * amp / 3)
            out.append(f'<path d="M{x0:.1f},{y0:.1f} C{c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {x1:.1f},{y1:.1f}" '
                       f'stroke="{grain}" stroke-width="{rng.uniform(.7, 1.3):.1f}" fill="none" opacity=".6"/>')
    if variant == 2 and pal not in ("mdf", "hdf"):  # عقد الخشب
        for _ in range(2):
            cx, cy = _pt(rng.uniform(.2, .8), rng.uniform(.3, .7))
            for r in (7, 4.5, 2):
                out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r*1.6:.1f}" ry="{r*.8:.1f}" '
                           f'transform="rotate(-19 {cx:.1f} {cy:.1f})" fill="none" stroke="{grain}" opacity=".8"/>')
    out.append(f'<path d="M{A[0]},{A[1]} L{B[0]},{B[1]} L{C[0]},{C[1]}" stroke="#fff" opacity=".35" fill="none"/>')
    out.append("</svg>")
    return "".join(out)


def kind_of(project):
    """نوع المشروع للأيقونة (للمشاريع القديمة بنخمّنه من الاسم)."""
    if project.get("kind") in KINDS:
        return project["kind"]
    for text in (project.get("name", ""), project.get("type", "")):  # الاسم الأول ثم الطراز
        for word, kind in (("مطبخ", "مطبخ"), ("نوم", "أوضة نوم"), ("دريسنج", "دريسنج"), ("دولاب", "دريسنج")):
            if word in (text or ""):
                return kind
    return "أخرى"


W1, W2, W3 = "#B98545", "#8F6330", "#E4C48E"


def _rect(x, y, w, h, fill, rx=2):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="#00000033"/>'


def project_svg(kind):
    s = ['<svg viewBox="0 0 240 150" xmlns="http://www.w3.org/2000/svg" style="width:100%;max-height:150px;display:block">',
         '<ellipse cx="120" cy="140" rx="100" ry="6" fill="#000" opacity=".22"/>']
    if kind == "أوضة نوم":
        s += [_rect(30, 28, 14, 100, W2), _rect(196, 66, 12, 62, W2), _rect(44, 98, 152, 14, W1),
              _rect(44, 70, 152, 30, "#EDE7DB", 5), _rect(96, 66, 100, 34, "#4F86B5", 5),
              _rect(52, 60, 38, 16, "#FFFFFF", 8), _rect(48, 112, 8, 16, W2), _rect(184, 112, 8, 16, W2),
              _rect(214, 90, 14, 38, W1), _rect(216, 94, 10, 14, W3)]
    elif kind == "مطبخ":
        s += [_rect(18, 18, 204, 44, W1)]
        s += [_rect(22 + i * 68, 22, 62, 36, W3) + _rect(48 + i * 68, 48, 10, 4, "#6b4a2a", 1) for i in range(3)]
        s += [_rect(14, 82, 212, 8, "#5B5148"), _rect(18, 90, 204, 42, W1)]
        s += [_rect(22 + i * 68, 94, 62, 34, W3) + _rect(46 + i * 68, 100, 14, 4, "#6b4a2a", 1) for i in range(3)]
        s += [_rect(150, 70, 6, 12, "#9aa3a8", 2), _rect(150, 66, 22, 5, "#9aa3a8", 2)]
    elif kind == "دريسنج":
        s += [_rect(50, 12, 140, 120, W1), _rect(56, 18, 62, 108, W3), _rect(122, 18, 62, 108, W3),
              _rect(106, 60, 5, 22, "#6b4a2a", 2), _rect(129, 60, 5, 22, "#6b4a2a", 2),
              _rect(70, 30, 34, 30, "#00000011"), _rect(136, 30, 34, 30, "#00000011")]
    else:  # ترابيزة
        s += [_rect(30, 56, 180, 14, W1), _rect(44, 70, 12, 62, W2), _rect(184, 70, 12, 62, W2),
              _rect(56, 76, 128, 8, W2), _rect(40, 50, 160, 8, W3)]
    s.append("</svg>")
    return "".join(s)
