"""Die neuen Verbindungen am echten Hauptfenster, nicht nur als Text.

29.11.2026: Regler in „Weitere Einstellungen“ müssen in den Argumenten des Laufs ankommen, der
GraXpert-Pfad muss weitergegeben werden (er wurde gesammelt und gespeichert, aber nie benutzt),
die neuen Fenster müssen sich bauen lassen, und „Server starten“ muss einen Server liefern, mit
dem der Client-Teil desselben Fensters spricht.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.gui_support import stilles_hauptfenster  # noqa: E402

APP = QApplication.instance() or QApplication([])


class TestHauptfenster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ui.main_window import MainWindow
        with stilles_hauptfenster():
            cls.f = MainWindow()

    @classmethod
    def tearDownClass(cls):
        cls.f.close()

    def _astro_args(self):
        d = tempfile.mkdtemp(prefix="fp_gui_")
        self.f.in_edit.setText(d)
        self.f.astro_group.setChecked(True)
        return self.f._build_args(auto=True)

    def test_unberuehrt_wie_vorher(self):
        args = self._astro_args()
        for schalter in ("--astro-bg-faktor", "--no-autocrop", "--ki-aus", "--upscale"):
            self.assertNotIn(schalter, args)

    def test_verstellt_kommt_an(self):
        self.f.weitere_astro.widgets["--astro-bg-faktor"].setValue(2.5)
        self.f.weitere_astro.widgets["--autocrop"].setChecked(False)
        self.f.weitere_allgemein.widgets["--upscale"].setChecked(True)
        self.f.graxpert_path.setText(r"C:\Programme\GraXpert\GraXpert.exe")
        try:
            args = self._astro_args()
            i = args.index("--astro-bg-faktor")
            self.assertEqual(args[i + 1], "2.5")
            self.assertIn("--no-autocrop", args)
            self.assertIn("--upscale", args)
            self.assertEqual(args[args.index("--graxpert-path") + 1], r"C:\Programme\GraXpert\GraXpert.exe")
        finally:
            self.f.weitere_astro.widgets["--astro-bg-faktor"].setValue(1.6)
            self.f.weitere_astro.widgets["--autocrop"].setChecked(True)
            self.f.weitere_allgemein.widgets["--upscale"].setChecked(False)
            self.f.graxpert_path.setText("")

    def test_einstellungen_enthalten_weitere(self):
        karte = self.f._settings_map()
        self.assertIn("weiter_astro-bg-faktor", karte)
        self.assertIn("weiter_ram-budget-gb", karte)
        setzen, lesen = karte["weiter_autocrop"]
        setzen("0")
        self.assertEqual(lesen(), 0)
        setzen("true")
        self.assertEqual(lesen(), 1)

    def test_menue_hat_siril_skript(self):
        texte = [a.text() for m in self.f.menuBar().actions() if m.menu()
                 for a in m.menu().actions()]
        self.assertTrue(any("Siril" in t and "Skript" in t for t in texte), texte)


class TestFenster(unittest.TestCase):
    def test_lucky_argumente(self):
        from ui.werkzeuge_dialog import LuckyDialog
        d = LuckyDialog()
        video = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False); video.close()
        d.video.setText(video.name)
        d.optionen.widgets["--lucky-keep"].setValue(15)
        args = d.argumente()
        self.assertIn("--lucky", args)
        self.assertEqual(args[args.index("--lucky-keep") + 1], "15")

    def test_lichtkurve_beobachter_und_katalog(self):
        from ui.werkzeuge_dialog import LichtkurveDialog
        d = LichtkurveDialog()
        d.ordner.setText(tempfile.mkdtemp())
        d.stern.setText("1,2"); d.vergleich.setText("3,4")
        d.aavso.setText("SS Cyg"); d.beobachter.setText("XYZ"); d.katalog.setText("11,5")
        args = d.argumente()
        self.assertEqual(args[args.index("--beobachter") + 1], "XYZ")
        self.assertEqual(args[args.index("--katalog-mag") + 1], "11.5")
        d.katalog.setText("hell")
        with self.assertRaises(ValueError):
            d.argumente()

    def test_siril_skript_fenster(self):
        from ui.werkzeuge_dialog import SirilSkriptDialog
        d = SirilSkriptDialog()
        if not d.skripte:
            self.skipTest("Siril ist hier nicht installiert")
        d.wahl.setCurrentIndex(d.wahl.findData("OSC_Preprocessing"))
        with self.assertRaisesRegex(ValueError, "darks"):
            d.felder["lights"][0].setText("L")
            d.argumente()
        for u in ("darks", "flats", "biases"):
            d.felder[u][0].setText(u.upper())
        args = d.argumente()
        self.assertEqual(args[args.index("--siril-skript") + 1], "OSC_Preprocessing")
        self.assertEqual(args[args.index("--flat") + 1], "FLATS")
        # RGB_Composition braucht keine Unterordner, sondern drei Bilder
        d.wahl.setCurrentIndex(d.wahl.findData("RGB_Composition"))
        self.assertTrue(d.felder["bilder"][1].isVisibleTo(d))
        self.assertFalse(d.felder["darks"][1].isVisibleTo(d))


class TestServerKnopf(unittest.TestCase):
    def test_server_starten_und_client_spricht_mit_ihm(self):
        import aufnahmeserver
        from ui import aufnahme_dialog as ad
        ordner = tempfile.mkdtemp(prefix="fp_srv_")
        ad._SERVER = ad._server_prozess(ordner, "127.0.0.1", 0, None)
        try:
            self.assertIn("läuft", ad._server_zustand())
            status = aufnahmeserver.Fernsteuerung("127.0.0.1", ad._SERVER["port"]).status()
            self.assertIs(status["laeuft"], False)                 # Server da, noch kein Plan
            self.assertEqual(status["version"], aufnahmeserver.VERSION)
        finally:
            ad._server_beenden()
        self.assertIn("Kein Server", ad._server_zustand())

    def test_im_netz_ohne_token_startet_nicht(self):
        from ui import aufnahme_dialog as ad
        with self.assertRaisesRegex(RuntimeError, "Token"):
            ad._server_prozess(tempfile.mkdtemp(prefix="fp_srv_"), "0.0.0.0", 0, None)


if __name__ == "__main__":
    unittest.main()
