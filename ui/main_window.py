#!/usr/bin/env python3
"""
ui/main_window.py — ForgePix-Hauptfenster (PySide6).

Start-Auswahl der Module, Schritt-für-Schritt-Wizard, alle Einstellungen, Live-Log
und Ergebnis-Vorschau. Ruft focus_cull_stack.py als Subprozess auf (streamt stdout/stderr live).
Einstiegspunkt: focus_stack_gui.py (dünner Launcher) bzw. ForgePix.app.
"""
import os
import re
import sys
import tempfile

from i18n import tr, set_language, available_languages, current_language
from constants import to_uint8, RAW_EXTS, imread, imwrite



from PySide6.QtCore import Qt, QProcess, QProcessEnvironment, QSize, QTimer
from PySide6.QtGui import (QPixmap, QFont, QIcon, QShortcut, QKeySequence, QAction)
from PySide6.QtWidgets import (
    QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout, QGridLayout,
    QGroupBox, QLabel, QLineEdit, QPushButton, QFileDialog, QPlainTextEdit,
    QDoubleSpinBox, QSpinBox, QCheckBox, QMessageBox, QSplitter, QFrame, QComboBox,
    QScrollArea, QProgressBar, QToolButton, QDialog, QSlider, QStackedWidget,
    QMenu, QInputDialog, QSizePolicy,
)

try:
    import cv2  # robuste Vorschau (auch 16-bit TIFF)
    import numpy as np
except Exception:
    cv2 = None
    np = None
FRAME_RE = re.compile(r"\b(\d+)\s*/\s*(\d+)\b")

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
from ui.appinfo import SCRIPT, ICON, ICON_PNG, APP_NAME, _cache_path  # noqa: E402,F401


from ui.theme import THEME
from ui.welcome import WelcomeMixin
from ui.settings_io import SettingsMixin, app_settings
from ui.export import ExportMixin
from ui.result_view import ResultMixin
from ui.project_workflow import ProjectMixin
from ui.components import (CompareSlider, AdjustDialog, RetouchDialog, ControlPointDialog,
                           help_btn, _row, reveal_in_files, open_path, notify, CollapsibleSection)


from ui.workers import _AnalyzeWorker, _ToolWorker, _UpdateChecker, _version_newer  # noqa: F401


class MainWindow(WelcomeMixin, SettingsMixin, ExportMixin, ResultMixin, ProjectMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("ForgePix — Astrofotos einfach entwickeln"))
        self.resize(1440, 900)  # großzügig, damit nichts abgeschnitten ist
        if os.path.isfile(ICON):
            self.setWindowIcon(QIcon(ICON))
        elif os.path.isfile(ICON_PNG):
            self.setWindowIcon(QIcon(ICON_PNG))
        self.proc = None
        self.setAcceptDrops(True)

        # Setup-Dialog (Sprache + KI + Server) — sammelt alle Configs an einem Ort
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle(tr("Setup"))
        self.settings_dialog.resize(560, 420)
        self._settings_lay = QVBoxLayout(self.settings_dialog)

        # Top-Level: Seite 0 = Modul-Auswahl (Start), Seite 1 = Arbeitsbereich
        self.top_stack = QStackedWidget()
        self.setCentralWidget(self.top_stack)
        self.welcome = self._build_welcome()
        self.top_stack.addWidget(self.welcome)          # Index 0

        root = QWidget()
        self.top_stack.addWidget(root)                  # Index 1
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(12)

        # Header mit Logo + Name
        header = QHBoxLayout()
        header.setSpacing(8)
        self.modules_btn = QPushButton(tr("◀ Module"))
        self.modules_btn.setToolTip(tr("Zur Modul-Auswahl zurück"))
        self.modules_btn.clicked.connect(lambda: self.top_stack.setCurrentIndex(0))
        header.addWidget(self.modules_btn)
        logo = QLabel()
        if os.path.isfile(ICON_PNG):
            logo.setPixmap(QPixmap(ICON_PNG).scaled(42, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        try:
            from constants import VERSION as _VER
        except Exception:
            _VER = ""
        # Titel-Block: Name groß + Untertitel darunter (wirkt hochwertiger)
        tblock = QVBoxLayout(); tblock.setSpacing(0)
        trow = QHBoxLayout(); trow.setSpacing(6)
        title = QLabel("ForgePix"); title.setStyleSheet("font-size:21px;font-weight:800;letter-spacing:0.3px;")
        ver = QLabel(f"v{_VER}"); ver.setStyleSheet("color:#6f6a85;font-size:11px;")
        trow.addWidget(title); trow.addWidget(ver); trow.addStretch(1)
        subtitle = QLabel(tr("Computational Photography Suite"))
        subtitle.setStyleSheet("color:#7bd36a;font-size:11px;letter-spacing:0.4px;")
        tblock.addLayout(trow); tblock.addWidget(subtitle)
        header.addSpacing(6); header.addWidget(logo); header.addSpacing(10); header.addLayout(tblock)
        header.addStretch(1)
        task_lbl = QLabel(tr("Aufgabe:")); task_lbl.setStyleSheet("color:#908aa0;")
        header.addWidget(task_lbl)
        self.task_box = QComboBox()
        self.task_box.addItems([tr("🔬 Makro (Fokus)"), tr("🌌 Astro (Sterne)"),
                                tr("🌗 Hybrid (Mosaik)"), tr("📷 Langzeitbelichtung"),
                                tr("📸 HDR (Belichtungsreihe)")])
        # 0=Makro, 1=Astro, 2=Hybrid, 3=Langzeit, 4=HDR
        self.task_box.currentIndexChanged.connect(lambda _i: self._set_task())
        header.addWidget(self.task_box)
        header.addSpacing(14)
        mode_lbl = QLabel(tr("Modus:")); mode_lbl.setStyleSheet("color:#908aa0;")
        header.addWidget(mode_lbl)
        self.mode_box = QComboBox()
        self.mode_box.addItems([tr("🌱 Anfänger"), tr("🛠️ Profi")])  # 0=Anfänger, 1=Profi
        self.mode_box.currentIndexChanged.connect(lambda _i: self._apply_visibility())
        header.addWidget(self.mode_box)
        header.addSpacing(12)
        kbd_btn = QPushButton("⌨️")
        kbd_btn.setToolTip(tr("Tastenkürzel anzeigen (F1)"))
        kbd_btn.setFixedWidth(44)
        kbd_btn.clicked.connect(self._show_shortcuts)
        header.addWidget(kbd_btn)
        setup_btn = QPushButton(tr("⚙  Setup"))
        setup_btn.setToolTip(tr("Sprache, KI-Server und weitere Einstellungen"))
        setup_btn.clicked.connect(self.settings_dialog.show)
        header.addWidget(setup_btn)
        equipment_btn = QPushButton(tr("Ausrüstung"))
        equipment_btn.clicked.connect(self.open_equipment)
        header.addWidget(equipment_btn)
        outer.addLayout(header)
        # Statuszeile statt nur grünem Strich — zeigt echten Fortschritt
        self.status_bar = QFrame(); self.status_bar.setFixedHeight(26)
        sbl = QHBoxLayout(self.status_bar); sbl.setContentsMargins(12, 0, 12, 0)
        self.status_dot = QLabel("●"); self.status_dot.setStyleSheet("color:#4caf50;font-size:13px;")
        self.status_lbl = QLabel(tr("Bereit")); self.status_lbl.setStyleSheet("color:#cfd2cd;font-size:12px;")
        sbl.addWidget(self.status_dot); sbl.addSpacing(6); sbl.addWidget(self.status_lbl); sbl.addStretch(1)
        self.status_bar.setStyleSheet("QFrame{background:#1b2a1b;border-bottom:2px solid #4caf50;}")
        outer.addWidget(self.status_bar)

        # Sprache — wandert ins Setup-Menü
        self.lang_box = QComboBox()
        self._lang_codes = [c for c, _n in available_languages()]
        for _c, _n in available_languages():
            self.lang_box.addItem(_n)
        if current_language() in self._lang_codes:
            self.lang_box.setCurrentIndex(self._lang_codes.index(current_language()))
        self.lang_box.currentIndexChanged.connect(self._on_language)
        self._settings_lay.addLayout(_row(tr("Sprache:"), self.lang_box))
        # Anfänger/Profi auch im Setup (synchron mit der Kopfzeile)
        self.set_mode = QComboBox()
        self.set_mode.addItems([tr("🌱 Anfänger"), tr("🛠️ Profi")])
        self.set_mode.setCurrentIndex(self.mode_box.currentIndex())
        self.set_mode.currentIndexChanged.connect(self.mode_box.setCurrentIndex)
        self.mode_box.currentIndexChanged.connect(self.set_mode.setCurrentIndex)
        self._settings_lay.addLayout(_row(tr("Modus:"), self.set_mode,
                                          tr("Anfänger = ein Klick. Profi = alle Regler + Wizard.")))

        # Beim Start dezent auf neue Versionen prüfen (nur GitHub-Releases-API, abschaltbar)
        self.chk_updates = QCheckBox(tr("Beim Start auf Updates prüfen"))
        self.chk_updates.setToolTip(tr("Fragt einmal beim Start die GitHub-Releases ab und zeigt "
                                       "einen Hinweis, wenn eine neuere Version vorliegt. Keine Daten gesendet."))
        self.chk_updates.setChecked(
            app_settings().value("check_updates", "1") != "0")
        self.chk_updates.toggled.connect(
            lambda on: app_settings().setValue("check_updates", "1" if on else "0"))
        self._settings_lay.addWidget(self.chk_updates)

        # Externe Tools (optional) — Pfade frei einstellbar; leer = automatisch suchen
        try:
            import tools_engine as _te
            import siril_engine as _se
            import cosmicclarity_engine as _cc
            gx_def, sn_def, si_def = (_te.find_graxpert() or "", _te.find_starnet() or "",
                                      _se.find_siril() or "")
            cc_def = _cc.find_cli() or ""
        except Exception:
            gx_def = sn_def = si_def = cc_def = ""
        g_tools = QGroupBox(tr("Externe Tools (optional)"))
        gt = QGridLayout(g_tools)
        self.graxpert_path = QLineEdit(gx_def)
        self.graxpert_path.setPlaceholderText(tr("Pfad zu GraXpert (leer = automatisch suchen)"))
        self.starnet_path = QLineEdit(sn_def)
        self.starnet_path.setPlaceholderText(tr("Pfad zu StarNet++ (leer = automatisch suchen)"))
        self.siril_path = QLineEdit(si_def)
        self.siril_path.setPlaceholderText(tr("Pfad zu siril-cli (leer = automatisch suchen)"))
        self.cosmicclarity_path = QLineEdit(cc_def)
        self.cosmicclarity_path.setPlaceholderText(tr("Pfad zu Cosmic Clarity (leer = automatisch suchen)"))
        for r, (lab, edit) in enumerate([("GraXpert", self.graxpert_path),
                                         ("StarNet++", self.starnet_path),
                                         ("Siril", self.siril_path),
                                         ("Cosmic Clarity", self.cosmicclarity_path)]):
            btn = QPushButton("…"); btn.setFixedWidth(36)
            btn.clicked.connect(lambda _=False, e=edit: self._pick_file_into(e))
            gt.addWidget(QLabel(lab), r, 0); gt.addWidget(edit, r, 1); gt.addWidget(btn, r, 2)
        # Astrometry.net-API-Key (DEIN eigener Key — lokal in den App-Einstellungen gespeichert,
        # NIE im Code/Repo). Für blindes Online-Plate-Solving im Gaia-PCC-Pfad ohne lokalen Solver.
        self.astrometry_key = QLineEdit()
        self.astrometry_key.setEchoMode(QLineEdit.Password)
        self.astrometry_key.setPlaceholderText(tr("dein Astrometry.net-API-Key (nova.astrometry.net/api)"))
        gt.addWidget(QLabel("Astrometry.net"), 4, 0); gt.addWidget(self.astrometry_key, 4, 1)
        gt.addWidget(help_btn("Optionaler API-Key von nova.astrometry.net (My Profile) für blindes "
                              "Plate-Solving beim ausdrücklich gewählten Gaia-Weißabgleich. "
                              "Dein eigener Key — nur lokal gespeichert, nie geteilt/committet."), 4, 3)
        gt.addWidget(help_btn("Pfade zu deinen installierten Tools. Leer lassen = ForgePix sucht "
                              "selbst (PATH + übliche Orte). GraXpert/StarNet → Ein-Klick in der "
                              "Ergebnis-Leiste; Siril → wählbare Astro-Engine. Alles optional."), 0, 4)
        self._settings_lay.addWidget(g_tools)

        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, 1)

        # ---- linke Spalte: Schritt-für-Schritt-Wizard ----
        left = QWidget()
        left.setMinimumWidth(390)
        left.setMaximumWidth(560)
        lv = QVBoxLayout(left)

        self.STEP_NAMES = [tr("1 · Fotos"), tr("2 · Auswahl & Ausrichtung"),
                           tr("3 · Ergebnis-Optionen")]
        self.crumb = QLabel()
        self.crumb.setStyleSheet("font-weight:bold;color:#7bd36a;")
        lv.addWidget(self.crumb)

        self.wizard = QStackedWidget()
        # eine scrollbare Seite je Schritt (KI liegt jetzt im Setup-Menü)
        self._wiz_lay = []
        for _ in range(3):
            page = QWidget(); play = QVBoxLayout(page)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
            sc.setWidget(page)
            self.wizard.addWidget(sc)
            self._wiz_lay.append(play)
        lv.addWidget(self.wizard, 1)
        p1, p2, p3 = self._wiz_lay

        # Ordner  (Schritt 1)
        g_paths = QGroupBox(tr("Ordner"))
        pg = QVBoxLayout(g_paths)
        self.in_edit = QLineEdit()
        self.in_edit.setPlaceholderText(tr("Ordner mit den Aufnahmen …"))
        # Ordnerwechsel = neues Projekt → Zusatz-Sessions verwerfen (klebten sonst bis App-Neustart
        # an JEDEM weiteren Astro-Lauf)
        self.in_edit.textChanged.connect(self._clear_extra_sessions)
        in_btn = QPushButton(tr("Wählen…")); in_btn.clicked.connect(self.pick_input)
        ih = _row(tr("Eingabe-Ordner"), self.in_edit); ih.addWidget(in_btn)
        pg.addLayout(ih)

        self.work_edit = QLineEdit()
        self.work_edit.setPlaceholderText(tr("leer = <Eingabe>/../stack_work"))
        work_btn = QPushButton(tr("Wählen…")); work_btn.clicked.connect(self.pick_work)
        wh = _row(tr("Arbeits-Ordner"), self.work_edit); wh.addWidget(work_btn)
        pg.addLayout(wh)
        # Erweiterte Ordner-Optionen (im Anfänger-Modus ausgeblendet)
        self.adv_folder = QWidget()
        av = QVBoxLayout(self.adv_folder); av.setContentsMargins(0, 0, 0, 0)
        self.batch = QCheckBox(tr("Batch: jeder Unterordner = eigener Stack"))
        bh = QHBoxLayout(); bh.addWidget(self.batch, 1)
        bh.addWidget(help_btn("Wenn dein Ordner mehrere Foto-Serien in Unterordnern enthält "
                              "(z.B. mehrere Blumen), wird jede Serie einzeln verrechnet. "
                              "Die Automatik erkennt das auch von selbst."))
        av.addLayout(bh)
        self.watch = QCheckBox(tr("Watch-Modus: Ordner beobachten und automatisch stacken"))
        self.watch_settle = QSpinBox(); self.watch_settle.setRange(2, 120); self.watch_settle.setValue(5)
        self.watch_settle.setSuffix(" s"); self.watch_settle.setEnabled(False)
        self.watch.toggled.connect(self.watch_settle.setEnabled)
        wh2 = QHBoxLayout(); wh2.addWidget(self.watch, 1)
        wh2.addWidget(help_btn("Das Tool läuft weiter und verrechnet automatisch, sobald du neue "
                               "Fotos in den Ordner kopierst."))
        av.addLayout(wh2)
        self.live = QCheckBox(tr("Live: jeden neuen Sub sofort dazurechnen"))
        self.live.setEnabled(False)
        self.watch.toggled.connect(self.live.setEnabled)
        wh3 = QHBoxLayout(); wh3.addWidget(self.live, 1)
        wh3.addWidget(help_btn("Rechnet jede neue Aufnahme EINMAL dazu, statt bei jedem Sub "
                               "alles neu zu stapeln. Nach jeder Aufnahme liegt ein aktuelles "
                               "Vorschaubild bereit — beim Aufnehmen zusehen, statt zu warten. "
                               "Gemessen an 12 echten Subs: 2,8 s statt 7,5 s, und der Abstand "
                               "waechst mit jeder weiteren Aufnahme. Das Ergebnis stimmt mit dem "
                               "Stapeln am Ende auf 0,08 Prozent der Bildspanne ueberein. Der "
                               "Zwischenstand wird gesichert: ein Absturz kostet nicht die Nacht."))
        av.addLayout(wh3)
        av.addLayout(_row(tr("Settle-Zeit"), self.watch_settle,
                          tr("Wie viele Sekunden Ruhe (kein neues Foto), bevor automatisch "
                             "verrechnet wird — damit der Kopiervorgang sicher fertig ist.")))
        pg.addWidget(self.adv_folder)
        p1.addWidget(g_paths)

        # Ein-Klick-Automatik (Hauptaktion)
        self.auto_btn = QPushButton(tr("⚡  Automatik — beste Qualität (ein Klick)"))
        self.auto_btn.setToolTip(tr("Ordner wählen, hier klicken. Die KI bestimmt alle Einstellungen, "
                                 "RAW läuft in 16-bit, Ebenen-TIFF fürs Weiterbearbeiten wird erzeugt."))
        self.auto_btn.setMinimumHeight(46)
        self.auto_btn.setObjectName("primary")
        self.auto_btn.setStyleSheet("font-size:14px;")
        self.auto_btn.clicked.connect(lambda: self.run(auto=True))
        p1.addWidget(self.auto_btn)
        hint = QLabel(tr("Für weitere Einstellungen oben in den Profi-Modus wechseln."))
        hint.setObjectName("hint"); hint.setWordWrap(True)
        p1.addWidget(hint)

        # Vorlage (Motiv) — setzt passende Makro-Einstellungen
        self.preset_group = QGroupBox(tr("Vorlage (Motiv)"))
        pgv = QVBoxLayout(self.preset_group)
        pgl = QHBoxLayout()
        self.preset_box = QComboBox()
        self.preset_box.addItems([tr("Standard"), tr("Produkte"), tr("Münzen"), tr("Food")])
        self.preset_box.currentIndexChanged.connect(lambda i: self._apply_preset(i))
        pgl.addWidget(self.preset_box, 1)
        pgl.addWidget(help_btn("Schnellvorlage je Motiv: setzt sinnvolle Werte (Schärfen, "
                               "Ausrichtung, Erkennung). „Produkte/Münzen/Food“ — danach manuell "
                               "feinjustierbar."))
        pgv.addLayout(pgl)
        mk_info = QLabel(tr("Makro/Fokus: mehrere Nahaufnahmen mit Fokus von vorn nach hinten → "
                            "ein durchgehend scharfes Bild. Empfohlen: 10–40 Aufnahmen (so viele, "
                            "bis alles scharf abgedeckt ist), Stativ, gleiche Belichtung."))
        mk_info.setWordWrap(True); mk_info.setStyleSheet("color:#9aa09a;font-size:11px;")
        pgv.addWidget(mk_info)
        p1.addWidget(self.preset_group)

        # RAW-Entwicklung
        g_raw = QGroupBox(tr("RAW-Entwicklung"))
        rg = QGridLayout(g_raw)
        self.raw_dev = QCheckBox(tr("RAWs zu TIFF entwickeln (treu, vor dem Stacking)"))
        self.raw_dev.setChecked(True)
        self.raw_dev.setToolTip(tr("RAW (ARW/NEF/CR2/DNG…) wird mit rawpy entwickelt, damit die "
                                   "ganze Kette in hoher Bit-Tiefe läuft. Nicht-RAW bleibt unberührt."))
        self.raw_wb = QComboBox(); self.raw_wb.addItems(["camera", "auto", "daylight"])
        self.raw_bps = QComboBox(); self.raw_bps.addItems(["16", "8"])
        self.raw_look = QComboBox()
        self.raw_look.addItem(tr("Wie die Kamera"), "kamera")
        self.raw_look.addItem(tr("Neutral (für die Weiterbearbeitung)"), "neutral")
        self.raw_auto_bright = QCheckBox(tr("Auto-Helligkeit (sonst treu)"))
        self.raw_half = QCheckBox(tr("Halbe Auflösung (schneller)"))
        self.raw_demosaic = QComboBox()
        self.raw_demosaic.addItems(["auto", "dht", "dcb", "vng", "ahd", "amaze"])
        self.raw_highlights = QCheckBox(tr("Ausgebrannte Lichter rekonstruieren"))
        # Objektivkorrekturen (lensfun-Auto wenn installiert, sonst manuelle Parameter)
        self.lens_auto = QCheckBox(tr("Objektivkorrektur automatisch (lensfun, wenn installiert)"))
        self.lens_vignette = QDoubleSpinBox(); self.lens_vignette.setRange(0.0, 1.0)
        self.lens_vignette.setSingleStep(0.05); self.lens_vignette.setValue(0.0)
        self.lens_distortion = QDoubleSpinBox(); self.lens_distortion.setRange(-0.5, 0.5)
        self.lens_distortion.setSingleStep(0.02); self.lens_distortion.setValue(0.0)
        self.lens_ca = QDoubleSpinBox(); self.lens_ca.setRange(-0.02, 0.02)
        self.lens_ca.setDecimals(3); self.lens_ca.setSingleStep(0.001); self.lens_ca.setValue(0.0)
        self.raw_farbprofil = QLineEdit()
        self.raw_farbprofil.setPlaceholderText(tr("keins"))
        self.raw_farbprofil_waehlen = QPushButton("…")
        self.raw_farbprofil_waehlen.clicked.connect(self._farbprofil_waehlen)
        self.raw_farbprofil_karte = QPushButton(tr("Aus Farbkarte …"))
        self.raw_farbprofil_karte.clicked.connect(self._farbprofil_aus_karte)
        for w in (self.raw_farbprofil, self.raw_farbprofil_waehlen, self.raw_farbprofil_karte,
                  self.raw_wb, self.raw_bps, self.raw_look, self.raw_auto_bright, self.raw_half,
                  self.raw_demosaic, self.raw_highlights, self.lens_auto,
                  self.lens_vignette, self.lens_distortion, self.lens_ca):
            self.raw_dev.toggled.connect(w.setEnabled)
        rg.addWidget(self.raw_dev, 0, 0, 1, 2)
        rg.addWidget(help_btn("RAW-Dateien (ARW/NEF/CR2/DNG …) werden zuerst schonend in ein "
                              "hochwertiges Bild umgewandelt, damit die volle Qualität fürs "
                              "Bearbeiten erhalten bleibt. Normale JPGs werden direkt verwendet."), 0, 2)
        rg.addWidget(QLabel(tr("Weißabgleich")), 1, 0); rg.addWidget(self.raw_wb, 1, 1)
        rg.addWidget(help_btn("Wie Farben/Weiß interpretiert werden. „camera“ = Einstellung der "
                              "Kamera (empfohlen), „auto“ = Computer schätzt, „daylight“ = Tageslicht."), 1, 2)
        rg.addWidget(QLabel(tr("Bit-Tiefe")), 2, 0); rg.addWidget(self.raw_bps, 2, 1)
        rg.addWidget(help_btn("Wie fein Farbabstufungen gespeichert werden. 16 = höchste Qualität "
                              "zum Bearbeiten (empfohlen), 8 = kleiner, weniger Spielraum."), 2, 2)
        rg.addWidget(self.raw_auto_bright, 3, 0, 1, 2)
        rg.addWidget(help_btn("Hellt das Bild automatisch auf. Aus = originalgetreu (empfohlen)."), 3, 2)
        rg.addWidget(QLabel(tr("Demosaic")), 4, 0); rg.addWidget(self.raw_demosaic, 4, 1)
        rg.addWidget(help_btn("Verfahren, das aus dem Sensor-Mosaik das Farbbild rechnet. „auto/ahd“ "
                              "Standard, „dht“ hohe Qualität, „dcb“ wenig Falschfarbe, „vng“ weich."), 4, 2)
        rg.addWidget(self.raw_half, 5, 0, 1, 2)
        rg.addWidget(help_btn("Entwickelt RAW in halber Größe — schneller, weniger Details. "
                              "Gut zum schnellen Ausprobieren."), 5, 2)
        rg.addWidget(self.raw_highlights, 6, 0, 1, 2)
        rg.addWidget(help_btn("Holt Zeichnung in ausgebrannte Lichter zurück (Kanal-Verhältnis) und "
                              "verhindert magenta Lichter (Entsättigen zu Weiß)."), 6, 2)
        _lens_lab = QLabel(tr("Objektivkorrekturen"))
        _lens_lab.setStyleSheet("color:#7bd36a;font-weight:bold;margin-top:6px;")
        rg.addWidget(_lens_lab, 7, 0, 1, 3)
        rg.addWidget(self.lens_auto, 8, 0, 1, 2)
        rg.addWidget(QLabel(tr("Aussehen")), 11, 0); rg.addWidget(self.raw_look, 11, 1)
        _fp = QHBoxLayout()
        _fp.addWidget(self.raw_farbprofil, 1); _fp.addWidget(self.raw_farbprofil_waehlen)
        _fp.addWidget(self.raw_farbprofil_karte)
        rg.addWidget(QLabel(tr("Farbprofil")), 12, 0); rg.addLayout(_fp, 12, 1)
        rg.addWidget(help_btn("Farben nach einer Farbkarte (X-Rite ColorChecker Classic), wie "
                              "„Kalibrierung“ in Camera Raw: ein Foto mit der Karte im selben Licht "
                              "aufnehmen, „Aus Farbkarte …“ wählen — die Karte wird selbst gefunden. "
                              "Das Profil gilt dann für alle RAWs dieser Aufnahme und ersetzt das "
                              "Aussehen „Wie die Kamera“. Gemessen an einer Fuji X-T4: Farbabstand "
                              "ΔE 2000 von 7,2 auf 2,7 (Kamera-JPEG 9,7)."), 12, 2)
        rg.addWidget(help_btn("„Wie die Kamera“: Helligkeit, Kontrast und Farbe werden an das Bild "
                              "angeglichen, das die Kamera selbst in die RAW-Datei legt — wie Camera Raw "
                              "ab Werk. „Neutral“: dunkler und flacher, für die eigene Bearbeitung. "
                              "HDR-Reihen werden immer neutral entwickelt."), 11, 2)
        rg.addWidget(help_btn("Korrigiert Vignette, Verzeichnung und Farbquerfehler automatisch aus der "
                              "lensfun-Datenbank (wenn lensfunpy installiert und das Objektiv bekannt "
                              "ist). Sonst die manuellen Regler unten nutzen."), 8, 2)
        rg.addWidget(QLabel(tr("Vignette")), 9, 0); rg.addWidget(self.lens_vignette, 9, 1)
        rg.addWidget(help_btn("Manuelle Randabdunklungs-Korrektur (>0 hellt die Ecken auf)."), 9, 2)
        rg.addWidget(QLabel(tr("Verzeichnung / CA")), 10, 0)
        rg.addWidget(self.lens_distortion, 10, 1)
        rg.addWidget(self.lens_ca, 10, 2)
        self.g_raw = g_raw
        p1.addWidget(g_raw)

        # Astro-Modus (Sterne) — eigener Algorithmus
        g_astro = QGroupBox(tr("Astro-Modus (Sterne)"))
        g_astro.setCheckable(True); g_astro.setChecked(False)
        self.astro_group = g_astro
        ar = QGridLayout(g_astro)
        self.astro_method = QComboBox()
        self.astro_method.addItems(["sigma", "winsor", "linearfit", "average", "median", "max"])
        self.astro_kappa = QDoubleSpinBox(); self.astro_kappa.setRange(1.0, 5.0)
        self.astro_kappa.setSingleStep(0.1); self.astro_kappa.setValue(2.5)
        self.astro_register = QCheckBox(tr("Sterne ausrichten")); self.astro_register.setChecked(True)
        self.astro_qc = QCheckBox(tr("Schlechte Subs automatisch aussortieren")); self.astro_qc.setChecked(True)
        self.astro_stretch = QCheckBox(tr("Anzeige strecken (sonst schwarz)")); self.astro_stretch.setChecked(True)
        self.astro_stretch_mode = QComboBox()
        self.astro_stretch_mode.addItem(tr("MTF / Histogramm (Standard, farbneutral)"), "mtf")
        self.astro_stretch_mode.addItem(tr("asinh"), "asinh")
        self.astro_stretch_mode.addItem(tr("GHS (Generalised Hyperbolic)"), "ghs")
        self.astro_local_norm = QCheckBox(tr("Lokale Normalisierung (gegen Gradienten/Mehrfach-Sessions)"))
        self.astro_bg = QCheckBox(tr("Hintergrund/Gradient entfernen"))
        # Womit? Der eingebaute Weg braucht nichts, GraXpert muss installiert sein. Die Option
        # gab es nur auf der Kommandozeile (--astro-bg-backend); in der Oberflaeche war
        # GraXpert allein als separates Werkzeug FUER DAS FERTIGE BILD erreichbar, nicht als
        # Verfahren waehrend des Laufs.
        self.astro_bg_backend = QComboBox()
        self.astro_bg_backend.addItem(tr("eingebaut (RBF/DBE-Stil)"), "own")
        self.astro_bg_backend.addItem(tr("GraXpert"), "graxpert")
        self.astro_fits = QCheckBox(tr("Auch als FITS speichern")); self.astro_fits.setChecked(True)
        self.astro_debayer = QComboBox()
        self.astro_debayer.addItem(tr("Weich und rauscharm"), "bilinear")
        self.astro_debayer.addItem(tr("Scharf (wie Siril)"), "mhc")
        self.astro_align = QComboBox()
        self.astro_align.addItem(tr("Nur Verschiebung (ohne Drehung)"), "shift")
        self.astro_align.addItem(tr("Verschiebung + Drehung (empfohlen)"), "rotate")
        self.astro_align.setCurrentIndex(1)   # Standard: rotate — korrigiert auch Feldrotation
        # Der Kometen-Schalter bleibt SICHTBAR (nicht unter "Erweitert"): wer einen Kometen
        # aufnimmt, braucht genau ihn — und niemand findet ihn, wenn er versteckt ist.
        self.astro_komet = QCheckBox(tr("Komet: auf den Kern ausrichten statt auf die Sterne"))
        # (verschmierte/längliche Sterne); funktioniert auch bei reiner Nachführung. Sicherer Default.
        self.astro_cosmetic = QCheckBox(tr("Hot-/Cold-Pixel entfernen"))
        self.astro_cosmetic.setChecked(True)  # Standard an: entfernt farbige Hot-Pixel-Punkte
        # Filterauswahl aus der Datenbank (core/filters.py) statt zweier fester Eintraege:
        # der Filter bestimmt, WELCHE Emissionslinien ankommen, wie stark entmischt wird und
        # ob eine Palette ueberhaupt eine physikalische Grundlage hat.
        self.astro_filter = QComboBox()
        try:
            import filters as _flt
            for _f in _flt.FILTER:
                self.astro_filter.addItem(_f.name, _f.schluessel)
            self.astro_filter.setCurrentIndex(1)          # UV/IR-Sperrfilter als haeufigster Fall
        except Exception:                                  # Notfall: altes Verhalten
            self.astro_filter.addItem(tr("Kein Filter / Breitband"), "keiner")
            self.astro_filter.addItem(tr("Dual-Band Ha+OIII"), "dual7")
        self.astro_filter.currentIndexChanged.connect(lambda _i: self._filter_hinweis())
        # Sensor- und Streckungs-Werkzeuge (bisher nur auf der Kommandozeile erreichbar)
        self.astro_banding = QDoubleSpinBox(); self.astro_banding.setRange(0.0, 1.0)
        self.astro_banding.setSingleStep(0.1); self.astro_banding.setValue(0.0)
        self.astro_banding_vert = QCheckBox(tr("spaltenweise statt zeilenweise"))
        self.astro_unclip = QCheckBox(tr("Ausgefressene Sternkerne einfärben"))
        self.astro_star_reduce = QDoubleSpinBox(); self.astro_star_reduce.setRange(0.0, 1.0)
        self.astro_star_reduce.setSingleStep(0.1); self.astro_star_reduce.setValue(0.0)
        self.astro_starless_stretch = QDoubleSpinBox()
        self.astro_starless_stretch.setRange(-1.0, 1.0); self.astro_starless_stretch.setSingleStep(0.05)
        self.astro_starless_stretch.setValue(-1.0)          # -1 = aus
        self.astro_color_stretch = QDoubleSpinBox(); self.astro_color_stretch.setRange(0.0, 3.0)
        # 1.0 wie in der Kommandozeile: an, ohne zusaetzliche Farbverstaerkung. Bei 0
        # entsaettigt die kanalweise Streckung die Sterne — an M51 gemessen Farbspreizung
        # 8 statt 25, und 50 % mehr ausgebrannte Flaeche.
        self.astro_color_stretch.setSingleStep(0.1); self.astro_color_stretch.setValue(1.8)
        self.astro_unpurple = QDoubleSpinBox(); self.astro_unpurple.setRange(0.0, 1.0)
        self.astro_unpurple.setSingleStep(0.1); self.astro_unpurple.setValue(0.0)
        self.dark_skalieren = QCheckBox(tr("Dark auf die Belichtungszeit der Lights umrechnen"))
        self.astro_synthstar = QCheckBox(tr("Sternformen neu setzen (rund)"))
        self.astro_hg_denoise = QDoubleSpinBox(); self.astro_hg_denoise.setRange(0.0, 1.0)
        self.astro_hg_denoise.setSingleStep(0.1); self.astro_hg_denoise.setValue(0.0)
        self.astro_nebelkontrast = QDoubleSpinBox(); self.astro_nebelkontrast.setRange(0.0, 4.0)
        self.astro_nebelkontrast.setSingleStep(0.5); self.astro_nebelkontrast.setValue(0.0)
        self.astro_unmix = QDoubleSpinBox(); self.astro_unmix.setRange(-1.0, 0.5)
        self.astro_unmix.setSingleStep(0.02); self.astro_unmix.setValue(-1.0)   # -1 = vom Filter

        # DAU-Weg: EINE Auswahl in Klartext setzt alle Regler darunter. Wer es genauer will,
        # klappt „Erweitert" auf — dann stehen dieselben Werte einzeln zur Verfuegung.
        # Die Zahlen stammen aus den Messungen an echten Dual-Band-Daten (siehe CHANGELOG).
        self.astro_stil = QComboBox()
        self.astro_stil.addItem(tr("Naturgetreu (Standard)"), "natur")
        self.astro_stil.addItem(tr("Nebel betonen — mehr Farbe, dezentere Sterne"), "nebel")
        self.astro_stil.addItem(tr("Sterne betonen"), "sterne")
        self.astro_stil.addItem(tr("Sensorfehler stark bereinigen"), "sauber")
        self.astro_stil.addItem(tr("Eigene Werte (Erweitert)"), "eigen")
        self.astro_stil.currentIndexChanged.connect(lambda _i: self._stil_anwenden())
        self.astro_erweitert = QCheckBox(tr("Erweitert: Einzelwerte anzeigen"))
        self.astro_erweitert.toggled.connect(self._erweitert_umschalten)
        self.astro_palette = QComboBox()
        self.astro_palette.addItem(tr("HOO — naturgetreu (Dual-Band)"), "hoo")
        self.astro_palette.addItem(tr("Bicolor — warm/natürlich"), "bicolor")
        self.astro_palette.addItem(tr("Foraxx — dynamisch"), "foraxx")
        self.astro_palette.addItem(tr("SHO Gold — synthetischer Hubble-Look"), "sho")
        self.astro_palette.currentIndexChanged.connect(lambda _i: self._rerender_palette())
        self.astro_filter.currentIndexChanged.connect(lambda _i: self._palette_verfuegbarkeit())
        # Starless-Regler: nach einem Starless-Workflow Nebel-Boost + Stern-Stärke SOFORT neu mischen
        self._starless_dir = None
        self.starless_neb = QDoubleSpinBox(); self.starless_neb.setRange(0.0, 1.5)
        self.starless_neb.setSingleStep(0.1); self.starless_neb.setValue(1.0); self.starless_neb.setEnabled(False)
        self.starless_neb.setToolTip(tr("Nebel-Boost im Starless-Ergebnis: 0 = flach, 1 = voll. "
                                        "Wirkt sofort (kein neues StarNet)."))
        self.starless_stars = QDoubleSpinBox(); self.starless_stars.setRange(0.0, 1.5)
        self.starless_stars.setSingleStep(0.1); self.starless_stars.setValue(1.0); self.starless_stars.setEnabled(False)
        self.starless_stars.setToolTip(tr("Stern-Stärke im Starless-Ergebnis: 0 = ohne Sterne, "
                                          "1 = volle Sterne, höher = kräftiger."))
        self.starless_neb.valueChanged.connect(lambda _v: self._recombine_starless())
        self.starless_stars.valueChanged.connect(lambda _v: self._recombine_starless())
        self.astro_drizzle = QComboBox()
        self.astro_drizzle.addItem(tr("Originalgröße (1×)"), 1)
        self.astro_drizzle.addItem(tr("2× (feineres Sampling)"), 2)
        # Neue Pro-Optionen (v1.21): echtes Drizzle, TPS-Feinregistrierung, PCC, GHS-Regler
        self.astro_drizzle_true = QCheckBox(tr("Drizzle aus den Originalmessungen"))
        self.astro_tps = QCheckBox(tr("TPS-Feinregistrierung (lokale Restverzeichnung korrigieren)"))
        self.astro_pcc = QCheckBox(tr("Sternbasierter Farbabgleich"))
        self.astro_pcc_backend = QComboBox()
        self.astro_pcc_backend.addItem(tr("Automatisch: nativer Stern-Weißabgleich"),
                                       "auto")
        self.astro_pcc_backend.addItem(tr("Gaia-Sternpositionen: Weißabgleich (lokaler Katalog)"), "lokal")
        self.astro_pcc_backend.addItem(tr("Siril-SPCC (extern, Gaia DR3)"), "siril")
        self.astro_pcc_backend.addItem(tr("Gaia-Sternpositionen: Weißabgleich (Online-Katalog)"), "gaia")
        self.astro_pcc_backend.addItem(tr("Nativer Stern-Weißabgleich (offline)"), "lite")
        self.astro_oscsensor = QLineEdit()
        self.astro_oscsensor.setPlaceholderText(tr("optional: OSC-Sensorname wie in Siril (z. B. Sony IMX294)"))
        self.astro_narrowband = QCheckBox(tr("Siril: Schmalband-Modus"))
        def _color_backend_controls():
            external_spcc = self.astro_pcc_backend.currentData() == "siril"
            self.astro_oscsensor.setEnabled(external_spcc)
            self.astro_narrowband.setEnabled(external_spcc)
        self.astro_pcc_backend.currentIndexChanged.connect(_color_backend_controls)
        _color_backend_controls()
        self.astro_deconv = QCheckBox(tr("Dekonvolution (Richardson-Lucy, PSF aus Sternen)"))
        self.astro_deconv_iter = QSpinBox(); self.astro_deconv_iter.setRange(3, 50)
        self.astro_deconv_iter.setValue(15)
        self.astro_denoise = QDoubleSpinBox(); self.astro_denoise.setRange(0.0, 2.0)
        self.astro_denoise.setSingleStep(0.25); self.astro_denoise.setValue(0.0)
        # Vorgabe an, wie in der Kommandozeile: an denselben 203 M51-Aufnahmen gemessen
        # Rauschen 0,00054 -> 0,00038 und Signal/Rauschen 5,39 -> 7,48, ohne Nachteil.
        self.astro_weight = QCheckBox(tr("SNR-Gewichtung (1/σ² je Frame)"))
        self.astro_weight.setChecked(True)
        self.astro_starless = QCheckBox(tr("Sternloses Nebelbild (klassisch)"))
        self.astro_ghs_d = QDoubleSpinBox(); self.astro_ghs_d.setRange(0.1, 10.0)
        self.astro_ghs_d.setSingleStep(0.5); self.astro_ghs_d.setValue(2.5)
        self.astro_ghs_b = QDoubleSpinBox(); self.astro_ghs_b.setRange(-2.0, 0.0)
        self.astro_ghs_b.setSingleStep(0.1); self.astro_ghs_b.setValue(-0.5)
        self.astro_ghs_sp = QDoubleSpinBox(); self.astro_ghs_sp.setRange(0.0, 1.0)
        self.astro_ghs_sp.setSingleStep(0.02); self.astro_ghs_sp.setValue(0.18)
        # Binning: höheres SNR / rundere Sterne bei überabgetasteten Daten
        self.astro_bin = QComboBox()
        self.astro_bin.addItem(tr("Aus"), 1)
        self.astro_bin.addItem(tr("2× (mehr SNR, rundere Sterne)"), 2)
        self.astro_bin.addItem(tr("3×"), 3)
        # Kalibrier-Frames automatisch finden (dark/flat/bias-Unterordner)
        self.astro_autocalib = QCheckBox(tr("Kalibrierung (Darks/Flats) automatisch erkennen"))
        self.astro_autocalib.setChecked(True)
        # Mehrere Sessions/Nächte zu einem Stack zusammenführen
        self._extra_sessions = []
        self.astro_sessions_btn = QPushButton(tr("➕ Weitere Nacht/Session …"))
        self.astro_sessions_btn.setToolTip(tr("Ordner einer weiteren Nacht desselben Objekts "
                                              "hinzufügen — alles wird zu EINEM Stack vereint "
                                              "(mehr Integration = besseres Ergebnis)."))
        self.astro_sessions_btn.clicked.connect(self._add_session_folder)
        self.astro_sessions_lbl = QLabel(""); self.astro_sessions_lbl.setStyleSheet("color:#7bd36a;")
        # Bild-Aufbereitung (Vorschau): Auto (KI/Standard) ODER manuelle Regler
        self.astro_auto = QCheckBox(tr("Aufbereitung automatisch (KI / Standard)"))
        self.astro_auto.setChecked(True)
        self.astro_bright = QDoubleSpinBox(); self.astro_bright.setRange(3, 30)
        self.astro_bright.setSingleStep(1); self.astro_bright.setValue(6)
        self.astro_sat = QDoubleSpinBox(); self.astro_sat.setRange(1.0, 1.6)
        self.astro_sat.setSingleStep(0.05); self.astro_sat.setValue(1.05)
        self.astro_color = QDoubleSpinBox(); self.astro_color.setRange(0.0, 1.0)
        self.astro_color.setSingleStep(0.1); self.astro_color.setValue(1.0)
        self.astro_auto.toggled.connect(lambda on: [w.setEnabled(not on) for w in
                                                    (self.astro_bright, self.astro_sat, self.astro_color)])
        for w in (self.astro_bright, self.astro_sat, self.astro_color):
            w.setEnabled(False)
        self.astro_dark = QLineEdit(); self.astro_dark.setPlaceholderText(tr("optional: Dark-Ordner/-Datei"))
        self.astro_flat = QLineEdit(); self.astro_flat.setPlaceholderText(tr("optional: Flat-Ordner/-Datei"))
        self.astro_bias = QLineEdit(); self.astro_bias.setPlaceholderText(tr("optional: Bias-Ordner/-Datei"))
        dbtn = QPushButton("…"); dbtn.setFixedWidth(36); dbtn.clicked.connect(lambda: self._pick_into(self.astro_dark))
        fbtn = QPushButton("…"); fbtn.setFixedWidth(36); fbtn.clicked.connect(lambda: self._pick_into(self.astro_flat))
        bbtn = QPushButton("…"); bbtn.setFixedWidth(36); bbtn.clicked.connect(lambda: self._pick_into(self.astro_bias))
        # Engine: eigene oder optional Siril (Pfad steht im Setup-Menü unter „Externe Tools“)
        self.astro_engine = QComboBox()
        self.astro_engine.addItem(tr("Eigene"), "own")
        self.astro_engine.addItem("Siril", "siril")
        ar.addWidget(QLabel(tr("Methode")), 0, 0); ar.addWidget(self.astro_method, 0, 1, 1, 2)
        ar.addWidget(help_btn("Rauschen mitteln statt Schärfe wählen. „sigma“ (Kappa-Sigma) "
                              "entfernt Satelliten/Flugzeuge/Hot-Pixel — wie in Siril. "
                              "„max“ = Strichspuren."), 0, 3)
        ar.addWidget(QLabel(tr("Kappa")), 1, 0); ar.addWidget(self.astro_kappa, 1, 1, 1, 2)
        ar.addWidget(self.astro_register, 2, 0, 1, 3)
        ar.addWidget(self.astro_qc, 3, 0, 1, 3)
        ar.addWidget(help_btn("Bewertet jede Aufnahme (Sternzahl/FWHM/Elongation/Wolken/Spuren) "
                              "und lässt schlechte Subs weg — mit Begründung im Log. Aus = alle "
                              "Aufnahmen verwenden."), 3, 3)
        ar.addWidget(self.astro_stretch, 4, 0, 1, 3)
        ar.addWidget(QLabel(tr("Streckung")), 39, 0)
        ar.addWidget(self.astro_stretch_mode, 39, 1, 1, 2)
        ar.addWidget(self.astro_local_norm, 9, 0, 1, 3)
        ar.addWidget(help_btn("Gleicht den Hintergrund jedes Frames ÖRTLICH an (statt nur global) vor "
                              "der Ausreißer-Verwerfung — macht das Stacken bei Gradienten und beim "
                              "Kombinieren mehrerer Nächte korrekt."), 9, 3)
        ar.addWidget(self.astro_bg, 5, 0, 1, 3)
        ar.addWidget(QLabel(tr("Verfahren")), 10, 0)
        ar.addWidget(self.astro_bg_backend, 10, 1, 1, 2)
        ar.addWidget(help_btn("Womit der Hintergrundverlauf entfernt wird. „Eingebaut“ braucht "
                              "nichts weiter. „GraXpert“ nutzt das externe Programm (Pfad in "
                              "den Einstellungen) — ist es nicht installiert, faellt der "
                              "Lauf auf den eingebauten Weg zurueck."), 10, 3)
        ar.addWidget(help_btn("Entfernt weiche Helligkeits-Gradienten (Lichtverschmutzung/Vignette). "
                              "Für stärkere Tools: das 32-bit-Linear-TIFF in GraXpert/StarNet++/"
                              "PixInsight öffnen."), 5, 3)
        ar.addWidget(QLabel(tr("Dark")), 6, 0); ar.addWidget(self.astro_dark, 6, 1, 1, 1); ar.addWidget(dbtn, 6, 2)
        ar.addWidget(QLabel(tr("Flat")), 7, 0); ar.addWidget(self.astro_flat, 7, 1, 1, 1); ar.addWidget(fbtn, 7, 2)
        ar.addWidget(self.astro_autocalib, 8, 0, 1, 3)
        ar.addWidget(help_btn("Sucht im Aufnahme-Ordner (und darüber) nach Unterordnern „darks“, "
                              "„flats“, „bias“ und wendet sie automatisch an — entfernt Amp-Glow/"
                              "Vignette ohne Handarbeit. Manuelle Felder oben haben Vorrang."), 8, 3)
        ar.addWidget(QLabel(tr("Ausrichtung")), 11, 0); ar.addWidget(self.astro_align, 11, 1, 1, 2)
        _lbl_debayer = QLabel(tr("Farbe aus Rohdaten"))
        ar.addWidget(_lbl_debayer, 34, 0); ar.addWidget(self.astro_debayer, 34, 1, 1, 2)
        ar.addWidget(help_btn("Wie aus den Rohdaten einer Farbkamera (Seestar, ASI…MC) die Farben "
                              "berechnet werden. „Scharf“ liefert Sterne wie Siril und entfernt "
                              "einzelne Hotpixel, ohne Sterne anzufassen; „Weich“ rauscht weniger, "
                              "die Sterne sind dafür 2–4 % breiter."), 34, 3)
        ar.addWidget(self.astro_komet, 12, 0, 1, 3)
        ar.addWidget(help_btn("Ein Komet wandert zwischen den Aufnahmen vor den Sternen. Auf die "
                              "Sterne ausgerichtet wird er zum Streifen — also genau das "
                              "Objekt, wegen dem die Nacht draussen verbracht wurde. Hier wird "
                              "auf den Kern ausgerichtet: der Komet wird scharf, die Sterne "
                              "werden zu Strichen. Der Kern wird selbst gefunden, es muss nichts "
                              "angeklickt werden. Findet sich keiner, wird normal gestapelt."), 12, 3)
        ar.addWidget(help_btn("Verschiebung + Drehung richtet die Sterne auch nach einem "
                              "Meridianumschlag oder bei Feldrotation aus. Das ist die empfohlene "
                              "Einstellung. Nur Verschiebung eignet sich für Serien ohne Drehung; "
                              "eine nachgeführte Montierung kann beim Meridianumschlag das Bild drehen."), 11, 3)
        # Kamera direkt neben dem Filter — Alfreds DAU-Vorgabe ist "welche Kamera, welcher
        # Filter, wie soll es aussehen". Die Kamera stand bisher NUR im Ausruestungs-Dialog,
        # war also im Anfaenger-Modus gar nicht erreichbar. Zeile 23, weil 6-8/17-19/21-22 schon
        # belegt sind; 23 kommt unten zur Anfaenger-Liste dazu.
        self.astro_kamera = QComboBox()
        try:
            import equipment as _eq
            for _k, _name, _pitch in _eq.alle_kameras():
                self.astro_kamera.addItem(_name, _k)
        except Exception:
            self.astro_kamera.addItem(tr("Eigene Werte eintragen"), "manuell")
        self.astro_kamera.currentIndexChanged.connect(lambda _i: self._kamera_gewaehlt())
        ar.addWidget(QLabel(tr("Kamera")), 13, 0)
        ar.addWidget(self.astro_kamera, 13, 1, 1, 2)
        ar.addWidget(help_btn(tr(
            "Welche Kamera die Aufnahmen gemacht hat. Daraus kommen Pixelgroesse und "
            "Abbildungsmassstab — und eine Plausibilitaetspruefung der Farben: weicht der "
            "Hintergrund weit von dem ab, was diese Kamera sonst zeigt, fehlt meist ein Flat "
            "oder der eingestellte Filter ist nicht der, mit dem aufgenommen wurde.")), 13, 3)
        ar.addWidget(QLabel(tr("Filter")), 17, 0); ar.addWidget(self.astro_filter, 17, 1, 1, 2)
        ar.addWidget(help_btn("Der Aufnahmefilter bestimmt, welche Emissionslinien überhaupt "
                              "ankommen. Hα/OIII und SII/OIII sind verschiedene Varianten. "
                              "Für echtes SHO werden getrennte Messungen von SII, Hα und OIII "
                              "benötigt; ein einzelner Dual-Band-Filter reicht dafür nicht."), 17, 3)
        ar.addWidget(QLabel(tr("Bildstil")), 22, 0); ar.addWidget(self.astro_stil, 22, 1)
        ar.addWidget(help_btn("Setzt alle Feinwerte darunter auf eine erprobte Kombination. "
                              "„Nebel betonen“ holt Farbe und dezentere Sterne (die häufigste "
                              "Beschwerde: Sterne zu hell, Nebel zu schwach — beides hat "
                              "dieselbe Ursache). Wer eigene Werte will, klappt „Erweitert“ auf."),
                     22, 3)
        ar.addWidget(self.astro_erweitert, 36, 0, 1, 3)
        _lbl_unmix = QLabel(tr("Entmischung Ha/OIII"))
        _lbl_band = QLabel(tr("Zeilen-Banding entfernen"))
        _lbl_red = QLabel(tr("Sterne verkleinern"))
        _lbl_sl = QLabel(tr("Starless strecken (Sternstärke)"))
        _lbl_col = QLabel(tr("Farberhaltend strecken"))
        ar.addWidget(_lbl_unmix, 23, 0)
        ar.addWidget(self.astro_unmix, 23, 1)
        ar.addWidget(help_btn("Wie stark das Übersprechen zwischen den Kanälen herausgerechnet "
                              "wird. −1 = Startwert des gewählten Filters (empfohlen). Höher "
                              "trennt schärfer, kann aber echtes Signal wegrechnen."), 23, 3)
        ar.addWidget(_lbl_band, 24, 0)
        ar.addWidget(self.astro_banding, 24, 1); ar.addWidget(self.astro_banding_vert, 24, 2)
        ar.addWidget(help_btn("Sensor-Ausleseversatz, den Dark/Flat/Bias NICHT beseitigen: er ist "
                              "je Aufnahme anders und mittelt sich auch im Stack nicht weg. "
                              "0 = aus, 1.0 = voll. Klassisch bei Canon-DSLRs."), 24, 3)
        ar.addWidget(self.astro_unclip, 25, 0, 1, 3)
        ar.addWidget(help_btn("Holt die Farbe ausgefressener Sternkerne aus den intakten Flanken "
                              "zurück, damit helle Sterne nicht als weiße Scheiben dastehen. "
                              "Die Helligkeit bleibt unverändert."), 25, 3)
        ar.addWidget(_lbl_red, 26, 0)
        ar.addWidget(self.astro_star_reduce, 26, 1)
        ar.addWidget(help_btn("Schrumpft helle Punktquellen, ausgedehnte Nebel bleiben stehen "
                              "(0 = aus, 0.4–0.7 sinnvoll). Nach dem Strecken dominieren Sterne "
                              "sonst leicht den Nebel."), 26, 3)
        ar.addWidget(_lbl_sl, 27, 0)
        ar.addWidget(self.astro_starless_stretch, 27, 1)
        ar.addWidget(help_btn("Sterne vor dem Strecken entfernen, den Nebel strecken und die "
                              "Sterne dosiert zurückholen. −1 = aus, 0 = sternenlos, 0.35 = "
                              "dezent. Sonst bestimmt immer ein STERN den Weißpunkt und der "
                              "Nebel bleibt schwach — beides ist dieselbe Ursache."), 27, 3)
        ar.addWidget(_lbl_col, 28, 0)
        ar.addWidget(self.astro_color_stretch, 28, 1)
        ar.addWidget(help_btn("Nur die Helligkeit läuft durch die Streckkurve, die "
                              "Kanalverhältnisse bleiben (0 = aus, 1.8 empfohlen). Gegen das "
                              "Ausgewaschene einer kanalweisen Streckung, bei der der stärkste "
                              "Kanal durchschlägt und alles zu Grau konvergiert."), 28, 3)
        _lbl_pur = QLabel(tr("Violettsaum dämpfen"))
        ar.addWidget(_lbl_pur, 29, 0)
        ar.addWidget(self.astro_unpurple, 29, 1)
        ar.addWidget(help_btn("Die Optik bündelt Blau und Rot in einer anderen Ebene als Grün, "
                              "darum bleibt um helle Sterne ein magentafarbener Hof stehen "
                              "(0 = aus, 1.0 = voll). Behandelt wird nur, wo BEIDE Kanäle über "
                              "Grün liegen — roter Hα-Nebel bleibt unangetastet."), 29, 3)
        _lbl_hgd = QLabel(tr("Hintergrund entrauschen"))
        ar.addWidget(_lbl_hgd, 32, 0)
        ar.addWidget(self.astro_hg_denoise, 32, 1)
        ar.addWidget(help_btn("Entrauscht NUR den leeren Himmel und lässt Sterne und Nebel in "
                              "Ruhe (0 = aus, 0,5–0,8 sinnvoll). An echten Daten sank das "
                              "Himmelsrauschen von 0,0252 auf 0,0161, während die Sternspitze "
                              "bei 0,938 blieb — ohne Maske fiel sie auf 0,919, das "
                              "Entrauschen frisst dann die Sterne mit."), 32, 3)
        _lbl_nk = QLabel(tr("Nebelkontrast anheben"))
        ar.addWidget(_lbl_nk, 33, 0)
        ar.addWidget(self.astro_nebelkontrast, 33, 1)
        ar.addWidget(help_btn("Hebt den lokalen Kontrast NUR im Nebel an (0 = aus, 1,0–2,0 "
                              "sinnvoll). Ohne Maske verstärkt derselbe Schritt vor allem das "
                              "Himmelsrauschen: gemessen stieg es von 0,0252 auf 0,0640, mit "
                              "Maske blieb es bei 0,0255."), 33, 3)
        ar.addWidget(self.astro_synthstar, 30, 0, 1, 3)
        ar.addWidget(help_btn("Misst jeden Stern, entfernt ihn und setzt ihn als rundes Profil "
                              "mit demselben Fluss zurück — gegen Koma am Rand, Verkippung und "
                              "Nachführfehler. An echten Daten sank die Verformung von 0,79 auf "
                              "0,39, also auf den Wert derselben Aufnahme ohne Fehler (0,42). "
                              "Die Sternform wird dabei erfunden: für Messzwecke unbrauchbar."), 30, 3)
        ar.addWidget(self.dark_skalieren, 31, 0, 1, 3)
        ar.addWidget(help_btn("Passt die Belichtungszeit der Darks nicht zu den Lights, wird das "
                              "Master-Dark umgerechnet. Der Bias skaliert dabei NICHT mit — "
                              "genau daran scheitert das naive Multiplizieren. Achtung: für den "
                              "IMX294 (ASI294MC Pro) rät der Hersteller davon ab, weil der Glow "
                              "dort nicht linear mitläuft."), 31, 3)
        # Alles Feine standardmaessig VERSTECKEN — sichtbar bleiben Filter und Bildstil.
        self._astro_erweitert_widgets = [
            _lbl_unmix, self.astro_unmix, _lbl_band, self.astro_banding, self.astro_banding_vert,
            self.astro_unclip, _lbl_red, self.astro_star_reduce,
            _lbl_sl, self.astro_starless_stretch, _lbl_col, self.astro_color_stretch,
            _lbl_pur, self.astro_unpurple, self.astro_synthstar, self.dark_skalieren,
            _lbl_hgd, self.astro_hg_denoise, _lbl_nk, self.astro_nebelkontrast,
            _lbl_debayer, self.astro_debayer,
        ]
        for _w in self._astro_erweitert_widgets:
            _w.setVisible(False)
        ar.addWidget(QLabel(tr("Palette")), 18, 0); ar.addWidget(self.astro_palette, 18, 1, 1, 2)
        ar.addWidget(help_btn("Nur bei Dual-Band. HOO = datentreu (Hα rot, OIII teal). "
                              "SHO synthetisch = Hubble-Look (gold + blau) — das SII wird aus Hα "
                              "SYNTHETISIERT (Dual-Band enthält KEIN echtes SII), also nur fürs "
                              "Aussehen, nicht wissenschaftlich."), 18, 3)
        ar.addWidget(self.astro_sessions_btn, 19, 0, 1, 2); ar.addWidget(self.astro_sessions_lbl, 19, 2, 1, 2)
        ar.addWidget(QLabel(tr("Starless: Nebel")), 20, 0); ar.addWidget(self.starless_neb, 20, 1)
        ar.addWidget(QLabel(tr("Sterne")), 37, 0); ar.addWidget(self.starless_stars, 37, 1, 1, 2)
        # --- Erweitert (ausklappbar): selten gebrauchte Optionen, hält das Panel aufgeräumt ---
        adv = CollapsibleSection(tr("Weitere Verarbeitungseinstellungen"))
        ag = adv.grid
        def _subhead(text, r):
            lab = QLabel(text)
            lab.setStyleSheet("color:#7bd36a;font-weight:bold;margin-top:6px;")
            ag.addWidget(lab, r, 0, 1, 4)

        # — Engine & Export —
        _subhead(tr("Engine & Export"), 0)
        ag.addWidget(QLabel(tr("Engine")), 1, 0); ag.addWidget(self.astro_engine, 1, 1, 1, 2)
        ag.addWidget(help_btn("„Eigene“ = ForgePix selbst (Standard, kein Fremdprogramm). "
                              "„Siril“ = optional dein installiertes Siril fernsteuern "
                              "(Konvertieren→Registrieren→Stacken). Pfad im Setup-Menü → "
                              "„Externe Tools“."), 1, 3)
        ag.addWidget(self.astro_fits, 2, 0, 1, 3)
        ag.addWidget(help_btn("Speichert das fertige Stack-Ergebnis zusätzlich als 32-bit-FITS "
                              "(neben dem TIFF) — für PixInsight/Siril. FITS-Lights werden auch "
                              "direkt eingelesen."), 2, 3)
        # — Vorverarbeitung —
        _subhead(tr("Vorverarbeitung"), 3)
        ag.addWidget(QLabel(tr("Bias")), 4, 0); ag.addWidget(self.astro_bias, 4, 1, 1, 1); ag.addWidget(bbtn, 4, 2)
        ag.addWidget(self.astro_cosmetic, 5, 0, 1, 3)
        ag.addWidget(help_btn("Hot-/Cold-Pixel = entfernt helle/dunkle Einzelpixel (Sensor-Defekte) "
                              "vor dem Stacken."), 5, 3)
        ag.addWidget(QLabel(tr("Binning")), 6, 0); ag.addWidget(self.astro_bin, 6, 1, 1, 2)
        ag.addWidget(help_btn("Software-Binning fasst 2×2 (bzw. 3×3) Pixel zusammen: weniger "
                              "Rauschen, rundere/kleinere Sterne, halbe Auflösung. Gut bei "
                              "überabgetasteten Daten (große Sterne/FWHM)."), 6, 3)
        # — Registrierung & Drizzle —
        _subhead(tr("Registrierung & Drizzle"), 7)
        ag.addWidget(QLabel(tr("Ausgabegröße")), 8, 0); ag.addWidget(self.astro_drizzle, 8, 1, 1, 2)
        ag.addWidget(help_btn("1× behält die Originalgröße bei und ist der Ausgangspunkt für Bayer-Drizzle. "
                              "2× benötigt mehr Ditherpositionen und Speicher. Aktiviere die "
                              "Drizzle-Rekonstruktion darunter, um Originalmessungen zu integrieren. "
                              "Ohne diese Option wird eine Vergrößerung interpoliert."), 8, 3)
        ag.addWidget(self.astro_drizzle_true, 9, 0, 1, 3)
        ag.addWidget(help_btn("Verteilt die Originalmessungen flächenanteilig auf das neue Raster. "
                              "Bei Bayer-FITS bleiben die einzelnen Farb-Sensormessungen erhalten. "
                              "Gut verteilte Ditherpositionen sind nötig; fehlende Pixel bleiben "
                              "in der Abdeckung sichtbar. CFA-Drizzle unterstützt derzeit keine "
                              "zusätzliche kosmetische oder Banding-Korrektur. Mehr Speicher wird benötigt."), 9, 3)
        ag.addWidget(self.astro_tps, 10, 0, 1, 3)
        ag.addWidget(help_btn("Thin-Plate-Spline-Feinregistrierung: korrigiert nach der globalen "
                              "Ausrichtung die RESTVERZEICHNUNG (Feldkrümmung bei Weitwinkel/Refraktor) "
                              "→ runde Sterne über das ganze Feld."), 10, 3)
        # — GHS-Streckung (Vorschau) —
        _subhead(tr("GHS-Streckung (Vorschau)"), 11)
        ag.addWidget(QLabel(tr("D / b / SP")), 12, 0)
        ag.addWidget(self.astro_ghs_d, 12, 1); ag.addWidget(self.astro_ghs_b, 12, 2)
        ag.addWidget(self.astro_ghs_sp, 12, 3)
        # — Farbkalibrierung (PCC) —
        _subhead(tr("Farbabgleich für die Vorschau"), 13)
        ag.addWidget(self.astro_pcc, 14, 0, 1, 2)
        ag.addWidget(self.astro_pcc_backend, 14, 2, 1, 1)
        ag.addWidget(help_btn("Auto misst Sternfarben mit lokalem Hintergrundabzug direkt in ForgePix. "
                              "Der mittlere Stern wird als neutral angenommen; das ist keine "
                              "Katalog-Farbkalibrierung. Gaia wählt nur Sternpositionen. "
                              "Siril-SPCC ist eine ausdrücklich wählbare externe Funktion. "
                              "Bekannte Schmalbanddaten behalten ihre Linienfarben."), 14, 3)
        ag.addWidget(self.astro_oscsensor, 15, 0, 1, 3)
        ag.addWidget(self.astro_narrowband, 15, 3)
        # — Schärfung & Rauschen —
        _subhead(tr("Schärfung & Rauschen"), 16)
        ag.addWidget(self.astro_deconv, 17, 0, 1, 2)
        ag.addWidget(QLabel(tr("Iterationen")), 17, 2); ag.addWidget(self.astro_deconv_iter, 17, 3)
        ag.addWidget(help_btn("Dekonvolution (Richardson-Lucy) holt von Seeing/Optik verschmiertes "
                              "Detail zurück — die PSF wird aus den Sternen geschätzt. Mit Stern-Schutz "
                              "gegen dunkle Ringe. Mehr Iterationen = schärfer, aber mehr Rauschen."), 16, 3)
        ag.addWidget(QLabel(tr("Rauschreduktion")), 18, 0, 1, 2); ag.addWidget(self.astro_denoise, 18, 2)
        ag.addWidget(help_btn("Multi-Skalen-Wavelet-Rauschreduktion auf den LINEAREN Daten (vor dem "
                              "Strecken) — sonst zieht der Stretch das Hintergrundrauschen hoch. "
                              "0 = aus, 0.5–1.5 sinnvoll."), 18, 3)
        ag.addWidget(self.astro_weight, 19, 0, 1, 2)
        ag.addWidget(help_btn("Frames bei der Integration nach SNR gewichten (1/σ_bg²) — dünne/verrauschte "
                              "Subs zählen weniger. Bessere Gesamt-SNR bei gemischter Transparenz."), 19, 2)
        ag.addWidget(self.astro_starless, 20, 0, 1, 2)
        ag.addWidget(help_btn("Zusätzlich ein klassisch sternloses Nebelbild erzeugen (morphologisch, ohne "
                              "StarNet) — für getrennte Nebel-Bearbeitung. Kleine/mittlere Sterne ok."), 20, 2)
        # — Weitere Einstellungen: was es bis 29.11.2026 nur auf der Kommandozeile gab —
        from ui.weitere_optionen import Optionen, ASTRO
        _subhead(tr("Weitere Einstellungen"), 21)
        self.weitere_astro = Optionen(ASTRO)
        self.weitere_astro.in_raster(ag, 22, help_btn)
        ar.addWidget(adv, 35, 0, 1, 4)
        # Vorschau-Aufbereitung: Auto (KI/Standard) oder manuelle Regler
        ar.addWidget(self.astro_auto, 14, 0, 1, 3)
        ar.addWidget(help_btn("Steuert NUR das angezeigte/exportierte Vorschau-JPG (die linearen "
                              "TIFF/FITS bleiben unangetastet). Auto = die KI (falls Server) bzw. "
                              "sinnvolle Standardwerte bestimmen Aufhellung/Sättigung/Farbe. "
                              "Zum Selbst-Einstellen den Haken entfernen."), 14, 3)
        ar.addWidget(QLabel(tr("Aufhellung")), 15, 0); ar.addWidget(self.astro_bright, 15, 1)
        ar.addWidget(QLabel(tr("Sättigung")), 38, 0); ar.addWidget(self.astro_sat, 38, 1, 1, 2)
        ar.addWidget(QLabel(tr("Farbkalibrierung")), 16, 0); ar.addWidget(self.astro_color, 16, 1)
        ar.addWidget(help_btn("Aufhellung 5–30 (höher = schwaches Signal stärker anheben, Kern "
                              "bleibt geschützt). Sättigung 1.0–1.6. Farbkalibrierung 0–1 "
                              "(0 = aus, 1 = Hintergrund voll neutralisieren gegen Farbstich)."), 16, 3)
        as_info = QLabel(tr("Astro: viele Aufnahmen desselben Himmelsausschnitts → Rauschen mitteln. "
                            "Empfohlen: 20–100+ Lights (mehr = weniger Rauschen) · Darks 15–30 · "
                            "Flats 15–30 · Bias 30+. Optional als Ordner/Datei angeben."))
        as_info.setWordWrap(True); as_info.setStyleSheet("color:#9aa09a;font-size:11px;")
        ar.addWidget(as_info, 21, 0, 1, 4)
        self._astro_expert_widgets = []
        for index in range(ar.count()):
            item = ar.itemAt(index)
            row, _, _, _ = ar.getItemPosition(index)
            widget = item.widget()
            # Was der ANFAENGER sieht. Alfreds Vorgabe: "nur andruecken welche Kamera,
            # welcher Filter und wie das Bild am Schluss aussehen soll — fertig."
            #   6/7/8  Dark, Flat, Autokalibrierung
            #   17     Filter          (welcher Filter)
            #   18     Palette         (wie es aussehen soll — bei Dual-Band)
            #   19     Sessions
            #   21     Hinweiszeile
            #   22     Bildstil        (wie es aussehen soll — immer)
            # Palette und Bildstil fehlten hier: der Anfaenger konnte Dark und Flat waehlen,
            # aber nicht, wie das Bild werden soll. Genau das war der Punkt.
            if widget is not None and row not in {6, 7, 8, 13, 17, 18, 19, 21, 22}:
                self._astro_expert_widgets.append(widget)
        for combo in g_astro.findChildren(QComboBox):
            combo.setMinimumWidth(0)
            combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for label in g_astro.findChildren(QLabel):
            label.setWordWrap(True)
        import textwrap
        for check in g_astro.findChildren(QCheckBox):
            if len(check.text()) > 42:
                if not check.toolTip():
                    check.setToolTip(check.text())
                check.setText("\n".join(textwrap.wrap(check.text(), width=42,
                                                    break_long_words=False, break_on_hyphens=False)))
        p1.addWidget(g_astro)

        # Hybrid — Mosaik (Mond/Sonne) ODER Fokus+Astro
        g_mos = QGroupBox(tr("Hybrid"))
        self.mosaic_group = g_mos
        mg = QGridLayout(g_mos)
        self.hybrid_kind = QComboBox()
        self.hybrid_kind.addItem(tr("Mosaik (Mond/Sonne)"), "mosaic")
        self.hybrid_kind.addItem(tr("Fokus + Astro (Rauschen + Schärfentiefe)"), "fa")
        mg.addWidget(QLabel(tr("Art")), 0, 0); mg.addWidget(self.hybrid_kind, 0, 1, 1, 2)
        mg.addWidget(help_btn("Mosaik = überlappende Kacheln zusammensetzen. "
                              "Fokus+Astro = je Fokus-Position mehrere Shots erst astro-stacken "
                              "(Rauschen senken), dann fokus-stacken (Schärfentiefe). Ideal für "
                              "lichtschwache Makro-/Mond-/Sonnen-Serien."), 0, 3)
        # Mosaik-Optionen
        self.mosaic_mode = QComboBox(); self.mosaic_mode.addItems(["panorama", "scans"])
        self.mos_row = QLabel(tr("Modus"))
        mg.addWidget(self.mos_row, 1, 0); mg.addWidget(self.mosaic_mode, 1, 1, 1, 2)
        mg.addWidget(help_btn("panorama=mit Rotation, scans=planar. ~30 % Überlappung empfohlen."), 1, 3)
        # Fokus+Astro-Optionen
        self.hybrid_group = QSpinBox(); self.hybrid_group.setRange(1, 99); self.hybrid_group.setValue(5)
        self.fa_row = QLabel(tr("Shots je Position"))
        mg.addWidget(self.fa_row, 2, 0); mg.addWidget(self.hybrid_group, 2, 1, 1, 2)
        mg.addWidget(help_btn("Nur wenn KEINE Unterordner: so viele aufeinanderfolgende Fotos = eine "
                              "Fokus-Position. Besser: je Position einen Unterordner anlegen."), 2, 3)
        hy_info = QLabel(tr("Hybrid: Mosaik = überlappende Kacheln (Mond/Sonne) zusammensetzen, "
                            "~30 % Überlappung, 4–20+ Kacheln. Fokus+Astro = je Fokus-Position "
                            "mehrere Shots (5–15) in einem Unterordner, mehrere Positionen."))
        hy_info.setWordWrap(True); hy_info.setStyleSheet("color:#9aa09a;font-size:11px;")
        mg.addWidget(hy_info, 3, 0, 1, 4)
        self.hybrid_kind.currentIndexChanged.connect(lambda _i: self._hybrid_kind_changed())
        p1.addWidget(g_mos)

        # Langzeitbelichtung
        g_le = QGroupBox(tr("Langzeitbelichtung"))
        self.longexp_group = g_le
        lg = QGridLayout(g_le)
        self.longexp_mode = QComboBox()
        self.longexp_mode.addItem(tr("Glatt — Wasser/Wolken (Mitteln)"), "smooth")
        self.longexp_mode.addItem(tr("Lichtspuren — Autos/Sterne (Aufhellen)"), "trails")
        self.longexp_mode.addItem(tr("Komet — Spur mit hellem Kopf, verblassendem Schweif"), "comet")
        self.longexp_mode.addItem(tr("Störer entfernen — Passanten/Autos (Median)"), "declutter")
        self.longexp_mode.addItem(tr("Aufhellen — dunkle Nacht (additiv)"), "bright")
        self.longexp_mode.addItem(tr("Punkt-Sterne — Sterne stacken (Feldrotation, Sequator-Stil)"), "stars")
        lg.addWidget(QLabel(tr("Effekt")), 0, 0); lg.addWidget(self.longexp_mode, 0, 1, 1, 2)
        lg.addWidget(help_btn("Glatt = seidiges Wasser/weiche Wolken (klassischer ND-Look). "
                              "Lichtspuren = helle Bewegungen sammeln (Autolichter, Startrails, "
                              "Feuerwerk). Störer entfernen = bewegte Objekte verschwinden "
                              "(Median). Aufhellen = Licht aufsummieren für dunkle Szenen."), 0, 3)
        self.longexp_align = QComboBox()
        self.longexp_align.addItem(tr("Stativ — nicht ausrichten"), "none")
        self.longexp_align.addItem(tr("Leichtes Verwackeln — Versatz"), "shift")
        self.longexp_align.addItem(tr("Freihand — Merkmale"), "feature")
        self.longexp_align.addItem(tr("Freihand mit Wasser/Wolken — Perspektive"), "perspective")
        lg.addWidget(QLabel(tr("Ausrichten")), 1, 0); lg.addWidget(self.longexp_align, 1, 1, 1, 2)
        lg.addWidget(help_btn("Vom Stativ: „nicht ausrichten“. Bei leichtem Verwackeln „Versatz“ "
                              "(verschiebt), aus der Hand „Merkmale“ (richtet voll aus)."), 1, 3)
        self.longexp_gapfill = QCheckBox(tr("Spuren-Lücken füllen"))
        lg.addWidget(self.longexp_gapfill, 5, 0, 1, 2)
        lg.addWidget(help_btn("Überbrückt Lücken in Strichspuren (durch Schreibpausen zwischen den "
                              "Aufnahmen) — aus gestrichelten werden durchgehende Spuren. Für "
                              "Lichtspuren/Komet."), 5, 3)
        self.longexp_sigma = QCheckBox(tr("Sigma-Clipping (Ausreißer verwerfen)"))
        lg.addWidget(self.longexp_sigma, 6, 0, 1, 2)
        lg.addWidget(help_btn("Bei Glatt/Störer-entfernen: Sigma-Clipping statt rohem Mittel/Median — "
                              "verwirft Ausreißer (Vögel, Satelliten, Hotpixel, Funkeln) sauber."), 6, 3)
        self.longexp_freeze = QDoubleSpinBox(); self.longexp_freeze.setRange(0.0, 0.95)
        self.longexp_freeze.setSingleStep(0.05); self.longexp_freeze.setValue(0.0)
        self.longexp_freeze_auto = QCheckBox(tr("Vordergrund einfrieren — automatisch (Himmel-Erkennung)"))
        lg.addWidget(self.longexp_freeze_auto, 7, 0, 1, 3)
        lg.addWidget(help_btn("Sequator-Stil: nur der Himmel wird langzeitbelichtet, die Landschaft bleibt "
                              "scharf aus einem Einzelbild. Automatisch = Himmel/Vordergrund über die "
                              "Sternbewegung trennen. Der Regler unten setzt stattdessen einen festen "
                              "Höhen-Anteil (0..0.95)."), 7, 3)
        lg.addWidget(QLabel(tr("…oder fester Höhen-Anteil")), 8, 0)
        lg.addWidget(self.longexp_freeze, 8, 1)
        # Virtuelle Belichtungszeit (gewichtetes Teil-Mitteln)
        self.longexp_strength = QSlider(Qt.Horizontal)
        self.longexp_strength.setRange(0, 100); self.longexp_strength.setValue(100)
        self.longexp_strength_lbl = QLabel("100 %")
        self.longexp_strength.valueChanged.connect(
            lambda v: self.longexp_strength_lbl.setText(f"{v} %"))
        lg.addWidget(QLabel(tr("Virtuelle Belichtung")), 2, 0)
        lg.addWidget(self.longexp_strength, 2, 1)
        lg.addWidget(self.longexp_strength_lbl, 2, 2)
        lg.addWidget(help_btn("„Virtuelle Belichtungszeit“: stufenlos zwischen Einzelbild "
                              "(0 % = Bewegung eingefroren, kurze Zeit) und voller Glättung/"
                              "Spuren (100 % = längste Zeit). Gewichtetes Teil-Mitteln mit einem "
                              "scharfen Referenzbild — wie eine kürzere/längere Verschlusszeit."), 2, 3)
        le_sug = QPushButton(tr("🤖 Effekt vorschlagen"))
        le_sug.setToolTip(tr("Analysiert die Bewegung in der Serie und schlägt den passenden Effekt vor"))
        le_sug.clicked.connect(self._suggest_longexp)
        lg.addWidget(le_sug, 3, 0, 1, 3)
        lg.addWidget(help_btn("Misst, wo & wie sich die Aufnahmen unterscheiden (klassisch, kein "
                              "Server nötig) und wählt Glatt/Lichtspuren/Störer/Aufhellen — mit "
                              "Begründung. Du kannst den Vorschlag jederzeit überstimmen."), 3, 3)
        le_info = QLabel(tr("Empfohlen: Glatt 10–30 · Lichtspuren 30–300+ (lückenlos) · "
                            "Störer entfernen 8–20 · Aufhellen 10–60. Vom Stativ, gleiche Belichtung."))
        le_info.setWordWrap(True); le_info.setStyleSheet("color:#9aa09a;font-size:11px;")
        lg.addWidget(le_info, 10, 0, 1, 4)
        p1.addWidget(g_le)

        # HDR (Belichtungsreihe)
        g_hdr = QGroupBox(tr("HDR (Belichtungsreihe)"))
        self.hdr_group = g_hdr
        hg = QGridLayout(g_hdr)
        self.hdr_bracket = QSpinBox(); self.hdr_bracket.setRange(0, 9); self.hdr_bracket.setValue(0)
        hg.addWidget(QLabel(tr("Bilder pro Reihe")), 0, 0); hg.addWidget(self.hdr_bracket, 0, 1)
        hg.addWidget(help_btn("Wie viele Belichtungen eine Reihe bilden (z. B. 3 für −1/0/+1 EV). "
                              "0 = automatisch erkennen. Mehrere Reihen im Ordner werden einzeln zu "
                              "je einem HDR verrechnet."), 0, 2)
        self.hdr_look = QComboBox()
        self.hdr_look.addItem(tr("Wie die Kamera"), "kamera")
        self.hdr_look.addItem(tr("Natürlich (dezenter Pop)"), "natural")
        self.hdr_look.addItem(tr("Neutral (flach, treu)"), "neutral")
        self.hdr_look.addItem(tr("Kräftig"), "vivid")
        self.hdr_look.addItem(tr("Dramatisch (lokaler Kontrast)"), "dramatic")
        hg.addWidget(QLabel(tr("Look")), 1, 0); hg.addWidget(self.hdr_look, 1, 1)
        hg.addWidget(help_btn("Tonlook fürs Ergebnis. Exposure Fusion ist von Natur aus flach — "
                              "Natürlich gibt dezenten Kontrast/Pop (Standard), Kräftig mehr, "
                              "Dramatisch starken lokalen Kontrast (Wolken/Struktur), Neutral lässt "
                              "es flach. Treu — nur Tonwerte, keine erfundenen Inhalte."), 1, 2)
        self.hdr_deghost = QComboBox()
        self.hdr_deghost.addItem(tr("Aus"), "off")
        self.hdr_deghost.addItem(tr("Auto"), "auto")
        self.hdr_deghost.addItem(tr("Stark"), "aggressive")
        hg.addWidget(QLabel(tr("Deghosting")), 2, 0); hg.addWidget(self.hdr_deghost, 2, 1)
        hg.addWidget(help_btn("Entfernt Bewegungsgeister (wackelnde Blätter, Personen, Autos): in "
                              "Bewegungszonen wird nur das best-belichtete Bild genommen statt der "
                              "Fusion. Auto = dezent, Stark = empfindlicher."), 2, 2)
        self.hdr_deghost_flow = QCheckBox(tr("Optical-Flow-Deghosting (Belichtungen warpen)"))
        hg.addWidget(self.hdr_deghost_flow, 7, 0, 1, 2)
        hg.addWidget(help_btn("Richtet bewegte Belichtungen per optischem Fluss aufeinander aus (statt sie "
                              "nur zu maskieren) — der HDR-Vorteil bleibt auch in Bewegungszonen erhalten."), 7, 2)
        self.hdr_method = QComboBox()
        self.hdr_method.addItem(tr("Exposure Fusion (Standard, halo-frei)"), "fusion")
        self.hdr_method.addItem(tr("Radiance-Map + Tonemapping (dramatisch)"), "radiance")
        hg.addWidget(QLabel(tr("Methode")), 4, 0); hg.addWidget(self.hdr_method, 4, 1)
        hg.addWidget(help_btn("Fusion = Mertens (Standard, robust, halo-frei). Radiance = echte "
                              "Radiance-Map (Debevec) + Tonemapping → dramatischer lokaler Kontrast."), 4, 2)
        self.hdr_tonemap = QComboBox()
        self.hdr_tonemap.addItems(["reinhard", "mantiuk", "drago", "local"])
        hg.addWidget(QLabel(tr("Tonemapping")), 5, 0); hg.addWidget(self.hdr_tonemap, 5, 1)
        hg.addWidget(help_btn("Tonemapping-Operator für die Radiance-Methode."), 5, 2)
        hdr_info = QLabel(tr("Verrechnet Belichtungsreihen (Lichter + Schatten durchgezeichnet, "
                             "Exposure Fusion). Das ist NICHT Fokus-Stacking. Freihand wird "
                             "automatisch ausgerichtet."))
        hdr_info.setWordWrap(True); hdr_info.setStyleSheet("color:#9aa09a;font-size:11px;")
        hg.addWidget(hdr_info, 6, 0, 1, 4)
        p1.addWidget(g_hdr)

        # Selektion
        g_sel = QGroupBox(tr("Bildauswahl"))
        sg = QGridLayout(g_sel)
        self.dip = QDoubleSpinBox(); self.dip.setRange(0.0, 1.0); self.dip.setSingleStep(0.05)
        self.dip.setValue(0.40); self.dip.setDecimals(2)
        self.dip.setToolTip(tr("Inneren Frame verwerfen, wenn Schärfe < ratio × min(Nachbarn).\n"
                               "Höher = strenger. 0 = nie wegen Einbruch verwerfen."))
        self.absmin = QDoubleSpinBox(); self.absmin.setRange(0.0, 1000.0); self.absmin.setValue(15.0)
        self.absmin.setToolTip(tr("Frame verwerfen, wenn Schärfe darunter (strukturlos/leer)."))
        self.maxside = QSpinBox(); self.maxside.setRange(400, 6000); self.maxside.setValue(1600)
        self.maxside.setSingleStep(100)
        self.maxside.setToolTip(tr("Downscale-Langseite für die Schärfe-Analyse (Geschwindigkeit)."))
        self.dedup = QCheckBox(tr("Doppelte Aufnahmen aussortieren"))
        self.dupthresh = QDoubleSpinBox(); self.dupthresh.setRange(0.0, 0.5)
        self.dupthresh.setDecimals(4); self.dupthresh.setSingleStep(0.001); self.dupthresh.setValue(0.004)
        self.dupthresh.setEnabled(False)
        self.dedup.toggled.connect(self.dupthresh.setEnabled)
        sg.addWidget(QLabel(tr("Strenge gegen Verwackler")), 0, 0); sg.addWidget(self.dip, 0, 1)
        sg.addWidget(help_btn("Wie streng verwackelte Einzelfotos aussortiert werden. Höher = "
                              "strenger. Es fliegen nur Fotos raus, die deutlich unschärfer sind "
                              "als ihre Nachbarn (echte Verwackler) — nicht die natürlich weichen "
                              "Enden der Schärfereihe."), 0, 2)
        sg.addWidget(QLabel(tr("Leere Bilder aussortieren")), 1, 0); sg.addWidget(self.absmin, 1, 1)
        sg.addWidget(help_btn("Fotos fast ganz ohne Struktur (komplett unscharf/schwarz) werden "
                              "aussortiert."), 1, 2)
        sg.addWidget(QLabel(tr("Analyse-Genauigkeit")), 2, 0); sg.addWidget(self.maxside, 2, 1)
        sg.addWidget(help_btn("Wie groß die Fotos für die Schärfe-Messung verkleinert werden. "
                              "Höher = genauer, aber langsamer. 1600 ist ein guter Wert."), 2, 2)
        sg.addWidget(self.dedup, 3, 0, 1, 2)
        sg.addWidget(help_btn("Entfernt fast identische Doppelaufnahmen. Vorsicht: bei "
                              "Schärfereihen sehen Nachbarbilder absichtlich ähnlich aus — nur an, "
                              "wenn du wirklich doppelte Aufnahmen hast."), 3, 2)
        sg.addWidget(QLabel(tr("Empfindlichkeit (Doppelte)")), 4, 0); sg.addWidget(self.dupthresh, 4, 1)
        sg.addWidget(help_btn("Wie ähnlich zwei Fotos sein müssen, um als Doppel zu gelten. "
                              "Kleiner = strenger."), 4, 2)
        self.reject_blurry = QCheckBox(tr("Verwackelte/unscharfe automatisch aussortieren"))
        self.reject_blurry.setChecked(True)
        self.blurry_rel = QDoubleSpinBox(); self.blurry_rel.setRange(0.10, 0.80)
        self.blurry_rel.setSingleStep(0.05); self.blurry_rel.setValue(0.45); self.blurry_rel.setDecimals(2)
        self.blurry_rel.setToolTip(tr("Schwelle: Foto raus, wenn die schärfste Stelle darunter "
                                      "(× Serien-Median) liegt. Höher = strenger."))
        self.reject_blurry.toggled.connect(self.blurry_rel.setEnabled)
        sg.addWidget(self.reject_blurry, 5, 0, 1, 1); sg.addWidget(self.blurry_rel, 5, 1)
        sg.addWidget(help_btn("Misst die Schärfe jeder Aufnahme in Kacheln und wirft Fotos raus, "
                              "die NIRGENDS richtig scharf sind (verwackelt/Fehlfokus) — mit "
                              "Begründung im Log. Der Wert rechts ist die Strenge (Standard 0.45). "
                              "Zusätzlich zur Nachbar-Strenge oben."), 5, 2)
        # Fokus-Werkzeuge: Reihe analysieren + DOF-Rechner
        tools = QHBoxLayout()
        self.analyze_btn = QPushButton(tr("🔍 Reihe analysieren"))
        self.analyze_btn.setToolTip(tr("Untersucht die Fokusreihe: verwackelte Fotos, redundante "
                                       "Aufnahmen, Fokus-Abdeckung und optimale Bildanzahl."))
        self.analyze_btn.clicked.connect(self.analyze_series)
        self.dof_btn = QPushButton(tr("📐 DOF-Rechner"))
        self.dof_btn.setToolTip(tr("Blende/Abbildung → Schärfentiefe, Schrittweite und benötigte "
                                   "Bildanzahl für volle Schärfe (Shooting-Assistent)."))
        self.dof_btn.clicked.connect(self.open_dof)
        tools.addWidget(self.analyze_btn); tools.addWidget(self.dof_btn)
        sg.addLayout(tools, 6, 0, 1, 3)
        self.g_sel = g_sel; p2.addWidget(g_sel)

        # Ausrichtung
        g_ab = QGroupBox(tr("Ausrichtung"))
        ag = QGridLayout(g_ab)
        self.align_on = QCheckBox(tr("Fotos ausrichten")); self.align_on.setChecked(True)
        self.transform = QComboBox(); self.transform.addItems(["rigid", "homography"])
        self.detector = QComboBox(); self.detector.addItems(["ORB", "SIFT", "AKAZE"])
        self.align_on.toggled.connect(lambda v: (self.transform.setEnabled(v), self.detector.setEnabled(v)))
        ag.addWidget(self.align_on, 0, 0, 1, 2)
        ag.addWidget(help_btn("Richtet die Fotos exakt übereinander aus (gleicht winzige "
                              "Verschiebungen aus). Sollte fast immer an sein."), 0, 2)
        ag.addWidget(QLabel(tr("Methode")), 1, 0); ag.addWidget(self.transform, 1, 1)
        ag.addWidget(help_btn("„rigid“ für Stativ/ruhige Aufnahmen, „homography“ wenn freihand "
                              "fotografiert wurde (gleicht auch Perspektive aus)."), 1, 2)
        ag.addWidget(QLabel(tr("Erkennung")), 2, 0); ag.addWidget(self.detector, 2, 1)
        ag.addWidget(help_btn("Wie markante Punkte zum Ausrichten gefunden werden. ORB = schnell "
                              "(Standard), SIFT = genauer bei texturarmen Motiven, aber langsamer."), 2, 2)
        self.moving_subject = QCheckBox(tr("Bewegtes Motiv (auf das Motiv ausrichten)"))
        ag.addWidget(self.moving_subject, 3, 0, 1, 2)
        ag.addWidget(help_btn("Für Motive, die sich während der Serie leicht bewegen (Blüte im Wind, "
                              "Insekt). Richtet die Fotos am MOTIV aus statt am ganzen Bild und verwirft "
                              "Aufnahmen, in denen sich das Motiv zu weit bewegt hat — gegen Doppelkonturen. "
                              "In der Automatik wird das auch selbst erkannt."), 3, 2)
        self.align_sequential = QCheckBox(tr("Paarweise ausrichten (stabiler bei großem Fokusbereich)"))
        ag.addWidget(self.align_sequential, 4, 0, 1, 2)
        ag.addWidget(help_btn("Richtet jedes Foto an seinem direkten NACHBARN aus (2→1, 3→2, …) und "
                              "kettet die Verschiebungen zusammen — statt alle aufs mittlere Bild. "
                              "Benachbarte Fotos sind fast gleich → sehr robust. Empfohlen für saubere "
                              "Stativ-Reihen mit vielen Schärfeebenen (tiefe Makros)."), 4, 2)
        self.g_ab = g_ab; p2.addWidget(g_ab)

        # Zusammenrechnen + Ergebnis-Optionen
        g_stk = QGroupBox(tr("Zusammenrechnen & Ergebnis"))
        kg = QGridLayout(g_stk)
        self.sharpen = QDoubleSpinBox(); self.sharpen.setRange(0, 100); self.sharpen.setValue(0)
        self.sharpen.setSuffix(" %")
        self.denoise = QDoubleSpinBox(); self.denoise.setRange(0, 100); self.denoise.setValue(0)
        self.reverse = QCheckBox(tr("Reihenfolge umkehren (Sweep hinten→vorne)"))
        self.multilayer = QCheckBox(tr("Ebenen-Datei zum Nachbearbeiten erzeugen"))
        self.webjpg = QCheckBox(tr("Zusätzlich ein JPG zum Teilen speichern"))
        self.ai_enhance = QCheckBox(tr("KI-Feinschliff (Schärfen/Klarheit/Entrauschen, treu)"))
        self.ghost_map = QCheckBox(tr("Geister-Karte erzeugen (zeigt Bewegungszonen)"))
        self.deghost = QCheckBox(tr("Deghost (Bewegungszonen entdoppeln)"))
        self.alt_merge = QCheckBox(tr("Zweite Verschmelzung als Retusche-Quelle mitrechnen"))
        self.slabs = QSpinBox(); self.slabs.setRange(0, 99); self.slabs.setValue(0)
        self.prefix = QLineEdit("stack_")
        self.nostack = QCheckBox(tr("Nur Auswahl (nicht zusammenrechnen)"))
        kg.addWidget(QLabel(tr("Nachschärfen")), 0, 0); kg.addWidget(self.sharpen, 0, 1)
        kg.addWidget(help_btn("Schärft das fertige Bild leicht nach (in %). 0 = aus. Makro oft 10–25 %."), 0, 2)
        kg.addWidget(QLabel(tr("Rauschreduktion")), 1, 0); kg.addWidget(self.denoise, 1, 1)
        kg.addWidget(help_btn("Reduziert Bildrauschen im Ergebnis (kantenerhaltend). 0 = aus."), 1, 2)
        kg.addWidget(self.reverse, 2, 0, 1, 2)
        kg.addWidget(help_btn("Falls du die Schärfereihe von hinten nach vorne fotografiert hast."), 2, 2)
        kg.addWidget(self.multilayer, 3, 0, 1, 2)
        kg.addWidget(help_btn("Erzeugt eine Datei mit dem fertigen Bild + allen Einzelfotos als "
                              "Ebenen — Basis für den Retusche-Editor."), 3, 2)
        kg.addWidget(self.webjpg, 4, 0, 1, 2)
        kg.addWidget(help_btn("Speichert zusätzlich ein normales JPG zum Teilen/Verschicken."), 4, 2)
        kg.addWidget(self.ai_enhance, 5, 0, 1, 2)
        kg.addWidget(help_btn("Die Bild-KI empfiehlt schonende Werte für Schärfen/Klarheit/Entrauschen; "
                              "angewendet mit klassischen Filtern — keine Inhalte erfunden. Ohne "
                              "KI-Server wird ein fester, dezenter Standard genutzt."), 5, 2)
        kg.addWidget(self.ghost_map, 6, 0, 1, 2)
        kg.addWidget(help_btn("Erzeugt eine Karte (ghostmap.jpg), die rot zeigt, wo sich die Fotos "
                              "stark widersprechen — also wo Bewegung/Ghosting wahrscheinlich ist."), 6, 2)
        kg.addWidget(self.deghost, 7, 0, 1, 2)
        kg.addWidget(help_btn("In stark uneinigen Zonen wird der Median der Fotos genommen statt zu "
                              "mischen — reduziert Doppelkonturen bei Bewegung. Rest per Retusche."), 7, 2)
        kg.addWidget(QLabel(tr("Datei-Name-Vorsatz")), 8, 0); kg.addWidget(self.prefix, 8, 1)
        kg.addWidget(help_btn("Vorsatz für den Dateinamen des Ergebnisses."), 8, 2)
        kg.addWidget(self.nostack, 9, 0, 1, 2)
        kg.addWidget(help_btn("Nur Fotos auswählen, noch nicht verrechnen — zum Prüfen der Auswahl."), 9, 2)
        self.focus_method = QComboBox()
        self.focus_method.addItems(["pyramid", "depthmap", "average", "halofix",
                                    "pyramid-consistent", "wavelet"])
        kg.addWidget(QLabel(tr("Verschmelzungs-Methode")), 10, 0); kg.addWidget(self.focus_method, 10, 1)
        kg.addWidget(help_btn("Wie die scharfen Bereiche verschmolzen werden. „pyramid“ = Laplace-"
                              "Pyramide (Standard): sehr scharf, ideal für feine/weiche Strukturen wie "
                              "Blüten und Fell. „depthmap“ = Tiefenkarten-Auswahl: wählt pro Bildpunkt "
                              "das schärfste Foto — stark bei harten Tiefenkanten (Insekten, Münzen, "
                              "Platinen). „halofix“ = Dual-Output-Halo-Retusche (Schärfe ohne Halos). "
                              "„wavelet“ = à-trous-Detailfusion."), 10, 2)
        kg.addWidget(self.alt_merge, 11, 0, 1, 2)
        kg.addWidget(help_btn("Rechnet das Bild zusätzlich mit dem gegenteiligen Verfahren "
                              "(Pyramide ↔ Tiefenkarte) und legt es als Pinselquelle in der "
                              "Retusche ab. Der Profi-Griff: die Tiefenkarte hält Farben und "
                              "glatte Flächen sauber, die Pyramide holt Detail an Haaren und "
                              "Borsten — eine als Basis nehmen, die Stärken der anderen "
                              "hineinpinseln. Kostet einen zweiten Verschmelzungs-Durchgang."), 11, 2)
        kg.addWidget(QLabel(tr("Gruppen zu je (Slabs)")), 15, 0); kg.addWidget(self.slabs, 15, 1)
        kg.addWidget(help_btn("Verschmilzt die Serie zusätzlich in Gruppen benachbarter Aufnahmen "
                              "und legt die Teilergebnisse als Pinselquellen ab (0 = aus). Nützlich, "
                              "wo ein unscharfer Vordergrund durchscheint: dort malt man die Gruppe "
                              "darüber, die nur die vorderen Aufnahmen enthält. Das Endergebnis "
                              "bleibt unverändert — gemessen bringt Gruppieren beim automatischen "
                              "Verschmelzen keinen Vorteil, der Nutzen liegt im Übermalen."), 15, 2)
        self.focus_radius = QDoubleSpinBox(); self.focus_radius.setRange(-1.0, 50.0)
        self.focus_radius.setSingleStep(1.0); self.focus_radius.setValue(-1.0)
        self.focus_smoothing = QDoubleSpinBox(); self.focus_smoothing.setRange(-1.0, 20.0)
        self.focus_smoothing.setSingleStep(1.0); self.focus_smoothing.setValue(-1.0)
        kg.addWidget(QLabel(tr("Radius / Smoothing")), 12, 0)
        kg.addWidget(self.focus_radius, 12, 1); kg.addWidget(self.focus_smoothing, 12, 2)
        kg.addWidget(help_btn("Helicon-Regler für depthmap/average: Radius = Struktur-/Fenstergröße des "
                              "Schärfemaßes (größer = ruhiger, weniger Feindetail). Smoothing = Weichheit "
                              "der Übergänge zwischen Quellbildern (Feathering gegen harte Nähte). "
                              "-1 = Standard/aus."), 12, 3)
        self.focus_breathing = QCheckBox(tr("Focus-Breathing korrigieren"))
        self.focus_regularize = QCheckBox(tr("Tiefenkarte regularisieren (depthmap)"))
        kg.addWidget(self.focus_breathing, 13, 0, 1, 2)
        kg.addWidget(help_btn("Focus-Breathing: gleicht die Vergrößerungsdrift über den Stack aus "
                              "(geglätteter Scale-Verlauf) — gegen weiche Doppelkanten bei tiefen "
                              "High-Mag-Makro-Stacks."), 13, 2)
        kg.addWidget(self.focus_regularize, 14, 0, 1, 2)
        kg.addWidget(help_btn("Nur depthmap: glättet die „welches Foto ist scharf“-Karte kantenerhaltend "
                              "(gegen fleckige Frame-Wahl / Mottling)."), 14, 2)
        self.merge_tree = QCheckBox(tr("Baum-Merge (paarweise, gutmütiger bei vielen Fotos)"))
        kg.addWidget(self.merge_tree, 11, 0, 1, 2)
        kg.addWidget(help_btn("Verschmilzt hierarchisch je zwei Fotos (1+2, 3+4, …) und dann die "
                              "Ergebnisse weiter — statt alle auf einmal. Da jeweils nur zwei sehr "
                              "ähnliche Bilder kombiniert werden, ist das Ergebnis bei vielen Frames oft "
                              "sauberer. Etwas langsamer."), 11, 2)
        from ui.weitere_optionen import Optionen, ALLGEMEIN
        self.weitere_allgemein = Optionen(ALLGEMEIN)
        self.weitere_allgemein.in_raster(kg, 16, help_btn, hilfe_spalte=2)
        self.g_stk = g_stk; p3.addWidget(g_stk)

        # Export für (zusätzliche, passend skalierte+geschärfte JPGs)
        g_exp = QGroupBox(tr("Export für (zusätzliche JPGs)"))
        xg = QGridLayout(g_exp)
        self.exp_targets = {}
        for col, (key, lbl) in enumerate([("instagram", "Instagram"), ("whatsapp", "WhatsApp"),
                                          ("web", "Web"), ("4k", "4K"), ("print", "Druck")]):
            cb = QCheckBox(lbl); self.exp_targets[key] = cb
            xg.addWidget(cb, col // 3, col % 3)
        xg.addWidget(help_btn("Erzeugt neben dem Hauptbild zusätzlich passend verkleinerte und "
                              "für die Plattform geschärfte JPGs (Instagram 1080px, WhatsApp 1600px, "
                              "Web 2048px, 4K 3840px, Druck = volle Größe)."), 1, 2)
        self.g_exp = g_exp; p3.addWidget(g_exp)

        # KI (optional)
        g_vlm = QGroupBox(tr("KI (optional)"))
        g_vlm.setCheckable(True); g_vlm.setChecked(False)
        self.vlm_group = g_vlm
        vg = QVBoxLayout(g_vlm)
        note = QLabel(tr("Ohne KI läuft alles per Heuristik (überall lauffähig). Optional eine "
                         "Bild-KI zuschalten — lokal/Server oder ein Anbieter mit API-Schlüssel."))
        note.setWordWrap(True); note.setObjectName("hint")
        vg.addWidget(note)
        self.vlm_provider = QComboBox()
        # (Anzeige → Endpoint, Modell-Vorschlag)
        self._providers = {
            "Lokal / eigener Server": ("http://localhost:8000/v1", ""),
            "OpenAI (API-Key)": ("https://api.openai.com/v1", "gpt-4o-mini"),
            "OpenRouter (API-Key)": ("https://openrouter.ai/api/v1", "google/gemini-2.0-flash-exp"),
            "Eigene Adresse": ("", ""),
        }
        self.vlm_provider.addItems(list(self._providers.keys()))
        self.vlm_provider.currentTextChanged.connect(self._on_provider)
        vg.addLayout(_row(tr("Anbieter"), self.vlm_provider,
                          tr("Schnellwahl: lokaler/eigener Server, OpenAI oder OpenRouter "
                             "(beide brauchen einen API-Schlüssel), oder eigene Adresse.")))
        self.vlm_ep = QLineEdit("http://localhost:8000/v1")
        self.vlm_model = QLineEdit("")
        self.vlm_key = QLineEdit(); self.vlm_key.setEchoMode(QLineEdit.Password)
        self.vlm_key.setPlaceholderText(tr("nur bei OpenAI/OpenRouter nötig"))
        vg.addLayout(_row(tr("Adresse (Endpoint)"), self.vlm_ep,
                          tr("OpenAI-kompatibler Endpoint, endet meist auf /v1.")))
        vg.addLayout(_row(tr("Modell"), self.vlm_model,
                          tr("Name des Bild-Modells (z.B. gpt-4o-mini oder das lokale Modell).")))
        vg.addLayout(_row(tr("API-Schlüssel"), self.vlm_key,
                          tr("Geheimer Schlüssel des Anbieters. Bleibt lokal gespeichert. "
                             "Hinweis: das ChatGPT-Abo ist KEIN API-Schlüssel.")))
        self.vlm_wish = QLineEdit()
        self.vlm_wish.setPlaceholderText(tr("z. B. „seidiges Wasser, Personen scharf"))
        vg.addLayout(_row(tr("Wunsch (optional)"), self.vlm_wish,
                          tr("Freitext an die KI. Wird beim KI-Vorschlag wörtlich berücksichtigt.")))
        # Lokale KI: suchen statt einstellen lassen. Ollama, llama.cpp, LM Studio und vLLM
        # horchen alle OpenAI-kompatibel auf bekannten Ports — wer eines davon laufen hat, soll
        # nichts eintippen muessen.
        self.lokale_ki_btn = QPushButton(tr("🖥️  Lokale KI suchen"))
        self.lokale_ki_btn.setToolTip(tr("Sucht einen KI-Server auf diesem Rechner (Ollama, "
                                         "llama.cpp, LM Studio, vLLM) und trägt ihn ein. "
                                         "Lädt von sich aus nichts herunter."))
        self.lokale_ki_btn.clicked.connect(self._lokale_ki_suchen)
        vg.addWidget(self.lokale_ki_btn)

        # Transparenz: was geht an die KI?
        _note = QLabel(tr("An die KI gehen nur: einige Vorschau-Frames, das Schärfeprofil, "
                          "EXIF-Eckdaten und dein Wunsch. Keine Originaldateien, keine Standortdaten."))
        _note.setWordWrap(True); _note.setStyleSheet("color:#9aa09a;font-size:11px;")
        vg.addWidget(_note)
        self.suggest_btn = QPushButton(tr("🤖  KI schlägt Settings vor"))
        self.suggest_btn.setToolTip(tr("Analysiert eine Auswahl der Frames + das Schärfeprofil "
                                       "und schlägt Einstellungen vor (braucht KI-Server)."))
        self.suggest_btn.clicked.connect(self.suggest)
        p3.addWidget(self.suggest_btn)

        # KI-Konfiguration ins Setup-Menü (statt eigenes Fenster / Wizard-Schritt)
        self._settings_lay.addWidget(g_vlm)
        self._settings_lay.addStretch(1)
        _ok = QPushButton("OK"); _ok.clicked.connect(self.settings_dialog.accept)
        self._settings_lay.addWidget(_ok)

        for pl in self._wiz_lay:
            for check in pl.parentWidget().findChildren(QCheckBox):
                if len(check.text()) > 42:
                    if not check.toolTip():
                        check.setToolTip(check.text())
                    check.setText("\n".join(textwrap.wrap(check.text(), width=42,
                                                        break_long_words=False, break_on_hyphens=False)))
            pl.addStretch(1)

        # Navigation zwischen den Schritten
        nav = QHBoxLayout()
        self.back_btn = QPushButton(tr("◀ Zurück")); self.back_btn.clicked.connect(lambda: self._go_step(-1))
        self.next_btn = QPushButton(tr("Weiter ▶")); self.next_btn.clicked.connect(lambda: self._go_step(1))
        nav.addWidget(self.back_btn); nav.addWidget(self.next_btn)
        lv.addLayout(nav)

        # Aktions-Fußzeile (immer sichtbar)
        btns = QHBoxLayout()
        self.run_btn = QPushButton(tr("▶  Starten"))
        self.run_btn.clicked.connect(lambda: self.run(auto=False))
        self.stop_btn = QPushButton(tr("■  Stop")); self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        btns.addWidget(self.run_btn); btns.addWidget(self.stop_btn)
        lv.addLayout(btns)

        split.addWidget(left)

        # ---- MITTE: großes Bild + Ansicht-Umschalter + Aktionen ----
        center = QWidget()
        rv = QVBoxLayout(center)
        # Umschalter: Ergebnis · Fokus-Map · Geister-Karte
        vbar = QHBoxLayout(); vbar.setSpacing(6)
        self.view_result = QPushButton(tr("Ergebnis")); self.view_focusmap = QPushButton(tr("Fokus-Map"))
        self.view_ghost = QPushButton(tr("Geister-Karte"))
        for b, m in ((self.view_result, "result"), (self.view_focusmap, "focusmap"), (self.view_ghost, "ghost")):
            b.setCheckable(True); b.setEnabled(False)
            b.clicked.connect(lambda _=False, mode=m: self._set_view(mode))
            vbar.addWidget(b)
        self.view_result.setChecked(True); vbar.addStretch(1)
        rv.addLayout(vbar)
        self._preview_empty = ("<div style='font-size:64px'>📂</div>"
                               "<div style='font-size:16px;color:#cfd2cd;margin-top:8px'>"
                               + tr("Ordner hierher ziehen") + "</div>"
                               "<div style='font-size:12px;color:#8a8f88;margin-top:4px'>"
                               + tr("oder oben „Wählen…“ – dann ⚡ Automatik") + "</div>")
        self.preview = QLabel(self._preview_empty)
        self.preview.setTextFormat(Qt.RichText)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(320)
        self.preview.setStyleSheet("color:#8a8f88;border:2px dashed #34383f;border-radius:12px;")
        rv.addWidget(self.preview, 6)
        self.progress = QProgressBar(); self.progress.setRange(0, 0); self.progress.hide()
        rv.addWidget(self.progress)

        # --- Vorschlag des Regelwerks --------------------------------------------------
        # Die Pipeline vermisst den fertigen Stapel und meldet ihre Empfehlung als Marker
        # "RAT:<schalter>". Im Protokoll steht das auch — aber ein Anfaenger liest kein
        # Protokoll und wuesste mit "--bg-extract" ohnehin nichts anzufangen. Hier steht der
        # Rat in Worten, mit einem Knopf, der ihn setzt.
        self.rat_bar = QWidget()
        self.rat_bar.hide()
        _rl = QHBoxLayout(self.rat_bar)
        _rl.setContentsMargins(10, 6, 10, 6)
        _rl.setSpacing(8)
        self.rat_lbl = QLabel("")
        self.rat_lbl.setWordWrap(True)
        self.rat_lbl.setStyleSheet("color:#e6d9a8;font-size:12px;border:none;")
        self.rat_btn = QPushButton(tr("Erneut mit diesen Einstellungen"))
        self.rat_btn.clicked.connect(self._rat_uebernehmen)
        self.rat_weg = QPushButton("✕")
        self.rat_weg.setFixedWidth(28)
        self.rat_weg.setToolTip(tr("Vorschlag ausblenden"))
        self.rat_weg.clicked.connect(self.rat_bar.hide)
        _rl.addWidget(self.rat_lbl, 1)
        _rl.addWidget(self.rat_btn)
        _rl.addWidget(self.rat_weg)
        self.rat_bar.setStyleSheet(
            "background:#2a2510;border:1px solid #4a4020;border-radius:8px;")
        rv.addWidget(self.rat_bar)
        res_btns = QGridLayout(); res_btns.setSpacing(8)
        # Primäre Aktionen als Buttons, alles Weitere im „Werkzeuge"-Menü (entrümpelt)
        self.cmp_btn = QPushButton(tr("🔍  Vorher/Nachher"))
        self.cmp_btn.setToolTip(tr("Schieberegler: schärfstes Einzelfoto gegen das fertige Bild vergleichen."))
        self.cmp_btn.setEnabled(False); self.cmp_btn.clicked.connect(self.open_compare)
        self.adjust_btn = QPushButton(tr("🎚️  Bearbeiten"))
        self.adjust_btn.setToolTip(tr("Camera-Raw: Belichtung, Kontrast, Weißabgleich, Klarheit, "
                                   "Farbe — mit Live-Vorschau und Histogramm. Ohne Ergebnis: "
                                   "öffnet ein beliebiges Bild (auch RAW) zum Bearbeiten."))
        self.adjust_btn.setEnabled(True); self.adjust_btn.clicked.connect(self.open_adjust)
        self.export_btn = QPushButton(tr("📦  Export"))
        self.export_btn.setToolTip(tr("Exportieren: Ziele, Schärfung, Photoshop-Ebenen, 16-bit (⌘E)."))
        self.export_btn.setEnabled(False); self.export_btn.clicked.connect(self.export_result)

        # One-Click „Veredeln": GraXpert (Gradient + Entrauschen) auf das lineare Ergebnis —
        # der übliche Schritt nach dem Stacken. Nur bei Himmels-Modulen sinnvoll.
        self.enhance_btn = QPushButton(tr("✨  Veredeln"))
        self.enhance_btn.setToolTip(tr("Eigene Bildverarbeitung: Hintergrund ausgleichen und Rauschen reduzieren."))
        self.enhance_btn.setEnabled(False); self.enhance_btn.clicked.connect(self.enhance_result)

        self.tools_btn = QToolButton()
        self.tools_btn.setText(tr("🛠  Werkzeuge  ▾")); self.tools_btn.setPopupMode(QToolButton.InstantPopup)
        self.tools_btn.setEnabled(True)   # immer offen — der Kontrollpunkt-Editor braucht kein Ergebnis
        menu = QMenu(self.tools_btn)

        def _act(text, fn):
            a = QAction(text, self); a.triggered.connect(fn); a.setEnabled(False)
            menu.addAction(a); return a
        self.openfolder_btn = _act(tr("📁  Ausgabe-Ordner"), self.open_folder)
        self.open_btn = _act(tr("Im Finder anzeigen"), self.open_result)
        self.ghost_btn = _act(tr("👻  Geister-Karte"), self.open_ghostmap)
        self.retouch_btn = _act(tr("✏️  Retusche"), self.open_retouch)
        self._astro_menu_sep = menu.addSeparator()
        self.starless_btn = _act(tr("⭐  Starless-Workflow (Sterne raus → Nebel → zurück)"),
                                 lambda: self._run_starless_workflow())
        self.graxpert_btn = _act(tr("🌌  GraXpert (nur Gradient)"), lambda: self._run_external_tool("graxpert"))
        self.starnet_btn = _act(tr("⭐  StarNet (nur Sterne entfernen)"), lambda: self._run_external_tool("starnet"))
        self.reimport_btn = _act(tr("📥  Bearbeitetes reimportieren"), self.reimport_result)
        self.send_btn = _act(tr("📤  Im Dateimanager zeigen"), self.send_to_tool)
        menu.addSeparator()
        # Manueller Panorama-Kontrollpunkt-Editor — immer verfügbar (nicht an ein Ergebnis gebunden)
        cp = QAction(tr("🧩  Panorama: Kontrollpunkte (manuell)"), self)
        cp.triggered.connect(self.open_controlpoints)
        menu.addAction(cp)
        pixelmath_action = QAction(tr("PixelMath: Bildformeln"), self)
        pixelmath_action.triggered.connect(self.open_pixelmath)
        menu.addAction(pixelmath_action)
        channels_action = QAction(tr("Kanäle trennen und kombinieren"), self)
        channels_action.triggered.connect(self.open_channels)
        menu.addAction(channels_action)
        self.ai_restore_action = QAction(tr("Eigene KI: Rauschen, Hintergrund, Details und Sterne …"), self)
        self.ai_restore_action.triggered.connect(self.open_ai_restore)
        menu.addAction(self.ai_restore_action)
        self.recipe_action = QAction(tr("Bearbeitungsrezepte …"), self)
        self.recipe_action.setShortcut("Ctrl+Shift+R")
        self.recipe_action.triggered.connect(self.open_recipes)
        menu.addAction(self.recipe_action)
        self.astrometry_action = QAction(tr("Himmelsposition bestimmen …"), self)
        self.astrometry_action.triggered.connect(self.open_native_astrometry)
        menu.addAction(self.astrometry_action)
        self.catalogue_action = QAction(tr("Sternkatalog verwalten …"), self)
        self.catalogue_action.triggered.connect(self.open_native_catalogue)
        self.tools_btn.setMenu(menu)

        for index, b in enumerate((self.cmp_btn, self.adjust_btn, self.enhance_btn,
                                   self.export_btn, self.tools_btn)):
            res_btns.addWidget(b, index // 3, index % 3)
        rv.addLayout(res_btns)

        # Filmstreifen: alle Fotos mit Schärfe-Wert, behalten/verworfen (unter dem Bild)
        self.strip_label = QLabel(tr("Bilder (grün = verwendet, rot = aussortiert):"))
        self.strip_label.hide()
        rv.addWidget(self.strip_label)
        self.strip_scroll = QScrollArea()
        self.strip_scroll.setWidgetResizable(True)
        self.strip_scroll.setFixedHeight(132)
        self.strip_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.strip_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.strip_host = QWidget()
        self.strip_lay = QHBoxLayout(self.strip_host)
        self.strip_lay.setAlignment(Qt.AlignLeft)
        self.strip_scroll.setWidget(self.strip_host)
        self.strip_scroll.hide()
        rv.addWidget(self.strip_scroll)

        # ---- RECHTS: Entscheidungs-Panel (Score/„Warum") + Log ----
        rightcol = QWidget()
        rc = QVBoxLayout(rightcol)
        rc.addWidget(QLabel(tr("Analyse & Ergebnis")))
        self.decision = QLabel(tr("Noch kein Ergebnis.\nWähle einen Ordner und starte die Automatik."))
        self.decision.setWordWrap(True); self.decision.setTextFormat(Qt.RichText)
        self.decision.setAlignment(Qt.AlignTop)
        self.decision.setStyleSheet("background:#1c1b22;border:1px solid #2a2836;border-radius:10px;"
                                    "padding:12px;color:#cfd2cd;")
        self.decision.linkActivated.connect(self._panel_link)
        dsc = QScrollArea(); dsc.setWidgetResizable(True); dsc.setWidget(self.decision)
        dsc.setFrameShape(QFrame.NoFrame)
        rc.addWidget(dsc, 3)

        # Schnell-Export: Ein-Klick-Presets direkt neben dem Ergebnis
        rc.addWidget(QLabel(tr("Schnell-Export")))
        chips = QWidget(); chl = QHBoxLayout(chips); chl.setContentsMargins(0, 0, 0, 0); chl.setSpacing(6)
        self.export_chips = []
        for key, lbl in [("instagram", "📷 Instagram"), ("web", "🌐 Web"),
                         ("print", "🖨 " + tr("Druck"))]:
            b = QPushButton(lbl); b.setObjectName("chip")
            b.setToolTip(tr("Ergebnis sofort in dieses Format exportieren (ohne Dialog)."))
            b.clicked.connect(lambda _=False, k=key: self._quick_export(k))
            b.setEnabled(False); chl.addWidget(b); self.export_chips.append(b)
        chl.addStretch(1)
        rc.addWidget(chips)

        rc.addWidget(QLabel(tr("Log")))
        self.log = QPlainTextEdit(); self.log.setReadOnly(True)
        self.log.setFont(QFont("Menlo", 10))
        self.log.setMaximumBlockCount(5000)
        rc.addWidget(self.log, 2)

        split.addWidget(center)
        split.addWidget(rightcol)
        split.setSizes([430, 720, 320])   # Einstellungen · Bild · Entscheidung
        split.setStretchFactor(1, 1)

        self.result_path = None
        self.before_path = None
        self._setup_projects()
        processing_menu = self.menuBar().addMenu(tr("Bearbeitung"))
        processing_menu.addAction(self.ai_restore_action)
        processing_menu.addAction(self.recipe_action)
        processing_menu.addSeparator()
        processing_menu.addAction(pixelmath_action)
        processing_menu.addAction(channels_action)
        processing_menu.addSeparator()
        self.arbeitsplatz_action = QAction(tr("Arbeitsplatz: alle Werkzeuge mit Maske und Verlauf …"), self)
        self.arbeitsplatz_action.setShortcut("Ctrl+Shift+W")
        self.arbeitsplatz_action.triggered.connect(self.open_arbeitsplatz)
        processing_menu.addAction(self.arbeitsplatz_action)
        catalogue_menu = self.menuBar().addMenu(tr("Sternkatalog"))
        catalogue_menu.addAction(self.catalogue_action)
        catalogue_menu.addAction(self.astrometry_action)
        # Gebaut, aber bis 22.11.2026 nur auf der Kommandozeile (Beschriften: gar nicht) erreichbar.
        from ui import werkzeuge_dialog as _wz
        werkzeug_menu = self.menuBar().addMenu(tr("Astro-Werkzeuge"))
        for text, fn in ((tr("Daumenkino (Blink) …"), _wz.blink),
                         (tr("Superbias aus Bias-Aufnahmen …"), _wz.superbias),
                         (tr("Kometenstrukturen (Larson-Sekanina) …"), _wz.larson),
                         (tr("Streifenmuster entfernen (Fourier) …"), _wz.streifen),
                         (tr("Objekte und Koordinatengitter einzeichnen …"), _wz.beschriften),
                         (tr("Himmelsmosaik aus gelösten Bildern …"), _wz.himmelsmosaik),
                         (tr("Lichtkurve messen (Photometrie, AAVSO) …"), _wz.lichtkurve),
                         (tr("Sonne, Mond, Planeten aus Video (Lucky Imaging) …"), _wz.lucky),
                         (tr("Siril-Skript ausführen (Vorverarbeitung, Ha/OIII, RGB) …"),
                          _wz.siril_skript)):
            act = QAction(text, self)
            act.triggered.connect(lambda _=False, f=fn: f(self))
            werkzeug_menu.addAction(act)
        aufnahme_menu = self.menuBar().addMenu(tr("Aufnahme"))
        self.aufnahme_action = QAction(tr("Aufnahme steuern (Kamera, Filterrad, Montierung, N.I.N.A.) …"), self)
        self.aufnahme_action.triggered.connect(self.open_aufnahme)
        aufnahme_menu.addAction(self.aufnahme_action)
        extras_menu = self.menuBar().addMenu(tr("Zusatzprogramme"))
        self.zusatz_action = QAction(tr("Übersicht und Downloads (ASTAP, GraXpert, StarNet, PHD2 …) …"), self)
        self.zusatz_action.triggered.connect(self.open_zusatzprogramme)
        extras_menu.addAction(self.zusatz_action)
        self._restore_settings()
        self._set_step(0)
        self._set_task()
        self._setup_shortcuts()
        # Dropdowns an Textlänge anpassen (gegen abgeschnittene Texte, auch bei EN)
        for cb in self.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        for cb in self.settings_dialog.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self._maybe_check_updates()

    def _maybe_check_updates(self):
        """Beim Start einmal leise auf eine neuere Version prüfen (wenn nicht abgeschaltet)."""
        if app_settings().value("check_updates", "1") == "0":
            return
        self._updchk = _UpdateChecker()
        self._updchk.found.connect(self._on_update_found)
        self._updchk.start()

    def _on_update_found(self, latest, url):
        from constants import VERSION
        if not _version_newer(latest, VERSION):
            return
        self.update_lbl.setText(
            f"⬆ {tr('Neue Version verfügbar')}: <b>{latest}</b> "
            f"<a href='{url}' style='color:#bdf0bd'>{tr('herunterladen')}</a>")
        self.update_lbl.setVisible(True)

    def _on_language(self, _i):
        code = self._lang_codes[self.lang_box.currentIndex()]
        app_settings().setValue("language", code)
        QMessageBox.information(self, tr("Sprache:"),
                                "Die Sprache wird beim nächsten Start angewendet.\n"
                                "Language will be applied on next start.")

    def _apply_preset(self, i):
        """Makro-Vorlage anwenden (Produkte/Münzen/Food)."""
        if not hasattr(self, "dip"):
            return  # UI noch im Aufbau
        presets = {
            0: dict(dip=0.40, absmin=15, sharpen=0, transform="rigid", detector="ORB"),
            1: dict(dip=0.40, absmin=15, sharpen=15, transform="rigid", detector="ORB",
                    multilayer=True, webjpg=True),                       # Produkte
            2: dict(dip=0.45, absmin=18, sharpen=22, transform="rigid", detector="SIFT"),  # Münzen
            3: dict(dip=0.40, absmin=12, sharpen=12, transform="homography", detector="ORB",
                    webjpg=True),                                        # Food
        }
        p = presets.get(i, {})
        if "dip" in p: self.dip.setValue(p["dip"])
        if "absmin" in p: self.absmin.setValue(p["absmin"])
        if "sharpen" in p: self.sharpen.setValue(p["sharpen"])
        for key, combo in (("transform", self.transform), ("detector", self.detector)):
            if key in p:
                j = combo.findText(p[key])
                if j >= 0:
                    combo.setCurrentIndex(j)
        if "multilayer" in p: self.multilayer.setChecked(p["multilayer"])
        if "webjpg" in p: self.webjpg.setChecked(p["webjpg"])

    def _suggest_longexp(self):
        """Bewegungsanalyse der Serie → passenden Langzeit-Effekt vorschlagen (klassisch, kein Server)."""
        folder = self.in_edit.text().strip()
        if not folder or not os.path.isdir(folder):
            QMessageBox.information(self, tr("Effekt vorschlagen"),
                                    tr("Bitte zuerst einen Eingabe-Ordner mit der Serie wählen."))
            return
        try:
            import longexp
            import focus_cull_stack as F
            paths = F.list_images(folder)
            if len(paths) < 2:
                QMessageBox.information(self, tr("Effekt vorschlagen"),
                                        tr("Mindestens 2 Aufnahmen nötig."))
                return
            sug = longexp.suggest_mode(paths)
            i = self.longexp_mode.findData(sug["mode"])
            if i >= 0:
                self.longexp_mode.setCurrentIndex(i)
            QMessageBox.information(self, tr("Vorschlag"), sug["rationale"])
        except Exception as e:
            QMessageBox.warning(self, tr("Effekt vorschlagen"), f"{e}")

    # ---------- Tastatursteuerung ----------
    # Hinweis: Qt bildet "Ctrl+…" auf macOS automatisch auf ⌘ ab.
    SHORTCUTS = [
        ("Leertaste", "Vorher / Nachher"),
        ("← →", "Bild im Filmstreifen wechseln"),
        ("A", "Reihe analysieren"),
        ("S", "Stack / Automatik starten"),
        ("E", "Editor (Camera-Raw)"),
        ("G", "Geister-Karte"),
        ("F", "Fokus-Map"),
        ("R", "Retusche"),
        ("—", "—"),
        ("Ctrl+O", "Eingabe-Ordner wählen"),
        ("Ctrl+Return", "Automatik starten (beste Qualität)"),
        ("Ctrl+Shift+Return", "Manuell starten (Profi)"),
        ("Ctrl+E", "Exportieren"),
        ("Esc", "Stop / zurück zur Modul-Auswahl"),
        ("Ctrl+1 … Ctrl+5", "Modul: Makro / Astro / Hybrid / Langzeit / HDR"),
        ("Ctrl+B", "Anfänger ⟷ Profi umschalten"),
        ("Ctrl+M", "Zur Modul-Auswahl"),
        ("Ctrl+,", "Setup-Menü"),
        ("Ctrl+] / Ctrl+[", "Wizard: weiter / zurück"),
        ("F1 / Ctrl+/", "Diese Tastenkürzel anzeigen"),
    ]

    def _setup_shortcuts(self):
        def sc(seq, fn):
            s = QShortcut(QKeySequence(seq), self)
            s.activated.connect(fn)
            return s
        sc("Ctrl+O", self.pick_input)
        sc("Ctrl+Return", lambda: self.run(auto=True))
        sc("Ctrl+Enter", lambda: self.run(auto=True))
        sc("Ctrl+Shift+Return", lambda: self.run(auto=False) if self.mode_box.currentIndex() == 1 else None)
        sc("Ctrl+,", self.settings_dialog.show)
        sc("Ctrl+B", lambda: self.mode_box.setCurrentIndex(1 - self.mode_box.currentIndex()))
        sc("Ctrl+M", lambda: self.top_stack.setCurrentIndex(0))
        sc("Ctrl+E", self.export_result)
        sc("Ctrl+Shift+A", lambda: self.analyze_series() if self._is_makro() else None)
        sc("Ctrl+D", self.open_dof)
        sc("Ctrl+]", lambda: self._go_step(1))
        sc("Ctrl+[", lambda: self._go_step(-1))
        sc("F1", self._show_shortcuts)
        sc("Ctrl+/", self._show_shortcuts)
        for n in range(self.task_box.count()):    # Ctrl+1…5 — inkl. HDR (Modul 5)
            sc(f"Ctrl+{n + 1}", lambda i=n: self._choose_module(i))
        sc("Esc", self._on_escape)

    def _on_escape(self):
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self.stop()
        elif self.top_stack.currentIndex() == 1:
            self.top_stack.setCurrentIndex(0)

    def _show_shortcuts(self):
        def disp(k):
            if sys.platform == "darwin":
                for a, b in (("Ctrl", "⌘"), ("Shift", "⇧"), ("Return", "⏎"),
                             ("Enter", "⏎"), ("Esc", "⎋")):
                    k = k.replace(a, b)
            return k
        rows = "".join(f"<tr><td style='padding:3px 14px 3px 0;color:#7bd36a;'><b>{disp(k)}</b></td>"
                       f"<td style='padding:3px 0;'>{tr(v)}</td></tr>" for k, v in self.SHORTCUTS)
        dlg = QDialog(self); dlg.setWindowTitle(tr("Tastenkürzel")); dlg.resize(420, 440)
        lay = QVBoxLayout(dlg)
        lbl = QLabel(f"<h3>{tr('Tastenkürzel')}</h3><table>{rows}</table>")
        lbl.setTextFormat(Qt.RichText)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(lbl)
        lay.addWidget(sc)
        b = QPushButton(tr("Schließen")); b.clicked.connect(dlg.accept); lay.addWidget(b)
        dlg.show(); self._sc_dlg = dlg

    def _set_task(self):
        i = self.task_box.currentIndex()
        self.is_astro = i == 1     # 1 = Astro
        self.is_hybrid = i == 2    # 2 = Hybrid (Mosaik / Fokus+Astro)
        self.is_longexp = i == 3   # 3 = Langzeitbelichtung
        self.is_hdr = i == 4       # 4 = HDR (Belichtungsreihe)
        self.astro_group.setChecked(self.is_astro)
        self._apply_visibility()

    def _hybrid_kind_changed(self):
        fa = self.hybrid_kind.currentData() == "fa"
        self.mos_row.setVisible(not fa); self.mosaic_mode.setVisible(not fa)
        self.fa_row.setVisible(fa); self.hybrid_group.setVisible(fa)
        if getattr(self, "is_hybrid", False):
            self.auto_btn.setText(tr("🌃  Fokus+Astro stacken") if fa
                                  else tr("🌗  Mosaik erstellen"))

    def _is_makro(self):
        """Makro (Fokus) = keines der Spezialmodule aktiv. Eine Stelle statt fünf
        kopierter Ausdrücke — die Kopien hatten teils `is_hdr` vergessen."""
        return not (getattr(self, "is_astro", False) or getattr(self, "is_hybrid", False)
                    or getattr(self, "is_longexp", False) or getattr(self, "is_hdr", False))

    def _apply_visibility(self):
        """Eine zentrale Stelle: zeigt nur, was zu Modus (Anfänger/Profi) UND
        Aufgabe (Makro/Astro) passt. Das jeweils andere ist komplett ausgeblendet."""
        pro = self.mode_box.currentIndex() == 1  # 1 = Profi
        astro = getattr(self, "is_astro", False)
        hybrid = getattr(self, "is_hybrid", False)
        longexp = getattr(self, "is_longexp", False)
        hdr = getattr(self, "is_hdr", False)
        makro = self._is_makro()
        self._set_step(0)
        self.astro_group.setVisible(astro)
        # Der Wunsch ist im Anfaenger-Modus das Feld fuer "wie soll das Bild am Schluss
        # aussehen". Ein Makro-Beispiel ("seidiges Wasser, Personen scharf") hilft dort
        # niemandem — der Platzhalter richtet sich nach der Aufgabe.
        if hasattr(self, "vlm_wish"):
            himmel = astro or longexp or hybrid
            self.vlm_wish.setPlaceholderText(
                tr("z. B. „der Nebel kräftiger und wärmer, Sterne nicht ausfressen")
                if himmel else tr("z. B. „seidiges Wasser, Personen scharf"))
        if hasattr(self, "ai_restore_action"):
            self.ai_restore_action.setVisible(astro)
        for widget in self._astro_expert_widgets:
            widget.setVisible(pro)
        if pro:
            self._erweitert_umschalten(self.astro_erweitert.isChecked())
        self.mosaic_group.setVisible(hybrid)
        self.longexp_group.setVisible(longexp)
        self.hdr_group.setVisible(hdr)
        self.preset_group.setVisible(makro)
        for g in (self.g_sel, self.g_ab, self.g_stk, self.g_exp):
            g.setVisible(makro)
        self.g_raw.setVisible(pro and makro)
        # Batch/Watch: Makro, Astro, Langzeit (je Unterordner eine Serie). Nicht Hybrid
        # (Mosaik nutzt alle Kacheln; Fokus+Astro nutzt Unterordner als Positionen).
        self.adv_folder.setVisible(pro and (makro or astro or longexp))
        # KI-Konfiguration liegt im Setup-Menü. Navigation nur im Profi-Makro-Fluss.
        nav = pro and makro
        for wdg in (self.crumb, self.back_btn, self.next_btn):
            wdg.setVisible(nav)
        self.suggest_btn.setVisible(nav)  # KI-Vorschlag nur im Profi-Makro-Fluss
        self.run_btn.setVisible(pro)
        if not pro:
            self.auto_btn.setText(tr("Automatisch verarbeiten"))
        elif astro:
            self.auto_btn.setText(tr("🌌  Astro stacken"))
        elif hybrid:
            self._hybrid_kind_changed()
        elif longexp:
            self.auto_btn.setText(tr("📷  Langzeitbelichtung rechnen"))
        else:
            self.auto_btn.setText(tr("⚡  Automatik — beste Qualität (ein Klick)"))

    # ---------- Wizard-Schritte ----------
    def _set_step(self, i):
        i = max(0, min(self.wizard.count() - 1, i))
        self.wizard.setCurrentIndex(i)
        self.crumb.setText(tr("Schritt ") + self.STEP_NAMES[i])
        self.back_btn.setEnabled(i > 0)
        self.next_btn.setEnabled(i < self.wizard.count() - 1)

    def _go_step(self, delta):
        self._set_step(self.wizard.currentIndex() + delta)

    # ---------- Drag & Drop ----------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(os.path.isdir(u.toLocalFile()) or
                                          os.path.isfile(u.toLocalFile())
                                          for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        """Ordner (oder Datei → deren Ordner) fallen lassen → übernehmen und, im Makro,
        direkt die Reihen-Analyse starten."""
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            folder = p if os.path.isdir(p) else (os.path.dirname(p) if os.path.isfile(p) else None)
            if folder:
                # Modul-Auswahl offen? -> in den Arbeitsbereich wechseln + Modul erraten
                from_welcome = self.top_stack.currentIndex() == 0
                if from_welcome:
                    self.top_stack.setCurrentIndex(1)
                self.in_edit.setText(folder)
                self._append(f"📂 Ordner per Drag&Drop: {folder}\n")
                # Modul nur raten, wenn der Nutzer noch keins bewusst gewählt hat (Drop von der Auswahl)
                if from_welcome:
                    self._guess_and_apply_module(folder)
                self._set_status(tr("Ordner geladen: ") + os.path.basename(folder), color="#58a6ff", bg="#14202e")
                if self.mode_box.currentIndex() == 0:
                    # Null-Klick (Anfänger): direkt die Automatik starten — „rein → fertig"
                    self._append(tr("⚡ Anfänger-Modus: starte Automatik …") + "\n")
                    QTimer.singleShot(200, lambda: self.run(auto=True))
                else:
                    if self._is_makro():  # Profi-Makro: gleich Reihen-Analyse
                        self.analyze_series()
                break

    def _guess_and_apply_module(self, folder):
        """Wahrscheinlichstes Modul aus dem Ordner raten und vorwählen (Einsteiger sparen die Wahl)."""
        try:
            from focus_analysis import guess_module
            key, reason = guess_module(folder)
        except Exception:
            return
        idx = {"makro": 0, "astro": 1, "hybrid": 2, "longexp": 3}.get(key, 0)
        if idx != self.task_box.currentIndex():
            self.task_box.setCurrentIndex(idx)
            self._set_task()
        label = self.task_box.currentText()
        self._append(f"🔎 {tr('Erkannt')}: {label} — {reason}\n")
        self._set_status(f"{tr('Erkannt')}: {label}", color="#7bd36a", bg="#1b2a1b")

    # ---------- Ordnerauswahl ----------
    def pick_input(self):
        d = QFileDialog.getExistingDirectory(self, tr("Eingabe-Ordner wählen"), self.in_edit.text() or os.path.expanduser("~"))
        if d:
            self.in_edit.setText(d)
            self._set_status(tr("Ordner geladen: ") + os.path.basename(d), color="#58a6ff", bg="#14202e")

    def pick_work(self):
        d = QFileDialog.getExistingDirectory(self, tr("Arbeits-Ordner wählen"), self.work_edit.text() or os.path.expanduser("~"))
        if d:
            self.work_edit.setText(d)

    def _pick_into(self, edit):
        d = QFileDialog.getExistingDirectory(self, tr("Ordner wählen"), edit.text() or os.path.expanduser("~"))
        if d:
            edit.setText(d)

    def _pick_file_into(self, edit):
        f, _ = QFileDialog.getOpenFileName(self, tr("Datei wählen"), edit.text() or os.path.expanduser("~"))
        if f:
            edit.setText(f)

    def _on_provider(self, name):
        ep, model = self._providers.get(name, ("", ""))
        if name != "Eigene Adresse":
            self.vlm_ep.setText(ep)
            self.vlm_model.setText(model)

    # ---------- Lauf ----------
    # Vorgaben je Bildstil. Werte aus den Messungen an echten Dual-Band-Daten:
    # farberhaltend 1.8 -> Saettigung 0.075 auf 0.510; Starless 0.35 -> ausgebrannte Pixel
    # 0.573 % auf 0.041 %; Sternverkleinerung 0.4 -> 0.528 % auf 0.260 %.
    # Violettsaum: bei "natur" aus (er soll nichts anfassen), sonst dezent bis voll. Bei
    # "sterne" bewusst voll — wer Sterne betont, sieht den Saum am staerksten.
    _ASTRO_STILE = {
        "natur":  {"banding": 0.0, "unclip": False, "star_reduce": 0.0,
                   "starless": -1.0, "color": 0.0, "unpurple": 0.0,
                   "hg_denoise": 0.0, "nebelkontrast": 0.0},
        "nebel":  {"banding": 0.0, "unclip": True, "star_reduce": 0.4,
                   "starless": 0.35, "color": 1.8, "unpurple": 0.5,
                   "hg_denoise": 0.6, "nebelkontrast": 1.5},
        "sterne": {"banding": 0.0, "unclip": True, "star_reduce": 0.0,
                   "starless": -1.0, "color": 1.3, "unpurple": 1.0,
                   "hg_denoise": 0.5, "nebelkontrast": 0.0},
        "sauber": {"banding": 1.0, "unclip": True, "star_reduce": 0.3,
                   "starless": 0.35, "color": 1.5, "unpurple": 0.7,
                   "hg_denoise": 0.7, "nebelkontrast": 0.0},
    }

    def _stil_anwenden(self):
        """Bildstil -> alle Einzelregler setzen. „Eigen" laesst sie unangetastet."""
        stil = self.astro_stil.currentData()
        werte = self._ASTRO_STILE.get(stil)
        if werte is None:                       # "eigen": nichts ueberschreiben
            self.astro_erweitert.setChecked(True)
            return
        self.astro_banding.setValue(werte["banding"])
        self.astro_unclip.setChecked(werte["unclip"])
        self.astro_star_reduce.setValue(werte["star_reduce"])
        self.astro_starless_stretch.setValue(werte["starless"])
        self.astro_color_stretch.setValue(werte["color"])
        self.astro_unpurple.setValue(werte.get("unpurple", 0.0))
        self.astro_hg_denoise.setValue(werte.get("hg_denoise", 0.0))
        self.astro_nebelkontrast.setValue(werte.get("nebelkontrast", 0.0))

    def _erweitert_umschalten(self, an):
        """Einzelregler ein-/ausblenden. Standardmaessig sind sie versteckt — wer sie nicht
        braucht, soll sie nicht sehen."""
        for w in getattr(self, "_astro_erweitert_widgets", []):
            w.setVisible(bool(an))

    def _gewaehlter_filter(self):
        """Das Filter-Objekt zur Auswahl in der Oberflaeche (oder None)."""
        try:
            import filters as _flt
            return _flt.hole(self.astro_filter.currentData())
        except Exception:
            return None

    def _filter_ist_dualband(self):
        """Traegt der gewaehlte Filter Ha UND OIII? Nur dann ist eine HOO-Trennung sinnvoll."""
        f = self._gewaehlter_filter()
        return bool(f and (f.ist_dualband or f.art == "multiband"))

    def _palette_verfuegbarkeit(self):
        """Die Palettenauswahl nur anbieten, wenn sie ueberhaupt etwas bewirken kann.

        Vorher war sie IMMER bedienbar, obwohl `_common_args` `--palette` nur mitgibt, wenn ein
        Dual-Band-Filter gewaehlt ist. Die Vorgabe ist aber der UV/IR-Sperrfilter — wer also eine
        Palette anklickt, ohne vorher den Filter zu setzen, aendert nichts und erfaehrt auch
        nicht warum. Genau das ist aufgefallen: "ich sehe keine Aenderungen".

        Eine Palette braucht Ha UND OIII getrennt. Bei Breitband gibt es diese Kanaele nicht;
        sie zu erfinden waere kein Bildstil, sondern eine Faelschung. Darum: abschalten und
        sagen, warum.
        """
        if not hasattr(self, "astro_palette"):
            return
        moeglich = self._filter_ist_dualband()
        self.astro_palette.setEnabled(moeglich)
        if moeglich:
            self.astro_palette.setToolTip(tr("Falschfarben-Palette fuer Dual-Band-Daten."))
        else:
            self.astro_palette.setToolTip(tr(
                "Nur mit einem Dual-Band-/Schmalbandfilter moeglich: eine Palette trennt Ha und "
                "OIII, und die gibt es bei Breitband nicht. Oben den Aufnahme-Filter waehlen."))

    def _filter_hinweis(self):
        """Beschreibung des Filters ins Log — und die ehrliche Warnung, wenn die gewaehlte
        Palette dazu gar keine physikalische Grundlage hat (SHO braucht SII)."""
        self._palette_verfuegbarkeit()
        try:
            import filters as _flt
            f = self._gewaehlter_filter()
            if f is None:
                return
            self._append(chr(10) + _flt.beschreibung(f) + chr(10))
            pal = self.astro_palette.currentData() if hasattr(self, "astro_palette") else None
            if pal:
                ok, hinweis = _flt.palette_ehrlich(f, pal)
                if not ok:
                    self._append("   " + hinweis + chr(10))
        except Exception:
            pass

    def _work_dir(self):
        w = self.work_edit.text().strip()
        if w:
            return os.path.abspath(w)
        inp = os.path.abspath(self.in_edit.text().strip())
        return os.path.join(os.path.dirname(inp), "stack_work")

    def _common_args(self, inp):
        """Eingabe/Arbeit, RAW-Entwicklung, Watch, VLM-Verbindung — für beide Modi."""
        args = [SCRIPT, "--input", os.path.abspath(inp), "--max-side", str(self.maxside.value())]
        if self.work_edit.text().strip():
            args += ["--work", os.path.abspath(self.work_edit.text().strip())]
        if self.raw_dev.isChecked():
            args += ["--raw-wb", self.raw_wb.currentText(), "--raw-bps", self.raw_bps.currentText(),
                     "--raw-demosaic", self.raw_demosaic.currentText(),
                     "--raw-look", self.raw_look.currentData()]
            if self.raw_farbprofil.text().strip():
                args += ["--raw-farbprofil", os.path.abspath(self.raw_farbprofil.text().strip())]
            if self.raw_auto_bright.isChecked():
                args += ["--raw-auto-bright"]
            if self.raw_half.isChecked():
                args += ["--raw-half"]
            if self.raw_highlights.isChecked():
                args += ["--raw-highlights"]
            if self.lens_auto.isChecked():
                args += ["--lens-auto"]
            if self.lens_vignette.value() != 0.0:
                args += ["--lens-vignette", str(self.lens_vignette.value())]
            if self.lens_distortion.value() != 0.0:
                args += ["--lens-distortion", str(self.lens_distortion.value())]
            if self.lens_ca.value() != 0.0:
                args += ["--lens-ca", str(self.lens_ca.value())]
        else:
            args += ["--no-raw-develop"]
        if self.batch.isChecked():
            args += ["--batch"]
        if self.watch.isChecked():
            args += ["--watch", "--watch-settle", str(self.watch_settle.value())]
            if getattr(self, "live", None) is not None and self.live.isChecked():
                args += ["--live"]
        if self.vlm_group.isChecked() and self.vlm_ep.text().strip():
            # KEIN erfundener Standardname mehr. Vorher stand hier "gpt-4o-mini" als
            # Rueckfall — auch bei Anbieter "Lokal / eigener Server", dessen Voreinstellung das
            # Modellfeld leer laesst. Am laufenden vLLM geprueft antwortet der darauf mit
            # "The model `gpt-4o-mini` does not exist." (404), und die KI-Funktion tat
            # kommentarlos nichts. Ist das Feld leer, fragt die Pipeline den Server selbst.
            args += ["--vlm-endpoint", self.vlm_ep.text().strip(),
                     "--vlm-model", self.vlm_model.text().strip()]
            if self.vlm_key.text().strip():
                args += ["--vlm-key", self.vlm_key.text().strip()]
            if self.vlm_wish.text().strip():
                args += ["--wish", self.vlm_wish.text().strip()]
        chosen = [k for k, cb in self.exp_targets.items() if cb.isChecked()]
        if chosen:
            args += ["--export", ",".join(chosen)]
        if self.astro_group.isChecked():
            args += ["--astro", "--astro-method", self.astro_method.currentText(),
                     "--astro-kappa", str(self.astro_kappa.value())]
            if not self.astro_register.isChecked():
                args += ["--no-register"]
            if not self.astro_qc.isChecked():
                args += ["--no-astro-qc"]
            if self.astro_stretch.isChecked():
                args += ["--astro-stretch"]
            args += ["--astro-stretch-mode", self.astro_stretch_mode.currentData()]
            if self.astro_stretch_mode.currentData() == "ghs":
                args += ["--astro-ghs-d", str(self.astro_ghs_d.value()),
                         "--astro-ghs-b", str(self.astro_ghs_b.value()),
                         "--astro-ghs-sp", str(self.astro_ghs_sp.value())]
            if self.astro_local_norm.isChecked():
                args += ["--astro-local-norm"]
            if self.astro_tps.isChecked():
                args += ["--astro-tps"]
            if self.astro_pcc.isChecked():
                args += ["--astro-pcc", "--astro-pcc-backend", self.astro_pcc_backend.currentData()]
                if self.astro_oscsensor.text().strip():
                    args += ["--astro-oscsensor", self.astro_oscsensor.text().strip()]
                if self.astro_narrowband.isChecked() and self.astro_pcc_backend.currentData() == "siril":
                    args += ["--astro-narrowband"]
                if self.astrometry_key.text().strip():
                    args += ["--astrometry-key", self.astrometry_key.text().strip()]
            if self._filter_ist_dualband():
                args += ["--dualband", "--palette", self.astro_palette.currentData()]
            if not self.astro_auto.isChecked():   # manuelle Aufbereitung statt Auto/KI
                args += ["--astro-bright", str(self.astro_bright.value()),
                         "--astro-saturation", str(self.astro_sat.value()),
                         "--astro-color", str(self.astro_color.value())]
            if self.astro_bg.isChecked():
                args += ["--bg-extract"]
                _bb = self.astro_bg_backend.currentData()
                if _bb and _bb != "own":
                    args += ["--astro-bg-backend", str(_bb)]
            if self.astro_deconv.isChecked():
                args += ["--astro-deconv", "--astro-deconv-iter", str(self.astro_deconv_iter.value())]
            if self.astro_denoise.value() > 0:
                args += ["--astro-denoise", str(self.astro_denoise.value())]
            if self.astro_weight.isChecked():
                args += ["--astro-weight"]
            if self.astro_starless.isChecked():
                args += ["--astro-starless-classic"]
            if self.astro_fits.isChecked():
                args += ["--fits-out"]
            args += ["--astro-align", self.astro_align.currentData(),
                     "--astro-debayer", self.astro_debayer.currentData()]
            if getattr(self, "astro_komet", None) is not None and self.astro_komet.isChecked():
                args += ["--astro-komet"]
            if self.astro_cosmetic.isChecked():
                args += ["--astro-cosmetic"]
            if self.astro_drizzle_true.isChecked() or int(self.astro_drizzle.currentData()) > 1:
                args += ["--astro-drizzle", str(self.astro_drizzle.currentData())]
                if self.astro_drizzle_true.isChecked():
                    args += ["--astro-drizzle-true"]
            if self.astro_bin.currentData() and int(self.astro_bin.currentData()) > 1:
                args += ["--bin", str(self.astro_bin.currentData())]
            if not self.astro_autocalib.isChecked():
                args += ["--no-auto-calib"]
            if self._extra_sessions:
                args += ["--also"] + self._extra_sessions
            if self.astro_dark.text().strip():
                args += ["--dark", self.astro_dark.text().strip()]
            if self.astro_flat.text().strip():
                args += ["--flat", self.astro_flat.text().strip()]
            if self.astro_bias.text().strip():
                args += ["--bias", self.astro_bias.text().strip()]
            args += ["--astro-engine", self.astro_engine.currentData() or "own"]
            if self.astro_filter.currentData():
                args += ["--filter", str(self.astro_filter.currentData())]
            if self.siril_path.text().strip():
                args += ["--siril-path", self.siril_path.text().strip()]
            # Der GraXpert-Pfad wurde gesammelt und gespeichert, aber nie weitergegeben: die
            # Pipeline suchte GraXpert selbst und fand ein Programm am eigenen Ort nicht.
            if self.graxpert_path.text().strip():
                args += ["--graxpert-path", self.graxpert_path.text().strip()]
            args += self.weitere_astro.argumente()
        if getattr(self, "is_hybrid", False):
            if self.hybrid_kind.currentData() == "fa":
                args += ["--hybrid-fa", "--hybrid-group", str(self.hybrid_group.value()),
                         "--astro-method", self.astro_method.currentText(),
                         "--astro-kappa", str(self.astro_kappa.value())]
                if not self.astro_register.isChecked():
                    args += ["--no-register"]
            else:
                args += ["--mosaic", "--mosaic-mode", self.mosaic_mode.currentText()]
        if getattr(self, "is_longexp", False):
            args += ["--longexp",
                     "--longexp-mode", self.longexp_mode.currentData(),
                     "--longexp-align", self.longexp_align.currentData(),
                     "--longexp-strength", str(self.longexp_strength.value())]
            if self.longexp_gapfill.isChecked():
                args += ["--longexp-gapfill"]
            if self.longexp_sigma.isChecked():
                args += ["--longexp-sigma"]
            if self.longexp_freeze_auto.isChecked():
                args += ["--longexp-freeze-auto"]
            if self.longexp_freeze.value() > 0.0:
                args += ["--longexp-freeze", str(self.longexp_freeze.value())]
        if getattr(self, "is_hdr", False):
            args += ["--hdr", "--hdr-bracket", str(self.hdr_bracket.value()),
                     "--hdr-look", self.hdr_look.currentData(),
                     "--hdr-deghost", self.hdr_deghost.currentData(),
                     "--hdr-method", self.hdr_method.currentData(),
                     "--hdr-tonemap", self.hdr_tonemap.currentText()]
            if self.hdr_deghost_flow.isChecked():
                args += ["--hdr-deghost-flow"]
        return args

    def _build_args(self, auto):
        inp = self.in_edit.text().strip()
        args = self._common_args(inp)
        # Verschmelzungs-Methode, Motiv-/Paar-Ausrichtung & Merge gelten in Auto- wie Handbetrieb
        if self.focus_method.currentText() != "pyramid":
            args += ["--focus-method", self.focus_method.currentText()]
        if self.focus_radius.value() >= 0:
            args += ["--focus-radius", str(self.focus_radius.value())]
        if self.focus_smoothing.value() >= 0:
            args += ["--focus-smoothing", str(self.focus_smoothing.value())]
        if self.focus_breathing.isChecked():
            args += ["--focus-breathing"]
        if self.focus_regularize.isChecked():
            args += ["--focus-regularize"]
        if self.moving_subject.isChecked():
            args += ["--moving-subject"]
        if self.align_sequential.isChecked():
            args += ["--align-sequential"]
        if self.merge_tree.isChecked():
            args += ["--merge", "tree"]
        args += self.weitere_allgemein.argumente()
        if auto:
            return args + ["--auto"]
        # manueller Modus: alle Regler übernehmen
        args += ["--dip-ratio", str(self.dip.value()),
                 "--abs-min", str(self.absmin.value()),
                 "--prefix", self.prefix.text() or "stack_",
                 "--transform", self.transform.currentText(),
                 "--detector", self.detector.currentText(),
                 "--sharpen", str(self.sharpen.value()),
                 "--denoise", str(self.denoise.value())]
        if not self.align_on.isChecked():
            args += ["--no-align"]
        if self.reverse.isChecked():
            args += ["--reverse"]
        if self.multilayer.isChecked():
            args += ["--multilayer"]
        if self.webjpg.isChecked():
            args += ["--web-jpg"]
        if self.ai_enhance.isChecked():
            args += ["--ai-enhance"]
        if self.ghost_map.isChecked():
            args += ["--ghost-map"]
        if self.deghost.isChecked():
            args += ["--deghost"]
        if self.alt_merge.isChecked():
            args += ["--alt-merge"]
        if self.slabs.value() >= 2:
            args += ["--slabs", str(self.slabs.value())]
        # Astro-Feinwerte (vom Bildstil gesetzt oder von Hand unter „Erweitert")
        if getattr(self, "astro_unmix", None) is not None and self.astro_unmix.value() >= 0:
            args += ["--unmix", str(self.astro_unmix.value())]
        if getattr(self, "astro_banding", None) is not None and self.astro_banding.value() > 0:
            args += ["--astro-banding", str(self.astro_banding.value())]
            if self.astro_banding_vert.isChecked():
                args += ["--astro-banding-vertical"]
        if getattr(self, "astro_unclip", None) is not None and self.astro_unclip.isChecked():
            args += ["--astro-unclip-stars"]
        if getattr(self, "astro_star_reduce", None) is not None and self.astro_star_reduce.value() > 0:
            args += ["--astro-star-reduce", str(self.astro_star_reduce.value())]
        if (getattr(self, "astro_starless_stretch", None) is not None
                and self.astro_starless_stretch.value() >= 0):
            args += ["--astro-starless-stretch", str(self.astro_starless_stretch.value())]
        if (getattr(self, "astro_color_stretch", None) is not None
                and self.astro_color_stretch.value() > 0):
            args += ["--astro-color-stretch", str(self.astro_color_stretch.value())]
        if (getattr(self, "astro_unpurple", None) is not None
                and self.astro_unpurple.value() > 0):
            args += ["--astro-unpurple", str(self.astro_unpurple.value())]
        if (getattr(self, "astro_hg_denoise", None) is not None
                and self.astro_hg_denoise.value() > 0):
            args += ["--astro-hintergrund-entrauschen", str(self.astro_hg_denoise.value())]
        if (getattr(self, "astro_nebelkontrast", None) is not None
                and self.astro_nebelkontrast.value() > 0):
            args += ["--astro-nebelkontrast", str(self.astro_nebelkontrast.value())]
        if getattr(self, "astro_synthstar", None) is not None and self.astro_synthstar.isChecked():
            args += ["--astro-synthstar"]
        if getattr(self, "dark_skalieren", None) is not None and self.dark_skalieren.isChecked():
            args += ["--dark-skalieren"]
        if self.dedup.isChecked():
            args += ["--dedup", "--dup-thresh", str(self.dupthresh.value())]
        if self.reject_blurry.isChecked():
            args += ["--reject-blurry", "--blurry-rel", str(self.blurry_rel.value())]
        if self.nostack.isChecked():
            args += ["--no-stack"]
        if self.vlm_group.isChecked() and self.vlm_ep.text().strip():
            args += ["--vlm-qc"]  # manueller Wind/Bewegungs-QC
        return args

    def _start_pipeline(self, proc, args):
        """Pipeline-Subprozess starten — im gebündelten Binary (PyInstaller) über den
        `--cli`-Einstiegspunkt des Binaries selbst, sonst `python -u focus_cull_stack.py`.

        Das Kind bekommt PYTHONIOENCODING=utf-8 mit: `_on_output` dekodiert den Strom als
        UTF-8, das Kind schrieb aber in der Locale-Codepage (Windows: cp1252). Ergebnis waren
        Umlaut-Salat und — bei „→/σ" in der Logzeile — ein harter UnicodeEncodeError, der den
        ganzen Lauf abbrach. Gilt auch fürs gebündelte Binary, das kein `-u`/kein main() sieht."""
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        proc.setProcessEnvironment(env)
        if getattr(sys, "frozen", False):
            proc.start(sys.executable, ["--cli"] + args[1:])   # args[0] = SCRIPT-Pfad weglassen
        else:
            proc.start(sys.executable, ["-u"] + args)

    def _farbprofil_waehlen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, tr("Farbprofil wählen"), "",
                                              tr("ForgePix-Farbprofil (*.farbprofil.json *.json)"))
        if pfad:
            self.raw_farbprofil.setText(pfad)

    def _farbprofil_aus_karte(self):
        """Aus einem Foto mit Farbkarte ein Profil machen (core/farbkarte.py)."""
        from PySide6.QtWidgets import QMessageBox
        pfad, _ = QFileDialog.getOpenFileName(self, tr("Foto mit Farbkarte wählen"))
        if not pfad:
            return
        import sys as _sys
        _sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
        import farbkarte
        import focus_cull_stack as _fcs
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if os.path.splitext(pfad)[1].lower() in _fcs.RAW_EXTS:
                bild = _fcs.develop_raw_to_bgr(pfad, wb=self.raw_wb.currentText(), look="neutral")
            else:
                bild = _fcs.imread(pfad, -1)
            if bild is None:
                raise ValueError(tr("Bild nicht lesbar:") + " " + pfad)
            profil = farbkarte.profil_erstellen(bild, pfad, log=self._append)
            ziel = os.path.splitext(pfad)[0] + ".farbprofil.json"
            farbkarte.profil_speichern(profil, ziel)
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, tr("Farbprofil"), str(e))
            return
        QApplication.restoreOverrideCursor()
        self.raw_farbprofil.setText(ziel)
        de = profil["delta_e"]
        QMessageBox.information(
            self, tr("Farbprofil"),
            tr("Profil gespeichert:") + "\n%s\n\n" % ziel
            + tr("Farbabstand (ΔE 2000): vorher %(v)s, nachher %(n)s, ehrlich geprüft %(e)s")
            % {"v": de["vorher"], "n": de["nachher"], "e": de["eins_ausgelassen"]})

    def run(self, auto=False):
        # Doppelstart verhindern (Tastenkürzel umgehen die deaktivierten Buttons)
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self._append("\n(Ein Lauf läuft bereits — bitte warten oder Stop.)\n")
            return
        inp = self.in_edit.text().strip()
        if not inp or not os.path.isdir(inp):
            QMessageBox.warning(self, tr("Fehler"), tr("Bitte einen gültigen Eingabe-Ordner wählen."))
            return
        if self.astro_group.isChecked() or auto:
            from astro_input import series_folders
            series = series_folders(inp)
            if series:
                if len(series) == 1:
                    inp = series[0][0]
                else:
                    labels = ["%s — %d FITS" % (os.path.relpath(p, inp), n) for p, n in series]
                    selected, ok = QInputDialog.getItem(
                        self, tr("Astro-Serie auswählen"),
                        tr("Welches Objekt möchtest du entwickeln?"), labels, 0, False)
                    if not ok:
                        return
                    inp = series[labels.index(selected)][0]
                self.in_edit.setText(inp)
                self._guess_and_apply_module(inp)
        # Vorab-Check: genug Bilder vorhanden? (Astro/Langzeit/Mosaik brauchen ≥2)
        try:
            import focus_cull_stack as F
            n = len(F.list_images(inp))
            if n == 0:  # evtl. Batch/Hybrid mit Unterordnern
                n = sum(len(F.list_images(os.path.join(inp, d)))
                        for d in os.listdir(inp) if os.path.isdir(os.path.join(inp, d)))
            # Astro/Langzeit/Mosaik/HDR brauchen ≥2 Aufnahmen (HDR fehlte hier früher)
            need = 1 if self._is_makro() else 2
            if n < max(need, 1) or (need == 2 and n < 2):
                if QMessageBox.question(
                        self, tr("Wenige Bilder"),
                        tr("Im Ordner wurden nur %d Bild(er) gefunden. Trotzdem starten?") % n
                        ) != QMessageBox.Yes:
                    return
        except Exception:
            pass
        args = self._build_args(auto)
        self._live_stop_file = None
        if "--live" in args:
            import uuid
            self._live_stop_file = os.path.join(tempfile.gettempdir(), "forgepix-stop-" + uuid.uuid4().hex)
            args += ["--stop-file", self._live_stop_file]
        self._pipeline_starten(args, auto)

    def _pipeline_starten(self, args, auto=False):
        """Die Pipeline mit fertigen Argumenten starten (Automatik, Profi-Lauf und die
        Werkzeuge Lucky Imaging / Lichtkurve teilen sich diesen Weg)."""
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self._append("\n(Ein Lauf läuft bereits — bitte warten oder Stop.)\n")
            return
        self.log.clear()
        # erst Pixmap leeren, DANN Text setzen — umgekehrt löscht setPixmap den Text sofort wieder
        self.preview.setPixmap(QPixmap()); self.preview.setText(tr("— läuft —"))
        self._live_anzeige_starten()
        self.open_btn.setEnabled(False); self.retouch_btn.setEnabled(False)
        self.cmp_btn.setEnabled(False); self.openfolder_btn.setEnabled(False)
        self.export_btn.setEnabled(False); self.tools_btn.setEnabled(False)
        self.result_path = None; self.before_path = None; self._last_rationale = ""
        # Der Vorschlag des letzten Laufs gilt fuer den letzten Lauf. Bliebe er stehen, waere er
        # ein Rat zu einem Bild, das es nicht mehr gibt.
        self._rat_schalter = []
        if getattr(self, "rat_bar", None) is not None:
            self.rat_bar.hide()
        self.progress.setRange(0, 0); self.progress.show()  # erst „beschäftigt“
        if auto:
            self._append(tr("Automatik: Aufnahmen prüfen, ausrichten und zusammenrechnen. KI ist optional.") + "\n")
        # API-Schlüssel im Log-Echo maskieren (Nutzer teilen Logs bei Bugreports)
        shown = list(args)
        for flag in ("--vlm-key", "--astrometry-key"):
            if flag in shown and shown.index(flag) + 1 < len(shown):
                shown[shown.index(flag) + 1] = "***"
        self._append(f"$ python3 {' '.join(shown)}\n")

        if self.proc is not None:
            self.proc.deleteLater()   # alte QProcess-Instanz freigeben (akkumulierte sonst)
        self._pending_out = b""       # Rest-Bytes einer evtl. zerteilten UTF-8-Sequenz
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._on_output)
        self.proc.finished.connect(self._on_finished)
        self._start_pipeline(self.proc, args)
        self.run_btn.setEnabled(False); self.auto_btn.setEnabled(False); self.stop_btn.setEnabled(True)
        self._set_status(tr("Läuft …"), color="#d4a72c", bg="#2a2510")

    def stop(self):
        if self.proc and self.proc.state() != QProcess.NotRunning:
            if getattr(self, "_live_stop_file", None):
                with open(self._live_stop_file, "w", encoding="utf-8") as f:
                    f.write("stop")
                self.stop_btn.setEnabled(False)
                self._append(tr("Live-Aufnahme wird beendet. Das Ergebnis wird noch gespeichert.") + "\n")
                return
            # SIGTERM zuerst (Watch-Modus beendet sauber zwischen zwei Stacks); danach hart
            self.proc.terminate()
            if not self.proc.waitForFinished(3000):
                self.proc.kill()
            self._append("\n[abgebrochen]\n")

    # ---------- KI-Vorschlag ----------
    def suggest(self):
        inp = self.in_edit.text().strip()
        if not inp or not os.path.isdir(inp):
            QMessageBox.warning(self, tr("Fehler"), tr("Bitte zuerst einen gültigen Eingabe-Ordner wählen."))
            return
        ep = self.vlm_ep.text().strip()
        if not ep:
            QMessageBox.warning(self, tr("Fehler"), tr("Für den Vorschlag wird der VLM-Endpoint benötigt."))
            return
        args = [SCRIPT, "--input", os.path.abspath(inp), "--suggest",
                "--vlm-endpoint", ep, "--vlm-model", self.vlm_model.text().strip(),
                "--max-side", str(self.maxside.value())]
        if self.vlm_key.text().strip():
            args += ["--vlm-key", self.vlm_key.text().strip()]
        if self.vlm_wish.text().strip():
            args += ["--wish", self.vlm_wish.text().strip()]
        self._append("\n🤖 Hole KI-Vorschlag …\n")
        self.suggest_btn.setEnabled(False); self.run_btn.setEnabled(False); self.auto_btn.setEnabled(False)
        if getattr(self, "sug_proc", None) is not None:
            self.sug_proc.deleteLater()   # alte Instanz freigeben
        self.sug_proc = QProcess(self)
        self.sug_proc.readyReadStandardError.connect(
            lambda: self._append(ANSI.sub("", bytes(self.sug_proc.readAllStandardError()).decode(errors="replace"))))
        self.sug_proc.finished.connect(self._on_suggest_done)
        self._start_pipeline(self.sug_proc, args)

    def _on_suggest_done(self, code, _status):
        self.suggest_btn.setEnabled(True); self.run_btn.setEnabled(True); self.auto_btn.setEnabled(True)
        out = bytes(self.sug_proc.readAllStandardOutput()).decode(errors="replace").strip()
        import json as _json
        try:
            sug = _json.loads(out)
        except Exception:
            self._append(f"\n[Vorschlag fehlgeschlagen] {out[:300]}\n")
            QMessageBox.warning(self, tr("Vorschlag fehlgeschlagen"), out[:500] or tr("keine Antwort"))
            return
        if "error" in sug:
            QMessageBox.warning(self, tr("Vorschlag fehlgeschlagen"), str(sug["error"]))
            return
        self._show_suggestion(sug)

    def _show_suggestion(self, s):
        summary = (
            f"Motiv: {s.get('subject', '?')}\n"
            f"Frames: {s.get('n_frames', '?')}\n\n"
            f"Einbruch-Ratio (dip):   {s.get('dip_ratio')}\n"
            f"Struktur-Minimum:       {s.get('abs_min')}\n"
            f"Duplikat-Culling:       {'an' if s.get('dedup') else 'aus'}\n"
            f"VLM-QC:                 {'an' if s.get('vlm_qc') else 'aus'}\n\n"
            f"Transform / Detektor:   {s.get('transform')} / {s.get('detector')}\n"
            f"Nachschärfen:           {s.get('sharpen')} %\n"
            f"Reihenfolge umkehren:   {'ja' if s.get('reverse') else 'nein'}\n\n"
            f"Begründung:\n{s.get('rationale', '')}"
        )
        self._append("\n--- KI-Vorschlag ---\n" + summary + "\n")
        box = QMessageBox(self)
        box.setWindowTitle(tr("KI-Vorschlag"))
        box.setIcon(QMessageBox.Information)
        box.setText(tr("Vorgeschlagene Einstellungen:"))
        box.setInformativeText(summary)
        apply_b = box.addButton(tr("Übernehmen"), QMessageBox.AcceptRole)
        box.addButton(tr("Verwerfen"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is apply_b:
            self._apply_suggestion(s)
            self._append("[Vorschlag übernommen]\n")

    def _apply_suggestion(self, s):
        def set_combo(combo, val):
            if val:
                i = combo.findText(str(val))
                if i >= 0:
                    combo.setCurrentIndex(i)
        try:
            if s.get("dip_ratio") is not None:
                self.dip.setValue(float(s["dip_ratio"]))
            if s.get("abs_min") is not None:
                self.absmin.setValue(float(s["abs_min"]))
            self.dedup.setChecked(bool(s.get("dedup")))
            set_combo(self.transform, s.get("transform"))
            set_combo(self.detector, s.get("detector"))
            if s.get("sharpen") is not None:
                self.sharpen.setValue(float(s["sharpen"]))
            self.reverse.setChecked(bool(s.get("reverse")))
        except (TypeError, ValueError) as e:
            QMessageBox.warning(self, tr("Hinweis"), tr("Konnte nicht alle Werte übernehmen: ") + str(e))

    def _append(self, text):
        sb = self.log.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 4
        self.log.insertPlainText(text)
        if at_bottom:
            sb.setValue(sb.maximum())

    # ---------- Statuszeile ----------
    # --- Lokale KI (Stufe 4) --------------------------------------------------------------
    def _lokale_ki_eintragen(self, gefunden):
        """Einen gefundenen Server in die Felder schreiben und die KI-Gruppe einschalten."""
        self.vlm_ep.setText(gefunden["url"])
        if gefunden["modelle"]:
            self.vlm_model.setText(gefunden["modelle"][0])
        self.vlm_key.setText("")
        i = self.vlm_provider.findText(tr("Eigene Adresse"))
        if i >= 0:
            self.vlm_provider.setCurrentIndex(i)
        self.vlm_group.setChecked(True)

    def _lokale_ki_suchen(self):
        """Einen KI-Server auf diesem Rechner finden — und wenn keiner da ist, sagen wie.

        Laedt von sich aus NICHTS herunter. Ein Modell ist mehrere hundert Megabyte; das
        passiert nur, wenn jemand im Dialog ausdruecklich zustimmt.
        """
        import sys as _sys
        from PySide6.QtWidgets import QMessageBox
        _sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "core"))
        import lokales_modell

        self.lokale_ki_btn.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            eigene = self.vlm_ep.text().strip() or None
            gefunden = lokales_modell.server_suchen(zusaetzlich=eigene, log=self._append,
                                                    timeout=1.0)
            if gefunden is None and lokales_modell.ollama_pfad():
                # Installiert, aber nicht gestartet — das ist der haeufigste Fall und laesst
                # sich ohne Zutun beheben.
                self._append(tr("  Ollama ist installiert, aber nicht gestartet — wird "
                                "gestartet …") + "\n")
                if lokales_modell.ollama_starten(log=self._append):
                    gefunden = lokales_modell.server_suchen(log=self._append, timeout=1.0)
        finally:
            QApplication.restoreOverrideCursor()
            self.lokale_ki_btn.setEnabled(True)

        if gefunden and gefunden["modelle"]:
            self._lokale_ki_eintragen(gefunden)
            QMessageBox.information(
                self, tr("Lokale KI"),
                tr("Gefunden: %(name)s unter %(url)s\n\nModell: %(modell)s\n\n"
                   "Die Felder sind eingetragen. Trage unter „Wunsch“ ein, wie das Bild "
                   "aussehen soll.")
                % {"name": gefunden["name"], "url": gefunden["url"],
                   "modell": gefunden["modelle"][0]})
            return

        # Ab hier gibt es keinen brauchbaren Server. Erst berichten, dann fragen.
        bericht = lokales_modell.bericht(log=lambda *a: None)
        self._append("\n" + bericht + "\n")
        if gefunden is not None:
            self._lokale_ki_eintragen(gefunden)     # Server laeuft, nur ohne Modell

        if not lokales_modell.ollama_pfad():
            QMessageBox.information(
                self, tr("Lokale KI"),
                tr("Auf diesem Rechner läuft kein KI-Server.\n\n%(bericht)s")
                % {"bericht": bericht})
            return

        vorschlag = lokales_modell.EMPFOHLEN[0]
        antwort = QMessageBox.question(
            self, tr("Modell herunterladen?"),
            tr("Es ist noch kein Modell da.\n\nForgePix kann „%(name)s“ holen "
               "(%(groesse)s, %(grund)s). Der Download läuft über Ollama und braucht "
               "Internet.\n\nJetzt herunterladen?")
            % {"name": vorschlag[0], "groesse": vorschlag[1], "grund": vorschlag[2]},
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if antwort != QMessageBox.Yes:
            self._append(tr("  Kein Download. Die Bearbeitung läuft ohne KI vollständig "
                            "weiter.") + "\n")
            return
        self._modell_laden(vorschlag[0])

    def _modell_laden(self, name):
        """`ollama pull` als Unterprozess, damit die Oberflaeche nicht einfriert.

        Ein Modell ist mehrere hundert Megabyte — ein blockierender Aufruf haette das Fenster
        minutenlang eingefroren, und der Benutzer haette es fuer abgestuerzt gehalten.
        """
        import sys as _sys
        _sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "core"))
        import lokales_modell

        exe = lokales_modell.ollama_pfad()
        if not exe:
            return
        self._append(tr("  Lade %s herunter …") % name + "\n")
        self.lokale_ki_btn.setEnabled(False)
        self._pull_proc = QProcess(self)
        self._pull_proc.setProcessChannelMode(QProcess.MergedChannels)
        self._pull_proc.readyReadStandardOutput.connect(
            lambda: self._append(bytes(self._pull_proc.readAllStandardOutput())
                                 .decode(errors="replace")))
        self._pull_proc.finished.connect(lambda code, _st: self._modell_fertig(name, code))
        self._pull_proc.start(exe, ["pull", name])

    def _modell_fertig(self, name, code):
        from PySide6.QtWidgets import QMessageBox
        import sys as _sys
        _sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "core"))
        import lokales_modell

        self.lokale_ki_btn.setEnabled(True)
        if code != 0:
            self._append(tr("  Download fehlgeschlagen (Code %d).") % code + "\n")
            QMessageBox.warning(self, tr("Lokale KI"),
                                tr("Der Download von %s ist fehlgeschlagen.") % name)
            return
        gefunden = lokales_modell.server_suchen(log=self._append, timeout=1.0)
        if gefunden:
            self._lokale_ki_eintragen(gefunden)
        # Den geladenen Namen setzen, auch wenn der Server ihn noch nicht auflistet.
        self.vlm_model.setText(name)
        self.vlm_group.setChecked(True)
        QMessageBox.information(self, tr("Lokale KI"),
                                tr("%s ist geladen und eingetragen.") % name)

    # --- Vorschlag des Regelwerks und des Sprachmodells -----------------------------------
    # Zuordnung SCHALTER -> was in der Oberflaeche zu tun ist. Bewusst je Schalter und nicht je
    # fertiger Zeichenkette: das Regelwerk sagt feste Dinge ("--bin 2"), das Sprachmodell waehlt
    # die Zahl selbst ("--astro-saturation 1.2"). Beides zerfaellt hier in dieselben Bausteine.
    #
    # Jeder Eintrag: schalter -> (name, braucht_wert, setzen(wert) -> bool)
    # `setzen` gibt False zurueck, wenn das Bedienelement fehlt — dann wird das dem Benutzer
    # gesagt, statt es still zu verschlucken. Ein Knopf, der behauptet etwas gesetzt zu haben
    # und es nicht tut, waere schlimmer als gar kein Knopf.
    def _rat_zuordnung(self):
        def haken(name, wert=True):
            def f(_w=None):
                e = getattr(self, name, None)
                if e is None:
                    return False
                e.setChecked(wert)
                return True
            return f

        def zahl(name, standard=None):
            def f(w=None):
                e = getattr(self, name, None)
                if e is None:
                    return False
                v = standard if w is None else w
                if v is None:
                    return False
                e.setValue(v)
                return True
            return f

        def auswahl(name, standard=None):
            def f(w=None):
                e = getattr(self, name, None)
                if e is None:
                    return False
                v = standard if w is None else w
                i = e.findData(int(v)) if v is not None else -1
                if i < 0:
                    return False
                e.setCurrentIndex(i)
                return True
            return f

        return {
            "--bg-extract": (tr("Hintergrund entfernen"), False, haken("astro_bg")),
            "--astro-synthstar": (tr("Sternformen neu setzen"), False,
                                  haken("astro_synthstar")),
            "--astro-unclip-stars": (tr("Ausgefressene Sternkerne einfärben"), False,
                                     haken("astro_unclip")),
            "--astro-deconv": (tr("Dekonvolution"), False, haken("astro_deconv")),
            "--astro-pcc": (tr("Sternbasierter Farbabgleich"), False, haken("astro_pcc")),
            "--astro-drizzle-true": (tr("Drizzle aus den Originalmessungen"), False,
                                     haken("astro_drizzle_true")),
            "--astro-starless-stretch": (tr("Sternlos strecken"), True,
                                         zahl("astro_starless_stretch", 0.35)),
            "--astro-saturation": (tr("Farbsättigung"), True, zahl("astro_sat")),
            "--astro-bright": (tr("Helligkeit"), True, zahl("astro_bright")),
            "--astro-color": (tr("Farbstärke"), True, zahl("astro_color")),
            "--astro-denoise": (tr("Entrauschen"), True, zahl("astro_denoise")),
            "--astro-drizzle": (tr("Ausgabegröße"), True, auswahl("astro_drizzle", 2)),
            "--bin": (tr("Binning"), True, auswahl("astro_bin", 2)),
        }

    def _rat_zerlegen(self, schalterliste):
        """Eine Schalterliste in (schalter, wert)-Paare zerlegen; Unbekanntes kommt zurueck.

        Returns:
            (paare, unbekannt) — `unbekannt` sind die Bestandteile, die kein Bedienelement
            haben. Sie werden dem Benutzer genannt, nicht verschluckt.
        """
        zuordnung = self._rat_zuordnung()
        paare, unbekannt = [], []
        i = 0
        while i < len(schalterliste):
            t = schalterliste[i]
            if t not in zuordnung:
                unbekannt.append(t)
                i += 1
                continue
            _name, braucht_wert, _tu = zuordnung[t]
            wert = None
            if braucht_wert and i + 1 < len(schalterliste):
                try:
                    wert = float(schalterliste[i + 1])
                    i += 1
                except ValueError:
                    wert = None          # naechster Eintrag ist selbst ein Schalter
            paare.append((t, wert))
            i += 1
        return paare, unbekannt

    def _warnung_zeigen(self, text):
        """Ein kritischer Befund der Vorpruefung — sichtbar, solange der Lauf noch laeuft.

        Kein Knopf: hier gibt es nichts zu setzen. Zwei Kameras in einem Ordner loest man,
        indem man die Aufnahmen trennt, nicht mit einem Schalter. Der Balken sagt nur, dass
        das Ergebnis so nichts wird — frueh genug, um abzubrechen.
        """
        self._rat_schalter = []
        self.rat_lbl.setText("⚠  " + text)
        self.rat_btn.setEnabled(False)
        self.rat_btn.setVisible(False)
        self.rat_bar.setStyleSheet(
            "background:#2e1a1a;border:1px solid #6a2a2a;border-radius:8px;")
        self.rat_lbl.setStyleSheet("color:#f0c0c0;font-size:12px;border:none;")
        self.rat_bar.show()

    def _rat_zeigen(self, zeile, quelle="regelwerk"):
        """Den Marker RAT:/WUNSCH:<schalter> in einen lesbaren Vorschlag verwandeln.

        `quelle` unterscheidet Regelwerk (gemessen, deterministisch) von Sprachmodell
        (formuliert). Das gehoert in den Text: eine Modellantwort neben eine Messung zu stellen,
        ohne den Unterschied zu benennen, waere irrefuehrend.
        """
        self._rat_schalter = [t for t in (zeile or "").split() if t]
        self._rat_quelle = quelle
        paare, unbekannt = self._rat_zerlegen(self._rat_schalter)
        zuordnung = self._rat_zuordnung()
        namen = []
        for schalter, wert in paare:
            name = zuordnung[schalter][0]
            namen.append(name if wert is None else "%s %g" % (name, wert))
        if not namen and not unbekannt:
            self.rat_bar.hide()
            return
        kopf = (tr("ForgePix hat den Stapel vermessen und schlägt vor:")
                if quelle == "regelwerk"
                else tr("Das Sprachmodell schlägt zu deinem Wunsch vor (formuliert, nicht gemessen):"))
        text = kopf + " " + ", ".join(namen)
        if unbekannt:
            text += "  " + tr("(nicht per Knopf setzbar: %s)") % " ".join(unbekannt)
        self.rat_bar.setStyleSheet(
            "background:#2a2510;border:1px solid #4a4020;border-radius:8px;")
        self.rat_lbl.setStyleSheet("color:#e6d9a8;font-size:12px;border:none;")
        self.rat_btn.setVisible(True)
        self.rat_lbl.setText(text)
        self.rat_btn.setEnabled(bool(namen))
        self.rat_bar.show()

    def _rat_uebernehmen(self):
        """Die vorgeschlagenen Einstellungen setzen — und zurueckmelden, was gesetzt wurde.

        Es wird NICHT automatisch neu gestartet. Der Benutzer soll sehen, was sich geaendert
        hat, bevor der naechste Lauf beginnt; ein Astro-Lauf dauert Minuten bis Stunden.
        """
        zuordnung = self._rat_zuordnung()
        paare, _unbekannt = self._rat_zerlegen(getattr(self, "_rat_schalter", []))
        gesetzt, misslungen = [], []
        for schalter, wert in paare:
            name, _bw, tu = zuordnung[schalter]
            (gesetzt if tu(wert) else misslungen).append(name)
        if gesetzt:
            self._append("\n  " + tr("Übernommen: %s") % ", ".join(gesetzt) + "\n")
        if misslungen:
            self._append("  " + tr("Nicht übernommen: %s") % ", ".join(misslungen) + "\n")
        self.rat_bar.hide()

    def _set_status(self, text, color="#4caf50", bg="#1b2a1b"):
        self.status_lbl.setText(text)
        self.status_dot.setStyleSheet(f"color:{color};font-size:13px;")
        self.status_bar.setStyleSheet(f"QFrame{{background:{bg};border-bottom:2px solid {color};}}")

    # Maschinenlesbare Marker der Pipeline (PHASE:<key>) → Statuszeilen-Label.
    # Primärweg — unabhängig von Log-Formulierungen/Übersetzungen (das PREVIEW:-Prinzip).
    _PHASE_LABELS = {
        "raw": "RAW entwickeln …", "analyze": "Analysiere Fotos …", "grade": "Subs bewerten …",
        "cull": "Aussortieren …", "register": "Ausrichten …", "stack": "Stacke …",
        "merge": "Verschmelzen …", "background": "Hintergrund …", "mosaic": "Mosaik …",
        "longexp": "Langzeit …", "quality": "Qualität prüfen …", "export": "Exportieren …",
    }
    # Fallback: Schlüsselwörter aus dem (deutschen) Log → Statusphase.
    # Nur noch für alte Pipeline-Versionen ohne PHASE:-Marker.
    _STATUS_PHASES = [
        ("RAW-Entwicklung", "RAW entwickeln …"), ("analysieren", "Analysiere Fotos …"),
        ("Sub-Bewertung", "Subs bewerten …"), ("Verwackelt-Filter", "Aussortieren …"),
        ("Registrier", "Ausrichten …"), ("Stacking", "Stacke …"), ("Stacken", "Stacke …"),
        ("Verschmelzen", "Verschmelzen …"), ("median", "Stacke …"), ("sigma-Rejection", "Stacke …"),
        ("Hintergrund", "Hintergrund …"), ("Mosaik", "Mosaik …"), ("Langzeitbelichtung", "Langzeit …"),
        ("Stack-Konfidenz", "Qualität prüfen …"), ("Export", "Exportieren …"),
    ]

    def _on_output(self):
        data = getattr(self, "_pending_out", b"") + bytes(self.proc.readAllStandardOutput())
        # An Chunk-Grenzen zerteilte UTF-8-Mehrbyte-Zeichen (Umlaute!) nicht zu „�" zerhacken:
        # unvollständigen Sequenz-Rest puffern und mit dem nächsten Chunk dekodieren.
        try:
            raw = data.decode()
            self._pending_out = b""
        except UnicodeDecodeError as err:
            if len(data) - err.start < 4:   # unvollständige Sequenz am Chunk-Ende
                self._pending_out = data[err.start:]
                raw = data[:err.start].decode(errors="replace")
            else:                            # echt kaputte Bytes mitten im Strom
                self._pending_out = b""
                raw = data.decode(errors="replace")
        clean = ANSI.sub("", raw).replace("\r", "\n")
        self._append(clean)
        # Live-Vorschau: die Engine meldet Zwischenstände als „PREVIEW:<pfad>" → sofort anzeigen
        for line in clean.splitlines():
            s = line.strip()
            if s.startswith("PREVIEW:"):
                p = s[len("PREVIEW:"):].strip()
                if p and os.path.isfile(p):
                    pix = QPixmap(p)
                    if not pix.isNull():
                        # Quelle+Cache mitführen, sonst springt das nächste resizeEvent
                        # auf das alte Bild zurück
                        self._preview_src = p
                        self._preview_pix = pix
                        self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.KeepAspectRatio,
                                                          Qt.SmoothTransformation))
        # Fortschritt aus "i/N" ableiten (letzter Treffer im Chunk)
        m = None
        for m in FRAME_RE.finditer(clean):
            pass
        if m:
            i, n = int(m.group(1)), int(m.group(2))
            if 0 < i <= n:
                self.progress.setRange(0, 100); self.progress.setValue(int(i / n * 100))
        # Statusphase/Begründung/Ergebnis: primär über maschinenlesbare Marker
        # (PHASE:/RATIONALE:/RESULT: — robust gegen Log-Umformulierung/Übersetzung)
        saw_phase = saw_result = False
        for line in clean.splitlines():
            s = line.strip()
            if s.startswith("PHASE:"):
                label = self._PHASE_LABELS.get(s[len("PHASE:"):].strip())
                if label:
                    saw_phase = True
                    self._set_status(tr(label), color="#d4a72c", bg="#2a2510")
            elif s.startswith("RATIONALE:"):
                self._last_rationale = s[len("RATIONALE:"):].strip() or self._last_rationale
            elif s.startswith("WARNUNG:"):
                self._warnung_zeigen(s[len("WARNUNG:"):].strip())
            elif s.startswith("RAT:"):
                self._rat_zeigen(s[len("RAT:"):].strip(), quelle="regelwerk")
            elif s.startswith("WUNSCH:"):
                # Kommt NACH dem RAT: und ueberschreibt ihn absichtlich — wer einen Wunsch
                # geaeussert hat, will die Antwort darauf sehen, nicht den allgemeinen Rat.
                self._rat_zeigen(s[len("WUNSCH:"):].strip(), quelle="modell")
            elif s.startswith("RESULT:"):
                saw_result = True
        # Fallback für alte Pipeline-Versionen ohne Marker: deutsche Log-Schlüsselwörter
        if not saw_phase:
            for key, label in self._STATUS_PHASES:
                if key in clean:
                    self._set_status(tr(label), color="#d4a72c", bg="#2a2510")
        for line in clean.splitlines():
            s = line.strip()
            for key in ("Begründung:", "Vorschlag:", "Motiv:"):
                if key in s:
                    self._last_rationale = s.split(key, 1)[1].strip() or self._last_rationale
        if saw_result or "Fertig. Ergebnis in:" in clean:  # auch im Watch-/Batch-Modus laufend
            self._show_result()

    def _live_anzeige_starten(self):
        """Das Zwischenbild waehrend des Laufs anzeigen — beim Aufnehmen zusehen.

        Die Pipeline SCHRIEB `_live_preview.jpg` schon an vier Stellen (Registrieren, Stapeln,
        Live-Modus, Langzeit), aber niemand hat es je angezeigt: in der Bildspalte stand nur
        „— laeuft —", bis alles fertig war. Bei einer Nacht mit 200 Aufnahmen sind das Minuten
        vor einem leeren Rahmen.

        Nachgeladen wird nur, wenn sich die Aenderungszeit der Datei bewegt hat — sonst
        skaliert die Oberflaeche jede Sekunde ein Bild neu, ohne dass sich etwas geaendert hat.
        """
        from PySide6.QtCore import QTimer
        self._live_mtime = None
        if getattr(self, "_live_timer", None) is None:
            self._live_timer = QTimer(self)
            self._live_timer.timeout.connect(self._live_anzeige_aktualisieren)
        self._live_timer.start(1000)

    def _live_anzeige_beenden(self):
        if getattr(self, "_live_timer", None) is not None:
            self._live_timer.stop()

    def _live_anzeige_aktualisieren(self):
        pfad = os.path.join(self._work_dir(), "_live_preview.jpg")
        try:
            mtime = os.path.getmtime(pfad)
        except OSError:
            return
        if mtime == getattr(self, "_live_mtime", None):
            return
        bild = QPixmap(pfad)
        if bild.isNull():
            return                      # halb geschriebene Datei: beim naechsten Mal wieder
        self._live_mtime = mtime
        self.preview.setPixmap(bild.scaled(self.preview.size(), Qt.KeepAspectRatio,
                                           Qt.SmoothTransformation))

    def _on_finished(self, code, _status):
        self._live_anzeige_beenden()
        stop_file = getattr(self, "_live_stop_file", None)
        if stop_file and os.path.exists(stop_file):
            os.unlink(stop_file)
        self._live_stop_file = None
        self.run_btn.setEnabled(True); self.auto_btn.setEnabled(True); self.stop_btn.setEnabled(False)
        self.progress.setRange(0, 100); self.progress.setValue(100 if code == 0 else 0)
        self._append(f"\n[fertig, exit {code}]\n")
        if code == 0:
            self._show_result()
            self._set_status(tr("Fertig ✓"), color="#4caf50", bg="#1b2a1b")
            self._notify("ForgePix", "Stack fertig 🎉" if self.result_path else "Lauf fertig")
        else:
            self._set_status(tr("Abgebrochen / Fehler"), color="#e5534b", bg="#2a1414")

    def _notify(self, title, msg):
        notify(title, msg)

    # ---------- Ergebnis ----------
    def open_compare(self):
        if not (self.result_path and self.before_path):
            return
        after = self._preview_png(self.result_path)
        before = self._preview_png(self.before_path)
        if not (after and before):
            QMessageBox.information(self, tr("Vergleich"), tr("Vorschau nicht verfügbar."))
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Vorher / Nachher — Trennstrich ziehen"))
        lay = QVBoxLayout(dlg)
        labels = {"before_label": tr("Vorher"), "after_label": tr("Nachher")} if self._ai_display_for_current() else {}
        lay.addWidget(CompareSlider(before, after, **labels))
        dlg.resize(940, 660)
        dlg.show()  # nicht-modal
        self._cmp_dlg = dlg  # Referenz halten

    def _clear_filmstrip(self):
        while self.strip_lay.count():
            it = self.strip_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _build_filmstrip(self, result_path):
        self._clear_filmstrip()
        report = os.path.join(os.path.dirname(os.path.dirname(result_path)), "cull_report.json")
        if not os.path.isfile(report) or cv2 is None:
            self.strip_label.hide(); self.strip_scroll.hide(); return
        try:
            import json as _json
            frames = _json.load(open(report)).get("frames", [])
        except Exception:
            return
        if not frames:
            return
        shown = frames[:80]
        self._strip_paths = [fr.get("path") for fr in shown if fr.get("path")]
        self._strip_idx = 0
        for idx, fr in enumerate(shown):
            thumb = self._thumb_png(fr.get("path"))
            btn = QToolButton()
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            if thumb:
                btn.setIcon(QIcon(thumb)); btn.setIconSize(QSize(120, 90))
            kept = fr.get("keep")
            mark = "✓" if kept else "✗"
            btn.setText(f"{mark} {fr.get('peak_sharp', 0):.0f}")
            color = "#3ad17a" if kept else "#e0506a"
            btn.setStyleSheet(f"QToolButton{{border:2px solid {color};border-radius:6px;padding:3px;"
                              f"{'' if kept else 'color:#e0506a;'}}}")
            tip = fr.get("name", "")
            if fr.get("reasons"):
                tip += "\n" + "; ".join(fr["reasons"])
            btn.setToolTip(tip)
            path = fr.get("path")
            # Index mitsetzen, damit ←/→ danach von der geklickten Position weiterlaufen
            strip_i = self._strip_paths.index(path) if path in self._strip_paths else 0
            btn.clicked.connect(lambda _=False, p=path, i=strip_i:
                                (setattr(self, "_strip_idx", i), self._set_preview(p)))
            self.strip_lay.addWidget(btn)
        self.strip_label.setText(tr("Bilder ({k} verwendet, {r} aussortiert) — "
                                    "grün = verwendet, rot = raus, klicken zum Ansehen:")
                                 .format(k=sum(1 for f in shown if f.get("keep")),
                                         r=sum(1 for f in shown if not f.get("keep"))))
        self.strip_label.show(); self.strip_scroll.show()

    def _thumb_png(self, src):
        if not src or not os.path.isfile(src) or cv2 is None:
            return None
        out = _cache_path("sf_th_", src)
        if os.path.isfile(out):        # Cache-Pfad ist deterministisch (Pfad+mtime) → nicht neu rechnen
            return out
        img = imread(src, cv2.IMREAD_UNCHANGED)
        if img is None:
            return None
        img = to_uint8(img)
        h, w = img.shape[:2]
        f = 90 / h
        img = cv2.resize(img, (max(1, int(w * f)), 90), interpolation=cv2.INTER_AREA)
        imwrite(out, img)
        return out

    def open_result(self):
        if self.result_path:
            reveal_in_files(self.result_path)

    def open_folder(self):
        if self.result_path:
            open_path(os.path.dirname(self.result_path))

    def _best_export_file(self, bits=32):
        """Lineares TIFF fürs Weiterreichen finden. bits=32 → 32-bit-Float (GraXpert/PixInsight);
        bits=16 → 16-bit-TIFF (StarNet++ akzeptiert nur 16-bit). Sonst Ergebnis."""
        if self.result_path:
            if self._is_ai_result_current():
                return self.result_path
            if bits == 32 and self.result_path.lower().endswith((".fit", ".fits", ".fts")):
                return self.result_path
            if bits == 32 and self.result_path.lower().endswith((".tif", ".tiff")):
                try:
                    import tifffile
                    with tifffile.TiffFile(self.result_path) as image:
                        if image.pages[0].dtype.kind == "f":
                            return self.result_path
                except (OSError, ValueError):
                    pass
            d = os.path.dirname(self.result_path)
            tifs = [f for f in os.listdir(d) if f.lower().endswith((".tif", ".tiff"))]
            if bits == 32:
                if os.path.basename(self.result_path).lower() == "result_32bit.tif":
                    return self.result_path
                for f in sorted(tifs, key=lambda name: (name.lower() != "result_32bit.tif", name.lower())):
                    if "32bit" in f.lower() and "stars_residual" not in f.lower():
                        return os.path.join(d, f)
            else:  # 16-bit: ein lineares TIFF OHNE 32bit-Marker bevorzugen
                lin = [f for f in tifs if "32bit" not in f.lower()]
                if lin:
                    pref = [f for f in lin if "linear" in f.lower()] or lin
                    return os.path.join(d, pref[0])
            if self.result_path.lower().endswith((".tif", ".tiff")):
                return self.result_path
        return self.result_path

    def send_to_tool(self):
        f = self._best_export_file()
        if not f:
            return
        reveal_in_files(f)
        self._append(f"\n📤 Im Dateimanager: {os.path.basename(f)}\n   → in GraXpert / StarNet++ / "
                     "PixInsight öffnen, dann „📥 Bearbeitetes reimportieren“.\n")

    def _tool_missing_hint(self, which, linear_file):
        """Freundlicher Hinweis, wenn ein externes Tool nicht installiert ist: was es ist, wo es
        das gratis gibt, und dass das fertige Linearbild schon im Ordner liegt. Bietet an, die
        Datei im Dateimanager zu zeigen. Kein hartes Scheitern."""
        try:
            import tools_engine
            name, url, desc = tools_engine.TOOL_INFO.get(which, (which, "", ""))
        except Exception:
            name, url, desc = which, "", ""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle(tr("{tool} nicht gefunden").format(tool=name))
        box.setText(tr("{tool} ist nicht installiert.").format(tool=name))
        box.setInformativeText(
            tr("{tool} ist {desc}.\nGratis: {url}\n\nLade es, trage den Pfad unter Setup → "
               "Externe Tools ein (oder ForgePix findet es danach selbst). Dein fertiges "
               "32-bit-Linearbild liegt schon bereit — du kannst es auch von Hand öffnen.")
            .format(tool=name, desc=desc, url=url or "—"))
        # Ein Klick zur Download-Seite: den Link nur zu NENNEN heisst, dass ihn jemand
        # abtippen muss. ForgePix liefert diese Werkzeuge bewusst nicht mit (GraXperts
        # KI-Modelle stehen unter CC BY-NC-SA, StarNets Gewichte ebenso — ein MIT-Projekt
        # darf sie weder buendeln noch einbinden), aber es kann den Weg dorthin abkuerzen.
        laden = box.addButton(tr("🌐  Download-Seite öffnen"), QMessageBox.ActionRole) if url else None
        show = box.addButton(tr("📂  Bild im Dateimanager zeigen"), QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if laden is not None and box.clickedButton() is laden:
            try:
                import webbrowser
                webbrowser.open(url)
                self._append(chr(10) + f"🌐 Download-Seite für {name} geöffnet: {url}" + chr(10)
                             + "   Nach der Installation findet ForgePix das Werkzeug meist "
                               "selbst; sonst den Pfad unter Setup → Externe Tools eintragen."
                             + chr(10))
            except Exception:
                pass
            return
        if box.clickedButton() is show and linear_file and os.path.isfile(linear_file):
            reveal_in_files(linear_file)
            self._append(f"\n📤 {name} fehlt — Linearbild im Dateimanager: {os.path.basename(linear_file)}\n"
                         "   → Pfad im Setup eintragen, dann erneut Veredeln.\n")

    def _rerender_palette(self):
        """Dual-Band-Palette umschalten = das fertige 32-bit-Linearbild SOFORT neu einfärben
        (Millisekunden), statt den ganzen Stack neu zu rechnen. Greift nur, wenn schon ein
        Astro-Ergebnis existiert; sonst färbt der nächste normale Lauf."""
        if getattr(self, "astro_filter", None) is None or not self._filter_ist_dualband():
            return
        if not getattr(self, "result_path", None):
            return
        lin = self._best_export_file(bits=32)
        if not lin or not os.path.isfile(lin):
            return
        try:
            import tifffile, numpy as np
            import astro
            import focus_cull_stack as F
            rgb = tifffile.imread(lin).astype(np.float32)
            if rgb.max() > 1.5:
                rgb /= rgb.max()
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            view = F._dualband_view(bgr, self.astro_palette.currentData(), astro)
            if not self.astro_auto.isChecked():
                view = astro.autostretch(view, strength=self.astro_bright.value(),
                                         saturation=self.astro_sat.value())
            else:
                view = astro.autostretch(view)
            out = os.path.splitext(lin)[0].replace("_linear_32bit", "") + "_palette.jpg"
            imwrite(out, np.clip(view * 255, 0, 255).astype(np.uint8),
                        [int(cv2.IMWRITE_JPEG_QUALITY), 92])
            self.result_path = out
            self._set_preview(out)
            self._append(tr("🎨 Palette {p} — sofort neu eingefärbt (kein Neu-Stacken).\n")
                         .format(p=self.astro_palette.currentText().split(" ")[0]))
        except Exception as e:
            self._append(f"(Palette-Vorschau: {e})\n")

    def _clear_extra_sessions(self, *_a):
        """Zusatz-Sessions zurücksetzen (bei Eingabe-Ordner-Wechsel)."""
        if getattr(self, "_extra_sessions", None):
            self._extra_sessions = []
            self.astro_sessions_lbl.setText("")
            self.astro_sessions_lbl.setToolTip("")

    def _add_session_folder(self):
        """Weiteren Aufnahme-Ordner (Nacht/Session) zum selben Stack hinzufügen."""
        start = self.in_edit.text().strip() or os.path.expanduser("~")
        d = QFileDialog.getExistingDirectory(self, tr("Weitere Session/Nacht wählen"), start)
        if not d:
            return
        if d not in self._extra_sessions:
            self._extra_sessions.append(d)
        n = len(self._extra_sessions)
        self.astro_sessions_lbl.setText(tr("+{n} Session(s)").format(n=n))
        self.astro_sessions_lbl.setToolTip("\n".join(self._extra_sessions))
        self._append(tr("➕ Session hinzugefügt: {d} (insgesamt {n} zusätzlich)\n")
                     .format(d=os.path.basename(d.rstrip("/")), n=n))

    def _adopt_result(self, out, before):
        """Extern bearbeitetes Ergebnis übernehmen: Vorschau + Buttons scharfschalten
        (eine Stelle statt drei kopierter Blöcke)."""
        self.result_path = out; self.before_path = before
        self._set_preview(out)
        self.cmp_btn.setEnabled(True); self.adjust_btn.setEnabled(True)
        self.open_btn.setEnabled(True); self.openfolder_btn.setEnabled(True)
        self._record_project_result(getattr(self, "_project_step_label", None) or tr("Bildbearbeitung"))

    def _run_tool_async(self, title, fn, on_ok):
        """Lang laufendes Extern-Tool im Hintergrund-Thread ausführen (GUI friert nicht ein).
        `fn(log)` läuft im Worker; `on_ok(out)` wird bei Erfolg im GUI-Thread aufgerufen."""
        active = getattr(self, "_tool_worker", None)
        if active is not None and active.isRunning():
            self._append(tr("Die Bildverarbeitung läuft noch. Bitte den Abschluss abwarten.") + "\n")
            return
        busy = QDialog(self); busy.setWindowTitle(title)
        bl = QVBoxLayout(busy)
        lbl = QLabel(tr("Läuft … Details erscheinen im Log."))
        lbl.setWordWrap(True); bl.addWidget(lbl)
        bar = QProgressBar(); bar.setRange(0, 0); bl.addWidget(bar)

        def ok(out):
            busy.accept()
            self._project_step_label = title
            try:
                on_ok(out)
            finally:
                self._project_step_label = None

        def fail(msg):
            busy.accept()
            QMessageBox.warning(self, title, msg)
            self._append(f"\n⚠️ {title} fehlgeschlagen: {msg}\n")

        wk = _ToolWorker(fn)
        wk.log.connect(self._append)          # queued → threadsicher ins Log
        wk.done.connect(ok)
        wk.failed.connect(fail)
        self._tool_worker = wk                # Referenz halten (GC)
        wk.start()
        busy.exec()

    def _kamera_gewaehlt(self):
        """Kameraauswahl in dieselben Einstellungen schreiben, die der Ausruestungs-Dialog nutzt.

        Sonst haette man zwei Wahrheiten: eine im Astro-Reiter, eine im Dialog. Die Pixelgroesse
        kommt aus der Kameraliste und wird gleich mitgeschrieben, damit der Abbildungsmassstab
        stimmt, ohne dass jemand den Dialog oeffnen muss.
        """
        try:
            schluessel = self.astro_kamera.currentData()
            st = app_settings()
            st.setValue("equipment/camera", schluessel)
            import equipment as _eq
            for _k, _name, _pitch in _eq.alle_kameras():
                if _k == schluessel and _pitch:
                    st.setValue("equipment/pixel", float(_pitch))
                    break
        except Exception:
            pass

    def open_equipment(self):
        from ui.equipment_dialog import EquipmentDialog
        dialog = EquipmentDialog(self, initial_filter=self.astro_filter.currentData())
        if dialog.exec() == QDialog.Accepted:
            index = self.astro_filter.findData(dialog.filter.currentData())
            if index >= 0:
                self.astro_filter.setCurrentIndex(index)
            # Kamera aus dem Dialog in den Astro-Reiter spiegeln — eine Wahrheit, zwei Orte.
            wahl = dialog.camera.currentData()
            if isinstance(wahl, (list, tuple)) and wahl:
                k = self.astro_kamera.findData(wahl[0])
                if k >= 0:
                    self.astro_kamera.setCurrentIndex(k)
            self._save_settings()

    def open_channels(self):
        import channels
        from ui.channels_dialog import ChannelsDialog
        source = self._best_export_file(bits=32)
        if source and os.path.splitext(source)[1].lower() not in (".fit", ".fits", ".fts", ".tif", ".tiff"):
            source = None
        dialog = ChannelsDialog(self, source=source, filter_key=self.astro_filter.currentData())
        if dialog.exec() != QDialog.Accepted:
            return
        request = dialog.request()
        splitting = "path" in request
        runner = channels.split_file if splitting else channels.combine_files

        def ok(out):
            if splitting:
                self._append(tr("Lineare Kanäle gespeichert: {path}").format(path=out) + "\n")
                reveal_in_files(out)
            else:
                self._adopt_result(out, next(iter(request["paths"].values())))

        self._run_tool_async(tr("Kanäle trennen und kombinieren"),
                             lambda log: runner(**request, log=log), ok)

    def open_native_catalogue(self):
        if not self._project_ready():
            return
        from ui.catalogue_dialog import CatalogueDialog
        dialog = CatalogueDialog(self, catalogue_path=app_settings().value("native_catalogue", ""))
        self._catalogue_dialog = dialog
        try:
            if dialog.exec() == QDialog.Accepted and dialog.selected_path:
                app_settings().setValue("native_catalogue", dialog.selected_path)
        finally:
            self._catalogue_dialog = None
            dialog.deleteLater()

    def open_native_astrometry(self):
        if not self._project_ready():
            return
        from ui.astrometry_dialog import AstrometryDialog
        dialog = AstrometryDialog(self, source=self._best_export_file(bits=32),
                                  catalogue=app_settings().value("native_catalogue", ""))
        self._astrometry_dialog = dialog
        try:
            if dialog.exec() == QDialog.Accepted and dialog.result_path:
                app_settings().setValue("native_catalogue", dialog.result_report["catalogue"]["path"])
                self._project_step_label = tr("Himmelsposition bestimmt")
                try:
                    self._adopt_result(dialog.result_path, dialog.result_report["source"]["path"])
                finally:
                    self._project_step_label = None
                self.export_btn.setEnabled(True)
                self.tools_btn.setEnabled(True)
                for button in self.export_chips:
                    button.setEnabled(True)
        finally:
            self._astrometry_dialog = None
            dialog.deleteLater()

    def open_recipes(self):
        if not self._project_ready():
            return
        from ui.recipe_dialog import RecipeDialog
        dialog = RecipeDialog(self, source=self._best_export_file(bits=32),
                              project=self._project, workspace=self._project_workspace())
        self._recipe_dialog = dialog
        try:
            if dialog.exec() == QDialog.Accepted and dialog.result_path:
                if dialog.project_step and self._project:
                    self._open_project_step(dialog.project_step)
                else:
                    self._ai_display = dialog.previews
                    self._ai_result_path = dialog.result_path
                    self._adopt_result(dialog.result_path, dialog.source_path)
                self.export_btn.setEnabled(True)
                self.tools_btn.setEnabled(True)
                for button in self.export_chips:
                    button.setEnabled(True)
        finally:
            self._recipe_dialog = None
            dialog.deleteLater()

    def open_ai_restore(self):
        from ui.ai_restore_dialog import AIRestoreDialog
        source = self._best_export_file(bits=32)
        if source and os.path.splitext(source)[1].lower() not in (".fit", ".fits", ".fts", ".tif", ".tiff"):
            source = None
        dialog = AIRestoreDialog(self, source=source)
        self._ai_restore_dialog = dialog
        try:
            if dialog.exec() == QDialog.Accepted and dialog.result_path:
                self._ai_display = dialog.previews
                self._ai_result_path = dialog.result_path
                self._adopt_result(dialog.result_path, dialog.source_path)
                self.export_btn.setEnabled(True)
                self.tools_btn.setEnabled(True)
                for button in self.export_chips:
                    button.setEnabled(True)
                if dialog.show_comparison:
                    self.open_compare()
        finally:
            self._ai_restore_dialog = None
            dialog.deleteLater()

    def open_arbeitsplatz(self):
        """PixInsight-artiger Arbeitsplatz, nicht modal; öffnet das aktuelle Ergebnis, wenn es
        ein lineares FITS/TIFF gibt."""
        from ui.arbeitsplatz import Arbeitsplatz
        quelle = self._best_export_file(bits=32)
        if quelle and os.path.splitext(quelle)[1].lower() not in (".fit", ".fits", ".fts", ".tif", ".tiff"):
            quelle = None
        fenster = Arbeitsplatz(self, pfad=quelle, uebernehmen=lambda out, vorher: self._adopt_result(out, vorher or out))
        self._arbeitsplaetze = [f for f in getattr(self, "_arbeitsplaetze", []) if f.isVisible()] + [fenster]
        fenster.show(); fenster.raise_()

    def open_zusatzprogramme(self):
        from ui.zusatzprogramme_dialog import ZusatzprogrammeDialog
        dialog = ZusatzprogrammeDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_aufnahme(self):
        """Aufnahme-Fenster, nicht modal: es läuft neben dem Live-Stapeln weiter."""
        from ui.aufnahme_dialog import AufnahmeDialog
        dialog = getattr(self, "_aufnahme_dialog", None)
        if dialog is None:
            def uebernehmen(ordner):
                self.in_edit.setText(ordner)
                self._append(tr("Aufnahmeordner als Eingabe übernommen: {path}").format(path=ordner) + "\n")
            dialog = AufnahmeDialog(self, ordner_uebernehmen=uebernehmen)
            self._aufnahme_dialog = dialog
        dialog.show(); dialog.raise_(); dialog.activateWindow()

    def open_pixelmath(self):
        """Evaluate native image expressions on explicitly selected linear files."""
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("PixelMath: Bildformeln"))
        dialog.resize(640, 320)
        layout = QVBoxLayout(dialog)
        description = QLabel(tr(
            "Bilder als A, B oder C verwenden. Beispiel: 0.8*A + 0.2*B. "
            "Farbkanäle: blau(A), gruen(A), rot(A), zusammensetzen mit rgb(b, g, r), "
            "Helligkeit mit grau(A). Beispiele: gruen(A)*0.9 dämpft einen Grünstich, "
            "rgb(OIII, OIII, Ha) ist HOO von Hand. "
            "Alle Bilder müssen gleich groß und bereits ausgerichtet sein."))
        description.setWordWrap(True)
        layout.addWidget(description)
        # Rezepte (entspricht --pixelmath-liste) und eigene Bildnamen (--pixelmath-namen): die
        # Rezepte nennen ihre Bilder Ha, OIII … — mit festen Namen A, B, C liefen sie nicht.
        import pixelmath as _pm
        rezept = QComboBox()
        rezept.addItem(tr("— eigene Formel —"), "")
        for _name in sorted(_pm.REZEPTE):
            rezept.addItem("%s — %s" % (_name, _pm.REZEPTE[_name][1]), _name)
        layout.addLayout(_row(tr("Rezept"), rezept))
        namen = QLineEdit("A,B,C")
        namen.setToolTip(tr("Wie die drei Bilder in der Formel heißen, durch Komma getrennt."))
        layout.addLayout(_row(tr("Bildnamen"), namen))
        fields = {}
        for name in ("A", "B", "C"):
            edit = QLineEdit()
            button = QPushButton(tr("Wählen…"))
            def pick(checked=False, field=edit):
                path, _ = QFileDialog.getOpenFileName(dialog, "FITS / TIFF", "", "FITS / TIFF (*.fit *.fits *.fts *.tif *.tiff)")
                if path:
                    field.setText(path)
            button.clicked.connect(pick)
            row = _row(name, edit)
            row.addWidget(button)
            layout.addLayout(row)
            fields[name] = edit
        formula = QLineEdit("A")
        layout.addLayout(_row(tr("Formel"), formula))

        def rezept_gewaehlt(_i):
            name = rezept.currentData()
            if name:
                formula.setText(_pm.REZEPTE[name][0])
        rezept.currentIndexChanged.connect(rezept_gewaehlt)
        run = QPushButton(tr("Berechnen und speichern"))
        run.setObjectName("primary")
        layout.addWidget(run)
        def execute():
            eigene = [n.strip() for n in namen.text().split(",")]
            if len(eigene) != 3 or not all(eigene) or len(set(eigene)) != 3:
                QMessageBox.warning(dialog, "PixelMath",
                                    tr("Bitte genau drei verschiedene Bildnamen, durch Komma getrennt."))
                return
            umbenannt = dict(zip(("A", "B", "C"), eigene))
            paths = {umbenannt[key]: field.text().strip() for key, field in fields.items()
                     if field.text().strip()}
            if not paths:
                return
            destination, _ = QFileDialog.getSaveFileName(dialog, tr("Berechnen und speichern"), "pixelmath.tif", "TIFF (*.tif)")
            if not destination:
                return
            if any(os.path.normcase(os.path.abspath(destination)) == os.path.normcase(os.path.abspath(p)) for p in paths.values()):
                QMessageBox.warning(dialog, "PixelMath", tr("Bitte eine neue Ausgabedatei wählen."))
                return
            expression = formula.text()
            def calculate(log):
                import astro
                import pixelmath
                import tifffile
                arrays = {name: astro._read_float(path) for name, path in paths.items()}
                output = pixelmath.evaluate(expression, arrays)
                tifffile.imwrite(destination, output[..., ::-1], photometric="rgb")
                return destination
            dialog.accept()
            self._run_tool_async("PixelMath", calculate,
                                 lambda out: self._adopt_result(out, next(iter(paths.values()))))
        run.clicked.connect(execute)
        dialog.exec()

    def enhance_result(self):
        """Ein Klick, ausschließlich eigene Verfahren auf dem linearen Ergebnis."""
        import own_astro
        f = self._best_export_file(bits=32)
        if not f or not os.path.isfile(f):
            QMessageBox.information(self, tr("Veredeln"), tr("Erst ein Astro-Ergebnis erzeugen."))
            return
        self._append(tr("Eigene Bildverarbeitung: Hintergrund ausgleichen und Rauschen reduzieren.") + "\n")
        filter_key = self.astro_filter.currentData()
        self._run_tool_async(tr("Veredeln"), lambda log: own_astro.run(f, log=log, filter_key=filter_key),
                             lambda out: self._adopt_result(out, f))

    def _run_starless_workflow(self, linear=None):
        """Native classical separation with reconstructable float layers."""
        import star_layers
        f = linear or self._best_export_file(bits=32)
        if not f or not os.path.isfile(f):
            QMessageBox.information(self, tr("Starless-Workflow"), tr("Erst ein Astro-Ergebnis erzeugen."))
            return
        self._append(tr("Eigene Sternentfernung: kleine Sterne; große Halos bleiben teilweise erhalten.") + "\n")

        def ok(out):
            self._adopt_result(out, f)
            self._starless_dir = os.path.dirname(os.path.dirname(out))
            for spin in (self.starless_neb, self.starless_stars):
                spin.blockSignals(True)
                spin.setValue(1.0)
                spin.setEnabled(True)
                spin.blockSignals(False)
            self._append(tr("Stern- und Nebelebene als 32-Bit-TIFF gespeichert. Stärke links einstellen.") + "\n")

        self._run_tool_async(tr("Starless-Workflow"), lambda log: star_layers.run(f, log=log), ok)

    def _recombine_starless(self):
        """Mix the saved native float layers in a background worker."""
        if not getattr(self, "_starless_dir", None):
            return
        import star_layers
        work = self._starless_dir
        nebula, stars = self.starless_neb.value(), self.starless_stars.value()

        def ok(out):
            self._adopt_result(out, os.path.join(work, "nebula_32bit.tif"))

        self._run_tool_async(tr("Starless-Workflow"),
                             lambda log: star_layers.recombine(work, nebula, stars), ok)

    def _run_external_tool(self, which):
        """GraXpert/StarNet++ headless auf das lineare Ergebnis anwenden und automatisch
        reimportieren. Ohne gefundenes Tool: im Dateimanager zeigen (manueller Weg).
        Pfad kommt aus dem Setup-Menü (oder Auto-Erkennung)."""
        try:
            import tools_engine
        except Exception as e:
            QMessageBox.warning(self, which, f"{e}"); return
        # StarNet braucht 16-bit-TIFF, GraXpert nimmt 32-bit-Float
        f = self._best_export_file(bits=16 if which == "starnet" else 32)
        if not f or not os.path.isfile(f):
            QMessageBox.information(self, which, tr("Erst ein Astro-Ergebnis erzeugen."))
            return
        name = "GraXpert" if which == "graxpert" else "StarNet++"
        cfg_path = (self.graxpert_path.text().strip() if which == "graxpert"
                    else self.starnet_path.text().strip()) or None
        finder = tools_engine.find_graxpert if which == "graxpert" else tools_engine.find_starnet
        exe = finder(cfg_path)
        if not exe:
            self._tool_missing_hint(which, f)
            return
        runner = tools_engine.run_graxpert if which == "graxpert" else tools_engine.run_starnet
        self._append(f"\n⏳ {name} läuft … (kann dauern)\n")

        def ok(out):
            self._adopt_result(out, f)    # „Vorher" = Eingang, „Nachher" = bearbeitet
            self._append(f"\n✅ {name} fertig & reimportiert: {os.path.basename(out)}\n")

        self._run_tool_async(name, lambda log: runner(f, path=cfg_path, log=log), ok)

    def reimport_result(self):
        start = os.path.dirname(self.result_path) if self.result_path else os.path.expanduser("~")
        f, _ = QFileDialog.getOpenFileName(self, tr("Bearbeitetes Bild wählen"), start,
                                           "Bilder (*.tif *.tiff *.png *.jpg *.jpeg *.fit *.fits)")
        if not f:
            return
        try:
            is_ai = self._restore_ai_result_context(f)
        except ValueError as exc:
            QMessageBox.warning(self, tr("Exportieren"), str(exc))
            return
        self.result_path = f
        if not is_ai:
            self._ai_result_path = None
            self._ai_display = None
            self._ai_report = None
            self.before_path = None
        self._set_preview(f)
        self.adjust_btn.setEnabled(True); self.open_btn.setEnabled(True)
        self.openfolder_btn.setEnabled(True)
        self.cmp_btn.setEnabled(bool(self.before_path))
        self.export_btn.setEnabled(True); self.tools_btn.setEnabled(True)
        for button in self.export_chips:
            button.setEnabled(True)
        if is_ai:
            self._append(tr("Lokales Modell: {name} · Experimenteller Einsatz").format(
                name=self._ai_report["model_id"]) + "\n")
            if not self._ai_display_for_current():
                self._append(tr("Die Vergleichsvorschau fehlt. Lineare Daten können weiterhin kopiert werden.") + "\n")
        self._append(f"\n📥 Reimportiert: {os.path.basename(f)} — bereit zum Bearbeiten/Exportieren.\n")
        self._record_project_result(tr("Ergebnis eingelesen"))

    # ---------- Fokus-Werkzeuge ----------
    def analyze_series(self):
        """Fokusreihe analysieren (Hintergrund-Thread): Verwackler, redundante Frames,
        Abdeckung, optimale Bildanzahl. Read-only, blockiert die GUI nicht."""
        if getattr(self, "_analyze_worker", None) and self._analyze_worker.isRunning():
            # läuft noch (z.B. nach „Abbrechen": der Thread rechnet sauber zu Ende) → Feedback
            self._set_status(tr("Analyse läuft noch — bitte kurz warten."), color="#d4a72c", bg="#2a2510")
            return
        folder = self.in_edit.text().strip()
        if not folder or not os.path.isdir(folder):
            QMessageBox.information(self, tr("Reihe analysieren"),
                                    tr("Bitte zuerst einen Eingabe-Ordner wählen.")); return
        try:
            import focus_cull_stack as F
        except Exception as e:
            QMessageBox.warning(self, tr("Reihe analysieren"), f"{e}"); return
        paths = F.list_images(folder)
        if len(paths) < 3:
            QMessageBox.information(self, tr("Reihe analysieren"),
                                    tr("Mindestens 3 Aufnahmen nötig.")); return
        # Fortschritts-/Abbruch-Dialog (unbestimmt), Analyse im Worker-Thread
        busy = QDialog(self); busy.setWindowTitle(tr("Reihe analysieren"))
        bl = QVBoxLayout(busy)
        bl.addWidget(QLabel(tr("Analysiere %d Aufnahmen …") % len(paths)))
        bar = QProgressBar(); bar.setRange(0, 0); bl.addWidget(bar)
        cancel = QPushButton(tr("Abbrechen")); bl.addWidget(cancel)
        self._analyze_worker = _AnalyzeWorker(paths)

        self._analyze_cancelled = False

        def on_done(rep):
            busy.accept()
            if not self._analyze_cancelled:
                self._render_analysis(rep, paths)

        def on_fail(msg):
            busy.accept()
            if not self._analyze_cancelled:
                QMessageBox.warning(self, tr("Reihe analysieren"), msg)

        def do_cancel():
            # KEIN terminate() (cv2/numpy mitten im Lauf = Crash-Risiko): nur entkoppeln,
            # der Thread läuft im Hintergrund sauber zu Ende, das Ergebnis wird verworfen.
            self._analyze_cancelled = True
            busy.reject()

        self._analyze_worker.done.connect(on_done)
        self._analyze_worker.failed.connect(on_fail)
        cancel.clicked.connect(do_cancel)
        self._analyze_worker.start()
        busy.exec()

    def _render_analysis(self, rep, paths):
        """Analyse-Report als Dialog aufbauen (läuft im GUI-Thread, schnell)."""
        self._analyze_paths = paths
        self._analyze_M = rep["M"]
        sweep = rep["sweep"]; opt = rep["optimizer"]
        cnt = {"good": 0, "redundant": 0, "blurry": 0, "outlier": 0}
        for _i, st, _r in rep["status"]:
            cnt[st] += 1
        lines = [f"<b>{rep['n']} Aufnahmen erkannt.</b>", ""]
        lines.append("✅ <b>Fokusbereich vollständig</b>" if rep["complete"]
                     else f"⚠️ <b>Fokusbereich evtl. mit Lücken</b> ({rep['coverage']:.0f} % abgedeckt)")
        s0, s1 = sweep["sweep"]
        lines.append(f"🎯 Bild {s0 + 1}–{s1 + 1} tragen den Fokus · "
                     f"✓ {cnt['good']} nutzbar · ♻️ {cnt['redundant']} redundant · "
                     f"⚠️ {cnt['blurry']} verwackelt · ⤳ {cnt['outlier']} außerhalb der Reihe")
        # Auffällige Frames einzeln auflisten
        flagged = [(i, st, r) for i, st, r in rep["status"] if st in ("blurry", "outlier")]
        if flagged:
            lines.append("")
            for i, st, r in flagged[:20]:
                icon = "⚠️" if st == "blurry" else "⤳"
                lines.append(f"{icon} <b>Bild {i + 1}</b> ({os.path.basename(paths[i])}): {r}")
        lines.append("")
        lines.append("<b>📉 Optimale Bildanzahl</b> (Fokus-Abdeckung bei weniger Bildern):")
        lines.append("<table cellpadding=4>")
        for lvl in opt["levels"]:
            bar = "█" * int(lvl["coverage"] / 5)
            lines.append(f"<tr><td><b>{lvl['frames']}</b> Bilder</td>"
                         f"<td>{lvl['coverage']:.0f}%</td><td>{bar}</td></tr>")
        lines.append("</table>")
        lines.append("<i>100 % = volle Schärfen-Abdeckung wie mit allen Bildern.</i>")
        dlg = QDialog(self); dlg.setWindowTitle(tr("Reihen-Analyse")); dlg.resize(580, 500)
        lay = QVBoxLayout(dlg)
        txt = QLabel("<br>".join(lines)); txt.setWordWrap(True); txt.setTextFormat(Qt.RichText)
        txt.setAlignment(Qt.AlignTop)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(txt)
        lay.addWidget(sc)
        btns = QHBoxLayout()
        fmap = QPushButton(tr("🗺️ Fokus-Map zeigen"))
        fmap.setToolTip(tr("Färbt jeden Bereich danach, aus welchem Foto die schärfsten Details stammen."))
        fmap.clicked.connect(self.show_focus_map)
        close = QPushButton(tr("Schließen")); close.clicked.connect(dlg.accept)
        btns.addWidget(fmap); btns.addWidget(close)
        lay.addLayout(btns)
        dlg.show(); self._analyze_dlg = dlg

    def show_focus_map(self):
        """Fokus-Herkunfts-Karte als Bild anzeigen (welcher Frame liefert wo die Schärfe)."""
        paths = getattr(self, "_analyze_paths", None)
        if not paths:
            return
        try:
            import focus_analysis as fa
            fmap = fa.focus_map(paths, M=getattr(self, "_analyze_M", None))
            p = os.path.join(tempfile.gettempdir(), "sf_focusmap.png")   # /tmp gibt's unter Windows nicht
            imwrite(p, fmap)
        except Exception as e:
            QMessageBox.warning(self, tr("Fokus-Map"), f"{e}"); return
        dlg = QDialog(self); dlg.setWindowTitle(tr("Fokus-Map — Herkunft der Schärfe")); dlg.resize(720, 600)
        lay = QVBoxLayout(dlg)
        info = QLabel(tr("Farbe = aus welchem Foto (Reihenfolge) die schärfsten Details kommen. "
                         "Blau = frühe, Rot = späte Aufnahmen. Gleichmäßiger Verlauf = saubere Reihe."))
        info.setWordWrap(True); info.setStyleSheet("color:#9aa09a;font-size:11px;")
        lay.addWidget(info)
        pic = QLabel(); pic.setAlignment(Qt.AlignCenter)
        pic.setPixmap(QPixmap(p).scaled(680, 500, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lay.addWidget(pic, 1)
        close = QPushButton(tr("Schließen")); close.clicked.connect(dlg.accept); lay.addWidget(close)
        dlg.show(); self._fmap_dlg = dlg

    def open_dof(self):
        """DOF-Rechner / Shooting-Assistent: Optik-Parameter → Schärfentiefe, Schrittweite,
        benötigte Bildanzahl."""
        import focus_analysis as fa
        dlg = QDialog(self); dlg.setWindowTitle(tr("DOF-Rechner / Shooting-Assistent")); dlg.resize(440, 360)
        lay = QVBoxLayout(dlg)
        form = QGridLayout()
        sensor = QComboBox()
        for k, lbl in [("fullframe", "Vollformat"), ("apsc", "APS-C"), ("mft", "MFT"),
                       ("medium", "Mittelformat")]:
            sensor.addItem(lbl, k)
        focal = QDoubleSpinBox(); focal.setRange(8, 1200); focal.setValue(105); focal.setSuffix(" mm")
        aperture = QDoubleSpinBox(); aperture.setRange(1.0, 64); aperture.setValue(8.0); aperture.setPrefix("f/")
        mag = QDoubleSpinBox(); mag.setRange(0.0, 10.0); mag.setSingleStep(0.1); mag.setValue(1.0)
        mag.setToolTip(tr("Abbildungsmaßstab: 1.0 = 1:1 (Makro). 0 = stattdessen Distanz nutzen."))
        dist = QDoubleSpinBox(); dist.setRange(0.0, 1000); dist.setValue(0.0); dist.setSuffix(" m")
        depth = QDoubleSpinBox(); depth.setRange(0.1, 1000); depth.setValue(8.0); depth.setSuffix(" mm")
        overlap = QSpinBox(); overlap.setRange(0, 80); overlap.setValue(30); overlap.setSuffix(" %")
        rows = [("Sensor", sensor), ("Brennweite", focal), ("Blende", aperture),
                ("Abbildung (1:1=1.0)", mag), ("oder Distanz", dist),
                ("Motivtiefe", depth), ("Überlappung", overlap)]
        for r, (lab, wdg) in enumerate(rows):
            form.addWidget(QLabel(lab), r, 0); form.addWidget(wdg, r, 1)
        lay.addLayout(form)
        out = QLabel(); out.setWordWrap(True); out.setTextFormat(Qt.RichText)
        out.setStyleSheet("background:#202227;border-radius:8px;padding:10px;")
        lay.addWidget(out)

        def compute():
            d = fa.dof_calc(aperture.value(), focal_mm=focal.value(),
                            magnification=mag.value() if mag.value() > 0 else None,
                            distance_m=dist.value() if mag.value() <= 0 and dist.value() > 0 else None,
                            sensor=sensor.currentData(), overlap=overlap.value() / 100.0)
            if not d:
                out.setText(tr("Bitte Abbildung <b>oder</b> Distanz angeben.")); return
            if d["dof_mm"] == float("inf"):
                out.setText(tr("Bei dieser Distanz/Blende reicht ein Bild (sehr große Schärfentiefe).")); return
            n = fa.frames_for_depth(depth.value(), d["step_mm"])
            out.setText(f"<b>Schärfentiefe je Bild:</b> {d['dof_mm']:.2f} mm<br>"
                        f"<b>Empfohlene Schrittweite:</b> {d['step_mm']:.2f} mm "
                        f"({overlap.value()} % Überlappung)<br>"
                        f"<b>Abbildung:</b> ~{d['magnification']:.2f}×<br><br>"
                        f"➡️ Für {depth.value():.1f} mm Motivtiefe: <b>{n} Aufnahmen</b>.")
        for w in (sensor, focal, aperture, mag, dist, depth, overlap):
            (w.valueChanged if hasattr(w, "valueChanged") else w.currentIndexChanged).connect(lambda *a: compute())

        def from_exif():
            start = self.in_edit.text().strip() or os.path.expanduser("~")
            f, _ = QFileDialog.getOpenFileName(dlg, tr("Foto wählen (EXIF lesen)"), start,
                                               "Bilder (*.arw *.nef *.cr2 *.cr3 *.dng *.jpg *.jpeg *.tif *.tiff)")
            if not f:
                return
            e = fa.read_exif_optics(f)
            if not e:
                QMessageBox.information(dlg, tr("Aus Foto lesen"),
                                       tr("Keine EXIF-Optikdaten gefunden (exiftool nötig).")); return
            if e.get("focal_mm"):
                focal.setValue(e["focal_mm"])
            if e.get("f_number"):
                aperture.setValue(e["f_number"])
            si = sensor.findData(e.get("sensor", "fullframe"))
            if si >= 0:
                sensor.setCurrentIndex(si)
            if e.get("distance_m"):                     # Distanz bekannt → Abbildung daraus
                dist.setValue(e["distance_m"]); mag.setValue(0.0)
            cam = e.get("model") or "?"; lens = e.get("lens") or "?"
            self._append(f"\n📷 EXIF: {cam} · {lens} · {e.get('focal_mm')}mm f/{e.get('f_number')}"
                         f"{' · '+str(e['distance_m'])+'m' if e.get('distance_m') else ''}\n")
            compute()

        exif_btn = QPushButton(tr("📷 Aus Foto lesen (EXIF)"))
        exif_btn.setToolTip(tr("Brennweite, Blende, Sensor und (falls vorhanden) Fokusdistanz "
                               "aus den EXIF-Daten eines Fotos übernehmen."))
        exif_btn.clicked.connect(from_exif)
        lay.addWidget(exif_btn)
        compute()
        btn = QPushButton(tr("Schließen")); btn.clicked.connect(dlg.accept); lay.addWidget(btn)
        dlg.show(); self._dof_dlg = dlg

    def _ghostmap_path(self):
        if not self.result_path:
            return None
        p = os.path.join(os.path.dirname(os.path.dirname(self.result_path)), "ghostmap.jpg")
        return p if os.path.isfile(p) else None

    def open_ghostmap(self):
        p = self._ghostmap_path()
        if p:
            self._set_preview(p)
            self._append("\n👻 Geister-Karte angezeigt (rot = Bewegung/Ghosting-Verdacht). "
                         "Mit dem Retusche-Pinsel korrigierbar.\n")
        else:
            QMessageBox.information(self, tr("Keine Geister-Karte"),
                                    tr("Beim Lauf war „Geister-Karte erzeugen“ nicht aktiv."))

    def open_adjust(self):
        """Camera-Raw-Editor. Mit Ergebnis: bearbeitet das Ergebnis. Ohne Ergebnis: öffnet einen
        Datei-Dialog und bearbeitet ein BELIEBIGES Bild (auch RAW) — funktioniert also überall."""
        if cv2 is None:
            return
        path = self.result_path
        if not path or not os.path.isfile(path):
            raw = " ".join(f"*{e}" for e in sorted(RAW_EXTS))   # eine Quelle statt Drift
            flt = tr("Bilder") + f" (*.jpg *.jpeg *.png *.tif *.tiff {raw})"
            path, _ = QFileDialog.getOpenFileName(
                self, tr("Bild zum Bearbeiten wählen"),
                self.in_edit.text().strip() or os.path.expanduser("~"), flt)
            if not path:
                return
        self._open_adjust_path(path)

    def _open_adjust_path(self, path):
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in RAW_EXTS:
                import rawpy
                self._append(tr("📷 RAW entwickeln zum Bearbeiten …\n")); QApplication.processEvents()
                rgb = rawpy.imread(path).postprocess(use_camera_wb=True, no_auto_bright=False, output_bps=8)
                img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            else:
                img = imread(path, cv2.IMREAD_UNCHANGED)
        except Exception as e:
            QMessageBox.warning(self, tr("Fehler"), f"{e}"); return
        if img is None:
            QMessageBox.warning(self, tr("Fehler"), tr("Bild konnte nicht geladen werden."))
            return
        d = os.path.dirname(path)
        b, e = os.path.splitext(os.path.basename(path))
        save_ext = e if e.lower() in (".jpg", ".jpeg", ".png", ".tif", ".tiff") else ".jpg"
        dlg = AdjustDialog(img, os.path.join(d, f"{b}_bearbeitet{save_ext}"), self)
        dlg.show()
        self._adjust_dlg = dlg

    def _alt_merge_sources(self):
        """Die zweite Verschmelzung (--alt-merge) als Pinselquelle, falls vorhanden.

        Der Profi-Griff bei Zerene/Helicon: das eine Verfahren als Basis nehmen und die
        Stärken des anderen hineinpinseln — glatte Farben aus der Tiefenkarte, Detail an
        Haaren/Borsten aus der Pyramide. Die Datei entsteht bereits WÄHREND des Stacks
        (bei 24 MP × 16 Frames dauert eine Verschmelzung ~30 s — das hier nachzurechnen
        würde die Oberfläche einfrieren)."""
        srcs, names = [], []
        # Arbeitsordner AUS DEM ERGEBNISPFAD ableiten (<work>/stack/<name>_stk.jpg), genau wie
        # cull_report.json gefunden wird. `_work_dir()` haengt an den Eingabefeldern und zeigt
        # woanders hin, sobald ein aelteres Ergebnis geoeffnet wurde.
        try:
            wd = os.path.dirname(os.path.dirname(self.result_path or ""))
            for fn in sorted(os.listdir(wd)) if wd and os.path.isdir(wd) else []:
                if not fn.startswith("altmerge_"):
                    continue
                im = imread(os.path.join(wd, fn), cv2.IMREAD_UNCHANGED)
                if im is None:
                    continue
                kennung = os.path.splitext(fn)[0].replace("altmerge_", "")
                srcs.append(im)
                if kennung.startswith("slab"):
                    # altmerge_slab02_04-06 -> "Gruppe 2 (Aufnahmen 4-6)"
                    teile = kennung.split("_")
                    nr = teile[0][4:].lstrip("0") or "1"
                    spanne = teile[1] if len(teile) > 1 else "?"
                    names.append(tr("Gruppe %s (Aufnahmen %s)") % (nr, spanne))
                else:
                    names.append(tr("Verschmelzung: %s") % kennung)
        except OSError:
            pass
        return srcs, names

    def _gather_sources(self):
        """Ausgerichtete Quell-Frames fürs Retuschieren holen — bevorzugt aus der
        Mehrschicht-Datei (Seite 0 = Ergebnis), sonst aus den behaltenen Fotos.
        Eine per --alt-merge erzeugte zweite Verschmelzung kommt IMMER dazu und steht
        bewusst vorne in der Liste — sie ist die nützlichste Pinselquelle."""
        ml_dir = os.path.join(self._work_dir(), "multilayer")
        if os.path.isdir(ml_dir):
            tifs = [os.path.join(ml_dir, f) for f in os.listdir(ml_dir)
                    if f.lower().endswith((".tif", ".tiff"))]
            if tifs:
                try:
                    import tifffile
                    pages = tifffile.imread(max(tifs, key=os.path.getmtime))
                    if pages.ndim == 4 and len(pages) > 1:  # (N,h,w,3) RGB
                        srcs = [cv2.cvtColor(p, cv2.COLOR_RGB2BGR) for p in pages[1:]]
                        a_s, a_n = self._alt_merge_sources()
                        return a_s + srcs, a_n + [f"Foto {i + 1}" for i in range(len(srcs))]
                except Exception:
                    pass
        # Fallback: behaltene Frames aus dem Report — werden ON-THE-FLY aufs Ergebnis ausgerichtet
        # (sonst säße die übermalte Stelle daneben). So funktioniert Paint-from-Frame auch ohne
        # aktivierte Ebenen-Datei.
        report = os.path.join(os.path.dirname(os.path.dirname(self.result_path)), "cull_report.json")
        srcs, names = [], []
        if os.path.isfile(report):
            try:
                import json as _json
                with open(report, encoding="utf-8") as _fh:
                    behalten = [fr for fr in _json.load(_fh).get("frames", [])
                                if fr.get("keep") and os.path.isfile(fr.get("path", ""))]
                # Aus Speichergründen nur eine Auswahl laden — aber GLEICHMÄSSIG über die Serie
                # verteilt, nicht die ersten 16. Die Frames stehen in Fokusreihenfolge: bei einer
                # 150er-Makroserie lagen die ersten 16 alle in der vordersten Fokusebene, sodass
                # sich in der hinteren Hälfte des Motivs gar nichts retuschieren ließ.
                MAX_QUELLEN = 16
                if len(behalten) > MAX_QUELLEN:
                    idx = [round(i * (len(behalten) - 1) / (MAX_QUELLEN - 1))
                           for i in range(MAX_QUELLEN)]
                    behalten = [behalten[i] for i in sorted(set(idx))]
                for fr in behalten:
                    im = imread(fr["path"], cv2.IMREAD_UNCHANGED)
                    if im is not None:
                        srcs.append(im); names.append(fr.get("name", f"Foto {len(srcs)}"))
            except Exception:
                pass
        if len(srcs) >= 2:
            try:
                import stacker   # core/ ist beim App-Start bereits auf sys.path
                res = imread(self.result_path, cv2.IMREAD_UNCHANGED)
                if res is not None:
                    h, w = res.shape[:2]
                    norm = [cv2.resize(s, (w, h)) if s.shape[:2] != (h, w) else s for s in srcs]
                    aligned = stacker.align_images([res] + norm, ref_idx=0, mode="rigid",
                                                   log=lambda *a: None)
                    srcs = aligned[1:]                  # auf das Ergebnis registrierte Quellen
                    self._append("\n✏️ Quellfotos für die Retusche aufs Ergebnis ausgerichtet.\n")
            except Exception:
                pass                                     # zur Not unausgerichtet (besser als nichts)
        # Die zweite Verschmelzung stammt aus DENSELBEN bereits ausgerichteten Frames wie das
        # Ergebnis — sie liegt also schon deckungsgleich und wird bewusst NACH der Ausrichtung
        # angehaengt, damit sie nicht unnoetig ein zweites Mal verzogen wird.
        a_s, a_n = self._alt_merge_sources()
        return a_s + srcs, a_n + names

    def open_retouch(self):
        if not self.result_path or cv2 is None:
            QMessageBox.warning(self, tr("Kein Ergebnis"), tr("Erst ein Bild erzeugen."))
            return
        res = imread(self.result_path, cv2.IMREAD_UNCHANGED)
        if res is None:
            QMessageBox.warning(self, tr("Fehler"), tr("Ergebnis konnte nicht geladen werden."))
            return
        srcs, names = self._gather_sources()
        # Quellen auf Ergebnisgröße bringen
        srcs = [s for s in srcs if s is not None]
        srcs = [cv2.resize(s, (res.shape[1], res.shape[0])) if s.shape[:2] != res.shape[:2] else s
                for s in srcs]
        if not srcs:
            QMessageBox.warning(self, tr("Keine Quellfotos"),
                                tr("Keine Quellfotos gefunden. Tipp: „Ebenen-Datei“ aktivieren."))
            return
        d = os.path.dirname(self.result_path)
        b, e = os.path.splitext(os.path.basename(self.result_path))
        save_path = os.path.join(d, f"{b}_retusche{e}")
        dlg = RetouchDialog(res, srcs, names, save_path, self)
        dlg.show()
        self._retouch_dlg = dlg
        self._append(f"\n✏️ Retusche-Editor geöffnet ({len(srcs)} Quellfotos).\n")

    def open_controlpoints(self):
        """Manuellen Panorama-Kontrollpunkt-Editor öffnen: zwei überlappende Kacheln wählen und
        von Hand zusammensetzen (wenn die Automatik versagt)."""
        if cv2 is None:
            return
        files, _ = QFileDialog.getOpenFileNames(
            self, tr("Zwei überlappende Bilder wählen (links, rechts)"), self.in_edit.text().strip() or "",
            "Bilder (*.jpg *.jpeg *.png *.tif *.tiff)")
        if len(files) != 2:
            if files:
                QMessageBox.information(self, tr("Zwei Bilder"),
                                       tr("Bitte genau zwei überlappende Bilder wählen."))
            return
        a = imread(files[0], cv2.IMREAD_COLOR)
        b = imread(files[1], cv2.IMREAD_COLOR)
        if a is None or b is None:
            QMessageBox.warning(self, tr("Fehler"), tr("Bilder konnten nicht geladen werden."))
            return
        save_path = os.path.join(os.path.dirname(files[0]), "panorama_kontrollpunkte.jpg")
        dlg = ControlPointDialog(a, b, save_path, self)
        dlg.show()
        self._cp_dlg = dlg

    def keyPressEvent(self, e):
        """Foto-Einzeltasten — feuern nur, wenn KEIN Textfeld den Fokus hat
        (Qt liefert die Taste sonst direkt ans Eingabefeld). Modul-Auswahl ausgenommen."""
        if self.top_stack.currentIndex() != 1 or (e.modifiers() & ~Qt.KeypadModifier):
            return super().keyPressEvent(e)
        k = e.key()
        makro = self._is_makro()
        if k == Qt.Key_Space and self.cmp_btn.isEnabled():
            self.open_compare()
        elif k == Qt.Key_A and makro:
            self.analyze_series()
        elif k == Qt.Key_S:
            self.run(auto=self.mode_box.currentIndex() == 0)
        elif k == Qt.Key_E and self.adjust_btn.isEnabled():
            self.open_adjust()
        elif k == Qt.Key_G and self.ghost_btn.isEnabled():
            self.open_ghostmap()
        elif k == Qt.Key_F:
            (self.show_focus_map if getattr(self, "_analyze_paths", None) else self.analyze_series)()
        elif k == Qt.Key_R and self.retouch_btn.isEnabled() and self.retouch_btn.isVisible():
            self.open_retouch()
        elif k in (Qt.Key_Left, Qt.Key_Right):
            self._step_filmstrip(-1 if k == Qt.Key_Left else 1)
        else:
            return super().keyPressEvent(e)

    def _step_filmstrip(self, d):
        paths = getattr(self, "_strip_paths", None)
        if not paths:
            return
        self._strip_idx = (getattr(self, "_strip_idx", 0) + d) % len(paths)
        self._set_preview(paths[self._strip_idx])

    def resizeEvent(self, e):
        super().resizeEvent(e)
        # Ungescaltes Pixmap ist gecacht (_set_preview) — beim Resize-Drag nicht bei jedem
        # Tick die PNG neu von Platte lesen, nur neu skalieren.
        pix = getattr(self, "_preview_pix", None)
        if pix is None or pix.isNull():
            src = getattr(self, "_preview_src", None)
            pix = QPixmap(src) if src else None
        if pix and not pix.isNull():
            self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation))

    # ---------- Einstellungen merken ----------
    def closeEvent(self, e):
        if getattr(self, "_project_worker", None) is not None:
            e.ignore()
            return
        for name in ("_astrometry_dialog", "_catalogue_dialog"):
            dialog = getattr(self, name, None)
            if dialog is not None and dialog.is_running():
                dialog.finished.connect(self.close, Qt.SingleShotConnection)
                dialog.cancel_and_close()
                e.ignore()
                return
        recipe_dialog = getattr(self, "_recipe_dialog", None)
        if recipe_dialog is not None and recipe_dialog.is_running():
            recipe_dialog.finished.connect(self.close, Qt.SingleShotConnection)
            recipe_dialog.cancel_and_close()
            e.ignore()
            return
        restore_dialog = getattr(self, "_ai_restore_dialog", None)
        if restore_dialog is not None and restore_dialog.is_running():
            # Let cooperative cancellation finish before Qt destroys the dialog
            # and its child QThread. Reissue the close once the modal dialog ends.
            restore_dialog.finished.connect(self.close, Qt.SingleShotConnection)
            restore_dialog.cancel_and_close()
            e.ignore()
            return
        active = getattr(self, "_tool_worker", None)
        if active is not None and active.isRunning():
            self._append(tr("Die Bildverarbeitung läuft noch. Bitte den Abschluss abwarten.") + "\n")
            e.ignore()
            return
        if (self.proc and self.proc.state() != QProcess.NotRunning
                and getattr(self, "_live_stop_file", None)):
            self.stop()
            e.ignore()
            return
        # Laufende Subprozesse/Threads sauber beenden (sonst Orphan-Prozess / QThread-Warnung)
        if self.proc and self.proc.state() != QProcess.NotRunning:
            self.proc.terminate()
            if not self.proc.waitForFinished(2000):
                self.proc.kill()
        wk = getattr(self, "_analyze_worker", None)
        if wk and wk.isRunning():
            wk.wait()   # unbegrenzt: nach Timeout würde der QThread „destroyed while running" crashen
        # _updchk läuft als Daemon-Thread (kein QThread) -> stirbt mit dem Prozess, kein Wait nötig
        self._save_settings()
        app_settings().setValue("geometry", self.saveGeometry())
        super().closeEvent(e)


def main():
    smoke = "--smoke-gui" in sys.argv
    smoke_directory = tempfile.TemporaryDirectory(prefix="forgepix-gui-smoke-") if smoke else None
    if smoke:
        os.environ["FORGEPIX_SETTINGS_FILE"] = os.path.join(smoke_directory.name, "settings.ini")
        app_settings().setValue("check_updates", "0")
    app = QApplication(sys.argv)
    # Sprache aus den Einstellungen laden, BEVOR die Oberfläche gebaut wird
    set_language(app_settings().value("language", "de"))
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyleSheet(THEME)
    if os.path.isfile(ICON):
        app.setWindowIcon(QIcon(ICON))
    elif os.path.isfile(ICON_PNG):
        app.setWindowIcon(QIcon(ICON_PNG))
    # echtes Dock-Icon (macOS) zur Laufzeit setzen
    try:
        from AppKit import NSApplication, NSImage
        img = NSImage.alloc().initByReferencingFile_(ICON_PNG)
        if img:
            NSApplication.sharedApplication().setApplicationIconImage_(img)
    except Exception:
        pass
    w = MainWindow()
    w.show()
    if smoke:
        w._choose_module(1)
        from ui.recipe_dialog import RecipeDialog
        from ui.astrometry_dialog import AstrometryDialog
        from ui.catalogue_dialog import CatalogueDialog
        for dialog_type in (RecipeDialog, AstrometryDialog, CatalogueDialog):
            dialog = dialog_type(w)
            dialog.show()
            app.processEvents()
            dialog.close()
            dialog.deleteLater()
        QTimer.singleShot(500, w.close)
    code = app.exec()
    if smoke_directory:
        smoke_directory.cleanup()
    sys.exit(code)


if __name__ == "__main__":
    main()
