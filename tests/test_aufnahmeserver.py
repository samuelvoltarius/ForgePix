"""ForgePix als Aufnahme-Server am Teleskop und ein zweites ForgePix als Client (29.11.2026).

Kette im Test: Client (Fernsteuerung) → HTTP → Server (Aufnahmestation) → Alpaca → nachgebaute
Kamera und Montierung (aus test_alpaca_aufnahme). Festgehalten wird:
* ohne Token kein Zugriff; im Netz (nicht 127.0.0.1) startet der Server nur MIT Token,
* ein Plan läuft am Server durch, die Bilder kommen beim Client an (ohne halbe Dateien),
* Dateinamen mit Pfadanteilen werden abgewiesen, unbekannte Aktionen auch.
"""
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HIER, "..", "core"), HIER]

import aufnahmeserver as AS  # noqa: E402
import test_alpaca_aufnahme as GERAET  # noqa: E402

TOKEN = "geheim-und-lang-genug"


class TestAufnahmeServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.alpaca = ThreadingHTTPServer(("127.0.0.1", 0), GERAET._Geraet)
        threading.Thread(target=cls.alpaca.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.alpaca.shutdown(); cls.alpaca.server_close()

    def setUp(self):
        GERAET._Geraet.zustand = {"mit_montierung": True}
        self.d = tempfile.mkdtemp()
        self.http, self.station = AS.starten(os.path.join(self.d, "server"), port=0, token=TOKEN,
                                             log=lambda *a: None)
        self.port = self.http.server_address[1]
        self.c = AS.Fernsteuerung("127.0.0.1", self.port, token=TOKEN, timeout=10)

    def tearDown(self):
        self.http.shutdown(); self.http.server_close()
        shutil.rmtree(self.d, ignore_errors=True)

    def _verbinden(self):
        return self.c.geraete_verbinden(protokoll="alpaca", host="127.0.0.1",
                                        port=self.alpaca.server_address[1],
                                        geraete={"camera": 0, "telescope": 0})

    def test_ohne_oder_mit_falschem_token_abgewiesen(self):
        for t in (None, "falsch-falsch-falsch"):
            with self.assertRaises(AS.ServerFehler) as e:
                AS.Fernsteuerung("127.0.0.1", self.port, token=t).status()
            self.assertEqual(e.exception.status, 401)

    def test_im_netz_nur_mit_token(self):
        with self.assertRaises(AS.ServerFehler):
            AS.starten(self.d, host="0.0.0.0", port=0, token=None, log=lambda *a: None)
        with self.assertRaises(AS.ServerFehler):
            AS.starten(self.d, host="0.0.0.0", port=0, token="kurz", log=lambda *a: None)

    def test_plan_am_server_bilder_beim_client(self):
        self.assertEqual(self._verbinden()["geraete"], ["camera", "telescope"])
        self.assertEqual(self.c.plan_starten(schritte=[{"anzahl": 3, "belichtung": 0}],
                                             unterordner="M27")["gesamt"], 3)
        ende = time.monotonic() + 20
        while self.c.status()["laeuft"]:
            self.assertLess(time.monotonic(), ende, "Plan hängt")
            time.sleep(0.05)
        s = self.c.status()
        self.assertIsNone(s["fehler"], s["meldungen"][-3:])
        self.assertEqual(s["fertig"], 3)
        lokal = os.path.join(self.d, "client")
        pfade, ab = self.c.neue_bilder_holen(lokal)
        self.assertEqual((len(pfade), ab), (3, 3))
        from astropy.io import fits
        self.assertEqual(fits.getdata(pfade[0]).shape, (GERAET.HOEHE, GERAET.BREITE))
        self.assertEqual(self.c.neue_bilder_holen(lokal, ab)[0], [])     # nichts doppelt
        self.assertFalse([f for f in os.listdir(lokal) if f.endswith(".teil")])

    def test_dateiname_mit_pfad_abgewiesen(self):
        for name in ("../geheim.fits", "..%2F..%2Fx.fits", "x.txt"):
            with self.assertRaises(AS.ServerFehler) as e:
                self.c._anfrage("datei/" + name, roh=True)
            self.assertEqual(e.exception.status, 404)

    def test_aktionen(self):
        self._verbinden()
        self.c.aktion("parken")
        self.assertTrue(GERAET._Geraet.zustand.get("geparkt"))
        with self.assertRaises(AS.ServerFehler) as e:
            self.c.aktion("rm_rf")
        self.assertEqual(e.exception.status, 400)
        with self.assertRaises(AS.ServerFehler) as e:
            self.c.aktion("drehen", winkel=10)       # kein Rotator verbunden
        self.assertEqual(e.exception.status, 409)

    def test_reiter_in_der_oberflaeche_steuert_den_server(self):
        """Der Reiter „ForgePix am Teleskop“: Geräte dort verbinden, Plan aus der Tabelle des
        ersten Reiters dort starten, Bilder in einen lokalen Ordner holen."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from ui.aufnahme_dialog import AufnahmeDialog
        d = AufnahmeDialog()

        def warten():
            ende = time.monotonic() + 20
            while d._worker is not None and d._worker.isRunning():
                app.processEvents(); time.sleep(0.02)
                self.assertLess(time.monotonic(), ende)
            app.processEvents()
        d.s_port.setValue(self.port); d.s_token.setText(TOKEN)
        d.s_ghost.setText("127.0.0.1"); d.s_gport.setValue(self.alpaca.server_address[1])
        d.s_wahl.setText("camera=0, telescope=0")
        d._fern_befehl("geraete"); warten()
        d.plan.cellWidget(0, 0).setValue(2); d.plan.cellWidget(0, 1).setValue(0)
        d._fern_befehl("plan"); warten()
        ende = time.monotonic() + 20
        while self.c.status()["laeuft"]:
            self.assertLess(time.monotonic(), ende); time.sleep(0.05)
        d.s_ordner.setText(os.path.join(self.d, "ui_client"))
        d._fern_abholen(); warten()
        self.assertEqual(len(os.listdir(os.path.join(self.d, "ui_client"))), 2)
        d._fern_befehl("status"); warten()
        self.assertIn("2", d.s_status.text())
        d.close()

    def test_plan_ohne_kamera(self):
        with self.assertRaises(AS.ServerFehler) as e:
            self.c.plan_starten(schritte=[{"anzahl": 1, "belichtung": 0}])
        self.assertEqual(e.exception.status, 409)


if __name__ == "__main__":
    unittest.main()
