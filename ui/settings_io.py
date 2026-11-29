#!/usr/bin/env python3
"""ui/settings_io.py — Laden/Speichern der Einstellungen (QSettings) als Mixin für MainWindow."""
from PySide6.QtCore import QSettings
import os


# Old releases persisted an index. Keep that historical order independent of
# future catalogue additions, sorting, or translated labels.
_LEGACY_ASTRO_FILTER_KEYS = (
    "keiner", "uvir", "lp", "sv260", "lpro", "zwo_duo", "lenhance", "dual12",
    "dual7", "dual5", "dual3", "dual_sii_oiii", "quad", "ha", "oiii", "sii",
    "l", "r", "g", "b", "sv220_sii_oiii_7",
)


def app_settings():
    """Zentrale QSettings-Factory — EINE Stelle für Org-/App-Namen statt elf
    verstreuter `QSettings("ServeOne", "ForgePix")`-Kopien (Tippfehler-Schutz)."""
    isolated = os.environ.get("FORGEPIX_SETTINGS_FILE")
    if isolated:
        return QSettings(isolated, QSettings.IniFormat)
    return QSettings("ServeOne", "ForgePix")


class SettingsMixin:
    """Mappt Widgets <-> QSettings und stellt sie beim Start wieder her (inkl. Alt-Namen-Migration)."""

    def _settings_map(self):
        return {
            "in": (self.in_edit.setText, self.in_edit.text),
            "work": (self.work_edit.setText, self.work_edit.text),
            "vlm_ep": (self.vlm_ep.setText, self.vlm_ep.text),
            "vlm_model": (self.vlm_model.setText, self.vlm_model.text),
            "vlm_key": (self.vlm_key.setText, self.vlm_key.text),
            "vlm_provider": (self.vlm_provider.setCurrentText, self.vlm_provider.currentText),
            "mode_i": (lambda v: self.mode_box.setCurrentIndex(int(v)), self.mode_box.currentIndex),
            "task_i": (lambda v: self.task_box.setCurrentIndex(int(v)), self.task_box.currentIndex),
            "raw_dev": (self.raw_dev.setChecked, self.raw_dev.isChecked),
            "raw_wb": (self.raw_wb.setCurrentText, self.raw_wb.currentText),
            "raw_farbprofil": (self.raw_farbprofil.setText, self.raw_farbprofil.text),
            "raw_look": (lambda v: self.raw_look.setCurrentIndex(max(0, self.raw_look.findData(v))),
                         self.raw_look.currentData),
            "raw_bps": (self.raw_bps.setCurrentText, self.raw_bps.currentText),
            "raw_half": (self.raw_half.setChecked, self.raw_half.isChecked),
            "vlm_on": (self.vlm_group.setChecked, self.vlm_group.isChecked),
            "astro_fits": (self.astro_fits.setChecked, self.astro_fits.isChecked),
            "astro_align": (lambda v: self.astro_align.setCurrentIndex(int(v)), self.astro_align.currentIndex),
            "astro_cosmetic": (self.astro_cosmetic.setChecked, self.astro_cosmetic.isChecked),
            "astro_qc": (self.astro_qc.setChecked, self.astro_qc.isChecked),
            "reject_blurry": (self.reject_blurry.setChecked, self.reject_blurry.isChecked),
            "blurry_rel": (lambda v: self.blurry_rel.setValue(float(v)), self.blurry_rel.value),
            "astro_drizzle": (lambda v: self.astro_drizzle.setCurrentIndex(int(v)), self.astro_drizzle.currentIndex),
            "astro_bin": (lambda v: self.astro_bin.setCurrentIndex(int(v)), self.astro_bin.currentIndex),
            "astro_autocalib": (self.astro_autocalib.setChecked, self.astro_autocalib.isChecked),
            "astro_auto": (self.astro_auto.setChecked, self.astro_auto.isChecked),
            "astro_palette": (lambda v: self.astro_palette.setCurrentIndex(int(v)), self.astro_palette.currentIndex),
            # Bildstil und die Feinwerte darunter — ohne das waere die Wahl nach jedem
            # Neustart weg, und der Nutzer muesste sie jedes Mal neu treffen.
            "astro_stil": (lambda v: self.astro_stil.setCurrentIndex(int(v)), self.astro_stil.currentIndex),
            "astro_erweitert": (lambda v: self.astro_erweitert.setChecked(bool(int(v))),
                                lambda: int(self.astro_erweitert.isChecked())),
            "astro_banding": (lambda v: self.astro_banding.setValue(float(v)), self.astro_banding.value),
            "astro_banding_vert": (lambda v: self.astro_banding_vert.setChecked(bool(int(v))),
                                   lambda: int(self.astro_banding_vert.isChecked())),
            "astro_unclip": (lambda v: self.astro_unclip.setChecked(bool(int(v))),
                             lambda: int(self.astro_unclip.isChecked())),
            "astro_star_reduce": (lambda v: self.astro_star_reduce.setValue(float(v)),
                                  self.astro_star_reduce.value),
            "astro_starless_stretch": (lambda v: self.astro_starless_stretch.setValue(float(v)),
                                       self.astro_starless_stretch.value),
            "astro_color_stretch": (lambda v: self.astro_color_stretch.setValue(float(v)),
                                    self.astro_color_stretch.value),
            "astro_unpurple": (lambda v: self.astro_unpurple.setValue(float(v)),
                               self.astro_unpurple.value),
            "dark_skalieren": (lambda v: self.dark_skalieren.setChecked(bool(v)),
                               self.dark_skalieren.isChecked),
            "astro_synthstar": (lambda v: self.astro_synthstar.setChecked(bool(v)),
                                self.astro_synthstar.isChecked),
            "astro_komet": (lambda v: self.astro_komet.setChecked(bool(v)),
                            self.astro_komet.isChecked),
            "live": (lambda v: self.live.setChecked(bool(v)), self.live.isChecked),
            "astro_hg_denoise": (lambda v: self.astro_hg_denoise.setValue(float(v)),
                                 self.astro_hg_denoise.value),
            "astro_nebelkontrast": (lambda v: self.astro_nebelkontrast.setValue(float(v)),
                                    self.astro_nebelkontrast.value),
            "astro_unmix": (lambda v: self.astro_unmix.setValue(float(v)), self.astro_unmix.value),
            "astro_bright": (lambda v: self.astro_bright.setValue(float(v)), self.astro_bright.value),
            "astro_sat": (lambda v: self.astro_sat.setValue(float(v)), self.astro_sat.value),
            "astro_color": (lambda v: self.astro_color.setValue(float(v)), self.astro_color.value),
            "hybrid_kind": (lambda v: self.hybrid_kind.setCurrentIndex(int(v)), self.hybrid_kind.currentIndex),
            "hybrid_group": (lambda v: self.hybrid_group.setValue(int(v)), self.hybrid_group.value),
            "longexp_mode": (lambda v: self.longexp_mode.setCurrentIndex(int(v)), self.longexp_mode.currentIndex),
            "longexp_align": (lambda v: self.longexp_align.setCurrentIndex(int(v)), self.longexp_align.currentIndex),
            "longexp_strength": (lambda v: self.longexp_strength.setValue(int(v)), self.longexp_strength.value),
            "graxpert_path": (self.graxpert_path.setText, self.graxpert_path.text),
            "starnet_path": (self.starnet_path.setText, self.starnet_path.text),
            "siril_path": (self.siril_path.setText, self.siril_path.text),
            "cosmicclarity_path": (self.cosmicclarity_path.setText, self.cosmicclarity_path.text),
            "astrometry_key": (self.astrometry_key.setText, self.astrometry_key.text),
            # Weitere Einstellungen (ui/weitere_optionen.py): Schlüssel „weiter_<schalter>“
            **(self.weitere_astro.einstellungen("weiter_") if hasattr(self, "weitere_astro") else {}),
            **(self.weitere_allgemein.einstellungen("weiter_")
               if hasattr(self, "weitere_allgemein") else {}),
        }

    def _save_settings(self):
        st = app_settings()
        for k, (_set, get) in self._settings_map().items():
            st.setValue(k, get())
        filter_key = self.astro_filter.currentData()
        if filter_key:
            st.setValue("astro_filter_key", filter_key)
            st.setValue("equipment/filter", filter_key)
            st.remove("astro_filter")
        st.sync()

    def _restore_filter_settings(self, settings):
        key = settings.value("astro_filter_key")
        if key is None:
            legacy = settings.value("astro_filter")
            if legacy is not None:
                try:
                    index = int(legacy)
                    if 0 <= index < len(_LEGACY_ASTRO_FILTER_KEYS):
                        key = _LEGACY_ASTRO_FILTER_KEYS[index]
                except (TypeError, ValueError):
                    pass
            if key is None:
                key = settings.value("equipment/filter")
        index = self.astro_filter.findData(key)
        if index >= 0:
            self.astro_filter.setCurrentIndex(index)
            settings.setValue("astro_filter_key", key)
            settings.setValue("equipment/filter", key)
            settings.remove("astro_filter")
            settings.sync()

    def _restore_settings(self):
        st = app_settings()
        # Einmalige Migration: Einstellungen vom alten Namen „StackForge" übernehmen
        if not st.allKeys() and not os.environ.get("FORGEPIX_SETTINGS_FILE"):
            old = QSettings("ServeOne", "StackForge")
            if old.allKeys():
                for k in old.allKeys():
                    st.setValue(k, old.value(k))
        self._restore_filter_settings(st)
        bool_keys = {"raw_dev", "raw_half", "vlm_on", "astro_fits", "astro_cosmetic", "astro_qc",
                     "astro_auto", "astro_autocalib",
                     "reject_blurry"}
        for k, (setter, _g) in self._settings_map().items():
            v = st.value(k)
            if v is None or v == "":
                continue
            if k in bool_keys:
                v = (v is True or str(v).lower() == "true")
            try:
                setter(v)
            except Exception:
                pass
        geo = st.value("geometry")
        if geo is not None:
            try:
                self.restoreGeometry(geo)
            except Exception:
                pass
