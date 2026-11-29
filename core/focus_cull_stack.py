#!/usr/bin/env python3
"""
focus_cull_stack.py — Fokus-Stacking-Pipeline mit OpenCV-Culling (+ optionalem VLM-QC).

Ablauf:
  1. Bilder einlesen (JPG/TIFF/PNG, RAW via rawpy)
  2. Schaerfe pro Frame als MAX lokale Schaerfe messen (Laplace-Varianz pro Kachel)
     -> verwackelte Frames (nirgends scharf) raus, gueltige Schaerfeebenen bleiben
  3. Near-Duplicates entfernen (sehr aehnlicher + schwaecherer Frame)
  4. (optional) VLM-QC der grenzwertigen Frames gegen ein OpenAI-kompatibles vLLM
  5. Survivors an ShineStacker (AlignFrames+BalanceFrames -> FocusStack/PyramidStack)
  6. Report (JSON + Konsole)

ShineStacker greift NICHT auf Schaerfe-Culling zu — es alignt/balanciert intern.
Dieses Skript entscheidet nur, WELCHE Frames in den Stack gehen.
"""
import argparse
import base64
import glob
import json
import os
import threading
import shutil
import subprocess
import sys
from dataclasses import dataclass, field, asdict

import cv2
import numpy as np

from constants import (RAW_EXTS, STD_EXTS, FITS_EXTS, to_uint8, force_utf8_stdio,
                       imread, imwrite, log_print, ForgePixFehler, raw_oeffnen)


def phase(key):
    """Maschinenlesbarer Phasen-Marker für die GUI (PHASE:<key> — Prinzip wie PREVIEW:).
    Robust gegen Umformulierung/Übersetzung der menschenlesbaren Logzeilen."""
    print(f"PHASE:{key}")
    sys.stdout.flush()


def done(out):
    """Abschluss-Meldung: RESULT:-Marker für die GUI + menschenlesbare Zeile."""
    print(f"RESULT:{out}")
    print(f"\nFertig. Ergebnis in: {out}")
    sys.stdout.flush()


def list_images(folder):
    out = []
    for n in sorted(os.listdir(folder)):
        ext = os.path.splitext(n)[1].lower()
        if ext in RAW_EXTS or ext in STD_EXTS or ext in FITS_EXTS:
            out.append(os.path.join(folder, n))
    return out


def load_gray(path, max_side=1600):
    """Graustufenbild (downscaled) fuer die Schaerfe-Analyse. RAW via rawpy."""
    ext = os.path.splitext(path)[1].lower()
    if ext in RAW_EXTS:
        import rawpy
        gray = None
        # Schnellpfad: eingebettetes Kamera-JPEG (reicht fürs Schärfe-Culling, viel schneller).
        # Nur wenn groß genug, sonst voller Entwicklungs-Fallback.
        try:
            with raw_oeffnen(path) as raw:
                th = raw.extract_thumb()
            if getattr(th, "format", None) == rawpy.ThumbFormat.JPEG:
                tg = cv2.imdecode(np.frombuffer(th.data, np.uint8), cv2.IMREAD_GRAYSCALE)
                if tg is not None and max(tg.shape) >= 1024:
                    gray = tg
        except Exception:
            gray = None
        if gray is None:
            with raw_oeffnen(path) as raw:
                rgb = raw.postprocess(use_camera_wb=True, output_bps=8, half_size=True)
            gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    else:
        gray = imread(path, cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise RuntimeError(f"Konnte Bild nicht lesen: {path}")
    h, w = gray.shape[:2]
    s = max(h, w)
    if s > max_side:
        f = max_side / s
        gray = cv2.resize(gray, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
    return gray


def develop_raw_to_bgr(path, wb="camera", auto_bright=False, bps=16, half=False,
                       demosaic="auto", reconstruct_highlights=False, lens=None, look="neutral",
                       farbprofil=None):
    """RAW treu entwickeln (rawpy) und als BGR-Array zurückgeben (cv2-Konvention).
    Nicht-generativ: nur Demosaicing/WB/Gamma, keine erfundenen Inhalte.
    demosaic: 'auto'(=AHD) | 'dht' | 'dcb' | 'vng' | 'ahd' (AMaZE braucht GPL-LibRaw-Build).
    reconstruct_highlights: ausgebrannte Lichter rekonstruieren (Kanal-Verhältnis + Entsättigen).
    lens: optionales Dict mit Objektivkorrekturen {auto, vignette, distortion, ca}.
    look: 'neutral' (treu, für Weiterbearbeitung) | 'kamera' (an das eingebettete Kamerabild
    angeglichen, wie Camera Raw ab Werk — siehe kameralook.py)."""
    if look not in ("kamera", "neutral"):
        raise ValueError("RAW-Aussehen %r unbekannt (kamera | neutral)" % look)
    import rawpy
    with raw_oeffnen(path) as raw:
        kw = dict(output_bps=bps, no_auto_bright=not auto_bright, half_size=half,
                  output_color=rawpy.ColorSpace.sRGB)
        if wb == "camera":
            kw["use_camera_wb"] = True
        elif wb == "auto":
            kw["use_auto_wb"] = True
        algo = {"dht": "DHT", "dcb": "DCB", "vng": "VNG", "ahd": "AHD",
                "amaze": "AMAZE"}.get(str(demosaic).lower())
        if algo:
            try:
                kw["demosaic_algorithm"] = getattr(rawpy.DemosaicAlgorithm, algo)
            except Exception:
                pass                                          # nicht verfügbar (GPL-Build) → Default
        try:
            rgb = raw.postprocess(**kw)
        except Exception:                                     # Demosaic nicht unterstützt → Default
            kw.pop("demosaic_algorithm", None)
            rgb = raw.postprocess(**kw)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    if reconstruct_highlights:
        import develop
        bgr = develop.highlight_reconstruct(bgr)
    if lens and (lens.get("auto") or any(abs(lens.get(k, 0.0)) > 1e-4
                                         for k in ("vignette", "distortion", "ca"))):
        import develop
        bgr = develop.lens_correct(bgr, vignette=lens.get("vignette", 0.0),
                                   distortion=lens.get("distortion", 0.0), ca=lens.get("ca", 0.0),
                                   auto=lens.get("auto", False), exif_path=path)
    if farbprofil is not None:
        # Farben nach Farbkarte (core/farbkarte.py). Der Kamera-Look würde sie wieder an das
        # Kamera-JPEG angleichen — gemessen ΔE 6,5 statt 2,4 —, darum dann nicht zusätzlich.
        import farbkarte
        bgr = farbkarte.kalibrierung_anwenden(bgr, farbprofil)
        return bgr
    if look == "kamera":
        import kameralook
        bgr, _ = kameralook.angleichen(bgr, kameralook.vorschau(path))
    return bgr


def develop_all(paths, dev_dir, args):
    """RAWs zu 16-bit TIFF entwickeln, Nicht-RAW unverändert kopieren.
    Schreibt TIFF per cv2.imwrite (BGR), damit ShineStacker es farbtreu liest."""
    if os.path.isdir(dev_dir):
        shutil.rmtree(dev_dir)
    os.makedirs(dev_dir)
    from parallel import pmap
    _profil = None
    if getattr(args, "raw_farbprofil", None):
        import farbkarte
        _profil = farbkarte.profil_laden(args.raw_farbprofil)
        print(f"  Farbprofil aktiv: {os.path.basename(args.raw_farbprofil)} — Farben nach Farbkarte, "
              f"Kamera-Look dafür aus")

    # Index-Präfix erhält die Aufnahmereihenfolge (Nachbar-Logik des Cullings hängt davon ab).
    # Über alle Kerne entwickeln (rawpy/cv2 geben den GIL frei); pmap erhält die Reihenfolge.
    def _one(item):
        i, p = item
        ext = os.path.splitext(p)[1].lower()
        name = os.path.basename(p)
        if ext in RAW_EXTS:
            outp = os.path.join(dev_dir, f"{i:04d}_" + os.path.splitext(name)[0] + ".tif")
            print(f"  RAW entwickeln: {name} -> {os.path.basename(outp)}")
            bgr = develop_raw_to_bgr(p, args.raw_wb, args.raw_auto_bright,
                                     args.raw_bps, args.raw_half,
                                     demosaic=getattr(args, "raw_demosaic", "auto"),
                                     reconstruct_highlights=getattr(args, "raw_highlights", False),
                                     lens={"auto": getattr(args, "lens_auto", False),
                                           "vignette": getattr(args, "lens_vignette", 0.0),
                                           "distortion": getattr(args, "lens_distortion", 0.0),
                                           "ca": getattr(args, "lens_ca", 0.0)},
                                     look=getattr(args, "raw_look", "kamera"),
                                     farbprofil=_profil)
            imwrite(outp, bgr, [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
            return outp
        dst = os.path.join(dev_dir, f"{i:04d}_" + name)
        shutil.copy2(p, dst)
        return dst

    return pmap(_one, list(enumerate(paths)), memory_heavy=True)


def peak_local_sharpness(gray, grid=8, pct=95):
    """Max/Perzentil der Laplace-Varianz ueber ein Kachelraster.
    Hoch = irgendeine Region ist knackscharf (gueltige Fokusebene).
    Niedrig ueberall = verwackelt / global unscharf."""
    h, w = gray.shape
    th, tw = max(1, h // grid), max(1, w // grid)
    vals = []
    for y in range(0, h - th + 1, th):
        for x in range(0, w - tw + 1, tw):
            tile = gray[y:y + th, x:x + tw]
            vals.append(cv2.Laplacian(tile, cv2.CV_64F).var())
    vals = np.array(vals) if vals else np.array([0.0])
    return float(np.percentile(vals, pct)), float(vals.mean())


def dup_distance(a, b, size=64):
    """Normalisierte MSE zwischen zwei (downscaled) Graubildern. Klein = sehr aehnlich."""
    ra = cv2.resize(a, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32)
    rb = cv2.resize(b, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32)
    ra -= ra.mean(); rb -= rb.mean()
    denom = (np.linalg.norm(ra) * np.linalg.norm(rb)) + 1e-6
    corr = float((ra * rb).sum() / denom)  # 1.0 = identisch
    return 1.0 - corr


@dataclass
class Frame:
    path: str
    name: str
    peak_sharp: float = 0.0
    mean_sharp: float = 0.0
    keep: bool = True
    reasons: list = field(default_factory=list)
    vlm_verdict: str = ""


def analyze(paths, max_side, sharp_grid=None):
    """Schärfe-Analyse aller Frames (ein Decode pro Bild).

    sharp_grid: optional — zusätzlich pro Frame die Kachel-Schärfezeile (focus_analysis.
    tile_sharpness, grid×grid) auf dem BEREITS geladenen Gray mitrechnen (auf max_side 1000
    heruntergerechnet wie in focus_analysis._load_gray). Spart die zweite Volldecodierung
    aller Frames, die vorher fa.sharpness_matrix direkt nach analyze() machte.
    Rückgabe dann (frames, grays, M) statt (frames, grays). Der Disk-Cache von
    sharpness_matrix wird hier bewusst NICHT beschrieben (leicht anderer Resample-Pfad
    1600→1000 statt direkt→1000 — Metrik ist relativ und dafür egal, aber der Cache
    bliebe sonst nicht konsistent zum Original-Pfad)."""
    from parallel import pmap
    if sharp_grid:
        import focus_analysis as fa

    def _one(p):
        try:
            g = load_gray(p, max_side=max_side)
        except Exception as e:
            # Ein korruptes/unlesbares Bild darf nicht die ganze Analyse (pmap) abbrechen:
            # Frame mit peak 0 markieren und aussortieren, Rest der Serie läuft weiter.
            frame = Frame(path=p, name=os.path.basename(p), keep=False)
            frame.reasons.append(f"nicht lesbar ({e})")
            row = np.zeros(sharp_grid * sharp_grid, np.float32) if sharp_grid else None
            return frame, np.zeros((64, 64), np.uint8), row  # Nullzeile wie sharpness_matrix
        peak, mean = peak_local_sharpness(g)
        frame = Frame(path=p, name=os.path.basename(p), peak_sharp=peak, mean_sharp=mean)
        row = None
        if sharp_grid:
            g2, s = g, max(g.shape)
            if s > 1000:                    # gleiche Arbeitsgröße wie focus_analysis._load_gray
                f2 = 1000 / s
                g2 = cv2.resize(g, (int(g.shape[1] * f2), int(g.shape[0] * f2)),
                                interpolation=cv2.INTER_AREA)
            row = fa.tile_sharpness(g2, sharp_grid)
        return frame, cv2.resize(g, (64, 64), interpolation=cv2.INTER_AREA), row

    results = pmap(_one, paths)  # geordnet -> Aufnahmereihenfolge bleibt
    frames = [r[0] for r in results]
    grays = [r[1] for r in results]
    if sharp_grid:
        M = (np.vstack([r[2] for r in results]) if results
             else np.zeros((0, sharp_grid * sharp_grid), np.float32))
        return frames, grays, M
    return frames, grays


def cull(frames, grays, dip_ratio, abs_min, dedup, dup_thresh):
    """Konservatives Culling fuer Fokus-Stacks.

    Ein Fokus-Sweep hat NATUERLICH ein Schaerfegefaelle (Enden global weicher).
    Darum nicht gegen den Median werfen, sondern nur:
      - lokaler Einbruch: ein Frame, der deutlich unschaerfer ist als BEIDE
        Nachbarn -> wurde angestossen / Bewegungsunschaerfe (Sweep-Enden bleiben)
      - absoluter Boden: praktisch strukturloser Frame (Deckel drauf o.ae.)
    Near-Duplicate-Erkennung ist fuer Stacks gefaehrlich (Nachbarframes sind
    per Design fast identisch) -> nur optional via dedup=True.
    """
    peaks = [f.peak_sharp for f in frames]
    med = float(np.median(peaks)) if peaks else 0.0
    n = len(frames)
    for i, f in enumerate(frames):
        if not f.keep:
            continue  # schon vorher aussortiert (z.B. nicht lesbar) — nicht doppelt begründen
        if f.peak_sharp < abs_min:
            f.keep = False
            f.reasons.append(f"strukturlos (peak {f.peak_sharp:.0f} < {abs_min})")
            continue
        # lokaler Einbruch nur fuer innere Frames mit zwei Nachbarn
        if 0 < i < n - 1:
            lo = min(frames[i - 1].peak_sharp, frames[i + 1].peak_sharp)
            if lo > 0 and f.peak_sharp < dip_ratio * lo:
                f.keep = False
                f.reasons.append(
                    f"verwackelt: lokaler Einbruch (peak {f.peak_sharp:.0f} < "
                    f"{dip_ratio:.0%} der Nachbarn {lo:.0f})")
    if dedup:  # optional, mit Vorsicht
        kept_idx = [i for i, f in enumerate(frames) if f.keep]
        for a in range(len(kept_idx)):
            i = kept_idx[a]
            if not frames[i].keep:
                continue
            for b in range(a + 1, len(kept_idx)):
                j = kept_idx[b]
                if not frames[j].keep:
                    continue
                if dup_distance(grays[i], grays[j]) < dup_thresh:
                    weaker = i if frames[i].peak_sharp <= frames[j].peak_sharp else j
                    other = j if weaker == i else i
                    frames[weaker].keep = False
                    frames[weaker].reasons.append(f"near-duplicate zu {frames[other].name}")
                    if weaker == i:
                        break  # Anker i selbst verworfen — nicht weiter gegen einen toten Anker vergleichen
    return med


def vlm_modelle(endpoint, api_key=None, timeout=30):
    """Die Modell-IDs vom Server holen (`GET /v1/models`). Leere Liste bei jedem Fehler.

    Warum das noetig ist: die Oberflaeche fiel bei leerem Modellfeld auf "gpt-4o-mini" zurueck —
    auch dann, wenn als Anbieter "Lokal / eigener Server" gewaehlt war. Am laufenden vLLM
    geprueft, antwortet der darauf mit
        {"error": {"message": "The model `gpt-4o-mini` does not exist.", "code": 404}}
    Die KI-Funktion tat fuer jeden, der einen eigenen Server benutzt und das Feld leer liess,
    schlicht nichts — ohne dass irgendwo stand, warum.
    """
    try:
        import requests
    except ImportError:
        return []
    kopf = {"Authorization": "Bearer %s" % api_key} if api_key else {}
    try:
        r = requests.get("%s/models" % endpoint.rstrip("/"), headers=kopf, timeout=timeout)
        r.raise_for_status()
        return [str(m.get("id")) for m in r.json().get("data", []) if m.get("id")]
    except Exception:
        return []


def vlm_modell_waehlen(endpoint, model, api_key=None, log=print):
    """Einen brauchbaren Modellnamen bestimmen: den angegebenen, sonst den ersten des Servers."""
    if model and str(model).strip():
        return str(model).strip()
    ids = vlm_modelle(endpoint, api_key)
    if ids:
        log("  KI: kein Modell angegeben — der Server nennt %s, davon wird %s benutzt."
            % (", ".join(ids[:3]), ids[0]))
        return ids[0]
    log("  KI: kein Modell angegeben und der Server nennt keines — die KI-Funktion bleibt aus.")
    return None


def _vlm_chat(endpoint, model, messages, max_tokens=300, api_key=None, timeout=180):
    """Zentraler Chat-Aufruf an einen OpenAI-kompatiblen Endpoint.
    Mit API-Key (OpenAI/OpenRouter/…) -> Authorization-Header, KEIN Reasoning-Param
    (Cloud-APIs lehnen unbekannte Felder ab). Ohne Key (lokal) -> enable_thinking:false
    für lokale Qwen-Reasoner."""
    try:
        import requests
    except ImportError:
        raise RuntimeError("Für den KI-Server wird das Paket 'requests' benötigt "
                           "(pip install requests). Die Automatik läuft auch ohne KI weiter.")
    headers = {"Content-Type": "application/json"}
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    r = requests.post(f"{endpoint.rstrip('/')}/chat/completions",
                      json=payload, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


def vlm_qc(frames, endpoint, model, only_borderline=True, median=0.0, api_key=None):
    """Optionaler semantischer QC-Pass gegen ein OpenAI-kompatibles Modell.
    Beurteilt NICHT die Pixel-Schaerfe, sondern Motiv-Bewegung/Wind/grobe Probleme."""
    prompt = ("Du pruefst ein Foto aus einer Focus-Stacking-Serie (z.B. eine Blume). "
              "Beurteile NICHT die Schaerfe. Pruefe nur: Hat sich das Motiv bewegt "
              "(Wind/Verschiebung), gibt es Doppelkonturen, oder ein grobes Problem, "
              "das diesen Frame fuer den Stack unbrauchbar macht? "
              "Antworte als JSON: {\"usable\": true|false, \"reason\": \"kurz\"}.")
    for f in frames:
        if not f.keep:
            continue
        if only_borderline and median > 0 and f.peak_sharp > 1.5 * median:
            continue  # klar scharfe Frames nicht erst fragen
        # Heruntergerechnetes JPG senden (NICHT das volle RAW/TIFF — sonst Token-Limit/Timeout)
        data_url = _encode_jpeg_dataurl(f.path)
        messages = [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": data_url}}]}]
        try:
            txt = _vlm_chat(endpoint, model, messages, max_tokens=200, api_key=api_key, timeout=120)
            f.vlm_verdict = txt.strip()
            try:
                start = txt.find("{"); verdict = json.loads(txt[start:txt.rfind("}") + 1])
                if verdict.get("usable") is False:
                    f.keep = False
                    f.reasons.append(f"VLM: {verdict.get('reason', 'unbrauchbar')}")
            except Exception:
                pass  # nicht-parsebare Antwort -> Frame im Zweifel behalten
        except Exception as e:
            f.vlm_verdict = f"VLM-Fehler: {e}"
            print(f"  ! VLM-QC fehlgeschlagen fuer {f.name}: {e}", file=sys.stderr)


def _encode_jpeg_dataurl(path, max_side=768):
    """Bild herunterskaliert als JPEG-data-URL (Token sparen)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in RAW_EXTS:
        import rawpy
        with raw_oeffnen(path) as raw:
            rgb = raw.postprocess(use_camera_wb=True, output_bps=8, half_size=True)
        img = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    else:
        img = imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"Konnte Bild nicht lesen: {path}")
    h, w = img.shape[:2]
    s = max(h, w)
    if s > max_side:
        f = max_side / s
        img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError(f"JPEG-Kodierung fehlgeschlagen: {path}")
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def suggest_settings(frames, endpoint, model, api_key=None, context=None):
    """KI beurteilt repraesentative Frames + Schaerfeprofil und schlaegt
    Pipeline-Settings vor. Gibt dict zurueck (Defaults bei Fehlern).

    context (optional, alles datensparsam): {exif, coverage, quality, wish,
    focusmap_path}. Texte gehen in den Prompt, focusmap_path als zusaetzliches Bild."""
    n = len(frames)
    # repraesentative Frames: schaerfster, weichster, erster, letzter, Mitte
    order = sorted(range(n), key=lambda i: frames[i].peak_sharp)
    sel = sorted(set([0, n - 1, n // 2, order[0], order[-1]]))[:5]
    profile = ", ".join(f"#{i + 1}:{frames[i].peak_sharp:.0f}" for i in range(n))
    prompt = (
        "Du hilfst bei einer Focus-Stacking-Pipeline. Es wurden " + str(n) +
        " Fotos einer Serie aufgenommen. OpenCV hat pro Frame die maximale lokale "
        "Schaerfe (Laplace-Varianz, hoeher=schaerfer) gemessen. Schaerfeprofil in "
        "Aufnahme-Reihenfolge: [" + profile + "]. "
        "Ich zeige dir einige repraesentative Frames. Beurteile: Motivtyp, ist es ein "
        "sauberer Fokus-Sweep, gibt es Ausreisser/Verwackler, Hinweise auf Wind/Bewegung. "
        "Schlage dann Pipeline-Settings vor. Bedeutung:\n"
        "- dip_ratio (0.0-0.8): innerer Frame wird verworfen, wenn Schaerfe < ratio*min(Nachbarn). "
        "Hoeher=strenger. Bei sauberem Sweep 0.3-0.45, bei vielen Wacklern hoeher.\n"
        "- abs_min (0-100): Frame raus, wenn Schaerfe darunter (strukturlos). Meist 10-20.\n"
        "- dedup (bool): nur true, wenn echte Doppelaufnahmen vermutet werden (bei Stacks meist false).\n"
        "- vlm_qc (bool): true nur wenn Wind/Bewegung wahrscheinlich (Outdoor-Pflanze o.ae.).\n"
        "Stacker-Parameter (eigene Engine):\n"
        "- transform: 'rigid' (Stativ/Makroschlitten, Standard) oder 'homography' (Freihand/Perspektive).\n"
        "- detector: 'ORB' (schnell, Standard) oder 'SIFT' (robuster bei wenig Textur, langsamer).\n"
        "- sharpen (0-50): leichtes Nachschaerfen des Ergebnisses in %, 0=aus. Makro oft 10-25.\n"
        "- reverse (bool): true, wenn der Sweep hinten->vorne fotografiert wurde.\n"
        "Wenn die Fokus-Abdeckung Luecken hat oder mehr Aufnahmen sinnvoll waeren, sage es in der "
        "Begruendung. Beachte einen etwaigen Nutzer-Wunsch woertlich. "
        "Antworte AUSSCHLIESSLICH als JSON: "
        '{"dip_ratio":0.4,"abs_min":15,"dedup":false,"vlm_qc":false,'
        '"transform":"rigid","detector":"ORB","sharpen":0,"reverse":false,'
        '"subject":"...","rationale":"kurze Begruendung auf Deutsch"}'
    )
    # Zusatz-Kontext (alles optional, datensparsam): EXIF / Abdeckung / Metriken / Nutzer-Wunsch
    ctx = context or {}
    extra = []
    if ctx.get("exif"):
        extra.append("Kamera/Objektiv (EXIF): " + str(ctx["exif"]))
    if ctx.get("coverage"):
        extra.append("Fokus-Abdeckung: " + str(ctx["coverage"]))
    if ctx.get("quality"):
        extra.append("Qualitaets-Metriken: " + str(ctx["quality"]))
    if ctx.get("wish"):
        extra.append("Nutzer-Wunsch (woertlich beachten): " + str(ctx["wish"]))
    if extra:
        prompt += "\n\nZusaetzlicher Kontext:\n- " + "\n- ".join(extra)

    content = [{"type": "text", "text": prompt}]
    for i in sel:
        content.append({"type": "text", "text": f"Frame #{i + 1} (Schaerfe {frames[i].peak_sharp:.0f}):"})
        content.append({"type": "image_url", "image_url": {"url": _encode_jpeg_dataurl(frames[i].path)}})
    fmp = ctx.get("focusmap_path")
    if fmp and os.path.exists(fmp):
        content.append({"type": "text", "text": "Fokus-Herkunfts-Karte (welcher Frame liefert wo Schaerfe):"})
        content.append({"type": "image_url", "image_url": {"url": _encode_jpeg_dataurl(fmp)}})
    txt = _vlm_chat(endpoint, model, [{"role": "user", "content": content}],
                    max_tokens=500, api_key=api_key)
    s = txt.find("{"); e = txt.rfind("}")
    out = {"dip_ratio": 0.4, "abs_min": 15.0, "dedup": False,
           "vlm_qc": False, "transform": "rigid", "detector": "ORB", "sharpen": 0.0,
           "reverse": False, "subject": "", "rationale": "(keine Antwort geparst)"}
    if s >= 0 and e > s:
        try:
            out.update(json.loads(txt[s:e + 1]))
        except Exception as ex:
            out["rationale"] = f"JSON-Parse-Fehler: {ex}; roh: {txt[:200]}"
    out["n_frames"] = n
    return out


def build_ai_context(paths, args, focusmap=True):
    """Datensparsamen Zusatz-Kontext für die KI-Settings-Anfrage zusammenstellen (alles optional).
    EXIF (Brennweite/Blende/Belichtung/ISO/Objektiv) + Nutzer-Wunsch + optional Fokus-Map-Bild."""
    ctx = {}
    wish = getattr(args, "wish", None)
    if wish and str(wish).strip():
        ctx["wish"] = str(wish).strip()
    if not paths:
        return ctx
    try:
        from focus_analysis import read_exif_optics, _exif_expo_iso
        opt = read_exif_optics(paths[0]) or {}
        expo, iso = _exif_expo_iso(paths[:1])
        bits = []
        if opt.get("focal_mm"):
            bits.append(f"{opt['focal_mm']:.0f}mm")
        if opt.get("f_number"):
            bits.append(f"f/{opt['f_number']:.1f}")
        if expo is not None:
            bits.append(f"{expo:g}s")
        if iso is not None:
            bits.append(f"ISO {int(iso)}")
        if opt.get("lens"):
            bits.append(str(opt["lens"]))
        elif opt.get("model"):
            bits.append(str(opt["model"]))
        if bits:
            ctx["exif"] = ", ".join(bits)
    except Exception:
        pass
    if focusmap and len(paths) >= 3:
        try:
            import tempfile
            from focus_analysis import focus_map
            fm = focus_map(paths)
            if fm is not None:
                p = os.path.join(tempfile.gettempdir(), "forgepix_ai_focusmap.png")
                imwrite(p, fm)
                ctx["focusmap_path"] = p
        except Exception:
            pass
    return ctx


def heuristic_settings(frames):
    """Settings deterministisch aus dem Schärfeprofil bestimmen — OHNE KI/Server.
    Damit läuft die Automatik auf jedem Rechner ohne Modell/Download."""
    n = len(frames)
    peaks = [f.peak_sharp for f in frames]
    med = float(np.median(peaks)) if peaks else 0.0
    return {
        "dip_ratio": 0.4,
        "abs_min": float(min(40.0, max(8.0, med * 0.05))),
        "dedup": False,
        "vlm_qc": False,
        "transform": "rigid", "detector": "ORB",
        "sharpen": 12.0, "reverse": False,
        "subject": "(heuristisch)",
        "rationale": f"Aus dem Schärfeprofil bestimmt (ohne KI): {n} Fotos, "
                     f"Median-Schärfe {med:.0f}.",
        "n_frames": n,
    }


def apply_suggestion_to_args(args, sug):
    """Übernimmt einen KI-Vorschlag in das args-Objekt (Auto-Modus)."""
    # nur Parameter der eigenen Engine (ShineStacker-only entfernt)
    mapping = {
        "dip_ratio": "dip_ratio", "abs_min": "abs_min", "dedup": "dedup",
        "transform": "transform", "detector": "detector",
        "sharpen": "sharpen", "reverse": "reverse",
    }
    for key, attr in mapping.items():
        if sug.get(key) is not None and hasattr(args, attr):
            cur = getattr(args, attr)
            try:
                setattr(args, attr, type(cur)(sug[key]) if isinstance(cur, (int, float))
                        and not isinstance(cur, bool) else sug[key])
            except (TypeError, ValueError):
                setattr(args, attr, sug[key])
    args.vlm_qc = bool(sug.get("vlm_qc"))  # KI entscheidet, ob Wind/Bewegungs-QC läuft


def copy_exif(src, targets):
    """EXIF/Metadaten (Kamera/Objektiv/Datum) vom Original auf die Ergebnisse übertragen.
    Bevorzugt exiftool (volle Abdeckung, alle Formate). Ohne exiftool: eingebauter
    pure-Python-Fallback via piexif (JPEG-Ausgaben; Quelle JPEG/TIFF direkt oder RAW via ExifRead).
    So ist die EXIF-Übernahme im Installer enthalten — keine Zusatz-Installation nötig."""
    if not src or not os.path.isfile(src):
        return
    tg = [t for t in targets if t and os.path.isfile(t)]
    if not tg:
        return
    if shutil.which("exiftool"):
        try:
            r = subprocess.run(["exiftool", "-overwrite_original", "-TagsFromFile", src, "-all:all",
                                "-CommonIFD0", "-ICC_Profile", *tg],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            if r.returncode == 0:
                print(f"  EXIF übernommen von {os.path.basename(src)} -> {len(tg)} Datei(en)")
                return
            # Exit-Code != 0 = exiftool konnte nicht schreiben — nicht fälschlich Erfolg melden
            print(f"  exiftool-Übernahme fehlgeschlagen (Exit-Code {r.returncode}) — versuche eingebauten Weg",
                  file=sys.stderr)
        except Exception as e:
            print(f"  exiftool-Übernahme fehlgeschlagen ({e}) — versuche eingebauten Weg", file=sys.stderr)
    _copy_exif_piexif(src, tg)


def _copy_exif_piexif(src, targets):
    """Eingebaute EXIF-Übernahme ohne exiftool (piexif). Schreibt in JPEG-Ausgaben; Quelle JPEG/TIFF
    direkt, RAW über die Kernfelder aus ExifRead. Nicht-JPEG-Ziele werden (mangels robuster
    Schreibunterstützung) übersprungen."""
    try:
        import piexif
    except Exception:
        print("  EXIF-Übernahme übersprungen (weder exiftool noch piexif verfügbar)", file=sys.stderr)
        return
    try:
        exif_bytes = _piexif_bytes_from(src, piexif)
    except Exception as e:
        print(f"  EXIF-Übernahme übersprungen (Quelle nicht lesbar: {e})", file=sys.stderr)
        return
    jpgs = [t for t in targets if os.path.splitext(t)[1].lower() in (".jpg", ".jpeg")]
    tiffs = [t for t in targets if os.path.splitext(t)[1].lower() in (".tif", ".tiff")]
    done = 0
    if exif_bytes:
        for t in jpgs:
            try:
                piexif.insert(exif_bytes, t)
                done += 1
            except Exception:
                pass
    done += _embed_tiff_meta(src, tiffs)
    other = len(targets) - len(jpgs) - len(tiffs)
    msg = f"  EXIF (eingebaut) übernommen -> {done} Datei(en)"
    if other:
        msg += f"; {other} sonstige übersprungen"
    print(msg)


def _embed_tiff_meta(src, tiffs):
    """Kern-EXIF in TIFF-Ausgaben schreiben (Make/Model/DateTime als Baseline-Tags + lesbare
    Zusammenfassung in ImageDescription). piexif kann kein TIFF -> tifffile. Voll-EXIF-IFD bleibt
    exiftool vorbehalten; die wichtigen Provenienz-Daten sind so aber auch ohne exiftool drin."""
    if not tiffs:
        return 0
    try:
        import tifffile
        import focus_analysis as fa
    except Exception:
        return 0
    opt = fa.read_exif_optics(src) or {}
    expo, iso = fa._exif_expo_iso([src])
    make, dt = _exif_make_datetime(src)
    model = opt.get("model")

    def ascii_(s):  # TIFF-Strings müssen 7-bit-ASCII sein
        return str(s).encode("ascii", "ignore").decode().strip() if s else ""

    parts = []
    if model:
        parts.append(ascii_(model))
    if opt.get("focal_mm"):
        parts.append(f"{opt['focal_mm']:.0f}mm")
    if opt.get("f_number"):
        parts.append(f"f/{opt['f_number']:.1f}")
    if iso:
        parts.append(f"ISO{int(iso)}")
    if expo:
        parts.append(f"{expo:g}s" if expo >= 1 else f"1/{round(1 / expo)}s")
    if opt.get("lens"):
        parts.append(ascii_(opt["lens"]))
    desc = " | ".join(p for p in parts if p)
    extra = []
    if ascii_(make):
        extra.append((271, "s", 0, ascii_(make), True))
    if ascii_(model):
        extra.append((272, "s", 0, ascii_(model), True))
    if ascii_(dt):
        extra.append((306, "s", 0, ascii_(dt), True))
    if desc:
        extra.append((270, "s", 0, desc, True))
    if not extra:
        return 0
    done = 0
    for t in tiffs:
        try:
            # Ebenen-TIFFs (Photoshop ImageSourceData, Tag 37724) NICHT neu schreiben — das würde
            # die Ebenen plattmachen. Solche Dateien beim eingebauten EXIF-Weg überspringen.
            with tifffile.TiffFile(t) as tf:
                if any(tg.code == 37724 for tg in tf.pages[0].tags):
                    print(f"  EXIF (eingebaut): Ebenen-TIFF {os.path.basename(t)} übersprungen "
                          f"(Ebenen bleiben erhalten; volle EXIF via exiftool)")
                    continue
            # tifffile zum Lesen UND Schreiben -> kein BGR/RGB-Swap, Pixel bleiben bit-identisch
            data = tifffile.imread(t)
            # metadata=None -> tifffile belegt ImageDescription (270) nicht selbst, Platz für unsere
            tifffile.imwrite(t, data, metadata=None, extratags=extra)
            done += 1
        except Exception:
            pass
    return done


def _exif_make_datetime(src):
    """Hersteller + Aufnahmedatum via ExifRead (für TIFF-Provenienz). (None, None) bei Fehlen."""
    from focus_analysis import _hat_vielleicht_exif
    if not _hat_vielleicht_exif(src):
        return None, None          # FITS hat kein EXIF — siehe focus_analysis._OHNE_EXIF
    try:
        import exifread
        with open(src, "rb") as f:
            t = exifread.process_file(f, details=False)
        make = str(t.get("Image Make")) if t.get("Image Make") else None
        dt = (t.get("EXIF DateTimeOriginal") or t.get("Image DateTime"))
        return make, (str(dt) if dt else None)
    except Exception:
        return None, None


def _piexif_bytes_from(src, piexif):
    """piexif-EXIF-Bytes aus der Quelle bauen: JPEG/TIFF direkt laden, RAW aus ExifRead-Kernfeldern."""
    ext = os.path.splitext(src)[1].lower()
    if ext in (".jpg", ".jpeg", ".tif", ".tiff"):
        try:
            return piexif.dump(piexif.load(src))
        except Exception:
            pass
    # RAW (oder Fallback): Kernfelder via ExifRead -> minimaler EXIF-Block
    from fractions import Fraction
    import focus_analysis as fa
    opt = fa.read_exif_optics(src) or {}
    expo, iso = fa._exif_expo_iso([src])

    def ratio(x):
        if x is None:
            return None
        fr = Fraction(float(x)).limit_denominator(10000)
        return (fr.numerator, fr.denominator)

    zeroth, exif = {}, {}
    if opt.get("model"):
        zeroth[piexif.ImageIFD.Model] = str(opt["model"]).encode("utf-8", "ignore")
    zeroth[piexif.ImageIFD.Software] = b"ForgePix"
    if opt.get("focal_mm"):
        exif[piexif.ExifIFD.FocalLength] = ratio(opt["focal_mm"])
    if opt.get("f_number"):
        exif[piexif.ExifIFD.FNumber] = ratio(opt["f_number"])
    if iso:
        exif[piexif.ExifIFD.ISOSpeedRatings] = int(iso)
    if expo:
        exif[piexif.ExifIFD.ExposureTime] = ratio(expo)
    if opt.get("lens"):
        exif[piexif.ExifIFD.LensModel] = str(opt["lens"]).encode("utf-8", "ignore")
    if not zeroth and not exif:
        return None
    return piexif.dump({"0th": zeroth, "Exif": exif, "1st": {}, "thumbnail": None, "GPS": {}})


def copy_exif_to_dirs(src, *dirs):
    """EXIF vom Original auf alle Bild-Ausgaben in mehreren Ordnern übertragen."""
    files = []
    for d in dirs:
        if d and os.path.isdir(d):
            files += [os.path.join(d, f) for f in os.listdir(d)
                      if os.path.splitext(f)[1].lower() in (".jpg", ".jpeg", ".tif", ".tiff", ".png")]
    copy_exif(src, files)


def export_web_jpg(stack_dir, export_dir, only=None):
    """Aus dem (ggf. 16-bit) Stack ein teilbares 8-bit sRGB JPG schreiben.

    `only=<Dateiname>` nimmt NUR diese Datei. Im Astro-Modus liegen neben dem fertigen Bild
    auch die linearen Zwischenstaende (16- und 32-bit-TIFF) im selben Ordner — die als JPG zu
    exportieren ergibt ein praktisch schwarzes Bild, das aussieht wie ein misslungener Export.
    """
    if not os.path.isdir(stack_dir):
        return
    os.makedirs(export_dir, exist_ok=True)
    for f in ([only] if only else os.listdir(stack_dir)):
        ext = os.path.splitext(f)[1].lower()
        if ext not in (".tif", ".tiff", ".png", ".jpg", ".jpeg"):
            continue
        img = imread(os.path.join(stack_dir, f), cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        img = to_uint8(img)
        out = os.path.join(export_dir, os.path.splitext(f)[0] + ".jpg")
        imwrite(out, img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        print(f"  Web-JPG: {out}")


def ai_enhance_params(result_bgr, endpoint, model, api_key=None, ghostmap_path=None):
    """KI beurteilt das fertige Bild und schlägt TREUE Nachbearbeitung vor.
    Optional: Geister-Karte (ghostmap_path) mitgeben -> KI nennt Bewegungsartefakte/Retusche-Stellen."""
    img = to_uint8(result_bgr)
    h, w = img.shape[:2]
    if max(h, w) > 1024:
        f = 1024 / max(h, w)
        img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    b64 = base64.b64encode(buf.tobytes()).decode()
    has_ghost = bool(ghostmap_path and os.path.exists(ghostmap_path))
    prompt = ("Du beurteilst ein fertig gestacktes Foto und empfiehlst TREUE, nicht-generative "
              "Nachbearbeitung (es werden keine Inhalte erfunden). Wie viel Schärfen, Klarheit "
              "(Mikrokontrast) und Entrauschen ist sinnvoll, ohne dass es künstlich/überzogen "
              "wirkt? Werte 0-50. Bei rauschfreiem, schon scharfem Bild ruhig niedrig. ")
    if has_ghost:
        prompt += ("Ich zeige dir zusätzlich eine GEISTER-KARTE: helle Bereiche = Bewegungs-/"
                   "Stacking-Artefakte (Ghosting). Nenne in 'ghost_advice' kurz und konkret, WO "
                   "(z. B. linker Flügel, untere Bildmitte) retuschiert werden sollte, oder "
                   "schreibe 'keine auffälligen Artefakte'. ")
    prompt += ('Antworte NUR als JSON: {"sharpen":0-50,"sharpen_radius":0.5-3,'
               '"clarity":0-50,"denoise":0-50,"rationale":"kurz"'
               + (',"ghost_advice":"kurz"' if has_ghost else '') + '}')
    content = [{"type": "text", "text": prompt},
               {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
    if has_ghost:
        content.append({"type": "text", "text": "Geister-Karte (helle Bereiche = Artefakte):"})
        content.append({"type": "image_url", "image_url": {"url": _encode_jpeg_dataurl(ghostmap_path)}})
    messages = [{"role": "user", "content": content}]
    out = {"sharpen": 12.0, "sharpen_radius": 1.0, "clarity": 8.0, "denoise": 0.0,
           "rationale": "(Standard)"}
    try:
        txt = _vlm_chat(endpoint, model, messages, max_tokens=300, api_key=api_key)
        s, e = txt.find("{"), txt.rfind("}")
        if s >= 0 and e > s:
            out.update(json.loads(txt[s:e + 1]))
    except Exception as ex:
        out["rationale"] = f"KI-Anfrage fehlgeschlagen: {ex}"
    return out


def ai_astro_stretch_params(view_bgr, endpoint, model, api_key=None):
    """KI beurteilt das (vor-gestreckte) Astro-Bild und schlägt Aufhellung vor — TREU.
    Wichtig: der helle Kern/Sterne sollen NICHT weiter aufgehellt werden, nur das schwache
    Signal (Nebel/Hintergrund). Gibt {strength, saturation, protect_core, rationale}."""
    img = np.clip(view_bgr * 255, 0, 255).astype(np.uint8) if view_bgr.dtype != np.uint8 else view_bgr
    h, w = img.shape[:2]
    if max(h, w) > 1024:
        f = 1024 / max(h, w)
        img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    b64 = base64.b64encode(buf.tobytes()).decode()
    prompt = ("Du beurteilst ein gestapeltes Astrofoto (Deep-Sky, Farbkamera). Beurteile Aufhellung "
              "UND Farbe. WICHTIG: der helle Kern und helle Sterne duerfen NICHT weiter aufgehellt "
              "werden (kein Ausbleichen) — nur das schwache Signal anheben. "
              "Hat das Bild einen Farbstich (z. B. rot/gruen durch Lichtverschmutzung/OSC) oder ist "
              "der Hintergrund schon neutral? color 0.0-1.0 = wie stark farb-kalibriert werden soll "
              "(0=Farben sind ok, 1=starker Stich, voll neutralisieren). "
              "strength 5-30 (hoeher=heller, hebt Schwaches), saturation 1.0-1.6 (Farb-Saettigung), "
              "protect_core true/false (Kern-Schutz, meist true). "
              'Antworte NUR als JSON: {"strength":14,"saturation":1.3,"color":1.0,'
              '"protect_core":true,"rationale":"kurz"}')
    messages = [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}]
    out = {"strength": 14.0, "saturation": 1.3, "color": 1.0, "protect_core": True,
           "rationale": "(Standard)"}
    txt = _vlm_chat(endpoint, model, messages, max_tokens=250, api_key=api_key)
    s, e = txt.find("{"), txt.rfind("}")
    if s >= 0 and e > s:
        try:
            out.update(json.loads(txt[s:e + 1]))
        except Exception:
            pass
    # Zurückhaltend deckeln — kein Neon-Comic. Strength bis 12, Sättigung bis 1.25.
    out["strength"] = float(max(3.0, min(12.0, out.get("strength", 6.0))))
    out["saturation"] = float(max(1.0, min(1.25, out.get("saturation", 1.05))))
    out["color"] = float(max(0.0, min(1.0, out.get("color", 1.0))))
    out["protect_core"] = bool(out.get("protect_core", True))
    return out


def apply_ai_enhance(result, args, ghostmap_path=None):
    """Treuer Feinschliff (Entrauschen -> Klarheit -> Schärfen). Mit KI falls Server da,
    sonst fester schonender Standard — funktioniert also auch ganz ohne KI.
    ghostmap_path: optionale Geister-Karte -> KI nennt Bewegungsartefakte/Retusche-Stellen."""
    import stacker
    if getattr(args, "vlm_endpoint", None):
        p = ai_enhance_params(result, args.vlm_endpoint, args.vlm_model,
                              getattr(args, 'vlm_key', None), ghostmap_path=ghostmap_path)
    else:
        p = {"sharpen": 12.0, "sharpen_radius": 1.0, "clarity": 8.0, "denoise": 0.0,
             "rationale": "fester Standard (ohne KI)"}
    print(f"  Feinschliff (treu): schärfen={p.get('sharpen')} klarheit={p.get('clarity')} "
          f"entrauschen={p.get('denoise')} — {p.get('rationale', '')}")
    if p.get("ghost_advice"):
        print(f"  KI-Retusche-Hinweis (Ghosting): {p['ghost_advice']}")
    result = stacker.denoise(result, float(p.get("denoise", 0)))
    result = stacker.local_contrast(result, float(p.get("clarity", 0)))
    result = stacker.unsharp_mask(result, float(p.get("sharpen", 0)),
                                  float(p.get("sharpen_radius", 1.0)))
    return result


# Ziel: (Langseite px [0=Originalgröße], Ausgabe-Schärfung %)
EXPORT_TARGETS = {
    "instagram": (1080, 80), "whatsapp": (1600, 70), "web": (2048, 60),
    "4k": (3840, 45), "print": (0, 30),
}


def export_targets(stack_dir, export_dir, targets, only=None):
    """Pro Ziel ein skaliertes + ausgabe-geschärftes Bild schreiben (für Insta/WhatsApp/…).
    „print" bleibt verlustarm: volle Auflösung, 16-bit-TIFF, mildere Schärfung.
    only=<Dateiname> exportiert NUR diese eine Datei (sonst alle Bilder im stack_dir)."""
    import stacker
    if not os.path.isdir(stack_dir):
        return
    # `targets` kommt aus argparse schon als Liste. Wird versehentlich die Zeichenkette
    # "instagram,web" uebergeben, iterierte die Schleife unten ueber BUCHSTABEN, faende kein
    # bekanntes Ziel und schriebe wortlos nichts — ein stilles Nichts statt eines Fehlers.
    if isinstance(targets, str):
        targets = [x.strip().lower() for x in targets.split(",") if x.strip()]
    os.makedirs(export_dir, exist_ok=True)
    files = [only] if only else os.listdir(stack_dir)
    for f in files:
        if os.path.splitext(f)[1].lower() not in (".tif", ".tiff", ".png", ".jpg", ".jpeg"):
            continue
        src = imread(os.path.join(stack_dir, f), cv2.IMREAD_UNCHANGED)
        if src is None:
            continue
        base = os.path.splitext(f)[0]
        for t in targets:
            if t not in EXPORT_TARGETS:
                continue
            longside, sharp = EXPORT_TARGETS[t]
            if t == "print":
                # Verlustarm: Originaltiefe (16-bit falls vorhanden) behalten, sanfte Schärfung
                out = stacker.unsharp_mask(src, min(sharp, 12), 1.0)
                p = os.path.join(export_dir, f"{base}_print.tif")
                imwrite(p, out, [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
                continue
            img = src
            if img.dtype != np.uint8:
                img = (img / 256).astype(np.uint8) if img.max() > 255 else img.astype(np.uint8)
            out = img
            h, w = img.shape[:2]
            if longside and max(h, w) > longside:
                s = longside / max(h, w)
                out = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
            out = stacker.unsharp_mask(out, sharp, 0.8)  # Ausgabe-Schärfung
            p = os.path.join(export_dir, f"{base}_{t}.jpg")
            imwrite(p, out, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
            print(f"  Export [{t}]: {p}")


def run_own_engine(selected_dir, work_dir, args):
    """Eigene Engine (stacker.py) — ohne ShineStacker: ausrichten -> Laplace-Stack -> schreiben."""
    import stacker
    paths = list_images(selected_dir)
    if args.reverse:
        paths = paths[::-1]
    # Speicherbedarf schätzen -> bei großen Stacks gebündelt streamen.
    # Erstes LESBARES Bild als Stichprobe (korrupte/nicht dekodierbare überspringen).
    sample = None
    for p in paths:
        sample = imread(p, cv2.IMREAD_UNCHANGED)
        if sample is not None:
            break
    if sample is None:
        print("  Kein lesbares Bild im Stack — abgebrochen.", file=sys.stderr)
        return None
    per = sample.shape[0] * sample.shape[1] * (sample.shape[2] if sample.ndim == 3 else 1) * sample.itemsize
    budget = int(getattr(args, "ram_budget_gb", 3) * (1024 ** 3))
    gm_path = None  # Geister-Karte (für Anzeige + KI-Retusche-Hinweis)

    # Ausrichtungs-Modus: 'subject' (auf Motiv) wenn explizit gewählt ODER in der Automatik ein
    # deutlich bewegtes Motiv erkannt wird (Wind-Schwanken). Sonst normale (rigide/Perspektive).
    if getattr(args, "moving_subject", False):
        align_mode = "subject"
    elif getattr(args, "align_sequential", False):
        align_mode = "sequential"
    else:
        align_mode = args.transform
    if align_mode not in ("subject", "sequential") and getattr(args, "auto", False) and not args.no_align:
        span = stacker.subject_motion_span(paths)        # 0..1 (Anteil der Bildbreite)
        if span is not None and span > 0.02:             # >2 % der Bildbreite = bewegtes Motiv
            align_mode = "subject"
            print(f"  🌬️  Bewegtes Motiv erkannt (Motiv wandert ~{span*100:.0f}% der Bildbreite).")
            print("      → Richte auf das MOTIV aus statt aufs ganze Bild und verwerfe zu weit "
                  "verschobene Aufnahmen. Tipp für perfekte Ergebnisse: Stativ + windstill.")
    args._subject_aligned = (align_mode == "subject")    # nach Auto-Erkennung setzen
    need = int(per * len(paths) * 2.5)  # Frames + Pyramiden grob
    if need > budget and len(paths) > 4:
        chunk = max(3, budget // int(per * 3))
        print(f"  Großer Stack ({need // 1024**2} MB geschätzt) -> gebündelt (je {chunk} Frames)")
        pv_path = os.path.join(work_dir, "_live_preview.jpg")

        def _macro_preview(img, k):
            try:
                m = float(img.max()) or 1.0
                small = cv2.resize(img / m, (0, 0), fx=0.4, fy=0.4)
                imwrite(pv_path, np.clip(small * 255, 0, 255).astype(np.uint8),
                            [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                print(f"PREVIEW:{pv_path}"); sys.stdout.flush()
            except Exception:
                pass
        result = stacker.focus_stack_streamed(paths, align_mode=align_mode,
                                              detector=args.detector, chunk=chunk,
                                              do_align=not args.no_align,
                                              method=getattr(args, "focus_method", "pyramid"),
                                              tree=(getattr(args, "merge", "flat") == "tree"),
                                              preview_cb=_macro_preview)
        imgs = None  # nicht alle im RAM
        # Geister-Karte speicherschonend (ein Frame nach dem anderen) — auch für großen Stack
        if len(paths) >= 3:
            try:
                dmap = stacker.disagreement_map_streamed(
                    paths, align_mode=align_mode, detector=args.detector,
                    do_align=not args.no_align, log=(print if getattr(args, "ghost_map", False)
                                                     else (lambda *a: None)))
                if dmap is not None:
                    gm_path = os.path.join(work_dir, "ghostmap.jpg")
                    imwrite(gm_path, stacker.ghost_overlay_from_map(result, dmap),
                                [int(cv2.IMWRITE_JPEG_QUALITY), 90])
                    if getattr(args, "ghost_map", False):
                        print(f"  Geister-Karte: {gm_path}")
            except Exception as e:
                print(f"  (Geister-Karte im Großstack übersprungen: {e})", file=sys.stderr)
    else:
        print(f"  Lade {len(paths)} Frames …")
        imgs = [imread(p, cv2.IMREAD_UNCHANGED) for p in paths]
        imgs = [im for im in imgs if im is not None]
        if len({im.shape for im in imgs}) > 1:
            h, w = imgs[len(imgs) // 2].shape[:2]
            imgs = [cv2.resize(im, (w, h)) if im.shape[:2] != (h, w) else im for im in imgs]
        if not args.no_align:
            print("  Ausrichten …")
            if getattr(args, "focus_breathing", False):   # F2: Focus-Breathing (geglätteter Scale-Verlauf)
                imgs = stacker.align_images_breathing(imgs, detector=args.detector, log=lambda *a: None)
            imgs = stacker.align_images(imgs, mode=align_mode, detector=args.detector)
            imgs = stacker.crop_to_overlap(imgs)        # schwarze Warp-Ränder/Striche entfernen
        _fm = getattr(args, "focus_method", "pyramid")
        _frad = getattr(args, "focus_radius", -1.0)
        _fsm = getattr(args, "focus_smoothing", -1.0)
        _reg = getattr(args, "focus_regularize", False)
        _dm_kw = {} if _frad < 0 else {"radius": _frad}
        if _fsm >= 0:
            _dm_kw["smoothing"] = _fsm
        if _reg:                                          # F4: kantenerhaltende Tiefenkarten-Regularisierung
            _dm_kw["regularize"] = True
        _avg_kw = {} if _frad < 0 else {"radius": int(round(_frad))}
        if _fsm >= 0:
            _avg_kw["smoothing"] = _fsm
        _merge1 = {"depthmap": lambda g: stacker.focus_stack_depthmap(g, log=lambda *a: None, **_dm_kw),
                   "average": lambda g: stacker.focus_stack_average(g, log=lambda *a: None, **_avg_kw),
                   "halofix": lambda g: stacker.focus_stack_halofix(g, log=lambda *a: None),
                   "pyramid-consistent": lambda g: stacker.focus_stack_pyramid_consistent(g, log=lambda *a: None),
                   "wavelet": lambda g: stacker.focus_stack_wavelet(g, log=lambda *a: None)}.get(
            _fm, lambda g: stacker.focus_stack(g, deghost=getattr(args, "deghost", False),
                                               log=lambda *a: None))
        if getattr(args, "merge", "flat") == "tree":
            print(f"  Verschmelzen (Baum-Merge, {_fm}) …")
            result = stacker.merge_tree(imgs, _merge1)
        else:
            print(f"  Verschmelzen ({_fm}) …")
            result = _merge1(imgs)
        # Komplementaeres Verfahren als zweite Verschmelzung — Pinselquelle fuer die Retusche.
        # Der Profi-Griff bei Zerene/Helicon: die Tiefenkarten-Variante haelt Farben und glatte
        # Flaechen sauber, die Pyramide holt Detail an Haaren/Borsten. Man nimmt eine als Basis
        # und pinselt die Staerken der anderen hinein. Wird HIER gerechnet, nicht beim Oeffnen
        # des Retusche-Dialogs: bei 24 MP x 16 Frames dauert eine Verschmelzung ~30 s, das wuerde
        # die Oberflaeche einfrieren.
        if getattr(args, "alt_merge", False) and len(imgs) >= 2:
            _alt_name = "depthmap" if _fm in ("pyramid", "pyramid-consistent", "wavelet") else "pyramid-consistent"
            try:
                print(f"  Zweite Verschmelzung fuer die Retusche ({_alt_name}) …")
                _alt = (stacker.focus_stack_depthmap(imgs, log=lambda *a: None, **_dm_kw)
                        if _alt_name == "depthmap"
                        else stacker.focus_stack_pyramid_consistent(imgs, log=lambda *a: None))
                _alt_path = os.path.join(work_dir, f"altmerge_{_alt_name}.tif")
                if imwrite(_alt_path, to_uint8(_alt) if _alt.dtype != np.uint8 else _alt):
                    print(f"  Retusche-Quelle: {_alt_path}")
                else:
                    print("  (zweite Verschmelzung konnte nicht geschrieben werden)", file=sys.stderr)
            except Exception as e:
                print(f"  (zweite Verschmelzung uebersprungen: {e})", file=sys.stderr)

        # Slabbing: Teilverschmelzungen ueber Gruppen benachbarter Aufnahmen, als Pinselquellen.
        # BEWUSST ohne Aenderung am Endergebnis: gemessen an einem synthetischen Fall mit
        # transparentem Vordergrund macht Gruppieren beim automatischen Verschmelzen keinen
        # Unterschied (flach 59.6, Baum 58.7, Slabs zu 3/4/6: 59.0/58.9/59.1 bei Soll 60.0 —
        # flach war sogar minimal am besten). Der Nutzen von Slabbing liegt darin, die
        # Teilergebnisse EINZELN zum Uebermalen zu haben, nicht im Zusammenrechnen.
        _slab = int(getattr(args, "slabs", 0) or 0)
        if _slab >= 2 and len(imgs) > _slab:
            try:
                gruppen = [imgs[i:i + _slab] for i in range(0, len(imgs), _slab)]
                print(f"  Slabs: {len(gruppen)} Gruppen zu je bis zu {_slab} Aufnahmen …")
                for gi, gruppe in enumerate(gruppen, 1):
                    if len(gruppe) < 2:
                        continue
                    von = (gi - 1) * _slab + 1
                    bis = von + len(gruppe) - 1
                    sl = _merge1(gruppe)
                    sp = os.path.join(work_dir, f"altmerge_slab{gi:02d}_{von:02d}-{bis:02d}.tif")
                    if imwrite(sp, to_uint8(sl) if sl.dtype != np.uint8 else sl):
                        print(f"    Slab {gi} (Aufnahmen {von}-{bis}): {sp}")
            except Exception as e:
                print(f"  (Slabs uebersprungen: {e})", file=sys.stderr)

        if getattr(args, "ghost_map", False) and len(imgs) >= 3:
            gm = stacker.ghost_overlay(result, imgs)
            gm_path = os.path.join(work_dir, "ghostmap.jpg")
            imwrite(gm_path, gm, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
            print(f"  Geister-Karte: {gm_path}")
        elif len(imgs) >= 3:
            # Geister-Karte intern erzeugen (für KI-Retusche-Hinweis), auch ohne --ghost-map
            try:
                gm = stacker.ghost_overlay(result, imgs)
                gm_path = os.path.join(work_dir, "ghostmap.jpg")
                imwrite(gm_path, gm, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
            except Exception:
                gm_path = None
    if getattr(args, "denoise", 0) and args.denoise > 0:
        result = stacker.denoise(result, args.denoise)
    # Bei aktivem KI-Feinschliff schärft apply_ai_enhance selbst — args.sharpen zusätzlich
    # anzuwenden hieße doppeltes Schärfen (gleiches Prinzip wie beim Lucky-Imaging-Fix).
    if args.sharpen > 0 and not getattr(args, "ai_enhance", False):
        result = stacker.unsharp_mask(result, args.sharpen, args.sharpen_radius)
    if getattr(args, "ai_enhance", False):
        result = apply_ai_enhance(result, args, ghostmap_path=gm_path)

    stack_dir = os.path.join(work_dir, "stack")
    if os.path.isdir(stack_dir):
        shutil.rmtree(stack_dir)
    os.makedirs(stack_dir)
    if getattr(args, "autocrop", True):
        # Ausrichtungs-Ränder (schwarz, durch Versatz beim Alignment) automatisch wegschneiden —
        # gleiche „größtes randvolles Rechteck"-Logik wie beim Panorama.
        import mosaic
        cropped = mosaic._autocrop(result)
        if cropped.shape != result.shape:
            print(f"  Auto-Zuschnitt: {result.shape[1]}x{result.shape[0]} → {cropped.shape[1]}x{cropped.shape[0]} "
                  f"(Ausrichtungs-Ränder entfernt)")
        result = cropped
    result = _maybe_upscale(result, args)
    base = os.path.splitext(os.path.basename(paths[0]))[0]
    ext = ".tif" if result.dtype == np.uint16 else ".jpg"
    out = os.path.join(stack_dir, f"{args.prefix}{base}_stk{ext}")
    if ext == ".jpg":
        imwrite(out, result, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    else:
        imwrite(out, result, [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
    print(f"  geschrieben: {out}")

    if getattr(args, "multilayer", False):
        ml_dir = os.path.join(work_dir, "multilayer")
        os.makedirs(ml_dir, exist_ok=True)
        # Photoshop-Ebenen-TIFF: Ergebnis oben + jedes ausgerichtete Foto als Layer
        named = [("Stack (Ergebnis)", result)]
        if imgs is not None:
            named += [(f"Foto {i + 1}", im) for i, im in enumerate(imgs)]
        else:
            print("  (Ebenen-Datei: bei sehr großen Stacks nur das Ergebnis als Ebene)")
        out_ml = os.path.join(ml_dir, f"{args.prefix}{base}_stk.tif")
        try:
            stacker.write_layered_tiff(out_ml, named, flat_bgr=result)
            print(f"  Photoshop-Ebenen-Datei: {out_ml}")
        except Exception as e:
            print(f"  Mehrschicht-Datei fehlgeschlagen ({e})", file=sys.stderr)

    if getattr(args, "web_jpg", False):
        export_web_jpg(stack_dir, os.path.join(work_dir, "export"))
    if getattr(args, "export", None):
        export_targets(stack_dir, os.path.join(work_dir, "export"), args.export)
    return stack_dir


def _pixelmath_lauf(args):
    """`--pixelmath` ausfuehren: Bilder laden, Formel anwenden, Ergebnis schreiben.

    PixelMath gab es bisher nur in der Oberflaeche. Damit war es weder skriptbar noch in der
    Stapelverarbeitung erreichbar, und das Regelwerk konnte keinen Ausdruck empfehlen — ein
    Universalwerkzeug hinter einer Schaltflaeche.
    """
    import pixelmath

    ausdruck = str(args.pixelmath)
    try:
        ausdruck, beschreibung = pixelmath.rezept(ausdruck)
        print("  Rezept %r: %s" % (args.pixelmath, beschreibung))
    except ValueError:
        beschreibung = None          # kein Rezeptname -> als Ausdruck nehmen
    print("  Formel: %s" % ausdruck)

    # `--input` ist EINE Zeichenkette, keine Liste. Ohne diese Zeile iteriert die Schleife
    # ueber die BUCHSTABEN des Pfades — derselbe Fehler wie einst in `export_targets`, wo eine
    # Zeichenkette statt einer Liste ein stilles Nichts ergab. Hier faellt er wenigstens auf
    # ("mehr als 26 Bilder"), aber richtig ist er deshalb nicht.
    eingaben = args.input if isinstance(args.input, (list, tuple)) else [args.input]
    quellen = []
    for eintrag in (eingaben or []):
        if os.path.isdir(eintrag):
            quellen += sorted(os.path.join(eintrag, n) for n in os.listdir(eintrag)
                              if os.path.splitext(n)[1].lower() in
                              (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".fit", ".fits"))
        else:
            quellen.append(eintrag)
    if not quellen:
        raise ForgePixFehler("PixelMath: keine Eingabebilder. --input erwartet Dateien "
                             "oder einen Ordner.")

    if args.pixelmath_namen:
        namen = [n.strip() for n in str(args.pixelmath_namen).split(",") if n.strip()]
        if len(namen) != len(quellen):
            raise ForgePixFehler("PixelMath: %d Namen fuer %d Bilder — das passt nicht "
                                 "zusammen." % (len(namen), len(quellen)))
    else:
        if len(quellen) > 26:
            raise ForgePixFehler("PixelMath: mehr als 26 Bilder brauchen eigene Namen "
                                 "(--pixelmath-namen).")
        namen = [chr(ord("A") + i) for i in range(len(quellen))]

    import astro as _astro
    bilder = {}
    for name, pfad in zip(namen, quellen):
        bild = _astro._read_float(pfad)
        if bild is None or getattr(bild, "size", 0) == 0:
            raise ForgePixFehler("PixelMath: %s laesst sich nicht lesen." % pfad)
        bilder[name] = bild
        print("    %s = %s  %s" % (name, os.path.basename(pfad), bild.shape))

    ergebnis = pixelmath.evaluate(ausdruck, bilder)

    ziel = args.pixelmath_out or os.path.join(os.path.dirname(quellen[0]) or ".",
                                              "pixelmath.tif")
    aus = np.clip(np.asarray(ergebnis, np.float32), 0.0, 1.0)
    imwrite(ziel, (aus * 65535.0).astype(np.uint16))
    print("  geschrieben: %s  (%dx%d)" % (ziel, aus.shape[1], aus.shape[0]))
    print("RESULT:%s" % ziel)
    return 0


def main():
    # Als Allererstes: UTF-8-Ausgabe erzwingen. Sonst stirbt unter Windows schon
    # `--help` an einem „σ" im Hilfetext (Locale-Codepage cp1252 kann es nicht).
    force_utf8_stdio()
    ap = argparse.ArgumentParser(description="ForgePix — Fokus-Stacking (eigene Engine)")
    # NICHT required: sonst laesst sich keine der reinen Auflistungen aufrufen. `--filter-liste`
    # stand in der Hilfe ("Liste aller Schluessel: --filter-liste") und scheiterte trotzdem
    # immer an "the following arguments are required: --input" — eine Option, die es nur auf
    # dem Papier gab. Gefordert wird --input weiter unten, sobald wirklich gerechnet wird.
    ap.add_argument("--input", help="Ordner mit den Aufnahmen")
    ap.add_argument("--work", help="Arbeits-/Projektordner (Default: <input>/../stack_work)")
    ap.add_argument("--dip-ratio", type=float, default=0.4,
                    help="Inneren Frame verwerfen, wenn peak < ratio*min(Nachbarn) (Default 0.4)")
    ap.add_argument("--abs-min", type=float, default=15.0,
                    help="Frame verwerfen, wenn peak < abs-min (strukturlos, Default 15)")
    ap.add_argument("--dedup", action="store_true",
                    help="Near-Duplicate-Culling aktivieren (VORSICHT bei Stacks)")
    ap.add_argument("--dup-thresh", type=float, default=0.004,
                    help="Near-Duplicate-Schwelle (kleiner = strenger, Default 0.004)")
    ap.add_argument("--reject-blurry", action="store_true",
                    help="Verwackelte/global unscharfe Frames automatisch aussortieren")
    ap.add_argument("--blurry-rel", type=float, default=0.45,
                    help="Verwackelt-Schwelle: Frame raus, wenn schärfste Kachel < rel*Serien-Median (Default 0.45)")
    ap.add_argument("--max-side", type=int, default=1600,
                    help="Analyse-Downscale Langseite px (Default 1600)")
    ap.add_argument("--prefix", default="stack_", help="Output-Prefix")
    # --- eigene Stacking-Engine ---
    ap.add_argument("--ram-budget-gb", type=float, default=3.0,
                    help="RAM-Budget für Frames; darüber wird gebündelt gestreamt (Default 3)")
    # --- Astro-Modus (Sterne) ---
    ap.add_argument("--astro", action="store_true",
                    help="Astro-Stacking statt Fokus-Stacking (Sterne: Rauschen mitteln)")
    ap.add_argument("--mosaic", action="store_true",
                    help="Hybrid: überlappende Kacheln zu einem Mosaik zusammensetzen (Mond/Sonne)")
    ap.add_argument("--mosaic-mode", choices=["panorama", "scans"], default="panorama",
                    help="Mosaik-Modus (panorama=mit Rotation, scans=planar)")
    ap.add_argument("--hybrid-fa", action="store_true",
                    help="Hybrid: Fokus+Astro — je Fokus-Position Shots astro-stacken (Rauschen), "
                         "dann fokus-stacken (Schärfentiefe)")
    ap.add_argument("--hybrid-group", type=int, default=5,
                    help="Fokus+Astro: Shots je Position, falls keine Unterordner vorhanden")
    ap.add_argument("--lucky", action="store_true",
                    help="Lucky-Imaging: Sonne/Mond/Planeten aus einem VIDEO stapeln — die "
                         "schärfsten Frames auswählen, ausrichten, mitteln, schärfen (AutoStakkert-Prinzip)")
    ap.add_argument("--lucky-keep", type=float, default=30,
                    help="Anteil der schärfsten Frames in %% (Standard 30)")
    ap.add_argument("--lucky-sharpen", type=float, default=60,
                    help="Nachschärfen des Lucky-Ergebnisses in %% (0 = aus)")
    ap.add_argument("--lucky-drizzle", type=float, choices=[1.0, 1.5, 3.0], default=1.0,
                    help="Lucky: Drizzle/Super-Resolution (1.5×/3×) — Sub-Pixel-Jitter füllt ein feineres "
                         "Gitter (AutoStakkert-Prinzip). Braucht echten Jitter (statisches Stativ)")
    ap.add_argument("--lucky-refine", type=int, default=0,
                    help="Lucky: zusätzliche MAP-Pässe gegen das geschärfte Ergebnis (iterative Referenz) — 0/1")
    ap.add_argument("--lucky-adaptive-ap", action="store_true",
                    help="Lucky: adaptive Alignment-Punkt-Dichte/-Größe (mehr/feinere APs in Detailzonen)")
    ap.add_argument("--hdr", action="store_true",
                    help="HDR aus Belichtungsreihen (AEB) per Exposure Fusion (Mertens) — "
                         "durchgezeichnete Lichter + Schatten. NICHT Fokus-Stacking!")
    ap.add_argument("--hdr-bracket", type=int, default=0,
                    help="Feste Gruppengröße der Belichtungsreihe (z. B. 3); 0 = automatisch erkennen")
    ap.add_argument("--hdr-look", choices=["kamera", "neutral", "natural", "vivid", "dramatic"],
                    default="kamera",
                    help="Tonlook fürs HDR: kamera=Helligkeit und Tonkurve wie das Kamerabild der "
                         "normalen Belichtung (Standard), neutral=aus, natural=dezenter Pop, "
                         "vivid=kräftig, dramatic=starker lokaler Kontrast")
    ap.add_argument("--hdr-deghost", choices=["off", "auto", "aggressive"], default="off",
                    help="HDR-Deghosting: in Bewegungszonen (Blätter/Personen/Autos) nur das "
                         "best-belichtete Referenzbild statt der Fusion — gegen Doppelbilder")
    ap.add_argument("--hdr-method", choices=["fusion", "radiance"], default="fusion",
                    help="fusion=Exposure Fusion (Standard, halo-frei); radiance=Radiance-Map + "
                         "Tonemapping (dramatischer lokaler Kontrast)")
    ap.add_argument("--hdr-deghost-flow", action="store_true",
                    help="HDR-Deghosting per Optical-Flow (Belichtungen aufeinander warpen statt nur "
                         "maskieren — HDR-Vorteil bleibt in Bewegungszonen erhalten)")
    ap.add_argument("--hdr-tonemap", choices=["reinhard", "mantiuk", "drago", "local"], default="reinhard",
                    help="Tonemapping-Operator für --hdr-method radiance")
    ap.add_argument("--longexp", action="store_true",
                    help="Langzeitbelichtung aus einer Serie (Wasser/Wolken/Lichtspuren) ohne ND-Filter")
    ap.add_argument("--longexp-gapfill", action="store_true",
                    help="Langzeit/Spuren: Lücken in Strichspuren ueberbruecken (gegen gestrichelte "
                         "Spuren durch Schreibpausen zwischen den Frames)")
    ap.add_argument("--longexp-sigma", action="store_true",
                    help="Langzeit (smooth/declutter): Sigma-Clipping statt rohem Mittel/Median — "
                         "verwirft Ausreisser (Voegel, Satelliten, Hotpixel, Funkeln) sauber")
    ap.add_argument("--longexp-freeze", type=float, default=None, metavar="ANTEIL",
                    help="Vordergrund einfrieren (Sequator-Stil): unterste ANTEIL (0..1) der "
                         "Bildhoehe scharf aus einem Einzelbild, nur der Himmel wird langzeitbelichtet")
    ap.add_argument("--longexp-freeze-auto", action="store_true",
                    help="Vordergrund einfrieren mit AUTOMATISCHER Himmel/Vordergrund-Trennung "
                         "(ueber die Sternbewegung) statt festem Hoehen-Anteil")
    ap.add_argument("--longexp-mode",
                    choices=["smooth", "trails", "comet", "declutter", "bright", "stars"],
                    default="smooth",
                    help="smooth=Mitteln (Wasser), trails=Aufhellen (Lichtspuren), "
                         "declutter=Median (Störer weg), bright=additiv (dunkel aufhellen)")
    ap.add_argument("--longexp-align", choices=["none", "shift", "feature", "perspective"], default="none",
                    help="Ausrichten: none=Stativ, shift=leichtes Verwackeln (Sterne), feature=Freihand "
                         "(Merkmale), perspective=Freihand mit Wasser/Wolken (empfohlen bei Verwackeln)")
    ap.add_argument("--longexp-strength", type=int, default=100,
                    help="Virtuelle Belichtungszeit 0–100 %% (gewichtetes Teil-Mitteln; "
                         "100=volle Glättung/Spuren, 0=Einzelbild eingefroren)")
    ap.add_argument("--astro-method", choices=["sigma", "winsor", "linearfit", "average", "median", "max"],
                    default="sigma", help="Astro-Stacking-Methode (Default sigma=Kappa-Sigma)")
    ap.add_argument("--astro-kappa", type=float, default=2.5, help="Kappa für Sigma-Clipping")
    ap.add_argument("--astro-local-norm", action="store_true",
                    help="Astro: lokale Normalisierung (örtlicher Hintergrundabgleich pro Frame VOR "
                         "der Rejection) — gegen Gradienten & Mehrfach-Sessions")
    ap.add_argument("--astro-stretch-mode", choices=["asinh", "mtf", "ghs", "ddp"], default="mtf",
                    help="Astro-Streckung: asinh (Standard), mtf (MTF/Histogramm, reversibel, "
                         "definierter Schwarzpunkt — PixInsight-AutoSTF-Stil), ghs "
                         "(Generalised Hyperbolic Stretch, voll parametrisch) oder ddp "
                         "(Digital Development nach Okano — hält Sterne klein)")
    ap.add_argument("--astro-ghs-d", type=float, default=2.5,
                    help="GHS-Intensität D (höher = aggressiver; nur bei --astro-stretch-mode ghs)")
    ap.add_argument("--astro-ghs-b", type=float, default=-0.5,
                    help="GHS-Charakter b (stärker negativ = härterer Knick; nur bei ghs)")
    ap.add_argument("--astro-ghs-sp", type=float, default=0.18,
                    help="GHS-Symmetriepunkt SP 0..1 (Pivot-Helligkeit; nur bei ghs)")
    ap.add_argument("--no-register", action="store_true", help="Astro: keine Stern-Ausrichtung")
    ap.add_argument("--aufnahme-server", metavar="[HOST:]PORT", default=None,
                    help="ForgePix als Aufnahme-Server am Teleskop starten (ohne Fenster; ein "
                         "anderes ForgePix oder Programm steuert ihn über HTTP). Nur HOST "
                         "127.0.0.1 ist ohne Token erlaubt; im Netz z. B. 0.0.0.0:11120 mit Token.")
    ap.add_argument("--server-token", default=None,
                    help="Zugangstoken für --aufnahme-server (mind. 12 Zeichen). Besser über die "
                         "Umgebungsvariable FORGEPIX_TOKEN, dann steht es nicht in der Prozessliste.")
    ap.add_argument("--server-ordner", default=None,
                    help="Ordner für die Aufnahmen des Servers (Standard: ./aufnahmen)")
    ap.add_argument("--astro-debayer", choices=["bilinear", "mhc"], default="bilinear",
                    help="Farbe aus Farbkamera-Rohdaten (FITS mit BAYERPAT): bilinear = weicher "
                         "und rauschärmer (Standard); mhc = schärfer, wie Siril (Malvar-He-Cutler, "
                         "mit sternschonender Hotpixel-Korrektur; erkennt sehr kleine, schwache "
                         "Sterne beim Ausrichten seltener)")
    ap.add_argument("--astro-align", choices=["shift", "rotate"], default="rotate",
                    help="Astro-Ausrichtung: rotate=Verschiebung+Drehung, auch Meridianumschlag (Standard); "
                         "shift=nur Verschiebung für Serien ohne Drehung")
    ap.add_argument("--filter", dest="aufnahmefilter", default="auto", metavar="FILTER",
                    help="Aufnahmefilter (bestimmt, welche Emissionslinien ueberhaupt ankommen "
                         "und wie stark entmischt wird). 'auto' liest das FITS-Feld FILTER aus. "
                         "Liste aller Schluessel: --filter-liste")
    ap.add_argument("--astro-pixelmath", metavar="AUSDRUCK|REZEPT",
                    help="Bildformel auf den LINEAREN Stapel anwenden, als letzter Schritt vor "
                         "Farbkalibrierung und Streckung. Das Stapelergebnis heisst A. "
                         "Beispiel: --astro-pixelmath scnr oder \"A - med(A)\". "
                         "Anders als --pixelmath (das allein laeuft) ist dies ein Schritt IM "
                         "Ablauf. Rezepte: --pixelmath-liste")
    ap.add_argument("--pixelmath", metavar="AUSDRUCK|REZEPT",
                    help="Bildformel auf die Eingabebilder anwenden, z. B. "
                         "\"A - med(A)\" oder ein Rezeptname wie scnr. Die Bilder heissen "
                         "A, B, C ... in der Reihenfolge von --input; mit --pixelmath-namen "
                         "lassen sich eigene Namen vergeben (Ha,OIII,SII). "
                         "Liste der Rezepte: --pixelmath-liste")
    ap.add_argument("--pixelmath-namen", metavar="NAME,NAME,...",
                    help="Namen fuer die Bilder in der Formel statt A, B, C.")
    ap.add_argument("--pixelmath-out", metavar="DATEI",
                    help="Wohin das Ergebnis geschrieben wird (Standard: pixelmath.tif neben "
                         "dem ersten Eingabebild).")
    ap.add_argument("--pixelmath-liste", action="store_true",
                    help="Die benannten Bildformeln auflisten und beenden.")
    ap.add_argument("--filter-liste", action="store_true",
                    help="Alle bekannten Aufnahmefilter auflisten und beenden")
    ap.add_argument("--unmix", type=float, default=None, metavar="FAKTOR",
                    help="Entmischung Ha/OIII von Hand setzen (0..0.5). Ohne Angabe nimmt "
                         "ForgePix den Startwert des gewaehlten Filters")
    # Vorgabe 1.0 = AN, ohne zusaetzliche Farbverstaerkung. Aus war die falsche Vorgabe:
    # eine kanalweise Streckung entsaettigt massiv, und die Funktion, die das behebt, lag
    # brach. An M51 gemessen, Farbspreizung der Sterne in einem Band unterhalb der Saettigung
    # (die hellsten Pixel sind geklippt und taugen dafuer nicht):
    #
    #     mit farberhaltender Streckung   25 und 22    (die beiden Fassungen, die Alfred gut fand)
    #     ohne                             8 und  8    ("alles weiss und unscharf")
    #
    # Dazu 50 % mehr Pixel ueber Helligkeit 200: kleinere farbige Sterne gegen groessere
    # weisse.
    #
    # Warum 1.8 und nicht 1.0: 1.0 erhaelt nur den Farbton und holte damit die Haelfte
    # zurueck (Sternfarbe 15). Mit 1.8 sind es 27 — knapp ueber dem Bezugsbild ohne
    # Dekonvolution (25), bei praktisch gleicher ausgebrannter Flaeche (0,12 gegen
    # 0,11 %). Am Bild geprueft: Sternfarben wie im Bezugsbild, nicht ueberzeichnet.
    ap.add_argument("--astro-color-stretch", type=float, default=1.8, metavar="SAETTIGUNG",
                    help="Farberhaltend strecken (Vorgabe 1.8, 0 = aus, 1.0 = Farbton "
                         "erhalten ohne Verstaerkung, hoeher = kraeftiger): nur die "
                         "Helligkeit laeuft durch die Kurve, die "
                         "Kanalverhaeltnisse bleiben. Gegen das Ausgewaschene einer kanalweisen "
                         "Streckung, bei der der staerkste Kanal durchschlaegt")
    ap.add_argument("--astro-starless-stretch", type=float, default=None, metavar="STERNSTAERKE",
                    help="Sterne vor dem Strecken entfernen, den Nebel strecken und die Sterne "
                         "dosiert zurueckholen (0=sternenlos, 0.8 empfohlen, 1=voll). Sonst "
                         "bestimmt immer ein STERN den Weisspunkt und der Nebel bleibt schwach")
    ap.add_argument("--astro-star-reduce", type=float, default=0.0, metavar="STAERKE",
                    help="Sterne verkleinern/abschwaechen (0=aus, 0.4-0.7 sinnvoll). Nach dem "
                         "Strecken dominieren helle Sterne oft den Nebel; morphologische Erosion "
                         "schrumpft Punktquellen, ausgedehnte Flaechen bleiben (wie StarShrink)")
    ap.add_argument("--astro-unclip-stars", action="store_true",
                    help="Ausgefressene Sternkerne entsaettigen: die Sternfarbe aus den intakten "
                         "Flanken zurueckholen, damit helle Sterne nicht als weisse Scheiben "
                         "dastehen (Siril: unclipstars/Desaturate Stars)")
    ap.add_argument("--astro-komet", action="store_true",
                    help="Kometen-Stacking: auf den KERN ausrichten statt auf die Sterne "
                         "(Siril: Kometen-Registrierung). Der Kern wird selbst gefunden — "
                         "Median der sternausgerichteten Frames abziehen, im Rest den hellsten "
                         "bewegten Fleck suchen, eine Gerade durch die Fundorte legen. Danach "
                         "sind die STERNE Streifen und der Komet scharf. Gemessen: "
                         "Spitzenhelligkeit des Kerns 3,8-fach")
    ap.add_argument("--astro-hintergrund-entrauschen", type=float, default=0.0, metavar="STAERKE",
                    help="Nach dem Strecken NUR im Hintergrund entrauschen (0=aus, 0.5-0.8 "
                         "sinnvoll) — kantenerhaltend, durch eine Hintergrundmaske. An echten "
                         "Daten: Himmelrauschen 0,0252 auf 0,0161, dabei bleibt die "
                         "Sternspitze bei 0,938 statt auf 0,919 zu fallen wie ohne Maske")
    ap.add_argument("--astro-nebelkontrast", type=float, default=0.0, metavar="STAERKE",
                    help="Lokalen Kontrast NUR im Nebel anheben (0=aus, 1.0-2.0 sinnvoll), "
                         "durch eine Nebelmaske. Ohne Maske verstaerkt derselbe Schritt vor "
                         "allem das Himmelsrauschen — gemessen 0,0252 auf 0,0640, mit Maske "
                         "bleibt es bei 0,0255")
    ap.add_argument("--astro-synthstar", action="store_true",
                    help="Sternformen neu setzen: Sterne messen, entfernen und als runde "
                         "Moffat-Profile mit demselben Fluss zurueckschreiben (Siril: synthstar). "
                         "Gegen Koma, Verkippung und Nachfuehrfehler — an echten Daten "
                         "(M27, 7 px Nachfuehrfehler) Exzentrizitaet 0,79 auf 0,39, also auf das "
                         "Niveau derselben Aufnahme OHNE Fehler (0,42). ACHTUNG: die Sternform "
                         "wird dabei erfunden, fuer Photometrie/Astrometrie unbrauchbar")
    ap.add_argument("--astro-unpurple", type=float, default=0.0, metavar="STAERKE",
                    help="Violettsaum um helle Sterne daempfen (0=aus, 1.0=voll). Die Optik "
                         "buendelt Blau und Rot in einer anderen Ebene als Gruen; behandelt wird "
                         "nur, wo BEIDE ueber Gruen liegen — roter Ha-Nebel bleibt unberuehrt "
                         "(Siril: unpurple)")
    ap.add_argument("--astro-ddp-schaerfe", type=float, default=0.0, metavar="STAERKE",
                    help="Unschaerfemaskierung innerhalb der DDP-Kurve (0=aus, 0.3-0.8 sinnvoll) "
                         "— nur bei --astro-stretch-mode ddp. Im Original gehört sie dazu, "
                         "weil die Kompression sonst flau wirkt")
    # --- klassische Werkzeuge (ohne KI) -----------------------------------------------
    ap.add_argument("--astro-periodisch", type=float, default=0.0, metavar="STAERKE",
                    help="Periodische Streifen ueber ein Fourier-Kerbfilter daempfen "
                         "(0=aus, 1=voll). Gegen Muster aus der Ausleseelektronik oder einer "
                         "periodisch schwankenden Nachfuehrung. An M51 mit aufgepraegten "
                         "Streifen gemessen: 85 %% weg, ein sauberes Bild bleibt unberuehrt.")
    ap.add_argument("--astro-larson", type=float, default=0.0, metavar="WINKEL",
                    help="Larson-Sekanina-Rotationsgradient in Grad (0=aus, 5-30 typisch). "
                         "Macht Kometenstrahlen und -schalen sichtbar. ACHTUNG: reines "
                         "Sichtbarmachen, die Helligkeiten danach sind keine Messgroesse mehr.")
    ap.add_argument("--astro-larson-zentrum", default=None, metavar="X,Y",
                    help="Kometenkern fuer --astro-larson. Ohne Angabe die hellste Stelle.")
    ap.add_argument("--superbias", nargs="+", default=None, metavar="BIAS",
                    help="Aus diesen Bias-Aufnahmen ein rauscharmes Modell bauen und als "
                         "Bias verwenden. Behaelt Sockel, Spalten- und Zeilenmuster, wirft das "
                         "Rauschen weg — gegen eine bekannte Wahrheit gemessen 5,5-fach "
                         "genauer als ein schlichter Median.")
    ap.add_argument("--blink", nargs="+", default=None, metavar="DATEI",
                    help="Aus diesen Aufnahmen ein Daumenkino (animiertes GIF) bauen, um "
                         "Wolken, Nachfuehrfehler und Spuren schnell zu finden. Laeuft ohne "
                         "Stapeln; --blink-out setzt den Zielpfad.")
    ap.add_argument("--blink-out", default="blink.gif", metavar="DATEI")
    ap.add_argument("--blink-ms", type=int, default=200, metavar="MS",
                    help="Anzeigedauer je Bild im Daumenkino (Vorgabe 200 ms)")
    ap.add_argument("--ki-experimentell", action="store_true",
                    help="Auch EXPERIMENTELLE eigene Modelle im Ablauf verwenden (Hintergrund, "
                         "Entrauschen, Schaerfen). Freigegebene Modelle laufen ohnehin "
                         "automatisch mit; experimentelle sind ungeprueft und bleiben ohne "
                         "diesen Schalter aus.")
    ap.add_argument("--ki-aus", action="store_true",
                    help="Eigene KI-Modelle nicht verwenden, auch keine freigegebenen.")
    ap.add_argument("--ki-staerke", type=float, default=0.5, metavar="0..1",
                    help="Wirkstaerke der eigenen KI-Modelle (Vorgabe 0.5).")
    ap.add_argument("--ki-geraet", default="auto", metavar="GERAET",
                    help="Rechenwerk fuer die eigenen Modelle: auto, cpu oder gpu.")
    ap.add_argument("--ki-modellordner", default=None, metavar="ORDNER",
                    help="Anderer Ordner mit Modellen als assets/models.")
    ap.add_argument("--dark-skalieren", action="store_true",
                    help="Master-Dark auf die Belichtungszeit/Temperatur der Lights umrechnen, wenn "
                         "sie nicht passt (Siril: calibrate -opt). Der Bias wird dabei NICHT "
                         "mitskaliert. Fuer IMX294 (ASI294MC Pro) raet der Hersteller davon ab")
    ap.add_argument("--astro-banding", type=float, default=0.0, metavar="STAERKE",
                    help="Zeilen-Banding je Sub entfernen (0=aus, 1.0=voll). Sensor-Ausleseversatz, "
                         "den Dark/Flat/Bias NICHT beseitigen — er ist je Aufnahme anders und "
                         "mittelt sich auch im Stack nicht weg (klassisch bei Canon-DSLRs)")
    ap.add_argument("--astro-banding-vertical", action="store_true",
                    help="Banding spaltenweise statt zeilenweise korrigieren")
    ap.add_argument("--astro-cosmetic", action="store_true",
                    help="Astro: Hot-/Cold-Pixel vor dem Stacken entfernen (kosmetische Korrektur)")
    ap.add_argument("--astro-drizzle", type=int, choices=[1, 2], default=1,
                    help="Astro-Ausgaberaster: 1 = Originalgröße (auch für CFA-Drizzle), 2 = doppelte Kantenlänge. Ohne --astro-drizzle-true wird nur interpoliert.")
    ap.add_argument("--astro-drizzle-true", action="store_true",
                    help="Native Quadrat-Drop-Rekonstruktion mit Gewichten und Abdeckungsmasken. "
                         "Bayer-Samples bleiben erhalten; für CFA zunächst --astro-drizzle 1 und gut geditherte Subs verwenden.")
    ap.add_argument("--astro-pixfrac", type=float, default=0.7,
                    help="Relative Drop-Kantenlänge für Drizzle: größer als 0 bis 1. Kleinere Drops benötigen mehr Ditherpositionen für vollständige Abdeckung.")
    ap.add_argument("--astro-pcc", action="store_true",
                    help="Breitband-Vorschau: nativer Stern-Weißabgleich mit lokalem Hintergrundabzug. "
                         "Nimmt die mittlere Sternfarbe als neutral an; keine Katalog-Farbkalibrierung.")
    ap.add_argument("--astro-tps", action="store_true",
                    help="TPS-Feinregistrierung: korrigiert nach der globalen Ausrichtung die lokale "
                         "Restverzeichnung (Feldkrümmung bei Weitwinkel/Refraktor) per Thin-Plate-Spline")
    # Vorgabe AN. Aus war die falsche Vorgabe: an denselben 203 M51-Aufnahmen gemessen,
    # jeweils am ROHEN Stapel (also vor jeder Nachbearbeitung):
    #
    #     ohne Gewichtung   Rauschen 0,00054   Signal/Rauschen 5,39   Gradient 7,9 %
    #     mit Gewichtung    Rauschen 0,00038   Signal/Rauschen 7,48   Gradient 6,8 %
    #
    # 30 % weniger Rauschen und 39 % mehr Signal/Rauschen, ohne eine einzige zusaetzliche
    # Aufnahme und ohne Nachteil (Sternbreite 1,98 gegen 1,99). Nach SNR zu gewichten ist die
    # statistisch optimale Art, Aufnahmen verschiedener Guete zu kombinieren; bei gleich guten
    # Aufnahmen sind alle Gewichte gleich und es aendert nichts.
    ap.add_argument("--astro-weight", action=argparse.BooleanOptionalAction, default=True,
                    help="Astro-Integration: Frames nach SNR gewichten (1/σ_bg²) — dünne/verrauschte "
                         "Subs zählen weniger (bessere Gesamt-SNR bei gemischter Transparenz). "
                         "Vorgabe an; --no-astro-weight schaltet ab")
    ap.add_argument("--astro-deconv-regularize", type=float, default=0.0,
                    help="Dekonvolution: TV-/Wavelet-Regularisierung pro Iteration (0=aus, ~0.01–0.1) "
                         "— dämpft Rausch-/Ring-Verstärkung")
    ap.add_argument("--astro-starless-classic", action="store_true",
                    help="Astro: zusätzlich ein klassisch sternloses Nebelbild erzeugen (morphologisch, "
                         "ohne StarNet) — für getrennte Nebel-Bearbeitung")
    ap.add_argument("--astro-pcc-backend",
                    choices=["auto", "lokal", "siril", "gaia", "lite"], default="auto",
                    help="Farbabgleich: auto/lite=nativer Stern-Weißabgleich ohne Netz oder "
                         "Fremdprogramme; lokal/gaia=Weißabgleich an Gaia-Sternpositionen mit "
                         "externem Solver (keine Katalog-Farbkalibrierung); "
                         "siril=ausdrücklich externe Siril-SPCC. Nur für die Vorschau mit --astro-pcc.")
    ap.add_argument("--gaia-feld-laden", default=None, metavar="RA,DEC[,RADIUS]",
                    help="Einmalig MIT Netz: dieses Himmelsfeld aus Gaia DR3 in den eigenen "
                         "lokalen Katalog aufnehmen (Grad; Radius standardmaessig 1.0). Danach "
                         "laeuft die Farbkalibrierung dort ohne Verbindung. Der Gaia-Katalog "
                         "selbst wird NICHT mitgeliefert — er hat Terabytes und eigene "
                         "Nutzungsbedingungen")
    ap.add_argument("--astro-oscsensor", default=None,
                    help="OSC-Sensorname EXAKT wie in Sirils SPCC-Liste (z. B. 'Sony IMX294') — "
                         "verbessert die Siril-SPCC-Genauigkeit. Optional.")
    ap.add_argument("--astro-narrowband", action="store_true",
                    help="Siril-SPCC im Schmalband-Modus (Dual-Band Ha/OIII). Standard aus, da die "
                         "Filter-Wellenlängen exakt stimmen müssen.")
    ap.add_argument("--astrometry-key", default=None,
                    help="Astrometry.net-API-Key (nova.astrometry.net) für blindes Online-Plate-Solving "
                         "im Gaia-PCC-Pfad, wenn kein Siril/lokaler Solver da ist. Alternativ Env-Var "
                         "ASTROMETRY_API_KEY. Wird nicht gespeichert/geloggt.")
    ap.add_argument("--astro-stretch", action=argparse.BooleanOptionalAction, default=True,
                    help="Astro: Anzeige-JPG strecken (Standard AN — sonst ist das JPG schwarz, weil "
                         "lineare Astro-Daten dunkel sind). --no-astro-stretch für rohes lineares JPG. "
                         "Das Ergebnis-TIFF bleibt immer linear.")
    ap.add_argument("--astro-bright", type=float, default=-1.0,
                    help="Astro-Aufhellung 5–30 (-1 = Auto/KI). Höher = schwaches Signal stärker anheben")
    ap.add_argument("--astro-saturation", type=float, default=-1.0,
                    help="Astro-Farbsättigung 1.0–1.6 (-1 = Auto/KI)")
    ap.add_argument("--astro-color", type=float, default=-1.0,
                    help="Astro-Farbkalibrierung 0.0–1.0 (-1 = Auto/KI). 0 = aus, 1 = voll neutralisieren")
    ap.add_argument("--dualband", action="store_true",
                    help="Dual-Band/Schmalband-Filter (Ha+OIII): KEINE Grün-Entfernung — OIII (teal) bleibt erhalten")
    ap.add_argument("--palette", choices=["hoo", "sho", "foraxx", "bicolor"], default="hoo",
                    help="Dual-Band-Palette: hoo (rot+teal, datentreu), sho (Hubble gold+blau, SII aus "
                         "Ha SYNTHETISIERT), foraxx (dynamisch: reines Ha rot, gemischt gold) oder "
                         "bicolor (Cannistra: synth. Grün aus Ha+OIII, natürlicher)")
    ap.add_argument("--bg-extract", action="store_true",
                    help="Astro: Hintergrund/Gradient entfernen (Lichtverschmutzung)")
    ap.add_argument("--astro-deconv", action="store_true",
                    help="Astro: Dekonvolution (Richardson-Lucy, PSF aus Sternen geschätzt) — schärft "
                         "Seeing/Optik-Verschmierung zurück, mit Stern-Schutz gegen Ringe")
    ap.add_argument("--astro-deconv-iter", type=int, default=15,
                    help="Dekonvolution: Anzahl Richardson-Lucy-Iterationen (mehr = schärfer, aber "
                         "mehr Rauschen/Ringe; 10–25 sinnvoll)")
    ap.add_argument("--astro-deconv-protect", type=float, default=0.85,
                    help="Dekonvolution: Stern-Schutz-Schwelle 0..1 (hellere Bereiche werden weich "
                         "geschützt; niedriger = mehr Schutz)")
    ap.add_argument("--astro-denoise", type=float, default=0.0,
                    help="Astro: Multi-Skalen-Wavelet-Rauschreduktion auf den LINEAREN Daten vor dem "
                         "Strecken (0=aus, 0.5–1.5 sinnvoll) — gegen Hintergrundrauschen, das der Stretch "
                         "sonst hochzieht")
    ap.add_argument("--fits-out", action="store_true",
                    help="Astro: Ergebnis zusätzlich als 32-bit-FITS speichern (PixInsight/Siril)")
    ap.add_argument("--no-astro-qc", action="store_true",
                    help="Astro: Sub-Bewertung/Aussortieren abschalten (alle Frames nehmen)")
    ap.add_argument("--bin", dest="astro_bin", type=int, choices=[1, 2, 3], default=1,
                    help="Astro: Software-Binning (2/3) — höheres SNR, rundere Sterne, halbe Auflösung")
    ap.add_argument("--also", nargs="*", default=None,
                    help="Astro: weitere Session-/Nacht-Ordner zum SELBEN Stack hinzufügen (mehr Integration)")
    ap.add_argument("--no-auto-calib", action="store_true",
                    help="Astro: Dark-/Flat-/Bias-Unterordner NICHT automatisch erkennen/anwenden")
    ap.add_argument("--astro-engine", choices=["own", "siril"], default="own",
                    help="Astro-Engine: own (eigene, Standard) oder siril (optional, falls installiert)")
    ap.add_argument("--astro-bg-backend", choices=["own", "graxpert"], default="own",
                    help="Hintergrund-/Gradienten-Entfernung: own (eigene RBF/DBE) oder graxpert "
                         "(GraXpert-KI, falls installiert — deutlich sauberer bei Gradienten/Glow).")
    ap.add_argument("--astro-graxpert-denoise", action=argparse.BooleanOptionalAction, default=True,
                    help="Bei --astro-bg-backend graxpert zusätzlich GraXpert-KI-Entrauschen (Standard AN; "
                         "--no-astro-graxpert-denoise zum Abschalten). Nutzt die GPU.")
    ap.add_argument("--graxpert-gpu", action=argparse.BooleanOptionalAction, default=True,
                    help="GraXpert mit GPU-Beschleunigung (Standard AN — CoreML auf Mac, CUDA auf dem Spark).")
    ap.add_argument("--graxpert-path", default=None,
                    help="Pfad zur GraXpert-CLI (sonst automatisch gesucht: /Applications/GraXpert.app …)")
    ap.add_argument("--siril-path", default=None,
                    help="Pfad zu siril-cli (sonst automatisch gesucht)")
    ap.add_argument("--siril-skript", metavar="NAME", default=None,
                    help="Eines von Sirils mitgelieferten Skripten laufen lassen (z. B. "
                         "OSC_Preprocessing): --input = Lights, --dark/--flat/--bias = Ordner. "
                         "Ergebnis unter --work (Default <input>/../siril_skript)")
    ap.add_argument("--siril-skripte-liste", action="store_true",
                    help="Sirils mitgelieferte Skripte mit den Ordnern auflisten, die sie brauchen")
    ap.add_argument("--dark", help="Astro: Master-Dark (Datei) oder Ordner mit Dark-Frames")
    ap.add_argument("--flat", help="Astro: Master-Flat (Datei) oder Ordner mit Flat-Frames")
    ap.add_argument("--bias", help="Astro: Master-Bias (Datei) oder Ordner mit Bias-Frames")
    ap.add_argument("--no-align", action="store_true", help="Frame-Ausrichtung überspringen")
    ap.add_argument("--transform", choices=["rigid", "homography"], default="rigid",
                    help="Ausrichtungs-Transform (rigid=Stativ/Makro, homography=Perspektive)")
    ap.add_argument("--moving-subject", action="store_true",
                    help="Auf das MOTIV ausrichten statt aufs ganze Bild — gegen Geister bei "
                         "bewegtem Motiv (Wind-Schwanken etc.); verschobene Frames werden verworfen")
    ap.add_argument("--focus-radius", type=float, default=-1.0,
                    help="Fokus (depthmap/average): Struktur-/Fenstergröße des Schärfemaßes "
                         "(Helicon-Radius; größer = ruhiger, weniger Feindetail). -1 = Standard")
    ap.add_argument("--focus-smoothing", type=float, default=-1.0,
                    help="Fokus (depthmap/average): Weichheit der Übergänge zwischen Quellbildern "
                         "(Helicon-Smoothing; Feathering gegen harte Nähte). -1/0 = aus")
    ap.add_argument("--focus-breathing", action="store_true",
                    help="Fokus: Focus-Breathing korrigieren (Vergroesserungsdrift ueber den Stack als "
                         "geglaetteter Scale-Verlauf) — gegen Stacking-Mush bei tiefen High-Mag-Stacks")
    ap.add_argument("--focus-regularize", action="store_true",
                    help="Fokus (depthmap): Tiefenkarte kantenerhaltend regularisieren (gegen Mottling)")
    ap.add_argument("--focus-method",
                    choices=["pyramid", "depthmap", "average", "halofix", "pyramid-consistent", "wavelet"],
                    default="pyramid",
                    help="Verschmelzungs-Methode: pyramid=Laplace-Pyramide (Standard, scharf, "
                         "gut für feine/weiche Strukturen wie Blüten); depthmap=Tiefenkarten-Auswahl "
                         "(für harte Tiefenkanten: Insekten, Münzen, Platinen); halofix=Dual-Output-"
                         "Halo-Retusche (DMap-Basis + PMax-Detail, Schärfe ohne Halos); "
                         "wavelet=à-trous-Detailfusion")
    ap.add_argument("--align-sequential", action="store_true",
                    help="Paarweise/sequenzielle Ausrichtung (jedes Frame auf den Nachbarn, "
                         "aufkumuliert) statt aufs globale Referenzbild — robuster bei großem "
                         "Fokusbereich / Stativ-Reihen")
    ap.add_argument("--slabs", type=int, default=0, metavar="N",
                    help="Serie zusaetzlich in Gruppen zu je N Aufnahmen verschmelzen und die "
                         "Teilergebnisse ablegen (Zerene-'Slabbing'). Sie werden Pinselquellen in "
                         "der Retusche: an einer Stelle, wo ein unscharfer Vordergrund durchscheint, "
                         "malt man den Slab darueber, der nur die vorderen Aufnahmen enthaelt. "
                         "Das ENDERGEBNIS bleibt unveraendert")
    ap.add_argument("--alt-merge", action="store_true",
                    help="Zusaetzlich mit dem KOMPLEMENTAEREN Verfahren verschmelzen und ablegen "
                         "(Pyramide <-> Tiefenkarte). Dient als Pinselquelle in der Retusche: "
                         "glatte Farben als Basis, Detail an Haaren/Borsten drueberpinseln")
    ap.add_argument("--merge", choices=["flat", "tree"], default="flat",
                    help="Verschmelzungs-Reihenfolge: flat=alle auf einmal (Standard); "
                         "tree=hierarchisch paarweise (1+2,3+4,… gutmütiger bei vielen Frames)")
    ap.add_argument("--detector", choices=["ORB", "SIFT", "AKAZE"], default="ORB",
                    help="Feature-Detektor fürs Alignment (SIFT robuster, langsamer)")
    ap.add_argument("--astro-bg-faktor", type=float, default=1.6,
                    help="Astro: Aufnahmen verwerfen, deren Himmelshintergrund ueber diesem "
                         "Vielfachen des Medians liegt (Standard 1.6). An M51 gemessen fielen "
                         "damit zwei ganze Mondnaechte heraus — 136 Aufnahmen, 4,5 von 11,3 "
                         "Stunden. Mit einem hoeheren Wert plus --astro-weight tragen sie "
                         "gewichtet bei, statt zu fehlen.")
    ap.add_argument("--autocrop", action=argparse.BooleanOptionalAction, default=True,
                    help="Schwarze Ausrichtungs-Ränder automatisch wegschneiden (Standard AN; "
                         "--no-autocrop behält den vollen Rahmen).")
    ap.add_argument("--upscale", action="store_true",
                    help="Ergebnis per KI 2× hochskalieren (Real-ESRGAN, lokal/onnxruntime; "
                         "optional — wird übersprungen, wenn nicht installiert).")
    ap.add_argument("--sharpen", type=float, default=0.0,
                    help="Nachschärfen des Ergebnisses in %% (0 = aus)")
    ap.add_argument("--sharpen-radius", type=float, default=1.0, help="Schärfungs-Radius")
    ap.add_argument("--denoise", type=float, default=0.0, help="Rauschreduktion des Ergebnisses (0 = aus)")
    ap.add_argument("--reverse", action="store_true",
                    help="Aufnahme-Reihenfolge umkehren (Sweep hinten→vorne)")
    ap.add_argument("--multilayer", action="store_true",
                    help="Mehrschicht-TIFF (Stack + Frames als Ebenen) fürs Retouching erzeugen")
    ap.add_argument("--web-jpg", action="store_true",
                    help="Zusätzlich ein teilbares 8-bit-JPG in <work>/export/ schreiben")
    ap.add_argument("--ai-enhance", action="store_true",
                    help="Treuer KI-Feinschliff (Schärfen/Klarheit/Entrauschen, KI-empfohlen)")
    ap.add_argument("--ghost-map", action="store_true",
                    help="Geister-Karte schreiben (zeigt Bewegungs-/Ghosting-Zonen)")
    ap.add_argument("--deghost", action="store_true",
                    help="In Bewegungszonen Median statt Mischung (reduziert Doppelkonturen)")
    ap.add_argument("--export", type=lambda s: [x.strip().lower() for x in s.split(",") if x.strip()],
                    default=None,
                    help="Export-Ziele (skaliert+geschärft), z.B. instagram,whatsapp,web,4k,print")
    # --- RAW-Entwicklung ---
    ap.add_argument("--no-raw-develop", action="store_true",
                    help="RAWs NICHT vorab entwickeln (direkt an ShineStacker geben)")
    ap.add_argument("--raw-wb", choices=["camera", "auto", "daylight"], default="camera",
                    help="Weißabgleich der RAW-Entwicklung (Default camera)")
    ap.add_argument("--raw-demosaic", choices=["auto", "dht", "dcb", "vng", "ahd", "amaze"],
                    default="auto",
                    help="Demosaic-Algorithmus: auto/ahd (Standard), dht (hohe Qualität, frei), "
                         "dcb (wenig Falschfarbe), vng (weich), amaze (braucht GPL-LibRaw, sonst Fallback).")
    ap.add_argument("--raw-highlights", action="store_true",
                    help="Ausgebrannte Lichter rekonstruieren (Kanal-Verhältnis + Entsättigen-zu-Weiß)")
    ap.add_argument("--lens-auto", action="store_true",
                    help="Objektivkorrektur automatisch aus der lensfun-Datenbank (wenn lensfunpy "
                         "installiert und Objektiv bekannt): Vignette, Verzeichnung, Farbquerfehler")
    ap.add_argument("--lens-vignette", type=float, default=0.0,
                    help="Manuelle Vignetten-Korrektur (>0 hellt die Ecken auf, ~0.1..0.5)")
    ap.add_argument("--lens-distortion", type=float, default=0.0,
                    help="Manuelle Verzeichnungs-Korrektur k1 (<0 Tonnen-, >0 Kissenverzeichnung)")
    ap.add_argument("--lens-ca", type=float, default=0.0,
                    help="Manuelle Farbquerfehler-Korrektur (laterale CA, ~0.001..0.01)")
    ap.add_argument("--raw-look", choices=["kamera", "neutral"], default="kamera",
                    help="RAW-Aussehen: kamera = wie das Bild der Kamera (Helligkeit, Tonkurve, "
                         "Saettigung an das eingebettete Kamerabild angeglichen, wie Camera Raw ab "
                         "Werk); neutral = treu und dunkler, fuer die Weiterbearbeitung. HDR-Reihen "
                         "werden immer neutral entwickelt.")
    ap.add_argument("--raw-farbprofil", metavar="PROFIL.json", default=None,
                    help="RAW-Farben nach einem Farbprofil aus einer Farbkarte (erstellt mit "
                         "--farbprofil-erstellen). Ersetzt den Kamera-Look.")
    ap.add_argument("--farbprofil-erstellen", metavar="BILD", default=None,
                    help="Aus einem Foto mit ColorChecker-Karte (RAW oder Bild) ein Farbprofil "
                         "machen: Karte wird selbst gefunden; schreibt BILD.farbprofil.json und "
                         "nennt den Farbabstand (Delta E 2000) vorher und nachher.")
    ap.add_argument("--raw-auto-bright", action="store_true",
                    help="Auto-Helligkeit aktivieren (Default aus = treu)")
    ap.add_argument("--raw-bps", type=int, choices=[8, 16], default=16,
                    help="Bit-Tiefe der entwickelten TIFFs (Default 16)")
    ap.add_argument("--raw-half", action="store_true",
                    help="RAW in halber Auflösung entwickeln (schneller)")
    ap.add_argument("--vlm-endpoint", help="OpenAI-kompat. Basis-URL, z.B. http://localhost:8000/v1")
    ap.add_argument("--vlm-model", default="Qwen/Qwen3.6-27B-FP8",
                    help="Vision-Modell-ID (vLLM /v1/models), Default Qwen/Qwen3.6-27B-FP8")
    ap.add_argument("--vlm-key", default=None,
                    help="API-Schlüssel (OpenAI/OpenRouter/…); leer bei lokalem Server")
    ap.add_argument("--vlm-qc", action="store_true",
                    help="Per-Frame Wind/Bewegungs-QC durchs VLM (braucht --vlm-endpoint)")
    ap.add_argument("--auto", action="store_true",
                    help="Automatik: KI bestimmt alle Settings, max. Qualität (16-bit + Ebenen-TIFF)")
    ap.add_argument("--no-stack", action="store_true", help="nur cullen, nicht stacken")
    ap.add_argument("--suggest", action="store_true",
                    help="vLLM schlaegt Settings vor; gibt NUR JSON auf stdout aus")
    ap.add_argument("--wish", default=None,
                    help="Freitext-Wunsch an die KI (z.B. 'seidiges Wasser, Personen scharf')")
    ap.add_argument("--batch", action="store_true",
                    help="Jeder Unterordner des Eingabe-Ordners = eigener Stack")
    ap.add_argument("--watch", action="store_true",
                    help="Eingabe-Ordner beobachten und bei neuem stabilen Bestand stacken")
    ap.add_argument("--photometrie", action="store_true",
                    help="MESSEN statt bilden: Lichtkurve eines Sterns ueber die Aufnahmeserie "
                         "(veraenderliche Sterne, Bedeckungen, Exoplaneten-Transite). Braucht "
                         "--stern und --vergleich. Schreibt Lichtkurve als Bild und, mit "
                         "--aavso, eine Meldedatei im AAVSO Extended File Format")
    ap.add_argument("--stern", default=None, metavar="X,Y",
                    help="Photometrie: Bildposition des Zielsterns in der ERSTEN Aufnahme")
    ap.add_argument("--vergleich", default=None, metavar="X,Y;X,Y;...",
                    help="Photometrie: Vergleichssterne. Mindestens einer, besser drei — ein "
                         "einzelner Vergleichsstern, der selbst veraenderlich ist, verdirbt die "
                         "ganze Messreihe, bei dreien faellt so einer durch die Streuung auf")
    ap.add_argument("--blende", type=float, default=5.0, metavar="PX",
                    help="Photometrie: Radius der Messblende in Pixeln (etwa 1,5x FWHM)")
    ap.add_argument("--aavso", default=None, metavar="STERNNAME",
                    help="Photometrie: zusaetzlich eine AAVSO-Meldedatei schreiben, unter diesem "
                         "Sternnamen. Ohne --katalog-mag sind die Werte INSTRUMENTELL und werden "
                         "in der Datei auch so gekennzeichnet")
    ap.add_argument("--beobachter", default="UNKNOWN", metavar="CODE",
                    help="Photometrie: AAVSO-Beobachterkuerzel fuer die Meldedatei")
    ap.add_argument("--katalog-mag", type=float, default=None, metavar="MAG",
                    help="Photometrie: bekannte Gesamthelligkeit der Vergleichssterne. Erst damit "
                         "werden aus instrumentellen Werten echte Helligkeiten")
    ap.add_argument("--live", action="store_true",
                    help="Beobachtungsmodus INKREMENTELL: jeder neue Sub wird EINMAL verrechnet "
                         "statt den ganzen Bestand neu zu stapeln. Nach jedem Sub liegt ein "
                         "aktuelles Vorschaubild bereit. Gemessen (12 Subs): 2,8 s statt 7,5 s, "
                         "und der Abstand waechst mit jeder weiteren Aufnahme. Das Ergebnis "
                         "stimmt mit dem Stapeln am Ende auf 0,08 %% der Bildspanne ueberein")
    ap.add_argument("--stop-file", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--watch-settle", type=int, default=5,
                    help="Sekunden ohne Änderung, bevor gestackt wird (Default 5)")
    args = ap.parse_args()
    # über die Umgebung, damit es auch die Hilfsprozesse des Ausrichtens erreicht (astro.debayer_float)
    os.environ["FORGEPIX_DEBAYER"] = args.astro_debayer

    _NUR_AUFLISTEN = ("pixelmath_liste", "filter_liste", "blink", "farbprofil_erstellen",
                      "aufnahme_server", "siril_skripte_liste")
    if not args.input and not any(getattr(args, n, False) for n in _NUR_AUFLISTEN):
        ap.error("the following arguments are required: --input")

    if args.siril_skripte_liste:
        import siril_skripte
        liste = siril_skripte.skripte(args.siril_path)
        if not liste:
            print("Siril oder seine Skripte nicht gefunden.", file=sys.stderr)
            return 1
        for s in liste:
            print("%-32s braucht: %s" % (s["name"], ", ".join(s["ordner"]) or "Bilder im Arbeitsordner"))
        return 0

    if args.siril_skript:
        import siril_skripte
        arbeit = args.work or os.path.join(os.path.dirname(os.path.abspath(args.input)), "siril_skript")
        quellen = {"lights": args.input, "darks": args.dark, "flats": args.flat, "biases": args.bias}
        try:
            skript = siril_skripte.finden(args.siril_skript, args.siril_path)
            if not skript["ordner"]:
                quellen = {"bilder": args.input}
            erg = siril_skripte.ausfuehren(args.siril_skript, arbeit, quellen, args.siril_path)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            print("Siril-Skript: %s" % e, file=sys.stderr)
            return 1
        for p in erg:
            print("RESULT:%s" % p, flush=True)
        return 0

    if getattr(args, "pixelmath_liste", False):
        import pixelmath as _pm
        print("Benannte Bildformeln (--pixelmath <Name>):" + chr(10))
        print(_pm.rezepte_text())
        return

    if getattr(args, "pixelmath", None):
        return _pixelmath_lauf(args)

    if getattr(args, "aufnahme_server", None):
        import aufnahmeserver
        ziel = str(args.aufnahme_server)
        host, _, port = ziel.rpartition(":")
        host = host or "127.0.0.1"
        token = args.server_token or os.environ.get("FORGEPIX_TOKEN") or None
        try:
            http, _station = aufnahmeserver.starten(args.server_ordner or os.path.abspath("aufnahmen"),
                                                    host=host, port=int(port), token=token)
        except (aufnahmeserver.ServerFehler, ValueError, OSError) as e:
            print("Aufnahme-Server startet nicht: %s" % e, file=sys.stderr)
            return 1
        print("SERVER:%s:%d" % (host, http.server_address[1]), flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            print("Aufnahme-Server beendet.")
        http.shutdown()
        return 0

    if getattr(args, "farbprofil_erstellen", None):
        import farbkarte
        quelle = args.farbprofil_erstellen
        if os.path.splitext(quelle)[1].lower() in RAW_EXTS:
            bild = develop_raw_to_bgr(quelle, wb=args.raw_wb, look="neutral")
        else:
            bild = imread(quelle, cv2.IMREAD_UNCHANGED)
            if bild is None:
                print(f"Bild nicht lesbar: {quelle}", file=sys.stderr)
                return 1
        try:
            profil = farbkarte.profil_erstellen(bild, quelle, log=print)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 1
        ziel = os.path.splitext(quelle)[0] + ".farbprofil.json"
        farbkarte.profil_speichern(profil, ziel)
        de = profil["delta_e"]
        print(f"Farbabstand (Delta E 2000) vorher {de['vorher']}, nachher {de['nachher']}, "
              f"ehrlich geprüft (eins ausgelassen) {de['eins_ausgelassen']}")
        print(f"FARBPROFIL:{ziel}")
        return 0

    if getattr(args, "blink", None):
        # Daumenkino: laeuft eigenstaendig, ohne Stapeln. Der schnellste Weg, eine Nacht zu
        # beurteilen — Wolken, Nachfuehrfehler und Spuren fallen im Wechsel sofort auf.
        import klassiker
        _dateien = []
        for _e in args.blink:
            _dateien.extend(sorted(glob.glob(_e)) if any(c in _e for c in "*?[") else [_e])
        if not _dateien:
            print("Keine Aufnahmen fuer --blink gefunden.", file=sys.stderr)
            sys.exit(1)
        _b = klassiker.blink(_dateien, args.blink_out, dauer_ms=args.blink_ms)
        print("RESULT:%s" % _b["datei"])
        return

    if getattr(args, "filter_liste", False):
        import filters as _flt
        print("Bekannte Aufnahmefilter (--filter <Schluessel>):" + chr(10))
        for f in _flt.FILTER:
            print(f"  {f.schluessel:16s} {_flt.beschreibung(f)}")
        return

    if args.suggest:
        if not args.vlm_endpoint:
            print('{"error":"--suggest braucht --vlm-endpoint"}'); sys.exit(2)
        input_dir = os.path.abspath(args.input)
        paths = list_images(input_dir)
        if not paths:
            print('{"error":"keine Bilder gefunden"}'); sys.exit(1)
        print(f"Analysiere {len(paths)} Bilder + frage vLLM …", file=sys.stderr)
        frames, _ = analyze(paths, args.max_side)
        try:
            ctx = build_ai_context(paths, args)
            sug = suggest_settings(frames, args.vlm_endpoint, args.vlm_model,
                                   getattr(args, 'vlm_key', None), context=ctx)
        except Exception as e:
            print(json.dumps({"error": str(e)})); sys.exit(1)
        print(json.dumps(sug, ensure_ascii=False))  # nur JSON auf stdout
        return

    input_dir = os.path.abspath(args.input)
    if getattr(args, "astro", False) or getattr(args, "auto", False):
        from astro_input import series_folders
        series = series_folders(input_dir)
        if len(series) == 1:
            input_dir = series[0][0]
            args.astro = True
            print("  Astro-Serie erkannt: %s (%d FITS-Aufnahmen)" % (os.path.basename(input_dir), series[0][1]))
        elif len(series) > 1 and not list_images(input_dir) and not args.batch:
            raise ForgePixFehler("Mehrere Astro-Serien gefunden. Bitte den Ordner eines Objekts waehlen: "
                                 + ", ".join(os.path.relpath(p, input_dir) for p, _ in series[:8]))
    work_dir = os.path.abspath(args.work) if args.work else \
        os.path.join(os.path.dirname(input_dir), "stack_work")
    os.makedirs(work_dir, exist_ok=True)

    # Lucky-Imaging: Eingabe ist eine Video-Datei (oder ein Ordner mit Videos), kein Bild-Ordner.
    if getattr(args, "lucky", False):
        out = run_lucky(input_dir, work_dir, args)
        if out:
            done(out)
        return

    # Automatik erkennt selbst, ob der Ordner mehrere Serien (Unterordner) enthält.
    # NICHT bei Hybrid Fokus+Astro: dort sind Unterordner die Fokus-Positionen (kein Batch!).
    if (getattr(args, "auto", False) and not args.batch and not args.watch
            and not getattr(args, "hybrid_fa", False) and not list_images(input_dir)):
        if any(os.path.isdir(os.path.join(input_dir, d)) and list_images(os.path.join(input_dir, d))
               for d in os.listdir(input_dir)):
            args.batch = True
            print("== Automatik: mehrere Serien (Unterordner) erkannt -> Batch ==")

    if getattr(args, "batch", False):
        subs = [os.path.join(input_dir, d) for d in sorted(os.listdir(input_dir))
                if os.path.isdir(os.path.join(input_dir, d))]
        subs = [s for s in subs if list_images(s)]
        if not subs:
            print(f"Keine Unterordner mit Bildern in {input_dir}", file=sys.stderr); sys.exit(1)
        print(f"== BATCH: {len(subs)} Stacks ==")
        geschafft = 0
        for s in subs:
            name = os.path.basename(s)
            print(f"\n######## Stack: {name} ########")
            try:
                if process(args, s, os.path.join(work_dir, name)) is not None:
                    geschafft += 1
            except Exception as e:
                print(f"Fehler bei {name}: {e}", file=sys.stderr)
        print(f"\n== BATCH fertig: {geschafft}/{len(subs)} Stacks in {work_dir} ==")
        # Ehrlicher Exit-Code: lieferte KEIN einziger Teilstapel ein Ergebnis, ist der
        # Lauf gescheitert — sonst meldete die GUI gruen „Fertig ✓".
        if geschafft == 0 and not getattr(args, "no_stack", False):
            sys.exit(1)
    elif getattr(args, "gaia_feld_laden", None):
        import gaia_lokal
        teile = str(args.gaia_feld_laden).replace(" ", "").split(",")
        if len(teile) not in (2, 3):
            raise ForgePixFehler("--gaia-feld-laden erwartet RA,DEC oder RA,DEC,RADIUS in Grad")
        try:
            ra, dec = float(teile[0]), float(teile[1])
            radius = float(teile[2]) if len(teile) == 3 else 1.0
        except ValueError:
            raise ForgePixFehler("--gaia-feld-laden: Zahlen in Grad erwartet")
        gaia_lokal.feld_hinzufuegen(ra, dec, radius)
    elif getattr(args, "photometrie", False):
        photometrie_lauf(args, input_dir, work_dir)
    elif getattr(args, "watch", False):
        if getattr(args, "live", False):
            live_loop(args, input_dir, work_dir)
        else:
            watch_loop(args, input_dir, work_dir)
    else:
        # process() liefert den Ergebnispfad oder None. None fuehrte bisher trotzdem zu
        # Exit-Code 0 — die GUI zeigte dann „Fertig ✓" und meldete „Stack fertig 🎉",
        # obwohl gar nichts entstanden war (z. B. alle Frames aussortiert).
        # --no-stack ist der EINE Fall, in dem None ein gewollter Erfolg ist.
        if process(args, input_dir, work_dir) is None and not getattr(args, "no_stack", False):
            sys.exit(1)


def _autodetect_calibration(input_dir):
    """Dark-/Flat-/Bias-Unterordner automatisch finden (gängige Namen), damit der Nutzer sie nicht
    von Hand setzen muss. Sucht im Eingabe-Ordner UND im übergeordneten Ordner. Gibt (dark, flat,
    bias) als Ordnerpfade oder None zurück."""
    names = {"dark": ("dark", "darks"), "flat": ("flat", "flats", "flatfield"),
             "bias": ("bias", "biases", "offset", "offsets")}
    found = {"dark": None, "flat": None, "bias": None}
    roots = [input_dir, os.path.dirname(os.path.abspath(input_dir))]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for d in sorted(os.listdir(root)):
            full = os.path.join(root, d)
            if not os.path.isdir(full):
                continue
            low = d.lower()
            for key, keys in names.items():
                if found[key] is None and low in keys and list_images(full):
                    found[key] = full
    # Zweiter Anlauf ueber die HEADER, wenn die Ordnersuche nichts gebracht hat. Ordnernamen
    # sind eine Konvention, der Header ist die Wahrheit: wer seine Darks lose zwischen den
    # Lights liegen hat oder den Ordner "Kalibrierung 2026-09" nennt, bekam bisher still eine
    # unkalibrierte Verrechnung.
    if not any(found.values()):
        try:
            from astro_input import kalibrierung_nach_header, light_paths
            aus_header = kalibrierung_nach_header(
                roots, log=log_print, passend_zu=light_paths(input_dir, list_images))
            for key in ("dark", "flat", "bias"):
                if aus_header.get(key):
                    found[key] = aus_header[key]        # Liste von Dateien statt Ordner
        except Exception as fehler:
            print("  (Header-Suche nach Kalibrierbildern uebersprungen: %s)" % fehler,
                  file=sys.stderr)
    return found["dark"], found["flat"], found["bias"]


def _gather_session_paths(input_dir, args):
    """Light-Frames aus dem Haupt-Ordner plus optionalen weiteren Sessions/Nächten (args.also)
    zu EINEM Stack zusammenführen (mehr Integration = besseres Ergebnis)."""
    from astro_input import light_paths
    paths = light_paths(input_dir, list_images, log=print)
    extra = getattr(args, "also", None) or []
    for d in extra:
        if d and os.path.isdir(d):
            more = light_paths(d, list_images)
            if more:
                print(f"  + Session {os.path.basename(d.rstrip('/'))}: {len(more)} Frames")
                paths += more
    paths = list(dict.fromkeys(paths))
    # Dieselbe Aufnahme darf nur EINMAL in den Stapel. Andere Programme (Siril,
    # DeepSkyStacker) legen konvertierte Kopien neben die Originale; doppelt gestapelt
    # gewichten sie die Nacht falsch und brechen die Ausreisser-Erkennung, weil derselbe
    # Wert zweimal in derselben Verteilung steht. Erkannt am Belichtungsbeginn.
    try:
        from astro_input import doppelte_aussortieren
        paths, _doppelt = doppelte_aussortieren(paths, log=log_print)
    except Exception as fehler:
        print("  (Doppel-Pruefung uebersprungen: %s)" % fehler, file=sys.stderr)
    return paths


def _platz_pruefen(work_dir, paths, faktor=2.5, log=log_print):
    """Reicht der Platz fuer die Zwischendateien? Warnt, bevor die Nacht anfaengt.

    Registrierte Frames liegen als 16-Bit-TIFF im Arbeitsordner; bei Drizzle mehr. `faktor`
    ist ein grober Aufschlag auf die Groesse der Eingabe. Es wird nur GEWARNT, nicht
    abgebrochen: eine zu vorsichtige Schaetzung darf niemandem die Verarbeitung verbieten.
    """
    try:
        noetig = sum(os.path.getsize(p) for p in paths if os.path.isfile(p)) * float(faktor)
        ziel = work_dir if os.path.isdir(work_dir) else os.path.dirname(os.path.abspath(work_dir))
        frei = shutil.disk_usage(ziel or ".").free
    except OSError:
        return True
    if frei >= noetig:
        return True
    log("  Achtung: geschaetzt %.1f GB Zwischendateien, aber nur %.1f GB frei auf %s. "
        "Die Verarbeitung laeuft weiter, kann aber am Plattenplatz scheitern."
        % (noetig / 1e9, frei / 1e9, ziel))
    return False


def _load_astro_calibration(input_dir, args, paths):
    """Gemeinsame Kalibrierung für Offline- und Live-Stacking."""
    import astro
    if not getattr(args, "no_auto_calib", False):
        for attr, value in zip(("dark", "flat", "bias"), _autodetect_calibration(input_dir)):
            if value and not getattr(args, attr, None):
                setattr(args, attr, value)
    def master_paths(spec):
        if not spec:
            return []
        if isinstance(spec, (list, tuple)):     # aus der Header-Suche: fertige Dateiliste
            return [p for p in spec if os.path.isfile(p)]
        if os.path.isdir(spec):
            ims = list_images(spec)
            fits_ims = [p for p in ims if os.path.splitext(p)[1].lower() in FITS_EXTS]
            if fits_ims:
                ims = fits_ims
            if not ims:
                raise ValueError(f"Keine Kalibrierbilder im Ordner: {spec}")
            return ims
        return [spec]

    groups = {kind: master_paths(getattr(args, kind, None)) for kind in ("dark", "flat", "bias")}
    import calibration_metadata
    args.calibration_report = calibration_metadata.validate(
        paths, groups, scale_dark=bool(getattr(args, "dark_skalieren", False)))
    missing = args.calibration_report["missing_metadata"]
    if missing:
        print("  Nicht aus FITS prüfbar (Kopfdaten fehlen): " + ", ".join(missing))

    def load_master(kind, name):
        frames = groups[kind]
        if not frames:
            return None
        print(f"  Master-{name} aus {len(frames)} Datei(en)")
        return astro._master(frames, raw=True)

    dark = load_master("dark", "Dark")
    flat = load_master("flat", "Flat")
    bias = load_master("bias", "Bias")
    if getattr(args, "superbias", None):
        # Superbias gehoert HIERHER, vor die Verrechnung mit Flat und Dark. Frueher wurde es
        # erst nach dieser Funktion gebaut und in eine Variable geschrieben, die danach keiner
        # mehr las — die Option hatte keine Wirkung. Ausserdem wurden die Bias-Aufnahmen dort
        # debayert gelesen (H x B x 3), alle anderen Master aber roh (H x B).
        import klassiker
        _pfade = []
        for _e in args.superbias:
            _pfade.extend(sorted(glob.glob(_e)) if any(c in _e for c in "*?[") else [_e])
        _roh = [astro._read_float(p, debayer=False) for p in _pfade]
        _roh = [b for b in _roh if b is not None]
        if len(_roh) < 3:
            raise ValueError("Superbias braucht mindestens 3 Bias-Aufnahmen, %d gelesen"
                             % len(_roh))
        if bias is not None:
            print("  Superbias ersetzt den gefundenen Bias-Master")
        bias, _sb = klassiker.superbias(_roh)
        print("  Superbias: Modell aus %d Aufnahmen, Rauschen %.6f statt %.6f (Median)"
              % (_sb["aufnahmen"], _sb["rauschen_modell"], _sb["rauschen_master"]))
    if bias is not None:
        # Bias verrechnen (astro.calibrate kennt nur Dark/Flat, wurde bisher still ignoriert):
        # - Flat VOR der Normierung bias-korrigieren, sonst verfälscht der Offset die
        #   Vignettierungs-Korrektur (Flat-Signal = Flat − Bias).
        # - Ohne Dark den Bias direkt vom Licht abziehen (als „Dark“ durchreichen).
        #   MIT Dark enthält der Dark-Master den Bias bereits → nicht doppelt abziehen.
        if flat is not None:
            if flat.shape != bias.shape:
                raise ValueError("Flat und Bias haben unterschiedliche Bildgrößen.")
            flat = flat - bias
        if dark is None:
            dark = bias
        else:
            print("  (Bias steckt im Dark-Master — nur das Flat wird bias-korrigiert)")

    # Belichtungszeiten von Lights und Darks vergleichen. Ein Dark mit anderer Zeit zieht
    # entweder zu wenig oder zu viel ab — beides sieht man später im Hintergrund. Skaliert
    # wird aber NUR auf ausdrückliche Anweisung: für manche Sensoren (IMX294) raten die
    # Hersteller davon ab, weil ihr Glow nicht linear mitläuft.
    if dark is not None:
        _lp = paths[0] if paths else None
        _dp, _dt = None, None
        _dspec = getattr(args, "dark", None)
        if _dspec:
            _dp = (list_images(_dspec) or [None])[0] if os.path.isdir(_dspec) else _dspec
            _dt = _belichtung(_dp)
        _lt = _belichtung(_lp)
        # Umgerechnet werden muss aus ZWEI Gruenden — Belichtungszeit ODER Temperatur. Bisher
        # loeste nur die Belichtungszeit aus. Bei gleichen Zeiten und abweichender Temperatur —
        # dem haeufigsten Fall einer Dark-Bibliothek — wurde `dark_skalieren` nie aufgerufen,
        # obwohl die Funktion den Temperaturteil kann und ihre Beschreibung ihn nennt. Der
        # Schalter war fuer seinen eigenen Zweck unerreichbar.
        _ltemp, _dtemp = _ccd_temp(_lp), _ccd_temp(_dp)
        _zeit_passt_nicht = bool(_lt and _dt and abs(_lt - _dt) > max(0.05 * _dt, 0.5))
        _temp_passt_nicht = bool(_ltemp is not None and _dtemp is not None
                                 and abs(_ltemp - _dtemp) >= 0.5)
        if _zeit_passt_nicht or _temp_passt_nicht:
            if getattr(args, "dark_skalieren", False):
                dark = astro.dark_skalieren(dark, _lt or _dt, _dt or _lt, bias=bias,
                                            ziel_temp=_ltemp, dark_temp=_dtemp)
            elif _zeit_passt_nicht:
                print("  Achtung: Lights %.0f s, Darks %.0f s — das Dark passt nicht. "
                      "Mit --dark-skalieren umrechnen (bei IMX294/ASI294MC Pro besser NICHT)."
                      % (_lt, _dt), file=sys.stderr)
            else:
                print("  Achtung: Lights %.1f °C, Darks %.1f °C — der Dunkelstrom verdoppelt "
                      "sich je etwa 6 Grad, das Dark zieht also zu %s ab. Mit "
                      "--dark-skalieren umrechnen (bei IMX294/ASI294MC Pro besser NICHT)."
                      % (_ltemp, _dtemp, "viel" if _dtemp > _ltemp else "wenig"),
                      file=sys.stderr)

    return dark, flat, bias


def _zu_wenig_ausgerichtet(n_ausgerichtet, paths, ref_path, align_mode, dark=None, flat=None,
                           frames=None):
    """Meldung, wenn nach der Registrierung weniger als zwei Aufnahmen uebrig sind.

    Vorher lief der Lauf weiter: im normalen Zweig bis zu einem `ValueError: max() iterable
    argument is empty` (die Liste der Belichtungszeiten war leer, `all([])` ist True), im
    Drizzle-Zweig sogar bis „Fertig“ — mit einem „Stapel“ aus der Referenz allein, weil die
    Referenz sich immer an sich selbst ausrichtet. Eine ausgerichtete Aufnahme heisst also:
    NICHTS passte zur Referenz.

    Die Sternzahl der Referenz wird mit demselben Sternsucher gezaehlt, mit dem die
    Registrierung arbeitet — nicht mit dem der Sub-Bewertung. Unter 8 Sternen gibt die
    Registrierung auf (`_estimate_star_transform`), das ist also die belastbare Zahl."""
    import astro
    zeilen = ["Nur %d von %d Aufnahmen liessen sich ausrichten — zum Stapeln braucht es "
              "mindestens 2." % (n_ausgerichtet, len(paths))]
    ref_name = os.path.basename(ref_path)
    try:
        n_sterne = len(astro._star_centroids(astro._gray(
            astro.read_calibrated(ref_path, dark, flat))))
    except Exception as e:
        n_sterne = None
        zeilen.append("  Sterne im Referenzbild %s nicht zaehlbar: %s" % (ref_name, e))
    if frames:
        benutzt = set(paths)
        ohne = sum(1 for f in frames if f.get("path") in benutzt and f.get("stars") == 0)
        if ohne:
            zeilen.append("  Die Sub-Bewertung fand in %d von %d Aufnahmen gar keine Sterne."
                          % (ohne, len(paths)))
    if n_sterne is not None and n_sterne < 8:
        zeilen.append("  Im Referenzbild %s wurden nur %d Sterne gefunden; die Ausrichtung "
                      "braucht mindestens 8. Vermutlich: Wolken, Dunst oder Tau, falscher "
                      "Fokus, zu kurz belichtet — oder gar keine Himmelsaufnahmen (falscher "
                      "Ordner)." % (ref_name, n_sterne))
    elif align_mode == "shift":
        zeilen.append("  Die Ausrichtung steht auf „shift“ (nur Verschiebung). Dreht sich das "
                      "Feld — azimutale Montierung wie beim Seestar, oder ein Meridianumschlag —, "
                      "passt nichts zusammen. Mit --astro-align rotate erneut versuchen.")
    else:
        zeilen.append("  Das Referenzbild %s hat %s Sterne, die uebrigen Aufnahmen passen aber "
                      "nicht dazu. Vermutlich: ein anderes Ziel, eine andere Kamera, Brennweite "
                      "oder ein anderes Binning im selben Ordner, oder Wolken nur in den "
                      "uebrigen Aufnahmen."
                      % (ref_name, "?" if n_sterne is None else n_sterne))
    return "\n".join(zeilen)


def run_astro(input_dir, work_dir, args):
    """Astro-Stacking: Kalibrierung -> Registrierung -> Rejection-Stacking -> Stretch."""
    import astro
    paths = _gather_session_paths(input_dir, args)
    if len(paths) < 2:
        # Nicht nur "zu wenig" sagen, sondern wo die Aufnahmen liegen. Der Seestar legt das
        # Ergebnis in <Objekt>/ und die Subs in <Objekt>_sub/ — im Bestand haben 18 von 21
        # solcher Ordner einen brauchbaren Nachbarn, einer davon mit 362 Aufnahmen.
        meldung = ("Zu wenige Bilder für Astro (%d gefunden, mindestens 2 nötig)."
                   % len(paths))
        try:
            from astro_input import nachbarordner_mit_aufnahmen
            nachbarn = nachbarordner_mit_aufnahmen(input_dir)
        except Exception:
            nachbarn = []
        if nachbarn:
            meldung += ("\n  Daneben liegt %s mit %d Aufnahmen — vermutlich ist "
                        "das der gemeinte Ordner."
                        % (os.path.basename(nachbarn[0][0]), nachbarn[0][1]))
            for p, n in nachbarn[1:3]:
                meldung += ("\n  Ausserdem: %s (%d Aufnahmen)"
                            % (os.path.basename(p), n))
        print(meldung, file=sys.stderr)
        return None
    original_paths = list(paths)
    print(f"== Astro-Modus: {len(paths)} Frames, Methode={args.astro_method} ==")
    # Kalibrier-Frames automatisch finden, wenn nicht explizit gesetzt
    if not getattr(args, "no_auto_calib", False):
        ad, af, ab = _autodetect_calibration(input_dir)
        for attr, val, label in (("dark", ad, "Dark"), ("flat", af, "Flat"), ("bias", ab, "Bias")):
            if val and not getattr(args, attr, None):
                setattr(args, attr, val)
                # _autodetect_calibration liefert ZWEI Formen: einen Ordnerpfad aus der
                # Namenssuche oder eine DATEILISTE aus der Header-Suche. Hier stand ein
                # os.path.basename(val) fuer beide — bei einer Liste stirbt der ganze Lauf mit
                # "expected str, bytes or os.PathLike object, not list". Die Header-Suche wurde
                # damit nie durchlaufen: sie kann nur greifen, wenn die Ordnersuche nichts
                # fand, und dann stuerzte sofort diese Zeile ab.
                if isinstance(val, (list, tuple)):
                    print("  Kalibrierung automatisch erkannt: %d %s-Aufnahme(n) ueber die "
                          "FITS-Kopfdaten" % (len(val), label))
                else:
                    print("  Kalibrierung automatisch erkannt: %s-Ordner „%s“"
                          % (label, os.path.basename(val)))

    # --- Vorpruefung -----------------------------------------------------------------
    # Was in den Kopfdaten steht, muss man nicht erst errechnen. Zwei Kameras in einem Ordner
    # oder vier Aufnahmen erfaehrt man sonst erst nach zwanzig Minuten Rechnen — und der Stapel
    # aus zwei Sensoren laeuft durch, sieht aus wie ein Bild und hat matschige Sterne.
    try:
        import vorpruefung
        _koepfe = vorpruefung.kopfdaten(paths)
        if _koepfe:
            _u = vorpruefung.uebersicht(_koepfe, gesamt=len(paths))
            _vt = vorpruefung.text(_u)
            if _vt:
                print()
                print(_vt)
            _vr = vorpruefung.pruefen(
                _u, align_mode=getattr(args, "astro_align", None),
                hat_dark=bool(getattr(args, "dark", None)),
                hat_flat=bool(getattr(args, "flat", None)))
            if _vr:
                import regeln as _rg
                print()
                print(_rg.text(_vr))
                print()
                # Kritisches nach dem PREVIEW:-Prinzip melden, damit die Oberflaeche es zeigen
                # kann. Wer zwei Kameras in einem Ordner hat, soll das nicht erst nach zwanzig
                # Minuten Rechenzeit in einem Protokoll finden, das er ohnehin nicht liest.
                for _r in _vr:
                    if _r.stufe == _rg.KRITISCH:
                        print("WARNUNG:%s — %s" % (_r.titel, _r.massnahme))
    except Exception as e:
        print("  Vorpruefung nicht moeglich: %s" % e)

    # Sub-Qualität bewerten + schlechte aussortieren (FWHM/Sterne/Guiding/Wolken/Spuren)
    _bestref = None          # ohne Sub-Bewertung (--no-astro-qc) bleibt es beim mittleren Sub
    _frames = None
    if not getattr(args, "no_astro_qc", False):
        import astro_quality
        phase("grade")
        print("  Sub-Bewertung (erklärbar, klassisch) …")
        _frames, kept = astro_quality.select_subs(
            paths, bg_factor=float(getattr(args, "astro_bg_faktor", 1.6) or 1.6))
        _naechte_melden(_frames, kept, paths)
        # Bestes Sub als Registrier-Referenz (Sternzahl / FWHM / Rundheit) statt des mittleren.
        # Die Bewertung sortiert nur Ausreisser aus — die Referenz bestimmt aber, worauf ALLE
        # Frames gefittet werden, und dafuer zaehlt Qualitaet, nicht Position in der Serie.
        _bestref = astro_quality.best_reference(_frames)
        if _bestref:
            print(f"  Referenzbild: {os.path.basename(_bestref)} (bestes Sub der Serie)")
        # Optional: KI fasst in Klartext zusammen, welche Subs warum rausfliegen (nur Text, datensparsam)
        if getattr(args, "vlm_endpoint", None):
            try:
                summary = astro_quality.subs_summary_text(_frames)
                prompt = ("Du erklärst einem Astrofotografen die automatische Sub-Auswahl (Light-Frames) "
                          "in 1-3 kurzen, freundlichen Sätzen auf Deutsch. Nenne die Hauptgründe "
                          "(Wolken/Dunst=wenige Sterne, Guidingfehler=längliche Sterne, unscharf=FWHM, "
                          "Spuren). Keine Zahlen-Wiederholung, nur Klartext. Daten:\n" + summary)
                txt = _vlm_chat(args.vlm_endpoint, args.vlm_model,
                                [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
                                max_tokens=200, api_key=getattr(args, 'vlm_key', None))
                if txt.strip():
                    print("  KI-Erklärung Sub-Auswahl: " + txt.strip())
            except Exception as e:
                print(f"  (KI-Erklärung übersprungen: {e})", file=sys.stderr)
        if len(kept) >= 2:
            paths = kept
        else:
            print("  (zu wenige gute Subs erkannt — nutze alle)")

    # --- Engine: eigene oder optional Siril ---
    if getattr(args, "astro_engine", "own") == "siril":
        import siril_engine
        if not siril_engine.available(getattr(args, "siril_path", None)):
            print("  Siril nicht gefunden — nutze eigene Engine", file=sys.stderr)
        else:
            print("  == Astro-Engine: Siril (extern) ==")
            try:
                tif = siril_engine.run_siril_astro(
                    paths, work_dir, kappa=args.astro_kappa,
                    dark=getattr(args, "dark", None), flat=getattr(args, "flat", None),
                    bias=getattr(args, "bias", None), siril_path=getattr(args, "siril_path", None))
                sr = imread(tif, cv2.IMREAD_UNCHANGED)
                if sr is None:
                    raise RuntimeError("Siril-Ergebnis nicht lesbar")
                result = sr.astype(np.float32) / (65535.0 if sr.dtype == np.uint16 else 255.0)
                if result.ndim == 2:
                    result = cv2.cvtColor(result, cv2.COLOR_GRAY2BGR)
                return _astro_write(result, work_dir, paths, args, astro)
            except Exception as e:
                print(f"  Siril fehlgeschlagen ({e}) — nutze eigene Engine", file=sys.stderr)

    dark, flat, bias = _load_astro_calibration(input_dir, args, paths)
    # Superbias wird in _load_astro_calibration gebaut, VOR der Verrechnung mit Flat und Dark.
    # Ein Master aus N Aufnahmen traegt noch 1/sqrt(N) des Einzelrauschens in jede kalibrierte
    # Aufnahme; das Modell behaelt nur die Struktur (gegen eine bekannte Wahrheit gemessen:
    # Fehler 0,000431 beim Median aus 20 Aufnahmen, 0,000078 beim Modell — Faktor 5,5).
    if dark is None and flat is None and bias is None:
        print("  Keine Kalibrierungsbilder vorhanden: Stack ohne Dark-/Flat-Korrektur. "
              "Hotpixel und Vignettierung koennen im Ergebnis bleiben.")

    _platz_pruefen(work_dir, paths)
    reg_dir = os.path.join(work_dir, "registered")
    if os.path.isdir(reg_dir):
        shutil.rmtree(reg_dir)
    align_mode = getattr(args, "astro_align", "rotate")
    drizzle = getattr(args, "astro_drizzle", 1)
    cosmetic = getattr(args, "astro_cosmetic", False)
    drizzle_true = getattr(args, "astro_drizzle_true", False)
    _kosmetik_wegen_drizzle_aus = False
    if drizzle_true and (cosmetic or float(getattr(args, "astro_banding", 0.0) or 0.0))             and astro.ist_rohes_cfa(astro._ref_path(paths, _bestref)):
        # Echtes CFA-Drizzle rechnet auf den SENSORSAMPLES; Hotpixel- und Banding-Korrektur
        # verschieben genau diese Werte und wuerden den Flusserhalt brechen. astro.py bricht
        # darum ab — bisher aber erst NACH der Registrierung, also nach Minuten Arbeit. Und
        # das Regelwerk empfiehlt Drizzle, ohne die Kosmetik zurueckzunehmen: wer den Rat
        # anklickt, lief bisher in genau diesen Abbruch. Also hier entscheiden und es sagen.
        print("  Echtes Drizzle auf rohen Sensordaten: Hot-Pixel- und Banding-Korrektur "
              "werden abgeschaltet — sie wuerden die Samples verschieben, auf denen Drizzle "
              "rechnet. Ein rohes Master-Dark entfernt warme Pixel hier ohnehin sauberer.")
        cosmetic = False
        args.astro_cosmetic = False
        args.astro_banding = 0.0
        _kosmetik_wegen_drizzle_aus = True
    _gesperrt = drizzle_ohne_zuschnitt_gesperrt(args) if drizzle_true else []
    if _gesperrt:
        # Ohne Zuschnitt bleiben Abdeckungsluecken im Drizzle-Ergebnis, und `_astro_write`
        # verweigert dann genau diese Schritte — aber erst NACH dem Drizzle. An M51 gemessen:
        # 203 von 203 Drizzle-Schritten, rund zwei Stunden, dann der Abbruch, und keine einzige
        # Datei geschrieben. Nur eine WARNUNG, kein Abbruch: eine lueckenlose Serie vertruege
        # die Kombination. Beide gemessenen Laeufe hatten aber Luecken (0,9999998 belegt).
        print("  WARNUNG: echtes Drizzle ohne Zuschnitt, dazu %s. Bleibt auch nur ein Pixel "
              "ohne Beitrag, bricht der Lauf NACH dem Drizzle ab — bei beiden gemessenen "
              "Laeufen war das so. Entweder den Zuschnitt anlassen oder diese Schritte weglassen."
              % ", ".join(_gesperrt), file=sys.stderr)
    extras = [f"Ausrichtung={align_mode}"]
    if cosmetic:
        extras.append("Hot-Pixel-Korrektur")
    if drizzle > 1:
        extras.append(f"Drizzle {drizzle}×")
    drizzle_info = None
    stack_info = None
    import observation_metadata
    metadata_reference = astro._ref_path(paths, _bestref)
    input_observation = (observation_metadata.build_metadata(paths, metadata_reference,
        combination="drizzle_weighted_mean" if drizzle_true else args.astro_method,
        output_bin=int(getattr(args, "astro_bin", 1) or 1), drizzle_scale=drizzle)
        if all(os.path.splitext(p)[1].lower() in FITS_EXTS for p in paths) else None)
    if drizzle_true:
        extras.append(f"echtes Drizzle (pixfrac {getattr(args, 'astro_pixfrac', 0.7)})")
    phase("register")
    print(f"  Registrieren … ({', '.join(extras)})")
    pv_path = os.path.join(work_dir, "_live_preview.jpg")

    _schmalband_vorschau = bool(getattr(args, "dualband", False)) or _detect_dualband(paths)

    def _preview_cb(img01, i, n):
        try:
            # Vorschau MIT Neutralisierung — sonst gruenstichig (gemessen 36,97 gegen
            # 0,96 bei echten M27-Daten). Bei Schmalband bleibt Gruen eine echte Linie.
            v = astro.vorschau_ansicht(img01, strength=6.0, saturation=1.05,
                                       neutralisieren=not _schmalband_vorschau)
            small = cv2.resize(v, (0, 0), fx=0.4, fy=0.4)
            imwrite(pv_path, np.clip(small * 255, 0, 255).astype(np.uint8),
                        [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            print(f"PREVIEW:{pv_path}")
            sys.stdout.flush()
        except Exception:
            pass

    # Vorbelegt, damit der Bericht sich darauf verlassen kann: im Drizzle-Zweig laeuft das
    # Kometen-Stacking gar nicht erst.
    _komet_angewandt = False
    if drizzle_true:
        # Echtes Drizzle integriert Registrierung + flusserhaltendes Droppen in EINEM Schritt
        # (kein separates Resampling/Stacken) → behält die Sub-Pixel-Dither-Diversität.
        print(f"  Drizzle-Integration ({drizzle}×, pixfrac={getattr(args, 'astro_pixfrac', 0.7)}) …")
        if getattr(args, "astro_tps", False):
            raise ForgePixFehler("Drizzle unterstützt affine Registrierung, aber noch keine TPS-Verzeichnung. TPS für diesen Lauf deaktivieren.")
        result, drizzle_info = astro.drizzle_stack(paths, scale=drizzle,
                                     pixfrac=getattr(args, "astro_pixfrac", 0.7),
                                     dark=dark, flat=flat, cosmetic=cosmetic,
                                     detector=getattr(args, "detector", "ORB"),
                                     ref_path=_bestref,
                                     banding=getattr(args, "astro_banding", 0.0),
                                     banding_vertikal=getattr(
                                         args, "astro_banding_vertical", False),
                                     align_mode=align_mode, do_register=not args.no_register,
                                     return_info=True)
        # Die Referenz richtet sich immer an sich selbst aus. Eine einzige verwendete Aufnahme
        # heisst: nichts passte — und ohne diese Pruefung meldete der Lauf trotzdem „Fertig“.
        _n_drizzle = len(drizzle_info["report"]["source_files"])
        if _n_drizzle < 2:
            raise ForgePixFehler(_zu_wenig_ausgerichtet(
                _n_drizzle, paths, astro._ref_path(paths, _bestref), align_mode,
                dark=dark, flat=flat, frames=_frames))
    else:
        aligned = astro.register_and_cache(paths, reg_dir, dark, flat,
                                           do_register=not args.no_register,
                                           align_mode=align_mode, cosmetic=cosmetic,
                                           drizzle=drizzle, detector=getattr(args, "detector", "ORB"),
                                           tps=getattr(args, "astro_tps", False),
                                           ref_path=_bestref,
                                           banding=getattr(args, "astro_banding", 0.0),
                                           banding_vertikal=getattr(
                                               args, "astro_banding_vertical", False))
        # Vor PHASE:stack pruefen: mit leerem `aligned` starb der Lauf weiter unten an
        # `max([])` (Belichtungszeiten), mit einer einzigen Aufnahme ist es nur die Referenz.
        if len(aligned) < 2:
            raise ForgePixFehler(_zu_wenig_ausgerichtet(
                len(aligned), paths, astro._ref_path(paths, _bestref), align_mode,
                dark=dark, flat=flat, frames=_frames))
        phase("stack")
        # Kometen-Stacking: auf den KERN statt auf die Sterne. Der Kern wird selbst gefunden,
        # niemand muss ihn anklicken. Findet sich keiner, wird ganz normal weitergestapelt —
        # ein stiller Abbruch waere hier das Schlimmste.
        _komet_erg = None
        if getattr(args, "astro_komet", False):
            try:
                import komet as _komet
                print("  Kometen-Stacking: Kern suchen …")
                _kdir = os.path.join(work_dir, "komet")
                # Je registriertem Frame die ORIGINAL-Aufnahme: der Dateiname traegt den Index
                # (reg_0007.tif -> paths[7]), so wie es die Belichtungszeiten weiter unten auch
                # machen. Faellt einer heraus, bleibt die Zuordnung trotzdem richtig.
                try:
                    _zeit_quellen = [paths[int(os.path.basename(p)[4:8])] for p in aligned]
                except (ValueError, IndexError):
                    _zeit_quellen = None
                # Die ORIGINALE fuer die Zeitachse mitgeben: `aligned` sind registrierte
                # TIFFs ohne DATE-OBS, und ohne die echten Zeitstempel rechnet die Bahn ueber
                # die Bildnummer — bei Wolkenpausen sitzt der Kern dann falsch.
                _komet_erg, _kinfo = _komet.stack_auf_kern(aligned, _kdir,
                                                           method=args.astro_method,
                                                           kappa=args.astro_kappa,
                                                           zeit_paths=_zeit_quellen)
                shutil.rmtree(_kdir, ignore_errors=True)
                if _komet_erg is None:
                    print("  (kein Kern gefunden — normales Stacken)", file=sys.stderr)
            except Exception as e:
                print(f"  (Kometen-Stacking uebersprungen: {e})", file=sys.stderr)
        _komet_angewandt = _komet_erg is not None
        if _komet_erg is not None:
            result = _komet_erg
        else:
            # Gemischte Belichtungszeiten: die Zeiten aus den Headern mitgeben. Ohne sie
            # vergleicht das Sigma-Clipping ein 60-s-Sub mit einem 300-s-Sub und hält das kurze
            # für einen Ausreisser — es verschwendet sein Verwurfsbudget auf die kurzen Subs und
            # lässt dafür echte Störungen stehen. Gemessen (12 Subs, ein Satellit): Rest der
            # Spur 0,0423 ohne, 0,0161 mit Zeiten.
            _zeiten = [_belichtung(paths[int(os.path.basename(p)[4:8])]) for p in aligned]
            _gewicht = getattr(args, "astro_weight", False)
            if all(z for z in _zeiten) and max(_zeiten) / min(_zeiten) > 1.05:
                if not _gewicht:
                    # Skalieren OHNE Gewichtung kostet SNR (gemessen 87 auf 66), weil die
                    # hochskalierten kurzen Subs ihr Rauschen mitbringen und dann gleich viel
                    # zählen. Zusammen ergibt es 86 bei gleichzeitig bester Störungsunterdrückung.
                    print("  gemischte Belichtungszeiten erkannt — SNR-Gewichtung wird "
                          "mitgeschaltet (ohne sie kostet das Angleichen Rauschabstand)")
                    _gewicht = True
            else:
                _zeiten = None
            result, stack_info = astro.stack(aligned, method=args.astro_method, kappa=args.astro_kappa, normalize=True,
                                 local_norm=getattr(args, "astro_local_norm", False),
                                 weight=_gewicht, belichtungen=_zeiten, preview_cb=_preview_cb,
                                 return_info=True)
    binf = int(getattr(args, "astro_bin", 1) or 1)
    if binf > 1:
        result = astro.bin_image(result, binf)
        if stack_info is not None:
            h, w = result.shape[:2]
            coverage = stack_info["coverage"][:h * binf, :w * binf]
            stack_info["coverage"] = coverage.reshape(h, binf, w, binf).all(axis=(1, 3))
            stack_info["report"].update(post_binning=binf,
                coverage_fraction=float(stack_info["coverage"].mean()))
        if drizzle_info is not None:
            h, w = result.shape[:2]
            channels = drizzle_info["coverage_channels"][:h * binf, :w * binf]
            channels = channels.reshape(h, binf, w, binf, 3).all(axis=(1, 3))
            drizzle_info["coverage_channels"] = channels
            drizzle_info["coverage"] = channels.all(axis=2)
            weights = drizzle_info["weights"][:h * binf, :w * binf]
            drizzle_info["weights"] = weights.reshape(h, binf, w, binf, 3).sum(axis=(1, 3))
            drizzle_info["report"].update(post_binning=binf, output_shape=list(result.shape),
                output_pixel_area=(binf / drizzle) ** 2,
                coverage_fraction=float(drizzle_info["coverage"].mean()),
                channel_coverage_fraction=channels.mean(axis=(0, 1)).tolist())
            drizzle_info["report"]["quality_status"] = ("coverage_complete_not_quality_validated"
                if drizzle_info["coverage"].all() else "coverage_incomplete")
            drizzle_info["report"]["warnings"] = ([] if drizzle_info["coverage"].all() else [
                "Nach Binning nur %.2f %% vollständig farbig belegt; mehr verschiedene Ditherpositionen oder normalen Stack verwenden."
                % (100 * drizzle_info["coverage"].mean())])
        print(f"  {binf}×-Binning → {result.shape[1]}×{result.shape[0]} (besseres SNR, rundere Sterne)")
    used_paths = (drizzle_info["report"]["source_files"] if drizzle_info is not None
                  else [paths[int(os.path.basename(p)[4:8])] for p in aligned])
    if input_observation is not None:
        observation_metadata.verify_sources(input_observation)
    reference_path = (drizzle_info["report"]["reference"] if drizzle_info is not None
                      else astro._ref_path(paths, _bestref))
    observation = (observation_metadata.build_metadata(used_paths, reference_path,
        combination="drizzle_weighted_mean" if drizzle_info is not None else args.astro_method,
        output_bin=binf, drizzle_scale=drizzle)
        if all(os.path.splitext(p)[1].lower() in FITS_EXTS for p in [*used_paths, reference_path]) else None)
    processing = {"native_registration": True,
        "comet_recentered": bool(not drizzle_true and _komet_erg is not None),
        "normalization": "none" if drizzle_true else "local_background" if getattr(args, "astro_local_norm", False) else "additive_background",
        "exposure_rescaled": bool(not drizzle_true and stack_info is not None and _zeiten is not None),
        "snr_weighted": bool(not drizzle_true and stack_info is not None and _gewicht),
        "calibration_validation": getattr(args, "calibration_report", {}),
        "cosmetic_correction": bool(cosmetic),
        "banding_correction": float(getattr(args, "astro_banding", 0.0) or 0.0)}
    if observation is not None:
        observation["processing"] = processing
    # HIER, nicht erst in `_astro_write`: der Messbericht weiter unten misst `result`. Schnitte
    # man erst spaeter, wuerde weiter ueber den verrauschten Rand gemessen — und das Regelwerk
    # gaebe seinen Rat auf verdorbenen Zahlen (gemessen: Gradient 41,9 % statt 24,7 %,
    # G/R 0,68 am Rand gegen 0,96 in der Mitte).
    result, stack_info, drizzle_info = _zuschnitt_auf_beitraege(
        result, stack_info, args, drizzle_info)
    out = _astro_write(result, work_dir, used_paths, args, astro,
        drizzle_info=drizzle_info, stack_info=stack_info, observation=observation)
    from constants import VERSION
    report = {"version": VERSION, "input_frames": len(original_paths),
              "quality_kept": len(paths), "registered_frames": len(used_paths),
              "source_files": [os.path.basename(p) for p in used_paths],
              "integration_seconds": sum(_gesamtbelichtung(p) or 0 for p in used_paths),
              "method": "drizzle_weighted_mean" if drizzle_info is not None else args.astro_method,
              "calibration": {k: bool(getattr(args, k, None)) for k in ("dark", "flat", "bias")},
              "calibration_validation": getattr(args, "calibration_report", {}),
              "warnings": (["No dark/flat/bias calibration frames supplied"]
                           if dark is None and flat is None and bias is None else [])}
    if drizzle_info is not None:
        report["drizzle"] = drizzle_info["report"]
        report["warnings"].append("Drizzle uses an area-weighted mean without sigma/cosmic-ray rejection.")
        if _kosmetik_wegen_drizzle_aus:
            report["warnings"].append(
                "Cosmetic hot-pixel and banding correction were disabled: true CFA drizzle "
                "operates on the raw sensor samples.")
        if not drizzle_info["coverage"].all():
            report["warnings"].append("Uncovered channel samples remain zero placeholders; use coverage and drizzle weights.")
    if stack_info is not None:
        report["sampling"] = stack_info["report"]
    report["observation_report"] = "observation_report.json"
    with open(os.path.join(out, "processing_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("  Ergebnis: %d von %d Aufnahmen, %.1f Minuten Gesamtbelichtung." %
          (len(used_paths), len(original_paths), report["integration_seconds"] / 60))

    # --- Messbericht und Rat ---------------------------------------------------------
    # Gemessen wird am LINEAREN Stapel, vor jeder Streckung: danach waeren Median, Rauschen
    # und Kanalverhaeltnisse verzerrt und der Bericht wertlos. Faellt das hier aus, ist der
    # Stapel trotzdem fertig — ein Bericht ist eine Zugabe, kein Teil des Ergebnisses.
    try:
        import messbericht
        import regeln
        _b = messbericht.erstellen(result, pfad=(used_paths[0] if used_paths else None),
                                   paths=used_paths, log=lambda *a, **k: None)
        # Ringtiefe und Hoffarbe gehoeren ans ERGEBNIS, nicht an den Rohstapel. Sie suchen
        # die Ringe der Dekonvolution — und die laeuft erst in `_astro_write`, also NACH
        # dieser Messung. Am Rohstapel gemessen konnten die beiden Regeln den Fehler, fuer
        # den sie gebaut wurden, gar nicht sehen. Belegt an M51: `ringtiefe` war ueber drei
        # verschiedene Durchgaenge auf 16 Stellen identisch, obwohl die Ergebnisbilder sich
        # unterschieden. Am fertigen 32-bit-Linear gemessen ergaben dieselben drei:
        #     ohne Kanal-Riegel        -139 % des Himmels, Hoffarbe unbestimmt (schwarzer Ring)
        #     Riegel aus EINER Flaeche  -29 %,             Hoffarbe 2,821  <- violett
        #     Riegel je Kanal            +4 %,             Hoffarbe 0,617  (Natur: 0,681)
        # Gelesen wird die geschriebene Datei, nicht ein Zwischenstand im Speicher: was
        # beurteilt wird, soll das sein, was auch ankommt.
        _b.update(_hoefe_am_ergebnis(out, messbericht))
        # Es zaehlt, was TATSAECHLICH passiert ist, nicht der Schalter. Findet sich kein Kern,
        # wird normal auf die Sterne gestapelt — dann sind sie rund und die Regeln zu
        # Sternform und Hintergrund gelten wieder.
        # Was bei diesem Durchgang schon lief, darf nicht noch einmal empfohlen werden.
        # Der Bericht misst den ROHEN Stapel; ohne diese Liste empfiehlt das Regelwerk
        # `--bg-extract`, obwohl die Hintergrund-Entfernung gerade gelaufen ist.
        _bereits = [s for s, an in (
            ("--bg-extract", getattr(args, "bg_extract", False)),
            ("--astro-cosmetic", getattr(args, "astro_cosmetic", False)),
            ("--astro-deconv", getattr(args, "astro_deconv", False)),
            ("--astro-synthstar", getattr(args, "astro_synthstar", False)),
            ("--astro-denoise", float(getattr(args, "astro_denoise", 0.0) or 0.0) > 0),
            ("--astro-starless-stretch", getattr(args, "astro_starless_stretch", None)),
        ) if an]
        _r = regeln.pruefen(_b, komet=bool(_komet_angewandt), bereits=_bereits)
        with open(os.path.join(out, "messbericht.json"), "w", encoding="utf-8") as f:
            json.dump({"bericht": _b,
                       "raete": [dict(x._asdict()) for x in _r],
                       "einstellungen": regeln.einstellungen(_r)},
                      f, ensure_ascii=False, indent=2)
        print()
        print(messbericht.text(_b))
        print()
        print(regeln.text(_r))
        _schalter = regeln.einstellungen(_r)
        if _schalter:
            print()
            # Zwei Zeilen mit Absicht. Die erste ist fuer Menschen. Die zweite ist ein Marker
            # nach dem PREVIEW:-Prinzip — die Oberflaeche liest die Schalter daraus, statt eine
            # deutsche Formulierung zu erkennen, die sich bei der naechsten Uebersetzung aendert.
            # Das Wort "Vorschlag:" ist hier bewusst NICHT verwendet: die GUI deutet jede Zeile
            # damit als Begruendung und wuerde dem Benutzer sonst rohe Schalter als Grund zeigen.
            print("  Empfohlene Einstellungen: " + " ".join(_schalter))
            print("RAT:" + " ".join(_schalter))

        # Freier Wunsch -> Sprachmodell (Stufe 3). Nur wenn beides da ist: ein Wunsch und ein
        # Endpunkt. Das Regelwerk bleibt die Autoritaet; das Modell ergaenzt und ueberstimmt
        # nicht — deshalb steht sein Vorschlag NEBEN dem Rat und ersetzt ihn nicht.
        _wunsch = str(getattr(args, "wish", "") or "").strip()
        _endpunkt = getattr(args, "vlm_endpoint", None)
        if _wunsch and _endpunkt:
            import berater
            _bv = berater.fragen(messbericht.text(_b), regeln.text(_r), _wunsch,
                                 _endpunkt, model=getattr(args, "vlm_model", None),
                                 api_key=getattr(args, "vlm_key", None))
            _bt = berater.text(_bv)
            if _bt:
                print()
                print(_bt)
            if _bv["einstellungen"]:
                print("WUNSCH:" + " ".join(_bv["einstellungen"]))
    except Exception as e:
        # Nicht verschlucken. Ein stiller Fehler hier hiesse: der Bericht fehlt und niemand
        # merkt es — genau die Sorte Fehler, die in diesem Projekt am meisten gekostet hat.
        print("  Messbericht nicht erstellt: %s" % e)

    # Export-Ziele und Web-JPG. Beides fehlte im Astro-Modus vollstaendig — dem Hauptmodus
    # des Programms. `--export instagram,whatsapp,...` und `--web-jpg` wurden angenommen,
    # standen in der Hilfe und taten nichts; es kam nicht einmal eine Meldung.
    #
    # Exportiert wird NUR das fertige, gestreckte Bild. Im selben Ordner liegen die linearen
    # Zwischenstaende (16- und 32-bit-TIFF); ein Instagram-JPG davon waere praktisch schwarz.
    _fertig = None
    try:
        _fertig = next(f for f in sorted(os.listdir(out)) if f.lower().endswith("_astro.jpg"))
    except (StopIteration, OSError):
        _fertig = None
    if _fertig is None and (getattr(args, "web_jpg", False) or getattr(args, "export", None)):
        print("  (Export uebersprungen: das fertige Bild wurde nicht gefunden)",
              file=sys.stderr)
    elif _fertig is not None:
        if getattr(args, "web_jpg", False):
            export_web_jpg(out, os.path.join(work_dir, "export"), only=_fertig)
        if getattr(args, "export", None):
            export_targets(out, os.path.join(work_dir, "export"), args.export, only=_fertig)
    shutil.rmtree(reg_dir, ignore_errors=True)
    return out


def _fits_zahl(pfad, *felder):
    """Ein Zahlenfeld aus einem FITS-Header lesen. Gibt None zurück, wenn es nicht geht —
    JPEG/TIFF haben keinen Header, und das ist kein Fehler, sondern der Normalfall."""
    if not pfad or os.path.splitext(pfad)[1].lower() not in (".fit", ".fits", ".fts"):
        return None
    try:
        from astropy.io import fits
        h = fits.getheader(pfad)
    except Exception:
        return None
    for n in felder:
        if n in h:
            try:
                return float(h[n])
            except (TypeError, ValueError):
                pass
    return None


def _belichtung(pfad):
    """Die Belichtungszeit DIESER Aufnahme. Fuer Dark-Skalierung und Pegelangleich.

    Bewusst NICHT TOTALEXP: ein fertiger Stapel ist ein Mittelwert seiner Subs und hat
    denselben Signalpegel wie ein einzelner Sub. Wer ihn auf TOTALEXP hochskaliert, macht ihn
    um den Faktor der Sub-Anzahl zu hell.
    """
    return _fits_zahl(pfad, "EXPTIME", "EXPOSURE")


def _gesamtbelichtung(pfad):
    """Wie viel Licht steckt in dieser Datei? Fuer den BERICHT, nicht fuers Rechnen.

    Der Seestar schreibt in seine fertigen Stapel `STACKCNT` und `TOTALEXP`. Ohne diese Felder
    meldete ForgePix fuer sechs zusammengefasste Ergebnisse von M 42 „3 Minuten
    Gesamtbelichtung" — tatsaechlich stecken darin 11940 s, also 199 Minuten. Ein Faktor 66.
    """
    return _fits_zahl(pfad, "TOTALEXP") or _fits_zahl(pfad, "EXPTIME", "EXPOSURE")


def _ccd_temp(pfad):
    return _fits_zahl(pfad, "CCD-TEMP", "SET-TEMP")


def _detect_dualband(paths):
    """Dual-Band/Schmalband-Filter aus dem FITS-Header (FILTER-Keyword) erkennen, falls vorhanden.
    Greift nur, wenn der Aufnahme-Filter in den Metadaten steht (viele Setups schreiben ihn NICHT)."""
    try:
        from astropy.io import fits
    except Exception:
        return False
    nb = ("dual", "duo", "extreme", "enhance", "oiii", "o3", "ha+", "ha/", "sho", "hoo",
          "triband", "tri-band", "narrowband", "schmalband", "alp-t", "alpt", "multi-narrow")
    for p in paths[:1]:
        if os.path.splitext(p)[1].lower() not in (".fit", ".fits", ".fts"):
            return False
        try:
            filt = str(fits.getheader(p).get("FILTER", "")).lower()
        except Exception:
            return False
        if filt and any(k in filt for k in nb):
            print(f"  Dual-Band/Schmalband-Filter erkannt (FILTER={filt}) — Grün-Entfernung aus")
            return True
    return False


def aufnahmefilter(args, paths):
    """Den verwendeten Aufnahmefilter bestimmen: --filter, sonst aus dem FITS-Feld FILTER.

    Warum das zaehlt: der Filter entscheidet, WELCHE Emissionslinien ueberhaupt ankommen.
    Ein Dual-Band-Filter laesst Ha und OIII durch und sonst nichts — eine SHO-Palette daraus
    ist synthetisch, weil SII gar nicht gemessen wurde. Ausserdem haengt der Startwert der
    Ha/OIII-Entmischung an der Bandbreite. Gibt ein Filter-Objekt oder None zurueck.
    """
    import filters as _flt
    wahl = str(getattr(args, "aufnahmefilter", "auto") or "auto").strip().lower()
    if wahl and wahl != "auto":
        f = _flt.hole(wahl)
        if f is None:
            print(f"  Unbekannter Filter '{wahl}' — --filter-liste zeigt alle. Weiter als Breitband.",
                  file=sys.stderr)
        return f
    # automatisch aus dem Header des ersten FITS
    for pfad in paths[:1]:
        if os.path.splitext(pfad)[1].lower() not in FITS_EXTS:
            return None
        try:
            from astropy.io import fits as _fits
            roh = _fits.getheader(pfad).get("FILTER", "")
        except Exception:
            return None
        f = _flt.aus_header(roh)
        if f is not None:
            print(f"  Filter erkannt: {f.name}  (FITS-Feld FILTER={roh!r})")
        return f
    return None


def _dualband_view(result, palette, astro, filt=None, unmix=None):
    """Dual-Band-Vorschau nach gewählter Palette: hoo (rot+teal), sho (gold+blau),
    foraxx (dynamisch) oder bicolor (synth. Grün, Cannistra). Default hoo.

    `filt` ist der erkannte Aufnahmefilter: daraus kommt der Startwert der Entmischung, und
    er sagt, ob die gewaehlte Palette ueberhaupt eine physikalische Grundlage hat."""
    if filt is not None and not filt.ist_dualband:
        raise ValueError("Die Hα/OIII-Palette benötigt einen Filter mit beiden Linien.")
    if unmix is None:
        unmix = filt.unmix if filt is not None else 0.20
    unmix = float(max(0.0, min(0.5, unmix)))
    if palette == "sho":
        return astro.dualband_sho(result, unmix)
    if palette == "foraxx":
        return astro.dualband_foraxx(result, unmix)
    if palette == "bicolor":
        return astro.dualband_bicolor(result, unmix)
    return astro.dualband_hoo(result, unmix)


def _use_ha_oiii_preview(args, paths, filt):
    """An explicit/recognized filter takes precedence over filename heuristics."""
    if filt is not None:
        return filt.ist_dualband
    return bool(getattr(args, "dualband", False)) or _detect_dualband(paths)


def _maybe_upscale(result, args):
    """Optionales KI-2×-Upscaling (Real-ESRGAN, lokal). Graceful: ohne onnxruntime/Modell oder
    bei --upscale aus bleibt das Ergebnis unverändert."""
    if not getattr(args, "upscale", False):
        return result
    try:
        import superres
        if not superres.available():
            print("  (Upscaling übersprungen — onnxruntime/Modell nicht installiert)", file=sys.stderr)
            return result
        was16 = result.dtype == np.uint16
        f = result.astype(np.float32) / (65535.0 if was16 else 255.0)
        up = superres.upscale(f, log=log_print)
        return (up * (65535.0 if was16 else 255.0)).astype(result.dtype)
    except Exception as e:
        print(f"  (Upscaling übersprungen: {e})", file=sys.stderr)
        return result


def _groesstes_rechteck(maske):
    """Groesstes achsenparalleles Rechteck, das nur aus True besteht. Gibt (y0, y1, x0, x1).

    Klassisches Histogramm-Verfahren, O(h*w). Der naheliegende Greedy-Ansatz — immer die
    duennste der vier Kanten abtragen — geht hier schief: eine duenne ECKE gehoert zu zwei
    Kanten, die betroffene Kante sieht darum dauerhaft schlecht aus und wird bis zur
    Flaechengrenze abgetragen. An einer Karte ganz OHNE Feldrotation gemessen kam so ein
    Streifen von 122..256 statt des vollen Bildes heraus.
    """
    h, w = maske.shape[:2]
    hoehen = np.zeros(w, np.int32)
    bestes = (0, 0, 0, 0, 0)
    for y in range(h):
        hoehen = np.where(maske[y], hoehen + 1, 0)
        stapel = []
        for x in range(w + 1):
            hier = int(hoehen[x]) if x < w else 0
            start = x
            while stapel and stapel[-1][1] >= hier:
                sx, sh = stapel.pop()
                flaeche = sh * (x - sx)
                if flaeche > bestes[0]:
                    bestes = (flaeche, y - sh + 1, y + 1, sx, x)
                start = sx
            stapel.append((start, hier))
    return bestes[1:] if bestes[0] else None


def _naechte_melden(frames, behalten, paths, log=print):
    """Sagen, wenn die Verwuerfe sich auf einzelne Naechte ballen.

    Die Einzelzeilen der Sub-Bewertung sind wahr, aber sie zeigen das Muster nicht. An echten
    Daten gesehen (M51, 340 Aufnahmen aus 5 Naechten): 136 Zeilen "heller Hintergrund" — und
    nirgends stand, dass damit **eine ganze Nacht komplett** herausfiel, viereinhalb von elf
    Stunden. Der 06.04.2023 war Vollmond, der Himmel dort 3,4-mal so hell wie in den anderen
    Naechten. Die Verwerfung war richtig; unsichtbar war sie trotzdem.
    """
    if not frames:
        return
    try:
        import vorpruefung
    except ImportError:
        return
    behalten_set = {os.path.abspath(x) for x in (behalten or [])}
    try:
        # In EINEM Zug lesen, nicht je Datei einzeln: bei 340 Aufnahmen waeren das 340
        # separate Oeffnungsvorgaenge fuer eine Zeile Kopfdaten.
        koepfe = vorpruefung.kopfdaten(paths, max_dateien=len(paths),
                                       log=lambda *a, **k: None)
    except Exception:
        return
    if len(koepfe) != len(paths):
        return
    nach_nacht = {}
    for pfad, kopf in zip(paths, koepfe):
        nacht = str((kopf or {}).get("DATE-OBS", ""))[:10]
        if not nacht:
            continue
        eintrag = nach_nacht.setdefault(nacht, [0, 0])
        eintrag[0] += 1
        if os.path.abspath(pfad) in behalten_set:
            eintrag[1] += 1
    if len(nach_nacht) < 2:
        return
    verloren = [(n, v[0]) for n, v in sorted(nach_nacht.items()) if v[1] == 0]
    if verloren:
        for nacht, anzahl in verloren:
            log("  Die Nacht %s faellt VOLLSTAENDIG heraus: alle %d Aufnahmen verworfen."
                % (nacht, anzahl))
        log("  Ist das nicht gewollt, war der Himmel dort vermutlich heller (Mond) — dann "
            "diese Nacht getrennt stapeln statt sie zu verlieren.")
    else:
        schwach = [(n, v) for n, v in sorted(nach_nacht.items())
                   if v[0] >= 5 and v[1] < 0.5 * v[0]]
        for nacht, v in schwach:
            log("  Aus der Nacht %s bleibt weniger als die Haelfte uebrig (%d von %d)."
                % (nacht, v[1], v[0]))


def drizzle_ohne_zuschnitt_gesperrt(args):
    """Welche angeforderten Schritte ein Drizzle-Lauf OHNE Zuschnitt gleich verweigern wird.

    `_astro_write` lehnt Hintergrundkorrektur, Dekonvolution, Sternkorrektur und Entrauschen
    ab, sobald die Abdeckung Luecken hat — und ohne Zuschnitt bleiben die Luecken stehen. Die
    Ablehnung kommt aber erst NACH dem Drizzle; an M51 nach rund zwei Stunden, ohne eine
    einzige geschriebene Datei. Diese Liste erlaubt, VORHER zu warnen. Leer heisst: nichts zu
    befuerchten (Zuschnitt an, oder keiner der vier Schritte angefordert).
    """
    if getattr(args, "autocrop", True):
        return []
    return [name for name, an in (
        ("Hintergrundkorrektur", getattr(args, "bg_extract", False)),
        ("Dekonvolution", getattr(args, "astro_deconv", False)),
        ("Sternkorrektur", getattr(args, "astro_synthstar", False)),
        ("Entrauschen", float(getattr(args, "astro_denoise", 0.0) or 0.0) > 0)) if an]


def _zuschnitt_auf_beitraege(result, stack_info, args, drizzle_info=None):
    """Den Rahmen wegschneiden, in dem nur wenige Aufnahmen beigetragen haben.

    Beim Ausrichten wandern die Aufnahmen gegeneinander. Am Bildrand tragen darum nur wenige
    Subs bei, und diese Pixel rauschen entsprechend staerker. An einem echten Stapel gemessen
    (IC 434, 133 von 224 Subs, Seestar S30): die aeusseren 5 px rauschen **1,6-mal** so stark
    wie die Mitte, bei 80 px noch 1,3-mal. Nach dem Strecken wird daraus ein sichtbarer
    blau-roter Saum. Die Abdeckungsmaske ist binaer ("mindestens eine Aufnahme") und sieht den
    Abfall gar nicht; `--autocrop` ist als Standard-an dokumentiert, wurde im Astro-Modus aber
    ueberhaupt nicht angewandt (nur im Makro- und Mosaik-Modus).

    Der Saum verdirbt nicht nur den Anblick, sondern auch die **Messung** — und damit den Rat,
    den das Regelwerk daraus ableitet. Am ausgelieferten Bild nachgerechnet:

        ganzes Bild           Gradient 41,9 %     Rand oben  G/R 0,680
        40 px Rand abgezogen  Gradient 24,7 %     Mitte      G/R 0,963

    Darum wird hier zugeschnitten, BEVOR der Messbericht entsteht.

    Gibt `(result, stack_info)` zurueck. Ist nichts zu schneiden, bleibt beides unveraendert —
    ein zweiter Aufruf tut darum nichts mehr.
    """
    # Wieviel Beitrag die duennste Stelle im behaltenen Bild mindestens haben muss. Das Rauschen
    # geht mit 1/Wurzel(n): 0,8 heisst hoechstens das 1,12-fache Rauschen am Rand.
    _ANTEIL = 0.8
    if not getattr(args, "autocrop", True):
        return result, stack_info, drizzle_info
    # Beide Wege liefern dasselbe: wieviel Beitrag steht hinter jedem Pixel. Beim Drizzle
    # heisst es `weights` und hat einen Wert je Kanal — dort zaehlt der schwaechste.
    _anzahl = None
    _aus_drizzle = False
    if stack_info is not None:
        _anzahl = stack_info.get("beitraege")
    if _anzahl is None and drizzle_info is not None:
        _w = drizzle_info.get("weights")
        if _w is not None:
            _w = np.asarray(_w, np.float32)
            _anzahl = _w.min(axis=2) if _w.ndim == 3 else _w
            _aus_drizzle = True
    if _anzahl is None:
        if stack_info is not None or drizzle_info is not None:
            print("  Zuschnitt nicht moeglich: das Stapelverfahren liefert keine "
                  "Beitragszahl je Pixel.")
        return result, stack_info, drizzle_info
    if not np.isfinite(_anzahl).any():
        print("  Zuschnitt nicht moeglich: die Beitragszahl enthaelt keine gueltigen Werte.")
        return result, stack_info, drizzle_info

    _voll = np.asarray(_anzahl, np.float32)
    _hoch, _breit = _voll.shape[:2]
    # Die Sigma-Rejection verwirft ueberall verstreute EINZELpixel. Die duerfen den Zuschnitt
    # nicht steuern — sie sagen nichts ueber die Abdeckung, sondern ueber einen Satelliten oder
    # ein Hotpixel an dieser Stelle. Ein 3x3-Median raeumt sie weg und laesst den geometrischen
    # Randabfall unveraendert; an einer gleichmaessigen Karte mit 3,3 %% Loechern gemessen: das
    # Minimum steigt von 18 auf 60 von 60, eine lineare Rampe aendert sich nicht.
    # Ohne diesen Schritt schnitt das Verfahren selbst eine voellig gleichmaessige Karte bis an
    # die Flaechengrenze zusammen.
    _glatt = cv2.medianBlur(_voll, 3)
    # Bezug ist das 99. Perzentil, nicht das Maximum: ein einzelnes Ausreisserpixel darf die
    # Schwelle nicht fuer das ganze Bild verschieben.
    #
    # NICHT beim Drizzle. Die Beitragszahl des normalen Stapels ist glatt, ihr 99. Perzentil
    # ist der echte Hoechstwert. Die Drizzle-Gewichte sind es nicht: an M51 lag ihr
    # 99. Perzentil bei 12,82, der Median bei 11,63 — 10 % darueber. 80 % davon sind 88 % des
    # typischen Werts, und ganze Bereiche mit leicht weniger Gewicht fielen darunter. Behalten
    # wurden 30,4 % des Feldes, M51 lag ausserhalb, obwohl die Geometrie der 203 Aufnahmen
    # 93,3 % erlaubt. Mit dem Median als Bezug, sonst unveraendert: 91,6 %. Median-Filter oder
    # weichere Erosion halfen dagegen nicht (hoechstens 38,8 %) — es war der Bezug, nicht das
    # Rauschen.
    if _aus_drizzle and (_glatt > 0).any():
        _grenze = _ANTEIL * float(np.median(_glatt[_glatt > 0]))
    else:
        _grenze = _ANTEIL * float(np.percentile(_glatt, 99.0))
    # Auf einer verkleinerten Maske suchen — bei 1920x1080 waeren es sonst zwei Millionen
    # Schleifendurchlaeufe. `erode` macht eine Zelle nur dann gut, wenn ihre ganze Umgebung gut
    # ist; verkleinert wird also konservativ.
    _k = max(1, min(_hoch, _breit) // 300)
    _maske = (_glatt >= _grenze).astype(np.uint8)
    if _k > 1:
        _maske = cv2.erode(_maske, np.ones((_k, _k), np.uint8))[::_k, ::_k]
    _kasten = _groesstes_rechteck(_maske.astype(bool))
    if _kasten is None:
        print("  Zuschnitt uebersprungen: nirgends erreichen die Beitraege %.0f %% — die "
              "Abdeckung ist ueberall duenn." % (100 * _ANTEIL))
        return result, stack_info, drizzle_info
    y0, y1, x0, x1 = (_kasten[0] * _k, min(_kasten[1] * _k, _hoch),
                      _kasten[2] * _k, min(_kasten[3] * _k, _breit))
    _warum = ""
    if (y1 - y0) * (x1 - x0) < 0.5 * _hoch * _breit:
        _warum = (" Mehr als die Haelfte waere weggefallen — das deutet auf starke "
                  "Bildfeldrotation oder grosse Dither-Spruenge hin.")

    if (y0, x0) == (0, 0) and (y1, x1) == (_hoch, _breit):
        return result, stack_info, drizzle_info

    _mitte = float(np.median(_glatt[_hoch // 3:2 * _hoch // 3, _breit // 3:2 * _breit // 3]))
    # Ohne den 1-Pixel-Rand messen: dort greift der 3x3-Median noch ueber das behaltene
    # Rechteck hinaus. An einer Ecke, an der zwei Randstreifen zusammenstossen, stellen die
    # Aussenpixel 5 von 9 Werten und gewinnen den Median. An einer Testkarte meldete die
    # Zeile dadurch "20 % der Mitte", obwohl im behaltenen Bereich kein Pixel unter 85 % lag.
    _innen = (_glatt[y0 + 1:y1 - 1, x0 + 1:x1 - 1] if (y1 - y0 > 2 and x1 - x0 > 2)
              else _glatt[y0:y1, x0:x1])
    _duenn = float(_innen.min())
    _faktor = (_mitte / max(_duenn, 1e-9)) ** 0.5 if _mitte > 0 else float("nan")
    result = result[y0:y1, x0:x1]
    if stack_info is not None:
        stack_info = dict(stack_info)
        stack_info["coverage"] = np.asarray(stack_info["coverage"])[y0:y1, x0:x1]
        stack_info["beitraege"] = _voll[y0:y1, x0:x1]
    if drizzle_info is not None:
        drizzle_info = dict(drizzle_info)
        for _feld in ("weights", "coverage", "coverage_channels"):
            _wert = drizzle_info.get(_feld)
            if _wert is not None:
                drizzle_info[_feld] = np.asarray(_wert)[y0:y1, x0:x1]
    print("  Zuschnitt: %d px oben, %d unten, %d links, %d rechts (%dx%d -> %dx%d, %.0f %% "
          "der Flaeche). Duennste Stelle jetzt %.0f %% der Mitte, dort rauscht es noch das "
          "%.2f-fache. %s"
          % (y0, _hoch - y1, x0, _breit - x1, _breit, _hoch, x1 - x0, y1 - y0,
             100.0 * (y1 - y0) * (x1 - x0) / (_hoch * _breit),
             100.0 * _duenn / max(_mitte, 1e-9), _faktor, _warum))
    return result, stack_info, drizzle_info


def _ki_modelle(args, log=print):
    """Welches eigene Modell fuer welchen Schritt? Gibt {Aufgabe: Modell-Kennung}.

    ForgePix bringt eigene Modelle mit (`assets/models`), aber der Stapel-Ablauf hat sie nie
    angefasst: `focus_cull_stack.py` importierte `ai_restore` an keiner Stelle. Erreichbar
    waren sie nur ueber Dialoge in der Oberflaeche, ueber Rezepte und ueber `--model`. Wer
    stapelt, bekam sie also nie zu sehen — auch dann nicht, wenn das externe Werkzeug fehlte,
    das denselben Schritt haette machen sollen.

    Die Regel, nach der ausgewaehlt wird:

    * **Freigegeben** (`release_approved`) heisst **automatisch**. Dafuer ist die Freigabe da.
    * **Experimentell** heisst **nur auf ausdruecklichen Wunsch** (`--ki-experimentell`). Ein
      ungeprueftes Modell in jedes Bild zu rechnen waere genau die Art Fehler, die durchlaeuft
      und ein plausibles Ergebnis liefert.
    * `--ki-aus` schaltet alles ab, auch Freigegebenes.

    Heute ist keines der vier Modelle freigegeben, der Normalbetrieb aendert sich also nicht.
    Der Unterschied ist, dass es jetzt ueberhaupt einen Weg gibt: mit einem Schalter laufen
    sie im Ablauf mit, und sobald eines freigegeben wird, greift es von selbst.
    """
    if getattr(args, "ki_aus", False):
        return {}
    zwischenspeicher = getattr(args, "_ki_auswahl", None)
    if zwischenspeicher is not None:
        return zwischenspeicher
    auswahl = {}
    try:
        import ai_restore
        experimentell = bool(getattr(args, "ki_experimentell", False))
        for eintrag in ai_restore.list_models(getattr(args, "ki_modellordner", None)):
            aufgabe = eintrag.get("task")
            if aufgabe not in ai_restore.TASKS or not eintrag.get("available"):
                continue
            if not eintrag.get("release_approved") and not experimentell:
                continue
            # Bei mehreren Modellen fuer dieselbe Aufgabe: erst das freigegebene, dann das
            # mit mehr Kanaelen, dann alphabetisch. Ohne feste Reihenfolge entschied die
            # Reihenfolge des Verzeichnisscans — mit einem Mono- UND einem Farbmodell fuer
            # `denoise` haette derselbe Aufruf je nach Dateisystem ein anderes Ergebnis
            # geliefert, ohne dass es jemand erfaehrt.
            rang = (bool(eintrag.get("release_approved")),
                    int(eintrag.get("channels") or 1),
                    eintrag["id"])
            bisher = auswahl.get(aufgabe)
            if bisher is None or rang > bisher[0]:
                auswahl[aufgabe] = (rang, eintrag["id"], [] if bisher is None else bisher[2])
            if bisher is not None:
                # Die unterlegene Kennung mitfuehren, damit im Protokoll steht, wogegen
                # entschieden wurde.
                sieger = auswahl[aufgabe]
                verloren = bisher[1] if sieger[1] == eintrag["id"] else eintrag["id"]
                auswahl[aufgabe] = (sieger[0], sieger[1], sieger[2] + [verloren])
        for aufgabe, (_r, kennung, andere) in auswahl.items():
            if andere:
                log("  Mehrere KI-Modelle fuer %s: %s gewaehlt (statt %s)"
                    % (aufgabe, kennung, ", ".join(sorted(andere))))
        auswahl = {k: v[1] for k, v in auswahl.items()}
    except Exception as e:
        log("  (eigene KI-Modelle nicht verfuegbar: %s)" % e)
        auswahl = {}
    args._ki_auswahl = auswahl
    return auswahl


def _ki_anwenden(bild, aufgabe, args, staerke=None, log=print):
    """Ein eigenes Modell auf das Bild anwenden. Gibt (Ergebnis, True) oder (Bild, False).

    Faellt es aus, wird das gesagt und der klassische Weg genommen — nicht stillschweigend
    weitergelaufen. Wer eine KI-Verarbeitung anfordert und keine Wirkung sieht, haelt das
    Ergebnis sonst fuer gerechnet.
    """
    kennung = _ki_modelle(args, log).get(aufgabe)
    if not kennung:
        return bild, False
    try:
        import ai_restore
        if staerke is None:
            staerke = float(getattr(args, "ki_staerke", 0.5) or 0.5)
        log("  Eigenes KI-Modell fuer %s: %s (Staerke %.0f %%)"
            % (aufgabe, kennung, 100 * staerke))
        aus = ai_restore.restore(bild, kennung,
                                 model_dir=getattr(args, "ki_modellordner", None),
                                 strength=staerke, allow_experimental=True,
                                 log=lambda *a, **k: None,
                                 device=getattr(args, "ki_geraet", "auto"))
        return np.asarray(aus, np.float32), True
    except Exception as e:
        log("  (KI-Modell %s fehlgeschlagen: %s) -> klassischer Weg" % (kennung, e))
        return bild, False


def _hoefe_am_ergebnis(stack_dir, messbericht):
    """Ringtiefe und Hoffarbe am geschriebenen 32-bit-Linear nachmessen.

    Faellt es aus, bleiben die Werte vom Rohstapel stehen — ein unvollstaendiger Bericht ist
    besser als ein abgebrochener Lauf. Gibt ein Teil-Dict zurueck, das ueber den Bericht
    gelegt wird; ist nichts messbar, ist es leer und der Bericht bleibt, wie er war.
    """
    import glob as _glob
    treffer = sorted(_glob.glob(os.path.join(stack_dir, "*_astro_linear_32bit.tif")))
    if not treffer:
        return {}
    try:
        from constants import imread
        # imread liefert BGR — genau die Kanalordnung, in der `_ringfarbe` Kanal 0 durch
        # Kanal 1 teilt und "B/G" meint. Nicht drehen.
        fertig = imread(treffer[-1], cv2.IMREAD_UNCHANGED)
        if fertig is None:
            return {}
        fertig = fertig.astype(np.float32)
        return {"ringtiefe": messbericht._ringe(fertig),
                "ringfarbe": messbericht._ringfarbe(fertig),
                "hoefe_gemessen_an": os.path.basename(treffer[-1])}
    except Exception:
        return {}


def _astro_write(result, work_dir, paths, args, astro, *, drizzle_info=None,
                 stack_info=None, observation=None):
    """Astro-Ergebnis schreiben: optional Hintergrund-Extraktion, dann 16-bit-Linear +
    32-bit-Linear (GraXpert/StarNet/PixInsight) + gestreckte Vorschau-JPG."""
    # ZUERST zuschneiden, dann die Abdeckung pruefen. Die Pruefung unten verweigert
    # Hintergrund-Entfernung, Dekonvolution, Sternkorrektur und Entrauschen, sobald die
    # Abdeckung Luecken hat — und genau die schneidet dieser Schritt weg. Stand er dahinter,
    # schlossen sich Drizzle und Nachbearbeitung gegenseitig aus, obwohl beides zusammen der
    # empfohlene Weg fuer unterabgetastetes Material ist. (Ueber `run_astro` ist meist schon
    # zugeschnitten; dann findet dieser zweite Aufruf nichts mehr zu tun.)
    # Randstreifen wegschneiden, in denen nur wenige Aufnahmen beigetragen haben.
    #
    # Die Abdeckungsmaske ist binaer ("mindestens eine Aufnahme") und sieht diese Streifen
    # nicht. An einem echten Stapel aus 133 Aufnahmen gemessen: die aeusseren 5 px rauschen
    # 1,6-mal so stark wie die Mitte, bei 80 px noch 1,3-mal — nach dem Strecken ein sichtbarer
    # farbiger Saum. `--autocrop` ist als Standard dokumentiert, wurde im Astro-Modus aber
    result, stack_info, drizzle_info = _zuschnitt_auf_beitraege(
        result, stack_info, args, drizzle_info)

    if drizzle_info is not None:
        coverage_channels = np.asarray(drizzle_info["coverage_channels"], bool)
        if coverage_channels.shape != result.shape:
            raise ForgePixFehler("Drizzle-Abdeckungsmaske passt nicht zum Ergebnis.")
        if not coverage_channels.all() and any((getattr(args, "bg_extract", False),
                getattr(args, "astro_deconv", False), getattr(args, "astro_synthstar", False),
                float(getattr(args, "astro_denoise", 0.0) or 0.0) > 0)):
            raise ForgePixFehler("Der Drizzle-Stack enthält Abdeckungslücken. Hintergrundkorrektur, Dekonvolution, Sternkorrektur und Entrauschen für diesen Lauf deaktivieren; erst auf vollständig bedeckte Bereiche zuschneiden.")
    if stack_info is not None:
        coverage = np.asarray(stack_info["coverage"])
        if (coverage.shape != result.shape[:2] or not np.isin(coverage, (0, 1)).all()):
            raise ForgePixFehler("Die Stack-Abdeckungsmaske passt nicht zum Ergebnis.")
        if not coverage.all() and any((getattr(args, "bg_extract", False),
                getattr(args, "astro_deconv", False), getattr(args, "astro_synthstar", False),
                float(getattr(args, "astro_denoise", 0.0) or 0.0) > 0)):
            raise ForgePixFehler("Der Stack enthält Abdeckungslücken. Zuerst den linearen Stack speichern und auf vollständig bedeckte Bereiche zuschneiden, bevor Hintergrundkorrektur, Dekonvolution oder Entrauschen angewendet wird.")

    _filt = aufnahmefilter(args, paths)
    if _filt is not None and getattr(args, "dualband", False):
        import filters as _flt
        _ok, _hinweis = _flt.palette_ehrlich(_filt, getattr(args, "palette", "hoo"))
        if not _ok:
            print(f"  Hinweis: {_hinweis}")
    if getattr(args, "bg_extract", False):
        phase("background")
        backend = getattr(args, "astro_bg_backend", "own")
        gx_path = getattr(args, "graxpert_path", None)
        result, _ki = _ki_anwenden(result, "background", args)
        if _ki:
            backend = "erledigt"
        if backend == "erledigt":
            pass
        elif backend == "graxpert":
            try:
                import graxpert_engine
                if graxpert_engine.available(gx_path):
                    print("  Hintergrund/Gradient entfernen (GraXpert-AI) …")
                    result = graxpert_engine.run(result, os.path.join(work_dir, "graxpert"),
                                                 command="background-extraction",
                                                 gpu=getattr(args, "graxpert_gpu", False), path=gx_path)
                    if getattr(args, "astro_graxpert_denoise", False):
                        print("  Entrauschen (GraXpert-AI) …")
                        result = graxpert_engine.run(result, os.path.join(work_dir, "graxpert"),
                                                     command="denoising",
                                                     gpu=getattr(args, "graxpert_gpu", False), path=gx_path)
                else:
                    print("  GraXpert nicht gefunden → eigene Hintergrund-Entfernung")
                    result = astro.background_extract(result)
            except Exception as e:
                print(f"  GraXpert fehlgeschlagen ({e}) → eigene Hintergrund-Entfernung", file=sys.stderr)
                result = astro.background_extract(result)
        else:
            print("  Hintergrund/Gradient entfernen …")
            result = astro.background_extract(result)
    # Periodische Muster VOR der Dekonvolution: ein Streifenmuster wuerde von ihr sonst
    # mitgeschaerft und ist danach kaum noch zu fassen.
    _per = float(getattr(args, "astro_periodisch", 0.0) or 0.0)
    if _per > 0:
        try:
            import klassiker
            print("  Periodische Muster daempfen (Fourier-Kerbfilter) …")
            result, _ = klassiker.periodisch_entfernen(result, staerke=_per)
        except Exception as e:
            print(f"  (Fourier-Kerbfilter uebersprungen: {e})", file=sys.stderr)
    if getattr(args, "astro_deconv", False):
        result, _ki = _ki_anwenden(result, "deblur", args)
        if not _ki:
            print("  Dekonvolution (Richardson-Lucy, PSF aus Sternen) …")
            result = astro.deconvolve(result, iterations=getattr(args, "astro_deconv_iter", 15),
                                      star_protect=getattr(args, "astro_deconv_protect", 0.85),
                                      regularize=getattr(args, "astro_deconv_regularize", 0.0))
    if getattr(args, "astro_synthstar", False):
        # Auf den LINEAREN Daten, nicht auf dem gestreckten Bild: die Sternerkennung braucht
        # den linearen Kontrast, und der Fluss, den synthstar erhaelt, ist nur hier physikalisch
        # einer. Auf gestreckten Daten deckte die "Sternmaske" gemessen 65 % des Bildes ab und
        # das Neusetzen kostete 27 % des Gesamtflusses.
        print("  Sternformen neu setzen (rund, auf den linearen Daten) …")
        result = astro.synthstar(result)
    _dn = float(getattr(args, "astro_denoise", 0.0) or 0.0)
    if _dn > 0:
        # Luminanz-Rauschreduktion auf den LINEAREN Daten (vor dem Strecken — PixInsight-MMT-Prinzip):
        # Multi-Skalen-Soft-Threshold; sonst zieht der Stretch das Hintergrundrauschen ungebremst hoch.
        result, _ki = _ki_anwenden(result, "denoise", args, staerke=min(1.0, _dn))
        if not _ki:
            print(f"  Rauschreduktion (Multi-Skalen-Wavelet, Stärke {_dn:.2f}) …")
            import wavelet
            result = wavelet.wavelet_denoise(result.astype(np.float32), strength=_dn)
    # Eigene Bildformel als letzter Schritt am LINEAREN Stapel — vor Farbkalibrierung und
    # Streckung, weil dort die Kanalverhaeltnisse noch unverfaelscht sind. PixelMath war bisher
    # nur ein Handwerkzeug in der Oberflaeche; damit liess es sich weder skripten noch in einen
    # Ablauf einbauen, und das Regelwerk konnte nichts empfehlen.
    _pm = getattr(args, "astro_pixelmath", None)
    if _pm:
        try:
            import pixelmath
            try:
                _ausdruck, _was = pixelmath.rezept(_pm)
                print("  Bildformel, Rezept %r: %s" % (_pm, _was))
            except ValueError:
                _ausdruck = str(_pm)
            print("  Bildformel: %s" % _ausdruck)
            result = np.asarray(pixelmath.evaluate(_ausdruck, {"A": result}), np.float32)
        except Exception as e:
            # Nicht stillschweigend weiterlaufen: wer eine Formel angibt und keine Wirkung
            # sieht, haelt das Ergebnis fuer berechnet.
            raise ForgePixFehler("Bildformel fehlgeschlagen: %s" % e)
    stack_dir = os.path.join(work_dir, "stack")
    os.makedirs(work_dir, exist_ok=True)
    try:
        os.mkdir(stack_dir)
    except FileExistsError:
        import tempfile
        stack_dir = tempfile.mkdtemp(prefix="stack-", dir=work_dir)
    base = os.path.splitext(os.path.basename(paths[0]))[0]
    from astropy.io import fits
    import observation_metadata
    if observation is None and drizzle_info is not None:
        source_files = drizzle_info["report"]["source_files"]
        reference = drizzle_info["report"]["reference"]
        if all(os.path.splitext(p)[1].lower() in FITS_EXTS for p in [*source_files, reference]):
            observation = observation_metadata.build_metadata(source_files, reference,
                combination="drizzle_weighted_mean",
                output_bin=drizzle_info["report"].get("post_binning", 1),
                drizzle_scale=drizzle_info["report"]["scale"])
    science_header = fits.Header({"CREATOR": "ForgePix", "IMAGETYP": "MASTER LIGHT"})
    if observation is not None:
        observation_metadata.verify_sources(observation)
        science_header = observation_metadata.apply_to_header(science_header, observation)
    linear_evidence = []
    for source in observation.get("sources", []) if observation is not None else []:
        cards = source["metadata"]
        def card(key):
            value = cards.get(key, {})
            return None if value.get("duplicate") else value.get("value")
        if card("FPLINEAR") is False:
            linear_evidence.append("declared_nonlinear")
        elif "AI" in str(card("FPDOMAIN") or "").upper():
            linear_evidence.append("derived_ai_input")
        elif card("FPLINEAR") is True:
            linear_evidence.append("explicit_linear_header")
        elif (card("BAYERPAT") in ("RGGB", "BGGR", "GBRG", "GRBG")
              and str(card("IMAGETYP") or card("IMAGETYPE") or "").strip().upper() in ("LIGHT", "LIGHT FRAME")
              and isinstance(card("BITPIX"), int) and card("BITPIX") > 0):
            linear_evidence.append("raw_sensor_light_header_assumption")
        else:
            linear_evidence.append("unknown")
    if "declared_nonlinear" in linear_evidence:
        science_header["FPLINEAR"] = False
    elif linear_evidence and all(item in ("explicit_linear_header", "raw_sensor_light_header_assumption")
                                 for item in linear_evidence):
        science_header["FPLINEAR"] = True
    postprocessing = {key: bool(getattr(args, key, False)) for key in
                     ("bg_extract", "astro_deconv", "astro_synthstar")}
    postprocessing["astro_denoise"] = float(getattr(args, "astro_denoise", 0.0) or 0.0)
    science_header["FPPROC"] = (any(postprocessing.values()), "Post-integration pixel correction requested")
    science_header.add_history("ForgePix native export before display stretch; physical output units not inferred.")
    observation_report = (dict(observation) if observation is not None else {
        "format": "ForgePixObservationMetadataUnavailable", "schema_version": 1,
        "reason": "No verified actual FITS contributors and reference supplied."})
    observation_report["post_integration_corrections"] = postprocessing
    observation_report["output_units"] = "unknown; original integer input may have been normalized by dtype maximum"
    observation_report["pixel_gain_saturation_variance_qualified"] = False
    observation_report["display_stretch_applied_to_science_export"] = False
    observation_report["input_linearity_evidence"] = linear_evidence
    with open(os.path.join(stack_dir, "observation_report.json"), "x", encoding="utf-8") as stream:
        json.dump(observation_report, stream, indent=2, ensure_ascii=False, allow_nan=False)
    if stack_info is not None:
        import tifffile
        science_header["FPCOV"] = "coverage.tif"
        science_header.add_history("Coverage: accepted support in every channel after rejection and output binning.")
        tifffile.imwrite(os.path.join(stack_dir, "coverage.tif"), coverage.astype(np.uint8), metadata=None)
    if drizzle_info is not None:
        import tifffile
        result = result.copy()
        result[~coverage_channels] = 0
        science_header.update({"CREATOR": "ForgePix", "IMAGETYP": "MASTER LIGHT",
            "FPCOV": "coverage.tif", "FPDRZWGT": "drizzle_weights.tif",
            "FPDRZCOV": "coverage_channels.tif", "FPDRZKER": "SQUARE",
            "FPDRZSCL": drizzle_info["report"]["scale"], "FPDRZPFR": drizzle_info["report"]["pixfrac"],
            "FPDRZCFA": drizzle_info["report"]["cfa_preserved"],
            "FPPIXARE": drizzle_info["report"]["output_pixel_area"]})
        science_header.add_history("Square-drop weighted mean; missing samples require coverage/weight masks.")
        science_header.add_history("Brightness per reference pixel area; aperture sums need FPPIXARE.")
        science_header["NCOMBINE"] = len(drizzle_info["report"]["source_files"])
        drizzle_info["report"]["export_channel_order"] = "RGB"
        tifffile.imwrite(os.path.join(stack_dir, "coverage.tif"), drizzle_info["coverage"].astype(np.uint8), metadata=None)
        tifffile.imwrite(os.path.join(stack_dir, "coverage_channels.tif"), coverage_channels[..., ::-1].astype(np.uint8),
                         photometric="rgb", metadata=None)
        tifffile.imwrite(os.path.join(stack_dir, "drizzle_weights.tif"), drizzle_info["weights"][..., ::-1],
                         photometric="rgb", metadata=None)
        with open(os.path.join(stack_dir, "drizzle_report.json"), "w", encoding="utf-8") as stream:
            json.dump(drizzle_info["report"], stream, indent=2, ensure_ascii=False)
    lin = np.clip(result * 65535, 0, 65535).astype(np.uint16)
    imwrite(os.path.join(stack_dir, f"{args.prefix}{base}_astro_linear.tif"),
                lin, [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
    if getattr(args, "astro_starless_classic", False):     # A6: klassisch sternloses Nebelbild
        try:
            print("  Klassisches Star-Removal (morphologisch) …")
            starless, _smask = astro.remove_stars(result)
            sv = astro.autostretch(astro.remove_green_cast(astro.color_balance(starless, 1.0)))
            imwrite(os.path.join(stack_dir, f"{args.prefix}{base}_starless_classic.jpg"),
                        np.clip(sv * 255, 0, 255).astype(np.uint8), [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        except Exception as e:
            print(f"  (Star-Removal übersprungen: {e})", file=sys.stderr)
    try:
        import tifffile
        out32 = os.path.join(stack_dir, f"{args.prefix}{base}_astro_linear_32bit.tif")
        tiff_metadata = {"forgepix": True,
            "fits_header": science_header.tostring(sep="\n", endcard=False, padding=False)}
        if "FPLINEAR" in science_header:
            tiff_metadata["linear"] = science_header["FPLINEAR"]
        for key in ("FPCOV", "FPDRZWGT", "FPDRZCOV", "FPPIXARE"):
            if key in science_header:
                tiff_metadata[key] = science_header[key]
        tiff_options = {"metadata": None, "description": json.dumps(tiff_metadata)}
        tifffile.imwrite(out32, cv2.cvtColor(result.astype(np.float32), cv2.COLOR_BGR2RGB),
                         photometric="rgb", **tiff_options)
        print(f"  32-bit Linear (GraXpert/StarNet++/PixInsight): {out32}")
    except Exception as e:
        raise RuntimeError(f"32-bit-TIFF konnte nicht gespeichert werden: {e}") from e
    if getattr(args, "fits_out", False):
        try:
            from astropy.io import fits
            rgb = cv2.cvtColor(result.astype(np.float32), cv2.COLOR_BGR2RGB)
            data = np.moveaxis(rgb, -1, 0)            # (H,W,C) -> (C,H,W) FITS-Konvention
            outf = os.path.join(stack_dir, f"{args.prefix}{base}_astro_linear.fits")
            hdu = fits.PrimaryHDU(data.astype(np.float32), header=science_header)
            hdu.header["BSCALE"] = 1.0
            hdu.header["IMAGETYP"] = "MASTER LIGHT"
            hdu.header["CREATOR"] = "ForgePix"
            hdu.writeto(outf, overwrite=True)
            print(f"  FITS (32-bit linear): {outf}")
        except Exception as e:
            raise RuntimeError(f"FITS konnte nicht gespeichert werden: {e}") from e
    # Aufbereitung NUR fürs Vorschau-Bild (lineare Exports oben bleiben faithful für PixInsight).
    # Drei Regler: Farbkalibrierung · Aufhellung · Sättigung. Reihenfolge: manuell (CLI/GUI) hat
    # Vorrang, sonst schlägt die KI vor (wenn Server da), sonst Standardwerte.
    dualband = _use_ha_oiii_preview(args, paths, _filt)
    narrowband_data = _filt is not None and _filt.art in ("dualband", "multiband", "schmalband")
    if _filt is not None and "SII" in _filt.linien and "Ha" not in _filt.linien:
        print("  SII/OIII: RGB-Vorschau der aufgenommenen Kanäle; keine Ha/OIII- "
              "oder SHO-Rekonstruktion. Lineare Exporte bleiben erhalten.")
    man_color = float(getattr(args, "astro_color", -1.0))
    man_bright = float(getattr(args, "astro_bright", -1.0))
    man_sat = float(getattr(args, "astro_saturation", -1.0))
    color_s = man_color if man_color >= 0 else 1.0
    strength = man_bright if man_bright > 0 else 6.0
    sat = man_sat if man_sat > 0 else 1.05
    protect = True

    def _broadband(res):
        if narrowband_data:
            # OIII is measured in green/blue. Broadband white balance and SCNR
            # would remove actual narrowband signal, especially with SII/OIII.
            return res.copy()
        # Preview-only color balance before stretching. Auto is native aperture-based
        # stellar white balance; external SPCC must be explicitly selected.
        if getattr(args, "astro_pcc", False):
            try:
                import photometric
                hints = photometric.fits_hints(paths[0]) if paths else {}
                akey = getattr(args, "astrometry_key", None) or os.environ.get("ASTROMETRY_API_KEY")
                cal = photometric.run_pcc(res, hints=hints,
                                          prefer=getattr(args, "astro_pcc_backend", "auto"),
                                          oscsensor=getattr(args, "astro_oscsensor", None) or None,
                                          narrowband=getattr(args, "astro_narrowband", False),
                                          siril_path=getattr(args, "siril_path", None),
                                          astrometry_key=(akey or None))
            except Exception as e:
                print(f"  Stern-Farbabgleich fehlgeschlagen ({e}) → einfacher Vorschau-Farbabgleich", file=sys.stderr)
                cal = astro.color_balance(res, color_s)
        else:
            cal = astro.color_balance(res, color_s)
        out = astro.neutralize_background(astro.remove_green_cast(cal))
        # Sternkerne entsaettigen — im LINEAREN Bild, vor dem Strecken: die Kanalverhaeltnisse
        # der Flanke gelten nur hier unverfaelscht. Nach einer nichtlinearen Streckung waere
        # das Verhaeltnis verzerrt und die zurueckgeholte Farbe falsch.
        if getattr(args, "astro_unclip_stars", False):
            try:
                out = astro.unclip_stars(out)
            except Exception as e:
                print(f"  (Sternkern-Entsaettigung uebersprungen: {e})", file=sys.stderr)
        return out

    if args.astro_stretch:
        if getattr(args, "vlm_endpoint", None):
            try:
                preview = astro.autostretch(astro.color_balance(result, color_s))
                p = ai_astro_stretch_params(preview, args.vlm_endpoint, args.vlm_model,
                                            getattr(args, "vlm_key", None))
                if man_color < 0:
                    color_s = p["color"]
                if man_bright <= 0:
                    strength = p["strength"]
                if man_sat <= 0:
                    sat = p["saturation"]
                protect = p["protect_core"]
                print(f"  KI-Aufbereitung: Farbkalibrierung {color_s:.2f}, Aufhellung {strength:.0f}, "
                      f"Sättigung {sat:.2f}, Kern-Schutz {'an' if protect else 'aus'} — "
                      f"{p.get('rationale', '')}")
            except Exception as e:
                print(f"  (KI-Aufbereitung übersprungen: {e})", file=sys.stderr)
        # Dual-Band: Hα/OIII trennen → HOO (rot+teal), SHO (gold+blau) oder Foraxx (dynamisch).
        # Breitband läuft über _broadband (oben) — inkl. gewähltem Stern-Weißabgleich bei --astro-pcc.
        # (Hier stand eine zweite _broadband-Definition, die die echte PCC-Variante überschrieb.)
        if dualband:
            base_view = _dualband_view(result, getattr(args, "palette", "hoo"), astro,
                                        filt=_filt, unmix=getattr(args, "unmix", None))
        else:
            base_view = _broadband(result)
        _sm = getattr(args, "astro_stretch_mode", "asinh")

        def _kurve(x):
            if _sm == "mtf":
                return astro.mtf_stretch(x, saturation=sat)
            if _sm == "ddp":
                # DDP nach Okano: y = x/(x+k), k = Himmelspegel. Gemessen (synthetische Szene,
                # Nebel gegen Himmel): bei gleicher Ausbrenn-Menge (135 gegen 134 Pixel) der
                # 2,2-fache Nebelkontrast einer Gamma-Kurve — 0.18 gegen 0.083.
                return astro.ddp(x, schaerfe=getattr(args, "astro_ddp_schaerfe", 0.0))
            if _sm == "ghs":
                return astro.ghs_stretch(x, D=getattr(args, "astro_ghs_d", 2.5),
                                         b=getattr(args, "astro_ghs_b", -0.5),
                                         SP=getattr(args, "astro_ghs_sp", 0.18), saturation=sat)
            return astro.autostretch(x, strength=strength, saturation=sat, protect_core=protect)

        # Farberhaltend strecken: nur die Helligkeit durch die Kurve, Kanalverhaeltnisse bleiben.
        # Eine kanalweise Streckung entsaettigt massiv — der staerkste Kanal laeuft gegen Weiss,
        # die schwaecheren werden relativ staerker angehoben, alles konvergiert zu Grau. An echten
        # Dual-Band-Daten (NGC7380) gemessen: Saettigung 0.257 -> 0.075, und der Saettigungsregler
        # der Streckung (bis 2.0) holte nur 0.108 zurueck. Ein Ha-Objekt wirkt dann "nur rot".
        # Farberhaltend: Saettigung 0.510, Cyan-Anteil 39 % -> 55 %, Nebelhelligkeit gleich.
        _cs = getattr(args, "astro_color_stretch", 0.0) or 0.0
        if _cs > 0:
            def _strecken(x):
                return astro.stretch_preserve_color(x, _kurve, saettigung=float(_cs))
        else:
            _strecken = _kurve

        # Starless-Streckung: Sterne raus -> Nebel strecken -> Sterne dosiert zurueck.
        # Der Weisspunkt einer Streckung wird sonst IMMER von einem Stern bestimmt, nicht vom
        # Nebel. Gemessen an echten Dual-Band-Daten (NGC7380, ASI294MC Pro, 13x120 s):
        #   direkt strecken     : Nebel(85.Perzentil) 0.513   ausgebrannte Pixel 0.573 %
        #   starless, Sterne 80%: Nebel               0.628   ausgebrannte Pixel 0.041 %
        # Also gleichzeitig +22 % Nebel und 14x weniger ausgebrannte Sterne.
        _ss = getattr(args, "astro_starless_stretch", None)
        if _ss is not None:
            view = astro.stretch_starless(base_view, _strecken, star_strength=float(_ss))
        else:
            view = _strecken(base_view)
        if not dualband and not narrowband_data:
            # Farbkorrektur NACH dem Stretch wiederholen: der Stretch bläst jede winzige Rest-
            # Kanalabweichung im schwachen Signal auf (Blau-/Grünstich in Rauschen, grüne Sterne).
            # Erst hier ist der Stich sichtbar/messbar und sauber zu entfernen (SCNR + Neutralisierung).
            view = astro.neutralize_background(astro.remove_green_cast(view))
        # Rest-Gradient NACH dem Strecken entfernen — fuer BEIDE Pfade.
        # Gemessen an echten Dual-Band-Daten (NGC7380, ASI294MC Pro): der lineare Stack war
        # vollkommen flach (0.0 % Spreizung), das fertige JPG hatte 35.6 %. Die Stretch-Kurve ist
        # nahe Null fast senkrecht und blaest darum Reste auf, die vorher unmessbar klein waren.
        # Ein zweiter Durchgang auf dem GESTRECKTEN Bild bringt es auf 3.6 %. Der Dual-Band-Pfad
        # hatte bisher ueberhaupt keine Nachkorrektur (das `if not dualband` oben).
        if getattr(args, "bg_extract", False):
            try:
                # Bei farberhaltender Streckung wird der Rest-Gradient MULTIPLIKATIV: dort
                # skaliert jeder Kanal mit L'/L, und weil die Kurve nahe Null steil ist, wird
                # aus einer winzigen Hintergrunddifferenz ein Faktor. Subtrahieren hilft dann
                # kaum (gemessen 47.4 % Rest), Dividieren schon (3.0 %).
                _korr = "div" if _cs > 0 else "sub"
                view = astro.background_extract(view, korrektur=_korr, log=lambda *a: None)
                print(f"  Rest-Gradient nach dem Strecken entfernt ({_korr})")
            except Exception as e:
                print(f"  (Nachkorrektur uebersprungen: {e})", file=sys.stderr)
        # Maskiert arbeiten: Entrauschen gehört in den Hintergrund, lokaler Kontrast in den
        # Nebel. Beides ungefiltert aufs ganze Bild loszulassen ist der kuerzeste Weg zu einem
        # rauschigen Ergebnis — lokaler Kontrast ohne Maske hat das Himmelsrauschen im Test
        # von 0,0252 auf 0,0640 gehoben.
        _hg = float(getattr(args, "astro_hintergrund_entrauschen", 0.0) or 0.0)
        _nk = float(getattr(args, "astro_nebelkontrast", 0.0) or 0.0)
        if _hg > 0 or _nk > 0:
            try:
                import masken as _mk
                _sm = _mk.sterne(view)                    # einmal rechnen, zweimal benutzen
                if _hg > 0:
                    _m = _mk.hintergrund(view, stern_maske=_sm)
                    view = _mk.anwenden(view, _m, astro.tv_denoise(view, _hg, 6))
                    print("  Hintergrund entrauscht (Maske deckt %.1f %% ab)"
                          % (100 * _mk.anteil(_m)))
                if _nk > 0:
                    _m = _mk.nebel(view, stern_maske=_sm)
                    view = _mk.anwenden(view, _m, astro.local_contrast(view, _nk))
                    print("  Nebelkontrast angehoben (Maske deckt %.1f %% ab)"
                          % (100 * _mk.anteil(_m)))
            except Exception as e:
                print(f"  (maskierte Nachbearbeitung uebersprungen: {e})", file=sys.stderr)
        _sr = float(getattr(args, "astro_star_reduce", 0.0) or 0.0)
        if _sr > 0:
            view = astro.reduce_stars(view, strength=_sr)
            print(f"  Sterne reduziert (Staerke {_sr:.2f})")
    else:
        if dualband:
            view = _dualband_view(result, getattr(args, "palette", "hoo"), astro,
                                   filt=_filt, unmix=getattr(args, "unmix", None))
        else:
            view = _broadband(result)
    _up = float(getattr(args, "astro_unpurple", 0.0) or 0.0)
    if _up > 0:
        view = astro.unpurple(view, staerke=_up)
        print(f"  Violettsaum gedämpft (Stärke {_up:.2f})")
    # Larson-Sekanina NUR auf die Ansicht. Es ist ein Sichtbarmacher, kein Messverfahren:
    # die Helligkeiten danach sind Differenzen und haben keine physikalische Bedeutung mehr.
    # Das lineare Ergebnis (32-bit und 16-bit TIFF) bleibt darum unberuehrt und messbar.
    _ls = float(getattr(args, "astro_larson", 0.0) or 0.0)
    if _ls > 0:
        try:
            import klassiker
            _z = getattr(args, "astro_larson_zentrum", None)
            _zentrum = None
            if _z:
                _teile = str(_z).replace(";", ",").split(",")
                _zentrum = (float(_teile[0]), float(_teile[1]))
            print("  Larson-Sekanina %.0f Grad (nur Ansicht, das Linearbild bleibt messbar) …"
                  % _ls)
            view = klassiker.larson_sekanina(view, zentrum=_zentrum, winkel=_ls)
        except Exception as e:
            print(f"  (Larson-Sekanina uebersprungen: {e})", file=sys.stderr)
    out_view = os.path.join(stack_dir, f"{args.prefix}{base}_astro.jpg")
    imwrite(out_view, np.clip(view * 255, 0, 255).astype(np.uint8),
                [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    print(f"  geschrieben: {out_view} (+ lineares 16-bit TIFF)")
    copy_exif_to_dirs(paths[len(paths) // 2], stack_dir)  # Kamera/Objektiv/Datum übernehmen
    return stack_dir


def _hybrid_groups(input_dir, group_size):
    """Fokus-Positionen finden. Bevorzugt: je Unterordner = eine Position (mehrere Shots
    fürs Entrauschen). Sonst: alle Bilder im Ordner in Blöcke à group_size aufteilen."""
    subs = sorted(d for d in os.listdir(input_dir)
                  if os.path.isdir(os.path.join(input_dir, d)))
    groups = []
    for d in subs:
        ims = list_images(os.path.join(input_dir, d))
        if ims:
            groups.append((d, ims))
    if groups:
        return groups
    flat = list_images(input_dir)
    g = max(1, int(group_size))
    return [(f"pos{ i//g :02d}", flat[i:i + g]) for i in range(0, len(flat), g)]


def run_hybrid_focus_astro(input_dir, work_dir, args):
    """Hybrid Fokus+Astro: pro Fokus-Position mehrere Shots astro-stacken (Rauschen senken),
    danach die entrauschten Positionen fokus-stacken (Schärfentiefe). Zwei Algorithmen
    hintereinander — z.B. lichtschwache Makro-/Lunar-/Solar-Serien."""
    import astro
    groups = _hybrid_groups(input_dir, getattr(args, "hybrid_group", 5))
    if len(groups) < 2:
        print("Hybrid Fokus+Astro: <2 Fokus-Positionen gefunden. Lege je Position einen "
              "Unterordner an (mehrere Shots darin) oder erhöhe --hybrid-group.",
              file=sys.stderr)
        return None
    # Bei wenigen Shots je Position verwirft Sigma-Clipping zu viel -> average ist robuster
    method = getattr(args, "astro_method", "average")
    min_shots = min(len(ims) for _n, ims in groups)
    if method in ("sigma", "winsor") and min_shots < 8:
        print(f"  (nur {min_shots} Shot(s)/Position → average statt {method})")
        method = "average"
    print(f"== Hybrid Fokus+Astro: {len(groups)} Positionen, je Astro-Stack ({method}) ==")
    denoised_dir = os.path.join(work_dir, "denoised")
    if os.path.isdir(denoised_dir):
        shutil.rmtree(denoised_dir)
    os.makedirs(denoised_dir)
    for gi, (name, ims) in enumerate(groups):
        print(f"  Position {gi + 1}/{len(groups)} ({name}): {len(ims)} Shot(s) entrauschen …")
        if len(ims) == 1:
            den = astro._read_float(ims[0])
        else:
            reg_dir = os.path.join(work_dir, f"_reg_{gi:02d}")
            aligned = astro.register_and_cache(ims, reg_dir,
                                               do_register=not args.no_register,
                                               log=lambda *a: None)
            # Leer: `astro.stack` stirbt mit RuntimeError. Eine einzige: nur die Referenz,
            # die Position waere still gar nicht entrauscht.
            if len(aligned) < 2:
                raise ForgePixFehler(
                    "Hybrid Fokus+Astro: an Position %d (%s) liessen sich nur %d von %d Shots "
                    "ausrichten — mindestens 2 noetig. Die Ausrichtung sucht Sterne; ohne "
                    "genug Sterne im Bild (Makro, Mond, Sonne) passt hier nichts zusammen. "
                    "Stehen die Shots je Position ohnehin deckungsgleich (Stativ), hilft "
                    "--no-register."
                    % (gi + 1, name, len(aligned), len(ims)))
            den = astro.stack(aligned, method=method, kappa=args.astro_kappa,
                              normalize=False, log=lambda *a: None)
            shutil.rmtree(reg_dir, ignore_errors=True)
        op = os.path.join(denoised_dir, f"pos_{gi:03d}.tif")
        imwrite(op, np.clip(den * 65535, 0, 65535).astype(np.uint16),
                    [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
    print("  -> Fokus-Stacking der entrauschten Positionen …")
    args.no_raw_develop = True  # bereits entwickelte TIFFs
    out = run_own_engine(denoised_dir, work_dir, args)
    shutil.rmtree(denoised_dir, ignore_errors=True)
    # EXIF vom ersten Original übernehmen
    first = groups[0][1][len(groups[0][1]) // 2]
    copy_exif_to_dirs(first, out, os.path.join(work_dir, "export"), os.path.join(work_dir, "multilayer"))
    return out


def run_longexp(input_dir, work_dir, args):
    """Langzeitbelichtung aus einer Serie rechnen (ohne ND-Filter)."""
    import longexp
    paths = list_images(input_dir)
    if len(paths) < 2:
        print("Zu wenige Aufnahmen für Langzeitbelichtung (mind. 2).", file=sys.stderr)
        return None
    orig_first = paths[len(paths) // 2]
    mode = args.longexp_mode
    # KI/Heuristik: Modus + Ausrichtung vorschlagen (nur Beratung). Im Auto übernehmen, sonst anzeigen.
    eff_align = args.longexp_align
    try:
        sug = longexp.suggest_mode(paths)
        print(f"  Vorschlag: Modus „{sug['mode']}“ — {sug['rationale']}")
        if getattr(args, "auto", False):
            mode = sug["mode"]
            eff_align = sug.get("align", eff_align)          # Schwenk/Drift-Ausrichtung mit übernehmen
        elif args.longexp_align == "none" and sug.get("align", "none") != "none":
            # User hat „nicht ausrichten“ gelassen, aber die Heuristik sieht Kamerabewegung → übernehmen
            # (sonst verschmiert die ganze Szene — genau der Stativ-Fehlannahme-Fall).
            eff_align = sug["align"]
            print(f"    → Ausrichtung automatisch auf „{eff_align}“ gesetzt (Kamerabewegung erkannt)")
    except Exception as e:
        print(f"  (Modus-Vorschlag übersprungen: {e})", file=sys.stderr)
    staerke_prozent = getattr(args, "longexp_strength", 100)
    if not 0 <= staerke_prozent <= 100:                      # nicht still beschneiden (CLAUDE.md)
        print(f"--longexp-strength {staerke_prozent} liegt außerhalb 0..100.", file=sys.stderr)
        return None
    strength = staerke_prozent / 100.0
    phase("longexp")
    print(f"== Langzeitbelichtung: {len(paths)} Aufnahmen, Modus={mode}, "
          f"Ausrichten={eff_align}, virtuelle Belichtung={int(strength*100)} % ==")
    if mode == "stars":
        # H1: Punkt-Stern-Stacking mit Feldrotations-Ausgleich (Sequator-Stil) — Sterne werden NICHT
        # zu Strichspuren, sondern punktförmig gestackt (Rauschgewinn √N).
        result = longexp.stack_stars_point(paths, work_dir=work_dir, align="auto",
                                           sigma_clip=getattr(args, "longexp_sigma", False))
    else:
        result = longexp.combine(paths, mode=mode, align=eff_align, strength=strength,
                                 work_dir=work_dir, detector=args.detector, transform=args.transform,
                                 gap_fill=getattr(args, "longexp_gapfill", False),
                                 sigma_clip=getattr(args, "longexp_sigma", False),
                                 freeze_below=getattr(args, "longexp_freeze", None),
                                 freeze_auto=getattr(args, "longexp_freeze_auto", False))

    stack_dir = os.path.join(work_dir, "stack")
    if os.path.isdir(stack_dir):
        shutil.rmtree(stack_dir)
    os.makedirs(stack_dir)
    base = os.path.splitext(os.path.basename(orig_first))[0]
    out = os.path.join(stack_dir, f"{args.prefix}{base}_langzeit_{mode}.tif")
    imwrite(out, np.clip(result * 65535, 0, 65535).astype(np.uint16),
                [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
    out_jpg = os.path.join(stack_dir, f"{args.prefix}{base}_langzeit_{mode}.jpg")
    imwrite(out_jpg, np.clip(result * 255, 0, 255).astype(np.uint8),
                [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    print(f"  geschrieben: {out_jpg} (+ 16-bit TIFF)")
    if getattr(args, "web_jpg", False):
        export_web_jpg(stack_dir, os.path.join(work_dir, "export"))
    if getattr(args, "export", None):
        export_targets(stack_dir, os.path.join(work_dir, "export"), args.export)
    copy_exif(orig_first, [out, out_jpg])
    return stack_dir


def run_mosaic(input_dir, work_dir, args):
    """Hybrid: überlappende Kacheln zu einem Mosaik zusammensetzen."""
    import mosaic
    paths = list_images(input_dir)
    if len(paths) < 2:
        print("Zu wenige Kacheln fürs Mosaik.", file=sys.stderr); return None
    phase("mosaic")
    print(f"== Hybrid: Mosaik aus {len(paths)} Kacheln ({args.mosaic_mode}) ==")
    pano, _ = mosaic.stitch(paths, mode=args.mosaic_mode, autocrop=getattr(args, "autocrop", True))
    pano = _maybe_upscale(pano, args)
    stack_dir = os.path.join(work_dir, "stack")
    if os.path.isdir(stack_dir):
        shutil.rmtree(stack_dir)
    os.makedirs(stack_dir)
    base = os.path.splitext(os.path.basename(paths[0]))[0]
    out = os.path.join(stack_dir, f"{args.prefix}{base}_mosaik.jpg")
    imwrite(out, pano, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    print(f"  geschrieben: {out} ({pano.shape[1]}x{pano.shape[0]})")
    if getattr(args, "web_jpg", False):
        export_web_jpg(stack_dir, os.path.join(work_dir, "export"))
    if getattr(args, "export", None):
        export_targets(stack_dir, os.path.join(work_dir, "export"), args.export)
    copy_exif_to_dirs(paths[len(paths) // 2], stack_dir, os.path.join(work_dir, "export"))
    return stack_dir


VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".m4v", ".ser"}


def run_lucky(input_path, work_dir, args):
    """Lucky-Imaging-Stack aus Video(s): Sonne/Mond/Planeten — schärfste Frames stapeln.
    `input_path` darf eine Video-Datei ODER ein Ordner mit Videos sein."""
    import lucky
    if os.path.isfile(input_path) and os.path.splitext(input_path)[1].lower() in VIDEO_EXTS:
        vids = [input_path]
    elif os.path.isdir(input_path):
        vids = sorted(os.path.join(input_path, f) for f in os.listdir(input_path)
                      if os.path.splitext(f)[1].lower() in VIDEO_EXTS)
    else:
        vids = []
    if not vids:
        print("Keine Video-Datei für Lucky-Imaging gefunden (mp4/avi/mov …).", file=sys.stderr)
        return None
    stack_dir = os.path.join(work_dir, "stack")
    if os.path.isdir(stack_dir):
        shutil.rmtree(stack_dir)
    os.makedirs(stack_dir)
    pv = os.path.join(work_dir, "_live_preview.jpg")

    def _pv(img, k):
        try:
            imwrite(pv, cv2.resize(img, (0, 0), fx=0.6, fy=0.6),
                        [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            print(f"PREVIEW:{pv}"); sys.stdout.flush()
        except Exception:
            pass

    made = []
    for v in vids:
        print(f"== Lucky-Imaging: {os.path.basename(v)} ==")
        base = os.path.splitext(os.path.basename(v))[0]
        # 1) IMMER: das schärfste Einzelbild herausziehen (zuverlässig, schlägt den Stack bei
        #    strukturarmen/niedrig aufgelösten Zielen wie einer glatten Sonnenscheibe).
        try:
            sc, _ = lucky.grade_video(v, max_frames=2000, log=lambda *a: None)
            cap0 = cv2.VideoCapture(v); cap0.set(cv2.CAP_PROP_POS_FRAMES, sc[0][1])
            ok0, bf = cap0.read(); cap0.release()
            if ok0 and bf is not None:
                bf_jpg = os.path.join(stack_dir, f"{args.prefix}{base}_bestframe.jpg")
                imwrite(bf_jpg, bf, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                made.append(bf_jpg)
                print(f"  schärfstes Einzelbild: {bf_jpg}")
        except Exception as e:
            print(f"  (Bestframe übersprungen: {e})", file=sys.stderr)
        # 2) Multi-Point-(MAP)-Stack — glänzt bei DETAILREICHEN Zielen (Mond-Krater, Jupiter-Bänder);
        #    bei glatten/komprimierten Scheiben kann das Einzelbild schärfer sein. Beide ausgeben.
        try:
            # Schärfung passiert JETZT in lucky_stack_map selbst (AutoStakkert/RegiStax-Prinzip:
            # Stack mittelt das Rauschen weg, Wavelet-Schärfung holt die Auflösung zurück) — kein
            # doppeltes Schärfen mehr. lucky-sharpen 0..100 → interner Faktor (60 ≈ 1.0).
            res = lucky.lucky_stack_map(v, keep_global=0.6,
                                        keep_local=getattr(args, "lucky_keep", 40) / 100.0,
                                        sharpen=getattr(args, "lucky_sharpen", 60) / 60.0,
                                        drizzle=getattr(args, "lucky_drizzle", 1.0),
                                        refine_passes=getattr(args, "lucky_refine", 0),
                                        adaptive_ap=getattr(args, "lucky_adaptive_ap", False),
                                        preview_cb=_pv)
        except Exception as e:
            print(f"  MAP-Stack übersprungen: {e}", file=sys.stderr)
            res = None
        if res is not None:
            out_jpg = os.path.join(stack_dir, f"{args.prefix}{base}_map.jpg")
            imwrite(out_jpg, res, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            imwrite(os.path.join(stack_dir, f"{args.prefix}{base}_map.tif"), res,
                        [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
            made.append(out_jpg)
            print(f"  Multi-Point-Stack: {out_jpg}")
        print("  Tipp: Bei detailreichen Zielen (Mond/Planeten) gewinnt meist der MAP-Stack, "
              "bei glatten Scheiben das Einzelbild — vergleiche beide.")
    if not made:
        return None
    if getattr(args, "web_jpg", False):
        export_web_jpg(stack_dir, os.path.join(work_dir, "export"))
    if getattr(args, "export", None):
        export_targets(stack_dir, os.path.join(work_dir, "export"), args.export)
    return stack_dir


def run_hdr(input_dir, work_dir, args):
    """HDR aus Belichtungsreihen (AEB) per Exposure Fusion (Mertens). Erkennt mehrere Reihen
    in einem Ordner automatisch (oder feste Gruppengröße via --hdr-bracket)."""
    import hdr
    import constants
    paths = list_images(input_dir)
    if len(paths) < 2:
        print("Zu wenige Aufnahmen für HDR (mind. 2 Belichtungen).", file=sys.stderr)
        return None

    def load(p):                                         # RAW treu entwickeln, sonst einlesen
        if os.path.splitext(p)[1].lower() in constants.RAW_EXTS:
            # HDR bleibt neutral: die Belichtungsunterschiede der Reihe müssen unverfälscht ankommen.
            # 16 statt 8 bit: die neutrale Entwicklung ist dunkel, in 8 bit fehlen gerade dort Stufen.
            return develop_raw_to_bgr(p, wb=getattr(args, "raw_wb", "camera"), bps=16, look="neutral")
        return imread(p, cv2.IMREAD_UNCHANGED)

    def kamera_vorlage(p):
        """Das Bild, an das der Look „kamera“ angleicht: bei RAW das eingebettete Kamerabild, sonst
        die normale Belichtung selbst (ein JPEG IST das Kamerabild)."""
        if os.path.splitext(p)[1].lower() in constants.RAW_EXTS:
            import kameralook
            return kameralook.vorschau(p)
        b = imread(p, cv2.IMREAD_COLOR)
        return b if b is not None and b.dtype == np.uint8 else None

    groups = hdr.split_brackets(paths, size=getattr(args, "hdr_bracket", 0))
    phase("merge")
    print(f"== HDR-Modus: {len(paths)} Aufnahmen → {len(groups)} Belichtungsreihe(n) ==")
    stack_dir = os.path.join(work_dir, "stack")
    if os.path.isdir(stack_dir):
        shutil.rmtree(stack_dir)
    os.makedirs(stack_dir)
    made = []
    for gi, grp in enumerate(groups):
        print(f"  Reihe {gi + 1}/{len(groups)} ({len(grp)} Belichtungen) …")
        # nach Belichtungszeit ordnen: die MITTLERE ist dann die normale Belichtung (Bezug für
        # Ausrichtung, Look, Dateiname und EXIF). Nach Dateiname war das bei Sony (0/−1/+1 EV)
        # die −1-EV-Aufnahme.
        zeiten = hdr.read_exposure_times(grp)
        geladen = [(p, load(p)) for p in grp]
        unlesbar = [os.path.basename(p) for p, im in geladen if im is None]
        if unlesbar:
            print("    nicht lesbar, weggelassen: " + ", ".join(unlesbar))
        if zeiten is not None:
            reihenfolge = np.argsort(zeiten)
        else:
            # ohne EXIF-Zeiten (z. B. JPEGs ohne Metadaten) nach gemessener Helligkeit ordnen
            reihenfolge = np.argsort([float(np.median(im)) / (65535.0 if im.dtype == np.uint16 else 255.0)
                                      if im is not None else -1.0 for _, im in geladen])
        geladen = [geladen[i] for i in reihenfolge if geladen[i][1] is not None]
        grp = [p for p, _ in geladen]
        imgs = [im for _, im in geladen]
        if len(imgs) < 2:
            print("    (übersprungen — zu wenige lesbare Bilder)")
            continue
        _tm = getattr(args, "hdr_tonemap", "reinhard")
        if _tm == "local":
            # H2: lokales Durand-Tonemapping auf die SAUBERE Exposure-Fusion anwenden (nicht auf die
            # Radiance-Map — die rauscht in tiefen Schatten und tonemapping verstärkt Farb-Flecken;
            # auf echten Nacht-Reihen verifiziert: Fusion+Durand bleibt farbsauber).
            result = hdr.merge_exposures(imgs, align=not getattr(args, "no_align", False),
                                         deghost=getattr(args, "hdr_deghost", "off"),
                                         flow=getattr(args, "hdr_deghost_flow", False))
            result = hdr.tonemap_local(result, strength=1.0)
        elif getattr(args, "hdr_method", "fusion") == "radiance":
            times = hdr.read_exposure_times(grp)        # echte EXIF-Zeiten → korrekte CRF-Kalibrierung
            result = hdr.merge_radiance(imgs, times=times, tonemap=_tm)
        else:
            result = hdr.merge_exposures(imgs, align=not getattr(args, "no_align", False),
                                         deghost=getattr(args, "hdr_deghost", "off"),
                                         flow=getattr(args, "hdr_deghost_flow", False))
        look = getattr(args, "hdr_look", "kamera")
        if look == "kamera":
            # Gemessen an 8 Sony-Reihen (−1/0/+1 EV) gegen die normale Kamera-Aufnahme: der alte
            # Standard (8 bit neutral + „natural“) war halb so hell (0,44) mit 14 % fast schwarzer
            # Fläche und WENIGER Schattenzeichnung als das Einzelbild. An das Kamerabild
            # angeglichen: Helligkeit 1,00, ausgebrannt 0,10 % (Kamera 0,51 %), Zeichnung in
            # Lichtern 0,71 und Schatten 1,14 (Kamera 0,33 / 0,53). „natural“ danach verschlechtert
            # es wieder (ausgebrannt 1,7 %, fast schwarz 4,3 %) — darum nicht zusätzlich.
            vorlage = kamera_vorlage(grp[len(grp) // 2])
            if vorlage is not None:
                import kameralook
                result, _ = kameralook.angleichen(result, vorlage)
            else:
                print("    Look „kamera“: kein Kamerabild der normalen Belichtung gefunden — "
                      "stattdessen „natural“")
                result = hdr.apply_look(result, "natural")
        else:
            result = hdr.apply_look(result, look)
        base = os.path.splitext(os.path.basename(grp[len(grp) // 2]))[0]
        out_jpg = os.path.join(stack_dir, f"{args.prefix}{base}_hdr.jpg")
        imwrite(out_jpg, result, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        out_tif = os.path.join(stack_dir, f"{args.prefix}{base}_hdr.tif")
        imwrite(out_tif, result, [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
        copy_exif(grp[len(grp) // 2], [out_jpg, out_tif])
        made.append(out_jpg)
        print(f"    geschrieben: {out_jpg}")
    if not made:
        print("  (kein HDR erzeugt)", file=sys.stderr)
        return None
    if getattr(args, "web_jpg", False):
        export_web_jpg(stack_dir, os.path.join(work_dir, "export"))
    if getattr(args, "export", None):
        export_targets(stack_dir, os.path.join(work_dir, "export"), args.export)
    return stack_dir


def process(args, input_dir, work_dir):
    """Ein kompletter Durchlauf: analysieren -> cullen -> (VLM-QC) -> stacken."""
    if getattr(args, "hdr", False):
        out = run_hdr(input_dir, work_dir, args)
        if out:
            done(out)
        return out
    if getattr(args, "longexp", False):
        out = run_longexp(input_dir, work_dir, args)
        if out:
            done(out)
        return out
    if getattr(args, "hybrid_fa", False):
        out = run_hybrid_focus_astro(input_dir, work_dir, args)
        if out:
            done(out)
        return out
    if getattr(args, "mosaic", False):
        out = run_mosaic(input_dir, work_dir, args)
        if out:
            done(out)
        return out
    if getattr(args, "astro", False):
        out = run_astro(input_dir, work_dir, args)
        if out:
            done(out)
        return out
    paths = list_images(input_dir)
    if not paths:
        print(f"Keine Bilder in {input_dir}", file=sys.stderr); return None
    orig_first = paths[len(paths) // 2]  # Original (mittleres) für EXIF-Übernahme

    # RAW-Entwicklung -> 16-bit TIFF (treu), danach läuft alles auf den TIFFs
    raws = [p for p in paths if os.path.splitext(p)[1].lower() in RAW_EXTS]
    if raws and not args.no_raw_develop:
        dev_dir = os.path.join(work_dir, "developed")
        phase("raw")
        print(f"== RAW-Entwicklung: {len(raws)} RAW(s) -> {args.raw_bps}-bit TIFF "
              f"(WB={args.raw_wb}, auto-bright={'an' if args.raw_auto_bright else 'aus'}"
              f"{', halbe Auflösung' if args.raw_half else ''}) ==")
        develop_all(paths, dev_dir, args)
        input_dir = dev_dir
        paths = list_images(input_dir)

    phase("analyze")
    print(f"== {len(paths)} Bilder analysieren ==")
    # sharp_grid=12: Kachel-Schärfematrix gleich mitrechnen (ein Decode statt zwei) —
    # genutzt vom Verwackelt-Filter und der Fokus-Abdeckung nach dem Stacking.
    frames, grays, M_sharp = analyze(paths, args.max_side, sharp_grid=12)

    # Auto-Modus: KI bestimmt alle Settings, Qualität wird erzwungen
    if getattr(args, "auto", False):
        args.multilayer = True   # immer Ebenen-TIFF fürs Weiterbearbeiten
        args.web_jpg = True      # immer ein teilbares JPG dazu
        args.ai_enhance = True   # Feinschliff (mit KI falls da, sonst fester Standard)
        args.reject_blurry = True  # verwackelte/unscharfe Frames automatisch raus
        sug = None
        if args.vlm_endpoint:
            print("== Automatik: KI bestimmt Einstellungen ==")
            try:
                ctx = build_ai_context([f.path for f in frames], args)
                sug = suggest_settings(frames, args.vlm_endpoint, args.vlm_model,
                                       getattr(args, 'vlm_key', None), context=ctx)
            except Exception as e:
                print(f"  KI nicht erreichbar ({e}) — nutze Heuristik", file=sys.stderr)
        if sug is None:
            print("== Automatik (ohne KI): Einstellungen aus dem Schärfeprofil ==")
            sug = heuristic_settings(frames)
        apply_suggestion_to_args(args, sug)
        show = {k: sug.get(k) for k in ("dip_ratio", "abs_min", "transform",
                                        "detector", "sharpen", "reverse", "vlm_qc")}
        print(f"  Motiv: {sug.get('subject', '?')}")
        print(f"  -> {json.dumps(show, ensure_ascii=False)}")
        print(f"  Begründung: {sug.get('rationale', '')}")
        print(f"RATIONALE:{sug.get('rationale', '')}"); sys.stdout.flush()

    phase("cull")
    median = cull(frames, grays, args.dip_ratio, args.abs_min, args.dedup, args.dup_thresh)

    # Verwackelte / global unscharfe Frames zusätzlich aussortieren (klassisch, erklärbar)
    if getattr(args, "reject_blurry", False):
        try:
            import focus_analysis as fa
            # Kachel-Schärfematrix kam schon aus analyze() mit — kein zweites Voll-Decode.
            M = M_sharp
            bad = dict((i, r) for i, _n, r in fa.detect_blurry(M, [f.path for f in frames],
                                                               rel=getattr(args, "blurry_rel", 0.45)))
            for i, f in enumerate(frames):
                if i in bad and f.keep:
                    f.keep = False
                    f.reasons.append(f"verwackelt: Schärfewert {int(bad[i]*100)}% (Median Serie 100%)")
            if bad:
                print(f"== Verwackelt-Filter: {len(bad)} Frame(s) aussortiert ==")
                for i in sorted(bad):
                    print(f"   ✗ Bild {i + 1} ({frames[i].name}) entfernt — "
                          f"Schärfewert {int(bad[i]*100)}% vom Serien-Median")
        except Exception as e:
            print(f"  (Verwackelt-Filter übersprungen: {e})", file=sys.stderr)

    if args.vlm_endpoint and getattr(args, "vlm_qc", False):
        print("== VLM-QC ==")
        vlm_qc(frames, args.vlm_endpoint, args.vlm_model, median=median, api_key=getattr(args,'vlm_key',None))

    print(f"\n{'Frame':<24}{'peak':>9}{'mean':>9}  keep  Grund")
    print("-" * 78)
    for f in frames:
        print(f"{f.name:<24}{f.peak_sharp:>9.0f}{f.mean_sharp:>9.0f}"
              f"  {'JA ' if f.keep else 'NEIN'}  {'; '.join(f.reasons)}")
    kept = [f for f in frames if f.keep]
    print(f"\n-> {len(kept)}/{len(frames)} Frames behalten (median peak {median:.0f})")

    # Survivors in selected/ kopieren
    selected_dir = os.path.join(work_dir, "selected")
    if os.path.isdir(selected_dir):
        shutil.rmtree(selected_dir)
    os.makedirs(selected_dir)
    for f in kept:
        shutil.copy2(f.path, os.path.join(selected_dir, f.name))

    report = {"input": input_dir, "work": work_dir, "median_peak": median,
              "kept": len(kept), "total": len(frames),
              "frames": [asdict(f) for f in frames]}
    with open(os.path.join(work_dir, "cull_report.json"), "w") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print(f"Report: {os.path.join(work_dir, 'cull_report.json')}")

    if args.no_stack:
        print("--no-stack: stoppe nach Selektion."); return None
    if len(kept) < 2:
        print("Zu wenige Frames zum Stacken.", file=sys.stderr); return None

    phase("stack")
    print("\n== Stacking ==")
    out = run_own_engine(selected_dir, work_dir, args)

    # EXIF vom Original auf alle Ausgaben übertragen
    out_files = []
    for d in (out, os.path.join(work_dir, "export"), os.path.join(work_dir, "multilayer")):
        if os.path.isdir(d):
            out_files += [os.path.join(d, f) for f in os.listdir(d)
                          if os.path.splitext(f)[1].lower() in (".jpg", ".jpeg", ".tif", ".tiff", ".png")]
    copy_exif(orig_first, out_files)

    # Qualitätsbewertung des fertigen Stacks (Schärfe / Halos / Ghosting)
    try:
        import focus_analysis as fa
        stack_imgs = [os.path.join(out, f) for f in os.listdir(out)
                      if os.path.splitext(f)[1].lower() in (".tif", ".tiff", ".jpg", ".jpeg", ".png")]
        if stack_imgs:
            res = imread(max(stack_imgs, key=os.path.getmtime), cv2.IMREAD_UNCHANGED)
            srcs = [imread(os.path.join(selected_dir, f.name), cv2.IMREAD_UNCHANGED) for f in kept[:12]]
            srcs = [s for s in srcs if s is not None]
            q = fa.stack_quality(res, srcs if len(srcs) >= 3 else None,
                                 subject_aligned=getattr(args, "_subject_aligned", False))
            # Fokus-Abdeckung der verwendeten Frames -> "Fokusbereich vollständig?"
            try:
                # Zeilen der behaltenen Frames aus der schon berechneten Matrix (kein Re-Decode)
                M = M_sharp[[i for i, f in enumerate(frames) if f.keep]]
                tp = M.max(axis=0); posv = tp[tp > 0]
                if posv.size:
                    ref = float(np.median(np.sort(posv)[-max(1, len(posv) // 4):]))
                    valid = tp > 0.15 * float(np.median(posv))
                    cov = float(((tp >= 0.25 * ref) & valid).sum() / max(1, valid.sum()))
                    q["focus_coverage"] = round(100 * cov, 1)
                    q["focus_complete"] = cov >= fa.FOKUS_ABDECKUNG_OK
                    # Abzug PROPORTIONAL zur fehlenden Abdeckung — und als schwerster Mangel.
                    # Vorher pauschal -8: eine Serie mit 70 % Abdeckung bekam damit eine BESSERE
                    # Note als eine lueckenlose, an der die Ghosting-Heuristik (-15) angeschlagen
                    # hatte. Gemessen: 3 Aufnahmen mit Luecken 92/100 bei nur 45 % der Original-
                    # schaerfe, 9 lueckenlose Aufnahmen 85/100 bei 144 %. Genau verkehrt herum.
                    # Eine Fokusluecke ist der einzige Mangel, den man NICHT nachtraeglich
                    # reparieren kann (Halos = Schaerferegler, Ghosting = Retusche/Deghost) —
                    # dort fehlt schlicht eine Aufnahme. Darum wiegt sie am schwersten.
                    abzug = fa.focus_gap_penalty(cov)
                    if not abzug:
                        q["findings"].insert(0, "Fokusbereich vollständig")
                    else:
                        q["findings"].insert(
                            0, f"Fokusbereich mit Lücken ({cov*100:.0f} % abgedeckt) — "
                               f"kleinere Fokusschritte oder mehr Aufnahmen nötig")
                        q["score"] = max(0, q["score"] - abzug)
            except Exception:
                pass
            phase("quality")
            print(f"\n== Stack-Konfidenz: {q['score']}/100 ==")
            for r in q["findings"]:
                print(f"   • {r}")
            with open(os.path.join(work_dir, "quality.json"), "w") as fh:
                json.dump(q, fh, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"  (Qualitätsbewertung übersprungen: {e})", file=sys.stderr)

    done(out)
    return out


def _folder_signature(folder):
    """Signatur des Bildbestands (Name+Größe) zum Erkennen von Änderungen."""
    sig = []
    for p in list_images(folder):
        try:
            sig.append((os.path.basename(p), os.path.getsize(p)))
        except OSError:
            pass
    return tuple(sorted(sig))


def _punkte_lesen(text):
    """"x,y;x,y" -> [(x, y), ...]. Gibt [] bei Unsinn zurueck, statt spaeter zu stolpern."""
    raus = []
    for teil in (text or "").replace(" ", "").split(";"):
        if not teil:
            continue
        try:
            x, y = teil.split(",")
            raus.append((float(x), float(y)))
        except ValueError:
            raise ForgePixFehler("Position %r nicht lesbar — erwartet wird X,Y" % teil)
    return raus


def photometrie_lauf(args, input_dir, work_dir):
    """Lichtkurve statt Bild: messen, zeichnen, optional an die AAVSO melden."""
    import photometrie as _ph
    paths = list_images(input_dir)
    if len(paths) < 5:
        raise ForgePixFehler("Photometrie braucht mindestens 5 Aufnahmen (%d gefunden)"
                             % len(paths))
    ziel = _punkte_lesen(getattr(args, "stern", None))
    vergleich = _punkte_lesen(getattr(args, "vergleich", None))
    if len(ziel) != 1:
        raise ForgePixFehler("--stern erwartet GENAU eine Position (X,Y)")
    if not vergleich:
        raise ForgePixFehler("--vergleich braucht mindestens eine Position (besser drei)")
    if len(vergleich) < 3:
        print("  Hinweis: nur %d Vergleichsstern(e). Mit dreien faellt ein selbst "
              "veraenderlicher Vergleichsstern durch die Streuung auf." % len(vergleich),
              file=sys.stderr)
    os.makedirs(work_dir, exist_ok=True)
    print(f"  Photometrie: {len(paths)} Aufnahmen, Blende {args.blende:.1f} px …")
    kurve = _ph.lichtkurve(paths, ziel[0], vergleich, r_blende=args.blende,
                           r_innen=args.blende * 1.8, r_aussen=args.blende * 2.8,
                           katalog_helligkeit=getattr(args, "katalog_mag", None))
    if kurve is None:
        raise ForgePixFehler("keine einzige Messung gelungen — stimmen die Positionen?")
    bild = os.path.join(work_dir, "lichtkurve.png")
    _ph.kurve_zeichnen(kurve, bild)
    print(f"  Lichtkurve: {bild}")
    per = _ph.periode_schaetzen(kurve["punkte"])
    if per and per["staerke"] > 0.5:
        print("  Periode grob geschaetzt: %.2f h (Staerke %.2f) — eine Hausnummer, keine "
              "Analyse" % (per["periode_stunden"], per["staerke"]))
    elif per:
        print("  Periodensuche ohne klares Ergebnis (staerkstes Maximum nur %.2f) — zu wenig "
              "Signal oder zu kurze Reihe" % per["staerke"])
    if getattr(args, "aavso", None):
        _ph.aavso_export(kurve, os.path.join(work_dir, "aavso.txt"), args.aavso,
                         beobachter=getattr(args, "beobachter", "UNKNOWN"))
    return work_dir


def _live_context_id(args, input_dir, dark, flat):
    """Bind a checkpoint to the input directory, numerical options and master pixels."""
    import hashlib
    digest = hashlib.sha256()
    config = {"input": os.path.normcase(os.path.realpath(input_dir)),
              "kappa": float(getattr(args, "astro_kappa", 2.5)),
              "register": not bool(getattr(args, "no_register", False)),
              "filter": str(getattr(args, "aufnahmefilter", "auto"))}
    digest.update(json.dumps(config, sort_keys=True).encode("utf-8"))
    for name, master in (("dark", dark), ("flat", flat)):
        digest.update(name.encode("ascii"))
        if master is None:
            digest.update(b"none")
        else:
            array = np.ascontiguousarray(master, dtype="<f4")
            digest.update(str(array.shape).encode("ascii"))
            digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def live_loop(args, input_dir, work_dir):
    """Inkrementeller Beobachtungsmodus: jeder neue Sub wird EINMAL verrechnet.

    Der Unterschied zu `watch_loop` ist der Aufwand. Dort wird bei jeder neuen Aufnahme der
    GESAMTE Bestand neu gestapelt — beim 200. Sub also 200 Dateien gelesen, obwohl sich eine
    geaendert hat. Hier werden laufende Summen fortgeschrieben; ein Sub kostet immer gleich viel.
    Gemessen an 12 echten Subs: 2,8 s statt 7,5 s fuer ein Ergebnis nach jeder Aufnahme, und der
    Abstand waechst mit jeder weiteren.

    Der Zustand wird nach jedem Sub gesichert. Ein Absturz um drei Uhr nachts kostet dann nicht
    die halbe Nacht.
    """
    import time
    import signal
    import livestack
    import astro
    stop = {"flag": False}
    stop_handler = lambda *a: stop.__setitem__("flag", True)
    old_term = signal.signal(signal.SIGTERM, stop_handler)
    old_int = signal.signal(signal.SIGINT, stop_handler)
    try:
        os.makedirs(work_dir, exist_ok=True)
        zustand = os.path.join(work_dir, "_live_zustand.npz")
        vorschau = os.path.join(work_dir, "_live_preview.jpg")
        from astro_input import light_paths
        dark, flat, _ = _load_astro_calibration(input_dir, args,
                                                light_paths(input_dir, list_images))
        context_id = _live_context_id(args, input_dir, dark, flat)
        ls = livestack.LiveStack.laden(zustand) if os.path.exists(zustand) else None
        if ls is None:
            ls = livestack.LiveStack(kappa=getattr(args, "astro_kappa", 2.5),
                                     registrieren=not getattr(args, "no_register", False))
        else:
            if getattr(ls, "context_id", "") != context_id:
                raise ForgePixFehler("Der gespeicherte Live-Stapel gehört zu anderen "
                                    "Aufnahmen, Kalibrierbildern oder Einstellungen. "
                                    "Bitte einen neuen Arbeitsordner wählen; der alte Zustand bleibt erhalten.")
            print(f"  fortgesetzt: {ls.n} Frames aus einem frueheren Lauf")
        ls.context_id = context_id
        ls.reader = lambda path: astro.read_calibrated(path, dark, flat)
        bekannt = set(ls.pfade)
        beobachtet = {}
        print(f"== LIVE-Modus == Ordner: {input_dir}")
        print("(jeder neue Sub wird einmal verrechnet; Strg-C, SIGTERM oder Stop zum Beenden)")
        while not stop["flag"]:
            if getattr(args, "stop_file", None) and os.path.exists(args.stop_file):
                break
            try:
                neu = livestack.neue_dateien(input_dir, bekannt, beobachtet=beobachtet,
                                                 settle=max(2, getattr(args, "watch_settle", 5)))
            except OSError as e:
                print(f"  (Ordner nicht lesbar: {e})", file=sys.stderr)
                neu = []
            for pfad in neu:
                if stop["flag"]:
                    break
                ergebnis = ls.hinzufuegen(pfad)
                # None heisst "noch nicht entscheidbar" (Datei wird vielleicht gerade
                # geschrieben) — nur dann erneut versuchen. True und False sind beide
                # Entscheidungen und werden gemerkt; sonst wird ein nicht ausrichtbarer Frame
                # alle zwei Sekunden neu gerechnet.
                if ergebnis is not None:
                    bekannt.add(pfad)
                if ergebnis:
                    print(f"  + {os.path.basename(pfad)}  ({ls.n} Frames im Stapel)")
                    ls.vorschau_schreiben(vorschau)
                    ls.speichern(zustand)
            time.sleep(2)
        print("  " + ls.bericht())
        erg = ls.ergebnis()
        if erg is not None:
            exported = _astro_write(erg, work_dir, ls.pfade or [input_dir], args, astro)
            done(exported)
        print("Live-Modus beendet.")

    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)


def watch_loop(args, input_dir, work_dir):
    """Beobachtet den Eingabe-Ordner. Sobald sich der Bildbestand 'settle' Sekunden
    nicht mehr ändert (Kopiervorgang fertig) und neu ist, wird gestackt."""
    import time
    import signal
    settle = max(2, int(getattr(args, "watch_settle", 5)))
    poll = 2
    # Sauberes Beenden: SIGTERM (GUI-Stop) NICHT mitten im Stacken hart killen
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *a: stop.__setitem__("flag", True))
    print(f"== WATCH-Modus == Ordner: {input_dir}")
    print(f"(stabil für {settle}s -> stacken; Strg-C, SIGTERM oder Stop zum Beenden)")
    last_done = None
    stable_sig, stable_since = None, 0.0
    while not stop["flag"]:
        sig = _folder_signature(input_dir)
        now = time.time()
        if sig != stable_sig:
            stable_sig, stable_since = sig, now  # Bestand ändert sich noch
        elif sig and sig != last_done and (now - stable_since) >= settle:
            print(f"\n>>> Neuer stabiler Bestand ({len(sig)} Bilder) erkannt — verarbeite …")
            try:
                process(args, input_dir, work_dir)  # läuft fertig, bevor erneut auf Stop geprüft wird
            except Exception as e:
                print(f"Fehler beim Verarbeiten: {e}", file=sys.stderr)
            last_done = sig
            print("\n... warte auf nächste Änderung im Ordner ...")
        time.sleep(poll)
    print("Watch-Modus beendet.")


if __name__ == "__main__":
    try:
        # Rückgabe weiterreichen: ohne sys.exit endete jedes `return 1` aus main() mit Exit-Code 0
        # — die Oberfläche meldete dann „Fertig ✓“ zu einem Lauf, der abgesagt hatte.
        sys.exit(main())
    except ForgePixFehler as e:
        # Erwarteter, behebbarer Fall -> eine verstaendliche Zeile statt einer Traceback-Wand.
        print(f"\nFehler: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nAbgebrochen.", file=sys.stderr)
        sys.exit(130)
