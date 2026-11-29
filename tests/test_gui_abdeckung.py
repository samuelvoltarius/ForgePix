"""Jede Funktion der Kommandozeile muss aus der Oberfläche erreichbar sein.

Am 29.11.2026 abgezählt: 44 von 184 Schaltern waren es nicht — darunter der GraXpert-Pfad, den
die Oberfläche sammelte und speicherte, aber nie weitergab, und alle Lucky-Einstellungen. Die
Frage war „ist wirklich alles mit der Oberfläche verbunden?“, und die ehrliche Antwort war nein.

Darum: ein neuer Schalter steht entweder wörtlich in ui/ (dort wird er gesetzt), oder er steht
unten bei den Ausnahmen — mit der Stelle in ui/, die dieselbe Funktion direkt aufruft. Fehlt
beides, fällt dieser Test.
"""
import glob
import os
import re
import subprocess
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.join(HIER, "..")
sys.path.insert(0, os.path.join(WURZEL, "core"))
sys.path.insert(0, WURZEL)

# Schalter → Text, der in ui/ stehen muss (die direkte Umsetzung), und warum es keine
# Kommandozeile braucht.
AUSNAHMEN = {
    "--blink": ("werkzeuge.blink(", "Daumenkino ruft core/werkzeuge.py direkt auf"),
    "--blink-ms": ("dauer_ms=dauer", "Abfrage im Daumenkino"),
    "--blink-out": ("blink.gif", "Speichern-Abfrage im Daumenkino"),
    "--farbprofil-erstellen": ("farbkarte.profil_erstellen", "Knopf „Aus Farbkarte …“"),
    "--filter-liste": ("filters.FILTER", "die Filterauswahl zeigt dieselbe Liste"),
    "--gaia-feld-laden": ("gaia_lokal.herunterladen", "Fenster „Sternkatalog“"),
    "--pixelmath": ("pixelmath.evaluate(", "Fenster „PixelMath: Bildformeln“"),
    "--pixelmath-liste": ("_pm.REZEPTE", "Rezeptauswahl im PixelMath-Fenster"),
    "--pixelmath-namen": ("umbenannt = dict(", "Feld „Bildnamen“ im PixelMath-Fenster"),
    "--pixelmath-out": ("\"pixelmath.tif\"", "Speichern-Abfrage im PixelMath-Fenster"),
    "--server-token": ("FORGEPIX_TOKEN", "über die Umgebung, nicht sichtbar in der Befehlszeile"),
    "--siril-skripte-liste": ("siril_skripte.skripte(", "Auswahl im Fenster „Siril-Skript ausführen“"),
    "--superbias": ("werkzeuge.superbias(", "Menü „Superbias aus Bias-Aufnahmen“; Ergebnis als Bias"),
}


def _optionen():
    text = open(os.path.join(WURZEL, "core", "focus_cull_stack.py"), encoding="utf-8").read()
    return sorted(set(re.findall(r'add_argument\(\s*"(--[a-z0-9-]+)"', text))), text


def _ui_text():
    return "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(WURZEL, "ui", "*.py")))


class TestJederSchalterErreichbar(unittest.TestCase):
    def test_jeder_schalter_in_der_oberflaeche_oder_begruendet(self):
        optionen, _ = _optionen()
        ui = _ui_text()
        self.assertGreater(len(optionen), 150)                 # die Zählung selbst funktioniert
        fehlt = [o for o in optionen
                 if ('"%s"' % o) not in ui and o not in AUSNAHMEN]
        self.assertEqual(fehlt, [], "aus der Oberfläche nicht erreichbar: %s" % fehlt)

    def test_ausnahmen_zeigen_auf_echte_stellen(self):
        optionen, _ = _optionen()
        ui = _ui_text()
        for schalter, (stelle, grund) in AUSNAHMEN.items():
            self.assertIn(schalter, optionen, "Ausnahme für einen Schalter, den es nicht gibt")
            self.assertIn(stelle, ui, "%s: Stelle %r fehlt in ui/ (%s)" % (schalter, stelle, grund))

    def test_gegenprobe_neuer_schalter_faellt_auf(self):
        """Ein Test, der immer grün ist, prüft nichts: ein erfundener Schalter muss fehlen."""
        ui = _ui_text()
        self.assertNotIn('"--gibt-es-nicht-in-der-oberflaeche"', ui)


class TestWeitereOptionen(unittest.TestCase):
    def test_texte_der_listen_uebersetzt(self):
        """Die Listen reichen ihre Texte als Variable an tr() weiter — die Übersetzungsprüfung
        in test_engines sieht nur feste Texte und hätte sie übersehen."""
        import json
        from ui.weitere_optionen import ASTRO, ALLGEMEIN, LUCKY
        en = json.load(open(os.path.join(WURZEL, "lang", "en.json"), encoding="utf-8"))
        fehlt = []
        for _s, art, beschriftung, bereich, _st, hilfe in ASTRO + ALLGEMEIN + LUCKY:
            texte = [beschriftung, hilfe] + ([t for _w, t in bereich] if art == "wahl" else [])
            fehlt += [t for t in texte if t not in en]
        self.assertEqual(fehlt, [])

    def test_standards_wie_in_der_kommandozeile(self):
        from ui.weitere_optionen import ASTRO, ALLGEMEIN, LUCKY
        optionen, text = _optionen()
        for schalter, art, _b, _bereich, standard, _h in ASTRO + ALLGEMEIN + LUCKY:
            self.assertIn(schalter, optionen)
            if art == "zahl":
                block = text[text.index('add_argument("%s"' % schalter):][:600]
                m = re.search(r"default=([0-9.]+)", block)
                self.assertIsNotNone(m, schalter)
                self.assertAlmostEqual(float(m.group(1)), standard, msg=schalter)


def _qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class TestWeitereOptionenWidgets(unittest.TestCase):
    def test_unberuehrt_keine_argumente(self):
        _qapp()
        from ui.weitere_optionen import Optionen, ASTRO, ALLGEMEIN, LUCKY
        for liste in (ASTRO, ALLGEMEIN, LUCKY):
            self.assertEqual(Optionen(liste).argumente(), [])

    def test_alles_verstellt_nimmt_die_kommandozeile_an(self):
        """Jeden Regler verstellen und die Argumente der echten Kommandozeile geben. Sie prüft
        Typen und Wahlmöglichkeiten; --pixelmath-liste endet danach ohne Lauf."""
        _qapp()
        from ui.weitere_optionen import Optionen, ASTRO, ALLGEMEIN, LUCKY
        args = []
        for liste in (ASTRO, ALLGEMEIN, LUCKY):
            o = Optionen(liste)
            for schalter, art, _b, bereich, standard, _h in liste:
                w = o.widgets[schalter]
                if art == "zahl":
                    w.setValue(bereich[1])
                elif art in ("an", "aus"):
                    w.setChecked(not standard)
                elif art == "wahl":
                    w.setCurrentIndex(w.count() - 1)
                elif schalter == "--astro-larson-zentrum":
                    w.setText("10,20")
                else:
                    w.setText("scnr" if art == "text" else HIER)
            erzeugt = o.argumente()
            self.assertTrue(erzeugt)
            args += erzeugt
        r = subprocess.run([sys.executable, os.path.join(WURZEL, "core", "focus_cull_stack.py")]
                           + args + ["--pixelmath-liste"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        for name in ("--no-autocrop", "--no-graxpert-gpu", "--ki-aus", "--lucky-drizzle"):
            self.assertIn(name, args)


if __name__ == "__main__":
    unittest.main()
