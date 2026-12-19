#!/usr/bin/env python3
"""Kafka-hoofd: hetzelfde mechanisme als de Silhouet-wisselaar, maar nu vormen
de 14 draaiende blokken op één moment een compleet 3D-hoofd, van alle kanten
herkenbaar. De rest van de tijd is het een draaiende chaos van plakken.

Gebruik:
    python3 hoofd_ontwerp.py                 # ingebouwd Kafka-achtig hoofd
    python3 hoofd_ontwerp.py --stl buste.stl # eigen 3D-model (mm, z omhoog, gezicht naar -y)
    python3 hoofd_ontwerp.py --snel          # zonder animatie

Uitvoer: ../kafka-hoofd/ (snijbestanden, preview, onderdelen.md)
         ../firmware/include/vormen_kafka.h
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geometrie as G  # noqa: E402
import hoofd as H  # noqa: E402
import ontwerp as O  # noqa: E402

# ---------------------------------------------------------------------------
# PARAMETERS
# ---------------------------------------------------------------------------
O.LICHAAM_LAGEN = 4                    # 4 zichtbare platen per blok -> 15 mm per blok
O.NIVEAU = (1 + O.LICHAAM_LAGEN) * O.PLAAT
O.UIT = os.path.join(O.PROJECT, 'kafka-hoofd')
O.ONTWERP = 'kafka'
O.R_MAGNEET = 43.0                     # magneet dichter bij de as: de boord is smaller
HOOGTE_DOEL = 235.0                    # hoogte van het hoofd (onderkant boord tot kruin), mm
GROEF = 2.0                            # tandkransplaat iets kleiner -> fijne schaduwlijn tussen de blokken
MIN_WAND = 4.0                         # minimale houtdikte rond gaten
R_KAP_MIN = 34.0                       # vaste kruin moet de staven (27 mm + gat) omvatten
PLANEET_SPELING = 1.5                  # ruimte tussen planeet en zichtbare plaat
N = len(O.LAGEN)


def planeet_buiten(p):
    return O.AS_AFSTAND + p * O.MODULE / 2 + O.MODULE


_krans_cache = {}


def krans_gat(laag):
    if laag.p not in _krans_cache:
        hoeken = tuple(math.radians(a) for a in O.PLANEET_HOEKEN)
        _krans_cache[laag.p] = G.tandkrans_gat(laag.d, laag.p, O.MODULE, O.AS_AFSTAND, hoeken)
    return _krans_cache[laag.p]


def krans_wortel(laag):
    return max(math.hypot(x, y) for x, y in krans_gat(laag).exterior.coords)


# ---------------------------------------------------------------------------
# Plakken van het model
# ---------------------------------------------------------------------------
class Model:
    def __init__(self, stl=None):
        if stl:
            self.tri = H.lees_stl(stl)
            zmin, zmax = self.tri[:, :, 2].min(), self.tri[:, :, 2].max()
            self.tri = self.tri.copy()
            self.tri[:, :, 2] -= zmin
            self.hoogte = zmax - zmin
            self.bron = os.path.basename(stl)
        else:
            self.tri = None
            self.hoogte = H.HOOFD_HOOGTE
            self.bron = 'ingebouwd Kafka-achtig hoofd'
        self.s = HOOGTE_DOEL / self.hoogte

    def plak(self, z_geschaald):
        z = z_geschaald / self.s
        if z <= 0 or z >= self.hoogte:
            return Polygon()
        if self.tri is not None:
            v = H.stl_plak(self.tri, z)
        else:
            v = H.sdf_plak(H.kafka_sdf, z, bereik=150, stap=0.6)
        if v.is_empty:
            return v
        v = affinity.scale(v, self.s, self.s, origin=(0, 0)).buffer(0)
        # losse eilandjes (te klein om te snijden) weglaten
        if hasattr(v, 'geoms'):
            v = unary_union([g for g in v.geoms if g.area > 15])
        return v.simplify(0.05)


def binnenstraal(vorm):
    """Afstand van de as tot de rand (0 als de as buiten de vorm valt)."""
    if vorm.is_empty or not vorm.contains(Point(0, 0)):
        return 0.0
    return vorm.exterior.distance(Point(0, 0)) if not vorm.interiors else \
        min(vorm.exterior.distance(Point(0, 0)), *[Polygon(i).exterior.distance(Point(0, 0)) for i in vorm.interiors])


def hoofdvorm(v):
    """Het grootste aaneengesloten stuk (oren zijn verbonden met het hoofd)."""
    if hasattr(v, 'geoms'):
        return max(v.geoms, key=lambda g: g.area)
    return v


# ---------------------------------------------------------------------------
def bereken(model):
    nv = O.NIVEAU
    print(f"Model: {model.bron}, schaal {model.s:.2f} (hoogte {HOOGTE_DOEL:.0f} mm)")
    print("Doorsnijden...", flush=True)
    blokken = []   # per blok: [tandkransplaat, lichaam 1..4] (wereldvormen)
    for k in range(N):
        z0 = k * nv
        plakken = [model.plak(z0 + O.PLAAT / 2)]
        for j in range(O.LICHAAM_LAGEN):
            plakken.append(model.plak(z0 + (1 + j) * O.PLAAT + O.PLAAT / 2))
        blokken.append([hoofdvorm(p) if not p.is_empty else p for p in plakken])
    kruin = []
    z = N * nv + O.PLAAT / 2
    while True:
        p = model.plak(z)
        if p.is_empty or p.area < 30:
            break
        kruin.append(hoofdvorm(p))
        z += O.PLAAT

    # welke tandwielset (snelheid) bij welk blok: smalle stukken krijgen kleine planeten
    kosten = np.zeros((N, N))
    for i, laag in enumerate(O.LAGEN):
        nodig_l = planeet_buiten(laag.p) + PLANEET_SPELING + MIN_WAND
        nodig_k = krans_wortel(laag) + MIN_WAND
        for k in range(N):
            inr_l = min(binnenstraal(p) for p in blokken[k][1:])
            inr_k = binnenstraal(blokken[k][0].buffer(-GROEF)) if not blokken[k][0].is_empty else 0
            kosten[i, k] = max(0, nodig_l - inr_l) + max(0, nodig_k - inr_k)
    hal = O.LAGEN.index(O.HAL_LAAG)
    kosten[hal, 1:] += 1e6
    kosten[:, 0] += 1e6
    kosten[hal, 0] -= 1e6
    li, ko = linear_sum_assignment(kosten)
    volgorde = [None] * N
    for i, k in zip(li, ko):
        volgorde[k] = O.LAGEN[i]

    psi = round((O.VENSTER_MIN + O.VENSTER_MAX) / 2, 3)   # het hoofd midden in het venster
    return blokken, kruin, volgorde, psi


def gat_straal(volgorde, k):
    r = planeet_buiten(volgorde[k].p)
    if k + 1 < N:
        r = max(r, planeet_buiten(volgorde[k + 1].p))
    return r + PLANEET_SPELING


def lokale_vormen(blokken, volgorde, psi):
    """Draai de wereldvormen terug naar de montagestand van elk blok en voeg kern/gaten toe."""
    uit = []
    afwijkingen = []
    for k, laag in enumerate(volgorde):
        th = -laag.ratio * psi * 2 * math.pi          # stand van dit blok als het hoofd verschijnt
        terug = lambda g: affinity.rotate(g, -th, origin=(0, 0), use_radians=True)
        r_gat = gat_straal(volgorde, k)
        # tandkransplaat
        wereld = blokken[k][0]
        kern_k = krans_wortel(laag) + MIN_WAND
        basis = wereld.buffer(-GROEF) if not wereld.is_empty else Polygon()
        vorm_k = unary_union([terug(basis), Point(0, 0).buffer(kern_k, 96)])
        if k == 0:
            vorm_k = unary_union([vorm_k, Point(-O.R_MAGNEET, 0).buffer(O.MAGNEET_GAT / 2 + 2, 32)])
        vorm_k = vorm_k.difference(krans_gat(laag))
        if k == 0:
            vorm_k = vorm_k.difference(O.gat(*O.pol(O.R_MAGNEET, 180), O.MAGNEET_GAT))
        lich = []
        for j, w in enumerate(blokken[k][1:]):
            kern = r_gat + MIN_WAND
            afw = max(0.0, kern - binnenstraal(w))
            afwijkingen.append(afw)
            v = unary_union([terug(w), Point(0, 0).buffer(kern, 128)])
            v = G._grootste(v) if hasattr(v, 'geoms') else v
            lich.append(v.difference(Point(0, 0).buffer(r_gat, 128)))
        uit.append((G._grootste(vorm_k) if hasattr(vorm_k, 'geoms') else vorm_k, lich, th))
    return uit, afwijkingen


def kruin_vormen(kruin):
    staven = [O.gat(*O.pol(O.AS_AFSTAND, a), O.STAAF_GAT) for a in O.PLANEET_HOEKEN]
    uit = []
    for c, w in enumerate(kruin):
        if c <= 1:
            v = unary_union([w, Point(0, 0).buffer(R_KAP_MIN, 96)])
            v = v.difference(unary_union([O.gat(0, 0, O.LAGER_GAT)] + staven))
        elif c == 2:
            v = unary_union([w, Point(0, 0).buffer(15, 64)]).difference(O.gat(0, 0, O.LAGER_GAT))
        elif c <= 4:
            v = unary_union([w, Point(0, 0).buffer(11, 64)]).difference(O.gat(0, 0, 16.0))
        else:
            v = w
        uit.append(G._grootste(v) if hasattr(v, 'geoms') else v)
    return uit


def plaats_label(vorm, tekst, r, h=3.5):
    for a in range(-90, 270, 15):
        x, y = O.pol(r, a)
        lijnen = O.label(tekst, x, y, h, math.radians(a + 90))
        box_ = unary_union([Point(*p).buffer(0.8) for l in lijnen for p in l])
        if vorm.buffer(-0.8).contains(box_):
            return lijnen
    return []


def maak_onderdelen(volgorde, lokaal, kruin_l):
    delen = []
    for k, laag in enumerate(volgorde):
        nr = f"{k + 1:02d}"
        zon = G.uitwendig_tandwiel(laag.d, O.MODULE).difference(O.gat(0, 0, O.AS_GAT))
        rv = laag.d * O.MODULE / 2 - 1.25 * O.MODULE - 0.6
        delen.append(O.Deel(f"zon {nr} ({laag.d}T)", zon, [((O.AS_GAT / 2 + 0.8, 0), (rv, 0))]))
        pl = G.uitwendig_tandwiel(laag.p, O.MODULE).difference(O.gat(0, 0, O.PLANEET_GAT))
        gr = []
        if laag.p >= 15:
            gr = O.label(nr, 0, -(O.PLANEET_GAT / 2 + laag.p * O.MODULE / 2 - 1.25 * O.MODULE) / 2 - 1, 3.0)
        delen.append(O.Deel(f"planeet {nr} ({laag.p}T)", pl, gr, aantal=3))
        vorm_k, lich, _ = lokaal[k]
        rk = krans_wortel(laag)
        gr = O.voor_streep(rk + 1, rk + 3.5) + plaats_label(vorm_k, f"{nr}", rk + 3.2, 2.6)
        delen.append(O.Deel(f"tandkrans {nr} ({laag.zr}T)", vorm_k, gr))
        r_gat = gat_straal(volgorde, k)
        for j, v in enumerate(lich):
            gr = O.voor_streep(r_gat + 0.8, r_gat + 3.2) + plaats_label(v, f"{nr}-{j + 1}", r_gat + 3.0, 2.6)
            delen.append(O.Deel(f"blok {nr} plaat {j + 1}", v, gr))
    for c, v in enumerate(kruin_l):
        delen.append(O.Deel(f"kruin {c + 1}", v, O.voor_streep(R_KAP_MIN - 6, R_KAP_MIN - 3) +
                            plaats_label(v, f"K{c + 1}", 20 if c <= 1 else 13, 3.0)))
    return delen + O.maak_vaste_onderdelen(N, met_kap=False)


# ---------------------------------------------------------------------------
# Weergave
# ---------------------------------------------------------------------------
def scene(volgorde, lokaal, kruin_l, psi):
    """Lijst (z0, z1, vorm in wereldcoördinaten, soort) voor de stand psi."""
    items = [(-57.0, 0.0, Point(0, 0).buffer(O.R_VOET, 90), 'voet')]
    for k, laag in enumerate(volgorde):
        th = -laag.ratio * psi * 2 * math.pi
        draai = lambda g: affinity.rotate(g, th, origin=(0, 0), use_radians=True)
        z0 = k * O.NIVEAU
        vorm_k, lich, _ = lokaal[k]
        items.append((z0, z0 + O.PLAAT, draai(Polygon(vorm_k.exterior)), 'krans'))
        for j, v in enumerate(lich):
            zz = z0 + (1 + j) * O.PLAAT
            items.append((zz, zz + O.PLAAT, draai(Polygon(v.exterior)), 'hout'))
    zt = N * O.NIVEAU
    for c, v in enumerate(kruin_l):
        items.append((zt + c * O.PLAAT, zt + (c + 1) * O.PLAAT, Polygon(v.exterior), 'hout'))
    return items


KLEUREN = {'hout': (0.85, 0.70, 0.52), 'krans': (0.62, 0.48, 0.35), 'voet': (0.45, 0.36, 0.29)}


def render(ax, items, az=35, elev=14, titel=None):
    from matplotlib.collections import PolyCollection
    ca, sa = math.cos(math.radians(az)), math.sin(math.radians(az))
    se, ce = math.sin(math.radians(elev)), math.cos(math.radians(elev))
    L = np.array([-0.7, -0.6, 0.4]); L /= np.linalg.norm(L)
    polys, cols = [], []
    for z0, z1, g, soort in items:
        g = orient(g, 1.0)
        c = np.array(g.exterior.coords)
        x = c[:, 0] * ca - c[:, 1] * sa
        y = c[:, 0] * sa + c[:, 1] * ca
        basis = np.array(KLEUREN[soort])
        ex, ey = np.diff(x), np.diff(y)
        nl = np.hypot(ex, ey) + 1e-9
        nx, ny = ey / nl, -ex / nl
        zicht = ny < 0.05
        diepte = (y[:-1] + y[1:]) / 2
        for i in np.argsort(-diepte):
            if not zicht[i]:
                continue
            sh = 0.30 + 0.70 * max(0.0, nx[i] * L[0] + ny[i] * L[1])
            polys.append([(x[i], z0 * ce + y[i] * se), (x[i + 1], z0 * ce + y[i + 1] * se),
                          (x[i + 1], z1 * ce + y[i + 1] * se), (x[i], z1 * ce + y[i] * se)])
            cols.append(tuple(basis * sh))
        polys.append(list(zip(x, z1 * ce + y * se)))
        cols.append(tuple(np.minimum(basis * 1.08, 1)))
    ax.add_collection(PolyCollection(polys, facecolors=cols, edgecolors='none', antialiaseds=False))
    ax.set_xlim(-150, 150)
    ax.set_ylim(-75, HOOGTE_DOEL + 45)
    ax.set_aspect('equal')
    ax.axis('off')
    if titel:
        ax.set_title(titel, fontsize=11)


def previews(volgorde, lokaal, kruin_l, psi, animatie=True):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    uit = os.path.join(O.UIT, 'preview')
    os.makedirs(uit, exist_ok=True)

    items = scene(volgorde, lokaal, kruin_l, psi)
    fig, axs = plt.subplots(1, 4, figsize=(17, 5.6))
    for ax, (az, t) in zip(axs, [(0, 'voor'), (35, 'schuin'), (90, 'zijkant'), (200, 'achter')]):
        render(ax, items, az, titel=f"{t}  (as: {psi:.2f} omw.)")
    fig.tight_layout()
    fig.savefig(os.path.join(uit, 'hoofd.png'), dpi=100)
    plt.close(fig)

    fig, axs = plt.subplots(1, 4, figsize=(17, 5.6))
    for ax, d in zip(axs, (-6.0, -2.5, -0.8, -0.25)):
        render(ax, scene(volgorde, lokaal, kruin_l, psi + d), 35, titel=f"{d:+.2f} omw. voor het hoofd")
    fig.tight_layout()
    fig.savefig(os.path.join(uit, 'onderweg.png'), dpi=100)
    plt.close(fig)

    # bovenaanzicht van de blokken (montagestand)
    fig, axs = plt.subplots(2, 7, figsize=(17, 5.8))
    for k, ax in enumerate(axs.flat):
        vorm_k, lich, _ = lokaal[k]
        for v in lich:
            ax.plot(*v.exterior.xy, color='#a07850', lw=0.6)
        ax.fill(*vorm_k.exterior.xy, color='#c9a27a', alpha=0.5)
        ax.set_title(f"blok {k + 1}: {volgorde[k].d}/{volgorde[k].zr}", fontsize=9)
        ax.set_xlim(-130, 130); ax.set_ylim(-130, 130); ax.set_aspect('equal'); ax.axis('off')
    fig.suptitle("Bovenaanzicht per blok in de montagestand (vlak = tandkransplaat, lijnen = 4 zichtbare platen)")
    fig.tight_layout()
    fig.savefig(os.path.join(uit, 'blokken.png'), dpi=90)
    plt.close(fig)

    if animatie:
        from PIL import Image
        frames = []
        a, b = psi - 7.0, psi + 7.0
        route = list(a + (psi - a) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 44))))
        route += [psi] * 14
        route += list(psi + (b - psi) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 44))))
        for i, p in enumerate(route):
            fig, ax = plt.subplots(figsize=(4.4, 4.8), dpi=72)
            render(ax, scene(volgorde, lokaal, kruin_l, p), 30 + 0.4 * i)
            fig.tight_layout()
            fig.canvas.draw()
            frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3])
                          .convert('P', palette=Image.ADAPTIVE))
            plt.close(fig)
        frames[0].save(os.path.join(uit, 'animatie.gif'), save_all=True, append_images=frames[1:],
                       duration=90, loop=0, optimize=True)


def schrijf_rapport(model, volgorde, psi, afwijkingen, delen, vellen, kruin_l):
    r = ["# Kafka-hoofd: onderdelen en montagegegevens (gegenereerd)\n",
         f"Bron: {model.bron}, geschaald naar {HOOGTE_DOEL:.0f} mm hoog. "
         f"Het hoofd verschijnt bij asstand **{psi:.2f}** omwentelingen.\n",
         f"Grootste plek waar de kern buiten het hoofd steekt: {max(afwijkingen):.1f} mm "
         "(0 = overal binnen het hoofd).\n",
         "## Blokken van onder naar boven\n",
         "| blok | zon | planeten (3x) | tandkrans | draait per asomw. | gat zichtbare platen | hoogte onderkant |",
         "|---|---|---|---|---|---|---|"]
    for k, l in enumerate(volgorde):
        r.append(f"| {k + 1:02d} | {l.d}T | {l.p}T | {l.zr}T | {l.ratio:.4f}{' + magneet' if k == 0 else ''} "
                 f"| Ø {2 * gat_straal(volgorde, k):.1f} mm | {k * O.NIVEAU:.0f} mm |")
    r.append(f"\nElk blok = 1 tandkransplaat + {O.LICHAAM_LAGEN} zichtbare platen (gelabeld `blok-plaat`, "
             f"bijv. `03-2`), op elkaar gelijmd met de voorkant-streepjes op één lijn.\n")
    r.append(f"Zonnekolom: vulschijf R6, dan per blok: zon + {O.LICHAAM_LAGEN} vulschijven R10.\n")
    r.append(f"Staven: {O.LICHAAM_LAGEN} afstandsringen per blok; lengte "
             f"{9 + N * O.NIVEAU + 6:.0f} mm. Kruin: {len(kruin_l)} vaste platen (K1–K2 met lager en staven, "
             f"K3 vrij voor het lager, K4–K5 vrij voor de moer, de rest massief).\n")
    r.append("## Lijst van gesneden onderdelen\n\n| onderdeel | aantal |\n|---|---|")
    for d in delen:
        r.append(f"| {d.naam} | {d.aantal} |")
    r.append(f"\nTotaal {sum(d.aantal for d in delen)} onderdelen op **{len(vellen)} platen** van "
             f"{O.VELLEN[0]} x {O.VELLEN[1]} mm ({O.PLAAT:g} mm). Kerfcompensatie: {O.KERF} mm.\n")
    with open(os.path.join(O.UIT, 'onderdelen.md'), 'w') as f:
        f.write("\n".join(r))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--stl', help='eigen 3D-model (mm, z omhoog, gezicht naar -y)')
    ap.add_argument('--snel', action='store_true')
    args = ap.parse_args()

    model = Model(args.stl)
    blokken, kruin, volgorde, psi = bereken(model)
    lokaal, afwijkingen = lokale_vormen(blokken, volgorde, psi)
    kruin_l = kruin_vormen(kruin)
    print(f"Hoofd bij asstand {psi:.2f}; kern steekt maximaal {max(afwijkingen):.1f} mm buiten het hoofd")

    print("Onderdelen en snijbestanden...", flush=True)
    delen = maak_onderdelen(volgorde, lokaal, kruin_l)
    sb = os.path.join(O.UIT, 'snijbestanden')
    os.makedirs(sb, exist_ok=True)
    for oud in os.listdir(sb):
        if oud.startswith('plaat_'):
            os.remove(os.path.join(sb, oud))
    vellen = O.nest(delen)
    for i, vel in enumerate(vellen):
        O.schrijf_svg(os.path.join(sb, f'plaat_{i + 1:02d}.svg'), vel['stukken'], *O.VELLEN)
    O.testset(volgorde)
    print(f"  {len(vellen)} platen")

    O.schrijf_firmware([{'naam': 'kafka'}], np.array([psi]))
    schrijf_rapport(model, volgorde, psi, afwijkingen, delen, vellen, kruin_l)
    print("Previews...", flush=True)
    previews(volgorde, lokaal, kruin_l, psi, animatie=not args.snel)
    O.platen_preview(vellen)
    print("Klaar.")


if __name__ == '__main__':
    main()
