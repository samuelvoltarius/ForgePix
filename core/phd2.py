#!/usr/bin/env python3
"""
core/phd2.py — Nachführung mit PHD2 steuern: Zustand, Guiding starten/stoppen, Dithern.

PHD2 (frei, Windows/macOS/Linux) hat einen Ereignis-Server auf TCP 4400: zeilenweise JSON,
Ereignisse ({"Event": "AppState", ...}) und Aufrufe im JSON-RPC-Stil
({"method": "dither", "params": {...}, "id": 1}). Umgesetzt nach PHD2s veröffentlichter
Beschreibung („EventMonitoring“); kein fremder Code. Kein Qt.

Dithern heißt: zwischen zwei Aufnahmen die Montierung ein paar Pixel versetzen lassen, damit
Hotpixel und Muster beim Stapeln nicht übereinander liegen. PHD2 meldet danach „SettleDone“ —
erst dann darf die nächste Belichtung beginnen. Ein Status ungleich 0 dort ist ein Fehler.
"""
import itertools
import json
import os
import socket
import threading
import time

STANDARD_PORT = 4400

# PHD2 meldet den Zustand nur beim Verbinden als „AppState“; danach kommen Ereignisse. Ohne diese
# Zuordnung blieb der Zustand auf dem Anfangswert stehen (gefunden am echten PHD2 2.6.14).
_ZUSTAND_AUS_EREIGNIS = {
    "StartCalibration": "Calibrating", "Calibrating": "Calibrating",
    "StartGuiding": "Guiding", "GuideStep": "Guiding", "Resumed": "Guiding",
    "Paused": "Paused", "LoopingExposures": "Looping", "StarSelected": "Selected",
    "LoopingExposuresStopped": "Stopped", "GuidingStopped": "Stopped",
    "StarLost": "LostLock", "CalibrationFailed": "Stopped",
}


class Phd2Fehler(Exception):
    pass


class Phd2Unruhig(Phd2Fehler):
    """PHD2 führt, kam aber in der Frist nicht unter die Einschwing-Grenze (Wind, Seeing).
    Kein Grund, eine ganze Nacht abzubrechen — der Ablaufplan meldet es und macht weiter."""


class Phd2:
    def __init__(self, host="127.0.0.1", port=STANDARD_PORT, timeout=10.0):
        self.host, self.port, self.timeout = str(host).strip() or "127.0.0.1", int(port), float(timeout)
        self._sock = None
        self._ids = itertools.count(1)
        self._zustand = threading.Condition()
        self._antworten = {}
        self.ereignisse = []
        self.app_state = None
        self._fehler = None
        self.einschwingen_offen = False

    def _sicherstellen(self):
        if self._sock is not None:
            return
        try:
            self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except OSError as e:
            raise Phd2Fehler("PHD2 unter %s:%d nicht erreichbar (%s). Läuft PHD2, und ist unter "
                             "„Werkzeuge → Server aktivieren“ der Server an?" % (self.host, self.port, e)) from e
        self._sock.settimeout(None)
        threading.Thread(target=self._lesen, daemon=True).start()

    def schliessen(self):
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self._sock.close()
            self._sock = None

    def _lesen(self):
        rest = b""
        try:
            while True:
                daten = self._sock.recv(65536) if self._sock else b""
                if not daten:
                    break
                rest += daten
                while b"\n" in rest:
                    zeile, rest = rest.split(b"\n", 1)
                    if zeile.strip():
                        self._verarbeiten(json.loads(zeile.decode("utf-8")))
        except (OSError, ValueError) as e:
            self._fehler = "PHD2-Verbindung beendet: %s" % e
        finally:
            with self._zustand:
                self._fehler = self._fehler or "PHD2 hat die Verbindung geschlossen."
                self._zustand.notify_all()

    def _verarbeiten(self, nachricht):
        with self._zustand:
            if "Event" in nachricht:
                self.ereignisse.append(nachricht)
                art = nachricht["Event"]
                if art == "AppState":
                    self.app_state = nachricht.get("State")
                elif art in _ZUSTAND_AUS_EREIGNIS:
                    self.app_state = _ZUSTAND_AUS_EREIGNIS[art]
                if art == "SettleBegin":
                    self.einschwingen_offen = True
                elif art == "SettleDone":
                    self.einschwingen_offen = False
            elif "id" in nachricht:
                self._antworten[nachricht["id"]] = nachricht
            self._zustand.notify_all()

    def _warten(self, bedingung, sekunden, was):
        ende = time.monotonic() + sekunden
        with self._zustand:
            while True:
                ergebnis = bedingung()
                if ergebnis:
                    return ergebnis
                if self._fehler:
                    raise Phd2Fehler(self._fehler)
                rest = ende - time.monotonic()
                if rest <= 0:
                    raise Phd2Fehler("Zeitüberschreitung: %s" % was)
                self._zustand.wait(min(rest, 0.5))

    def aufrufen(self, methode, params=None, sekunden=None):
        self._sicherstellen()
        nummer = next(self._ids)
        nachricht = {"method": methode, "id": nummer}
        if params is not None:
            nachricht["params"] = params
        self._sock.sendall((json.dumps(nachricht) + "\r\n").encode("utf-8"))
        antwort = self._warten(lambda: self._antworten.pop(nummer, None), sekunden or self.timeout,
                               "PHD2 antwortet nicht auf %s" % methode)
        if "error" in antwort:
            fehler = antwort["error"]
            raise Phd2Fehler("PHD2 lehnt %s ab: %s" % (methode, fehler.get("message", fehler)
                                                       if isinstance(fehler, dict) else fehler))
        return antwort.get("result")

    # ------------------------------------------------------------------ Befehle -----------
    def zustand(self):
        """'Stopped', 'Selected', 'Calibrating', 'Guiding', 'LostLock', 'Paused', 'Looping'."""
        return self.aufrufen("get_app_state")

    def guiding_starten(self, pixel=1.5, zeit=10, timeout=120, kalibrieren_max=900):
        """Führen starten und warten, bis PHD2 ruhig führt. Fehlt eine Kalibrierung, kalibriert
        PHD2 zuerst — das dauert Minuten, und PHD2s Einschwing-Uhr läuft erst danach. Gemessen am
        echten PHD2 2.6.14 mit Simulator: nach 270 s noch „Calibrating“. Darum zwei Fristen:
        `kalibrieren_max` bis zum Führen, dann `timeout` + 30 s fürs Einschwingen."""
        self._sicherstellen()
        vorher = len(self.ereignisse)            # VOR dem Aufruf: SettleDone kann sofort kommen
        with self._zustand:
            self.einschwingen_offen = True
        self.aufrufen("guide", {"settle": {"pixels": pixel, "time": zeit, "timeout": timeout},
                                "recalibrate": False})

        def fuehrt_oder_scheitert():
            for e in self.ereignisse[vorher:]:
                if e.get("Event") in ("CalibrationFailed",):
                    return e
                if e.get("Event") == "SettleDone":
                    return e
            return self.app_state == "Guiding" or None
        ergebnis = self._warten(fuehrt_oder_scheitert, kalibrieren_max,
                                "PHD2 kalibriert nach %.0f s noch" % kalibrieren_max)
        if isinstance(ergebnis, dict) and ergebnis.get("Event") == "CalibrationFailed":
            raise Phd2Fehler("PHD2-Kalibrierung gescheitert: %s" % (ergebnis.get("Reason") or ergebnis))
        return self._einschwingen(timeout + 30, ab=vorher)

    def stoppen(self):
        return self.aufrufen("stop_capture")

    def dithern(self, betrag=3.0, nur_ra=False, pixel=1.5, zeit=10, timeout=120):
        """Versetzen und warten, bis PHD2 wieder ruhig führt. Schwingt PHD2 noch von einem
        vorigen Befehl ein, wird erst das abgewartet — sonst lehnt PHD2 ab („Cannot initiate
        dither while guide is in progress“, gemessen am echten PHD2 2.6.14)."""
        if self.einschwingen_offen:
            self._warten(lambda: not self.einschwingen_offen, timeout + 30,
                         "PHD2 schwingt noch vom vorigen Befehl ein")
        if self.zustand() != "Guiding":
            raise Phd2Fehler("Dithern geht nur während PHD2 führt (Zustand: %s)" % self.app_state)
        vorher = len(self.ereignisse)
        with self._zustand:
            self.einschwingen_offen = True
        self.aufrufen("dither", {"amount": float(betrag), "raOnly": bool(nur_ra),
                                 "settle": {"pixels": pixel, "time": zeit, "timeout": timeout}})
        return self._einschwingen(timeout + 30, ab=vorher)

    # -------------------------------------------------- Pause, Sternverlust, Geräte -------
    def pausieren(self, voll=True):
        """Führung anhalten (z. B. für Autofokus). voll=True hält auch die Belichtungen der
        Führungskamera an. Weiter mit `fortsetzen` — ohne neue Sternwahl und Kalibrierung."""
        params = [True, "full"] if voll else [True]
        return self.aufrufen("set_paused", params)

    def fortsetzen(self, sekunden=120):
        """Pause aufheben und warten, bis PHD2 wieder führt."""
        self.aufrufen("set_paused", [False])
        return self.warten_auf_fuehrung(sekunden)

    def warten_auf_fuehrung(self, sekunden=120):
        """Warten, bis PHD2 'Guiding' meldet; nach Sternverlust ist das die Wiederaufnahme."""
        self._sicherstellen()
        return self._warten(lambda: self.app_state == "Guiding", sekunden, "PHD2 führt nicht wieder")

    def stern_verloren_seit(self, ab):
        """Gab es seit Ereignis Nummer `ab` einen Sternverlust (StarLost) oder ein LockLost?"""
        with self._zustand:
            return any(e.get("Event") in ("StarLost",) or
                       (e.get("Event") == "AppState" and e.get("State") == "LostLock")
                       for e in self.ereignisse[ab:])

    def abweichung_seit(self, ab):
        """Führungsfehler (RMS in Pixeln) aus den GuideStep-Ereignissen seit Nummer `ab`:
        {'ra', 'dec', 'gesamt', 'schritte'} — oder None ohne GuideStep."""
        with self._zustand:
            schritte = [e for e in self.ereignisse[ab:] if e.get("Event") == "GuideStep"]
        if not schritte:
            return None
        import math
        ra = [float(e.get("RADistanceRaw", 0.0)) for e in schritte]
        de = [float(e.get("DECDistanceRaw", 0.0)) for e in schritte]
        rms = lambda w: math.sqrt(sum(x * x for x in w) / len(w))
        return {"ra": rms(ra), "dec": rms(de), "gesamt": math.hypot(rms(ra), rms(de)),
                "schritte": len(schritte)}

    @property
    def ereignis_stand(self):
        with self._zustand:
            return len(self.ereignisse)

    def profile(self):
        """Liste von {'id', 'name'}."""
        return list(self.aufrufen("get_profiles") or [])

    def geraete_verbinden(self, profil=None, sekunden=60):
        """Optional ein Geräteprofil wählen (nur wenn getrennt erlaubt), dann alle Geräte in
        PHD2 verbinden."""
        if profil is not None:
            liste = self.profile()
            treffer = [p for p in liste if p.get("name") == profil or p.get("id") == profil]
            if not treffer:
                raise Phd2Fehler("PHD2-Profil %r nicht gefunden; vorhanden: %s"
                                 % (profil, ", ".join(str(p.get("name")) for p in liste)))
            if self.aufrufen("get_connected"):
                self.aufrufen("set_connected", [False])
            self.aufrufen("set_profile", [treffer[0]["id"]])
        self.aufrufen("set_connected", [True], sekunden=sekunden)
        if not self.aufrufen("get_connected"):
            raise Phd2Fehler("PHD2 konnte die Geräte nicht verbinden")
        return True

    def _einschwingen(self, sekunden, ab=None):
        ab = len(self.ereignisse) if ab is None else ab

        def fertig():
            for e in self.ereignisse[ab:]:
                if e.get("Event") == "SettleDone":
                    return e
            return None
        e = self._warten(fertig, sekunden, "PHD2 meldet kein SettleDone")
        if e.get("Status", 0) != 0:
            raise Phd2Unruhig("PHD2 kam nicht zur Ruhe: %s" % (e.get("Error") or e))
        return e


def starten(programm=None, host="127.0.0.1", port=STANDARD_PORT, warten=60.0, log=None):
    """PHD2 starten (wenn es nicht schon läuft) und warten, bis sein Server antwortet.
    `programm`: Pfad zu phd2(.exe); sonst wird es gesucht. Gibt eine verbundene Phd2 zurück."""
    import subprocess
    try:
        p = Phd2(host, port, timeout=5)
        p.zustand()
        return p                                     # läuft schon
    except Phd2Fehler:
        pass
    if programm is None:
        import zusatzprogramme
        programm = zusatzprogramme._phd2()
    if not programm or not os.path.isfile(programm):
        raise Phd2Fehler("PHD2 nicht gefunden. Download: https://openphdguiding.org/downloads/")
    if log:
        log("PHD2 wird gestartet: %s" % programm)
    subprocess.Popen([programm], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True)
    ende = time.monotonic() + warten
    letzter = None
    while time.monotonic() < ende:
        try:
            p = Phd2(host, port, timeout=5)
            p.zustand()
            return p
        except Phd2Fehler as e:
            letzter = e
            time.sleep(1.0)
    raise Phd2Fehler("PHD2 gestartet, aber sein Server antwortet nicht (%s). In PHD2 unter "
                     "„Werkzeuge → Server aktivieren“ einschalten." % letzter)

