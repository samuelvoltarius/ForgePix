#!/usr/bin/env python3
"""
siril_pyscript.py — Brücke zu Sirils Python-Skript-Ökosystem (Siril ≥1.4) headless.

Siril 1.4 bringt eine Python-API (`sirilpy`) und mitgelieferte Skripte. Viele haben einen CLI-Modus
(`SirilInterface.is_cli()` + argparse) und laufen damit OHNE GUI. ForgePix steuert sie über ein SSF:
`load <bild>` → `pyscript <skript> <args>` → `save <out>`. ForgePix bleibt MIT (nichts gebündelt).

Ob ein Skript ohne Fenster läuft, liest `kommandozeile()` aus seinem Text; `skripte()` listet
alle mit ihrer Lizenz je Datei. Reine Oberflächen-Skripte werden abgelehnt, statt zu hängen.
"""
import os
import glob
import subprocess
import numpy as np
import cv2

import siril_engine   # für find_siril + gemeinsame TIFF-/FITS-Helper
from constants import log_print


def _scripts_dir():
    """Wo Siril seine Python-Skripte ablegt.

    Der Windows-Pfad hat lange gefehlt. Siril 1.4 legt die Sammlung dort unter
    %LOCALAPPDATA%/siril-scripts ab — nicht unter ~/.config. Ohne diesen Eintrag fand die
    Bruecke auf Windows NIE ein Skript und tat wortlos nichts; nachgesehen an einer echten
    Installation (Siril 1.4.2): 58 Skripte lagen da, gefunden wurden 0.
    """
    kandidaten = [
        os.path.expanduser("~/Library/Application Support/org.siril.Siril/siril-scripts"),
        os.path.expanduser("~/.config/siril/siril-scripts"),
        os.path.expanduser("~/.siril/siril-scripts"),
    ]
    for umgebung in ("LOCALAPPDATA", "APPDATA"):
        wurzel = os.environ.get(umgebung)
        if wurzel:
            kandidaten.append(os.path.join(wurzel, "siril-scripts"))
            kandidaten.append(os.path.join(wurzel, "siril", "siril-scripts"))
    for base in kandidaten:
        if os.path.isdir(base):
            return base
    return None


def find_script(name):
    """Pfad zu einem Siril-Python-Skript (z. B. 'AutoBGE.py') finden, oder None."""
    base = _scripts_dir()
    if not base:
        return None
    hits = glob.glob(os.path.join(base, "**", name), recursive=True)
    return hits[0] if hits else None


def available(name="AutoBGE.py", siril_path=None):
    return siril_engine.find_siril(siril_path) is not None and find_script(name) is not None


def _lizenz(text):
    for zeile in text.splitlines()[:40]:
        if "SPDX-License-Identifier:" in zeile:
            return zeile.split("SPDX-License-Identifier:", 1)[1].strip()
    return None


def kommandozeile(text):
    """Wie ein Skript ohne Fenster läuft: 'nein' (reine Oberfläche), 'mit_argumenten' (der
    Kommandozeilen-Modus springt nur an, wenn mindestens ein Argument kommt) oder 'ja'.

    Gemessen an AutoBGE.py (Siril 1.4.2): es prüft `is_cli() and len(sys.argv) > 1`. Ohne
    Argument öffnete es seine Qt-Oberfläche — auch unter siril-cli — und wartete 30 Minuten auf
    einen Klick, bis die Frist ablief. Kein Fehler, keine Ausgabe."""
    if "is_cli" not in text:
        return "nein"
    if "len(sys.argv) > 1" in text or "len(sys.argv)>1" in text:
        return "mit_argumenten"
    return "ja"


def skripte():
    """Alle Siril-Python-Skripte dieser Installation: Name, Ordner, Lizenz (je Datei, aus der
    SPDX-Zeile) und ob sie ohne Fenster laufen. ForgePix ruft sie nur auf — es kopiert nichts."""
    base = _scripts_dir()
    if not base:
        return []
    zeilen = []
    for pfad in sorted(glob.glob(os.path.join(base, "**", "*.py"), recursive=True)):
        if "_forgepix_tmp" in pfad or os.sep + "." in pfad:
            continue
        try:
            text = open(pfad, encoding="utf-8", errors="replace").read()
        except OSError as e:
            zeilen.append({"name": os.path.basename(pfad), "pfad": pfad, "fehler": str(e)})
            continue
        if "sirilpy" not in text:
            continue                                   # Hilfsmodul, kein Siril-Skript
        zeilen.append({"name": os.path.basename(pfad), "pfad": pfad,
                       "ordner": os.path.basename(os.path.dirname(pfad)),
                       "lizenz": _lizenz(text), "ohne_fenster": kommandozeile(text)})
    return zeilen


def run(bgr01, script, args=None, work_dir=None, siril_path=None, timeout=1800, log=log_print):
    """`bgr01` (float 0..1 BGR) durch ein Siril-Python-Skript headless schicken; Ergebnis-Array zurück.
    script: Dateiname (z. B. 'AberrationRemover.py'); args: Liste von CLI-Tokens (z. B. ['-strength','0.7'])."""
    cli = siril_engine.find_siril(siril_path)
    if not cli:
        raise RuntimeError("Siril (siril-cli) nicht gefunden")
    spath = find_script(script)
    if not spath:
        raise RuntimeError(f"Siril-Skript {script} nicht gefunden")
    with open(spath, encoding="utf-8", errors="replace") as fh:
        modus = kommandozeile(fh.read())
    if modus == "nein":
        raise RuntimeError(f"Siril-Skript {script} hat keinen Kommandozeilen-Modus — es läuft "
                           "nur mit seinem Fenster in Siril selbst")
    if modus == "mit_argumenten" and not args:
        raise RuntimeError(f"Siril-Skript {script} läuft ohne Fenster nur mit mindestens einem "
                           "Argument (sonst öffnet es seine Oberfläche und wartet)")
    work_dir = work_dir or os.path.join(os.path.dirname(spath), "_forgepix_tmp")
    os.makedirs(work_dir, exist_ok=True)
    inp = os.path.join(work_dir, "in.tif")
    ssf = os.path.join(work_dir, "fp_bridge.ssf")
    try:
        siril_engine.write_tiff16(inp, bgr01)               # gemeinsamer 16-bit-Writer
        for f in glob.glob(os.path.join(work_dir, "out.*")):
            os.remove(f)                                     # Reste eines abgebrochenen Laufs
        argstr = " ".join(str(a) for a in (args or []))
        with open(ssf, "w") as fh:
            # Ausgabe als TIFF, nicht FITS: gemessen an Siril 1.4.2 kommt ein geladenes TIFF als
            # FITS auf dem Kopf zurück (trotz ROWORDER=TOP-DOWN im Kopf), als TIFF richtig herum.
            fh.write(f'requires 1.4.0\ncd "{work_dir}"\nload in\npyscript "{spath}" {argstr}\nsavetif out\n')
        log(f"    Siril-pyscript: {script} {argstr} …")
        proc = subprocess.run([cli, "-s", ssf], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        outs = sorted(glob.glob(os.path.join(work_dir, "out.*")))
        if not outs:
            # Log-Ende mit in die Fehlermeldung — sonst bleibt der eigentliche Grund unsichtbar
            tail = "\n".join(((proc.stdout or "") + "\n" + (proc.stderr or "")).splitlines()[-6:])
            raise RuntimeError(f"Siril-pyscript {script}: keine Ausgabe (rc={proc.returncode})."
                               + (f" Log-Ende:\n{tail}" if tail.strip() else ""))
        roh = cv2.imread(outs[0], cv2.IMREAD_UNCHANGED)
        if roh is None:
            raise RuntimeError(f"Siril-pyscript {script}: Ausgabe {outs[0]} nicht lesbar")
        if roh.dtype == np.uint16:
            ergebnis = roh.astype(np.float32) / 65535.0
        elif roh.dtype == np.uint8:
            ergebnis = roh.astype(np.float32) / 255.0
        else:
            ergebnis = roh.astype(np.float32)                # 32-bit-Gleitkomma: schon 0..1
        if ergebnis.ndim == 2:
            ergebnis = cv2.cvtColor(ergebnis, cv2.COLOR_GRAY2BGR)
        ergebnis = np.clip(ergebnis, 0, 1)
        protokoll = (proc.stdout or "").splitlines() + (proc.stderr or "").splitlines()
        fehler = [z.strip() for z in protokoll if "error" in z.lower() or "fehler" in z.lower()]
        aenderung = (float(np.max(np.abs(ergebnis.astype(np.float64) - np.clip(bgr01, 0, 1))))
                     if ergebnis.shape == np.shape(bgr01) else None)
        if aenderung is not None and aenderung < 2.0 / 65535:
            # Gemessen an Siril 1.4.2: `pyscript` wartet nicht auf das Skript (das folgende `save`
            # lief, während es noch rechnete), und unter siril-cli scheitert jedes Skript, das
            # `undo_save_state` aufruft — Siril meldet trotzdem „erfolgreich“. Zurück kam das
            # unveränderte Bild. Das darf nie als Ergebnis durchgehen.
            raise RuntimeError(f"Siril-pyscript {script} hat das Bild nicht verändert"
                               + (": " + " | ".join(fehler[-3:]) if fehler else
                                  " (Siril meldet keinen Grund)"))
        return ergebnis
    finally:
        # Tempdateien (Eingabe-TIFF, SSF, Ausgaben) in jedem Fall aus dem work_dir räumen
        for f in [inp, ssf] + glob.glob(os.path.join(work_dir, "out.*")):
            try:
                os.remove(f)
            except OSError:
                pass


# --- bequemer Wrapper für das headless-taugliche Skript -----------------------------------------
def aberration_remover(bgr01, strength=0.7, protect_background=True, **kw):
    """KI-Stern-/Aberrationskorrektur (verzogene Rand-Sterne runden)."""
    a = ["-strength", strength]
    if protect_background:
        a += ["-protect_background"]
    return run(bgr01, "AberrationRemover.py", a, **kw)
