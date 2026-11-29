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
