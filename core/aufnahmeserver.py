#!/usr/bin/env python3
"""
core/aufnahmeserver.py — ForgePix als Aufnahme-SERVER am Teleskop und als CLIENT dazu.

Wofür: der N.I.N.A.-Ersatz soll ohne Fenster am Teleskop-Rechner laufen (Mini-PC, Raspberry Pi,
Laptop draußen) und von einem zweiten Rechner gesteuert werden — von einem anderen ForgePix
(`Fernsteuerung` unten) oder von jedem Programm, das HTTP spricht.

Schnittstelle (JSON über HTTP, Version 1, alles unter /api/v1):

    GET  status                → Zustand, Fortschritt, letzte Meldungen, verbundene Geräte
    POST geraete               → Geräte verbinden (Alpaca oder INDI, dazu optional PHD2)
    POST plan                  → Ablaufplan starten (409, wenn schon einer läuft)
    POST stopp                 → laufenden Plan abbrechen
    POST aktion                → Einzelbefehl aus einer festen Liste (kühlen, parken, schwenken …)
    GET  dateien?ab=N          → gespeicherte Aufnahmen ab Nummer N
    GET  datei/<name>          → eine Aufnahme als FITS

Sicherheit: ohne Token lauscht der Server nur auf diesem Rechner (127.0.0.1). Wer ihn im Netz
erreichbar macht, MUSS ein Token setzen (mind. 12 Zeichen); jede Anfrage braucht dann den Kopf
`Authorization: Bearer <token>`. Dateien werden nur aus dem Aufnahmeordner und nur über ihren
Namen herausgegeben. Einzelbefehle sind eine feste Liste — kein freies Aufrufen von Methoden.

Gefunden wird ein Server per UDP-Rundruf auf Port 32228 („forgepixdiscovery1“), wie Alpaca es auf
32227 macht. Kein Qt.
"""
import datetime as _dt
import hmac
import json
import os
import re
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from constants import log_print
except ImportError:
    def log_print(*a, **k):
        print(*a, **k)

API = "/api/v1"
STANDARD_PORT = 11120
SUCH_PORT = 32228
SUCH_TEXT = b"forgepixdiscovery1"
VERSION = 1

_ALPACA_KLASSEN = {"camera": "Kamera", "filterwheel": "Filterrad", "focuser": "Fokussierer",
                   "telescope": "Montierung", "rotator": "Rotator", "safetymonitor": "Sicherheit",
                   "covercalibrator": "Abdeckung", "dome": "Kuppel"}
_INDI_KLASSEN = {"camera": "Kamera", "filterwheel": "Filterrad", "focuser": "Fokussierer",
                 "telescope": "Montierung"}


class ServerFehler(Exception):
    def __init__(self, text, status=400):
        super().__init__(text)
        self.status = status


def _ist_lokal(host):
    return host in ("127.0.0.1", "localhost", "::1")


class Aufnahmestation:
    """Der Zustand am Teleskop: verbundene Geräte, ein laufender Plan, Meldungen, Dateien."""

    def __init__(self, ordner, log=log_print):
        self.ordner = os.path.abspath(ordner)
        os.makedirs(self.ordner, exist_ok=True)
        self.geraete, self.phd2, self.protokoll = {}, None, None
        self.lauf, self._faden, self.fehler = None, None, None
        self.meldungen = []
        self._sperre = threading.Lock()
        self._log_aussen = log

    def log(self, *teile):
        text = " ".join(str(t) for t in teile)
        with self._sperre:
            self.meldungen.append(text)
            del self.meldungen[:-500]
        self._log_aussen(text)

    # ------------------------------------------------------------------ Geräte ----------
    def geraete_verbinden(self, cfg):
        protokoll = cfg.get("protokoll")
        if protokoll not in ("alpaca", "indi"):
            raise ServerFehler("protokoll muss 'alpaca' oder 'indi' sein")
        if self.lauf is not None and self._faden is not None and self._faden.is_alive():
            raise ServerFehler("Während ein Plan läuft, werden keine Geräte gewechselt", 409)
        host, port = cfg.get("host", "127.0.0.1"), cfg.get("port")
        wahl = cfg.get("geraete") or {}
        if not isinstance(wahl, dict) or not wahl:
            raise ServerFehler("geraete fehlt: z. B. {\"camera\": 0}")
        neu = {}
        if protokoll == "alpaca":
            import alpaca
            server = alpaca.Server(host, int(port or 11111))
            for typ, nummer in wahl.items():
                if typ not in _ALPACA_KLASSEN:
                    raise ServerFehler("Gerätetyp %r unbekannt (%s)" % (typ, ", ".join(_ALPACA_KLASSEN)))
                g = getattr(alpaca, _ALPACA_KLASSEN[typ])(server, int(nummer))
                g.verbinden()
                neu[typ] = g
        else:
            import indi
            server = indi.Server(host, int(port or indi.STANDARD_PORT))
            for typ, name in wahl.items():
                if typ not in _INDI_KLASSEN:
                    raise ServerFehler("Gerätetyp %r gibt es für INDI hier nicht (%s)" % (typ, ", ".join(_INDI_KLASSEN)))
                g = getattr(indi, _INDI_KLASSEN[typ])(server, str(name))
                g.verbinden()
                neu[typ] = g
        p = cfg.get("phd2")
        phd = None
        if p:
            import phd2
            phd = phd2.Phd2(p.get("host", "127.0.0.1"), int(p.get("port", phd2.STANDARD_PORT)))
            phd.zustand()
        self.geraete, self.phd2, self.protokoll = neu, phd, protokoll
        self.log("Geräte verbunden (%s): %s%s" % (protokoll, ", ".join(sorted(neu)), ", PHD2" if phd else ""))
        return self.geraete_beschreibung()

    def geraete_beschreibung(self):
        return {"protokoll": self.protokoll, "geraete": sorted(self.geraete), "phd2": self.phd2 is not None}

    # ------------------------------------------------------------------ Plan ------------
    def plan_starten(self, cfg):
        import aufnahme
        if self._faden is not None and self._faden.is_alive():
            raise ServerFehler("Es läuft schon ein Plan", 409)
        kamera = self.geraete.get("camera")
        if kamera is None:
            raise ServerFehler("Keine Kamera verbunden (erst POST geraete)", 409)
        try:
            plan = [aufnahme.Schritt(s["anzahl"], s["belichtung"], s.get("typ", "Light"), s.get("filter"))
                    for s in cfg.get("schritte") or []]
        except (KeyError, TypeError, ValueError) as e:
            raise ServerFehler("Plan ungültig: %s" % e)
        if not plan:
            raise ServerFehler("Plan ohne Schritte")
        unter = str(cfg.get("unterordner") or "").strip()
        if unter and not re.fullmatch(r"[A-Za-z0-9 _.\-]{1,80}", unter):
            raise ServerFehler("unterordner nur aus Buchstaben, Ziffern, Leerzeichen, _ . -")
        ziel_ordner = os.path.join(self.ordner, unter) if unter else self.ordner
        m = self.geraete.get("telescope")
        for schluessel, wert, fn in (("kuehlen", cfg.get("kuehlen"), "kuehlen"),
                                     ("gain", cfg.get("gain"), "gain_setzen"),
                                     ("offset", cfg.get("offset"), "offset_setzen"),
                                     ("binning", cfg.get("binning"), "binning_setzen")):
            if wert is not None:
                if not hasattr(kamera, fn):
                    raise ServerFehler("Diese Kamera kann %s nicht" % schluessel)
        kw = {}
        af = cfg.get("autofokus")
        if af:
            fok = self.geraete.get("focuser")
            if fok is None:
                raise ServerFehler("Autofokus verlangt einen Fokussierer", 409)
            import autofokus as _af
            kw.update(autofokus=lambda: _af.autofokus(kamera, fok, schritt=int(af.get("schritt", 100)),
                                                        punkte=int(af.get("punkte", 7)),
                                                        belichtung=float(af.get("belichtung", 2.0)),
                                                        log=self.log),
                      af_alle_lights=int(af.get("alle_lights", 0)), af_minuten=float(af.get("minuten", 0)),
                      af_temperatur=float(af.get("temperatur", 0)), af_filterwechsel=bool(af.get("filterwechsel")),
                      af_hfr_anstieg=float(af.get("hfr_anstieg", 0)),
                      temperatur=(fok.temperatur if hasattr(fok, "temperatur") else None))
        sicher = self.geraete.get("safetymonitor")
        ende = cfg.get("ende_utc")
        try:
            lauf = aufnahme.Lauf(
                kamera, plan, ziel_ordner, filterrad=self.geraete.get("filterwheel"), montierung=m,
                objekt=cfg.get("objekt"), phd2=self.phd2, dither_alle=int(cfg.get("dither_alle") or 0),
                ziele=cfg.get("ziele"), meridian_minuten=cfg.get("meridian_minuten"),
                ort=tuple(cfg["ort"]) if cfg.get("ort") else None, min_hoehe=cfg.get("min_hoehe"),
                daemmerung=cfg.get("daemmerung"),
                mond_max_hoehe=cfg.get("mond_max_hoehe"), mond_min_abstand=cfg.get("mond_min_abstand"),
                mond_max_beleuchtung=cfg.get("mond_max_beleuchtung"),
                stern_verloren=cfg.get("stern_verloren") or "wiederholen",
                ende_utc=_dt.datetime.fromisoformat(ende) if ende else None,
                sicherheit=sicher.sicher if sicher is not None else None, log=self.log, **kw)
        except ValueError as e:
            raise ServerFehler(str(e))

        def laufen():
            try:
                if cfg.get("kuehlen") is not None:
                    self.log("Kühle auf %.1f °C …" % float(cfg["kuehlen"]))
                    kamera.kuehlen(float(cfg["kuehlen"]), abbruch=lauf._abbruch)
                for wert, fn in ((cfg.get("gain"), "gain_setzen"), (cfg.get("offset"), "offset_setzen"),
                                 (cfg.get("binning"), "binning_setzen")):
                    if wert is not None:
                        getattr(kamera, fn)(wert)
                lauf.ausfuehren()
            except Exception as e:                   # sichtbar im Status, nicht verschluckt
                self.fehler = "%s: %s" % (type(e).__name__, e)
                self.log("FEHLER: " + self.fehler)

        self.lauf, self.fehler = lauf, None
        self._faden = threading.Thread(target=laufen, daemon=True)
        self._faden.start()
        self.log("Plan gestartet: %d Aufnahmen nach %s" % (lauf.gesamt, ziel_ordner))
        return {"gesamt": lauf.gesamt}

    def stoppen(self):
        if self.lauf is None:
            return {"lief": False}
        self.lauf.abbrechen()
        return {"lief": True}

    def status(self):
        laeuft = self._faden is not None and self._faden.is_alive()
        lauf = self.lauf
        with self._sperre:
            letzte = self.meldungen[-30:]
        return {"version": VERSION, "laeuft": laeuft,
                "fertig": len(lauf.dateien) if lauf else 0, "gesamt": lauf.gesamt if lauf else 0,
                "fehler": self.fehler, "meldungen": letzte, **self.geraete_beschreibung()}

    # ------------------------------------------------------------------ Einzelbefehle ---
    _AKTIONEN = {
        "kuehlen": ("camera", lambda g, a: g.kuehlen(float(a["ziel"]))),
        "kuehlung_aus": ("camera", lambda g, a: g.kuehlung_aus()),
        "schwenken": ("telescope", lambda g, a: g.schwenken(float(a["ra_h"]), float(a["dec"]))),
        "parken": ("telescope", lambda g, a: g.parken()),
        "entparken": ("telescope", lambda g, a: g.entparken()),
        "nachfuehren": ("telescope", lambda g, a: g.nachfuehren(bool(a.get("an", True)))),
        "fokus_fahren": ("focuser", lambda g, a: g.fahren(int(a["position"]))),
        "filter": ("filterwheel", lambda g, a: g.wechseln(a["filter"])),
        "drehen": ("rotator", lambda g, a: g.drehen(float(a["winkel"]))),
        "kappe_auf": ("covercalibrator", lambda g, a: g.oeffnen()),
        "kappe_zu": ("covercalibrator", lambda g, a: g.schliessen()),
        # Kuppel und Leuchtfeld: die Geräte konnten es, der Server bot es nicht an (29.11.2026)
        "licht_an": ("covercalibrator", lambda g, a: g.licht_an(int(a["helligkeit"]))),
        "licht_aus": ("covercalibrator", lambda g, a: g.licht_aus()),
        "kuppel_auf": ("dome", lambda g, a: g.oeffnen()),
        "kuppel_zu": ("dome", lambda g, a: g.schliessen()),
        "kuppel_azimut": ("dome", lambda g, a: g.azimut(float(a["grad"]))),
        "kuppel_parken": ("dome", lambda g, a: g.parken()),
    }

    def aktion(self, cfg):
        name = cfg.get("aktion")
        if name not in self._AKTIONEN:
            raise ServerFehler("Aktion %r unbekannt (%s)" % (name, ", ".join(sorted(self._AKTIONEN))))
        if self._faden is not None and self._faden.is_alive() and name not in ("kuehlung_aus",):
            raise ServerFehler("Während ein Plan läuft, sind Einzelbefehle gesperrt", 409)
        typ, fn = self._AKTIONEN[name]
        g = self.geraete.get(typ)
        if g is None:
            raise ServerFehler("Kein Gerät %r verbunden" % typ, 409)
        try:
            ergebnis = fn(g, cfg)
        except (KeyError, TypeError, ValueError) as e:
            raise ServerFehler("Angaben zu %s fehlen oder sind falsch: %s" % (name, e))
        return {"ergebnis": ergebnis if isinstance(ergebnis, (int, float, str, bool, list, type(None))) else str(ergebnis)}

    # ------------------------------------------------------------------ Dateien ---------
    def dateien(self, ab=0):
        lauf = self.lauf
        alle = list(lauf.dateien) if lauf else []
        return [{"nummer": i, "name": os.path.basename(p), "bytes": os.path.getsize(p)}
                for i, p in enumerate(alle) if i >= ab and os.path.isfile(p)]

    def datei_pfad(self, name):
        lauf = self.lauf
        if not re.fullmatch(r"[A-Za-z0-9 _.\-]{1,200}\.fits?", name or ""):
            raise ServerFehler("ungültiger Dateiname", 404)
        for p in (lauf.dateien if lauf else []):
            if os.path.basename(p) == name:
                return p
        raise ServerFehler("Datei nicht gefunden", 404)


def _handler(station, token):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ForgePix/%d" % VERSION

        def log_message(self, *a):
            pass

        def _senden(self, status, obj=None, roh=None, art="application/json"):
            daten = roh if roh is not None else json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", art)
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)

        def _erlaubt(self):
            if not token:
                return True
            kopf = self.headers.get("Authorization", "")
            return kopf.startswith("Bearer ") and hmac.compare_digest(kopf[7:].encode(), token.encode())

        def _koerper(self):
            laenge = int(self.headers.get("Content-Length") or 0)
            if laenge > 1_000_000:
                raise ServerFehler("Anfrage zu groß", 413)
            if not laenge:
                return {}
            try:
                obj = json.loads(self.rfile.read(laenge).decode("utf-8"))
            except ValueError:
                raise ServerFehler("Kein gültiges JSON")
            if not isinstance(obj, dict):
                raise ServerFehler("JSON-Objekt erwartet")
            return obj

        def _bearbeiten(self, methode):
            if not self._erlaubt():
                return self._senden(401, {"fehler": "Token fehlt oder ist falsch"})
            url = urllib.parse.urlparse(self.path)
            if not url.path.startswith(API + "/"):
                return self._senden(404, {"fehler": "unbekannter Pfad"})
            pfad = url.path[len(API) + 1:]
            try:
                if methode == "GET" and pfad == "status":
                    return self._senden(200, station.status())
                if methode == "GET" and pfad == "dateien":
                    ab = int((urllib.parse.parse_qs(url.query).get("ab") or ["0"])[0])
                    return self._senden(200, {"dateien": station.dateien(ab)})
                if methode == "GET" and pfad.startswith("datei/"):
                    p = station.datei_pfad(urllib.parse.unquote(pfad[len("datei/"):]))
                    with open(p, "rb") as f:
                        return self._senden(200, roh=f.read(), art="application/fits")
                if methode == "POST" and pfad == "geraete":
                    return self._senden(200, station.geraete_verbinden(self._koerper()))
                if methode == "POST" and pfad == "plan":
                    return self._senden(200, station.plan_starten(self._koerper()))
                if methode == "POST" and pfad == "stopp":
                    return self._senden(200, station.stoppen())
                if methode == "POST" and pfad == "aktion":
                    return self._senden(200, station.aktion(self._koerper()))
                return self._senden(404, {"fehler": "unbekannter Pfad"})
            except ServerFehler as e:
                return self._senden(e.status, {"fehler": str(e)})
            except Exception as e:                    # Gerätefehler: weitergeben, nicht verstecken
                return self._senden(502, {"fehler": "%s: %s" % (type(e).__name__, e)})

        def do_GET(self):
            self._bearbeiten("GET")

        def do_POST(self):
            self._bearbeiten("POST")
    return Handler


def starten(ordner, host="127.0.0.1", port=STANDARD_PORT, token=None, suchbar=True, log=log_print):
    """Server starten (im Hintergrund). Gibt (http_server, station) zurück; beenden mit
    http_server.shutdown(). Im Netz (nicht 127.0.0.1) nur mit Token."""
    if not _ist_lokal(host) and (not token or len(token) < 12):
        raise ServerFehler("Im Netz erreichbar nur mit Token (mindestens 12 Zeichen) — sonst "
                           "könnte jeder im WLAN die Montierung schwenken.")
    station = Aufnahmestation(ordner, log=log)
    http = ThreadingHTTPServer((host, int(port)), _handler(station, token))
    http.daemon_threads = True
    threading.Thread(target=http.serve_forever, daemon=True).start()
    if suchbar and not _ist_lokal(host):
        threading.Thread(target=_antworten_auf_suche, args=(http.server_address[1],), daemon=True).start()
    log("ForgePix-Aufnahmeserver läuft auf %s:%d (Ordner %s)%s"
        % (host, http.server_address[1], station.ordner, ", mit Token" if token else ""))
    return http, station


def _antworten_auf_suche(port):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", SUCH_PORT))
    except OSError:
        return                                        # Port belegt: nur nicht auffindbar
    while True:
        try:
            daten, absender = s.recvfrom(1024)
        except OSError:
            return
        if daten.strip() == SUCH_TEXT:
            s.sendto(json.dumps({"ForgePixPort": port, "Version": VERSION}).encode(), absender)


def suchen(warten=2.0):
    """ForgePix-Aufnahmeserver im lokalen Netz finden: Liste von (host, port)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(warten)
    gefunden = set()
    try:
        s.sendto(SUCH_TEXT, ("255.255.255.255", SUCH_PORT))
        while True:
            daten, (host, _) = s.recvfrom(1024)
            try:
                gefunden.add((host, int(json.loads(daten)["ForgePixPort"])))
            except (ValueError, KeyError, TypeError):
                continue
    except OSError:
        pass
    finally:
        s.close()
    return sorted(gefunden)


class Fernsteuerung:
    """Der Client: ein ForgePix steuert ein anderes ForgePix am Teleskop."""

    def __init__(self, host, port=STANDARD_PORT, token=None, timeout=30.0):
        self.basis = "http://%s:%d%s/" % (host, int(port), API)
        self.token, self.timeout = token, float(timeout)

    def _anfrage(self, pfad, daten=None, roh=False):
        kopf = {"Content-Type": "application/json"}
        if self.token:
            kopf["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(self.basis + pfad, headers=kopf,
                                     data=None if daten is None else json.dumps(daten).encode("utf-8"),
                                     method="GET" if daten is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as a:
                inhalt = a.read()
        except urllib.error.HTTPError as e:
            try:
                text = json.loads(e.read()).get("fehler")
            except ValueError:
                text = e.reason
            finally:
                e.close()
            raise ServerFehler("ForgePix-Server: %s" % text, e.code) from e
        except (urllib.error.URLError, OSError) as e:
            raise ServerFehler("ForgePix-Server %s nicht erreichbar (%s)" % (self.basis, getattr(e, "reason", e)), 503) from e
        return inhalt if roh else json.loads(inhalt)

    def status(self):
        return self._anfrage("status")

    def geraete_verbinden(self, **cfg):
        return self._anfrage("geraete", cfg)

    def plan_starten(self, **cfg):
        return self._anfrage("plan", cfg)

    def stoppen(self):
        return self._anfrage("stopp", {})

    def aktion(self, name, **angaben):
        return self._anfrage("aktion", dict(angaben, aktion=name))

    def dateien(self, ab=0):
        return self._anfrage("dateien?ab=%d" % int(ab))["dateien"]

    def neue_bilder_holen(self, ordner, ab=0):
        """Neue Aufnahmen in einen lokalen Ordner holen (z. B. zum Live-Stapeln).
        Gibt (Pfade, nächstes ab) zurück."""
        os.makedirs(ordner, exist_ok=True)
        pfade = []
        for d in self.dateien(ab):
            ziel = os.path.join(ordner, d["name"])
            if not os.path.exists(ziel):
                daten = self._anfrage("datei/" + urllib.parse.quote(d["name"]), roh=True)
                zwischen = ziel + ".teil"
                with open(zwischen, "wb") as f:
                    f.write(daten)
                os.replace(zwischen, ziel)          # der Live-Stapler sieht keine halbe Datei
                pfade.append(ziel)
            ab = d["nummer"] + 1
        return pfade, ab
