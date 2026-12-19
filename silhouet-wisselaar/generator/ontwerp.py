#!/usr/bin/env python3
"""Silhouet-wisselaar: generator voor snijbestanden, previews en firmware-instellingen.

Gebruik:
    pip install numpy shapely scipy matplotlib pillow
    python3 ontwerp.py                # alles genereren
    python3 ontwerp.py --snel         # zonder animatie (sneller)

Uitvoer (naast deze map):
    ../snijbestanden/plaat_XX.svg     rood = snijden, blauw = graveren/scoren
    ../snijbestanden/testset.svg      eerst snijden! pastest + één tandwielset
    ../preview/*.png, animatie.gif    zo ziet het eruit
    ../firmware/include/vormen.h      silhouet-posities voor de ESP32
    ../onderdelen.md                  rapport: per laag tanden, fouten, montagevolgorde
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geometrie as G  # noqa: E402

# ---------------------------------------------------------------------------
# PARAMETERS — pas deze aan als je materiaal of onderdelen afwijken
# ---------------------------------------------------------------------------
PLAAT = 3.0            # dikte multiplex/MDF (meet je plaat! alles schaalt mee)
KERF = 0.10            # snijbreedte van de laser (meet met de pastest), wordt gecompenseerd
VELLEN = (300, 300)    # formaat van je platen in mm (M1 werkgebied: 385 x 300)
RAND = 4.0             # rand rond het vel
TUSSEN = 2.5           # ruimte tussen onderdelen

MODULE = 1.5           # tandgrootte
C_TANDEN = 36          # zon + planeet = 36 tanden  -> planeetas op 27 mm
P_TANDEN = list(range(10, 24))   # planeetgroottes: 14 lagen
HAL_P = 10             # de onderste laag (met magneet) heeft deze planeet: 26/46
PLANEET_HOEKEN = (90.0, 210.0, 330.0)   # posities van de 3 stalen staven

AS_GAT = 8.2           # M8 draadstang
STAAF_GAT = 4.0        # 4 mm stalen staaf (klemmend in de vaste delen)
PLANEET_GAT = 4.3      # planeet draait vrij om de staaf
LAGER_GAT = 22.0       # 608-kogellager (22 x 8 x 7 mm)
MAGNEET_GAT = 6.2      # neodymium magneet 6 x 2 mm

R_HALS = 56.0          # buitenstraal van de tandkransplaat (zichtbare 'hals' tussen lagen)
R_LICHAAM_GAT = 47.5   # gat in de zichtbare lagen (ruimte voor planeten)
R_MAGNEET = 51.0       # straal van magneet in onderste tandkrans en de hallsensor eronder
LICHAAM_LAGEN = 2      # aantal zichtbare platen per laag (boven de tandkransplaat)
R_MAX = 135.0          # grootste straal van een laag (past op 300 mm plaat)
KERN_MIN = 58.0        # kleinste toegestane uitsteek in een silhouet
AFRONDING = 1.5        # hoeken van de lagen afronden

R_VOET = 95.0          # voet: buitenstraal
R_VOET_BINNEN = 80.0   # voet: binnenstraal van de randringen
VOET_H = 48.0          # hoogte van de buigstrook (onder de montageplaat)
SCHARNIER_STAP = 1.6   # afstand tussen de snijlijnen van het levend scharnier
MOTOR_AFSTAND = 45.0   # (15 + 45 tanden) * 1.5 / 2
ASWIEL_Z, RONDSEL_Z = 45, 15
R_KAP = 38.0

STAPPEN_PER_MOTOR_OMW = 200 * 16       # 1,8° motor, 1/16 microstap
VENSTER_MARGE = 1.0                    # asomwentelingen marge aan de randen
MIN_AFSTAND_VORMEN = 6.0               # minimaal aantal asomwentelingen tussen twee silhouetten

HIER = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HIER)
UIT = PROJECT          # map voor snijbestanden, previews en onderdelen.md
ONTWERP = 'silhouet'   # naam -> firmware/include/vormen_<naam>.h


# ---------------------------------------------------------------------------
# Basisgegevens per laag
# ---------------------------------------------------------------------------
@dataclass
class Laag:
    p: int
    @property
    def d(self):
        return C_TANDEN - self.p
    @property
    def zr(self):
        return C_TANDEN + self.p
    @property
    def ratio(self):
        return self.d / self.zr


LAGEN = [Laag(p) for p in P_TANDEN]
AS_AFSTAND = C_TANDEN * MODULE / 2
HAL_LAAG = next(l for l in LAGEN if l.p == HAL_P)
HAL_PERIODE = HAL_LAAG.zr / HAL_LAAG.d                    # asomw. per laagomwenteling
HAL_FASEN = HAL_LAAG.d // math.gcd(HAL_LAAG.d, HAL_LAAG.zr)
VENSTER = HAL_LAAG.zr // math.gcd(HAL_LAAG.d, HAL_LAAG.zr)  # uniek herkenbaar bereik (asomw.)
NIVEAU = (1 + LICHAAM_LAGEN) * PLAAT                     # hoogte per laag
# Binnen het venster mag elke magneetfase maar één keer voorkomen, ook als de
# kalibratiepuls tot één laagperiode onder 0 ligt:
VENSTER_MIN = 0.5
VENSTER_MAX = VENSTER - HAL_PERIODE - 0.5


def lees_silhouetten():
    with open(os.path.join(HIER, 'silhouetten.json')) as f:
        data = json.load(f)['silhouetten']
    n = len(LAGEN)
    for s in data:
        for kant in ('links', 'rechts'):
            v = s[kant]
            if len(v) != n:
                sys.exit(f"Silhouet '{s['naam']}': {kant} heeft {len(v)} waarden, verwacht {n}.")
            if min(v) < KERN_MIN or max(v) > R_MAX - 3:
                sys.exit(f"Silhouet '{s['naam']}': {kant} moet tussen {KERN_MIN} en {R_MAX - 3} mm liggen.")
    return data


# ---------------------------------------------------------------------------
# Optimalisatie: wanneer verschijnt welk silhouet, en welke laag zit waar
# ---------------------------------------------------------------------------
def kostenmatrix(silh, psis):
    n = len(LAGEN)
    M = np.zeros((n, n))
    for i, laag in enumerate(LAGEN):
        for rij in range(n):
            doelen = [(s['links'][rij], s['rechts'][rij]) for s in silh]
            M[i, rij] = G.laag_fout(laag.ratio, doelen, psis, R_MAX)
    hal = LAGEN.index(HAL_LAAG)
    M[hal, 1:] = 1e6          # magneetlaag moet onderaan
    M[:, 0] += 1e6
    M[hal, 0] -= 1e6
    return M


def beoordeel(silh, psis):
    M = kostenmatrix(silh, psis)
    li, ro = linear_sum_assignment(M)
    fout = M[li, ro].sum()
    gesorteerd = np.sort(psis)
    straf = sum(max(0.0, MIN_AFSTAND_VORMEN - g) * 50 for g in np.diff(gesorteerd))
    volgorde = [None] * len(LAGEN)
    for i, r in zip(li, ro):
        volgorde[r] = LAGEN[i]
    return fout + straf, fout, volgorde


def optimaliseer(silh, pogingen=1500, verfijnen=600, zaad=7):
    rng = np.random.default_rng(zaad)
    lo, hi = VENSTER_MARGE, VENSTER_MAX - VENSTER_MARGE
    k = len(silh)
    beste = None
    print(f"Zoeken naar silhouet-momenten ({pogingen} pogingen)...", flush=True)
    for i in range(pogingen):
        psis = rng.uniform(lo, hi, k)
        s, f, v = beoordeel(silh, psis)
        if beste is None or s < beste[0]:
            beste = (s, f, v, psis)
    print(f"  beste ruwe fout: {beste[1]:.2f} mm — verfijnen...", flush=True)
    stap = 0.5
    for i in range(verfijnen):
        psis = np.clip(beste[3] + rng.normal(0, stap, k), lo, hi)
        s, f, v = beoordeel(silh, psis)
        if s < beste[0]:
            beste = (s, f, v, psis)
        if i % 150 == 149:
            stap *= 0.5
    print(f"  eindfout (som over alle randen): {beste[1]:.2f} mm", flush=True)
    return beste


# ---------------------------------------------------------------------------
# Onderdelen
# ---------------------------------------------------------------------------
@dataclass
class Deel:
    naam: str
    vorm: Polygon
    graveer: list = field(default_factory=list)   # lijnstukken ((x,y),(x,y))
    aantal: int = 1
    gat_vrij: float = 0.0                         # (niet meer gebruikt)
    snij: list = field(default_factory=list)      # open snijlijnen (bijv. scharnierpatroon)


def cirkel(r, n=180):
    return Point(0, 0).buffer(r, n)


def gat(x, y, d):
    return Point(x, y).buffer(d / 2, 48)


def pol(r, hoek_graden):
    a = math.radians(hoek_graden)
    return r * math.cos(a), r * math.sin(a)


def label(tekst, x, y, h=4.0, hoek=0.0):
    return G.tekst_lijnen(tekst, x, y, h, hoek)


def voor_streep(r1, r2):
    """Graveerstreep die naar de VOORKANT (-y) wijst."""
    return [((0, -r1), (0, -r2))]


def voetstroken():
    """Drie stroken die samen rond de voet buigen (levend scharnier)."""
    omtrek = 2 * math.pi * (R_VOET - PLAAT / 2)
    L = omtrek / 3
    h = VOET_H
    e, br = 3.0, 3.0
    uit = []
    for i in range(3):
        vorm = box(0, 0, L, h)
        lijnen = []
        vrij = [(0, 8), (L - 8, L)]                     # massieve uiteinden om te lijmen
        if i == 0:
            vorm = vorm.difference(gat(L / 2, h / 2, 8.2))  # voedingsbus (achterkant)
            vrij.append((L / 2 - 10, L / 2 + 10))
        x, kol = 8 + SCHARNIER_STAP, 0
        while x < L - 8:
            if not any(a - 0.5 <= x <= b + 0.5 for a, b in vrij):
                if kol % 2 == 0:
                    lijnen += [[(x, e), (x, h / 2 - br / 2)], [(x, h / 2 + br / 2), (x, h - e)]]
                else:
                    lijnen += [[(x, h / 4), (x, 3 * h / 4)]]
                kol += 1
            x += SCHARNIER_STAP
        uit.append((vorm, lijnen))
    return uit


def maak_onderdelen(volgorde, vormen):
    delen = []
    staven = [pol(AS_AFSTAND, a) for a in PLANEET_HOEKEN]
    hoeken_rad = tuple(math.radians(a) for a in PLANEET_HOEKEN)

    for k, laag in enumerate(volgorde):
        nr = f"{k + 1:02d}"
        # zon
        zon = G.uitwendig_tandwiel(laag.d, MODULE).difference(gat(0, 0, AS_GAT))
        rv = laag.d * MODULE / 2 - 1.25 * MODULE - 0.6
        delen.append(Deel(f"zon {nr} ({laag.d}T)", zon, [((AS_GAT / 2 + 0.8, 0), (rv, 0))]))
        # planeten
        pl = G.uitwendig_tandwiel(laag.p, MODULE).difference(gat(0, 0, PLANEET_GAT))
        gr = []
        if laag.p >= 15:
            gr = label(nr, 0, -(PLANEET_GAT / 2 + laag.p * MODULE / 2 - 1.25 * MODULE) / 2 - 1, 3.0)
        delen.append(Deel(f"planeet {nr} ({laag.p}T)", pl, gr, aantal=3))
        # tandkransplaat (hals)
        kgat = G.tandkrans_gat(laag.d, laag.p, MODULE, AS_AFSTAND, hoeken_rad)
        krans = cirkel(R_HALS).difference(kgat)
        gr = voor_streep(R_HALS - 6, R_HALS - 1.5) + label(nr, 0, (R_HALS + laag.zr * MODULE / 2 + 2) / 2, 3.5)
        if k == 0:
            krans = krans.difference(gat(*pol(R_MAGNEET, 180), MAGNEET_GAT))
        r_vrij = laag.zr * MODULE / 2 - MODULE - 0.5
        delen.append(Deel(f"tandkrans {nr} ({laag.zr}T)", krans, gr, gat_vrij=r_vrij))
        # zichtbare lagen (2 stuks, de bovenste krijgt het label)
        vorm = vormen[k]
        gr_l = voor_streep(R_LICHAAM_GAT + 2, R_LICHAAM_GAT + 7) + label(nr, 8, -(R_LICHAAM_GAT + 6), 4.0)
        delen.append(Deel(f"laag {nr}", vorm, gr_l, aantal=2, gat_vrij=R_LICHAAM_GAT))

    return delen + maak_vaste_onderdelen(len(volgorde), met_kap=True)


def maak_vaste_onderdelen(n_lagen, met_kap=True):
    """Onderdelen die niet van de vorm afhangen: vulschijven, ringen, voet, aandrijving."""
    delen = []
    staven = [pol(AS_AFSTAND, a) for a in PLANEET_HOEKEN]
    # kleine vaste en losse onderdelen
    vul = cirkel(10, 64).difference(gat(0, 0, AS_GAT))
    delen.append(Deel("vulschijf R10", vul, aantal=LICHAAM_LAGEN * n_lagen))
    delen.append(Deel("vulschijf R6 (onderste)", cirkel(6, 48).difference(gat(0, 0, AS_GAT))))
    ring = cirkel(4.5, 48).difference(gat(0, 0, PLANEET_GAT))
    delen.append(Deel("afstandsring staaf", ring, aantal=LICHAAM_LAGEN * 3 * n_lagen))

    # aswiel en rondsel (elk 2 lagen dik)
    aswiel = G.uitwendig_tandwiel(ASWIEL_Z, MODULE).difference(gat(0, 0, AS_GAT))
    delen.append(Deel("aswiel 45T onder", aswiel, label("A", 0, -16, 4)))
    delen.append(Deel("aswiel 45T boven (magneet)", aswiel.difference(gat(*pol(25, 180), MAGNEET_GAT)),
                      label("A", 0, -16, 4)))
    rondsel = G.uitwendig_tandwiel(RONDSEL_Z, MODULE).difference(G.gat_met_afplatting(5.0, 2.0))
    delen.append(Deel("rondsel 15T", rondsel, aantal=2))

    # montageplaat (3 lagen) — draagt staven, lager, motor en hallsensoren
    motor = (MOTOR_AFSTAND, 0.0)
    # motor hangt aan 4 M/F-afstandsbussen; hun buitendraad gaat door plaat 3 in een M3-moer
    # die opgesloten zit in plaat 2. Zo blijft de bovenkant (waar de lagen draaien) vlak.
    motor_pos = [(motor[0] + dx, dy) for dx in (-15.5, 15.5) for dy in (-15.5, 15.5)]
    moer = Polygon([pol(3.35, a) for a in range(0, 360, 60)])
    moer_gaten = [affinity.translate(moer, x, y) for x, y in motor_pos]
    bus_gaten = [gat(x, y, 3.4) for x, y in motor_pos]
    staaf_gaten = [gat(x, y, STAAF_GAT) for x, y in staven]
    basis = cirkel(R_VOET, 240)
    gemeen = staaf_gaten + [gat(*motor, 8.0)]
    p1 = basis.difference(unary_union(gemeen + [gat(0, 0, 14.0),
                                                  box(-R_MAGNEET - 2.6, -2.2, -R_MAGNEET + 2.6, 2.2)]))   # hall laag (TO-92)
    p23_extra = [gat(0, 0, LAGER_GAT), gat(*pol(R_MAGNEET, 180), 4.0)]
    p2 = basis.difference(unary_union(gemeen + p23_extra + moer_gaten))
    p3 = cirkel(R_VOET - PLAAT, 240).difference(unary_union(gemeen + p23_extra + bus_gaten +
                                                            [box(-42, -2.6, -21, 2.6)]))  # sleuf hall as
    pijl = [((0, -R_VOET + 4), (0, -R_VOET + 16)), ((0, -R_VOET + 4), (-4, -R_VOET + 9)),
            ((0, -R_VOET + 4), (4, -R_VOET + 9))]
    delen.append(Deel("montageplaat 1 (boven)", p1, pijl + label("VOOR", 0, -R_VOET + 24, 5)))
    delen.append(Deel("montageplaat 2", p2, label("P2", 0, -60, 5), gat_vrij=0))
    delen.append(Deel("montageplaat 3 (onder)", p3, label("P3", 0, -60, 5)))

    # voet: 3 buigstroken met levend scharnier rond 3 randringen
    for i, strook in enumerate(voetstroken()):
        delen.append(Deel(f"voetstrook {i + 1}", strook[0], label(str(i + 1), 6, VOET_H / 2, 5, math.pi / 2),
                          snij=strook[1]))
    # onderrand: 2 lagen van 3 boogstukken (verspringend gelijmd), hierin schroeft de bodemplaat
    boog = cirkel(R_VOET - PLAAT, 240).difference(cirkel(R_VOET_BINNEN, 240)).intersection(
        Polygon([(0, 0)] + [pol(200, a) for a in np.linspace(-60, 60, 7)]))
    boog = boog.difference(gat(*pol(86, 30), 2.0)).difference(gat(*pol(86, -30), 2.0))
    delen.append(Deel("randboog", boog, aantal=6))
    # bodemplaat (afneembaar)
    bodem = cirkel(R_VOET, 240).difference(unary_union(
        [gat(*pol(86, a), 3.4) for a in (30, 150, 270)] +
        [box(-30 + i * 8, -50, -26 + i * 8, -20) for i in range(8)]))   # ventilatiesleuven
    delen.append(Deel("bodemplaat", bodem, label("BODEM", 0, 40, 6)))

    # topkap (2 lagen)
    if met_kap:
        kap = cirkel(R_KAP, 120).difference(unary_union([gat(0, 0, LAGER_GAT)] + staaf_gaten))
        delen.append(Deel("topkap", kap, voor_streep(R_KAP - 8, R_KAP - 2), aantal=2))
    return delen


def kerf_compensatie(vorm: Polygon) -> Polygon:
    if KERF <= 0:
        return vorm
    return vorm.buffer(KERF / 2, join_style=2, mitre_limit=2.0)


# ---------------------------------------------------------------------------
# Nesten op platen (rasterméthode: onderdelen schuiven ook in gaten van andere)
# ---------------------------------------------------------------------------
RASTER = 1.0   # mm per pixel


def _rasteriseer(vorm, w, h, ox, oy):
    """Masker (h x w) van vorm, verschoven zodat (ox, oy) op pixel (0,0) valt."""
    from PIL import Image, ImageDraw
    img = Image.new('1', (w, h), 0)
    dr = ImageDraw.Draw(img)
    polys = vorm.geoms if hasattr(vorm, 'geoms') else [vorm]
    for p in polys:
        dr.polygon([((x - ox) / RASTER, (y - oy) / RASTER) for x, y in p.exterior.coords], fill=1)
        for r in p.interiors:
            dr.polygon([((x - ox) / RASTER, (y - oy) / RASTER) for x, y in r.coords], fill=0)
    return np.array(img, dtype=np.float32)


def _gedraaid(d, hoek):
    return affinity.rotate(d.vorm, hoek, origin=(0, 0))


def nest(delen):
    W, H = VELLEN
    gw, gh = int((W - 2 * RAND) / RASTER), int((H - 2 * RAND) / RASTER)
    fw, fh = 1 << (gw * 2 - 1).bit_length(), 1 << (gh * 2 - 1).bit_length()
    vellen = []

    instanties = [d for d in delen for _ in range(d.aantal)]
    instanties.sort(key=lambda d: -d.vorm.area)
    cache = {}

    def kandidaten(d):
        if id(d) in cache:
            return cache[id(d)]
        buiten = Polygon(d.vorm.exterior)
        rmax = max(math.hypot(x, y) for x, y in buiten.exterior.coords)
        rond = buiten.area / (math.pi * rmax ** 2) > 0.95
        if d.vorm.area > 4000 and not rond:
            hoeken = list(range(0, 180, 15))
        else:
            hoeken = [0, 90] if d.vorm.area > 600 else [0]
        uit = []
        for hk in hoeken:
            v = _gedraaid(d, hk)
            vb = v.buffer(TUSSEN / 2 + KERF, 8)
            b = vb.bounds
            mw, mh = int(math.ceil((b[2] - b[0]) / RASTER)) + 1, int(math.ceil((b[3] - b[1]) / RASTER)) + 1
            if mw > gw or mh > gh:
                continue
            m = _rasteriseer(vb, mw, mh, b[0], b[1])
            uit.append((hk, m, b))
        cache[id(d)] = uit
        return uit

    def probeer(vel, d):
        if vel['vrij'] < d.vorm.area:
            return None
        best = None
        occ_f = vel['fft']
        for hk, m, b in kandidaten(d):
            mh, mw = m.shape
            mf = np.fft.rfft2(m[::-1, ::-1], s=(fh, fw))
            conv = np.fft.irfft2(occ_f * mf, s=(fh, fw))
            # overlap op positie (y, x) staat op index (y + mh - 1, x + mw - 1)
            ov = conv[mh - 1:gh, mw - 1:gw]
            ok = np.argwhere(ov < 0.5)
            if len(ok) == 0:
                continue
            # zo dicht mogelijk bij linksboven (rij eerst)
            sc = ok[:, 0] * 1.0 + ok[:, 1] * 0.35
            y, x = ok[np.argmin(sc)]
            s = y + 0.35 * x
            if best is None or s < best[0]:
                best = (s, hk, m, b, x, y)
        return best

    def zet(vel, d, keuze):
        _, hk, m, b, x, y = keuze
        mh, mw = m.shape
        vel['occ'][y:y + mh, x:x + mw] = np.maximum(vel['occ'][y:y + mh, x:x + mw], m)
        vel['fft'] = np.fft.rfft2(vel['occ'], s=(fh, fw))
        vel['vrij'] -= d.vorm.area
        dx = RAND + x * RASTER - b[0]
        dy = RAND + y * RASTER - b[1]
        tf = lambda g: affinity.translate(affinity.rotate(g, hk, origin=(0, 0)), dx, dy)
        vorm = tf(d.vorm)
        gr = [list(tf(LineString(l)).coords) for l in d.graveer]
        sn = [list(tf(LineString(l)).coords) for l in d.snij]
        vel['stukken'].append((d.naam, vorm, gr, sn))

    for d in instanties:
        geplaatst = False
        for vel in vellen:
            k = probeer(vel, d)
            if k:
                zet(vel, d, k)
                geplaatst = True
                break
        if not geplaatst:
            occ = np.zeros((gh, gw), dtype=np.float32)
            vel = {'occ': occ, 'fft': np.fft.rfft2(occ, s=(fh, fw)), 'vrij': (W - 2 * RAND) * (H - 2 * RAND),
                   'stukken': []}
            vellen.append(vel)
            k = probeer(vel, d)
            if k is None:
                sys.exit(f"Onderdeel '{d.naam}' past niet op een vel van {W} x {H} mm.")
            zet(vel, d, k)
    return vellen


def _pad(ring):
    pts = list(ring.coords)
    return "M " + " L ".join(f"{x:.3f},{y:.3f}" for x, y in pts) + " Z"


def schrijf_svg(pad, stukken, W, H):
    regels = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
              '<!-- rood = snijden, blauw = graveren/scoren. Maten in mm. -->']
    for stuk in stukken:
        naam, vorm, lijnen = stuk[:3]
        snij = stuk[3] if len(stuk) > 3 else []
        vorm = kerf_compensatie(vorm)
        polys = vorm.geoms if hasattr(vorm, 'geoms') else [vorm]
        regels.append(f'<g><title>{naam}</title>')
        for p in polys:
            d = _pad(p.exterior) + " " + " ".join(_pad(i) for i in p.interiors)
            regels.append(f'<path d="{d}" fill="none" stroke="#FF0000" stroke-width="0.1"/>')
        for l in snij:
            pts = " ".join(f"{x:.3f},{y:.3f}" for x, y in l)
            regels.append(f'<polyline points="{pts}" fill="none" stroke="#FF0000" stroke-width="0.1"/>')
        for l in lijnen:
            (x1, y1), (x2, y2) = l
            regels.append(f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" '
                          f'stroke="#0000FF" stroke-width="0.2"/>')
        regels.append('</g>')
    regels.append('</svg>')
    with open(pad, 'w') as f:
        f.write("\n".join(regels))


def testset(volgorde):
    """Pastest + een complete tandwielset van de onderste laag."""
    stukken = []
    x = RAND
    # paststrook met gaten
    strook = box(0, 0, 150, 34)
    gaten = []
    graveer = []
    proeven = [("lager", [21.8, 22.0, 22.2]), ("M8", [8.0, 8.2, 8.4]), ("staaf", [3.9, 4.0, 4.3]),
               ("magneet", [6.0, 6.2, 6.4])]
    cx = 8.0
    for naam, maten in proeven:
        for m in maten:
            gaten.append(gat(cx + m / 2, 17, m))
            graveer += label(f"{m:.1f}".replace('.', ''), cx + m / 2, 29, 3)
            cx += m + 4
        cx += 2
    stukken.append(("pastest", affinity.translate(strook.difference(unary_union(gaten)), RAND, RAND),
                    [[(a[0] + RAND, a[1] + RAND), (b[0] + RAND, b[1] + RAND)] for a, b in graveer]))
    # kerfblok: meet de breedte na het snijden; 50.0 mm = kerf goed ingesteld
    stukken.append(("kerfblok 50x20 mm", affinity.translate(box(0, 0, 50, 20), RAND + 160, RAND),
                    [[(a[0] + RAND + 160, a[1] + RAND), (b[0] + RAND + 160, b[1] + RAND)]
                     for a, b in label("50", 25, 10, 6)]))
    # testbord met as- en staafgaten + set van laag 1
    laag = volgorde[0]
    bord = cirkel(R_HALS + 6).difference(unary_union([gat(0, 0, AS_GAT)] +
                                                    [gat(*pol(AS_AFSTAND, a), STAAF_GAT) for a in PLANEET_HOEKEN]))
    hoeken_rad = tuple(math.radians(a) for a in PLANEET_HOEKEN)
    krans = cirkel(R_HALS).difference(G.tandkrans_gat(laag.d, laag.p, MODULE, AS_AFSTAND, hoeken_rad))
    zon = G.uitwendig_tandwiel(laag.d, MODULE).difference(gat(0, 0, AS_GAT))
    pl = G.uitwendig_tandwiel(laag.p, MODULE).difference(gat(0, 0, PLANEET_GAT))
    y0 = RAND + 34 + TUSSEN + R_HALS + 6
    stukken.append(("testbord", affinity.translate(bord, RAND + R_HALS + 6, y0), []))
    stukken.append(("tandkrans test", affinity.translate(krans, RAND + 2 * (R_HALS + 6) + TUSSEN + R_HALS, y0), []))
    x0 = RAND + 2 * (R_HALS + 6) + 2 * R_HALS + 2 * TUSSEN
    stukken.append(("zon test", affinity.translate(zon, x0 + 25, y0 - 30), []))
    for i in range(3):
        stukken.append((f"planeet test {i}", affinity.translate(pl, x0 + 15 + i * 22, y0 + 15), []))
    W, H = VELLEN
    schrijf_svg(os.path.join(UIT, 'snijbestanden', 'testset.svg'),
                [s for s in stukken if not s[1].is_empty], W, H)


# ---------------------------------------------------------------------------
# Previews
# ---------------------------------------------------------------------------
def hoeken_op(volgorde, psi):
    return [-l.ratio * psi * 2 * math.pi for l in volgorde]


def teken_object(ax, vormen_np, volgorde, psi, kleur='#c9a27a', titel=None):
    """Schuin vooraanzicht (oblique). Kijker op -y, iets van boven."""
    import matplotlib.patches as mp
    sy = 0.32
    ths = hoeken_op(volgorde, psi)
    # voet
    ax.add_patch(mp.Rectangle((-R_VOET, -57), 2 * R_VOET, 57, color='#7d6450'))
    ax.add_patch(mp.Ellipse((0, 0), 2 * R_VOET, 2 * R_VOET * sy, color='#9a7d63'))
    for k, (poly, th) in enumerate(zip(vormen_np, ths)):
        c, s = math.cos(th), math.sin(th)
        wx = poly[:, 0] * c - poly[:, 1] * s
        wy = poly[:, 0] * s + poly[:, 1] * c
        z0 = k * NIVEAU
        hals = np.linspace(0, 2 * np.pi, 60)
        for z in (z0, z0 + PLAAT * 0.5):
            ax.fill(R_HALS * np.cos(hals), z + R_HALS * np.sin(hals) * sy, color='#5a4636', lw=0)
        zb = z0 + PLAAT
        for j, z in enumerate(np.linspace(zb, zb + 2 * PLAAT, 4)):
            ax.fill(wx, z + wy * sy, color='#6e5340' if j < 3 else kleur, lw=0)
        ax.plot(np.r_[wx, wx[0]], zb + 2 * PLAAT + np.r_[wy, wy[0]] * sy, color='#4a3828', lw=0.4)
    top = len(vormen_np) * NIVEAU
    ax.fill(R_KAP * np.cos(hals), top + R_KAP * np.sin(hals) * sy, color='#8b6f55')
    ax.set_xlim(-150, 150)
    ax.set_ylim(-65, top + 60)
    ax.set_aspect('equal')
    ax.axis('off')
    if titel:
        ax.set_title(titel, fontsize=11)


def teken_silhouet(ax, vormen_np, volgorde, psi, doel=None):
    import matplotlib.patches as mp
    ths = hoeken_op(volgorde, psi)
    for k, (poly, th) in enumerate(zip(vormen_np, ths)):
        l, r = G.uitsteek(poly, th)
        z0 = k * NIVEAU
        ax.add_patch(mp.Rectangle((-R_HALS, z0), 2 * R_HALS, PLAAT, color='#222'))
        ax.add_patch(mp.Rectangle((-l, z0 + PLAAT), l + r, 2 * PLAAT, color='#111'))
    if doel:
        zs = [k * NIVEAU + 2 * PLAAT for k in range(len(vormen_np))]
        ax.plot([-v for v in doel['links']], zs, 'o', color='#e4572e', ms=3)
        ax.plot(doel['rechts'], zs, 'o', color='#e4572e', ms=3)
    ax.add_patch(mp.Rectangle((-R_VOET, -57), 2 * R_VOET, 57, color='#333'))
    ax.set_xlim(-150, 150)
    ax.set_ylim(-65, len(vormen_np) * NIVEAU + 60)
    ax.set_aspect('equal')
    ax.axis('off')


def previews(silh, volgorde, psis, vormen_np, vormen, animatie=True):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    uit = os.path.join(UIT, 'preview')
    os.makedirs(uit, exist_ok=True)

    n = len(silh)
    fig, axs = plt.subplots(2, n, figsize=(4.2 * n, 8.5))
    axs = np.atleast_2d(axs).reshape(2, n)
    for i, (s, psi) in enumerate(zip(silh, psis)):
        teken_object(axs[0, i], vormen_np, volgorde, psi, titel=f"'{s['naam']}'  (as: {psi:.2f} omw.)")
        teken_silhouet(axs[1, i], vormen_np, volgorde, psi, s)
    axs[1, 0].text(-150, -80, "onder: silhouet van voren (zwart) en doel (oranje punten)", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(uit, 'silhouetten.png'), dpi=110)
    plt.close(fig)

    # chaos tussen twee vormen
    fig, axs = plt.subplots(1, 4, figsize=(16, 4.6))
    tussen = np.linspace(psis[0], psis[1], 6)[1:5]
    for ax, psi in zip(axs, tussen):
        teken_object(ax, vormen_np, volgorde, psi, titel=f"onderweg (as: {psi:.1f} omw.)")
    fig.tight_layout()
    fig.savefig(os.path.join(uit, 'onderweg.png'), dpi=100)
    plt.close(fig)

    # alle lagen van boven
    fig, axs = plt.subplots(2, 7, figsize=(17, 5.6))
    for k, ax in enumerate(axs.flat):
        v = vormen[k]
        ax.fill(*v.exterior.xy, color='#c9a27a')
        for i in v.interiors:
            ax.fill(*i.xy, color='white')
        ax.plot([0, 0], [-R_LICHAAM_GAT - 2, -R_LICHAAM_GAT - 9], color='b', lw=1)
        ax.set_title(f"laag {k + 1}: {volgorde[k].d}/{volgorde[k].zr}", fontsize=9)
        ax.set_xlim(-140, 140); ax.set_ylim(-140, 140); ax.set_aspect('equal'); ax.axis('off')
    fig.suptitle("Bovenaanzicht van alle lagen (blauw streepje = voorkant bij montage)")
    fig.tight_layout()
    fig.savefig(os.path.join(uit, 'lagen.png'), dpi=100)
    plt.close(fig)

    mechaniek_preview(volgorde)

    if animatie:
        from PIL import Image
        frames = []
        route = [psis[0]]
        for p in list(psis[1:]) + [psis[0]]:
            route.append(p)
        pad = []
        for a, b in zip(route[:-1], route[1:]):
            stappen = 36
            pad += [a] * 8 + list(a + (b - a) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, stappen))))
        for psi in pad:
            fig, axs = plt.subplots(1, 2, figsize=(7.2, 4.2), dpi=70)
            teken_object(axs[0], vormen_np, volgorde, psi)
            teken_silhouet(axs[1], vormen_np, volgorde, psi)
            fig.tight_layout()
            fig.canvas.draw()
            frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3]).convert('P', palette=Image.ADAPTIVE))
            plt.close(fig)
        frames[0].save(os.path.join(uit, 'animatie.gif'), save_all=True, append_images=frames[1:],
                       duration=80, loop=0, optimize=True)


def mechaniek_preview(volgorde):
    import matplotlib.pyplot as plt
    laag = volgorde[0]
    hoeken_rad = tuple(math.radians(a) for a in PLANEET_HOEKEN)
    zon = G.uitwendig_tandwiel(laag.d, MODULE)
    pl = G.uitwendig_tandwiel(laag.p, MODULE)
    krans = cirkel(R_HALS).difference(G.tandkrans_gat(laag.d, laag.p, MODULE, AS_AFSTAND, hoeken_rad))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(14, 7))
    a1.fill(*krans.exterior.xy, color='#c9a27a')
    for i in krans.interiors:
        a1.fill(*i.xy, color='white')
    a1.fill(*zon.exterior.xy, color='#4c78a8')
    for b in hoeken_rad:
        cx, cy = AS_AFSTAND * math.cos(b), AS_AFSTAND * math.sin(b)
        f = G.planeet_fase(zon, pl, cx, cy, laag.p)
        P = affinity.translate(affinity.rotate(pl, f, origin=(0, 0), use_radians=True), cx, cy)
        a1.fill(*P.exterior.xy, color='#59a14f')
        a1.add_patch(plt.Circle((cx, cy), 2, color='k'))
    a1.add_patch(plt.Circle((0, 0), 4, color='k'))
    a1.set_aspect('equal'); a1.axis('off')
    a1.set_title(f"Eén niveau van boven (laag 1): zon {laag.d}T (blauw, op de as),\n"
                 f"3 planeten {laag.p}T (groen, op vaste staven), tandkrans {laag.zr}T (hout, draait mee met de laag)")
    # doorsnede
    import matplotlib.patches as mp
    a2.set_title("Doorsnede (schematisch, maten in mm)")
    hoogte = len(volgorde) * NIVEAU
    a2.add_patch(mp.Rectangle((-R_VOET, -57), 15, 57, color='#9a7d63'))
    a2.add_patch(mp.Rectangle((R_VOET - 15, -57), 15, 57, color='#9a7d63'))
    a2.add_patch(mp.Rectangle((-R_VOET, -57), 2 * R_VOET, 3, color='#9a7d63'))
    a2.add_patch(mp.Rectangle((-R_VOET, -9), 2 * R_VOET, 9, color='#b89a7c'))
    a2.text(-R_VOET + 2, -6, "montageplaat (3 lagen)", fontsize=7)
    a2.add_patch(mp.Rectangle((-11, -10), 22, 7, color='#666'))
    a2.text(-34, -15, "608-lager", fontsize=7)
    a2.add_patch(mp.Rectangle((-ASWIEL_Z * 0.75, -17.6), ASWIEL_Z * 1.5, 6, color='#4c78a8'))
    a2.text(-30, -24, "aswiel 45T", fontsize=7, color='w')
    a2.add_patch(mp.Rectangle((MOTOR_AFSTAND - 11.25, -17.6), 22.5, 6, color='#e15759'))
    a2.add_patch(mp.Rectangle((MOTOR_AFSTAND - 21, -44), 42, 23, color='#555'))
    a2.text(MOTOR_AFSTAND - 19, -34, "NEMA17\npancake", fontsize=7, color='w')
    a2.add_patch(mp.Rectangle((-75, -54), 45, 10, color='#2a6f4e'))
    a2.text(-74, -51, "ESP32 + driver", fontsize=7, color='w')
    a2.add_patch(mp.Rectangle((-4, -25), 8, hoogte + 45, color='#888'))
    for x in (-AS_AFSTAND, AS_AFSTAND):
        a2.add_patch(mp.Rectangle((x - 2, -9), 4, hoogte + 15, color='#aaa'))
    for k, l in enumerate(volgorde):
        z = k * NIVEAU
        a2.add_patch(mp.Rectangle((R_LICHAAM_GAT, z + PLAAT), 70, 2 * PLAAT, color='#c9a27a'))
        a2.add_patch(mp.Rectangle((-R_LICHAAM_GAT - 70, z + PLAAT), 70, 2 * PLAAT, color='#c9a27a'))
        rk = l.zr * MODULE / 2
        a2.add_patch(mp.Rectangle((rk, z), R_HALS - rk, PLAAT, color='#8b6f55'))
        a2.add_patch(mp.Rectangle((-R_HALS, z), R_HALS - rk, PLAAT, color='#8b6f55'))
        rz = l.d * MODULE / 2
        a2.add_patch(mp.Rectangle((-rz, z), 2 * rz, PLAAT, color='#4c78a8'))
        for sx in (-1, 1):
            a2.add_patch(mp.Rectangle((sx * AS_AFSTAND - l.p * MODULE / 2, z), l.p * MODULE, PLAAT,
                                      color='#59a14f', alpha=0.9))
    a2.add_patch(mp.Rectangle((-R_KAP, hoogte), 2 * R_KAP, 2 * PLAAT, color='#8b6f55'))
    a2.text(R_KAP + 3, hoogte, "topkap + 608-lager", fontsize=7)
    a2.text(R_LICHAAM_GAT + 5, hoogte - 5, "zichtbare lagen (2x3 mm)", fontsize=7)
    a2.text(R_LICHAAM_GAT + 5, -4 + NIVEAU, "", fontsize=7)
    a2.set_xlim(-140, 140); a2.set_ylim(-65, hoogte + 20); a2.set_aspect('equal')
    a2.set_xlabel("blauw = zon (draait met as) · groen = planeten (vaste staaf) · donker hout = tandkrans")
    fig.tight_layout()
    fig.savefig(os.path.join(UIT, 'preview', 'mechaniek.png'), dpi=110)
    plt.close(fig)


def platen_preview(vellen):
    import matplotlib.pyplot as plt
    n = len(vellen)
    kol = 6
    rijen = math.ceil(n / kol)
    fig, axs = plt.subplots(rijen, kol, figsize=(3 * kol, 3 * rijen))
    for i, ax in enumerate(np.atleast_1d(axs).flat):
        ax.axis('off')
        if i >= n:
            continue
        ax.add_patch(plt.Rectangle((0, 0), *VELLEN, fill=False))
        for naam, vorm, lijnen, snij in vellen[i]['stukken']:
            for l in snij:
                ax.plot(*zip(*l), color='r', lw=0.2)
            polys = vorm.geoms if hasattr(vorm, 'geoms') else [vorm]
            for p in polys:
                ax.plot(*p.exterior.xy, color='r', lw=0.3)
                for r in p.interiors:
                    ax.plot(*r.xy, color='r', lw=0.3)
            for l in lijnen:
                ax.plot(*zip(*l), color='b', lw=0.3)
        ax.set_xlim(0, VELLEN[0]); ax.set_ylim(VELLEN[1], 0); ax.set_aspect('equal')
        ax.set_title(f"plaat {i + 1:02d}", fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(UIT, 'preview', 'platen.png'), dpi=80)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Firmware-header en rapport
# ---------------------------------------------------------------------------
def schrijf_firmware(silh, psis):
    pad = os.path.join(PROJECT, 'firmware', 'include', f'vormen_{ONTWERP}.h')
    namen = ", ".join(f'"{s["naam"]}"' for s in silh)
    waarden = ", ".join(f"{p:.5f}" for p in psis)
    tekst = f"""// GEGENEREERD door generator/ontwerp.py — niet met de hand aanpassen.
#pragma once

// Mechaniek
constexpr int    MOTOR_STAPPEN_PER_OMW = {STAPPEN_PER_MOTOR_OMW};   // incl. microstappen
constexpr double ASWIEL_VERHOUDING     = {ASWIEL_Z / RONDSEL_Z:.6f};    // {ASWIEL_Z}T / {RONDSEL_Z}T
constexpr double STAPPEN_PER_AS_OMW    = MOTOR_STAPPEN_PER_OMW * ASWIEL_VERHOUDING;

// Absolute positie via twee hallsensoren
// Onderste laag: {HAL_LAAG.d}/{HAL_LAAG.zr} -> één magneetpuls per {HAL_PERIODE:.6f} asomwentelingen.
constexpr double HAL_LAAG_PERIODE = {HAL_LAAG.zr}.0 / {HAL_LAAG.d}.0;   // asomwentelingen
constexpr int    HAL_FASEN        = {HAL_FASEN};       // verschillende fasen binnen het venster
constexpr double VENSTER_OMW      = {VENSTER}.0;      // uniek herkenbaar bereik (asomwentelingen)
constexpr double VENSTER_MIN      = {VENSTER_MIN:.2f};
constexpr double VENSTER_MAX      = {VENSTER_MAX:.2f};

// Silhouetten: asstand (in asomwentelingen vanaf de montagestand)
constexpr int AANTAL_VORMEN = {len(silh)};
static const char* const VORM_NAMEN[AANTAL_VORMEN] = {{ {namen} }};
static const double VORM_PSI[AANTAL_VORMEN] = {{ {waarden} }};
"""
    with open(pad, 'w') as f:
        f.write(tekst)


def schrijf_rapport(silh, volgorde, psis, fouten, delen, vellen):
    r = []
    r.append("# Onderdelen en montagegegevens (gegenereerd)\n")
    r.append("Dit bestand wordt gemaakt door `generator/ontwerp.py`. Pas `silhouetten.json` of de "
             "parameters bovenin het script aan en draai het opnieuw.\n")
    r.append("## Silhouet-momenten\n")
    r.append("| silhouet | asstand (omwentelingen) | grootste afwijking |")
    r.append("|---|---|---|")
    for s, p, f in zip(silh, psis, fouten):
        r.append(f"| {s['naam']} | {p:.2f} | {f:.1f} mm |")
    r.append(f"\nWerkvenster: {VENSTER_MIN} – {VENSTER_MAX:.1f} asomwentelingen. Montage gebeurt in stand 0 "
             f"(alle voorkantstreepjes naar voren).\n")
    r.append("## Lagen van onder naar boven\n")
    r.append("| laag | zon | planeten (3x) | tandkrans | laag draait per asomw. | hoogte onderkant |")
    r.append("|---|---|---|---|---|---|")
    for k, l in enumerate(volgorde):
        r.append(f"| {k + 1:02d} | {l.d}T | {l.p}T | {l.zr}T | {l.ratio:.4f} ({'+magneet' if k == 0 else ''}) "
                 f"| {k * NIVEAU:.0f} mm |".replace(" ()", ""))
    r.append("\nDe zonnekolom wordt van onder naar boven opgebouwd als: vulschijf R6, dan per laag: "
             "zon, vulschijf R10, vulschijf R10. Alle graveerstreepjes op de zonnen op één lijn.\n")
    r.append("## Lijst van gesneden onderdelen\n")
    r.append("| onderdeel | aantal |")
    r.append("|---|---|")
    for d in delen:
        r.append(f"| {d.naam} | {d.aantal} |")
    r.append(f"\nTotaal {sum(d.aantal for d in delen)} onderdelen op **{len(vellen)} platen** van "
             f"{VELLEN[0]} x {VELLEN[1]} mm ({PLAAT:g} mm dik). Kerfcompensatie: {KERF} mm.\n")
    with open(os.path.join(UIT, 'onderdelen.md'), 'w') as f:
        f.write("\n".join(r))


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--snel', action='store_true', help='geen animatie')
    ap.add_argument('--pogingen', type=int, default=1500)
    args = ap.parse_args()

    silh = lees_silhouetten()
    print(f"{len(LAGEN)} lagen, magneetlaag {HAL_LAAG.d}/{HAL_LAAG.zr}, venster {VENSTER} asomwentelingen")
    _, fout, volgorde, psis = optimaliseer(silh, pogingen=args.pogingen)
    volgorde_idx = np.argsort(psis)
    silh = [silh[i] for i in volgorde_idx]
    psis = psis[volgorde_idx]

    vormen_np, vormen = [], []
    for k, l in enumerate(volgorde):
        doelen = [(s['links'][k], s['rechts'][k]) for s in silh]
        poly = G.laag_veelhoek(G.beperkingen_voor(l.ratio, doelen, psis), R_MAX)
        vorm = G.afgeronde_vorm(poly, R_LICHAAM_GAT, AFRONDING)
        vormen.append(vorm)
        vormen_np.append(np.array(vorm.exterior.coords))
    fouten = []
    for s, psi in zip(silh, psis):
        f = 0.0
        for k, (v, th) in enumerate(zip(vormen_np, hoeken_op(volgorde, psi))):
            l, r = G.uitsteek(v, th)
            f = max(f, abs(l - s['links'][k]), abs(r - s['rechts'][k]))
        fouten.append(f)
        print(f"  {s['naam']:>10}: asstand {psi:6.2f} omw., grootste afwijking {f:.1f} mm")

    print("Onderdelen maken (tandwielen genereren duurt even)...", flush=True)
    delen = maak_onderdelen(volgorde, vormen)
    os.makedirs(os.path.join(UIT, 'snijbestanden'), exist_ok=True)
    for oud in os.listdir(os.path.join(UIT, 'snijbestanden')):
        if oud.startswith('plaat_'):
            os.remove(os.path.join(UIT, 'snijbestanden', oud))
    vellen = nest(delen)
    for i, vel in enumerate(vellen):
        schrijf_svg(os.path.join(UIT, 'snijbestanden', f'plaat_{i + 1:02d}.svg'), vel['stukken'], *VELLEN)
    testset(volgorde)
    print(f"  {len(vellen)} platen geschreven")

    schrijf_firmware(silh, psis)
    schrijf_rapport(silh, volgorde, psis, fouten, delen, vellen)
    print("Previews tekenen...", flush=True)
    previews(silh, volgorde, psis, vormen_np, vormen, animatie=not args.snel)
    platen_preview(vellen)
    print("Klaar.")


if __name__ == '__main__':
    main()
