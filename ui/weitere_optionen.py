"""Weitere Pipeline-Einstellungen, die es bisher nur auf der Kommandozeile gab.

Am 29.11.2026 abgezählt: 44 von 184 Schaltern der Kommandozeile waren aus der Oberfläche nicht
erreichbar — darunter Regler, deren Wert die Oberfläche zwar sammelte, aber nie weitergab
(GraXpert-Pfad). Statt jeden einzeln irgendwo einzubauen, steht hier eine Liste; daraus entstehen
die Bedienelemente, die Argumente und das Speichern.

Ein Wert, der dem Standard der Kommandozeile entspricht, erzeugt KEIN Argument: die Pipeline
verhält sich mit unberührten Reglern genau wie vorher.
"""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QFileDialog, QWidget)

from i18n import tr

# (Schalter, Art, Beschriftung, Bereich/Wahl, Standard, Hilfe)
# Art: "zahl" (min, max, schritt, nachkomma) · "an" (store_true) · "aus" (Standard AN, aus = --no-…)
#      "text" · "ordner" · "wahl" ((wert, beschriftung), …)
ASTRO = [
    ("--astro-bg-faktor", "zahl", "Hintergrund-Grenze (× Median)", (1.0, 10.0, 0.1, 1), 1.6,
     "Aufnahmen verwerfen, deren Himmel heller ist als dieses Vielfache des Medians. "
     "An M51 fielen bei 1,6 zwei Mondnächte heraus (136 Aufnahmen). Höher stellen und "
     "„nach SNR gewichten“ einschalten, damit sie gewichtet beitragen."),
    ("--astro-pixfrac", "zahl", "Drizzle-Tropfengröße", (0.1, 1.0, 0.05, 2), 0.7,
     "Kantenlänge der Drizzle-Tropfen (0,1 bis 1). Kleiner = schärfer, braucht aber mehr "
     "Ditherpositionen. Nur mit echtem Drizzle."),
    ("--autocrop", "aus", "Schwarze Ränder abschneiden", None, True,
     "Nach dem Ausrichten die schwarzen Ränder wegschneiden. Aus = voller Rahmen."),
    ("--astro-deconv-protect", "zahl", "Dekonvolution: Stern-Schutz", (0.0, 1.0, 0.05, 2), 0.85,
     "Ab welcher Helligkeit Sterne vor der Dekonvolution geschützt werden. Niedriger = mehr Schutz."),
    ("--astro-deconv-regularize", "zahl", "Dekonvolution: Glättung je Schritt", (0.0, 0.5, 0.01, 2), 0.0,
     "Dämpft Rauschen und Ringe bei der Dekonvolution (0 = aus, 0,01 bis 0,1 sinnvoll)."),
    ("--astro-ddp-schaerfe", "zahl", "DDP-Streckung: Schärfe", (0.0, 2.0, 0.05, 2), 0.0,
     "Unscharfmaskierung in der DDP-Kurve (0 = aus, 0,3 bis 0,8 sinnvoll). Nur bei Streckung „DDP“."),
    ("--astro-periodisch", "zahl", "Streifenmuster dämpfen", (0.0, 1.0, 0.05, 2), 0.0,
     "Periodische Streifen (Ausleseelektronik, schwankende Nachführung) per Fourier-Filter "
     "dämpfen (0 = aus, 1 = voll). An M51 gemessen: 85 % der Streifen weg."),
    ("--astro-larson", "zahl", "Kometenstrahlen (Larson-Sekanina, Grad)", (0.0, 90.0, 1.0, 0), 0.0,
     "Macht Strahlen und Schalen eines Kometen sichtbar (0 = aus, 5 bis 30 typisch). "
     "Danach sind die Helligkeiten keine Messgröße mehr."),
    ("--astro-larson-zentrum", "text", "Kometenkern X,Y", None, "",
     "Pixel des Kometenkerns für Larson-Sekanina. Leer = die hellste Stelle."),
    ("--astro-pixelmath", "text", "Bildformel auf den linearen Stapel", None, "",
     "Formel oder Rezeptname (z. B. scnr), angewandt vor Farbkalibrierung und Streckung. "
     "Das Stapelergebnis heißt A."),
    ("--astro-graxpert-denoise", "aus", "GraXpert: zusätzlich entrauschen", None, True,
     "Bei Hintergrund mit GraXpert zusätzlich dessen KI-Entrauschen (nutzt die GPU)."),
    ("--graxpert-gpu", "aus", "GraXpert: Grafikkarte nutzen", None, True,
     "GraXpert mit GPU-Beschleunigung. Aus, wenn die Grafikkarte Probleme macht."),
    ("--ki-aus", "an", "Eigene KI-Modelle nicht verwenden", None, False,
     "Auch freigegebene eigene Modelle bleiben dann aus."),
    ("--ki-experimentell", "an", "Auch experimentelle KI-Modelle verwenden", None, False,
     "Experimentelle Modelle sind ungeprüft und bleiben ohne diesen Haken aus."),
    ("--ki-staerke", "zahl", "KI-Wirkstärke", (0.0, 1.0, 0.05, 2), 0.5,
     "Wie stark die eigenen KI-Modelle eingreifen (0 bis 1)."),
    ("--ki-geraet", "wahl", "KI-Rechenwerk", (("auto", "automatisch"), ("cpu", "Prozessor"),
                                              ("gpu", "Grafikkarte")), "auto",
     "Wo die eigenen Modelle rechnen."),
    ("--ki-modellordner", "ordner", "KI-Modellordner", None, "",
     "Anderer Ordner mit Modellen als assets/models. Leer = Standard."),
]

ALLGEMEIN = [
    ("--sharpen-radius", "zahl", "Schärfungs-Radius", (0.3, 10.0, 0.1, 1), 1.0,
     "Radius der Nachschärfung in Pixeln (wirkt mit „Schärfen“)."),
    ("--upscale", "an", "Ergebnis per KI 2× vergrößern", None, False,
     "Real-ESRGAN, lokal. Wird übersprungen, wenn es nicht installiert ist."),
    ("--ram-budget-gb", "zahl", "Arbeitsspeicher für Aufnahmen (GB)", (0.5, 512.0, 0.5, 1), 3.0,
     "Darüber werden die Aufnahmen gebündelt gelesen statt alle auf einmal."),
]

LUCKY = [
    ("--lucky-keep", "zahl", "Schärfste Aufnahmen behalten (%)", (1.0, 100.0, 1.0, 0), 30.0,
     "Anteil der schärfsten Einzelbilder, die gestapelt werden."),
    ("--lucky-sharpen", "zahl", "Nachschärfen (%)", (0.0, 200.0, 5.0, 0), 60.0,
     "Nachschärfen des Ergebnisses (0 = aus)."),
    ("--lucky-drizzle", "wahl", "Drizzle", (("1.0", "aus (1×)"), ("1.5", "1,5×"), ("3.0", "3×")), "1.0",
     "Feineres Raster aus dem Zittern zwischen den Bildern. Braucht echtes Zittern (Stativ)."),
    ("--lucky-refine", "wahl", "Nachbessern", (("0", "aus"), ("1", "ein Durchgang")), "0",
     "Ein zusätzlicher Durchgang gegen das geschärfte Ergebnis."),
    ("--lucky-adaptive-ap", "an", "Mehr Ausrichtpunkte in Detailzonen", None, False,
     "Dichte und Größe der Ausrichtpunkte nach dem Bildinhalt."),
]


def _standard_text(art, standard):
    return "%g" % standard if art == "zahl" else str(standard)


class Optionen:
    """Bedienelemente zu einer Liste. `widgets[schalter]` ist das Element."""

    def __init__(self, liste):
        self.liste = liste
        self.widgets = {}
        self.zeilen = []          # (Beschriftung oder None, Element, Hilfetext)
        for schalter, art, beschriftung, bereich, standard, hilfe in liste:
            if art == "zahl":
                w = QDoubleSpinBox()
                lo, hi, schritt, nachkomma = bereich
                w.setRange(lo, hi); w.setSingleStep(schritt); w.setDecimals(nachkomma)
                w.setValue(standard)
                zeile = (tr(beschriftung), w)
            elif art in ("an", "aus"):
                w = QCheckBox(tr(beschriftung))
                w.setChecked(bool(standard))
                zeile = (None, w)
            elif art == "wahl":
                w = QComboBox()
                for wert, text in bereich:
                    w.addItem(tr(text), wert)
                w.setCurrentIndex(max(0, w.findData(standard)))
                zeile = (tr(beschriftung), w)
            elif art in ("text", "ordner"):
                w = QLineEdit(standard)
                halter = w
                if art == "ordner":
                    halter = QWidget()
                    hl = QHBoxLayout(halter); hl.setContentsMargins(0, 0, 0, 0)
                    knopf = QPushButton(tr("Wählen…"))
                    knopf.clicked.connect(lambda _=False, feld=w: self._ordner(feld))
                    hl.addWidget(w, 1); hl.addWidget(knopf)
                zeile = (tr(beschriftung), halter)
            else:
                raise ValueError("unbekannte Art %r für %s" % (art, schalter))
            w.setToolTip(tr(hilfe))
            w.setObjectName("opt" + schalter.replace("-", "_"))
            self.widgets[schalter] = w
            self.zeilen.append((zeile[0], zeile[1], tr(hilfe)))

    def _ordner(self, feld):
        pfad = QFileDialog.getExistingDirectory(feld, tr("Ordner wählen"), feld.text())
        if pfad:
            feld.setText(pfad)

    def in_raster(self, raster, zeile, hilfe_knopf=None, hilfe_spalte=3):
        """Die Elemente ab `zeile` in ein QGridLayout setzen; gibt die nächste freie Zeile zurück."""
        for beschriftung, element, hilfe in self.zeilen:
            if beschriftung is None:
                raster.addWidget(element, zeile, 0, 1, hilfe_spalte)
            else:
                raster.addWidget(QLabel(beschriftung), zeile, 0)
                raster.addWidget(element, zeile, 1, 1, max(1, hilfe_spalte - 1))
            if hilfe_knopf is not None:
                raster.addWidget(hilfe_knopf(hilfe), zeile, hilfe_spalte)
            zeile += 1
        return zeile

    def wert(self, schalter):
        art = next(e[1] for e in self.liste if e[0] == schalter)
        w = self.widgets[schalter]
        if art == "zahl":
            return w.value()
        if art in ("an", "aus"):
            return w.isChecked()
        if art == "wahl":
            return w.currentData()
        return w.text().strip()

    def argumente(self):
        """Nur was vom Standard der Kommandozeile abweicht."""
        args = []
        for schalter, art, _b, bereich, standard, _h in self.liste:
            wert = self.wert(schalter)
            if art == "zahl":
                if abs(wert - standard) > 1e-9:
                    args += [schalter, "%g" % wert]
            elif art == "an":
                if wert:
                    args.append(schalter)
            elif art == "aus":
                if not wert:
                    args.append("--no-" + schalter[2:])
            elif art == "wahl":
                if str(wert) != str(standard):
                    args += [schalter, str(wert)]
            elif wert:
                args += [schalter, wert]
        return args

    def einstellungen(self, praefix):
        """Einträge für die Einstellungs-Zuordnung (Laden, Speichern)."""
        karte = {}
        for schalter, art, *_ in self.liste:
            w = self.widgets[schalter]
            schluessel = praefix + schalter[2:]
            if art == "zahl":
                karte[schluessel] = (lambda v, w=w: w.setValue(float(v)), w.value)
            elif art in ("an", "aus"):
                karte[schluessel] = (lambda v, w=w: w.setChecked(str(v).lower() in ("1", "true")),
                                     lambda w=w: int(w.isChecked()))
            elif art == "wahl":
                karte[schluessel] = (lambda v, w=w: w.setCurrentIndex(max(0, w.findData(str(v)))),
                                     w.currentData)
            else:
                karte[schluessel] = (w.setText, w.text)
        return karte
