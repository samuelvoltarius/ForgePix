"""Flat-Assistent (core/flatassistent.py): findet die Belichtung für 50 % Pegel, auch bei
nicht linearem Leuchtfeld und bei Abschneiden; meldet unerreichbare Ziele klar."""
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "core"))

import flatassistent as F  # noqa: E402


class _Kamera:
    """Pegel = Rate × Zeit (optional gekrümmt), abgeschnitten bei 65535."""
    def __init__(self, rate=20000.0, krumm=1.0):
        self.rate, self.krumm, self.proben = rate, krumm, []

    def info(self):
        return {"name": "Sim"}

    def temperatur(self):
        return None

    def belichten(self, t, **_):
        self.proben.append(t)
        wert = min(65535.0, self.rate * t ** self.krumm)
        return np.full((40, 60), wert, np.float32)


class _Leuchtfeld:
    def __init__(self):
        self.protokoll = []

    def kappe(self):
        return "offen"

    def schliessen(self):
        self.protokoll.append("zu")

    def licht_an(self, h):
        self.protokoll.append("an %d" % h)

    def licht_aus(self):
        self.protokoll.append("aus")


class TestFlatAssistent(unittest.TestCase):
    def test_linear_wenige_proben(self):
        k = _Kamera()
        t, p = F.belichtung_finden(k, log=lambda *a: None)
        self.assertAlmostEqual(p, 0.5, delta=0.05)
        self.assertLessEqual(len(k.proben), 3)

    def test_abgeschnitten_und_krumm(self):
        k = _Kamera(rate=900000.0, krumm=0.6)             # Start 1 s ist weit über voll
        t, p = F.belichtung_finden(k, log=lambda *a: None)
        self.assertAlmostEqual(p, 0.5, delta=0.05)

    def test_zu_dunkel_klare_meldung(self):
        with self.assertRaises(ValueError):
            F.belichtung_finden(_Kamera(rate=10.0), max_s=5.0, log=lambda *a: None)

    def test_flats_mit_leuchtfeld_licht_aus_auch_bei_fehler(self):
        d = tempfile.mkdtemp()
        try:
            lf = _Leuchtfeld()
            t, dateien = F.flats(_Kamera(), 3, d, leuchtfeld=lf, helligkeit=120, log=lambda *a: None)
            self.assertEqual(len(dateien), 3)
            self.assertEqual(lf.protokoll, ["zu", "an 120", "aus"])
            from astropy.io import fits
            self.assertEqual(fits.getheader(dateien[0])["IMAGETYP"], "Flat")
            lf2 = _Leuchtfeld()
            with self.assertRaises(ValueError):
                F.flats(_Kamera(rate=1.0), 2, d, leuchtfeld=lf2, helligkeit=5, log=lambda *a: None)
            self.assertEqual(lf2.protokoll[-1], "aus")
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
