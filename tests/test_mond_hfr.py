"""Mond als Bedingung, Autofokus bei steigender HFR, und dass beides überall ankommt (29.11.2026).

Mondort nach den Kurzformeln des Astronomical Almanac, gegen astropy (eingebaute Ephemeride) an
200 zufälligen Zeitpunkten 2025–2027: Ort Median 0,085°, 95 % 0,22°; Höhe (mit Parallaxe)
Median 0,05°, 95 % 0,14° — ohne Parallaxe 0,84°; Beleuchtung höchstens 0,002 daneben.

HFR-Auslöser an echten Serien (je 25 Aufnahmen): ASI294 M27 driftet von 1,75 auf 1,95 px und hat
am Ende einen Ausreißer mit 4,15 px; Seestar IC 5146 streut ±10 %. Mit Median aus 3 und 15 %
löst er an beiden echt nie aus, bei künstlicher Unschärfe ab Bild 13 nach Bild 14.
"""
import datetime as dt
import os
import sys
import tempfile
import unittest

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HIER, "..", "core"), os.path.join(HIER, ".."), HIER]

import aufnahme  # noqa: E402
import himmelsrechnung as hr  # noqa: E402

UTC = dt.timezone.utc
ORT = (51.0, 10.0)


class TestMondRechnung(unittest.TestCase):
    # Bezugswerte: astropy 7, eingebaute Ephemeride, Datumsäquinoktium, 51° N 10° O, 200 m
    BEZUG = ((dt.datetime(2026, 11, 24, 22, 0, tzinfo=UTC), 4.2690, 26.258, 60.384, 0.9969),
             (dt.datetime(2026, 12, 3, 3, 0, tzinfo=UTC), 12.1433, -4.467, 16.412, 0.3065))

    def test_gegen_astropy(self):
        for zeit, ra, dec, hoehe, licht in self.BEZUG:
            r, d = hr.mond_radec(zeit)
            self.assertLess(hr.winkelabstand_grad(r, d, ra, dec), 0.4, zeit)
            self.assertLess(abs(hr.mondhoehe_grad(zeit, *ORT) - hoehe), 0.3, zeit)
            self.assertLess(abs(hr.mond_beleuchtung(zeit) - licht), 0.01, zeit)

    def test_parallaxe_zaehlt(self):
        """Gegenprobe: ohne Parallaxe läge die Höhe hier um rund 0,8° daneben."""
        zeit, ra, dec, hoehe, _ = self.BEZUG[1]
        geo = hr.hoehe_grad(*hr.mond_radec(zeit), zeit, *ORT)
        self.assertGreater(abs(geo - hoehe), 0.5)

    def test_winkelabstand(self):
        self.assertAlmostEqual(hr.winkelabstand_grad(0, 0, 6, 0), 90.0, places=6)
        self.assertAlmostEqual(hr.winkelabstand_grad(3, 89.999, 15, 89.999), 0.002, places=3)


class _Kamera:
    def __init__(self, bilder=None):
        self.bilder = list(bilder or [])

    def info(self):
        return {"name": "Nachbau", "pixel_um": 3.76}

    def temperatur(self):
        return None

    def belichten(self, sekunden, licht=True, abbruch=None, typ="Light"):
        if self.bilder:
            return self.bilder.pop(0)
        return np.zeros((32, 32), np.uint16)


def _sterne(sigma, n=40, seed=0, gross=256):
    """Bild mit n Sternen gleicher Unschärfe (uint16)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:gross, 0:gross]
    a = np.full((gross, gross), 1000.0)
    for _ in range(n):
        x, y = rng.uniform(20, gross - 20, 2)
        a += 20000 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sigma ** 2))
    a += rng.normal(0, 20, a.shape)
    return np.clip(a, 0, 65535).astype(np.uint16)


class TestMondBedingung(unittest.TestCase):
    def _lauf(self, **kw):
        return aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(1, 0)], tempfile.mkdtemp(), ort=ORT,
                             log=lambda *a: None, **kw)

    def test_mond_hoch_und_hell_beendet_ziel(self):
        zeit = TestMondRechnung.BEZUG[0][0]                  # Mond 60° hoch, 99,7 % beleuchtet
        ziel = {"name": "M45", "ra_h": 3.79, "dec": 24.1}
        lauf = self._lauf(mond_max_hoehe=30, jetzt=lambda: zeit)
        self.assertIn("Mond zu hoch", lauf._bedingungen(ziel))
        lauf = self._lauf(mond_max_beleuchtung=50, jetzt=lambda: zeit)
        self.assertIn("Mond zu hell", lauf._bedingungen(ziel))
        lauf = self._lauf(mond_min_abstand=30, jetzt=lambda: zeit)
        self.assertIn("Mond zu nah", lauf._bedingungen(ziel))
        fern = {"name": "M13", "ra_h": 16.69, "dec": 36.46}
        self.assertIsNone(self._lauf(mond_min_abstand=30, jetzt=lambda: zeit)._bedingungen(fern))

    def test_untergegangener_mond_stoert_nicht(self):
        start = dt.datetime(2026, 11, 24, 0, 0, tzinfo=UTC)
        unter = next(start + dt.timedelta(minutes=10 * i) for i in range(400)
                     if hr.mondhoehe_grad(start + dt.timedelta(minutes=10 * i), *ORT) < -5)
        lauf = self._lauf(mond_max_hoehe=0, mond_max_beleuchtung=10, jetzt=lambda: unter)
        self.assertIsNone(lauf._bedingungen({"name": "x", "ra_h": 4.27, "dec": 26.3}))

    def test_ohne_standort_abgelehnt(self):
        with self.assertRaises(ValueError):
            aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(1, 0)], tempfile.mkdtemp(), mond_max_hoehe=10)
        with self.assertRaises(ValueError):
            self._lauf(mond_max_beleuchtung=120)


class TestHfrAusloeser(unittest.TestCase):
    def _lauf(self, bilder, prozent=15):
        aufrufe = []
        lauf = aufnahme.Lauf(_Kamera(bilder), [aufnahme.Schritt(len(bilder), 0)], tempfile.mkdtemp(),
                             autofokus=lambda: aufrufe.append(1), af_hfr_anstieg=prozent,
                             log=lambda *a: None)
        return lauf, aufrufe

    def test_unschaerfe_loest_aus_und_steht_im_kopf(self):
        from astropy.io import fits
        bilder = [_sterne(1.5, seed=i) for i in range(6)] + [_sterne(3.0, seed=10 + i) for i in range(5)]
        lauf, aufrufe = self._lauf(bilder)
        dateien = lauf.ausfuehren()
        self.assertEqual(len(dateien), 11)
        self.assertEqual(lauf.autofokus_laeufe, 2)           # Planbeginn + einmal wegen HFR
        self.assertIn("HFR", fits.getheader(dateien[0]))

    def test_einzelner_ausreisser_loest_nicht_aus(self):
        bilder = [_sterne(1.5, seed=i) for i in range(9)]
        bilder[7] = _sterne(4.0, seed=99)                    # ein verwackeltes Bild
        lauf, _ = self._lauf(bilder)
        lauf.ausfuehren()
        self.assertEqual(lauf.autofokus_laeufe, 1)

    def test_ohne_sterne_kein_platzhalter_im_vergleich(self):
        leer = [np.full((256, 256), 1000, np.uint16) for _ in range(8)]
        lauf, _ = self._lauf([_sterne(1.5, seed=i) for i in range(3)] + leer)
        lauf.ausfuehren()
        self.assertEqual(lauf.autofokus_laeufe, 1)
        self.assertEqual(len(lauf._hfr_reihe), 3)            # nur die messbaren

    def test_ohne_autofokus_abgelehnt(self):
        with self.assertRaises(ValueError):
            aufnahme.Lauf(_Kamera(), [aufnahme.Schritt(1, 0)], tempfile.mkdtemp(), af_hfr_anstieg=15)


class TestBisZumServer(unittest.TestCase):
    def test_server_reicht_mond_und_sternverlust_durch(self):
        import threading
        from http.server import ThreadingHTTPServer
        import aufnahmeserver as AS
        import test_alpaca_aufnahme as GERAET
        alpaca = ThreadingHTTPServer(("127.0.0.1", 0), GERAET._Geraet)
        threading.Thread(target=alpaca.serve_forever, daemon=True).start()
        GERAET._Geraet.zustand = {"mit_montierung": True}
        http, station = AS.starten(tempfile.mkdtemp(), port=0, log=lambda *a: None)
        try:
            c = AS.Fernsteuerung("127.0.0.1", http.server_address[1], timeout=10)
            c.geraete_verbinden(protokoll="alpaca", host="127.0.0.1", port=alpaca.server_address[1],
                                geraete={"camera": 0, "telescope": 0})
            vorbei = (dt.datetime.now(UTC) - dt.timedelta(minutes=1)).isoformat()
            c.plan_starten(schritte=[{"anzahl": 1, "belichtung": 0}], ort=list(ORT),
                           mond_max_hoehe=5, mond_min_abstand=40, mond_max_beleuchtung=60,
                           stern_verloren="behalten", ende_utc=vorbei)
            lauf = station.lauf
            self.assertEqual((lauf.mond_max_hoehe, lauf.mond_min_abstand, lauf.mond_max_beleuchtung),
                             (5, 40, 60))
            self.assertEqual(lauf.stern_verloren, "behalten")
        finally:
            http.shutdown(); http.server_close()
            alpaca.shutdown(); alpaca.server_close()


class TestOberflaeche(unittest.TestCase):
    # Parameter des Ablaufplans, die nicht als Einstellung durchgereicht werden — mit Grund
    INTERN = {"self": "", "kamera": "das verbundene Gerät", "plan": "die Plan-Tabelle",
              "ordner": "Zielordner", "log": "Protokoll", "jetzt": "nur für Tests",
              "takt": "Prüftakt, kein Bedienwert", "autofokus": "aus Fokussierer und Kamera gebaut",
              "temperatur": "Temperatur des Fokussierers", "zentrierer": "aus Plate-Solve gebaut",
              "sicherheit": "der verbundene Sicherheitsmonitor", "phd2": "die PHD2-Verbindung",
              "filterrad": "verbundenes Gerät", "montierung": "verbundenes Gerät"}

    def test_jeder_parameter_des_ablaufplans_im_fenster_und_im_server(self):
        """Der Ablaufplan konnte Endzeit und Sternverlust-Verhalten längst; das Fenster bot
        beides nicht an (gefunden 29.11.2026)."""
        import inspect
        namen = [n for n in inspect.signature(aufnahme.Lauf.__init__).parameters if n not in self.INTERN]
        ui = open(os.path.join(HIER, "..", "ui", "aufnahme_dialog.py"), encoding="utf-8").read()
        server = open(os.path.join(HIER, "..", "core", "aufnahmeserver.py"), encoding="utf-8").read()
        # Autofokus-Auslöser heißen im Server-Paket ohne „af_“ (autofokus={"minuten": …})
        fehlt_ui = [n for n in namen if '"%s"' % n not in ui and "%s=" % n not in ui]
        fehlt_server = [n for n in namen if "%s=" % n not in server]
        self.assertEqual(fehlt_ui, [], "im Fenster nicht einstellbar")
        self.assertEqual(fehlt_server, [], "vom Server nicht durchgereicht")

    def test_jede_server_aktion_hat_einen_knopf(self):
        import aufnahmeserver as AS
        text = open(os.path.join(HIER, "..", "ui", "aufnahme_dialog.py"), encoding="utf-8").read()
        fehlt = [n for n in AS.Aufnahmestation._AKTIONEN if '"%s"' % n not in text]
        self.assertEqual(fehlt, [])

    def test_naechste_ortszeit(self):
        from ui.aufnahme_dialog import _naechste_ortszeit_utc
        abends = dt.datetime(2026, 11, 29, 21, 0)
        z = _naechste_ortszeit_utc(5, 0, jetzt=abends)
        self.assertEqual(z.astimezone().replace(tzinfo=None), dt.datetime(2026, 11, 30, 5, 0))
        z = _naechste_ortszeit_utc(23, 30, jetzt=abends)
        self.assertEqual(z.astimezone().replace(tzinfo=None), dt.datetime(2026, 11, 29, 23, 30))

    def test_automatik_liefert_mond_ende_hfr(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from ui.aufnahme_dialog import AufnahmeDialog
        d = AufnahmeDialog()
        self.assertNotIn("mond_max_hoehe", d._automatik())
        d.m_hoehe.setValue(0); d.m_licht.setValue(40); d.af_hfr.setValue(15)
        d.b_ende_an.setChecked(True); d.g_verloren.setCurrentIndex(1)
        a = d._automatik()
        self.assertEqual((a["mond_max_hoehe"], a["mond_max_beleuchtung"], a["af_hfr_anstieg"]), (0, 40, 15.0))
        self.assertNotIn("mond_min_abstand", a)
        self.assertIn("ort", a)
        self.assertEqual(a["stern_verloren"], "behalten")
        self.assertIsNotNone(a["ende_utc"].tzinfo)
        d.close()


if __name__ == "__main__":
    unittest.main()
