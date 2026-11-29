"""Aufnahme-Erweiterungen vom 29.11.2026 — gegen nachgebaute Geräte, nach den veröffentlichten
Beschreibungen (ASCOM Alpaca, PHD2-Ereignisserver).

Was festgehalten wird:
* Kamera: kühlen wartet auf die Zieltemperatur; Gain/Offset außerhalb der Kameragrenzen sind
  ein Fehler (nicht still auf die Grenze gesetzt); Binning setzt auch den Bildausschnitt neu.
* Neue Geräte: Rotator, Sicherheitsmonitor, Abdeckung/Flat-Leuchtfeld, Kuppel, Entparken.
* PHD2: Pause/Weiter, Profil wählen, Sternverlust erkennen, Führungsfehler (RMS).
* Ablaufplan: Autofokus nach Lights und Filterwechsel mit pausierter Führung, Wiederholen nach
  Sternverlust, GUIDRMS im FITS-Kopf, Endzeit/Mindesthöhe/Dämmerung, Sicherheitsmonitor.
* Himmelsrechnung gegen bekannte Werte.
"""
import datetime as dt
import json
import os
import shutil
import socketserver
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "core"))

import alpaca  # noqa: E402
import aufnahme  # noqa: E402
import himmelsrechnung as hr  # noqa: E402
import phd2  # noqa: E402

UTC = dt.timezone.utc


# ------------------------------------------------------------------ Alpaca-Nachbau ------
class _Alpaca(BaseHTTPRequestHandler):
    z = {}

    def log_message(self, *a):
        pass

    def _antwort(self, wert=None, fehler=0, text=""):
        daten = json.dumps({"Value": wert, "ClientTransactionID": 1, "ServerTransactionID": 1,
                            "ErrorNumber": fehler, "ErrorMessage": text}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.end_headers(); self.wfile.write(daten)

    def do_GET(self):
        z = self.z
        teile = urlparse(self.path).path.strip("/").split("/")
        typ, m = teile[2], teile[4]
        if (typ, m) == ("camera", "ccdtemperature"):
            # nähert sich bei jedem Lesen der Solltemperatur
            if z.get("kuehler") and z.get("soll") is not None:
                z["temp"] += max(-5.0, min(5.0, z["soll"] - z["temp"]))
            return self._antwort(z["temp"])
        werte = {("camera", "cansetccdtemperature"): z.get("kann_kuehlen", True),
                 ("camera", "gainmin"): 0, ("camera", "gainmax"): 570,
                 ("camera", "offsetmin"): 0, ("camera", "offsetmax"): 80,
                 ("camera", "gain"): z.get("gain", 0), ("camera", "offset"): z.get("offset", 0),
                 ("camera", "maxbinx"): 4, ("camera", "cameraxsize"): 4144, ("camera", "cameraysize"): 2822,
                 ("rotator", "position"): z.get("rot", 0.0), ("rotator", "ismoving"): False,
                 ("safetymonitor", "issafe"): z.get("sicher", True),
                 ("covercalibrator", "coverstate"): z.get("kappe", 1),
                 ("covercalibrator", "maxbrightness"): 255,
                 ("dome", "shutterstatus"): z.get("spalt", 1), ("dome", "slewing"): False,
                 ("dome", "azimuth"): z.get("az", 0.0),
                 ("telescope", "atpark"): z.get("geparkt", False)}
        if (typ, m) not in werte:
            return self._antwort(None, alpaca.NICHT_UMGESETZT, "nicht da")
        return self._antwort(werte[(typ, m)])

    def do_PUT(self):
        laenge = int(self.headers.get("Content-Length", 0))
        f = {k: v[0] for k, v in parse_qs(self.rfile.read(laenge).decode()).items()}
        teile = urlparse(self.path).path.strip("/").split("/")
        typ, m = teile[2], teile[4]
        z = self.z
        z.setdefault("puts", []).append((typ, m, f))
        if (typ, m) == ("camera", "cooleron"):
            z["kuehler"] = f["CoolerOn"] == "True"
        elif (typ, m) == ("camera", "setccdtemperature"):
            z["soll"] = float(f["SetCCDTemperature"])
        elif (typ, m) in (("camera", "gain"), ("camera", "offset")):
            z[m] = int(f[m.capitalize()])
        elif (typ, m) == ("rotator", "moveabsolute"):
            z["rot"] = float(f["Position"])
        elif (typ, m) == ("covercalibrator", "opencover"):
            z["kappe"] = 3
        elif (typ, m) == ("covercalibrator", "closecover"):
            z["kappe"] = 1
        elif (typ, m) == ("dome", "openshutter"):
            z["spalt"] = 0
        elif (typ, m) == ("dome", "closeshutter"):
            z["spalt"] = 1
        elif (typ, m) == ("dome", "slewtoazimuth"):
            z["az"] = float(f["Azimuth"])
        elif (typ, m) == ("telescope", "park"):
            z["geparkt"] = True
        elif (typ, m) == ("telescope", "unpark"):
            z["geparkt"] = False
        return self._antwort()


class TestAlpacaGeraete(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), _Alpaca)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.s = alpaca.Server("127.0.0.1", cls.http.server_address[1], timeout=5)

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown(); cls.http.server_close()

    def setUp(self):
        _Alpaca.z = {"temp": 20.0}

    def test_kuehlen_wartet_auf_ziel(self):
        k = alpaca.Kamera(self.s)
        self.assertAlmostEqual(k.kuehlen(-10, takt=0.01), -10.0, delta=1.0)
        self.assertTrue(_Alpaca.z["kuehler"])

    def test_ohne_kuehlung_klare_meldung(self):
        _Alpaca.z["kann_kuehlen"] = False
        with self.assertRaises(alpaca.AlpacaFehler):
            alpaca.Kamera(self.s).kuehlen(-10, takt=0.01)

    def test_gain_grenzen_nicht_still(self):
        k = alpaca.Kamera(self.s)
        self.assertEqual(k.gain_setzen(120), 120)
        with self.assertRaises(alpaca.AlpacaFehler):
            k.gain_setzen(600)
        self.assertEqual(_Alpaca.z["gain"], 120)             # nicht auf 570 gesetzt

    def test_binning_setzt_ausschnitt(self):
        alpaca.Kamera(self.s).binning_setzen(2)
        puts = {(t, m): f for t, m, f in _Alpaca.z["puts"]}
        self.assertEqual(puts[("camera", "binx")]["BinX"], "2")
        self.assertEqual(puts[("camera", "numx")]["NumX"], "2072")
        with self.assertRaises(alpaca.AlpacaFehler):
            alpaca.Kamera(self.s).binning_setzen(8)

    def test_neue_geraete(self):
        self.assertAlmostEqual(alpaca.Rotator(self.s).drehen(370), 10.0)
        self.assertTrue(alpaca.Sicherheit(self.s).sicher())
        a = alpaca.Abdeckung(self.s)
        self.assertEqual(a.oeffnen(), "offen"); self.assertEqual(a.schliessen(), "zu")
        self.assertEqual(a.licht_an(100), 100)
        with self.assertRaises(alpaca.AlpacaFehler):
            a.licht_an(300)
        kp = alpaca.Kuppel(self.s)
        self.assertEqual(kp.oeffnen(), "offen")
        self.assertAlmostEqual(kp.azimut(400), 40.0)
        m = alpaca.Montierung(self.s)
        self.assertTrue(m.parken()); self.assertTrue(m.entparken())
        with self.assertRaises(alpaca.AlpacaFehler):
            m.nachfuehrrate("schnell")


# ------------------------------------------------------------------ PHD2-Nachbau --------
class _Phd2(socketserver.StreamRequestHandler):
    profile = [{"id": 1, "name": "Simulator"}, {"id": 2, "name": "Garten"}]
    zustand = {}

    def schicken(self, obj):
        self.wfile.write((json.dumps(obj) + "\r\n").encode()); self.wfile.flush()

    def handle(self):
        z = self.zustand
        self.schicken({"Event": "AppState", "State": "Guiding"})
        for zeile in self.rfile:
            n = json.loads(zeile.decode())
            m, i, p = n["method"], n["id"], n.get("params")
            z.setdefault("aufrufe", []).append((m, p))
            if m == "set_paused":
                self.schicken({"jsonrpc": "2.0", "result": 0, "id": i})
                self.schicken({"Event": "AppState", "State": "Paused" if p[0] else "Guiding"})
            elif m == "get_app_state":
                self.schicken({"jsonrpc": "2.0", "result": "Guiding", "id": i})
            elif m == "get_profiles":
                self.schicken({"jsonrpc": "2.0", "result": self.profile, "id": i})
            elif m == "get_connected":
                self.schicken({"jsonrpc": "2.0", "result": z.get("verbunden", False), "id": i})
            elif m == "set_connected":
                z["verbunden"] = bool(p[0])
                self.schicken({"jsonrpc": "2.0", "result": 0, "id": i})
            elif m == "set_profile":
                z["profil"] = p[0]
                self.schicken({"jsonrpc": "2.0", "result": 0, "id": i})
            elif m == "test_ereignisse":       # nur für den Test: Ereignisse einspielen
                for e in p:
                    self.schicken(e)
                self.schicken({"jsonrpc": "2.0", "result": 0, "id": i})


class _Tcp(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class TestPhd2Robust(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tcp = _Tcp(("127.0.0.1", 0), _Phd2)
        threading.Thread(target=cls.tcp.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.tcp.shutdown(); cls.tcp.server_close()

    def setUp(self):
        _Phd2.zustand = {}
        self.p = phd2.Phd2("127.0.0.1", self.tcp.server_address[1], timeout=5)

    def tearDown(self):
        self.p.schliessen()

    def test_pause_und_weiter(self):
        self.p.pausieren()
        self.assertEqual(self.p.fortsetzen(10), True)
        self.assertEqual([a for a in _Phd2.zustand["aufrufe"] if a[0] == "set_paused"],
                         [("set_paused", [True, "full"]), ("set_paused", [False])])

    def test_profil_und_geraete(self):
        self.assertTrue(self.p.geraete_verbinden("Garten"))
        self.assertEqual(_Phd2.zustand["profil"], 2)
        with self.assertRaises(phd2.Phd2Fehler):
            self.p.geraete_verbinden("Mond")

    def test_sternverlust_und_abweichung(self):
        ab = self.p.ereignis_stand
        self.p.aufrufen("test_ereignisse", [
            {"Event": "GuideStep", "RADistanceRaw": 0.3, "DECDistanceRaw": -0.4},
            {"Event": "GuideStep", "RADistanceRaw": -0.3, "DECDistanceRaw": 0.4}])
        a = self.p.abweichung_seit(ab)
        self.assertAlmostEqual(a["gesamt"], 0.5, places=6)
        self.assertFalse(self.p.stern_verloren_seit(ab))
        self.p.aufrufen("test_ereignisse", [{"Event": "StarLost", "Frame": 7}])
        self.assertTrue(self.p.stern_verloren_seit(ab))


# ------------------------------------------------------------------ Ablaufplan ----------
class _Kamera:
    def __init__(self):
        self.belichtungen = 0

    def info(self):
        return {"name": "Sim"}

    def temperatur(self):
        return -10.0

    def belichten(self, dauer, **_):
        self.belichtungen += 1
        return np.zeros((4, 6), np.uint16)


class _Filterrad:
    def wechseln(self, ziel):
        return ziel


class _FakePhd2:
    """Ohne Socket: zählt Pause/Weiter, spielt bei Belichtung n einen Sternverlust ein."""
    def __init__(self, verlust_bei=None, zustaende=None):
        self.ereignisse, self.protokoll, self.verlust_bei, self.n = [], [], verlust_bei, 0
        self.zustaende = list(zustaende or [])     # Zustände, die zustand() nacheinander meldet
        self.app_state = "Guiding"

    def zustand(self):
        if self.zustaende:
            self.app_state = self.zustaende.pop(0)
        return self.app_state

    @property
    def ereignis_stand(self):
        self.n += 1
        if self.n == self.verlust_bei:
            self.ereignisse.append({"Event": "StarLost"})
        self.ereignisse.append({"Event": "GuideStep", "RADistanceRaw": 0.3, "DECDistanceRaw": 0.4})
        return len(self.ereignisse) - (2 if self.n == self.verlust_bei else 1)

    stern_verloren_seit = phd2.Phd2.stern_verloren_seit
    abweichung_seit = phd2.Phd2.abweichung_seit

    def __getattr__(self, name):
        if name == "_zustand":
            return threading.Condition()
        if name in ("pausieren", "fortsetzen", "stoppen", "guiding_starten", "warten_auf_fuehrung", "dithern"):
            return lambda *a, **k: self.protokoll.append(name) or True
        raise AttributeError(name)


class _Montierung:
    def __init__(self):
        self.protokoll = []

    def position(self):
        return (5.0, 40.0)

    def parken(self):
        self.protokoll.append("parken")

    def entparken(self):
        self.protokoll.append("entparken")


class TestAblaufplanErweitert(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _lauf(self, plan, **kw):
        return aufnahme.Lauf(_Kamera(), plan, self.d, log=lambda *a: None, takt=0.01, **kw)

    def test_autofokus_nach_lights_und_filter_mit_pause(self):
        af = []
        p = _FakePhd2()
        lauf = self._lauf([aufnahme.Schritt(5, 0, filter="L"), aufnahme.Schritt(2, 0, filter="R")],
                          filterrad=_Filterrad(), phd2=p, autofokus=lambda: af.append(1),
                          af_alle_lights=3, af_filterwechsel=True)
        lauf.ausfuehren()
        # Planbeginn, nach 3 Lights, Filterwechsel L→R
        self.assertEqual(lauf.autofokus_laeufe, 3)
        self.assertEqual(p.protokoll.count("pausieren"), 3)
        self.assertEqual(p.protokoll.count("fortsetzen"), 3)

    def test_unruhe_beim_dithern_bricht_nicht_ab(self):
        """Gemessen am echten PHD2: Einschwing-Timeout. Die Nacht läuft weiter, gemeldet."""
        p = _FakePhd2()

        def unruhig(*a, **k):
            raise phd2.Phd2Unruhig("timed-out waiting for guider to settle")
        p.__dict__["dithern"] = unruhig
        meldungen = []
        lauf = aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(3, 0)], self.d, phd2=p, dither_alle=1,
                             log=meldungen.append)
        self.assertEqual(len(lauf.ausfuehren()), 3)
        self.assertEqual(lauf.unruhig, 2)
        self.assertTrue(any("weiter" in m for m in meldungen))

    def test_lostlock_beim_dithern_bricht_nicht_ab(self):
        """Gemessen am echten PHD2 2.6.14: zwischen zwei Aufnahmen „LostLock“. Dithern wurde
        abgelehnt und beendete den ganzen Plan. Jetzt: auf die Führung warten, sonst neu starten."""
        p = _FakePhd2(zustaende=["LostLock"])
        meldungen = []
        lauf = aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(3, 0)], self.d, phd2=p, dither_alle=1,
                             log=meldungen.append)
        self.assertEqual(len(lauf.ausfuehren()), 3)
        self.assertIn("warten_auf_fuehrung", p.protokoll)
        self.assertEqual(p.protokoll.count("dithern"), 2)
        self.assertTrue(any("LostLock" in m for m in meldungen))

    def test_fuehrung_kommt_nicht_wieder_dithern_ausgelassen(self):
        """Findet PHD2 weder von selbst zurück noch per Neustart, wird das Dithern ausgelassen —
        gemeldet und gezählt, aber die Aufnahmen laufen weiter."""
        p = _FakePhd2(zustaende=["LostLock", "LostLock"])

        def scheitert(*a, **k):
            raise phd2.Phd2Fehler("PHD2 führt nicht wieder")
        p.__dict__["warten_auf_fuehrung"] = scheitert
        p.__dict__["guiding_starten"] = scheitert
        meldungen = []
        lauf = aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(3, 0)], self.d, phd2=p, dither_alle=1,
                             log=meldungen.append)
        self.assertEqual(len(lauf.ausfuehren()), 3)
        self.assertEqual(lauf.dither_ausgelassen, 2)
        self.assertTrue(any("ausgelassen" in m for m in meldungen))

    def test_ausloeser_ohne_autofokus_abgelehnt(self):
        with self.assertRaises(ValueError):
            self._lauf([aufnahme.Schritt(1, 0)], af_alle_lights=2)

    def test_sternverlust_wiederholt_aufnahme_und_rms_im_kopf(self):
        from astropy.io import fits
        p = _FakePhd2(verlust_bei=2)
        lauf = self._lauf([aufnahme.Schritt(3, 0)], phd2=p)
        dateien = lauf.ausfuehren()
        self.assertEqual(len(dateien), 3)
        self.assertEqual(lauf.wiederholt, 1)
        self.assertAlmostEqual(fits.getheader(dateien[0])["GUIDRMS"], 0.5, places=3)

    def test_endzeit_beendet(self):
        jetzt = dt.datetime(2026, 11, 29, 23, 0, tzinfo=UTC)
        lauf = self._lauf([aufnahme.Schritt(3, 0)], ende_utc=jetzt - dt.timedelta(minutes=1),
                          jetzt=lambda: jetzt)
        self.assertEqual(lauf.ausfuehren(), [])

    def test_mindesthoehe_und_daemmerung(self):
        mittag = dt.datetime(2026, 6, 21, 12, 0, tzinfo=UTC)    # Sonne hoch über Mitteleuropa
        lauf = self._lauf([aufnahme.Schritt(2, 0)], ort=(50.0, 8.0), daemmerung="astronomisch",
                          jetzt=lambda: mittag)
        self.assertEqual(lauf.ausfuehren(), [])
        nacht = dt.datetime(2026, 12, 21, 23, 0, tzinfo=UTC)
        tief = {"name": "tief", "ra_h": 12.0, "dec": -60.0}       # von 50° Nord nie hoch
        lauf = aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(2, 0)], self.d, montierung=type(
            "M", (), {"schwenken": lambda s, *a: None, "position": lambda s: (12.0, -60.0)})(),
            ziele=[tief], ort=(50.0, 8.0), min_hoehe=20, jetzt=lambda: nacht, log=lambda *a: None)
        self.assertEqual(lauf.ausfuehren(), [])

    def test_sicherheitsmonitor_parkt_und_macht_weiter(self):
        zustaende = iter([False, False, True] + [True] * 10)
        m = _Montierung()
        lauf = self._lauf([aufnahme.Schritt(2, 0)], montierung=m, sicherheit=lambda: next(zustaende))
        self.assertEqual(len(lauf.ausfuehren()), 2)
        self.assertEqual(m.protokoll, ["parken", "entparken"])
        self.assertEqual(lauf.unsicher_pausen, 1)


class TestHimmelsrechnung(unittest.TestCase):
    def test_sternzeit_j2000(self):
        self.assertAlmostEqual(hr.sternzeit_h(dt.datetime(2000, 1, 1, 12, tzinfo=UTC), 0.0),
                               18.697374558, places=6)

    def test_polarstern_steht_auf_breitenhoehe(self):
        for stunde in range(0, 24, 6):
            h = hr.hoehe_grad(2.5303, 89.2641, dt.datetime(2026, 11, 29, stunde, tzinfo=UTC), 50.0, 8.0)
            self.assertAlmostEqual(h, 50.0, delta=0.8)

    def test_sonne_mittags_hoch_nachts_tief(self):
        self.assertGreater(hr.sonnenhoehe_grad(dt.datetime(2026, 6, 21, 11, 30, tzinfo=UTC), 50.0, 8.0), 60)
        self.assertLess(hr.sonnenhoehe_grad(dt.datetime(2026, 12, 21, 23, 30, tzinfo=UTC), 50.0, 8.0), -50)

    def test_zeit_ohne_zone_abgelehnt(self):
        with self.assertRaises(ValueError):
            hr.sonnenhoehe_grad(dt.datetime(2026, 1, 1), 50, 8)


if __name__ == "__main__":
    unittest.main()
