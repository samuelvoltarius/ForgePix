#!/usr/bin/env python3
"""
core/flatassistent.py — Flats mit der richtigen Belichtung, wie der Flat-Assistent in N.I.N.A.

Ziel ist ein mittlerer Pegel von etwa der Hälfte des Sensorumfangs (Standard 50 %): dann ist
das Flat weit weg vom Rauschen und weit weg vom Abschneiden. Gesucht wird die Belichtungszeit
mit Probeaufnahmen. Der Sensor ist linear, also genügt ein Proportionalschritt, abgesichert
durch eine Intervallschachtelung, falls das Leuchtfeld nicht linear ist.

Mit Leuchtfeld (`alpaca.Abdeckung`): Kappe zu, Licht an mit fester Helligkeit, nach den Flats
Licht aus. Ohne Leuchtfeld (Himmels- oder T-Shirt-Flats) wird nur die Zeit gesucht. Kein Qt.
"""
import numpy as np

try:
    from constants import log_print
except ImportError:
    def log_print(*a, **k):
        print(*a, **k)


def pegel(bild, voll=65535.0):
    """Mittlerer Pegel als Anteil des Sensorumfangs (Median der mittleren Bildhälfte —
    Vignettierung am Rand soll die Messung nicht ziehen)."""
    b = np.asarray(bild, np.float64)
    if b.ndim == 3:
        b = b.mean(axis=-1)
    h, w = b.shape
    return float(np.median(b[h // 4:3 * h // 4, w // 4:3 * w // 4])) / voll


def belichtung_finden(kamera, ziel=0.5, toleranz=0.05, start=1.0, min_s=0.001, max_s=60.0,
                      versuche=10, voll=65535.0, log=log_print):
    """Belichtungszeit, bei der der Pegel `ziel` ± `toleranz` trifft. Wirft ValueError, wenn das
    in `versuche` Probeaufnahmen nicht gelingt oder die Grenzen nicht reichen — kein stilles
    „ungefähr“."""
    if not 0.05 <= ziel <= 0.9:
        raise ValueError("Zielpegel %r außerhalb 0,05 … 0,9" % ziel)
    unten, oben = min_s, max_s
    t = float(start)
    for i in range(1, versuche + 1):
        t = min(max(t, min_s), max_s)
        p = pegel(kamera.belichten(t, licht=True, typ="Flat"), voll)
        log("  Flat-Probe %d: %.4g s → Pegel %.1f %%" % (i, t, 100 * p))
        if abs(p - ziel) <= toleranz:
            return t, p
        if p >= 0.98:                       # abgeschnitten: Proportionalschritt wäre falsch
            oben = t
            neu = (unten * oben) ** 0.5
        elif p <= 0.0005:
            unten = t
            neu = min(t * 10.0, (unten * oben) ** 0.5 if oben < max_s else t * 10.0)
        else:
            if p < ziel:
                unten = max(unten, t)
            else:
                oben = min(oben, t)
            neu = t * ziel / p
            if not unten < neu < oben:      # Leuchtfeld nicht linear: Intervall halbieren
                neu = (unten * oben) ** 0.5
        if t >= max_s and p < ziel - toleranz:
            raise ValueError("Auch %.1f s reichen nicht (Pegel %.1f %%) — Leuchtfeld heller stellen"
                             % (max_s, 100 * p))
        if t <= min_s and p > ziel + toleranz:
            raise ValueError("Schon %.4f s sind zu hell (Pegel %.1f %%) — Leuchtfeld dunkler stellen"
                             % (min_s, 100 * p))
        t = neu
    raise ValueError("Nach %d Probeaufnahmen keine Belichtung für %.0f %% gefunden" % (versuche, 100 * ziel))


def flats(kamera, anzahl, ordner, leuchtfeld=None, helligkeit=None, filterrad=None, filter=None,
          ziel=0.5, max_s=60.0, log=log_print):
    """Flats aufnehmen: Leuchtfeld vorbereiten, Belichtung finden, `anzahl` Flats als FITS
    schreiben (über den Ablaufplan, damit Kopfdaten und Dateinamen gleich sind), Licht aus.
    Gibt (Belichtung, Dateien) zurück."""
    import aufnahme
    if leuchtfeld is not None:
        if helligkeit is None:
            raise ValueError("Mit Leuchtfeld bitte eine Helligkeit angeben.")
        if leuchtfeld.kappe() not in ("zu", "nicht vorhanden"):
            leuchtfeld.schliessen()
        leuchtfeld.licht_an(helligkeit)
    try:
        if filter:
            if filterrad is None:
                raise ValueError("Filter %r verlangt ein Filterrad" % filter)
            filterrad.wechseln(filter)
        t, p = belichtung_finden(kamera, ziel=ziel, max_s=max_s, log=log)
        log("Flat-Belichtung: %.4g s (Pegel %.1f %%)" % (t, 100 * p))
        lauf = aufnahme.Lauf(kamera, [aufnahme.Schritt(anzahl, t, "Flat", filter)], ordner,
                             filterrad=filterrad, log=log)
        return t, lauf.ausfuehren()
    finally:
        if leuchtfeld is not None:
            leuchtfeld.licht_aus()
