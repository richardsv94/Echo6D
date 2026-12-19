"""Geometrie voor de Silhouet-wisselaar: tandwielen, laagvormen en optimalisatie.

Alle maten in millimeters, hoeken in radialen tenzij anders vermeld.
Assenstelsel (bovenaanzicht): +x = rechts, -y = VOORKANT (kijker staat op -y).
Het silhouet is dus de projectie op de x-as.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

# ---------------------------------------------------------------------------
# Tandwielen
# ---------------------------------------------------------------------------

DRUKHOEK = math.radians(20)


def _rack_tand(m: float, speling: float) -> Polygon:
    """Eén tand van de 'snij-heugel' (de ruimte tussen twee tanden van het wiel).

    Lokale coördinaten: x langs de heugel, y' = hoogte boven de steeklijn
    (richting wielcentrum). De tand snijdt tot 1.25*m diep (voetspeling).
    """
    hw0 = math.pi * m / 4 + speling / 2  # halve breedte op de steeklijn
    t = math.tan(DRUKHOEK)
    y_lo, y_hi = -3.0 * m, 1.25 * m
    return Polygon([
        (-(hw0 + (-y_lo) * t), y_lo), (hw0 + (-y_lo) * t, y_lo),
        (hw0 - y_hi * t, y_hi), (-(hw0 - y_hi * t), y_hi),
    ])


@lru_cache(maxsize=None)
def uitwendig_tandwiel(z: int, m: float, speling: float = 0.15, stappen: int = 90) -> Polygon:
    """Uitwendig evolvente-tandwiel, gegenereerd door een heugel te laten afrollen.

    Ondersnijding bij weinig tanden wordt zo vanzelf correct meegenomen.
    Resultaat: een tand gecentreerd op hoek 0 (+x-as). Geen asgat.
    """
    rp = z * m / 2
    ra = rp + m
    blank = Point(0, 0).buffer(ra, 256)
    tand = _rack_tand(m, speling)
    bereik = 1.3 * ra / rp
    stukken = []
    for th in np.linspace(-bereik, bereik, stappen):
        # heugel ligt onder het wiel (steeklijn op y = -rp) en schuift mee
        t = affinity.translate(tand, xoff=rp * th, yoff=-rp)
        stukken.append(affinity.rotate(t, -th, origin=(0, 0), use_radians=True))
    ruimte = unary_union(stukken).intersection(Point(0, 0).buffer(ra + 1, 256))
    ruimtes = [affinity.rotate(ruimte, k * 2 * math.pi / z, origin=(0, 0), use_radians=True)
               for k in range(z)]
    wiel = blank.difference(unary_union(ruimtes))
    # de ruimte zat onderaan (-90°); draai zodat een TAND op 0° staat
    wiel = affinity.rotate(wiel, math.pi / 2 + math.pi / z, origin=(0, 0), use_radians=True)
    return _grootste(wiel).simplify(0.01)


def _grootste(g):
    if isinstance(g, MultiPolygon):
        return max(g.geoms, key=lambda p: p.area)
    return g


def planeet_fase(zon: Polygon, planeet: Polygon, cx: float, cy: float, p: int) -> float:
    """Zoek de draaihoek van de planeet waarbij hij spelingvrij in de zon grijpt."""
    stap = 2 * math.pi / p
    hoeken = np.linspace(0, stap, 361)[:-1]
    o = np.array([affinity.translate(affinity.rotate(planeet, a, origin=(0, 0), use_radians=True),
                                     cx, cy).intersection(zon).area for a in hoeken])
    vrij = o <= o.min() + 1e-6
    # midden van het (circulaire) vrije interval = speling gelijk verdeeld
    hoek_vrij = hoeken[vrij]
    z = np.exp(1j * hoek_vrij * p)
    return (np.angle(z.mean()) / p) % stap


@lru_cache(maxsize=None)
def tandkrans_gat(d: int, p: int, m: float, c: float, planeet_hoeken: tuple,
                  speling: float = 0.15) -> Polygon:
    """Binnenvertanding (tandkrans) die past bij zon d en drie planeten p.

    Gegenereerd door de planeten in het assenstelsel van de krans te laten
    afrollen (exact geconjugeerd profiel). Krans staat op hoek 0 als de zon
    op hoek 0 staat (psi = 0).
    """
    zr = d + 2 * p
    zon = uitwendig_tandwiel(d, m)
    planeet = uitwendig_tandwiel(p, m)
    fases = []
    for b in planeet_hoeken:
        cx, cy = c * math.cos(b), c * math.sin(b)
        fases.append(planeet_fase(zon, planeet, cx, cy, p))
    stukken = []
    psi_max = 2 * math.pi * zr / (3 * d) * 1.05
    n = int(max(200, psi_max * d / p / math.radians(0.75)))
    for psi in np.linspace(0, psi_max, n):
        krans_hoek = -psi * d / zr          # krans draait tegengesteld aan de zon
        pl_hoek = -psi * d / p              # planeet op vaste as
        for b, f in zip(planeet_hoeken, fases):
            cx, cy = c * math.cos(b), c * math.sin(b)
            pl = affinity.translate(affinity.rotate(planeet, f + pl_hoek, origin=(0, 0),
                                                    use_radians=True), cx, cy)
            # naar kransassenstelsel: terugdraaien over krans_hoek
            stukken.append(affinity.rotate(pl, -krans_hoek, origin=(0, 0), use_radians=True))
    gat = unary_union(stukken).buffer(speling, 16)
    # kop van de kranstanden 0.25*m terugsnijden (kopspeling)
    gat = unary_union([gat, Point(0, 0).buffer(zr * m / 2 - m, 256)])
    return _grootste(gat).simplify(0.01)


def gat_met_afplatting(diam: float, plat: float) -> Polygon:
    """D-vormig asgat (bijv. motoras 5 mm met afplatting op 'plat' vanaf centrum)."""
    return Point(0, 0).buffer(diam / 2, 64).intersection(box(-diam, -diam, plat, diam))


# ---------------------------------------------------------------------------
# Laagvormen: doorsnede van halfvlakken
# ---------------------------------------------------------------------------

def _clip(poly: np.ndarray, nx: float, ny: float, h: float) -> np.ndarray:
    """Sutherland-Hodgman (gevectoriseerd): houd punten met n·p <= h."""
    if len(poly) == 0:
        return poly
    s = poly @ np.array([nx, ny]) - h
    binnen = s <= 0
    if binnen.all():
        return poly
    b = np.roll(poly, -1, axis=0)
    sb = np.roll(s, -1)
    wissel = binnen != (sb <= 0)
    with np.errstate(divide='ignore', invalid='ignore'):
        t = np.where(wissel, s / (s - sb), 0.0)
    snij = poly + t[:, None] * (b - poly)
    kand = np.stack([poly, snij], axis=1).reshape(-1, 2)
    masker = np.stack([binnen, wissel], axis=1).reshape(-1)
    return kand[masker]


_CIRKEL = {}


def laag_veelhoek(beperkingen, rmax: float) -> np.ndarray:
    """Grootste convexe vorm binnen straal rmax die aan alle (richting, afstand)
    beperkingen voldoet. Raakt elke beperking, tenzij dat geometrisch onmogelijk is."""
    if rmax not in _CIRKEL:
        a = np.linspace(0, 2 * np.pi, 180, endpoint=False)
        _CIRKEL[rmax] = np.c_[rmax * np.cos(a), rmax * np.sin(a)]
    poly = _CIRKEL[rmax]
    for hoek, h in beperkingen:
        poly = _clip(poly, math.cos(hoek), math.sin(hoek), h)
    return poly


def uitsteek(poly: np.ndarray, theta: float):
    """(links, rechts) uitsteek langs x als de laag over theta gedraaid staat."""
    c, s = math.cos(theta), math.sin(theta)
    x = poly[:, 0] * c - poly[:, 1] * s
    return -x.min(), x.max()


def beperkingen_voor(ratio: float, doelen, psis):
    """doelen: lijst (links, rechts) per silhouet; psis: asomwentelingen."""
    uit = []
    for (L, R), psi in zip(doelen, psis):
        th = -ratio * psi * 2 * math.pi
        uit.append((-th, R))              # rechterrand: lokale richting -th
        uit.append((math.pi - th, L))     # linkerrand: tegenovergesteld
    return uit


def laag_fout(ratio, doelen, psis, rmax):
    poly = laag_veelhoek(beperkingen_voor(ratio, doelen, psis), rmax)
    e = 0.0
    for (L, R), psi in zip(doelen, psis):
        l, r = uitsteek(poly, -ratio * psi * 2 * math.pi)
        e += abs(l - L) + abs(r - R)
    return e


def afgeronde_vorm(poly: np.ndarray, gat_r: float, afronding: float) -> Polygon:
    vorm = Polygon(poly)
    if afronding > 0:
        vorm = vorm.buffer(-afronding, 16).buffer(afronding, 16)
    return vorm.difference(Point(0, 0).buffer(gat_r, 128))


# ---------------------------------------------------------------------------
# 7-segment graveerletters (zodat xTool geen lettertype nodig heeft)
# ---------------------------------------------------------------------------

_SEG = {
    'a': ((0, 1), (1, 1)), 'b': ((1, 1), (1, .5)), 'c': ((1, .5), (1, 0)),
    'd': ((0, 0), (1, 0)), 'e': ((0, 0), (0, .5)), 'f': ((0, .5), (0, 1)),
    'g': ((0, .5), (1, .5)),
}
_CIJFERS = {
    '0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd',
    '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg', '-': 'g',
    'A': 'abcefg', 'B': 'cdefg', 'C': 'adef', 'D': 'bcdeg', 'E': 'adefg', 'F': 'aefg',
    'H': 'bcefg', 'L': 'def', 'P': 'abefg', 'S': 'afgcd', 'U': 'bcdef', 'Z': 'abged',
    'R': 'eg', 'T': 'defg', 'O': 'abcdef', 'N': 'ceg', 'M': 'abcef', 'G': 'acdef',
}


def tekst_lijnen(tekst: str, x: float, y: float, h: float, hoek: float = 0.0):
    """Lijnstukken voor tekst, gecentreerd op (x, y), gedraaid over hoek."""
    w = 0.55 * h
    sp = 0.35 * h
    totaal = len(tekst) * w + (len(tekst) - 1) * sp
    lijnen = []
    for i, ch in enumerate(tekst.upper()):
        x0 = -totaal / 2 + i * (w + sp)
        for seg in _CIJFERS.get(ch, ''):
            (ax, ay), (bx, by) = _SEG[seg]
            lijnen.append(((x0 + ax * w, -h / 2 + ay * h), (x0 + bx * w, -h / 2 + by * h)))
    c, s = math.cos(hoek), math.sin(hoek)
    rot = lambda px, py: (x + px * c - py * s, y + px * s + py * c)
    return [(rot(*a), rot(*b)) for a, b in lijnen]
