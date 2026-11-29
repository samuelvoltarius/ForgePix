"""Sirils mitgelieferte .ssf-Skripte aus ForgePix aufrufen.

Gemessen am 29.11.2026 mit Siril 1.4.2, OSC_Preprocessing, 5 echten M27-Lights (ASI294MC Pro)
und künstlichen Bias/Darks/Flats: 12–14 s, Rauschen zur Signalspanne 0,0142 → 0,0063 (√5 = 2,24,
gemessen 2,25). Dabei aufgefallen:
* Das Ergebnis liegt im Arbeitsordner selbst. Die erste Suche übersprang genau ihn („.“ stand bei
  den Zwischenordnern) und meldete „kein Ergebnis“ zu einem gelungenen Lauf.
* Siril schreibt ROWORDER=BOTTOM-UP. ForgePix las das nicht: das Ergebnis stand auf dem Kopf.
* Siril beendet sich auch nach einem gescheiterten Lauf mit Exit-Code 0.
* ForgePix' eigene Kommandozeile tat das auch: `main()` lief ohne sys.exit.
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "core"))
import astro  # noqa: E402
import siril_skripte  # noqa: E402

OSC = """requires 1.3.4
# Convert Bias Frames to .fit files
cd biases
convert bias -out=../process
cd ../process
stack bias rej 3 3 -nonorm -out=../masters/bias_stacked
cd ..
cd flats
convert flat -out=../process
cd ../process
cd ..
cd darks
cd ../process
cd ..
cd lights
convert light -out=../process
cd ../process
save ../result_$LIVETIME:%d$s
"""


class TestBraucht(unittest.TestCase):
    def test_ordner_aus_cd_befehlen(self):
        self.assertEqual(siril_skripte.braucht(OSC), ["biases", "flats", "darks", "lights"])

    def test_kommentar_zaehlt_nicht(self):
        self.assertEqual(siril_skripte.braucht("# cd flats\nconvert colors -out=process\n"), [])


class TestVorbereitenUndErgebnis(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="fp_ssf_")
        self.skript = {"name": "OSC_Preprocessing", "pfad": "x.ssf",
                       "ordner": ["biases", "flats", "darks", "lights"]}
        self.quellen = {}
        for art in self.skript["ordner"]:
            q = os.path.join(self.d, "q_" + art)
            os.makedirs(q)
            for i in range(2):
                open(os.path.join(q, "%s_%d.fit" % (art, i)), "wb").close()
            self.quellen[art] = q

    def test_fehlender_ordner_mit_namen(self):
        self.quellen["flats"] = None
        with self.assertRaisesRegex(RuntimeError, "braucht Bilder in: flats"):
            siril_skripte.vorbereiten(self.skript, os.path.join(self.d, "arbeit"), self.quellen)

    def test_unbenutzte_quelle_wird_gesagt(self):
        self.quellen["bilder"] = self.quellen["lights"]
        with self.assertRaisesRegex(RuntimeError, "nutzt bilder nicht"):
            siril_skripte.vorbereiten(self.skript, os.path.join(self.d, "arbeit"), self.quellen)

    def test_ergebnis_im_arbeitsordner_selbst_gefunden(self):
        arbeit = os.path.join(self.d, "arbeit")
        self.assertEqual(siril_skripte.vorbereiten(self.skript, arbeit, self.quellen),
                         {"biases": 2, "flats": 2, "darks": 2, "lights": 2})
        beginn = time.time()
        os.makedirs(os.path.join(arbeit, "process"))
        open(os.path.join(arbeit, "process", "r_pp_light_00001.fit"), "wb").close()
        open(os.path.join(arbeit, "result_600s.fit"), "wb").close()
        self.assertEqual(siril_skripte._ergebnisse(arbeit, self.skript, beginn),
                         [os.path.join(arbeit, "result_600s.fit")])


class TestZeilenVonOben(unittest.TestCase):
    def test_rgb_bottom_up_wird_gedreht(self):
        d = np.arange(12, dtype=np.float32).reshape(4, 3)
        aus, muster = astro._zeilen_von_oben(d, "", {"ROWORDER": "BOTTOM-UP"})
        np.testing.assert_array_equal(aus, d[::-1])

    def test_ohne_rowworder_unberuehrt(self):
        d = np.arange(12, dtype=np.float32).reshape(4, 3)
        aus, muster = astro._zeilen_von_oben(d, "RGGB", {})
        self.assertIs(aus, d)
        self.assertEqual(muster, "RGGB")

    def test_bayermuster_wandert_mit(self):
        # gerade Höhe: alte letzte Zeile (Nr. 3) ist ungerade -> GB-Zeile kommt nach oben
        _, muster = astro._zeilen_von_oben(np.zeros((4, 4), np.float32), "RGGB",
                                           {"ROWORDER": "BOTTOM-UP"})
        self.assertEqual(muster, "GBRG")
        _, muster = astro._zeilen_von_oben(np.zeros((5, 4), np.float32), "RGGB",
                                           {"ROWORDER": "BOTTOM-UP"})
        self.assertEqual(muster, "RGGB")

    def test_cfa_gedreht_gibt_dieselben_farben(self):
        """Gegenprobe über den ganzen Weg: ein Rohbild, einmal normal und einmal von unten nach
        oben gespeichert, muss nach dem Debayern gleich aussehen. BAYERPAT beschreibt dabei die
        Zeilen, wie sie GESPEICHERT sind (so las ForgePix es schon immer): gespeichert von unten
        beginnt das Bild hier mit der alten Zeile 63, einer GB-Zeile — also GBRG."""
        from astropy.io import fits
        rng = np.random.default_rng(5)
        h, w = 64, 48
        rgb = np.zeros((h, w, 3))
        rgb[..., 0] = 0.2 + 0.6 * (np.arange(h)[:, None] / h)    # Rot nimmt nach unten zu
        rgb[..., 1] = 0.4
        rgb[..., 2] = 0.3 + 0.0 * rng.random((h, w))
        cfa = np.zeros((h, w))
        cfa[0::2, 0::2] = rgb[0::2, 0::2, 0]
        cfa[0::2, 1::2] = rgb[0::2, 1::2, 1]
        cfa[1::2, 0::2] = rgb[1::2, 0::2, 1]
        cfa[1::2, 1::2] = rgb[1::2, 1::2, 2]
        d = tempfile.mkdtemp(prefix="fp_rowo_")
        a, b = os.path.join(d, "oben.fit"), os.path.join(d, "unten.fit")
        k = fits.Header(); k["BAYERPAT"] = "RGGB"
        fits.writeto(a, (cfa * 65535).astype(np.uint16), k)
        k2 = k.copy(); k2["ROWORDER"] = "BOTTOM-UP"; k2["BAYERPAT"] = "GBRG"
        fits.writeto(b, (cfa[::-1] * 65535).astype(np.uint16), k2)
        np.testing.assert_allclose(astro._read_float(a), astro._read_float(b), atol=1e-4)


class TestExitCode(unittest.TestCase):
    def test_absage_endet_mit_1(self):
        r = subprocess.run([sys.executable, os.path.join(HIER, "..", "core", "focus_cull_stack.py"),
                            "--siril-skript", "GibtEsNicht", "--input", HIER],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Siril", r.stderr)


if __name__ == "__main__":
    unittest.main()
