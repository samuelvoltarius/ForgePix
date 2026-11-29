"""Aufnahme steuern: eigene Geräte über ASCOM Alpaca oder ein vorhandenes N.I.N.A.

Zwei Wege in einem Fenster, beide laufen unter Windows, macOS und Linux, weil beide übers Netz
sprechen: die Geräte (oder N.I.N.A.) können am Teleskop-Rechner hängen, ForgePix läuft dort
oder am Schreibtisch. Die Rechnung steckt in core/alpaca.py, core/aufnahme.py und core/nina.py;
hier wird nur eingesammelt, angezeigt und im Hintergrund-Thread gestartet.
"""
import os

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QLineEdit, QPushButton, QSpinBox, QDoubleSpinBox, QComboBox, QTabWidget, QWidget,
    QTableWidget, QHeaderView, QPlainTextEdit, QFileDialog, QCheckBox, QMessageBox, QGroupBox)

import alpaca
import aufnahme
import autofokus
import framing
import indi
import nina
import phd2
import zentrieren
from i18n import tr
from ui.workers import _ToolWorker

_TYPEN_ALPACA = (("camera", "Kamera"), ("filterwheel", "Filterrad"),
                 ("focuser", "Fokussierer"), ("telescope", "Montierung"),
                 ("rotator", "Rotator"), ("safetymonitor", "Sicherheitsmonitor"),
                 ("covercalibrator", "Abdeckung / Flat-Leuchtfeld"), ("dome", "Kuppel"))


# Der Aufnahme-Server dieses Rechners läuft als eigener Prozess über die Kommandozeile
# (--aufnahme-server), damit er das Aufnahme-Fenster überlebt — so wie später am Teleskop.
_SERVER = None


def _server_prozess(ordner, host, port, token, warten=15.0):
    """Server starten und warten, bis er seine Adresse meldet (Marker SERVER:host:port).
    Das Token geht über die Umgebung (FORGEPIX_TOKEN), nicht über die Befehlszeile, die jeder
    Prozess auf dem Rechner lesen kann."""
    import subprocess
    import sys
    import time
    from ui.appinfo import SCRIPT
    os.makedirs(ordner, exist_ok=True)
    protokoll = os.path.join(ordner, "aufnahmeserver.log")
    umgebung = dict(os.environ, PYTHONIOENCODING="utf-8")
    if token:
        umgebung["FORGEPIX_TOKEN"] = token
    args = ["--aufnahme-server", "%s:%d" % (host, port), "--server-ordner", ordner]
    befehl = ([sys.executable, "--cli"] + args if getattr(sys, "frozen", False)
              else [sys.executable, "-u", SCRIPT] + args)
    datei = open(protokoll, "w", encoding="utf-8")
    proc = subprocess.Popen(befehl, stdin=subprocess.DEVNULL, stdout=datei,
                            stderr=subprocess.STDOUT, env=umgebung)
    ende = time.time() + warten
    while time.time() < ende:
        if proc.poll() is not None:
            datei.close()
            with open(protokoll, encoding="utf-8", errors="replace") as fh:
                rest = fh.read().strip().splitlines()[-3:]
            raise RuntimeError(tr("Aufnahme-Server startet nicht: {grund}").format(
                grund=" | ".join(rest) or "exit %d" % proc.returncode))
        with open(protokoll, encoding="utf-8", errors="replace") as fh:
            for zeile in fh:
                if zeile.startswith("SERVER:"):
                    _h, _p = zeile.strip()[7:].rsplit(":", 1)
                    return {"proc": proc, "datei": datei, "host": _h, "port": int(_p),
                            "protokoll": protokoll}
        time.sleep(0.2)
    proc.terminate()
    datei.close()
    raise RuntimeError(tr("Aufnahme-Server meldet sich nicht (Protokoll: {pfad})").format(pfad=protokoll))


def _server_beenden():
    global _SERVER
    if _SERVER is None:
        return
    if _SERVER["proc"].poll() is None:
        _SERVER["proc"].terminate()
        try:
            _SERVER["proc"].wait(5)
        except Exception:
            _SERVER["proc"].kill()
    _SERVER["datei"].close()
    _SERVER = None


def _server_zustand():
    if _SERVER is None:
        return tr("Kein Server auf diesem Rechner gestartet.")
    if _SERVER["proc"].poll() is not None:
        return tr("Der Server ist beendet (exit {code}). Protokoll: {pfad}").format(
            code=_SERVER["proc"].returncode, pfad=_SERVER["protokoll"])
    return tr("Server läuft auf {host}:{port}. Protokoll: {pfad}").format(
        host=_SERVER["host"], port=_SERVER["port"], pfad=_SERVER["protokoll"])


import atexit as _atexit                                # mit dem Programm endet auch der Server
_atexit.register(_server_beenden)


def _naechste_ortszeit_utc(stunde, minute, jetzt=None):
    """Die nächste Ortszeit HH:MM (heute oder, wenn schon vorbei, morgen) als UTC-Zeitpunkt.
    „Ende um 05:00“ heißt in der Nacht davor eingestellt: der Morgen danach."""
    import datetime as dt
    # ohne Zeitzone rechnen: astimezone() wendet die Sommerzeit des ZIELtags an (mit festem
    # Versatz läge „05:00“ in der Umstellungsnacht eine Stunde daneben)
    jetzt = jetzt or dt.datetime.now()
    ziel = jetzt.replace(hour=stunde, minute=minute, second=0, microsecond=0)
    if ziel <= jetzt:
        ziel += dt.timedelta(days=1)
    return ziel.astimezone(dt.timezone.utc)


def _vorschau_pixmap(bild, breite=480):
    """Rohbild (uint16, ggf. Bayer) gestreckt als Graustufen-Vorschau."""
    import astro
    import cv2
    f = np.asarray(bild, np.float32)
    if f.ndim == 3:
        f = f.mean(axis=2)
    spanne = float(f.max() - f.min()) or 1.0
    g = astro.autostretch(np.dstack([(f - f.min()) / spanne] * 3))
    g = (np.clip(g, 0, 1) * 255).astype(np.uint8)
    h, w = g.shape[:2]
    g = cv2.resize(g, (breite, max(1, int(h * breite / w))), interpolation=cv2.INTER_AREA)
    from ui.components import _bgr_to_pixmap
    return _bgr_to_pixmap(g, max_w=breite)[0]          # liefert (pixmap, scale)


class AufnahmeDialog(QDialog):
    def __init__(self, parent=None, ordner_uebernehmen=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Aufnahme steuern"))
        self.resize(900, 720)
        self._ordner_uebernehmen = ordner_uebernehmen
        self._worker = None
        self._lauf = None
        self._geraete = {}
        self._nina_schon = set()
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._seite_alpaca(), tr("Eigene Geräte (Alpaca / INDI)"))
        tabs.addTab(self._seite_fern(), tr("ForgePix am Teleskop (Server)"))
        tabs.addTab(self._seite_nina(), tr("N.I.N.A. fernsteuern"))
        layout.addWidget(tabs, 3)
        self.vorschau = QLabel(tr("Noch keine Testaufnahme."))
        self.vorschau.setAlignment(Qt.AlignCenter)
        self.vorschau.setMinimumHeight(160)
        layout.addWidget(self.vorschau, 2)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        layout.addWidget(self.log, 2)
        self._nina_timer = QTimer(self)
        self._nina_timer.setInterval(15000)
        self._nina_timer.timeout.connect(self._nina_abholen)
        self._fern_timer = QTimer(self)
        self._fern_timer.setInterval(10000)
        self._fern_timer.timeout.connect(self._fern_abholen)
        self._fern_ab = 0

    # ------------------------------------------------------------------ Hilfen ------------
    def _schreiben(self, text):
        self.log.appendPlainText(str(text).rstrip("\n"))

    def _im_hintergrund(self, fn, fertig=None):
        if self._worker is not None and self._worker.isRunning():
            self._schreiben(tr("Es läuft noch ein Vorgang. Bitte warten."))
            return False
        wk = _ToolWorker(fn)
        wk.log.connect(self._schreiben)
        wk.failed.connect(lambda m: (self._schreiben("⚠️ " + m),
                                     QMessageBox.warning(self, tr("Aufnahme steuern"), m)))
        if fertig:
            wk.done.connect(fertig)
        self._worker = wk
        wk.start()
        return True

    def _ordner_feld(self):
        feld = QLineEdit()
        knopf = QPushButton(tr("Wählen…"))

        def waehlen():
            pfad = QFileDialog.getExistingDirectory(self, tr("Zielordner"), feld.text())
            if pfad:
                feld.setText(pfad)
        knopf.clicked.connect(waehlen)
        zeile = QHBoxLayout(); zeile.addWidget(feld, 1); zeile.addWidget(knopf)
        return feld, zeile

    # ------------------------------------------------------------------ Alpaca ------------
    def _seite_alpaca(self):
        seite = QWidget(); lay = QVBoxLayout(seite)
        hinweis = QLabel(tr(
            "ForgePix spricht die Geräte selbst an. ASCOM Alpaca: Geräte mit Alpaca (z. B. "
            "Seestar), jedes ASCOM-Gerät unter Windows über „ASCOM Remote“, die ASCOM-Simulatoren. "
            "INDI: die Treiber unter Linux und macOS (indiserver, z. B. auf einem Raspberry Pi am "
            "Teleskop, Astroberry, StellarMate, KStars/Ekos)."))
        hinweis.setWordWrap(True); lay.addWidget(hinweis)
        zeile = QHBoxLayout()
        self.a_art = QComboBox()
        self.a_art.addItem(tr("ASCOM Alpaca"), "alpaca")
        self.a_art.addItem(tr("INDI (indiserver)"), "indi")
        zeile.addWidget(self.a_art)
        self.a_host = QLineEdit("127.0.0.1")
        self.a_port = QSpinBox(); self.a_port.setRange(1, 65535); self.a_port.setValue(11111)
        suchen = QPushButton(tr("Im Netz suchen"))
        laden = QPushButton(tr("Geräte laden"))
        zeile.addWidget(QLabel(tr("Rechner"))); zeile.addWidget(self.a_host, 1)
        zeile.addWidget(QLabel(tr("Port"))); zeile.addWidget(self.a_port)
        zeile.addWidget(suchen); zeile.addWidget(laden)
        lay.addLayout(zeile)
        form = QFormLayout()
        self.a_wahl = {}
        for typ, name in _TYPEN_ALPACA:
            box = QComboBox(); box.addItem(tr("— keins —"), None)
            self.a_wahl[typ] = box
            form.addRow(tr(name), box)
        lay.addLayout(form)
        zeile = QHBoxLayout()
        verbinden = QPushButton(tr("Verbinden")); verbinden.setObjectName("primary")
        trennen = QPushButton(tr("Trennen"))
        self.a_status = QLabel(tr("Nicht verbunden."))
        self.a_status.setWordWrap(True)
        zeile.addWidget(verbinden); zeile.addWidget(trennen); zeile.addWidget(self.a_status, 1)
        lay.addLayout(zeile)
        zeile = QHBoxLayout()
        self.a_test = QDoubleSpinBox(); self.a_test.setRange(0.0, 3600.0); self.a_test.setValue(2.0)
        self.a_test.setSuffix(" s")
        test = QPushButton(tr("Testaufnahme"))
        zeile.addWidget(QLabel(tr("Belichtung"))); zeile.addWidget(self.a_test); zeile.addWidget(test)
        zeile.addStretch(1)
        lay.addLayout(zeile)

        # --- Montierung ------------------------------------------------------------------
        gruppe = QGroupBox(tr("Montierung")); gl = QHBoxLayout(gruppe)
        self.m_ra = QDoubleSpinBox(); self.m_ra.setRange(0.0, 24.0); self.m_ra.setDecimals(4); self.m_ra.setSuffix(" h")
        self.m_dec = QDoubleSpinBox(); self.m_dec.setRange(-90.0, 90.0); self.m_dec.setDecimals(4); self.m_dec.setSuffix(" °")
        k_goto = QPushButton(tr("Hinschwenken")); k_track = QPushButton(tr("Nachführen an/aus"))
        k_park = QPushButton(tr("Parken")); k_stopp = QPushButton(tr("Stopp"))
        for w in (QLabel("RA"), self.m_ra, QLabel("Dec"), self.m_dec, k_goto, k_track, k_park, k_stopp):
            gl.addWidget(w)
        gl.addStretch(1)
        lay.addWidget(gruppe)
        k_goto.clicked.connect(self._montierung_goto)
        k_track.clicked.connect(self._montierung_nachfuehren)
        k_park.clicked.connect(lambda: self._montierung("parken"))
        k_stopp.clicked.connect(lambda: self._montierung("stopp"))

        # --- Fokus ------------------------------------------------------------------------
        gruppe = QGroupBox(tr("Fokus")); gl = QHBoxLayout(gruppe)
        self.f_schritt = QSpinBox(); self.f_schritt.setRange(1, 100000); self.f_schritt.setValue(100)
        self.f_punkte = QSpinBox(); self.f_punkte.setRange(5, 25); self.f_punkte.setValue(9)
        self.f_belichtung = QDoubleSpinBox(); self.f_belichtung.setRange(0.01, 120.0); self.f_belichtung.setValue(2.0)
        self.f_belichtung.setSuffix(" s")
        k_af = QPushButton(tr("Autofokus"))
        self.f_ergebnis = QLabel("")
        for w in (QLabel(tr("Schritt")), self.f_schritt, QLabel(tr("Punkte")), self.f_punkte,
                  QLabel(tr("Belichtung")), self.f_belichtung, k_af, self.f_ergebnis):
            gl.addWidget(w)
        gl.addStretch(1)
        lay.addWidget(gruppe)
        k_af.clicked.connect(self._autofokus)

        # --- Nachführung (PHD2) ------------------------------------------------------------
        gruppe = QGroupBox(tr("Nachführung (PHD2)")); gl = QHBoxLayout(gruppe)
        self.g_host = QLineEdit("127.0.0.1")
        self.g_port = QSpinBox(); self.g_port.setRange(1, 65535); self.g_port.setValue(phd2.STANDARD_PORT)
        k_g_zustand = QPushButton(tr("Zustand")); k_g_start = QPushButton(tr("Führen starten"))
        self.g_dither = QSpinBox(); self.g_dither.setRange(0, 100); self.g_dither.setValue(0)
        self.g_dither.setPrefix(tr("Dithern alle ")); self.g_dither.setSuffix(tr(" Lights (0 = aus)"))
        self.g_status = QLabel("")
        for w in (self.g_host, self.g_port, k_g_zustand, k_g_start, self.g_dither, self.g_status):
            gl.addWidget(w)
        lay.addWidget(gruppe)
        k_g_zustand.clicked.connect(lambda: self._phd2_befehl("zustand"))
        k_g_start.clicked.connect(lambda: self._phd2_befehl("start"))

        # --- Ziel, Framing und Mosaik ------------------------------------------------------
        gruppe = QGroupBox(tr("Ziel, Framing und Mosaik")); gf = QVBoxLayout(gruppe)
        zeile = QHBoxLayout()
        self.z_name = QLineEdit(); self.z_name.setPlaceholderText(tr("Objektname, z. B. M 31"))
        k_suchen = QPushButton(tr("Name suchen (online)"))
        self.z_brenn = QDoubleSpinBox(); self.z_brenn.setRange(10, 20000); self.z_brenn.setValue(150); self.z_brenn.setSuffix(" mm")
        self.z_pixel = QDoubleSpinBox(); self.z_pixel.setRange(0.5, 30); self.z_pixel.setDecimals(2); self.z_pixel.setValue(2.9); self.z_pixel.setSuffix(" µm")
        self.z_b = QSpinBox(); self.z_b.setRange(16, 20000); self.z_b.setValue(1080)
        self.z_h = QSpinBox(); self.z_h.setRange(16, 20000); self.z_h.setValue(1920)
        for w in (self.z_name, k_suchen, QLabel(tr("Brennweite")), self.z_brenn, QLabel(tr("Pixel")),
                  self.z_pixel, QLabel(tr("Sensor")), self.z_b, QLabel("×"), self.z_h):
            zeile.addWidget(w)
        gf.addLayout(zeile)
        zeile = QHBoxLayout()
        self.z_spalten = QSpinBox(); self.z_spalten.setRange(1, 10); self.z_spalten.setValue(1)
        self.z_zeilen = QSpinBox(); self.z_zeilen.setRange(1, 10); self.z_zeilen.setValue(1)
        self.z_ueber = QSpinBox(); self.z_ueber.setRange(0, 80); self.z_ueber.setValue(20); self.z_ueber.setSuffix(" %")
        self.z_dreh = QDoubleSpinBox(); self.z_dreh.setRange(-180, 180); self.z_dreh.setSuffix(" °")
        k_panele = QPushButton(tr("Panele berechnen"))
        self.z_info = QLabel("")
        for w in (QLabel(tr("Mosaik")), self.z_spalten, QLabel("×"), self.z_zeilen, QLabel(tr("Überlappung")),
                  self.z_ueber, QLabel(tr("Drehung")), self.z_dreh, k_panele, self.z_info):
            zeile.addWidget(w)
        zeile.addStretch(1)
        gf.addLayout(zeile)
        zeile = QHBoxLayout()
        self.z_vorschau = QLabel(); self.z_vorschau.setFixedSize(360, 240)
        self.z_vorschau.setStyleSheet("background:#0b0b10;border:1px solid #2a2836;")
        zeile.addWidget(self.z_vorschau)
        schalter = QVBoxLayout()
        self.z_anfahren = QCheckBox(tr("Panele im Ablaufplan nacheinander anfahren"))
        self.z_zentrieren = QCheckBox(tr("Jedes Ziel per Plate-Solve zentrieren (lokaler Sternkatalog)"))
        self.z_meridian = QCheckBox(tr("Meridian-Flip"))
        self.z_meridian_min = QDoubleSpinBox(); self.z_meridian_min.setRange(-30, 60); self.z_meridian_min.setValue(5)
        self.z_meridian_min.setSuffix(tr(" min nach dem Meridian"))
        k_jetzt = QPushButton(tr("Jetzt auf RA/Dec zentrieren"))
        for w in (self.z_anfahren, self.z_zentrieren, self.z_meridian, self.z_meridian_min, k_jetzt):
            schalter.addWidget(w)
        schalter.addStretch(1)
        zeile.addLayout(schalter, 1)
        gf.addLayout(zeile)
        lay.addWidget(gruppe)
        self._ziele = []
        k_suchen.clicked.connect(self._name_suchen)
        k_panele.clicked.connect(self._panele_berechnen)
        k_jetzt.clicked.connect(self._jetzt_zentrieren)

        # --- Kamera und Automatik --------------------------------------------------------
        gruppe = QGroupBox(tr("Kamera und Automatik")); ga = QFormLayout(gruppe)
        zeile = QHBoxLayout()
        self.k_kuehlen = QCheckBox(tr("Kühlen auf"))
        self.k_temp = QDoubleSpinBox(); self.k_temp.setRange(-40, 30); self.k_temp.setValue(-10); self.k_temp.setSuffix(" °C")
        self.k_gain = QSpinBox(); self.k_gain.setRange(-1, 10000); self.k_gain.setValue(-1)
        self.k_gain.setSpecialValueText(tr("unverändert"))
        self.k_offset = QSpinBox(); self.k_offset.setRange(-1, 10000); self.k_offset.setValue(-1)
        self.k_offset.setSpecialValueText(tr("unverändert"))
        self.k_bin = QSpinBox(); self.k_bin.setRange(0, 4); self.k_bin.setValue(0)
        self.k_bin.setSpecialValueText(tr("unverändert"))
        for w in (self.k_kuehlen, self.k_temp, QLabel(tr("Gain")), self.k_gain, QLabel(tr("Offset")),
                  self.k_offset, QLabel(tr("Binning")), self.k_bin):
            zeile.addWidget(w)
        zeile.addStretch(1)
        ga.addRow(tr("Kamera"), zeile)
        zeile = QHBoxLayout()
        self.af_lights = QSpinBox(); self.af_lights.setRange(0, 1000); self.af_lights.setPrefix(tr("alle ")); self.af_lights.setSuffix(tr(" Lights"))
        self.af_minuten = QSpinBox(); self.af_minuten.setRange(0, 600); self.af_minuten.setPrefix(tr("alle ")); self.af_minuten.setSuffix(" min")
        self.af_temp = QDoubleSpinBox(); self.af_temp.setRange(0, 20); self.af_temp.setSingleStep(0.5); self.af_temp.setPrefix(tr("bei ")); self.af_temp.setSuffix(" °C")
        self.af_filter = QCheckBox(tr("bei Filterwechsel"))
        self.af_hfr = QSpinBox(); self.af_hfr.setRange(0, 200); self.af_hfr.setPrefix(tr("bei HFR +")); self.af_hfr.setSuffix(" %")
        self.af_hfr.setToolTip(tr("Autofokus, wenn die Sterne um so viel größer geworden sind: Median der letzten "
                                  "3 Aufnahmen gegen die ersten 3 nach dem Fokus. An zwei echten Serien "
                                  "gemessen: 15 % löste bei Unschärfe nach 1–2 Bildern aus, ohne sie nie."))
        for w in (self.af_lights, self.af_minuten, self.af_temp, self.af_filter, self.af_hfr):
            zeile.addWidget(w)
        zeile.addStretch(1)
        ga.addRow(tr("Autofokus im Plan (0 = aus)"), zeile)
        zeile = QHBoxLayout()
        self.b_breite = QDoubleSpinBox(); self.b_breite.setRange(-90, 90); self.b_breite.setDecimals(3); self.b_breite.setValue(50.0); self.b_breite.setSuffix(" ° N")
        self.b_laenge = QDoubleSpinBox(); self.b_laenge.setRange(-180, 180); self.b_laenge.setDecimals(3); self.b_laenge.setValue(8.0); self.b_laenge.setSuffix(" ° O")
        self.b_hoehe = QSpinBox(); self.b_hoehe.setRange(0, 89); self.b_hoehe.setSuffix("°")
        self.b_hoehe.setSpecialValueText(tr("keine Mindesthöhe"))
        self.b_daemmerung = QComboBox()
        self.b_daemmerung.addItem(tr("Dämmerung egal"), None)
        self.b_daemmerung.addItem(tr("ab bürgerlicher Dunkelheit"), "buergerlich")
        self.b_daemmerung.addItem(tr("ab nautischer Dunkelheit"), "nautisch")
        self.b_daemmerung.addItem(tr("nur astronomisch dunkel"), "astronomisch")
        for w in (QLabel(tr("Standort")), self.b_breite, self.b_laenge, self.b_hoehe, self.b_daemmerung):
            zeile.addWidget(w)
        zeile.addStretch(1)
        ga.addRow(tr("Bedingungen"), zeile)
        # Mond: −1 = egal. Gilt nur, solange der Mond über dem Horizont steht.
        zeile = QHBoxLayout()
        self.m_hoehe = QSpinBox(); self.m_hoehe.setRange(-1, 89); self.m_hoehe.setValue(-1)
        self.m_hoehe.setSpecialValueText(tr("Mondhöhe egal")); self.m_hoehe.setPrefix(tr("höchstens ")); self.m_hoehe.setSuffix("°")
        self.m_abstand = QSpinBox(); self.m_abstand.setRange(-1, 180); self.m_abstand.setValue(-1)
        self.m_abstand.setSpecialValueText(tr("Abstand egal")); self.m_abstand.setPrefix(tr("mindestens ")); self.m_abstand.setSuffix(tr("° vom Ziel"))
        self.m_licht = QSpinBox(); self.m_licht.setRange(-1, 100); self.m_licht.setValue(-1)
        self.m_licht.setSpecialValueText(tr("Mondphase egal")); self.m_licht.setPrefix(tr("höchstens ")); self.m_licht.setSuffix(tr(" % beleuchtet"))
        for w in (self.m_hoehe, self.m_abstand, self.m_licht):
            zeile.addWidget(w)
        zeile.addStretch(1)
        ga.addRow(tr("Mond (stört nur, wenn er aufgegangen ist)"), zeile)
        zeile = QHBoxLayout()
        from PySide6.QtWidgets import QTimeEdit
        self.b_ende_an = QCheckBox(tr("Ende um"))
        self.b_ende = QTimeEdit(); self.b_ende.setDisplayFormat("HH:mm")
        from PySide6.QtCore import QTime
        self.b_ende.setTime(QTime(5, 0))
        self.g_verloren = QComboBox()
        self.g_verloren.addItem(tr("Bei Sternverlust: Aufnahme wiederholen"), "wiederholen")
        self.g_verloren.addItem(tr("Bei Sternverlust: Aufnahme behalten"), "behalten")
        for w in (self.b_ende_an, self.b_ende, QLabel(tr("(Ortszeit dieses Rechners)")), self.g_verloren):
            zeile.addWidget(w)
        zeile.addStretch(1)
        ga.addRow(tr("Ende und Leitstern"), zeile)
        zeile = QHBoxLayout()
        self.fl_anzahl = QSpinBox(); self.fl_anzahl.setRange(1, 200); self.fl_anzahl.setValue(30)
        self.fl_hell = QSpinBox(); self.fl_hell.setRange(0, 100000); self.fl_hell.setValue(100)
        k_flats = QPushButton(tr("Flats automatisch"))
        for w in (QLabel(tr("Anzahl")), self.fl_anzahl, QLabel(tr("Leuchtfeld-Helligkeit")), self.fl_hell, k_flats):
            zeile.addWidget(w)
        zeile.addStretch(1)
        ga.addRow(tr("Flats (Pegel 50 %)"), zeile)
        k_flats.clicked.connect(self._flats)
        lay.addWidget(gruppe)

        lay.addWidget(QLabel(tr("Ablaufplan")))
        self.plan = QTableWidget(0, 4)
        self.plan.setHorizontalHeaderLabels([tr("Anzahl"), tr("Belichtung (s)"), tr("Typ"), tr("Filter")])
        self.plan.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self.plan, 1)
        zeile = QHBoxLayout()
        plus = QPushButton(tr("Schritt hinzufügen")); minus = QPushButton(tr("Schritt entfernen"))
        zeile.addWidget(plus); zeile.addWidget(minus); zeile.addStretch(1)
        lay.addLayout(zeile)
        form = QFormLayout()
        self.a_objekt = QLineEdit(); self.a_objekt.setPlaceholderText(tr("z. B. M 27"))
        form.addRow(tr("Objekt"), self.a_objekt)
        self.a_ordner, ordner_zeile = self._ordner_feld()
        form.addRow(tr("Zielordner"), ordner_zeile)
        lay.addLayout(form)
        self.a_uebernehmen = QCheckBox(tr("Zielordner als Eingabe in ForgePix übernehmen (zum Live-Stapeln)"))
        self.a_uebernehmen.setChecked(True)
        lay.addWidget(self.a_uebernehmen)
        zeile = QHBoxLayout()
        self.a_start = QPushButton(tr("Ablaufplan starten")); self.a_start.setObjectName("primary")
        self.a_stopp = QPushButton(tr("Stopp")); self.a_stopp.setEnabled(False)
        zeile.addWidget(self.a_start); zeile.addWidget(self.a_stopp); zeile.addStretch(1)
        lay.addLayout(zeile)

        def art_gewechselt():
            ist_indi = self.a_art.currentData() == "indi"
            self.a_port.setValue(indi.STANDARD_PORT if ist_indi else 11111)
            suchen.setEnabled(not ist_indi)              # INDI hat keine Netzsuche
            self._indi_schliessen()
        self.a_art.currentIndexChanged.connect(art_gewechselt)
        suchen.clicked.connect(self._alpaca_suchen)
        laden.clicked.connect(self._alpaca_laden)
        verbinden.clicked.connect(self._alpaca_verbinden)
        trennen.clicked.connect(self._alpaca_trennen)
        test.clicked.connect(self._alpaca_test)
        plus.clicked.connect(lambda: self._schritt_hinzu())
        minus.clicked.connect(lambda: self.plan.removeRow(max(self.plan.currentRow(), self.plan.rowCount() - 1))
                              if self.plan.rowCount() else None)
        self.a_start.clicked.connect(self._alpaca_start)
        self.a_stopp.clicked.connect(self._alpaca_stopp)
        self._filter_namen = []
        self._schritt_hinzu()
        return seite

    def _modul(self):
        return indi if self.a_art.currentData() == "indi" else alpaca

    def _server(self):
        """Alpaca fragt je Anfrage neu; INDI hält eine Verbindung — die wird wiederverwendet,
        solange Rechner und Port gleich bleiben."""
        if self.a_art.currentData() != "indi":
            return alpaca.Server(self.a_host.text(), self.a_port.value())
        ziel = (self.a_host.text().strip(), self.a_port.value())
        alt = getattr(self, "_indi_server", None)
        if alt is not None and (alt.host, alt.port) == ziel:
            return alt
        self._indi_schliessen()
        self._indi_server = indi.Server(*ziel)
        return self._indi_server

    def _indi_schliessen(self):
        alt = getattr(self, "_indi_server", None)
        if alt is not None:
            alt.schliessen()
        self._indi_server = None

    def _schritt_hinzu(self, anzahl=10, belichtung=60.0):
        zeile = self.plan.rowCount()
        self.plan.insertRow(zeile)
        n = QSpinBox(); n.setRange(1, 10000); n.setValue(anzahl)
        b = QDoubleSpinBox(); b.setRange(0.0, 3600.0); b.setDecimals(3); b.setValue(belichtung)
        t = QComboBox()
        for typ in aufnahme.TYPEN:
            t.addItem(typ)
        f = QComboBox(); f.addItem(tr("— ohne Filterrad —"), None)
        for name in self._filter_namen:
            f.addItem(name, name)
        for spalte, w in enumerate((n, b, t, f)):
            self.plan.setCellWidget(zeile, spalte, w)

    def _alpaca_suchen(self):
        def suchen(log):
            return alpaca.suchen()

        def fertig(gefunden):
            if not gefunden:
                self._schreiben(tr("Kein Alpaca-Server hat geantwortet. Adresse von Hand eintragen "
                                   "(manche Netze sperren die Suche)."))
                return
            host, port = gefunden[0]
            self.a_host.setText(host); self.a_port.setValue(port)
            self._schreiben(tr("Gefunden: {liste}").format(
                liste=", ".join("%s:%d" % g for g in gefunden)))
        self._im_hintergrund(suchen, fertig)

    def _alpaca_laden(self):
        server = self._server()

        def fertig(liste):
            for typ, box in self.a_wahl.items():
                box.clear(); box.addItem(tr("— keins —"), None)
                for g in liste:
                    if g["typ"] == typ:
                        text = g["name"] if isinstance(g["nummer"], str) else "%s (#%d)" % (g["name"], g["nummer"])
                        box.addItem(text, g["nummer"])
                if box.count() > 1:
                    box.setCurrentIndex(1)
            self._schreiben(tr("{n} Geräte gefunden.").format(n=len(liste)))
        self._im_hintergrund(lambda log: server.geraete(), fertig)

    def _gewaehlt(self):
        server = self._server()
        m = self._modul()
        import aufnahmeserver
        namen = aufnahmeserver._INDI_KLASSEN if m is indi else aufnahmeserver._ALPACA_KLASSEN
        return {typ: getattr(m, namen[typ])(server, box.currentData())
                for typ, box in self.a_wahl.items() if box.currentData() is not None and typ in namen}

    def _alpaca_verbinden(self):
        geraete = self._gewaehlt()
        if not geraete:
            self._schreiben(tr("Zuerst „Geräte laden“ und mindestens ein Gerät wählen."))
            return

        typ_namen = dict(_TYPEN_ALPACA)

        def anzeige(typ, g):
            # Nicht jeder Treiber meldet einen Namen (Alpaca „name“ ist nicht Pflicht) — dann der Gerätetyp
            return g.name or tr(typ_namen.get(typ, typ))

        def verbinden(log):
            # Jedes Gerät für sich: eine streikende Montierung darf die Kamera nicht mitreißen.
            # Was scheitert, wird genannt und bleibt draußen.
            stand, fehler = {}, []
            for typ, g in geraete.items():
                try:
                    g.verbinden()
                except Exception as e:                   # noqa: BLE001 — wird gemeldet
                    fehler.append("%s: %s" % (anzeige(typ, g), e))
                    log("⚠️ " + tr("Nicht verbunden: {name} — {grund}").format(name=anzeige(typ, g), grund=e))
                    continue
                stand[typ] = g
                log(tr("Verbunden: {name}").format(name=anzeige(typ, g)))
            if not stand:
                raise RuntimeError("; ".join(fehler))
            namen = stand["filterwheel"].namen() if "filterwheel" in stand else []
            if "camera" in stand:
                try:
                    stand["_info"] = stand["camera"].info()
                except Exception as e:                   # noqa: BLE001 — nur Vorbelegung
                    log(tr("Kameradaten nicht lesbar: {e}").format(e=e))
            return stand, namen, fehler

        def fertig(ergebnis):
            stand, namen, fehler = ergebnis
            info = stand.pop("_info", None) or {}
            if info.get("pixel_um"):
                self.z_pixel.setValue(float(info["pixel_um"]))
            if info.get("breite") and info.get("hoehe"):
                self.z_b.setValue(int(info["breite"])); self.z_h.setValue(int(info["hoehe"]))
            self._geraete = stand
            self._filter_namen = namen
            text = ", ".join(anzeige(typ, g) for typ, g in stand.items())
            if fehler:
                text += " — " + tr("nicht verbunden: {liste}").format(
                    liste=", ".join(f.split(":")[0] for f in fehler))
            self.a_status.setText(text)
            for zeile in range(self.plan.rowCount()):
                box = self.plan.cellWidget(zeile, 3)
                aktuell = box.currentData()
                box.clear(); box.addItem(tr("— ohne Filterrad —"), None)
                for name in namen:
                    box.addItem(name, name)
                if aktuell in namen:
                    box.setCurrentIndex(namen.index(aktuell) + 1)
        self._im_hintergrund(verbinden, fertig)

    def _alpaca_trennen(self):
        geraete = self._geraete

        def trennen(log):
            for g in geraete.values():
                g.trennen()
            return True

        def fertig(_):
            self._geraete = {}
            self.a_status.setText(tr("Nicht verbunden."))
        self._im_hintergrund(trennen, fertig)

    def _alpaca_test(self):
        kamera = self._geraete.get("camera")
        if kamera is None:
            self._schreiben(tr("Keine Kamera verbunden."))
            return
        dauer = self.a_test.value()
        self._im_hintergrund(lambda log: kamera.belichten(dauer),
                             lambda bild: self.vorschau.setPixmap(_vorschau_pixmap(bild)))

    def _plan_lesen(self):
        plan = []
        for zeile in range(self.plan.rowCount()):
            plan.append(aufnahme.Schritt(self.plan.cellWidget(zeile, 0).value(),
                                         self.plan.cellWidget(zeile, 1).value(),
                                         self.plan.cellWidget(zeile, 2).currentText(),
                                         self.plan.cellWidget(zeile, 3).currentData()))
        return plan

    def _alpaca_start(self):
        kamera = self._geraete.get("camera")
        ordner = self.a_ordner.text().strip()
        if kamera is None or not ordner:
            QMessageBox.information(self, tr("Aufnahme steuern"),
                                    tr("Bitte zuerst eine Kamera verbinden und einen Zielordner wählen."))
            return
        try:
            plan = self._plan_lesen()
            dither = self.g_dither.value()
            montierung = self._geraete.get("telescope")
            zentrierer = None
            if self.z_zentrieren.isChecked():
                katalog, skala = self._katalog_und_skala()

                def zentrierer(ra_h, dec):
                    return zentrieren.zentrieren(kamera, montierung, ra_h, dec, katalog, skala, log=lauf.log)
            auto = self._automatik()
            fok = self._geraete.get("focuser")
            if auto.get("af_alle_lights") or auto.get("af_minuten") or auto.get("af_temperatur") or auto.get("af_filterwechsel"):
                if fok is None:
                    raise ValueError(tr("Autofokus im Plan verlangt einen verbundenen Fokussierer."))
                auto["autofokus"] = lambda: autofokus.autofokus(kamera, fok, schritt=self.f_schritt.value(),
                                                                punkte=self.f_punkte.value(),
                                                                belichtung=self.f_belichtung.value(), log=lauf.log)
                if auto.get("af_temperatur"):
                    auto["temperatur"] = getattr(fok, "temperatur", None)
            sicher = self._geraete.get("safetymonitor")
            brauche_phd2 = dither or auto.get("autofokus") is not None
            lauf = aufnahme.Lauf(kamera, plan, ordner, filterrad=self._geraete.get("filterwheel"),
                                 montierung=montierung,
                                 objekt=self.a_objekt.text().strip() or None,
                                 phd2=self._phd2() if (brauche_phd2 and self._phd2_gewuenscht()) else None,
                                 dither_alle=dither,
                                 ziele=self._ziele if self.z_anfahren.isChecked() else None,
                                 zentrierer=zentrierer,
                                 meridian_minuten=self.z_meridian_min.value() if self.z_meridian.isChecked() else None,
                                 sicherheit=sicher.sicher if sicher is not None else None,
                                 log=self._schreiben, **{k: v for k, v in auto.items()
                                                         if k not in ("kuehlen", "gain", "offset", "binning")})
        except ValueError as e:
            QMessageBox.warning(self, tr("Aufnahme steuern"), str(e))
            return
        if self.a_uebernehmen.isChecked() and self._ordner_uebernehmen:
            os.makedirs(ordner, exist_ok=True)
            self._ordner_uebernehmen(ordner)

        def laufen(log):
            lauf.log = log
            if auto.get("kuehlen") is not None:
                log(tr("Kühle auf {t:.1f} °C …").format(t=auto["kuehlen"]))
                kamera.kuehlen(auto["kuehlen"], abbruch=lauf._abbruch)
            for wert, fn in ((auto.get("gain"), "gain_setzen"), (auto.get("offset"), "offset_setzen"),
                             (auto.get("binning"), "binning_setzen")):
                if wert is not None:
                    getattr(kamera, fn)(wert)
            return lauf.ausfuehren()

        def fertig(_):
            self.a_start.setEnabled(True); self.a_stopp.setEnabled(False)
            self._lauf = None
        if self._im_hintergrund(laufen, fertig):
            self._lauf = lauf
            self._worker.failed.connect(lambda _m: fertig(None))
            self.a_start.setEnabled(False); self.a_stopp.setEnabled(True)

    def _automatik(self):
        """Die Einstellungen aus „Kamera und Automatik“ als Schlüsselwörter für den Lauf bzw.
        den Server. Nicht gesetzte Werte fehlen (kein erfundener Standard)."""
        a = {}
        if self.k_kuehlen.isChecked():
            a["kuehlen"] = self.k_temp.value()
        for schluessel, w in (("gain", self.k_gain), ("offset", self.k_offset)):
            if w.value() >= 0:
                a[schluessel] = w.value()
        if self.k_bin.value() > 0:
            a["binning"] = self.k_bin.value()
        if self.af_lights.value():
            a["af_alle_lights"] = self.af_lights.value()
        if self.af_minuten.value():
            a["af_minuten"] = self.af_minuten.value()
        if self.af_temp.value():
            a["af_temperatur"] = self.af_temp.value()
        if self.af_filter.isChecked():
            a["af_filterwechsel"] = True
        if self.af_hfr.value():
            a["af_hfr_anstieg"] = float(self.af_hfr.value())
        mond = {k: w.value() for k, w in (("mond_max_hoehe", self.m_hoehe),
                                           ("mond_min_abstand", self.m_abstand),
                                           ("mond_max_beleuchtung", self.m_licht)) if w.value() >= 0}
        a.update(mond)
        if self.b_hoehe.value() or self.b_daemmerung.currentData() or mond:
            a["ort"] = (self.b_breite.value(), self.b_laenge.value())
            if self.b_hoehe.value():
                a["min_hoehe"] = self.b_hoehe.value()
            if self.b_daemmerung.currentData():
                a["daemmerung"] = self.b_daemmerung.currentData()
        if self.b_ende_an.isChecked():
            a["ende_utc"] = _naechste_ortszeit_utc(self.b_ende.time().hour(), self.b_ende.time().minute())
        if self.g_verloren.currentData() != "wiederholen":
            a["stern_verloren"] = self.g_verloren.currentData()
        return a

    def _phd2_gewuenscht(self):
        return bool(self.g_host.text().strip())

    def _flats(self):
        kamera = self._geraet("camera", "Kamera")
        ordner = self.a_ordner.text().strip()
        if kamera is None or not ordner:
            self._schreiben(tr("Für Flats bitte eine Kamera verbinden und einen Zielordner wählen."))
            return
        import flatassistent
        lf = self._geraete.get("covercalibrator")
        rad = self._geraete.get("filterwheel")
        filter_ = self.plan.cellWidget(0, 3).currentData() if self.plan.rowCount() else None
        self._im_hintergrund(
            lambda log: flatassistent.flats(kamera, self.fl_anzahl.value(), ordner, leuchtfeld=lf,
                                            helligkeit=self.fl_hell.value() if lf is not None else None,
                                            filterrad=rad, filter=filter_, log=log),
            lambda erg: self._schreiben(tr("{n} Flats mit {t:.4g} s gespeichert.").format(n=len(erg[1]), t=erg[0])))

    # ------------------------------------------------------------------ ForgePix-Server ----
    def _seite_fern(self):
        seite = QWidget(); lay = QVBoxLayout(seite)
        hinweis = QLabel(tr(
            "Ein ForgePix am Teleskop-Rechner steuern, der dort ohne Fenster als Aufnahme-Server "
            "läuft (Start dort: forgepix --aufnahme-server 0.0.0.0:11120, Token über die "
            "Umgebungsvariable FORGEPIX_TOKEN). Plan, Kamera und Automatik kommen aus dem Reiter "
            "„Eigene Geräte“; die Geräte selbst verbindet der Server bei sich."))
        hinweis.setWordWrap(True); lay.addWidget(hinweis)
        zeile = QHBoxLayout()
        self.s_host = QLineEdit("127.0.0.1")
        self.s_port = QSpinBox(); self.s_port.setRange(1, 65535); self.s_port.setValue(11120)
        self.s_token = QLineEdit(); self.s_token.setEchoMode(QLineEdit.Password)
        self.s_token.setPlaceholderText(tr("Token"))
        suchen = QPushButton(tr("Im Netz suchen")); verbinden = QPushButton(tr("Verbinden"))
        verbinden.setObjectName("primary")
        for w in (QLabel(tr("Rechner")), self.s_host, QLabel(tr("Port")), self.s_port, self.s_token, suchen, verbinden):
            zeile.addWidget(w)
        lay.addLayout(zeile)
        form = QFormLayout()
        zeile = QHBoxLayout()
        self.s_art = QComboBox(); self.s_art.addItem("ASCOM Alpaca", "alpaca"); self.s_art.addItem("INDI", "indi")
        self.s_ghost = QLineEdit("127.0.0.1"); self.s_gport = QSpinBox(); self.s_gport.setRange(1, 65535); self.s_gport.setValue(11111)
        for w in (self.s_art, QLabel(tr("Geräte-Rechner (aus Sicht des Servers)")), self.s_ghost, self.s_gport):
            zeile.addWidget(w)
        form.addRow(tr("Geräte"), zeile)
        self.s_wahl = QLineEdit("camera=0, filterwheel=0, focuser=0, telescope=0")
        form.addRow(tr("Auswahl (Typ=Nummer oder INDI-Name)"), self.s_wahl)
        self.s_phd2 = QCheckBox(tr("PHD2 auf dem Teleskop-Rechner benutzen (Port 4400)"))
        form.addRow("", self.s_phd2)
        self.s_ordner, ordner_zeile = self._ordner_feld()
        form.addRow(tr("Bilder hierher holen"), ordner_zeile)
        lay.addLayout(form)
        zeile = QHBoxLayout()
        k_geraete = QPushButton(tr("Geräte dort verbinden"))
        k_start = QPushButton(tr("Plan dort starten")); k_start.setObjectName("primary")
        k_stopp = QPushButton(tr("Stopp")); k_status = QPushButton(tr("Status"))
        k_holen = QPushButton(tr("Bilder holen"))
        self.s_auto = QCheckBox(tr("alle 10 s holen"))
        for w in (k_geraete, k_start, k_stopp, k_status, k_holen, self.s_auto):
            zeile.addWidget(w)
        zeile.addStretch(1)
        lay.addLayout(zeile)
        self.s_status = QLabel(tr("Nicht verbunden.")); self.s_status.setWordWrap(True)
        self.s_status.setTextFormat(Qt.PlainText)
        lay.addWidget(self.s_status, 1)
        # — Dieser Rechner als Server: bis 29.11.2026 nur über die Kommandozeile startbar —
        gruppe = QGroupBox(tr("Diesen Rechner zum Aufnahme-Server machen"))
        gf = QFormLayout(gruppe)
        self.eigen_netz = QCheckBox(tr("Im Netz erreichbar (sonst nur von diesem Rechner)"))
        gf.addRow("", self.eigen_netz)
        self.eigen_port = QSpinBox(); self.eigen_port.setRange(1, 65535); self.eigen_port.setValue(11120)
        gf.addRow(tr("Port"), self.eigen_port)
        self.eigen_token = QLineEdit(); self.eigen_token.setEchoMode(QLineEdit.Password)
        self.eigen_token.setPlaceholderText(tr("im Netz Pflicht, mindestens 12 Zeichen"))
        gf.addRow(tr("Token"), self.eigen_token)
        self.eigen_ordner, eigen_zeile = self._ordner_feld()
        gf.addRow(tr("Bilder hier speichern"), eigen_zeile)
        zeile = QHBoxLayout()
        self.eigen_start = QPushButton(tr("Server starten")); self.eigen_start.setObjectName("primary")
        self.eigen_stopp = QPushButton(tr("Server beenden"))
        zeile.addWidget(self.eigen_start); zeile.addWidget(self.eigen_stopp); zeile.addStretch(1)
        gf.addRow(zeile)
        self.eigen_status = QLabel(_server_zustand()); self.eigen_status.setWordWrap(True)
        gf.addRow(self.eigen_status)
        self.eigen_start.clicked.connect(self._eigen_server_starten)
        self.eigen_stopp.clicked.connect(self._eigen_server_beenden)
        # vor die Statuszeile: die dehnt sich, und darunter landete der Block am Fensterende
        lay.insertWidget(lay.indexOf(self.s_status), gruppe)
        self._eigen_gruppe = gruppe
        suchen.clicked.connect(self._fern_suchen)
        verbinden.clicked.connect(lambda: self._fern_befehl("status"))
        k_status.clicked.connect(lambda: self._fern_befehl("status"))
        k_geraete.clicked.connect(lambda: self._fern_befehl("geraete"))
        k_start.clicked.connect(lambda: self._fern_befehl("plan"))
        k_stopp.clicked.connect(lambda: self._fern_befehl("stopp"))
        k_holen.clicked.connect(self._fern_abholen)
        self.s_auto.toggled.connect(lambda an: self._fern_timer.start() if an else self._fern_timer.stop())
        # — Direktbefehle an die Geräte am Server (nur, solange dort kein Plan läuft) —
        zeile = QHBoxLayout()
        zeile.addWidget(QLabel(tr("Direkt:")))
        for text, name, angaben in (
                (tr("Kühlen (Wert aus „Kamera“)"), "kuehlen", lambda: {"ziel": self.k_temp.value()}),
                (tr("Kühlung aus"), "kuehlung_aus", dict),
                (tr("Parken"), "parken", dict), (tr("Entparken"), "entparken", dict),
                (tr("Nachführen an"), "nachfuehren", lambda: {"an": True}),
                (tr("Nachführen aus"), "nachfuehren", lambda: {"an": False}),
                (tr("Kappe auf"), "kappe_auf", dict), (tr("Kappe zu"), "kappe_zu", dict),
                (tr("Licht aus"), "licht_aus", dict),
                (tr("Kuppel auf"), "kuppel_auf", dict), (tr("Kuppel zu"), "kuppel_zu", dict),
                (tr("Kuppel parken"), "kuppel_parken", dict)):
            k = QPushButton(text)
            k.clicked.connect(lambda _=False, n=name, a=angaben: self._fern_aktion(n, a()))
            zeile.addWidget(k)
        zeile.addStretch(1)
        lay.insertLayout(lay.indexOf(self._eigen_gruppe), zeile)
        zeile = QHBoxLayout()
        self.s_wert_aktion = QComboBox()
        for text, name in ((tr("Fokussierer fahren (Position)"), "fokus_fahren"),
                           (tr("Filter wechseln (Name oder Nummer)"), "filter"),
                           (tr("Rotator drehen (Grad)"), "drehen"),
                           (tr("Kuppel auf Azimut (Grad)"), "kuppel_azimut"),
                           (tr("Leuchtfeld an (Helligkeit)"), "licht_an"),
                           (tr("Schwenken (RA Stunden, Dec Grad)"), "schwenken")):
            self.s_wert_aktion.addItem(text, name)
        self.s_wert = QLineEdit(); self.s_wert.setPlaceholderText(tr("Wert, bei Schwenken: 5.59, -5.39"))
        k = QPushButton(tr("Ausführen"))
        k.clicked.connect(self._fern_wert_aktion)
        zeile.addWidget(QLabel(tr("Mit Wert:"))); zeile.addWidget(self.s_wert_aktion)
        zeile.addWidget(self.s_wert, 1); zeile.addWidget(k)
        lay.insertLayout(lay.indexOf(self._eigen_gruppe), zeile)
        return seite

    def _fern_wert_aktion(self):
        name, text = self.s_wert_aktion.currentData(), self.s_wert.text().strip()
        try:
            if name == "schwenken":
                ra, dec = (float(t) for t in text.replace(";", ",").split(","))
                angaben = {"ra_h": ra, "dec": dec}
            elif name == "filter":
                if not text:
                    raise ValueError
                angaben = {"filter": int(text) if text.isdigit() else text}
            else:
                schluessel = {"fokus_fahren": "position", "drehen": "winkel",
                              "kuppel_azimut": "grad", "licht_an": "helligkeit"}[name]
                angaben = {schluessel: float(text.replace(",", "."))}
        except ValueError:
            QMessageBox.warning(self, tr("Aufnahme steuern"),
                                tr("Bitte einen passenden Wert eintragen (Schwenken: RA, Dec)."))
            return
        self._fern_aktion(name, angaben)

    def _fern_aktion(self, name, angaben):
        c = self._fern()
        self._im_hintergrund(lambda log: c.aktion(name, **angaben),
                             lambda antwort: self._schreiben(tr("Am Server: {name} — {antwort}").format(
                                 name=name, antwort=antwort)))

    def _eigen_server_starten(self):
        global _SERVER
        if _SERVER is not None and _SERVER["proc"].poll() is None:
            self.eigen_status.setText(_server_zustand())
            return
        ordner = self.eigen_ordner.text().strip()
        if not ordner:
            QMessageBox.warning(self, tr("Aufnahme steuern"), tr("Bitte einen Ordner für die Bilder wählen."))
            return
        token = self.eigen_token.text()
        netz = self.eigen_netz.isChecked()
        if netz and len(token) < 12:
            QMessageBox.warning(self, tr("Aufnahme steuern"),
                                tr("Im Netz nur mit Token (mindestens 12 Zeichen) — sonst könnte "
                                   "jeder im WLAN die Montierung schwenken."))
            return
        try:
            _SERVER = _server_prozess(ordner, "0.0.0.0" if netz else "127.0.0.1",
                                      self.eigen_port.value(), token or None)
        except (OSError, RuntimeError) as e:
            QMessageBox.warning(self, tr("Aufnahme steuern"), str(e))
            return
        self.eigen_status.setText(_server_zustand())
        self._schreiben(_server_zustand())
        # Der Client-Teil oben zeigt gleich auf diesen Server
        self.s_host.setText("127.0.0.1"); self.s_port.setValue(_SERVER["port"])
        self.s_token.setText(token)

    def _eigen_server_beenden(self):
        _server_beenden()
        self.eigen_status.setText(_server_zustand())
        self._schreiben(_server_zustand())

    def _fern(self):
        import aufnahmeserver
        return aufnahmeserver.Fernsteuerung(self.s_host.text().strip(), self.s_port.value(),
                                            token=self.s_token.text() or None)

    def _fern_suchen(self):
        import aufnahmeserver

        def fertig(liste):
            if liste:
                self.s_host.setText(liste[0][0]); self.s_port.setValue(liste[0][1])
            self._schreiben(tr("{n} ForgePix-Server gefunden.").format(n=len(liste)))
        self._im_hintergrund(lambda log: aufnahmeserver.suchen(), fertig)

    def _fern_wahl(self):
        wahl = {}
        for teil in self.s_wahl.text().split(","):
            if "=" in teil:
                typ, wert = (x.strip() for x in teil.split("=", 1))
                if typ and wert:
                    wahl[typ] = int(wert) if wert.isdigit() else wert
        return wahl

    def _fern_befehl(self, was):
        c = self._fern()

        def befehl(log):
            if was == "geraete":
                return c.geraete_verbinden(protokoll=self.s_art.currentData(), host=self.s_ghost.text().strip(),
                                           port=self.s_gport.value(), geraete=self._fern_wahl(),
                                           phd2={"port": 4400} if self.s_phd2.isChecked() else None)
            if was == "plan":
                schritte = [{"anzahl": s.anzahl, "belichtung": s.belichtung, "typ": s.typ, "filter": s.filter}
                            for s in self._plan_lesen()]
                auto = self._automatik()
                cfg = {"schritte": schritte, "objekt": self.a_objekt.text().strip() or None,
                       "unterordner": "".join(ch for ch in (self.a_objekt.text().strip() or "")
                                              if ch.isalnum() or ch in " _-.") or None,
                       "dither_alle": self.g_dither.value(),
                       "meridian_minuten": self.z_meridian_min.value() if self.z_meridian.isChecked() else None,
                       "ziele": self._ziele if self.z_anfahren.isChecked() else None}
                for k in ("kuehlen", "gain", "offset", "binning", "min_hoehe", "daemmerung", "ort",
                          "mond_max_hoehe", "mond_min_abstand", "mond_max_beleuchtung", "stern_verloren"):
                    if k in auto:
                        cfg[k] = auto[k]
                if "ende_utc" in auto:
                    cfg["ende_utc"] = auto["ende_utc"].isoformat()
                if any(k.startswith("af_") for k in auto):
                    cfg["autofokus"] = {"alle_lights": auto.get("af_alle_lights", 0),
                                        "minuten": auto.get("af_minuten", 0),
                                        "temperatur": auto.get("af_temperatur", 0),
                                        "filterwechsel": auto.get("af_filterwechsel", False),
                                        "hfr_anstieg": auto.get("af_hfr_anstieg", 0),
                                        "schritt": self.f_schritt.value(), "punkte": self.f_punkte.value(),
                                        "belichtung": self.f_belichtung.value()}
                self._fern_ab = 0
                return c.plan_starten(**cfg)
            if was == "stopp":
                return c.stoppen()
            return c.status()

        def fertig(antwort):
            if isinstance(antwort, dict) and "laeuft" in antwort:
                zeilen = [tr("Server verbunden — {stand}").format(
                    stand=tr("Plan läuft") if antwort["laeuft"] else tr("kein Plan läuft")),
                          tr("{f} von {g} Aufnahmen").format(f=antwort["fertig"], g=antwort["gesamt"]),
                          tr("Geräte: {g}").format(g=", ".join(antwort["geraete"]) or "—")]
                if antwort.get("fehler"):
                    zeilen.append("⚠️ " + antwort["fehler"])
                zeilen += antwort.get("meldungen", [])[-8:]
                self.s_status.setText("\n".join(zeilen))
            else:
                self._schreiben(str(antwort))
        self._im_hintergrund(befehl, fertig)

    def _fern_abholen(self):
        ordner = self.s_ordner.text().strip()
        if not ordner:
            self._schreiben(tr("Bitte zuerst einen Ordner zum Abholen wählen."))
            self.s_auto.setChecked(False)
            return
        if self._worker is not None and self._worker.isRunning():
            return
        c = self._fern()
        ab = self._fern_ab

        def fertig(ergebnis):
            pfade, self._fern_ab = ergebnis
            self._schreiben(tr("{n} neue Bilder vom Server geholt.").format(n=len(pfade)))
        if self._im_hintergrund(lambda log: c.neue_bilder_holen(ordner, ab), fertig) and \
                self._ordner_uebernehmen and self.a_uebernehmen.isChecked():
            os.makedirs(ordner, exist_ok=True)
            self._ordner_uebernehmen(ordner)

    # ------------------------------------------------------------------ Montierung/Fokus/PHD2
    def _geraet(self, typ, name):
        g = self._geraete.get(typ)
        if g is None:
            self._schreiben(tr("Kein Gerät verbunden: {name}").format(name=tr(name)))
        return g

    def _montierung_goto(self):
        m = self._geraet("telescope", "Montierung")
        if m is None:
            return
        ra, dec = self.m_ra.value(), self.m_dec.value()
        self._schreiben(tr("Schwenke auf RA {ra:.4f} h, Dec {dec:+.4f}° …").format(ra=ra, dec=dec))
        self._im_hintergrund(lambda log: m.schwenken(ra, dec),
                             lambda pos: self._schreiben(tr("Angekommen: RA {0:.4f} h, Dec {1:+.4f}°").format(*pos)))

    def _montierung_nachfuehren(self):
        m = self._geraet("telescope", "Montierung")
        if m is None:
            return
        self._im_hintergrund(lambda log: m.nachfuehren(not m.nachfuehrung()),
                             lambda an: self._schreiben(tr("Nachführung: {zustand}").format(
                                 zustand=tr("an") if an else tr("aus"))))

    def _montierung(self, was):
        m = self._geraet("telescope", "Montierung")
        if m is None:
            return
        self._im_hintergrund(lambda log: getattr(m, was)(),
                             lambda _: self._schreiben(tr("Montierung: {was} erledigt").format(was=tr(was))))

    def _autofokus(self):
        k = self._geraet("camera", "Kamera")
        f = self._geraet("focuser", "Fokussierer")
        if k is None or f is None:
            return
        schritt, punkte, dauer = self.f_schritt.value(), self.f_punkte.value(), self.f_belichtung.value()

        def fertig(e):
            self.f_ergebnis.setText(tr("Position {pos}, HFR {hfr:.2f} px").format(pos=e["position"], hfr=e["hfr_erwartet"]))
        self._im_hintergrund(lambda log: autofokus.autofokus(k, f, schritt, punkte, dauer, log=log), fertig)

    # ------------------------------------------------------------------ Framing/Zentrieren
    def _bildfeld(self):
        return framing.bildfeld(self.z_brenn.value(), self.z_pixel.value(), self.z_b.value(), self.z_h.value())

    def _katalog_und_skala(self):
        import gaia_lokal
        pfad = gaia_lokal.standard_pfad()
        if not os.path.exists(pfad):
            raise ValueError(tr("Kein lokaler Sternkatalog — zuerst im Menü „Sternkatalog“ ein Feld laden."))
        return gaia_lokal.Katalog.laden(pfad, log=lambda *a: None), self._bildfeld()[2]

    def _name_suchen(self):
        name = self.z_name.text().strip()
        if not name:
            return

        def suchen(log):
            from astropy.coordinates import SkyCoord
            k = SkyCoord.from_name(name)              # Sesame (CDS) — braucht Netz
            return float(k.ra.deg), float(k.dec.deg)

        def fertig(radec):
            self.m_ra.setValue(radec[0] / 15.0); self.m_dec.setValue(radec[1])
            self.a_objekt.setText(name)
            self._schreiben(tr("{name}: RA {ra:.4f} h, Dec {dec:+.4f}°").format(name=name, ra=radec[0] / 15.0, dec=radec[1]))
        self._im_hintergrund(suchen, fertig)

    def _panele_berechnen(self):
        try:
            b, h, skala = self._bildfeld()
            self._ziele = framing.panele(self.m_ra.value() * 15.0, self.m_dec.value(), b, h,
                                         self.z_spalten.value(), self.z_zeilen.value(),
                                         self.z_ueber.value() / 100.0, self.z_dreh.value())
        except ValueError as e:
            QMessageBox.warning(self, tr("Aufnahme steuern"), str(e))
            return
        name = self.a_objekt.text().strip()
        if name and len(self._ziele) > 1:
            for z in self._ziele:
                z["name"] = "%s %s" % (name, z["name"])
        elif name:
            self._ziele[0]["name"] = name
        self.z_info.setText(tr("Bildfeld {b:.2f}° × {h:.2f}°, {s:.2f} ″/px, {n} Panele").format(
            b=b, h=h, s=skala, n=len(self._ziele)))
        self._vorschau_zeichnen(b, h)

    def _vorschau_zeichnen(self, b, h):
        """Panele in der Tangentialebene, dazu Sterne aus dem lokalen Katalog, falls vorhanden."""
        import math
        from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
        from PySide6.QtCore import QPointF
        breite, hoehe = self.z_vorschau.width(), self.z_vorschau.height()
        ra0, dec0 = self.m_ra.value() * 15.0, self.m_dec.value()
        spanne = max(b * self.z_spalten.value(), h * self.z_zeilen.value()) * 1.4
        massstab = min(breite, hoehe) / max(spanne, 1e-6)

        def punkt(ra, dec):
            a0, d0, a, d = map(math.radians, (ra0, dec0, ra, dec))
            c = math.sin(d0) * math.sin(d) + math.cos(d0) * math.cos(d) * math.cos(a - a0)
            xi = math.cos(d) * math.sin(a - a0) / c
            eta = (math.cos(d0) * math.sin(d) - math.sin(d0) * math.cos(d) * math.cos(a - a0)) / c
            return QPointF(breite / 2 - math.degrees(xi) * massstab, hoehe / 2 - math.degrees(eta) * massstab)
        bild = QPixmap(breite, hoehe); bild.fill(QColor("#0b0b10"))
        maler = QPainter(bild)
        try:
            import gaia_lokal
            pfad = gaia_lokal.standard_pfad()
            if os.path.exists(pfad):
                kat = gaia_lokal.Katalog.laden(pfad, log=lambda *a: None)
                treffer = kat.kegelsuche(ra0, dec0, spanne / 1.2, max_mag=12.0)
                maler.setPen(QPen(QColor("#cfd2cd")))
                for ra, dec, g in zip(treffer["ra"], treffer["dec"], treffer["g_mag"]):
                    q = punkt(float(ra), float(dec))
                    r = max(0.6, 3.0 - 0.25 * (float(g) - 6))
                    maler.drawEllipse(q, r, r)
        except Exception as e:                           # noqa: BLE001 — Vorschau ohne Sterne
            self._schreiben(tr("Vorschau ohne Sterne: {e}").format(e=e))
        maler.setPen(QPen(QColor("#e5a50a"), 1.5))
        th = math.radians(self.z_dreh.value())
        for z in self._ziele:
            mitte = punkt(z["ra_h"] * 15.0, z["dec"])
            ecken = []
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                x, y = sx * b / 2 * massstab, sy * h / 2 * massstab
                ecken.append(QPointF(mitte.x() + x * math.cos(th) - y * math.sin(th),
                                     mitte.y() + x * math.sin(th) + y * math.cos(th)))
            maler.drawPolygon(QPolygonF(ecken))
        maler.end()
        self.z_vorschau.setPixmap(bild)

    def _jetzt_zentrieren(self):
        k = self._geraet("camera", "Kamera")
        m = self._geraet("telescope", "Montierung")
        if k is None or m is None:
            return
        try:
            katalog, skala = self._katalog_und_skala()
        except ValueError as e:
            QMessageBox.warning(self, tr("Aufnahme steuern"), str(e))
            return
        ra, dec = self.m_ra.value(), self.m_dec.value()
        self._im_hintergrund(lambda log: zentrieren.zentrieren(k, m, ra, dec, katalog, skala, log=log),
                             lambda e: self._schreiben(tr("Zentriert: {a:.2f}′ vom Ziel nach {n} Versuchen").format(
                                 a=e["abstand_bogenmin"], n=e["versuche"])))

    def _phd2(self):
        ziel = (self.g_host.text().strip(), self.g_port.value())
        alt = getattr(self, "_phd2_verbindung", None)
        if alt is None or (alt.host, alt.port) != ziel:
            if alt is not None:
                alt.schliessen()
            self._phd2_verbindung = phd2.Phd2(*ziel)
        return self._phd2_verbindung

    def _phd2_befehl(self, was):
        p = self._phd2()

        def befehl(log):
            if was == "start":
                p.guiding_starten()
            return p.zustand()
        self._im_hintergrund(befehl, lambda z: self.g_status.setText(tr("PHD2: {z}").format(z=z)))

    def _alpaca_stopp(self):
        if self._lauf is not None:
            self._lauf.abbrechen()
            self._schreiben(tr("Stopp angefordert — die laufende Belichtung wird abgebrochen."))

    # ------------------------------------------------------------------ N.I.N.A. ----------
    def _seite_nina(self):
        seite = QWidget(); lay = QVBoxLayout(seite)
        hinweis = QLabel(tr(
            "Ein vorhandenes N.I.N.A. (Windows) von hier aus steuern. Dort muss das Plugin "
            "„Advanced API“ installiert und eingeschaltet sein."))
        hinweis.setWordWrap(True); lay.addWidget(hinweis)
        zeile = QHBoxLayout()
        self.n_host = QLineEdit("127.0.0.1")
        self.n_port = QSpinBox(); self.n_port.setRange(1, 65535); self.n_port.setValue(nina.STANDARD_PORT)
        verbinden = QPushButton(tr("Verbinden")); verbinden.setObjectName("primary")
        zeile.addWidget(QLabel(tr("Rechner"))); zeile.addWidget(self.n_host, 1)
        zeile.addWidget(QLabel(tr("Port"))); zeile.addWidget(self.n_port); zeile.addWidget(verbinden)
        lay.addLayout(zeile)
        self.n_status = QLabel(tr("Nicht verbunden.")); self.n_status.setWordWrap(True)
        self.n_status.setTextFormat(Qt.PlainText)
        lay.addWidget(self.n_status, 1)
        zeile = QHBoxLayout()
        start = QPushButton(tr("Ablaufplan starten")); stopp = QPushButton(tr("Ablaufplan stoppen"))
        status = QPushButton(tr("Status"))
        self.n_test = QDoubleSpinBox(); self.n_test.setRange(0.001, 3600.0); self.n_test.setValue(2.0)
        self.n_test.setSuffix(" s")
        test = QPushButton(tr("Testaufnahme"))
        for w in (start, stopp, status, self.n_test, test):
            zeile.addWidget(w)
        zeile.addStretch(1)
        lay.addLayout(zeile)
        form = QFormLayout()
        self.n_ordner, ordner_zeile = self._ordner_feld()
        form.addRow(tr("Zielordner"), ordner_zeile)
        lay.addLayout(form)
        zeile = QHBoxLayout()
        holen = QPushButton(tr("Gespeicherte Bilder abholen"))
        self.n_auto = QCheckBox(tr("alle 15 s automatisch abholen"))
        zeile.addWidget(holen); zeile.addWidget(self.n_auto); zeile.addStretch(1)
        lay.addLayout(zeile)
        hinweis = QLabel(tr(
            "Testaufnahmen liefert N.I.N.A. nur als Vorschaubild. Rohdaten zum Stapeln gibt es für "
            "Bilder, die ein Ablaufplan in N.I.N.A. gespeichert hat."))
        hinweis.setWordWrap(True); lay.addWidget(hinweis)

        verbinden.clicked.connect(self._nina_verbinden)
        start.clicked.connect(lambda: self._nina_befehl("start"))
        stopp.clicked.connect(lambda: self._nina_befehl("stop"))
        status.clicked.connect(lambda: self._nina_befehl("status"))
        test.clicked.connect(self._nina_test)
        holen.clicked.connect(self._nina_abholen)
        self.n_auto.toggled.connect(lambda an: self._nina_timer.start() if an else self._nina_timer.stop())
        return seite

    def _nina(self):
        return nina.Nina(self.n_host.text(), self.n_port.value())

    def _nina_verbinden(self):
        n = self._nina()

        def abfragen(log):
            return n.version(), n.geraete()

        def fertig(ergebnis):
            version, geraete = ergebnis
            zeilen = [tr("N.I.N.A. {nina}, Advanced API {api}").format(**version)]
            for name, g in geraete.items():
                zeilen.append("  %s: %s" % (name, g["name"] if g["verbunden"] else tr("nicht verbunden")))
            self.n_status.setText("\n".join(zeilen))
        self._im_hintergrund(abfragen, fertig)

    def _nina_befehl(self, was):
        n = self._nina()

        def befehl(log):
            if was == "start":
                n.sequenz_start()
            elif was == "stop":
                n.sequenz_stop()
            return nina.sequenz_zusammenfassung(n.sequenz_status())
        self._im_hintergrund(befehl, self._schreiben)

    def _nina_test(self):
        import tempfile
        n = self._nina()
        dauer = self.n_test.value()
        ziel = os.path.join(tempfile.gettempdir(), "forgepix_nina_vorschau.png")
        self._im_hintergrund(lambda log: n.testaufnahme(dauer, ziel),
                             lambda pfad: self.vorschau.setPixmap(
                                 QPixmap(pfad).scaledToWidth(480, Qt.SmoothTransformation)))

    def _nina_abholen(self):
        ordner = self.n_ordner.text().strip()
        if not ordner:
            self._schreiben(tr("Bitte zuerst einen Zielordner wählen."))
            self.n_auto.setChecked(False)
            return
        if self._worker is not None and self._worker.isRunning():
            return                                       # der Takt wartet einfach auf die nächste Runde
        n = self._nina()
        schon = self._nina_schon

        def holen(log):
            return n.neue_bilder_holen(ordner, schon)

        def fertig(neu):
            self._schreiben(tr("{n} neue Bilder abgeholt.").format(n=len(neu)))
        self._im_hintergrund(holen, fertig)

    def closeEvent(self, event):
        self._nina_timer.stop()
        self._fern_timer.stop()
        self._indi_schliessen()
        if getattr(self, "_phd2_verbindung", None) is not None:
            self._phd2_verbindung.schliessen()
        if self._lauf is not None:
            self._lauf.abbrechen()
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(5000)
        super().closeEvent(event)
