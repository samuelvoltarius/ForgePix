"""Astro-Werkzeuge im Menü: was gebaut war, aber nur auf der Kommandozeile (oder gar nicht)
erreichbar. Jede Funktion bekommt das Hauptfenster und benutzt dessen Hintergrund-Lauf;
die Rechnung steckt in core/werkzeuge.py bzw. in der Pipeline (Lucky, Lichtkurve)."""
import os

from PySide6.QtWidgets import (QDialog, QFormLayout, QLineEdit, QPushButton, QHBoxLayout,
    QDoubleSpinBox, QDialogButtonBox, QFileDialog, QInputDialog, QMessageBox, QLabel,
    QComboBox, QWidget)

from i18n import tr

_BILDER = "FITS / TIFF (*.fit *.fits *.fts *.tif *.tiff)"
_FITS = "FITS (*.fit *.fits *.fts)"
_VIDEO = "Video (*.mp4 *.avi *.mov *.mkv *.m4v *.ser)"


def _zeilen(log):
    """Werkzeug-Meldungen kommen ohne Zeilenende; das Protokoll braucht eins."""
    return lambda text: log(str(text).rstrip("\n") + "\n")


def _quelle(fenster, titel, filter_=_BILDER):
    vorschlag = fenster._best_export_file(bits=32) or ""
    pfad, _ = QFileDialog.getOpenFileName(fenster, titel, vorschlag, filter_)
    return pfad or None


def _ziel(fenster, titel, vorschlag, filter_):
    pfad, _ = QFileDialog.getSaveFileName(fenster, titel, vorschlag, filter_)
    return pfad or None


def blink(fenster):
    import werkzeuge
    from ui.components import open_path
    dateien, _ = QFileDialog.getOpenFileNames(fenster, tr("Daumenkino: Aufnahmen wählen"), "", _BILDER)
    if not dateien:
        return
    ziel = _ziel(fenster, tr("Daumenkino speichern"),
                 os.path.join(os.path.dirname(dateien[0]), "blink.gif"), "GIF (*.gif)")
    if not ziel:
        return
    # entspricht --blink-ms
    dauer, ok = QInputDialog.getInt(fenster, tr("Daumenkino (Blink)"),
                                    tr("Anzeigedauer je Bild in Millisekunden:"), 200, 20, 5000, 10)
    if not ok:
        return
    fenster._run_tool_async(tr("Daumenkino (Blink)"),
                            lambda log: werkzeuge.blink(dateien, ziel, dauer_ms=dauer, log=_zeilen(log)),
                            lambda out: (fenster._append(tr("Daumenkino gespeichert: {path}").format(path=out) + "\n"),
                                         open_path(out)))


def superbias(fenster):
    import werkzeuge
    dateien, _ = QFileDialog.getOpenFileNames(fenster, tr("Superbias: mindestens 3 Bias-Aufnahmen wählen"),
                                              "", _FITS)
    if not dateien:
        return
    if len(dateien) < 3:
        QMessageBox.information(fenster, "Superbias", tr("Bitte mindestens 3 Bias-Aufnahmen wählen."))
        return
    ziel = _ziel(fenster, tr("Superbias speichern"),
                 os.path.join(os.path.dirname(dateien[0]), "superbias.fits"), _FITS)
    if not ziel:
        return
    fenster._run_tool_async("Superbias",
                            lambda log: werkzeuge.superbias(dateien, ziel, log=_zeilen(log)),
                            lambda out: fenster._append(
                                tr("Superbias gespeichert: {path} — als Bias-Master verwenden.").format(path=out) + "\n"))


def larson(fenster):
    import werkzeuge
    quelle = _quelle(fenster, tr("Kometenbild wählen"))
    if not quelle:
        return
    winkel, ok = QInputDialog.getDouble(fenster, "Larson-Sekanina",
                                        tr("Drehwinkel in Grad (typisch 5 bis 30):"), 15.0, 1.0, 90.0, 1)
    if not ok:
        return
    # entspricht --astro-larson-zentrum
    text, ok = QInputDialog.getText(fenster, "Larson-Sekanina",
                                    tr("Kometenkern X,Y in Pixeln (leer = hellste Stelle):"))
    if not ok:
        return
    zentrum = None
    if text.strip():
        try:
            x, y = (float(t) for t in text.replace(";", ",").split(","))
            zentrum = (x, y)
        except ValueError:
            QMessageBox.warning(fenster, "Larson-Sekanina",
                                tr("Bitte als X,Y angeben, zum Beispiel 812,604."))
            return
    ziel = os.path.splitext(quelle)[0] + "_larson.tif"
    fenster._run_tool_async("Larson-Sekanina",
                            lambda log: werkzeuge.larson(quelle, ziel, winkel=winkel, zentrum=zentrum,
                                                         log=_zeilen(log)),
                            lambda out: fenster._adopt_result(out, quelle))


def streifen(fenster):
    import werkzeuge
    quelle = _quelle(fenster, tr("Bild mit Streifenmuster wählen"))
    if not quelle:
        return
    staerke, ok = QInputDialog.getDouble(fenster, tr("Streifenmuster entfernen"),
                                         tr("Stärke (0 = aus, 1 = voll):"), 1.0, 0.0, 1.0, 2)
    if not ok:
        return
    ziel = os.path.splitext(quelle)[0] + "_ohne_streifen.tif"
    fenster._run_tool_async(tr("Streifenmuster entfernen"),
                            lambda log: werkzeuge.streifen(quelle, ziel, staerke=staerke, log=_zeilen(log)),
                            lambda out: fenster._adopt_result(out, quelle))


def beschriften(fenster):
    import werkzeuge
    quelle = _quelle(fenster, tr("Bild mit Himmelsposition wählen"), _FITS)
    if not quelle:
        return
    csv, _ = QFileDialog.getOpenFileName(
        fenster, tr("Objektliste (CSV: name,ra,dec in Grad) — Abbrechen für keine"), "", "CSV (*.csv)")
    ziel = os.path.splitext(quelle)[0] + "_beschriftet.png"
    fenster._run_tool_async(tr("Objekte und Gitter einzeichnen"),
                            lambda log: werkzeuge.beschriften(quelle, ziel, objekte_csv=csv or None,
                                                              log=_zeilen(log)),
                            lambda out: fenster._adopt_result(out, quelle))


def himmelsmosaik(fenster):
    """Gelöste FITS zu einem Himmelsmosaik (WCS-bewusst, Hintergründe angeglichen)."""
    import himmelsmosaik as hm
    dateien, _ = QFileDialog.getOpenFileNames(
        fenster, tr("Himmelsmosaik: gelöste Bilder wählen (mit Himmelsposition)"), "", _FITS)
    if not dateien:
        return
    if len(dateien) < 2:
        QMessageBox.information(fenster, tr("Himmelsmosaik"), tr("Bitte mindestens zwei Bilder wählen."))
        return
    ziel = _ziel(fenster, tr("Himmelsmosaik speichern"),
                 os.path.join(os.path.dirname(dateien[0]), "himmelsmosaik.fits"), _FITS)
    if not ziel:
        return
    fenster._run_tool_async(tr("Himmelsmosaik"),
                            lambda log: hm.mosaik_speichern(dateien, ziel, log=_zeilen(log))[0],
                            lambda out: fenster._adopt_result(out, dateien[0]))


class LuckyDialog(QDialog):
    """Video wählen und die Lucky-Einstellungen (bisher nur auf der Kommandozeile)."""

    def __init__(self, parent=None):
        from ui.weitere_optionen import Optionen, LUCKY
        super().__init__(parent)
        self.setWindowTitle(tr("Lucky Imaging"))
        form = QFormLayout(self)
        self.video = QLineEdit()
        knopf = QPushButton(tr("Wählen…"))
        knopf.clicked.connect(self._waehlen)
        zeile = QHBoxLayout(); zeile.addWidget(self.video, 1); zeile.addWidget(knopf)
        form.addRow(tr("Video von Sonne, Mond oder Planet"), zeile)
        self.optionen = Optionen(LUCKY)
        for beschriftung, element, _hilfe in self.optionen.zeilen:
            if beschriftung is None:
                form.addRow(element)
            else:
                form.addRow(beschriftung, element)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self.accept); knoepfe.rejected.connect(self.reject)
        form.addRow(knoepfe)

    def _waehlen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, tr("Video von Sonne, Mond oder Planet wählen"),
                                              self.video.text(), _VIDEO)
        if pfad:
            self.video.setText(pfad)

    def argumente(self):
        from ui.appinfo import SCRIPT
        video = self.video.text().strip()
        if not os.path.isfile(video):
            raise ValueError(tr("Bitte ein Video wählen."))
        video = os.path.abspath(video)
        return ([SCRIPT, "--input", video, "--lucky",
                 "--work", os.path.join(os.path.dirname(video), "lucky_work")]
                + self.optionen.argumente())


def lucky(fenster):
    dialog = LuckyDialog(fenster)
    while dialog.exec() == QDialog.Accepted:
        try:
            args = dialog.argumente()
        except ValueError as e:
            QMessageBox.warning(fenster, tr("Lucky Imaging"), str(e))
            continue
        fenster._live_stop_file = None
        fenster._pipeline_starten(args)
        return


class LichtkurveDialog(QDialog):
    """Die Angaben für `--photometrie`: Serie, Zielstern, Vergleichssterne, Blende."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Lichtkurve messen"))
        form = QFormLayout(self)
        erklaerung = QLabel(tr("Positionen in Pixeln der ERSTEN Aufnahme. Besser drei "
                               "Vergleichssterne als einer: ein veränderlicher Vergleichsstern "
                               "verdirbt sonst die ganze Messreihe."))
        erklaerung.setWordWrap(True)
        form.addRow(erklaerung)
        self.ordner = QLineEdit()
        knopf = QPushButton(tr("Wählen…"))
        knopf.clicked.connect(self._waehlen)
        zeile = QHBoxLayout(); zeile.addWidget(self.ordner, 1); zeile.addWidget(knopf)
        form.addRow(tr("Aufnahmeserie"), zeile)
        self.stern = QLineEdit(); self.stern.setPlaceholderText("812,604")
        form.addRow(tr("Zielstern X,Y"), self.stern)
        self.vergleich = QLineEdit(); self.vergleich.setPlaceholderText("700,580;905,640;760,710")
        form.addRow(tr("Vergleichssterne X,Y;X,Y"), self.vergleich)
        self.blende = QDoubleSpinBox(); self.blende.setRange(1.0, 50.0); self.blende.setValue(5.0)
        form.addRow(tr("Blende (Pixel)"), self.blende)
        self.aavso = QLineEdit(); self.aavso.setPlaceholderText(tr("leer = keine AAVSO-Datei"))
        form.addRow(tr("AAVSO-Sternname"), self.aavso)
        # Ohne dieses Feld trug jede AAVSO-Datei den Beobachter „UNKNOWN“.
        self.beobachter = QLineEdit(); self.beobachter.setPlaceholderText(tr("dein AAVSO-Kürzel"))
        form.addRow(tr("Beobachterkürzel"), self.beobachter)
        self.katalog = QLineEdit()
        self.katalog.setPlaceholderText(tr("leer = nur instrumentelle Werte"))
        form.addRow(tr("Helligkeit der Vergleichssterne (mag)"), self.katalog)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self.accept); knoepfe.rejected.connect(self.reject)
        form.addRow(knoepfe)

    def _waehlen(self):
        pfad = QFileDialog.getExistingDirectory(self, tr("Aufnahmeserie"), self.ordner.text())
        if pfad:
            self.ordner.setText(pfad)

    def argumente(self):
        from ui.appinfo import SCRIPT
        ordner = self.ordner.text().strip()
        if not os.path.isdir(ordner):
            raise ValueError(tr("Bitte einen Ordner mit der Aufnahmeserie wählen."))
        if not self.stern.text().strip() or not self.vergleich.text().strip():
            raise ValueError(tr("Zielstern und mindestens ein Vergleichsstern sind nötig."))
        args = [SCRIPT, "--input", ordner, "--photometrie", "--stern", self.stern.text().strip(),
                "--vergleich", self.vergleich.text().strip(), "--blende", "%g" % self.blende.value()]
        if self.aavso.text().strip():
            args += ["--aavso", self.aavso.text().strip()]
            if self.beobachter.text().strip():
                args += ["--beobachter", self.beobachter.text().strip()]
        if self.katalog.text().strip():
            try:
                mag = float(self.katalog.text().strip().replace(",", "."))
            except ValueError:
                raise ValueError(tr("Die Helligkeit der Vergleichssterne muss eine Zahl sein."))
            args += ["--katalog-mag", "%g" % mag]
        return args


class SirilSkriptDialog(QDialog):
    """Sirils mitgelieferte Abläufe (.ssf): Skript wählen, die Ordner, die es braucht, füllen.
    Was ein Skript braucht, liest core/siril_skripte.py aus dem Skript selbst."""

    def __init__(self, parent=None, siril_path=None):
        import siril_skripte
        super().__init__(parent)
        self.setWindowTitle(tr("Siril-Skript ausführen"))
        self.siril_path = siril_path or None
        form = QFormLayout(self)
        self.skripte = siril_skripte.skripte(self.siril_path)   # entspricht --siril-skripte-liste
        if not self.skripte:
            form.addRow(QLabel(tr("Siril oder seine Skripte wurden nicht gefunden. Den Pfad zu "
                                  "Siril unter „Externe Tools“ eintragen.")))
        self.wahl = QComboBox()
        for s in self.skripte:
            self.wahl.addItem(s["name"], s["name"])
        self.wahl.currentIndexChanged.connect(self._anpassen)
        form.addRow(tr("Skript"), self.wahl)
        self.hinweis = QLabel(); self.hinweis.setWordWrap(True)
        form.addRow(self.hinweis)
        self.felder = {}
        for unter, text in (("lights", tr("Lights")), ("darks", tr("Darks")),
                            ("flats", tr("Flats")), ("biases", tr("Bias")),
                            ("bilder", tr("Bilder (R, G, B)"))):
            feld = QLineEdit()
            knopf = QPushButton(tr("Wählen…"))
            knopf.clicked.connect(lambda _=False, f=feld: self._ordner(f))
            zeile = QHBoxLayout(); zeile.addWidget(feld, 1); zeile.addWidget(knopf)
            halter = QWidget(); halter.setLayout(zeile)
            form.addRow(text, halter)
            self.felder[unter] = (feld, halter, form.labelForField(halter))
        self.arbeit = QLineEdit()
        knopf = QPushButton(tr("Wählen…"))
        knopf.clicked.connect(lambda: self._ordner(self.arbeit))
        zeile = QHBoxLayout(); zeile.addWidget(self.arbeit, 1); zeile.addWidget(knopf)
        form.addRow(tr("Arbeitsordner (neu oder leer)"), zeile)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self.accept); knoepfe.rejected.connect(self.reject)
        form.addRow(knoepfe)
        self._anpassen()

    def _ordner(self, feld):
        pfad = QFileDialog.getExistingDirectory(self, tr("Ordner wählen"), feld.text())
        if pfad:
            feld.setText(pfad)

    def _gewaehlt(self):
        name = self.wahl.currentData()
        return next((s for s in self.skripte if s["name"] == name), None)

    def _anpassen(self):
        s = self._gewaehlt()
        noetig = (s["ordner"] or ["bilder"]) if s else []
        for unter, (_feld, halter, beschriftung) in self.felder.items():
            halter.setVisible(unter in noetig)
            if beschriftung is not None:
                beschriftung.setVisible(unter in noetig)
        if s:
            self.hinweis.setText((s.get("beschreibung") or "") + "\n"
                                 + tr("Braucht: {ordner}").format(ordner=", ".join(noetig)))

    def argumente(self):
        from ui.appinfo import SCRIPT
        s = self._gewaehlt()
        if s is None:
            raise ValueError(tr("Kein Siril-Skript gewählt."))
        noetig = s["ordner"] or ["bilder"]
        werte = {u: self.felder[u][0].text().strip() for u in noetig}
        fehlt = [u for u, v in werte.items() if not v]
        if fehlt:
            raise ValueError(tr("Bitte noch wählen: {ordner}").format(ordner=", ".join(fehlt)))
        haupt = werte.get("lights") or werte.get("bilder")
        args = [SCRIPT, "--siril-skript", s["name"], "--input", haupt]
        for unter, schalter in (("darks", "--dark"), ("flats", "--flat"), ("biases", "--bias")):
            if werte.get(unter):
                args += [schalter, werte[unter]]
        if self.arbeit.text().strip():
            args += ["--work", self.arbeit.text().strip()]
        if self.siril_path:
            args += ["--siril-path", self.siril_path]
        return args


def siril_skript(fenster):
    pfad = fenster.siril_path.text().strip() if hasattr(fenster, "siril_path") else None
    dialog = SirilSkriptDialog(fenster, pfad)
    while dialog.exec() == QDialog.Accepted:
        try:
            args = dialog.argumente()
        except ValueError as e:
            QMessageBox.warning(fenster, tr("Siril-Skript ausführen"), str(e))
            continue
        fenster._live_stop_file = None
        fenster._pipeline_starten(args)
        return


def lichtkurve(fenster):
    dialog = LichtkurveDialog(fenster)
    while dialog.exec() == QDialog.Accepted:
        try:
            args = dialog.argumente()
        except ValueError as e:
            QMessageBox.warning(fenster, tr("Lichtkurve messen"), str(e))
            continue
        fenster._live_stop_file = None
        fenster._pipeline_starten(args)
        return
