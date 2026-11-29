"""Brücke zu Sirils Python-Skripten: nie hängen, nie ein unverändertes Bild als Ergebnis.

Gemessen an Siril 1.4.2 (29.11.2026), drei Fehler derselben Form — es lief und sah gut aus:
* AutoBGE ohne Argument öffnete seine Qt-Oberfläche unter siril-cli und wartete 30 Minuten.
* Mit Argument scheiterte es an `undo_save_state` (headless nicht unterstützt), Siril meldete
  „Script-Ausführung erfolgreich“, und zurück kam das Eingabebild.
* Und das auf dem Kopf: ein geladenes TIFF kam als FITS gespiegelt zurück.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import siril_pyscript  # noqa: E402


class TestKommandozeile(unittest.TestCase):
    def test_reine_oberflaeche(self):
        self.assertEqual(siril_pyscript.kommandozeile("import sirilpy\napp.exec()"), "nein")

    def test_nur_mit_argumenten(self):
        text = "if siril.is_cli() and len(sys.argv) > 1:\n    parser = argparse.ArgumentParser()"
        self.assertEqual(siril_pyscript.kommandozeile(text), "mit_argumenten")

    def test_immer(self):
        self.assertEqual(siril_pyscript.kommandozeile("if siril.is_cli():\n    laufen()"), "ja")


class TestLauf(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="fp_pyscript_")
        self.skript = os.path.join(self.d, "Probe.py")
        with open(self.skript, "w", encoding="utf-8") as fh:
            fh.write("import sirilpy\nif siril.is_cli() and len(sys.argv) > 1:\n    pass\n")
        rng = np.random.default_rng(3)
        self.bild = rng.uniform(0.1, 0.9, (40, 60, 3)).astype(np.float32)
        self.bild[:20] *= 0.3                       # oben dunkler: Spiegelung wäre sichtbar
        self.patches = [mock.patch.object(siril_pyscript.siril_engine, "find_siril",
                                          lambda *a: "siril-cli"),
                        mock.patch.object(siril_pyscript, "find_script", lambda n: self.skript)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def _siril(self, veraendern, protokoll="log: Script-Ausführung erfolgreich."):
        """Spielt siril-cli: liest in.tif, schreibt out.tif (wie `savetif out`)."""
        def lauf(cmd, **kw):
            self.assertIs(kw.get("stdin"), subprocess.DEVNULL)
            ein = cv2.imread(os.path.join(self.d, "_forgepix_tmp", "in.tif"), cv2.IMREAD_UNCHANGED)
            cv2.imwrite(os.path.join(self.d, "_forgepix_tmp", "out.tif"), veraendern(ein))
            return subprocess.CompletedProcess(cmd, 0, protokoll, "")
        return mock.patch.object(siril_pyscript.subprocess, "run", lauf)

    def test_ohne_argument_abgelehnt_statt_haengen(self):
        with self.assertRaisesRegex(RuntimeError, "mindestens einem"):
            siril_pyscript.run(self.bild, "Probe.py", log=lambda *a: None)

    def test_oberflaechen_skript_abgelehnt(self):
        with open(self.skript, "w", encoding="utf-8") as fh:
            fh.write("import sirilpy\napp.exec()\n")
        with self.assertRaisesRegex(RuntimeError, "keinen Kommandozeilen-Modus"):
            siril_pyscript.run(self.bild, "Probe.py", ["-x", 1], log=lambda *a: None)

    def test_unveraendertes_bild_ist_fehler_mit_grund(self):
        grund = "log: Error initializing application: Error in undo_save_state()"
        with self._siril(lambda ein: ein, grund + "\nlog: Script-Ausführung erfolgreich."):
            with self.assertRaisesRegex(RuntimeError, "nicht verändert.*undo_save_state"):
                siril_pyscript.run(self.bild, "Probe.py", ["-x", 1], log=lambda *a: None)

    def test_ergebnis_richtig_herum(self):
        with self._siril(lambda ein: (ein // 2).astype(np.uint16)):
            aus = siril_pyscript.run(self.bild, "Probe.py", ["-x", 1], log=lambda *a: None)
        np.testing.assert_allclose(aus, np.clip(self.bild, 0, 1) / 2, atol=2e-4)


if __name__ == "__main__":
    unittest.main()
