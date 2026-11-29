#!/usr/bin/env python3
"""
core/aufnahme.py — ein Ablaufplan für die eigene Aufnahme (der N.I.N.A.-Ersatz, Schritt 1).

Ein Plan ist eine Liste von Schritten „N Aufnahmen × Belichtung × Filter × Typ". Der Lauf
belichtet über einen Kamera-Anschluss (`alpaca.Kamera` oder `indi.Kamera`), dreht das Filterrad, liest
die Position der Montierung mit und schreibt jede Aufnahme als FITS mit vollständigen
Kopfdaten in einen Ordner. Diesen Ordner kann ForgePix gleichzeitig live stapeln; die
Kalibrierbilder (Dark/Flat/Bias) erkennt die vorhandene Header-Suche am IMAGETYP.

Dithern über PHD2 alle N Lights (`phd2.py`), mehrere Ziele (Mosaik-Panele) mit Zentrieren
(`zentrieren.py`), Meridian-Flip mit Warten, Flip, Nachzentrieren und neuem Führungsstart.
Seit 29.11.2026 außerdem: Autofokus im Plan (nach Anzahl, Zeit, Temperatur, Filterwechsel) mit
pausierter Führung, Reaktion auf Sternverlust (Aufnahme wird wiederholt), Führungsfehler im
FITS-Kopf, Bedingungen (Mindesthöhe, Dämmerung, Endzeit) und ein Sicherheitsmonitor (bei
„unsicher“: Führung aus, Montierung parken, warten). Kein Qt.
"""
import datetime as _dt
import os
import threading

import numpy as np

try:
    from constants import log_print
except ImportError:
    def log_print(*a, **k):
        print(*a, **k)

TYPEN = ("Light", "Dark", "Flat", "Bias", "DarkFlat")


class Schritt:
    """Ein Schritt des Plans. Fehlende Angaben bleiben None — kein erfundener Standardwert."""

    def __init__(self, anzahl, belichtung, typ="Light", filter=None):
        self.anzahl = int(anzahl)
        self.belichtung = float(belichtung)
        self.typ = str(typ)
        self.filter = filter or None
        if self.anzahl < 1:
            raise ValueError("Anzahl muss mindestens 1 sein, nicht %r" % anzahl)
        if self.belichtung < 0:
            raise ValueError("Belichtung darf nicht negativ sein, nicht %r" % belichtung)
        if self.typ not in TYPEN:
            raise ValueError("Unbekannter Aufnahmetyp %r; erlaubt: %s" % (typ, ", ".join(TYPEN)))

    def __repr__(self):
        return "%d × %.1f s %s%s" % (self.anzahl, self.belichtung, self.typ,
                                      " (%s)" % self.filter if self.filter else "")


def kopfdaten(info, schritt, belichtet_um, ziel=None, position=None, objekt=None):
    """FITS-Kopf so, wie ASIAIR und N.I.N.A. ihn schreiben — dieselben Schlüssel, die
    ForgePix beim Lesen auswertet (Kamera, Filter, Belichtung, Temperatur, Bayer)."""
    from astropy.io import fits
    kopf = fits.Header()
    kopf["IMAGETYP"] = schritt.typ
    kopf["EXPTIME"] = (schritt.belichtung, "Belichtung in Sekunden")
    kopf["EXPOSURE"] = schritt.belichtung
    kopf["DATE-OBS"] = (belichtet_um.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3], "Beginn, UTC")
    for schluessel, wert, text in (
            ("INSTRUME", info.get("name"), "Kamera"),
            ("XPIXSZ", info.get("pixel_um"), "Pixelgroesse in Mikrometern"),
            ("GAIN", info.get("gain"), None), ("OFFSET", info.get("offset"), None),
            ("CCD-TEMP", info.get("temperatur"), "Sensortemperatur in Grad C"),
            ("XBINNING", info.get("binning"), None), ("YBINNING", info.get("binning"), None),
            ("BAYERPAT", info.get("bayer"), None),
            ("FILTER", schritt.filter, None), ("OBJECT", objekt, None)):
        if wert is not None:                            # fehlt → fehlt, nicht 0
            kopf[schluessel] = (wert, text) if text else wert
    if info.get("bayer"):
        kopf["XBAYROFF"], kopf["YBAYROFF"] = 0, 0       # Muster ist bereits verschoben angegeben
    if position is not None:
        ra_h, dec = position
        kopf["RA"] = (ra_h * 15.0, "Bildmitte laut Montierung, Grad")
        kopf["DEC"] = (dec, "Bildmitte laut Montierung, Grad")
    kopf["SWCREATE"] = "ForgePix"
    return kopf


def dateiname(schritt, belichtet_um, nummer):
    teile = [schritt.typ]
    if schritt.filter:
        teile.append("".join(c if c.isalnum() else "_" for c in schritt.filter))
    teile += ["%.1fs" % schritt.belichtung, belichtet_um.strftime("%Y%m%d-%H%M%S"), "%04d" % nummer]
    return "_".join(teile) + ".fits"


def fits_schreiben(pfad, bild, kopf):
    """Erst fertig schreiben, dann umbenennen: der Live-Stapler darf keine halbe Datei sehen."""
    from astropy.io import fits
    zwischen = pfad + ".teil"
    fits.PrimaryHDU(np.asarray(bild), header=kopf).writeto(zwischen, overwrite=True)
    os.replace(zwischen, pfad)
    return pfad


class Lauf:
    """Einen Plan abarbeiten. `abbrechen()` stoppt nach der laufenden Belichtung (die Kamera
    bekommt abortexposure). Jede fertige Datei meldet sich mit einer Zeile `AUFNAHME:<pfad>`
    — maschinenlesbar, wie die anderen Marker der Oberfläche."""

    def __init__(self, kamera, plan, ordner, filterrad=None, montierung=None, objekt=None,
                 phd2=None, dither_alle=0, ziele=None, zentrierer=None, meridian_minuten=None,
                 takt=10.0, autofokus=None, af_alle_lights=0, af_minuten=0, af_temperatur=0.0,
                 af_filterwechsel=False, temperatur=None, ort=None, min_hoehe=None,
                 daemmerung=None, ende_utc=None, sicherheit=None, stern_verloren="wiederholen",
                 mond_max_hoehe=None, mond_min_abstand=None, mond_max_beleuchtung=None,
                 af_hfr_anstieg=0.0, jetzt=None, log=log_print):
        """ziele: Liste von {'name', 'ra_h', 'dec'} (z. B. Mosaik-Panele) — je Ziel wird
        hingeschwenkt, mit `zentrierer(ra_h, dec)` zentriert und der Plan abgearbeitet.
        meridian_minuten: Meridian-Flip so viele Minuten nach dem Meridian (None = aus)."""
        if not plan:
            raise ValueError("Der Ablaufplan ist leer.")
        self.kamera, self.plan, self.ordner = kamera, list(plan), ordner
        self.filterrad, self.montierung, self.objekt = filterrad, montierung, objekt
        self.phd2, self.dither_alle = phd2, int(dither_alle or 0)
        if self.dither_alle and self.phd2 is None:
            raise ValueError("Dithern verlangt eine PHD2-Verbindung.")
        self.ziele = list(ziele or [])
        if self.ziele and montierung is None:
            raise ValueError("Ziele anfahren verlangt eine verbundene Montierung.")
        if meridian_minuten is not None and montierung is None:
            raise ValueError("Meridian-Flip verlangt eine verbundene Montierung.")
        self.zentrierer, self.meridian_minuten, self.takt = zentrierer, meridian_minuten, float(takt)
        # Autofokus im Plan: `autofokus()` fokussiert (z. B. autofokus.autofokus mit Kamera und
        # Fokussierer gebunden); `temperatur()` liefert die Fokussierer-Temperatur oder None.
        self.autofokus, self.temperatur = autofokus, temperatur
        self.af_alle_lights, self.af_minuten = int(af_alle_lights or 0), float(af_minuten or 0)
        self.af_temperatur, self.af_filterwechsel = float(af_temperatur or 0), bool(af_filterwechsel)
        # HFR-Anstieg in Prozent über dem Wert der ersten messbaren Aufnahme nach dem Fokus
        self.af_hfr_anstieg = float(af_hfr_anstieg or 0)
        if self.af_hfr_anstieg < 0:
            raise ValueError("HFR-Anstieg muss positiv sein (Prozent), nicht %g" % self.af_hfr_anstieg)
        self._hfr_basis, self._hfr_letzt, self._hfr_reihe = None, None, []
        if (self.af_alle_lights or self.af_minuten or self.af_temperatur or self.af_filterwechsel
                or self.af_hfr_anstieg) and autofokus is None:
            raise ValueError("Autofokus-Auslöser gesetzt, aber kein Autofokus angegeben.")
        if self.af_temperatur and temperatur is None:
            raise ValueError("Autofokus nach Temperatur verlangt eine Temperaturquelle.")
        # Bedingungen: ort = (Breite, Länge Ost) in Grad
        self.ort, self.min_hoehe, self.daemmerung, self.ende_utc = ort, min_hoehe, daemmerung, ende_utc
        if (min_hoehe is not None or daemmerung is not None) and ort is None:
            raise ValueError("Höhe und Dämmerung verlangen den Standort (Breite, Länge).")
        # Mond: Höhe in Grad (0 = nur wenn er untergegangen ist), Mindestabstand zum Ziel in
        # Grad, höchste Beleuchtung in Prozent. Gelten nur, solange der Mond über dem Horizont ist.
        self.mond_max_hoehe, self.mond_min_abstand = mond_max_hoehe, mond_min_abstand
        self.mond_max_beleuchtung = mond_max_beleuchtung
        if any(v is not None for v in (mond_max_hoehe, mond_min_abstand, mond_max_beleuchtung)) \
                and ort is None:
            raise ValueError("Mond-Bedingungen verlangen den Standort (Breite, Länge).")
        if mond_max_beleuchtung is not None and not 0 <= float(mond_max_beleuchtung) <= 100:
            raise ValueError("Mond-Beleuchtung in Prozent 0..100, nicht %g" % float(mond_max_beleuchtung))
        if mond_min_abstand is not None and not 0 <= float(mond_min_abstand) <= 180:
            raise ValueError("Mond-Abstand in Grad 0..180, nicht %g" % float(mond_min_abstand))
        if daemmerung is not None:
            import himmelsrechnung
            if daemmerung not in himmelsrechnung.DAEMMERUNG:
                raise ValueError("Dämmerung %r unbekannt (%s)" % (daemmerung, ", ".join(himmelsrechnung.DAEMMERUNG)))
        self.sicherheit = sicherheit                    # callable -> True/False (SafetyMonitor)
        if stern_verloren not in ("wiederholen", "behalten"):
            raise ValueError("stern_verloren muss 'wiederholen' oder 'behalten' sein")
        self.stern_verloren = stern_verloren
        self._jetzt = jetzt or (lambda: _dt.datetime.now(_dt.timezone.utc))
        self._af_letzt_lights, self._af_letzt_zeit, self._af_letzt_temp = 0, None, None
        self.autofokus_laeufe, self.wiederholt, self.unsicher_pausen = 0, 0, 0
        self._geparkt_wegen_unsicher = False
        self._geflippt = False
        self._ziel = None
        self.flips = 0
        self.log = log
        self._abbruch = threading.Event()
        self.dateien = []

    def abbrechen(self):
        self._abbruch.set()

    @property
    def gesamt(self):
        return sum(s.anzahl for s in self.plan) * max(1, len(self.ziele))

    def _phd2_ruhig(self, was, fn):
        """PHD2-Befehl mit Einschwingen. „Nicht zur Ruhe gekommen“ beendet die Nacht nicht —
        es wird gemeldet und weiter belichtet (so verhält sich auch N.I.N.A.). Gemessen am echten
        PHD2 2.6.14: ein Einschwing-Timeout hätte den Plan sonst abgebrochen."""
        import phd2 as _phd2
        try:
            return fn()
        except _phd2.Phd2Unruhig as e:
            self.unruhig = getattr(self, "unruhig", 0) + 1
            self.log("PHD2 %s: %s — weiter" % (was, e))
            return None

    def _dithern_robust(self):
        """Dithern, ohne dass eine verlorene Führung die Nacht beendet. Gemessen am echten
        PHD2 2.6.14 (Simulator): Zustand „LostLock“ zwischen zwei Aufnahmen — das Dithern wurde
        abgelehnt und brach den ganzen Plan ab. Jetzt: warten, ob PHD2 den Stern wiederfindet,
        sonst Führung neu starten; klappt beides nicht, Dithern auslassen und weiter."""
        import phd2 as _phd2
        if self.phd2.zustand() != "Guiding":
            self.log("PHD2 führt gerade nicht (%s) — warte auf die Führung" % self.phd2.app_state)
            try:
                self.phd2.warten_auf_fuehrung(60)
            except _phd2.Phd2Fehler:
                self.log("PHD2 findet nicht von selbst zurück — Führung neu starten")
                try:
                    self._phd2_ruhig("beim Neustart", self.phd2.guiding_starten)
                except _phd2.Phd2Fehler as e:
                    self.dither_ausgelassen = getattr(self, "dither_ausgelassen", 0) + 1
                    self.log("Dithern ausgelassen: %s" % e)
                    return
        try:
            self._phd2_ruhig("beim Dithern", self.phd2.dithern)
        except _phd2.Phd2Fehler as e:
            self.dither_ausgelassen = getattr(self, "dither_ausgelassen", 0) + 1
            self.log("Dithern ausgelassen: %s" % e)

    def _anfahren(self, ziel):
        self.log("Ziel: %s — RA %.4f h, Dec %+.4f°" % (ziel["name"], ziel["ra_h"], ziel["dec"]))
        if self.phd2 is not None:
            self.phd2.stoppen()
        if self.zentrierer is not None:
            self.zentrierer(ziel["ra_h"], ziel["dec"])
        else:
            self.montierung.schwenken(ziel["ra_h"], ziel["dec"])
        if self.phd2 is not None:
            self._phd2_ruhig("nach dem Anfahren", self.phd2.guiding_starten)
        self._ziel, self._geflippt = ziel, False

    def _meridian(self, dauer):
        """Vor einer Belichtung: würde sie über die Flip-Grenze laufen, erst bis zur Grenze warten,
        dann flippen (gleiches Ziel neu anfahren — eine deutsche Montierung wechselt dabei die
        Seite), neu zentrieren, Führung neu starten. Einmal je Ziel."""
        if self.meridian_minuten is None or self._geflippt:
            return
        ha = self.montierung.stundenwinkel()
        if ha is None:
            self.log("Meridian-Flip aus: die Montierung meldet keinen Stundenwinkel (Sternzeit).")
            self.meridian_minuten = None
            return
        grenze = self.meridian_minuten / 60.0
        if ha + dauer / 3600.0 < grenze:
            return
        if ha < grenze:
            self.log("Warte %.1f min bis zum Meridian-Flip …" % ((grenze - ha) * 60))
        while ha < grenze:
            if self._abbruch.wait(self.takt):
                return
            ha = self.montierung.stundenwinkel()
        vorher = self.montierung.seite()
        self.log("Meridian-Flip (Stundenwinkel %+.1f min, Seite %s)" % (ha * 60, vorher or "unbekannt"))
        if self.phd2 is not None:
            self.phd2.stoppen()
        ra_h, dec = ((self._ziel["ra_h"], self._ziel["dec"]) if self._ziel else self.montierung.position())
        if self.zentrierer is not None:
            self.zentrierer(ra_h, dec)
        else:
            self.montierung.schwenken(ra_h, dec)
        nachher = self.montierung.seite()
        if vorher is not None and nachher == vorher:
            self.log("Achtung: Pfeilerseite nach dem Flip unverändert (%s) — hat die Montierung "
                     "wirklich geflippt?" % nachher)
        if self.phd2 is not None:
            self._phd2_ruhig("nach dem Flip", self.phd2.guiding_starten)
        self._geflippt = True
        self.flips += 1

    def ausfuehren(self):
        os.makedirs(self.ordner, exist_ok=True)
        if any(s.filter for s in self.plan) and self.filterrad is None:
            raise ValueError("Der Plan nennt Filter, aber kein Filterrad ist verbunden.")
        info = self.kamera.info()
        self._nummer, self._lights = 0, 0
        for ziel in (self.ziele or [None]):
            if self._abbruch.is_set():
                break
            if ziel is not None:
                self._anfahren(ziel)
            self._plan_abarbeiten(info, ziel)
        fertig = len(self.dateien)
        if fertig < self.gesamt:
            self.log("Abgebrochen: %d von %d Aufnahmen gespeichert." % (fertig, self.gesamt))
        else:
            self.log("Ablaufplan fertig: %d Aufnahmen in %s" % (fertig, self.ordner))
        return self.dateien

    # ------------------------------------------------------------ Autofokus im Plan ------
    def _autofokus_faellig(self, filter_gewechselt):
        if self.autofokus is None:
            return None
        if filter_gewechselt and self.af_filterwechsel:
            return "Filterwechsel"
        if self.af_alle_lights and self._lights - self._af_letzt_lights >= self.af_alle_lights:
            return "%d Lights seit dem letzten Fokus" % (self._lights - self._af_letzt_lights)
        jetzt = self._jetzt()
        if self.af_minuten and self._af_letzt_zeit is not None and \
                (jetzt - self._af_letzt_zeit).total_seconds() / 60.0 >= self.af_minuten:
            return "%.0f min seit dem letzten Fokus" % ((jetzt - self._af_letzt_zeit).total_seconds() / 60.0)
        if self.af_temperatur and self._af_letzt_temp is not None:
            t = self.temperatur()
            if t is not None and abs(float(t) - self._af_letzt_temp) >= self.af_temperatur:
                return "Temperatur %.1f °C (beim letzten Fokus %.1f °C)" % (t, self._af_letzt_temp)
        if self.af_hfr_anstieg and self._hfr_basis and self._hfr_letzt is not None:
            if self._hfr_letzt > self._hfr_basis * (1.0 + self.af_hfr_anstieg / 100.0):
                return "HFR %.2f px, %.0f %% über %.2f px nach dem letzten Fokus" % (
                    self._hfr_letzt, 100.0 * (self._hfr_letzt / self._hfr_basis - 1.0), self._hfr_basis)
        return None

    # Bezug und Vergleich je als Median aus 3 Aufnahmen. Gemessen an echten Serien: ein einzelnes
    # verwackeltes Bild (M27, ASI294: 4,15 px zwischen Werten um 1,9 px) hätte sonst einen
    # Autofokus ausgelöst, der gegen Wind nichts ausrichtet; die Seestar-Serie streut von Bild zu
    # Bild um ±10 %.
    HFR_FENSTER = 3

    def _hfr_messen(self, bild):
        """HFR einer Aufnahme für den Autofokus-Auslöser. Bayer-Rohdaten werden 2×2 zu Grau
        zusammengefasst, sonst zerlegt das Farbmuster jeden Stern. Keine Sterne gefunden ergibt
        None — das kommt NIE in den Vergleich (ein Platzhalter im Vergleich hat schon einmal
        die Sub-Bewertung abgeschaltet)."""
        import autofokus as _af
        a = np.asarray(bild, np.float32)
        if a.ndim == 2 and a.shape[0] >= 4 and a.shape[1] >= 4:
            h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
            a = a[:h:2, :w:2] + a[1:h:2, :w:2] + a[:h:2, 1:w:2] + a[1:h:2, 1:w:2]
        wert = _af.hfr(a)
        if wert is None:
            self.log("HFR nicht messbar (zu wenige Sterne) — zählt nicht für den Autofokus")
            return None
        reihe = self._hfr_reihe
        reihe.append(wert)
        n = self.HFR_FENSTER
        if self._hfr_basis is None and len(reihe) == n:
            self._hfr_basis = float(np.median(reihe))
            self.log("HFR-Bezug nach dem Fokus: %.2f px (Median aus %d Aufnahmen)" % (self._hfr_basis, n))
        elif self._hfr_basis is not None and len(reihe) >= 2 * n:
            self._hfr_letzt = float(np.median(reihe[-n:]))
        return wert

    def _autofokus_laufen(self, grund):
        """Fokussieren mit pausierter Führung: der Fokussierer verschiebt das Bild leicht, und
        PHD2 würde den Stern verlieren oder falsch korrigieren."""
        self.log("Autofokus (%s) …" % grund)
        pausiert = False
        if self.phd2 is not None:
            try:
                self.phd2.pausieren()
                pausiert = True
            except Exception as e:                       # nicht still: melden, weiter ohne Pause
                self.log("PHD2 ließ sich nicht pausieren (%s) — Autofokus läuft trotzdem" % e)
        try:
            self.autofokus()
        finally:
            if pausiert:
                self.phd2.fortsetzen()
        self.autofokus_laeufe += 1
        self._hfr_basis, self._hfr_letzt, self._hfr_reihe = None, None, []      # neuer Bezug nach dem Fokus
        self._af_letzt_lights, self._af_letzt_zeit = self._lights, self._jetzt()
        self._af_letzt_temp = self.temperatur() if self.temperatur is not None else None

    # ------------------------------------------------------------ Bedingungen ----------
    def _bedingungen(self, ziel):
        """None = erfüllt, sonst der Grund, warum für dieses Ziel nicht (mehr) belichtet wird."""
        jetzt = self._jetzt()
        if self.ende_utc is not None and jetzt >= self.ende_utc:
            return "Endzeit %s erreicht" % self.ende_utc.strftime("%H:%M UTC")
        if self.ort is None:
            return None
        import himmelsrechnung as hr
        breite, laenge = self.ort
        if self.daemmerung is not None:
            sonne = hr.sonnenhoehe_grad(jetzt, breite, laenge)
            if sonne > hr.DAEMMERUNG[self.daemmerung]:
                return "Sonne zu hoch (%.1f°, %s Dämmerung verlangt unter %.0f°)" % (
                    sonne, self.daemmerung, hr.DAEMMERUNG[self.daemmerung])
        if self.min_hoehe is not None:
            if ziel is not None:
                ra, dec = ziel["ra_h"], ziel["dec"]
            elif self.montierung is not None:
                ra, dec = self.montierung.position()
            else:
                ra = dec = None                          # nicht prüfbar; der Mond schon
            if ra is not None:
                h = hr.hoehe_grad(ra, dec, jetzt, breite, laenge)
                if h < self.min_hoehe:
                    return "Ziel zu tief (%.1f° unter der Mindesthöhe %.0f°)" % (h, self.min_hoehe)
        if any(v is not None for v in (self.mond_max_hoehe, self.mond_min_abstand,
                                       self.mond_max_beleuchtung)):
            mh = hr.mondhoehe_grad(jetzt, breite, laenge)
            if mh > 0:                                   # untergegangen: Mond stört nicht
                if self.mond_max_hoehe is not None and mh > self.mond_max_hoehe:
                    return "Mond zu hoch (%.1f°, erlaubt bis %.0f°)" % (mh, self.mond_max_hoehe)
                k = 100.0 * hr.mond_beleuchtung(jetzt)
                if self.mond_max_beleuchtung is not None and k > self.mond_max_beleuchtung:
                    return "Mond zu hell (%.0f %% beleuchtet, erlaubt bis %.0f %%)" % (
                        k, self.mond_max_beleuchtung)
                if self.mond_min_abstand is not None:
                    if ziel is not None:
                        ra, dec = ziel["ra_h"], ziel["dec"]
                    elif self.montierung is not None:
                        ra, dec = self.montierung.position()
                    else:
                        ra = dec = None
                        self.log("Mond-Abstand nicht prüfbar: weder Ziel noch Montierung bekannt")
                    if ra is not None:
                        d = hr.winkelabstand_grad(ra, dec, *hr.mond_radec(jetzt))
                        if d < self.mond_min_abstand:
                            return "Mond zu nah am Ziel (%.1f°, verlangt mindestens %.0f°)" % (
                                d, self.mond_min_abstand)
        return None

    def _sicher_warten(self):
        """Sicherheitsmonitor: bei „unsicher“ Führung stoppen, Montierung parken, warten bis
        sicher (oder Abbruch). Gibt False zurück, wenn abgebrochen wurde."""
        if self.sicherheit is None or self.sicherheit():
            return True
        self.unsicher_pausen += 1
        self.log("UNSICHER laut Sicherheitsmonitor — Führung aus, Montierung parken, warten …")
        if self.phd2 is not None:
            try:
                self.phd2.stoppen()
            except Exception as e:
                self.log("PHD2 ließ sich nicht stoppen: %s" % e)
        if self.montierung is not None and hasattr(self.montierung, "parken"):
            self.montierung.parken()
            self._geparkt_wegen_unsicher = True
        while not self.sicherheit():
            if self._abbruch.wait(self.takt):
                return False
        self.log("Wieder sicher — weiter")
        if self._geparkt_wegen_unsicher and self.montierung is not None:
            if hasattr(self.montierung, "entparken"):
                self.montierung.entparken()
            if self._ziel is not None:
                self._anfahren(self._ziel)
            elif self.phd2 is not None:
                self._phd2_ruhig("nach der Unsicher-Pause", self.phd2.guiding_starten)
            self._geparkt_wegen_unsicher = False
        return True

    def _plan_abarbeiten(self, info, ziel):
        objekt = (ziel or {}).get("name") or self.objekt
        letzter_filter = None
        for schritt in self.plan:
            if self._abbruch.is_set():
                break
            gewechselt = False
            if schritt.filter:
                self.log("Filter wechseln: %s" % schritt.filter)
                self.filterrad.wechseln(schritt.filter)
                gewechselt = letzter_filter is not None and schritt.filter != letzter_filter
                letzter_filter = schritt.filter
                if gewechselt:                           # andere Wellenlänge, anderer Bezug
                    self._hfr_basis, self._hfr_letzt, self._hfr_reihe = None, None, []
            if schritt.typ == "Light" and self.autofokus is not None and self._af_letzt_zeit is None:
                self._autofokus_laufen("Planbeginn")
            elif schritt.typ == "Light":
                grund = self._autofokus_faellig(gewechselt)
                if grund:
                    self._autofokus_laufen(grund)
            erledigt = 0
            while erledigt < schritt.anzahl:
                if self._abbruch.is_set():
                    break
                if schritt.typ == "Light":
                    if not self._sicher_warten():
                        break
                    grund = self._bedingungen(ziel)
                    if grund:
                        self.log("Ziel beendet: %s" % grund)
                        return
                    if erledigt:
                        grund = self._autofokus_faellig(False)
                        if grund:
                            self._autofokus_laufen(grund)
                if schritt.typ == "Light" and self.montierung is not None:
                    self._meridian(schritt.belichtung)
                    if self._abbruch.is_set():
                        break
                self._nummer += 1
                nummer = self._nummer
                self.log("PHASE:Aufnahme %d/%d — %r" % (nummer, self.gesamt, schritt))
                position = None
                if self.montierung is not None and schritt.typ == "Light":
                    position = self.montierung.position()
                beginn = _dt.datetime.now(_dt.timezone.utc)
                fuehrung_ab = self.phd2.ereignis_stand if (self.phd2 is not None and schritt.typ == "Light") else None
                bild = self.kamera.belichten(schritt.belichtung,
                                             licht=schritt.typ not in ("Dark", "Bias", "DarkFlat"),
                                             abbruch=self._abbruch, typ=schritt.typ)
                if fuehrung_ab is not None and self.phd2.stern_verloren_seit(fuehrung_ab):
                    self.log("Leitstern während der Aufnahme verloren — warte, bis PHD2 wieder führt")
                    try:
                        self.phd2.warten_auf_fuehrung(120)
                    except Exception:
                        self.log("PHD2 führt nicht von selbst wieder — Führung neu starten")
                        self._phd2_ruhig("nach dem Sternverlust", self.phd2.guiding_starten)
                    if self.stern_verloren == "wiederholen":
                        self.wiederholt += 1
                        self._nummer -= 1
                        self.log("Aufnahme wird wiederholt (verwackelt wegen Sternverlust)")
                        continue
                info["temperatur"] = self.kamera.temperatur()      # je Aufnahme frisch
                kopf = kopfdaten(info, schritt, beginn, position=position, objekt=objekt)
                if fuehrung_ab is not None:
                    abw = self.phd2.abweichung_seit(fuehrung_ab)
                    if abw is not None:
                        kopf["GUIDRMS"] = (round(abw["gesamt"], 3), "Fuehrungsfehler RMS in Pixeln (PHD2)")
                        kopf["GUIDRMRA"] = (round(abw["ra"], 3), "RA-Anteil")
                        kopf["GUIDRMDE"] = (round(abw["dec"], 3), "Dec-Anteil")
                if schritt.typ == "Light" and self.af_hfr_anstieg:
                    wert = self._hfr_messen(bild)
                    if wert is not None:
                        kopf["HFR"] = (round(wert, 3), "Half-Flux-Radius in Pixeln (2x2 gebinnt)")
                pfad = fits_schreiben(os.path.join(self.ordner, dateiname(schritt, beginn, nummer)),
                                      bild, kopf)
                self.dateien.append(pfad)
                erledigt += 1
                self.log("AUFNAHME:%s" % pfad)
                if schritt.typ == "Light":
                    self._lights += 1
                    if (self.dither_alle and self._lights % self.dither_alle == 0
                            and len(self.dateien) < self.gesamt and not self._abbruch.is_set()):
                        self.log("Dithern (nach %d Lights) …" % self._lights)
                        self._dithern_robust()
