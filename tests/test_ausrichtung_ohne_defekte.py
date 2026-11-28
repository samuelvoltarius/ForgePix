"""Sternausrichtung ohne Sensorfehler im Bild, und die sternschonende Hotpixel-Korrektur.

Gefunden am 28.11.2026, als die neue Hotpixel-Korrektur (vor dem MHC-Debayer) die eingebauten
Sensorfehler aus den Testbildern von test_star_registration_float entfernte. Zwei Fehler der
Ausrichtung waren bis dahin von genau diesen Fehlerpixeln verdeckt:

* Die reine Verschiebungssuche nahm bei einem um 180° gedrehten Feld (Meridian-Flip) einen
  Zufallstreffer an (−23 / −38 px) — 8 übereinstimmende von bis zu 6400 Paar-Versätzen genügten.
  Jetzt muss sich der Versatz an mindestens 30 % der Sterne bestätigen.
* Die Merkmals-Ausrichtung sah schwache Sterne gar nicht (lineares Bild direkt in 8 bit: der
  Stern lag unter einer Stufe) und fand nur die Fehlerpixel; und ihre Lösung wurde mit 3 px
  Toleranz bestätigt (gemessen 1,2 px daneben). Jetzt: gestreckt, an Sternmitten verfeinert,
  mit 1,5 px bestätigt.
An echten Serien bleibt alles ausgerichtet: IC 5146 28/28, NGC 6888 40/40 (Drehung und Verschiebung).
"""
import os
import sys
import unittest

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HIER, "..", "core"), HIER]

import astro  # noqa: E402
import test_star_registration_float as T  # noqa: E402


class _Basis(unittest.TestCase):
    def setUp(self):
        self.t = T.FloatStarRegistration()
        self.t.setUp()
        self._alt = os.environ.get("FORGEPIX_DEBAYER")
        os.environ["FORGEPIX_DEBAYER"] = "bilinear"

    def tearDown(self):
        if self._alt is None:
            os.environ.pop("FORGEPIX_DEBAYER", None)
        else:
            os.environ["FORGEPIX_DEBAYER"] = self._alt


class TestOhneSensorfehler(_Basis):
    def test_flip_ist_keine_verschiebung(self):
        t = self.t
        pos = np.array(t.shape[::-1]) - 1 - t.stars
        self.assertIsNone(astro._estimate_star_shift(t.render(defects=False),
                                                     t.render(pos, seed=2, defects=False)))

    def test_echte_verschiebung_wird_gefunden(self):
        t = self.t
        m = astro._estimate_star_shift(t.render(defects=False),
                                       t.render(t.stars + [7.4, -5.7], seed=2, defects=False))
        self.assertIsNotNone(m)
        np.testing.assert_allclose(m[:, 2], [-7.4, 5.7], atol=0.3)

    def test_merkmale_finden_schwache_sterne(self):
        t = self.t
        m = astro._estimate_rotation(t.render(defects=False), t.render(seed=2, defects=False))
        self.assertIsNotNone(m)
        np.testing.assert_allclose(m, [[1, 0, 0], [0, 1, 0]], atol=0.3)

    def test_bestaetigung_lehnt_zufallstreffer_ab(self):
        """Gegenprobe direkt an der Prüfung: ein falscher Versatz wird abgelehnt, der richtige nicht."""
        rng = np.random.default_rng(3)
        ref = rng.uniform(0, 500, (60, 2)).astype(np.float32)
        img = ref - [5.0, 3.0]
        richtig = np.float32([[1, 0, 5], [0, 1, 3]])
        falsch = np.float32([[1, 0, -23], [0, 1, -38]])
        self.assertTrue(astro._sterne_bestaetigen(ref, img, richtig))
        self.assertFalse(astro._sterne_bestaetigen(ref, img, falsch))


class TestHotpixelSternschonend(unittest.TestCase):
    def test_findet_fehler_und_laesst_sterne(self):
        rng = np.random.default_rng(1)
        h, w = 400, 500
        for fwhm in (2.0, 3.5):
            img = np.full((h, w), 0.05, np.float32) + rng.normal(0, 0.004, (h, w)).astype(np.float32)
            yy, xx = np.mgrid[0:h, 0:w]
            sig = fwhm / 2.3548
            kerne = []
            for _ in range(150):
                cy, cx = rng.uniform(10, h - 10), rng.uniform(10, w - 10)
                y0, x0 = int(cy), int(cx)
                sl = (slice(y0 - 8, y0 + 9), slice(x0 - 8, x0 + 9))
                img[sl] += rng.uniform(0.05, 0.8) * np.exp(-((yy[sl] - cy) ** 2 + (xx[sl] - cx) ** 2) / (2 * sig ** 2))
                kerne.append((int(round(cy)), int(round(cx))))
            hot = [(int(rng.integers(5, h - 5)), int(rng.integers(5, w - 5))) for _ in range(200)]
            for y, x in hot:
                img[y, x] += rng.uniform(0.1, 0.9)
            out, _ = astro.cfa_hotpixel(img)
            geaendert = out != img
            self.assertGreater(np.mean([geaendert[y, x] for y, x in hot]), 0.95)
            stern = np.zeros((h, w), bool)
            for y, x in kerne:
                stern[y - 1:y + 2, x - 1:x + 2] = True
            for y, x in hot:
                stern[y, x] = False
            self.assertEqual(int((geaendert & stern).sum()), 0, fwhm)


class TestDebayerWahl(unittest.TestCase):
    def test_mhc_erhaelt_gemessene_werte_und_ist_waehlbar(self):
        rng = np.random.default_rng(8)
        raw = (0.2 + rng.uniform(0, 0.01, (40, 48))).astype(np.float32)
        b = astro.debayer_float(raw, "RGGB", verfahren="mhc")
        np.testing.assert_array_equal(b[0::2, 0::2, 2], raw[0::2, 0::2])     # R bleibt
        np.testing.assert_array_equal(b[1::2, 1::2, 0], raw[1::2, 1::2])     # B bleibt
        with self.assertRaises(astro.ForgePixFehler):
            astro.debayer_float(raw, "RGGB", verfahren="irgendwas")

    def test_kommandozeile_kennt_die_wahl(self):
        import subprocess
        aus = subprocess.run([sys.executable, os.path.join(HIER, "..", "core", "focus_cull_stack.py"), "--help"],
                             capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL).stdout
        self.assertIn("--astro-debayer", aus)


if __name__ == "__main__":
    unittest.main()
