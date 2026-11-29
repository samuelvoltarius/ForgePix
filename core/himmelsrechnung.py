#!/usr/bin/env python3
"""
core/himmelsrechnung.py — Höhe eines Ziels und der Sonne, ohne Netz und ohne Fremddaten.

Für die Bedingungen im Ablaufplan („erst ab 30° Höhe“, „nur bei astronomischer Dunkelheit“)
genügt Minutengenauigkeit. Verwendet werden die üblichen Näherungen aus dem Astronomical
Almanac: Sternzeit nach IAU 1982 (GMST), Sonnenort mit mittlerer Länge und Mittelpunkts-
gleichung (Genauigkeit ~0,01°). Refraktion und Präzession werden nicht berücksichtigt — für
eine Höhengrenze unerheblich, und es wird nichts aus dem Netz nachgeladen (astropy würde
IERS-Tabellen holen wollen). Kein Qt.
"""
import datetime as _dt
import math


def _jd(zeit):
    if zeit.tzinfo is None:
        raise ValueError("Zeit braucht eine Zeitzone (UTC)")
    zeit = zeit.astimezone(_dt.timezone.utc)
    return 2440587.5 + zeit.timestamp() / 86400.0


def sternzeit_h(zeit, laenge_grad):
    """Örtliche mittlere Sternzeit in Stunden (Länge Ost positiv)."""
    d = _jd(zeit) - 2451545.0
    gmst = 18.697374558 + 24.06570982441908 * d
    return (gmst + laenge_grad / 15.0) % 24.0


def hoehe_grad(ra_h, dec_grad, zeit, breite_grad, laenge_grad):
    """Höhe über dem Horizont in Grad (ohne Refraktion)."""
    ha = math.radians((sternzeit_h(zeit, laenge_grad) - ra_h) * 15.0)
    phi, dec = math.radians(breite_grad), math.radians(dec_grad)
    s = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(ha)
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))


def sonne_radec(zeit):
    """(RA in Stunden, Dec in Grad) der Sonne, Näherung des Astronomical Almanac."""
    n = _jd(zeit) - 2451545.0
    L = math.radians((280.460 + 0.9856474 * n) % 360.0)
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    lam = L + math.radians(1.915) * math.sin(g) + math.radians(0.020) * math.sin(2 * g)
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    return (math.degrees(ra) / 15.0) % 24.0, math.degrees(dec)


def sonnenhoehe_grad(zeit, breite_grad, laenge_grad):
    ra, dec = sonne_radec(zeit)
    return hoehe_grad(ra, dec, zeit, breite_grad, laenge_grad)


DAEMMERUNG = {"buergerlich": -6.0, "nautisch": -12.0, "astronomisch": -18.0}


def _mond_ekliptik(zeit):
    """(Länge λ, Breite β, Horizontalparallaxe π) in Grad, geozentrisch. Kurzformeln des
    Astronomical Almanac („low-precision formulae for the Moon“), angegeben mit 0,3° in λ,
    0,2° in β — für „Mond über dem Horizont, wie weit vom Ziel“ reicht das."""
    T = (_jd(zeit) - 2451545.0) / 36525.0

    def s(a, b):
        return math.sin(math.radians(a + b * T))

    def c(a, b):
        return math.cos(math.radians(a + b * T))
    lam = (218.32 + 481267.881 * T + 6.29 * s(135.0, 477198.87) - 1.27 * s(259.3, -413335.36)
           + 0.66 * s(235.7, 890534.22) + 0.21 * s(269.9, 954397.74)
           - 0.19 * s(357.5, 35999.05) - 0.11 * s(186.5, 966404.03))
    beta = (5.13 * s(93.3, 483202.02) + 0.28 * s(228.2, 960400.89)
            - 0.28 * s(318.3, 6003.15) - 0.17 * s(217.6, -407332.21))
    pi = (0.9508 + 0.0518 * c(135.0, 477198.87) + 0.0095 * c(259.3, -413335.36)
          + 0.0078 * c(235.7, 890534.22) + 0.0028 * c(269.9, 954397.74))
    return lam % 360.0, beta, pi


def mond_radec(zeit):
    """(RA in Stunden, Dec in Grad) des Mondes, geozentrisch."""
    lam, beta, _pi = _mond_ekliptik(zeit)
    l, b = math.radians(lam), math.radians(beta)
    eps = math.radians(23.439 - 0.0000004 * (_jd(zeit) - 2451545.0))
    x = math.cos(b) * math.cos(l)
    y = math.cos(eps) * math.cos(b) * math.sin(l) - math.sin(eps) * math.sin(b)
    z = math.sin(eps) * math.cos(b) * math.sin(l) + math.cos(eps) * math.sin(b)
    return (math.degrees(math.atan2(y, x)) / 15.0) % 24.0, math.degrees(math.asin(z))


def mondhoehe_grad(zeit, breite_grad, laenge_grad):
    """Höhe des Mondes für den Beobachter (topozentrisch): die Parallaxe senkt den Mond um bis
    zu ~1° — so viel, wie er beim Auf- und Untergang in zwei Minuten steigt."""
    ra, dec = mond_radec(zeit)
    h = hoehe_grad(ra, dec, zeit, breite_grad, laenge_grad)
    _l, _b, pi = _mond_ekliptik(zeit)
    return h - pi * math.cos(math.radians(h))


def mond_beleuchtung(zeit):
    """Beleuchteter Anteil der Mondscheibe 0..1 aus der Elongation zur Sonne."""
    lam, beta, _pi = _mond_ekliptik(zeit)
    ra_s, dec_s = sonne_radec(zeit)
    ra_m, dec_m = mond_radec(zeit)
    psi = math.radians(winkelabstand_grad(ra_m, dec_m, ra_s, dec_s))
    phase = math.pi - psi                     # Phasenwinkel, Mondentfernung ≪ Sonnenentfernung
    return (1.0 + math.cos(phase)) / 2.0


def winkelabstand_grad(ra1_h, dec1, ra2_h, dec2):
    """Großkreisabstand zweier Himmelsorte in Grad."""
    a1, a2 = math.radians(ra1_h * 15.0), math.radians(ra2_h * 15.0)
    d1, d2 = math.radians(dec1), math.radians(dec2)
    c = math.sin(d1) * math.sin(d2) + math.cos(d1) * math.cos(d2) * math.cos(a1 - a2)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))
