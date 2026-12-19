"""3D-hoofdmodel en doorsnijden in horizontale plakken.

Twee bronnen:
  1. een ingebouwd, parametrisch 'Kafka-achtig' hoofd (signed distance field);
  2. een eigen STL-bestand (bijv. een 3D-scan van een buste).

Assenstelsel (levensgroot, in mm): x = rechts (gezien door de kijker),
-y = VOORKANT (het gezicht kijkt naar -y), z = omhoog, z = 0 onderkant van de boord.
"""
from __future__ import annotations

import math
import struct

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

# ---------------------------------------------------------------------------
# SDF-bouwstenen (benaderend, genoeg voor vloeiende vormen)
# ---------------------------------------------------------------------------


def ellipsoide(p, c, r):
    x = (p[0] - c[0]) / r[0]
    y = (p[1] - c[1]) / r[1]
    z = (p[2] - c[2]) / r[2]
    k = np.sqrt(x * x + y * y + z * z)
    return (k - 1.0) * min(r)


def capsule(p, a, b, r):
    px, py, pz = p[0] - a[0], p[1] - a[1], p[2] - a[2]
    bx, by, bz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    h = np.clip((px * bx + py * by + pz * bz) / (bx * bx + by * by + bz * bz), 0, 1)
    return np.sqrt((px - bx * h) ** 2 + (py - by * h) ** 2 + (pz - bz * h) ** 2) - r


def gedraaide_ellipsoide(p, c, r, hoek_z):
    """Ellipsoïde gedraaid om de z-as (voor de oren)."""
    cs, sn = math.cos(hoek_z), math.sin(hoek_z)
    x, y = p[0] - c[0], p[1] - c[1]
    q = (x * cs + y * sn + c[0], -x * sn + y * cs + c[1], p[2])
    return ellipsoide(q, c, r)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


# ---------------------------------------------------------------------------
# Het hoofd: smal gezicht, hoog voorhoofd, flinke uitstaande oren, donker haar
# naar achteren gekamd met volume boven het voorhoofd, hoge boord met das.
# Geïnspireerd op de bekende portretfoto's van Franz Kafka (1883–1924).
# ---------------------------------------------------------------------------
HOOFD_HOOGTE = 285.0   # van onderkant boord tot kruin (levensgroot)


def kafka_sdf(p):
    x, y, z = p
    # schedel
    d = ellipsoide(p, (0, 10, 188), (71, 97, 94))
    # achterhoofd iets voller
    d = smin(d, ellipsoide(p, (0, 38, 192), (64, 70, 76)), 12)
    # aangezicht en kaak (smal, naar onder toelopend)
    d = smin(d, ellipsoide(p, (0, -32, 132), (58, 60, 74)), 18)
    d = smin(d, ellipsoide(p, (0, -58, 96), (44, 44, 40)), 14)
    # kin: klein en iets puntig
    d = smin(d, ellipsoide(p, (0, -84, 70), (20, 15, 15)), 12)
    # jukbeenderen
    for sx in (-1, 1):
        d = smin(d, ellipsoide(p, (sx * 44, -56, 152), (17, 22, 13)), 16)
    # wenkbrauwboog
    d = smin(d, ellipsoide(p, (0, -80, 188), (48, 11, 8)), 10)
    # oogkassen (diepliggende ogen)
    for sx in (-1, 1):
        d = smax(d, -ellipsoide(p, (sx * 28, -93, 173), (15, 13, 9)), 6)
    # neus: rechte rug, iets lang
    d = smin(d, capsule(p, (0, -90, 176), (0, -114, 131), 8.5), 6)
    d = smin(d, ellipsoide(p, (0, -112, 128), (12, 11, 10)), 5)
    for sx in (-1, 1):
        d = smin(d, ellipsoide(p, (sx * 12, -103, 123), (9, 8, 6)), 4)
    # lippen (vrij vol)
    d = smin(d, ellipsoide(p, (0, -96, 104), (23, 9, 6)), 5)
    d = smin(d, ellipsoide(p, (0, -92, 93), (20, 9, 6)), 5)
    d = smax(d, -ellipsoide(p, (0, -104, 99), (21, 6, 1.6)), 1.5)
    # oren: groot en duidelijk uitstaand, iets achter het midden
    for sx in (-1, 1):
        oor = gedraaide_ellipsoide(p, (sx * 76, 16, 152), (19, 6, 33), -sx * math.radians(26))
        d = smin(d, oor, 6)
    # haar: volume op de schedel, hoger boven het voorhoofd, kort aan de zijkanten
    haar = ellipsoide(p, (0, 6, 196), (77, 104, 93))
    grens = 208 - 0.34 * y + 0.012 * x * x     # haargrens loopt naar achteren omlaag
    haar = smax(haar, grens - z, 4)
    kuif = ellipsoide(p, (5, -22, 258), (60, 64, 24))
    haar = smin(haar, kuif, 18)
    d = smin(d, haar, 6)
    # hals (slank)
    hals = np.sqrt((x / 43.0) ** 2 + ((y - 12) / 49.0) ** 2) * 43.0 - 43.0
    hals = smax(hals, z - 150, 2)
    d = smin(d, hals, 10)
    # hoge boord met V-opening en dasknoop
    boord = np.sqrt((x / 62.0) ** 2 + ((y - 8) / 66.0) ** 2) * 62.0 - 62.0
    boord = smax(boord, z - (52 - 0.10 * np.maximum(y, 0)), 2)
    boord = smax(boord, -z, 1)
    v = (np.abs(x) * 1.3 - (z - 4)) * 0.6     # V aan de voorkant
    boord = smax(boord, -smax(v, y + 40, 1), 2)
    d = smin(d, boord, 3)
    d = smin(d, ellipsoide(p, (0, -56, 30), (10, 10, 11)), 3)   # dasknoop
    return d


# ---------------------------------------------------------------------------
# Doorsnijden
# ---------------------------------------------------------------------------
def _contouren_naar_vorm(lijnen):
    polys = []
    for l in lijnen:
        if len(l) >= 4:
            p = Polygon(l)
            if not p.is_valid:
                p = p.buffer(0)
            if p.area > 1:
                polys.append(p)
    polys.sort(key=lambda p: -p.area)
    vorm = Polygon()
    for p in polys:   # even-oneven: gaten worden afgetrokken
        vorm = vorm.symmetric_difference(p)
    return vorm


def sdf_plak(sdf, z, bereik=150.0, stap=0.6):
    import contourpy
    xs = np.arange(-bereik, bereik + stap, stap)
    X, Y = np.meshgrid(xs, xs)
    Z = np.full_like(X, z)
    D = sdf((X, Y, Z))
    gen = contourpy.contour_generator(xs, xs, D)
    return _contouren_naar_vorm(gen.lines(0.0))


def lees_stl(pad):
    with open(pad, 'rb') as f:
        data = f.read()
    if data[:5].lower() == b'solid' and b'facet' in data[:400]:
        pts = []
        for regel in data.decode('ascii', 'ignore').splitlines():
            regel = regel.strip()
            if regel.startswith('vertex'):
                pts.append([float(v) for v in regel.split()[1:4]])
        return np.array(pts).reshape(-1, 3, 3)
    n = struct.unpack('<I', data[80:84])[0]
    arr = np.frombuffer(data[84:84 + n * 50], dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
    return arr['v'].astype(float)


def stl_plak(driehoeken, z):
    """Doorsnede van een driehoeksnet op hoogte z (gesloten net verwacht)."""
    from shapely.ops import polygonize
    v = driehoeken
    zs = v[:, :, 2] - z
    boven = zs > 0
    n_boven = boven.sum(axis=1)
    sel = (n_boven == 1) | (n_boven == 2)
    segs = []
    for tri, s in zip(v[sel], zs[sel]):
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (s[i] > 0) != (s[j] > 0):
                t = s[i] / (s[i] - s[j])
                pts.append(tuple(tri[i, :2] + t * (tri[j, :2] - tri[i, :2])))
        if len(pts) == 2:
            segs.append(pts)
    if not segs:
        return Polygon()
    from shapely.geometry import LineString
    ml = unary_union([LineString(sg) for sg in segs])
    polys = list(polygonize(ml))
    polys.sort(key=lambda p: -p.area)
    vorm = Polygon()
    for p in polys:
        vorm = vorm.symmetric_difference(p)
    return vorm
