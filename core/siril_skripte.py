#!/usr/bin/env python3
"""
siril_skripte.py — Sirils mitgelieferte Vorverarbeitungs-Skripte (.ssf) aufrufen.

Siril bringt fertige Abläufe mit (OSC_Preprocessing, Mono_Preprocessing, Bayer-Drizzle,
Ha-/OIII-Auszug, RGB-Komposition). Anders als die Python-Skripte sind das reine Siril-Befehle;
sie laufen unter siril-cli ohne Fenster (die Python-Skripte nicht, siehe `siril_pyscript.py`).

Jedes Skript erwartet im Arbeitsordner Unterordner (`lights/`, `darks/`, `flats/`, `biases/`).
Welche, liest ForgePix aus dem Skript selbst (`cd <ordner>`), statt eine Liste zu raten — die
Skripte ändern sich mit der Siril-Fassung. ForgePix legt die Ordner an, kopiert die Bilder hinein
und ruft Siril auf. Es kopiert keine Skripte: sie bleiben in Sirils Programmordner.
"""
import glob
import os
import re
import shutil
import subprocess
import time

import siril_engine
from constants import log_print

# Ordner, die ein Skript selbst anlegt, statt sie zu erwarten
_EIGENE = {"..", ".", "process", "masters"}
_BILDER = (".fit", ".fits", ".fts", ".fit.fz", ".cr2", ".cr3", ".nef", ".arw", ".dng", ".orf",
           ".raf", ".rw2", ".pef", ".tif", ".tiff")


def ordner(siril_path=None):
    """Sirils Skript-Ordner neben dem Programm, oder None."""
    cli = siril_engine.find_siril(siril_path)
    kandidaten = []
    if cli:
        bin_dir = os.path.dirname(os.path.realpath(cli))
        kandidaten += [os.path.join(bin_dir, "..", "scripts"),                  # Windows
                       os.path.join(bin_dir, "..", "share", "siril", "scripts"),  # Linux
                       os.path.join(bin_dir, "..", "Resources", "share", "siril", "scripts")]  # macOS
    kandidaten += ["/usr/share/siril/scripts", "/usr/local/share/siril/scripts"]
    for k in kandidaten:
        if os.path.isdir(k) and glob.glob(os.path.join(k, "*.ssf")):
            return os.path.normpath(k)
    return None


def braucht(text):
    """Die Unterordner, die ein Skript im Arbeitsordner erwartet, in der Reihenfolge seiner
    `cd`-Befehle. Ordner, die es selbst anlegt (process, masters), zählen nicht."""
    gesehen = []
    for zeile in text.splitlines():
        m = re.match(r"\s*cd\s+(\S+)\s*$", zeile.split("#", 1)[0])
        if not m:
            continue
        name = m.group(1).strip("\"'").replace("\\", "/").split("/")
        for teil in name:
            if teil not in _EIGENE and teil not in gesehen:
                gesehen.append(teil)
    return gesehen


def skripte(siril_path=None):
    """Alle mitgelieferten .ssf mit den Ordnern, die sie brauchen, und ihrer Beschreibung."""
    basis = ordner(siril_path)
    if not basis:
        return []
    zeilen = []
    for pfad in sorted(glob.glob(os.path.join(basis, "*.ssf"))):
        with open(pfad, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        kopf = [z.lstrip("#").strip() for z in text.splitlines()[:30] if z.startswith("#")]
        beschreibung = next((z for z in kopf if z.lower().startswith("script for ")
                             and "siril" not in z.lower()), None)
        zeilen.append({"name": os.path.splitext(os.path.basename(pfad))[0], "pfad": pfad,
                       "ordner": braucht(text), "beschreibung": beschreibung})
    return zeilen


def finden(name, siril_path=None):
    for s in skripte(siril_path):
        if s["name"].lower() == os.path.splitext(name)[0].lower():
            return s
    namen = ", ".join(s["name"] for s in skripte(siril_path)) or "keine (Siril nicht gefunden)"
    raise RuntimeError(f"Siril-Skript {name} nicht gefunden. Vorhanden: {namen}")


def _bilder(quelle):
    if quelle is None:
        return []
    if os.path.isfile(quelle):
        return [quelle]
    if not os.path.isdir(quelle):
        raise RuntimeError(f"{quelle} gibt es nicht")
    return sorted(p for p in glob.glob(os.path.join(quelle, "*"))
                  if p.lower().endswith(_BILDER) and not p.lower().endswith("_thn.jpg"))


def vorbereiten(skript, arbeit, quellen):
    """Arbeitsordner für `skript` anlegen und füllen. `quellen`: Unterordner → Datei oder Ordner
    (z. B. {"lights": ..., "darks": ...}). Fehlt ein Ordner, den das Skript braucht, oder ist er
    leer, bricht es mit Namen ab — Siril würde sonst mitten im Lauf mit einer knappen Zeile
    scheitern. Gibt die Anzahl Bilder je Ordner zurück."""
    os.makedirs(arbeit, exist_ok=True)
    belegt = {}
    fehlt = []
    if not skript["ordner"]:
        # ohne Unterordner (RGB_Composition): die Bilder liegen im Arbeitsordner selbst
        dateien = _bilder(quellen.get("bilder"))
        if not dateien:
            raise RuntimeError(f"Siril-Skript {skript['name']} braucht Bilder (bilder=…), "
                               "die direkt im Arbeitsordner liegen")
        for d in dateien:
            shutil.copy2(d, os.path.join(arbeit, os.path.basename(d)))
        return {"bilder": len(dateien)}
    for unter in skript["ordner"]:
        dateien = _bilder(quellen.get(unter))
        if not dateien:
            fehlt.append(unter)
            continue
        ziel = os.path.join(arbeit, unter)
        os.makedirs(ziel, exist_ok=True)
        for d in dateien:
            shutil.copy2(d, os.path.join(ziel, os.path.basename(d)))
        belegt[unter] = len(dateien)
    if fehlt:
        raise RuntimeError(f"Siril-Skript {skript['name']} braucht Bilder in: {', '.join(fehlt)}")
    unbenutzt = sorted(set(k for k, v in quellen.items() if v) - set(skript["ordner"]))
    if unbenutzt:
        raise RuntimeError(f"Siril-Skript {skript['name']} nutzt {', '.join(unbenutzt)} nicht "
                           f"(es liest nur {', '.join(skript['ordner'])})")
    return belegt


def _ergebnisse(arbeit, skript, beginn):
    """Was Siril in diesem Lauf neu geschrieben hat — ohne Zwischenordner und Eingaben. Die Namen
    sind je Skript verschieden (result_<Zeit>s, rgb, results/result_Ha_<Zeit>s)."""
    weg = _EIGENE | set(skript["ordner"])
    neu = []
    for wurzel, unter, dateien in os.walk(arbeit):
        rel = os.path.relpath(wurzel, arbeit).replace("\\", "/").split("/")[0]
        if rel != "." and rel in weg:          # "." ist der Arbeitsordner selbst: dort liegt result_*
            unter[:] = []
            continue
        for d in dateien:
            p = os.path.join(wurzel, d)
            if d.lower().endswith((".fit", ".fits", ".fit.fz", ".tif", ".tiff")) \
                    and os.path.getmtime(p) >= beginn - 1:
                neu.append(p)
    return sorted(neu)


def ausfuehren(name, arbeit, quellen, siril_path=None, timeout=7200, log=log_print):
    """Skript `name` mit den Bildern aus `quellen` laufen lassen. Gibt die Pfade der Ergebnisse
    zurück (was Siril in DIESEM Lauf in `arbeit` geschrieben hat, Zwischenordner ausgenommen)."""
    cli = siril_engine.find_siril(siril_path)
    if not cli:
        raise RuntimeError("Siril (siril-cli) nicht gefunden")
    skript = finden(name, siril_path)
    belegt = vorbereiten(skript, arbeit, quellen)
    log("  Siril-Skript %s: %s" % (skript["name"],
                                   ", ".join("%s %d" % (k, v) for k, v in belegt.items())))
    beginn = time.time()
    proc = subprocess.run([cli, "-d", arbeit, "-s", skript["pfad"]], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout)
    neu = _ergebnisse(arbeit, skript, beginn)
    if not neu:
        zeilen = (proc.stdout or "").splitlines() + (proc.stderr or "").splitlines()
        fehler = [z for z in zeilen if "error" in z.lower() or "fehler" in z.lower()]
        raise RuntimeError(f"Siril-Skript {skript['name']} lieferte kein Ergebnis "
                           f"(rc={proc.returncode}): " + " | ".join((fehler or zeilen)[-4:]))
    log("  Siril-Skript fertig in %.0f s: %s" % (time.time() - beginn, ", ".join(neu)))
    return neu
