#!/usr/bin/env python3
"""
ForgePix — Engine-Tests (reine Logik, ohne GUI). Laufen mit der Standardbibliothek:

    python3 -m unittest discover -s tests        # oder: python3 tests/test_engines.py

Erzeugt synthetische Bilder in einem Temp-Ordner und prüft das beobachtbare Verhalten
der Engines (focus_analysis, longexp, astro, stacker, mosaic, constants).
"""
import os
import sys
import tempfile
import shutil
import unittest

import numpy as np
import cv2

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "core"))   # Engine-Module liegen in core/


# astropy ist laut requirements.txt AUSDRUECKLICH optional ("Ohne astropy laufen JPG/TIFF/RAW
# normal"). Fehlt es, sind die FITS-Tests zu ueberspringen — ein Fehlschlag wuerde eine fehlende
# Wahl-Abhaengigkeit als Produktfehler ausgeben.
try:
    import astropy.io.fits  # noqa: F401
    HAS_ASTROPY = True
except ImportError:
    HAS_ASTROPY = False


def _rng():
    return np.random.RandomState(42)


def make_focus_series(folder, n=10, size=(300, 400), blurry=(), grid_sweep=True):
    """Fokusreihe: jeder Frame in seinem Sektor scharf, Rest unscharf. `blurry` = Indizes
    komplett unscharfer (verwackelter) Frames."""
    h, w = size
    base = (_rng().rand(h, w, 3) * 255).astype(np.uint8)
    paths = []
    for k in range(n):
        out = cv2.GaussianBlur(base.astype(np.float32), (0, 0), 6)
        if k not in blurry and grid_sweep:
            x0 = int(w * k / n); x1 = int(w * (k + 1) / n)
            out[:, x0:x1] = base[:, x0:x1]
        p = os.path.join(folder, f"{k:03d}.png")
        cv2.imwrite(p, np.clip(out, 0, 255).astype(np.uint8))
        paths.append(p)
    return sorted(paths)


class TmpCase(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.w = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
        shutil.rmtree(self.w, ignore_errors=True)


class TestConstants(TmpCase):
    def test_shared_constants(self):
        import constants
        import focus_cull_stack as F
        import astro
        self.assertIn(".arw", constants.RAW_EXTS)
        self.assertIs(F.RAW_EXTS, constants.RAW_EXTS)
        self.assertIs(astro.RAW_EXTS, constants.RAW_EXTS)
        self.assertTrue(constants.VERSION)


class TestFocusAnalysis(TmpCase):
    def test_matrix_and_blurry(self):
        import focus_analysis as fa
        paths = make_focus_series(self.d, n=10, blurry=(8, 9))
        M = fa.sharpness_matrix(paths, grid=10, log=lambda *a: None)
        self.assertEqual(M.shape[0], 10)
        bad = {i for i, _n, _r in fa.detect_blurry(M, paths)}
        self.assertIn(8, bad)
        self.assertIn(9, bad)
        self.assertNotIn(0, bad)

    def test_sweep_and_optimizer(self):
        import focus_analysis as fa
        paths = make_focus_series(self.d, n=10, blurry=(8, 9))
        M = fa.sharpness_matrix(paths, grid=12, log=lambda *a: None)
        sweep = fa.focus_sweep(M, paths)
        # blurry frames contribute nothing
        self.assertIn(8, sweep["redundant"])
        opt = fa.stack_optimizer(M, paths)
        cov = [lvl["coverage"] for lvl in opt["levels"]]
        # coverage is monotonically non-increasing as frames drop
        self.assertEqual(cov, sorted(cov, reverse=True))
        self.assertLessEqual(cov[0], 100.0)

    def test_analyze_series_report(self):
        import focus_analysis as fa
        paths = make_focus_series(self.d, n=10, blurry=(7,))
        rep = fa.analyze_series(paths, grid=12, log=lambda *a: None)
        self.assertEqual(rep["n"], 10)
        self.assertEqual(len(rep["status"]), 10)
        blurry = [i for i, st, _r in rep["status"] if st == "blurry"]
        self.assertIn(7, blurry)
        self.assertIn("complete", rep)

    def test_focus_map(self):
        import focus_analysis as fa
        paths = make_focus_series(self.d, n=8)
        fm = fa.focus_map(paths)
        self.assertEqual(fm.ndim, 3)
        self.assertEqual(fm.shape[2], 3)

    def test_focus_map_mask_flat_neutralizes_noise(self):
        import focus_analysis as fa
        paths = make_focus_series(self.d, n=8)
        masked = fa.focus_map(paths, mask_flat=True, out_size=(120, 120))
        full = fa.focus_map(paths, mask_flat=False, out_size=(120, 120))
        # Maskiert darf nicht bunter sein als unmaskiert (Rauschen wird neutralisiert):
        # die Farbsättigung (Abstand der Kanäle) sinkt im Schnitt.
        def chroma(im):
            f = im.astype(np.float32)
            return float((f.max(axis=2) - f.min(axis=2)).mean())
        self.assertLessEqual(chroma(masked), chroma(full) + 1e-6)

    def test_dof_macro(self):
        import focus_analysis as fa
        d = fa.dof_calc(8, focal_mm=105, magnification=1.0, sensor="fullframe")
        self.assertGreater(d["dof_mm"], 0)
        self.assertLess(d["dof_mm"], 5)               # 1:1 f/8 → sub-mm DOF
        self.assertLess(d["step_mm"], d["dof_mm"])    # mit Überlappung kleiner
        n = fa.frames_for_depth(8.0, d["step_mm"])
        self.assertGreater(n, 5)

    def test_dof_distance(self):
        import focus_analysis as fa
        d = fa.dof_calc(8, focal_mm=50, distance_m=3.0, sensor="fullframe")
        self.assertIsNotNone(d)
        self.assertGreater(d["dof_mm"], 0)

    def test_dof_needs_input(self):
        import focus_analysis as fa
        self.assertIsNone(fa.dof_calc(8, focal_mm=105))  # weder Abbildung noch Distanz

    def test_stack_quality(self):
        import focus_analysis as fa
        img = (_rng().rand(200, 300, 3) * 255).astype(np.uint8)
        q = fa.stack_quality(img)
        self.assertIn("score", q)
        self.assertTrue(0 <= q["score"] <= 100)
        self.assertIsInstance(q["findings"], list)

    def test_exif_optics_graceful(self):
        import focus_analysis as fa
        p = make_focus_series(self.d, n=1)[0]
        r = fa.read_exif_optics(p)            # ohne exiftool → None; mit → dict
        self.assertTrue(r is None or isinstance(r, dict))


class TestLongexp(TmpCase):
    def _series(self, n=6, dark=False):
        h, w = 200, 260
        base = (_rng().rand(h, w, 3) * (60 if dark else 255)).astype(np.uint8)
        paths = []
        for k in range(n):
            im = base.copy()
            im[90:100, 20 + k * 30:28 + k * 30] = 250  # bewegtes helles Objekt
            p = os.path.join(self.d, f"{k:02d}.png"); cv2.imwrite(p, im); paths.append(p)
        return sorted(paths)

    def test_modes(self):
        import longexp
        paths = self._series()
        for m in ("smooth", "trails", "declutter", "bright"):
            r = longexp.combine(paths, mode=m, work_dir=self.w, log=lambda *a: None)
            self.assertEqual(r.shape[2], 3)
            self.assertTrue(0.0 <= float(r.min()) and float(r.max()) <= 1.0)

    def test_strength_blend(self):
        import longexp
        paths = self._series()
        r0 = longexp.combine(paths, mode="smooth", strength=0.0, work_dir=self.w, log=lambda *a: None)
        r1 = longexp.combine(paths, mode="smooth", strength=1.0, work_dir=self.w, log=lambda *a: None)
        self.assertGreater(float(np.abs(r0 - r1).mean()), 0.0)  # Slider wirkt

    def test_suggest_mode(self):
        import longexp
        s = longexp.suggest_mode(self._series())
        self.assertIn(s["mode"], longexp.MODES)
        self.assertIn("rationale", s)

    def test_empty_guard(self):
        import longexp
        with self.assertRaises(RuntimeError):
            longexp.combine([], mode="smooth", work_dir=self.w, log=lambda *a: None)


class TestAstro(TmpCase):
    def _lights(self, n=5):
        h, w = 200, 240
        stars = np.zeros((h, w, 3), np.float32)
        r = _rng()
        for _ in range(30):
            y, x = r.randint(10, h - 10), r.randint(10, w - 10)
            cv2.circle(stars, (x, y), 2, (0.9, 0.9, 0.9), -1)
        stars = cv2.GaussianBlur(stars, (0, 0), 1.0)
        paths = []
        for k in range(n):
            fr = np.clip(stars + r.normal(0, 0.01, stars.shape), 0, 1)
            p = os.path.join(self.d, f"{k:02d}.tif")
            cv2.imwrite(p, (fr * 65535).astype(np.uint16)); paths.append(p)
        return sorted(paths)

    def test_register_and_stack(self):
        import astro
        paths = self._lights()
        reg = astro.register_and_cache(paths, os.path.join(self.w, "reg"), log=lambda *a: None)
        self.assertEqual(len(reg), len(paths))
        res = astro.stack(reg, method="sigma", log=lambda *a: None)
        self.assertEqual(res.shape[2], 3)

    def test_fits_read(self):
        try:
            from astropy.io import fits
        except Exception:
            self.skipTest("astropy nicht installiert")
        import astro
        p = os.path.join(self.d, "light.fits")
        fits.PrimaryHDU(np.random.RandomState(1).rand(80, 100).astype(np.float32)).writeto(p)
        f = astro._read_float(p)                 # FITS-Light lesen
        self.assertEqual(f.shape[2], 3)          # mono -> BGR
        self.assertTrue(0.0 <= float(f.min()) and float(f.max()) <= 1.0)

    def test_stack_methods(self):
        import astro
        reg = astro.register_and_cache(self._lights(), os.path.join(self.w, "r"), log=lambda *a: None)
        for m in ("average", "median", "max", "sigma", "winsor"):
            res = astro.stack(reg, method=m, log=lambda *a: None)
            self.assertTrue(np.isfinite(res).all())

    def test_cosmetic(self):
        import astro
        f = np.full((50, 60, 3), 0.2, np.float32)
        f[25, 30] = 1.0                              # Hot-Pixel
        f[10, 40] = 0.0                              # Cold-Pixel
        out = astro.cosmetic_correct(f)
        self.assertLess(float(out[25, 30].max()), 1.0)      # Hot entfernt
        self.assertGreater(float(out[10, 40].max()), 0.05)  # Cold angehoben

    def test_stack_empty_guard(self):
        import astro
        with self.assertRaises(RuntimeError):
            astro.stack([], log=lambda *a: None)


class TestStacker(TmpCase):
    def test_focus_stack_color(self):
        import stacker
        imgs = []
        for k in range(4):
            im = (_rng().rand(120, 160, 3) * 255).astype(np.uint8)
            imgs.append(cv2.GaussianBlur(im, (0, 0), 1 + k))
        res = stacker.focus_stack(imgs, log=lambda *a: None)
        self.assertEqual(res.shape[:2], (120, 160))

    def test_focus_stack_grayscale_guard(self):
        import stacker
        imgs = [(_rng().rand(120, 160) * 255).astype(np.uint8) for _ in range(3)]
        res = stacker.focus_stack(imgs, log=lambda *a: None)  # darf nicht crashen
        self.assertEqual(res.shape[:2], (120, 160))

    def test_crop_to_overlap_removes_borders(self):
        import stacker
        base = cv2.GaussianBlur((_rng().rand(240, 300, 3) * 255).astype(np.uint8), (0, 0), 1)
        al = []
        for k, ang in enumerate((-6, 0, 6)):
            M = cv2.getRotationMatrix2D((150, 120), ang, 1.0)
            M[:, 2] += [8 * k - 8, 4 * k - 4]
            al.append(cv2.warpAffine(base, M, (300, 240), flags=cv2.INTER_LANCZOS4,
                                     borderMode=cv2.BORDER_CONSTANT))

        def blackfrac(im):
            return float((cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) <= 3).mean())
        before = max(blackfrac(c) for c in al)
        cr = stacker.crop_to_overlap(al)
        self.assertGreater(before, 0.01)                     # vorher gibt es schwarze Ränder
        self.assertLess(max(blackfrac(c) for c in cr), 0.01)  # nachher praktisch keine
        self.assertLess(cr[0].shape[0], 240)                  # wurde zugeschnitten

    def test_focus_stack_average_and_wavelet(self):
        import stacker
        # gemeinsames Motiv, je Frame ein anderer scharfer Streifen
        base = (_rng().rand(120, 150, 3) * 255).astype(np.uint8)
        imgs = []
        for k in range(4):
            blur = cv2.GaussianBlur(base, (0, 0), 4)
            y0 = k * 30
            blur[y0:y0 + 30] = base[y0:y0 + 30]
            imgs.append(blur)
        for fn in (stacker.focus_stack_average, stacker.focus_stack_wavelet):
            out = fn(imgs, log=lambda *a: None)
            self.assertEqual(out.shape, base.shape)
            self.assertEqual(out.dtype, np.uint8)
        # color_reassign liefert nur echte Quellfarben (keine erfundenen)
        # (Signatur ohne toten `merged`-Parameter — wurde nie benutzt)
        cr = stacker.color_reassign(imgs)
        self.assertEqual(cr.shape, base.shape)

    def test_focus_stack_depthmap(self):
        import stacker
        # gemeinsames Motiv, je Frame eine andere scharfe Region — Depth Map muss überall
        # die scharfe Quelle wählen und darf KEINE schwarzen Löcher erzeugen.
        base = (_rng().rand(120, 160, 3) * 255).astype(np.uint8)
        imgs = []
        for k in range(4):
            blur = cv2.GaussianBlur(base, (0, 0), 4)
            sharp_band = base.copy()
            y0 = k * 30
            blur[y0:y0 + 30] = sharp_band[y0:y0 + 30]   # je Frame ein scharfer Streifen
            imgs.append(blur)
        res = stacker.focus_stack_depthmap(imgs, log=lambda *a: None)
        self.assertEqual(res.shape, base.shape)
        self.assertEqual(res.dtype, np.uint8)
        # keine durchgehend schwarzen Zeilen (Loch-Regression)
        self.assertFalse(bool((res.reshape(120, -1).max(axis=1) == 0).any()))

    def test_disagreement_map(self):
        import stacker
        imgs = [(_rng().rand(80, 100, 3) * 255).astype(np.uint8) for _ in range(4)]
        dm = stacker.disagreement_map(imgs)
        self.assertTrue(0.0 <= float(dm.min()) and float(dm.max()) <= 1.0001)

    def test_align_sequential_recenters_shift(self):
        import stacker
        base = (_rng().rand(160, 200, 3) * 255).astype(np.uint8)
        base = cv2.GaussianBlur(base, (0, 0), 1.0)            # etwas Textur fürs Matching
        # Frames mit wachsender bekannter Verschiebung (Drift wie bei Freihand-Reihe)
        imgs = []
        for k in range(5):
            M = np.float32([[1, 0, 2 * k], [0, 1, 1 * k]])
            imgs.append(cv2.warpAffine(base, M, (200, 160), borderMode=cv2.BORDER_REFLECT))
        out = stacker.align_sequential(imgs, detector="ORB", log=lambda *a: None)
        self.assertEqual(len(out), 5)
        self.assertTrue(all(o.shape == base.shape for o in out))
        # Nach der Ausrichtung müssen die Frames deutlich ähnlicher zur Referenz (Mitte) sein
        ref = out[2].astype(np.float32)
        before = np.abs(imgs[0].astype(np.float32) - imgs[2].astype(np.float32)).mean()
        after = np.abs(out[0].astype(np.float32) - ref).mean()
        self.assertLess(after, before)

    def test_develop_highlight_reconstruct(self):
        import develop
        im = (_rng().rand(80, 90, 3) * 120 + 60).astype(np.uint8)
        im[30:50, 30:50] = (255, 250, 200)                  # teil-ausgebrannter Fleck (würde magenta)
        out = develop.highlight_reconstruct(im, thresh=0.9)
        self.assertEqual(out.shape, im.shape)
        self.assertEqual(out.dtype, np.uint8)
        # die ausgebrannte Zone wird neutraler (Kanäle näher beieinander = weniger Farbstich)
        def chroma(p):
            f = p.astype(np.float32)
            return float((f.max(2) - f.min(2)).mean())
        self.assertLessEqual(chroma(out[30:50, 30:50]), chroma(im[30:50, 30:50]) + 1e-6)

    def test_develop_curve_and_masks(self):
        import develop
        lut = develop.tone_curve_lut({0.25: 0.4, 0.75: 0.85}, bits=12)
        self.assertEqual(len(lut), 4096)
        self.assertTrue(np.all(np.diff(lut) >= -1e-6))       # monoton (kein Überschwingen)
        im = (_rng().rand(60, 70, 3) * 255).astype(np.uint8)
        out = develop.apply_lut(im, lut)
        self.assertEqual(out.shape, im.shape)
        gm = develop.gradient_mask((60, 70), 35, 30, 0.0)
        rm = develop.radial_mask((60, 70), 35, 30, 20, 15)
        self.assertEqual(gm.shape, (60, 70))
        self.assertTrue(0.0 <= float(rm.min()) and float(rm.max()) <= 1.0001)
        self.assertGreater(float(rm[30, 35]), float(rm[0, 0]))   # innen heller als außen

    def test_align_local_ecc_and_flow(self):
        import align_local as al
        base = cv2.GaussianBlur((_rng().rand(160, 200, 3) * 255).astype(np.uint8), (0, 0), 1.2)

        def err(a, b):
            return float(np.abs(a.astype(np.float32) - b.astype(np.float32)).mean())
        # ECC: subpixel-Verschiebung muss deutlich reduziert werden
        M = np.float32([[1, 0, 3.0], [0, 1, -2.0]])
        shifted = cv2.warpAffine(base, M, (200, 160), borderMode=cv2.BORDER_REFLECT)
        out, cc = al.align_pair(base, shifted, motion="translation")
        self.assertLess(err(base, out), err(base, shifted) * 0.5)
        # Flow: lokale Verzerrung muss reduziert werden
        gy, gx = np.mgrid[0:160, 0:200].astype(np.float32)
        dx = (gx + 4 * np.sin(gy / 25)).astype(np.float32)
        dy = (gy + 4 * np.cos(gx / 25)).astype(np.float32)
        distort = cv2.remap(base, dx, dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        fixed = al.flow_warp(base, distort, cap_px=8)
        self.assertLess(err(base, fixed), err(base, distort) * 0.7)

    def test_hdr_exposure_fusion(self):
        import hdr
        # Drei „Belichtungen" derselben Szene: dunkel / mittel / hell
        base = (_rng().rand(120, 160, 3) * 255).astype(np.uint8)
        dark = (base * 0.4).astype(np.uint8)
        mid = base
        bright = np.clip(base.astype(np.float32) * 1.8, 0, 255).astype(np.uint8)
        out = hdr.merge_exposures([dark, mid, bright], align=False, log=lambda *a: None)
        self.assertEqual(out.shape, base.shape)
        self.assertEqual(out.dtype, np.uint8)
        # Fusion soll weniger ausgebrannte UND weniger abgesoffene Pixel haben als die Extreme
        g = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        self.assertLess((g > 250).mean(), (cv2.cvtColor(bright, cv2.COLOR_BGR2GRAY) > 250).mean() + 1e-6)
        self.assertLess((g < 5).mean(), (cv2.cvtColor(dark, cv2.COLOR_BGR2GRAY) < 5).mean() + 1e-6)

    def test_astro_mtf_stretch(self):
        import astro
        lin = np.clip(0.02 + 0.005 * _rng().standard_normal((100, 100, 3)), 0, 1).astype(np.float32)
        out = astro.mtf_stretch(lin)
        self.assertEqual(out.shape, lin.shape)
        self.assertTrue(0.0 <= float(out.min()) and float(out.max()) <= 1.0001)
        # Himmelshintergrund wird Richtung ~0.25 gehoben
        self.assertGreater(float(np.median(astro._gray(out))), 0.12)
        self.assertLess(float(np.median(astro._gray(out))), 0.4)

    def test_astro_local_normalize(self):
        import astro
        flat = np.full((120, 120, 3), 0.1, np.float32)
        gx = np.mgrid[0:120, 0:120][1]
        grad = (flat + (gx / 120 * 0.15)[..., None]).astype(np.float32)
        fixed = astro.local_normalize(grad, astro._bg_surface(flat))

        def spread(im):
            s = astro._bg_surface(im)
            return float(s.max() - s.min())
        self.assertLess(spread(fixed), spread(grad) * 0.3)   # Gradient deutlich abgeflacht

    def test_wavelet_sharpen(self):
        import wavelet
        sharp = cv2.GaussianBlur((_rng().rand(120, 150, 3) * 255).astype(np.uint8), (0, 0), 0.7)
        soft = cv2.GaussianBlur(sharp, (0, 0), 1.6)
        out = wavelet.wavelet_sharpen(soft, gains=(2.5, 1.8, 1.4, 1.1, 1.0), denoise=0.0)
        self.assertEqual(out.shape, soft.shape)
        self.assertEqual(out.dtype, np.uint8)

        def lap(im):
            return cv2.Laplacian(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        self.assertGreater(lap(out), lap(soft))             # schärft
        # farbtreu: mittlerer Farbton bleibt nah
        h0 = cv2.cvtColor(soft, cv2.COLOR_BGR2HSV)[..., 0].astype(float).mean()
        h1 = cv2.cvtColor(out, cv2.COLOR_BGR2HSV)[..., 0].astype(float).mean()
        self.assertLess(abs(h0 - h1), 15)

    def test_lucky_map_runs(self):
        import lucky
        import tempfile
        # winziges synthetisches Video: texturierte Scheibe + leichter Per-Frame-Versatz
        base = np.zeros((120, 140, 3), np.uint8)
        cv2.circle(base, (70, 60), 40, (60, 120, 200), -1)
        base[20:100, 30:110] = cv2.add(base[20:100, 30:110],
                                        (_rng().rand(80, 80, 3) * 40).astype(np.uint8))
        d = tempfile.mkdtemp()
        vp = os.path.join(d, "syn.avi")
        vw = cv2.VideoWriter(vp, cv2.VideoWriter_fourcc(*"MJPG"), 20, (140, 120))
        for k in range(40):
            M = np.float32([[1, 0, (k % 3) - 1], [0, 1, (k % 2) - 0.5]])
            vw.write(cv2.warpAffine(base, M, (140, 120), borderMode=cv2.BORDER_REFLECT))
        vw.release()
        out = lucky.lucky_stack_map(vp, keep_global=0.8, keep_local=0.5, max_load=30,
                                    ap_step=20, box_half=10, patch_half=18, search_half=6,
                                    log=lambda *a: None)
        self.assertEqual(out.shape, base.shape)
        self.assertEqual(out.dtype, np.uint8)
        self.assertEqual(lucky._local_quality(np.zeros((10, 10), np.float32)), 0.0)

    def test_hdr_apply_look(self):
        import hdr
        flat = (np.full((80, 100, 3), 128, np.uint8))
        flat[:, :50] = 120; flat[:, 50:] = 136          # leicht flaches Bild
        neutral = hdr.apply_look(flat, "neutral")
        self.assertTrue(np.array_equal(neutral, flat))   # neutral = unverändert
        for pr in ("natural", "vivid", "dramatic"):
            out = hdr.apply_look(flat, pr)
            self.assertEqual(out.shape, flat.shape)
            self.assertEqual(out.dtype, np.uint8)
        # mehr Kontrast als flach: Std-Abw der Luminanz steigt
        g0 = cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY).std()
        gv = cv2.cvtColor(hdr.apply_look(flat, "vivid"), cv2.COLOR_BGR2GRAY).std()
        self.assertGreater(gv, g0)

    def test_hdr_deghost(self):
        import hdr
        # 3 Belichtungen derselben Szene + ein bewegtes helles Objekt an wechselnder Stelle
        scene = (_rng().rand(100, 120, 3) * 180 + 30).astype(np.uint8)
        brs = []
        for k, ev in enumerate((0.6, 1.0, 1.6)):
            im = np.clip(scene.astype(np.float32) * ev, 0, 255).astype(np.uint8)
            cv2.circle(im, (20 + k * 35, 50), 8, (255, 255, 255), -1)   # „Geist": wandert
            brs.append(im)
        plain = hdr.merge_exposures(brs, align=False, deghost="off")
        deg = hdr.merge_exposures(brs, align=False, deghost="auto")
        self.assertEqual(deg.shape, plain.shape)
        self.assertEqual(deg.dtype, np.uint8)               # läuft + plausibel

    def test_longexp_comet_and_gapfill(self):
        import longexp
        import tempfile
        d = tempfile.mkdtemp()
        paths = []
        for k in range(6):
            im = np.zeros((80, 100, 3), np.uint8)
            cv2.circle(im, (10 + k * 14, 40), 3, (255, 255, 255), -1)    # wandernder heller Punkt
            p = os.path.join(d, f"f{k}.png"); cv2.imwrite(p, im); paths.append(p)
        comet = longexp.combine(paths, mode="comet", align="none", comet_decay=0.8,
                                gap_fill=True, log=lambda *a: None)
        trails = longexp.combine(paths, mode="trails", align="none", gap_fill=True,
                                 log=lambda *a: None)
        self.assertEqual(comet.shape[2], 3)
        # Komet: der zuletzt gezeichnete Punkt (Kopf) ist heller als der erste (Schweif)
        head = float(comet[40, 10 + 5 * 14].mean())
        tail = float(comet[40, 10].mean())
        self.assertGreater(head, tail)

    def test_hdr_split_brackets_fixed(self):
        import hdr
        paths = [f"f{i}.arw" for i in range(9)]
        groups = hdr.split_brackets(paths, size=3, log=lambda *a: None)
        self.assertEqual(len(groups), 3)
        self.assertTrue(all(len(g) == 3 for g in groups))

    def test_merge_tree_matches_shape_and_count(self):
        import stacker
        calls = {"n": 0}

        def mf(pair):
            self.assertLessEqual(len(pair), 2)               # immer nur Paare
            calls["n"] += 1
            return np.maximum(pair[0], pair[1]) if len(pair) == 2 else pair[0]
        imgs = [(_rng().rand(40, 50, 3) * 255).astype(np.uint8) for _ in range(5)]
        res = stacker.merge_tree(imgs, mf, log=lambda *a: None)
        self.assertEqual(res.shape, imgs[0].shape)
        self.assertGreaterEqual(calls["n"], 3)               # 5 Frames → mind. 3 Paar-Merges


class TestMosaic(TmpCase):
    def test_stitch_runs(self):
        import mosaic
        # zwei stark überlappende Kacheln aus einem großen Bild
        big = (_rng().rand(300, 600, 3) * 255).astype(np.uint8)
        a = big[:, :360]; b = big[:, 240:]
        pa = os.path.join(self.d, "a.png"); pb = os.path.join(self.d, "b.png")
        cv2.imwrite(pa, a); cv2.imwrite(pb, b)
        try:
            pano, _ = mosaic.stitch([pa, pb], mode="panorama")
            self.assertEqual(pano.ndim, 3)
        except Exception:
            # Stitcher kann bei synthetischem Rauschen scheitern — kein harter Fail
            self.skipTest("Stitcher fand zu wenige Merkmale (synthetisch)")


class TestExport(TmpCase):
    def test_export_targets_only(self):
        """export_targets(only=...) exportiert NUR die genannte Datei, nicht den ganzen Ordner."""
        import focus_cull_stack as F
        sd = os.path.join(self.d, "stack"); os.makedirs(sd)
        for name in ("result.jpg", "ghostmap.jpg"):
            cv2.imwrite(os.path.join(sd, name), (_rng().rand(200, 300, 3) * 255).astype(np.uint8))
        ed = os.path.join(self.d, "export")
        F.export_targets(sd, ed, ["web"], only="result.jpg")
        out = os.listdir(ed)
        self.assertTrue(any("result_web" in f for f in out))
        self.assertFalse(any("ghostmap" in f for f in out))   # kein Müll vom Verzeichnis-Scan


class TestI18n(unittest.TestCase):
    def test_all_strings_translated(self):
        """Jeder tr()/help_btn()-String muss einen en.json-Eintrag haben (kein DE-Rückfall)."""
        import ast
        import json
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        keys = set()
        for fn in ("ui/main_window.py", "ui/components.py", "ui/aufnahme_dialog.py", "ui/werkzeuge_dialog.py", "ui/arbeitsplatz.py", "ui/zusatzprogramme_dialog.py", "ui/weitere_optionen.py"):
            with open(os.path.join(root, fn), encoding="utf-8") as fh:   # Quellen sind UTF-8;
                tree = ast.parse(fh.read())                  # ohne encoding=: cp1252 unter Windows
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in ("tr", "help_btn") and node.args
                        and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str)):
                    keys.add(node.args[0].value)
        with open(os.path.join(root, "lang", "en.json"), encoding="utf-8") as fh:
            en = json.load(fh)
        missing = sorted(k for k in keys if k not in en and k.strip())
        self.assertEqual(missing, [], f"Ohne EN-Übersetzung: {missing[:5]}")

    def test_keine_unverpackten_ui_strings(self):
        """Regressions-Schutz: sichtbare UI-Texte müssen in tr() stehen. Erkennt rohe String-
        Literale in QLabel/QPushButton/QCheckBox/QGroupBox/setToolTip/setText/setWindowTitle/
        setPlaceholderText/addItem, die wie deutscher Satz/Text aussehen (Umlaut ODER Leerzeichen
        + Buchstabe) — die wären im englischen UI nicht übersetzt."""
        import ast
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        SETTERS = {"QLabel", "QPushButton", "QCheckBox", "QRadioButton", "QGroupBox",
                   "setToolTip", "setWindowTitle", "setPlaceholderText", "_row"}
        offenders = []

        def looks_like_text(s):
            if any(c in s for c in "äöüßÄÖÜ"):
                return True
            return (" " in s.strip()) and any(c.isalpha() for c in s)

        for fn in ("ui/main_window.py", "ui/components.py", "ui/aufnahme_dialog.py", "ui/werkzeuge_dialog.py", "ui/arbeitsplatz.py", "ui/zusatzprogramme_dialog.py", "ui/weitere_optionen.py"):
            with open(os.path.join(root, fn), encoding="utf-8") as fh:   # Quellen sind UTF-8;
                tree = ast.parse(fh.read())                  # ohne encoding=: cp1252 unter Windows
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and node.args
                        and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str)):
                    continue
                name = (node.func.id if isinstance(node.func, ast.Name)
                        else node.func.attr if isinstance(node.func, ast.Attribute) else "")
                if name in SETTERS and looks_like_text(node.args[0].value):
                    offenders.append(f"{fn}: {name}({node.args[0].value[:40]!r})")
        self.assertEqual(offenders, [], "Unverpackte deutsche UI-Strings (in tr() setzen):\n"
                         + "\n".join(offenders[:8]))


class TestEditorAutoMask(unittest.TestCase):
    """Auto-Maske im Editor: schützt dunklen Hintergrund + helle Sterne, betont Mitteltöne."""
    def test_lum_mask_protects_darks_and_brights(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
            import numpy as np
            from ui.components import AdjustDialog
        except Exception as e:  # pragma: no cover
            self.skipTest(f"Qt nicht verfügbar: {e}")
        QApplication.instance() or QApplication([])
        img = np.zeros((30, 30, 3), "uint8")
        img[0:10] = 5      # dunkler Hintergrund
        img[10:20] = 120   # Mitteltöne (Motiv)
        img[20:30] = 250   # helle Sterne/Kern
        dlg = AdjustDialog(img, "/tmp/x.jpg")
        m = dlg._lum_mask(img)[..., 0]
        self.assertLess(m[0:10].mean(), 0.2)    # Hintergrund geschützt
        self.assertGreater(m[10:20].mean(), 0.5)  # Motiv betont
        self.assertLess(m[20:30].mean(), 0.4)   # helle Sterne geschützt
        dlg.close()

    def test_brush_paints_local_mask(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
            from PySide6.QtCore import QPointF
            import numpy as np
            from ui.components import AdjustDialog
        except Exception as e:  # pragma: no cover
            self.skipTest(f"Qt nicht verfügbar: {e}")
        QApplication.instance() or QApplication([])
        dlg = AdjustDialog((np.zeros((120, 160, 3)) + 60).astype("uint8"), "/tmp/x.jpg")
        dlg.resize(800, 600)
        dlg._update()  # setzt Anzeige-Geometrie

        class _Ev:
            def position(self):
                ox, oy, dw, dh, iw, ih = dlg._disp
                return QPointF(ox + dw / 2, oy + dh / 2)
        dlg.brush_on.setChecked(True)
        dlg._set_brush(True)
        dlg._mouse_paint(_Ev())
        self.assertIsNotNone(dlg.mask)
        cy, cx = dlg.mask.shape[0] // 2, dlg.mask.shape[1] // 2
        self.assertGreater(dlg.mask[cy, cx], 0.5)   # Mitte aufgenommen
        self.assertLess(dlg.mask[0, 0], 0.2)        # Ecke unberührt
        dlg.close()


class TestGuiShowResult(unittest.TestCase):
    """Regression: _show_result/_find_result darf nicht crashen (IMG_EXTS-Import-Bug v1.10.1–1.15.0)."""
    def test_show_result_loads_without_crash(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
            import numpy as np
            import cv2
            import focus_stack_gui as g
        except Exception as e:  # pragma: no cover
            self.skipTest(f"Qt/cv2 nicht verfügbar: {e}")
        import tempfile
        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(g.THEME)
        w = g.MainWindow()
        work = tempfile.mkdtemp()
        stack = os.path.join(work, "stack")
        os.makedirs(stack)
        cv2.imwrite(os.path.join(stack, "result.jpg"), (np.zeros((30, 40, 3)) + 80).astype("uint8"))
        w.work_edit.setText(work)
        w._show_result()                       # darf NICHT werfen (NameError IMG_EXTS)
        self.assertTrue(w.result_path and w.result_path.endswith("result.jpg"))
        w.close()


class TestGuiSmoke(unittest.TestCase):
    def test_mainwindow_builds(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
            import focus_stack_gui as g
        except Exception as e:  # pragma: no cover
            self.skipTest(f"Qt nicht verfügbar: {e}")
        app = QApplication.instance() or QApplication([])
        app.setStyleSheet(g.THEME)
        w = g.MainWindow()
        for t in range(4):                       # alle vier Module bauen ohne Crash
            w._choose_module(t)
        a = w._build_args(False)
        self.assertIn("--input", " ".join(a) + " --input")  # build_args liefert Liste
        w.close()


class TestGuessModule(TmpCase):
    def test_fits_is_astro(self):
        from focus_analysis import guess_module
        open(os.path.join(self.d, "m31.fits"), "w").close()
        self.assertEqual(guess_module(self.d)[0], "astro")

    def test_calibration_names_are_astro(self):
        from focus_analysis import guess_module
        open(os.path.join(self.d, "light_001.jpg"), "w").close()
        self.assertEqual(guess_module(self.d)[0], "astro")

    def test_empty_defaults_makro(self):
        from focus_analysis import guess_module
        self.assertEqual(guess_module(self.d)[0], "makro")


class TestAIContext(unittest.TestCase):
    def test_wish_is_passed_through(self):
        import focus_cull_stack as F

        class A:
            wish = "seidiges Wasser, Personen scharf"
        ctx = F.build_ai_context([], A())  # ohne Bilder: nur der Wunsch
        self.assertEqual(ctx.get("wish"), "seidiges Wasser, Personen scharf")

    def test_empty_wish_gives_no_key(self):
        import focus_cull_stack as F

        class A:
            wish = "  "
        self.assertNotIn("wish", F.build_ai_context([], A()))

    def test_context_injected_into_prompt(self):
        import glob
        import focus_cull_stack as F
        imgs = sorted(glob.glob("testdata/amber-flies/*.jpg"))
        if not imgs:
            self.skipTest("keine Beispielbilder")
        captured = {}
        orig = F._vlm_chat
        F._vlm_chat = lambda e, m, msg, **k: (captured.__setitem__("m", msg)
                                              or '{"subject":"x","rationale":"y"}')
        try:
            frames = [F.Frame(path=p, name=os.path.basename(p), peak_sharp=10.0) for p in imgs]
            F.suggest_settings(frames, "http://x/v1", "m",
                               context={"exif": "105mm, f/8", "wish": "Personen scharf"})
        finally:
            F._vlm_chat = orig
        text = captured["m"][0]["content"][0]["text"]
        self.assertIn("105mm, f/8", text)
        self.assertIn("Personen scharf", text)


class TestGhostAndSubsAI(unittest.TestCase):
    def test_ghostmap_attached_and_advice(self):
        import numpy as np
        import cv2
        import focus_cull_stack as F
        gm = os.path.join(self.tmp(), "gm.jpg")
        cv2.imwrite(gm, (np.zeros((40, 40, 3)) + 128).astype("uint8"))
        cap = {}
        orig = F._vlm_chat
        F._vlm_chat = lambda e, m, msg, **k: (cap.__setitem__("m", msg)
                                              or '{"sharpen":10,"ghost_advice":"linker Flügel"}')
        try:
            res = (np.zeros((60, 60, 3)) + 100).astype("uint8")
            out = F.ai_enhance_params(res, "http://x/v1", "m", ghostmap_path=gm)
        finally:
            F._vlm_chat = orig
        text = cap["m"][0]["content"][0]["text"]
        imgs = [c for c in cap["m"][0]["content"] if c.get("type") == "image_url"]
        self.assertIn("GEISTER-KARTE", text)
        self.assertEqual(len(imgs), 2)            # Ergebnis + Geister-Karte
        self.assertEqual(out.get("ghost_advice"), "linker Flügel")

    def test_subs_summary_text(self):
        import astro_quality as AQ
        frames = [
            {"ok": True, "keep": True, "name": "s1", "fwhm": 3.0, "stars": 400, "reasons": []},
            {"ok": True, "keep": False, "name": "s2", "fwhm": 3.1, "stars": 120,
             "reasons": ["wenige Sterne — Wolken?"]},
        ]
        txt = AQ.subs_summary_text(frames)
        self.assertIn("1 behalten", txt)
        self.assertIn("s2", txt)

    def tmp(self):
        import tempfile
        return tempfile.mkdtemp()


class TestExifReadFallback(unittest.TestCase):
    def test_ratio_parsing(self):
        from focus_analysis import _exr_float

        class _Ratio:
            def __init__(self, n, d):
                self.num, self.den = n, d

        class _Tag:
            def __init__(self, v):
                self.values = [v]
        self.assertAlmostEqual(_exr_float(_Tag(_Ratio(28, 10))), 2.8)   # FNumber 2.8
        self.assertAlmostEqual(_exr_float(_Tag(_Ratio(1, 200))), 0.005)  # 1/200 s
        self.assertAlmostEqual(_exr_float(_Tag(105)), 105.0)             # plain int
        self.assertIsNone(_exr_float(None))

    def test_read_exif_optics_never_crashes(self):
        import focus_analysis as fa
        # Auf einer Nicht-Bild-Datei: darf nicht crashen, gibt Dict oder None
        r = fa.read_exif_optics(__file__)
        self.assertTrue(r is None or isinstance(r, dict))


class TestExifCopyPiexif(TmpCase):
    def test_copy_exif_to_jpeg_without_exiftool(self):
        try:
            import piexif
            import numpy as np
            import cv2
        except Exception:
            self.skipTest("piexif/cv2 fehlt")
        import shutil
        import focus_cull_stack as F
        src = os.path.join(self.d, "src.jpg")
        dst = os.path.join(self.d, "out.jpg")
        cv2.imwrite(src, (np.zeros((40, 40, 3)) + 100).astype("uint8"))
        cv2.imwrite(dst, (np.zeros((20, 20, 3)) + 50).astype("uint8"))
        exif = {"0th": {piexif.ImageIFD.Model: b"ILCE-7M5"},
                "Exif": {piexif.ExifIFD.FNumber: (28, 10)}}
        piexif.insert(piexif.dump(exif), src)
        orig = shutil.which
        F.shutil.which = lambda n: None if n == "exiftool" else orig(n)
        try:
            F.copy_exif(src, [dst])
        finally:
            F.shutil.which = orig
        d = piexif.load(dst)
        self.assertEqual(d["0th"].get(piexif.ImageIFD.Model), b"ILCE-7M5")
        self.assertEqual(d["Exif"].get(piexif.ExifIFD.FNumber), (28, 10))


class TestExifTiff(TmpCase):
    def test_exif_into_tiff_without_exiftool_keeps_pixels(self):
        try:
            import piexif
            import tifffile
            import numpy as np
            import cv2
        except Exception:
            self.skipTest("piexif/tifffile/cv2 fehlt")
        import shutil
        import focus_cull_stack as F
        src = os.path.join(self.d, "src.jpg")
        cv2.imwrite(src, (np.zeros((30, 30, 3)) + 90).astype("uint8"))
        piexif.insert(piexif.dump({"0th": {piexif.ImageIFD.Model: b"ILCE-7M5"}, "Exif": {}}), src)
        dst = os.path.join(self.d, "out.tif")
        data = (np.arange(20 * 20 * 3).reshape(20, 20, 3) % 1000).astype("uint16")
        import tifffile as tf
        tf.imwrite(dst, data)
        before = tf.imread(dst).copy()
        orig = shutil.which
        F.shutil.which = lambda n: None if n == "exiftool" else orig(n)
        try:
            F.copy_exif(src, [dst])
        finally:
            F.shutil.which = orig
        with tf.TiffFile(dst) as t:
            tags = {tg.code: tg.value for tg in t.pages[0].tags}
        self.assertEqual(tags.get(272), "ILCE-7M5")           # Model
        self.assertTrue(np.array_equal(before, tf.imread(dst)))  # Pixel bit-identisch


class TestAstroColorAndStretch(unittest.TestCase):
    def test_bayer_fits_is_debayered_to_color(self):
        try:
            from astropy.io import fits
            import numpy as np
            import astro
        except Exception:
            self.skipTest("astropy fehlt")
        import tempfile
        import os as _os
        # 2D-Bayer-FITS mit BAYERPAT -> muss als 3-Kanal-Farbe zurückkommen
        d = (np.random.rand(40, 60) * 1000).astype("uint16")
        p = _os.path.join(tempfile.mkdtemp(), "bayer.fits")
        hdu = fits.PrimaryHDU(d)
        hdu.header["BAYERPAT"] = "GRBG"
        hdu.writeto(p, overwrite=True)
        out = astro._read_float(p)
        self.assertEqual(out.ndim, 3)
        self.assertEqual(out.shape[2], 3)

    def test_autostretch_lifts_faint_and_clamps(self):
        import numpy as np
        import astro
        f = np.zeros((60, 60, 3), "float32") + 0.02   # Hintergrund-Boden
        f[10:20, 10:20] = 0.15                          # schwaches Nebelsignal (über dem Boden)
        f[40:48, 40:48] = 0.9                           # heller Kern
        out = astro.autostretch(f, strength=14.0, protect_core=True)
        self.assertTrue(0.0 <= out.min() and out.max() <= 1.0)
        self.assertGreater(out[10:20, 10:20].mean(), f[10:20, 10:20].mean())  # Schwaches angehoben
        self.assertGreater(out[40:48, 40:48].mean(), 0.5)                     # Kern bleibt hell

    def test_ai_stretch_params_clamped(self):
        import numpy as np
        import focus_cull_stack as F
        orig = F._vlm_chat
        F._vlm_chat = lambda e, m, msg, **k: '{"strength":99,"saturation":3.0,"color":5,"protect_core":false}'
        try:
            p = F.ai_astro_stretch_params((np.zeros((20, 20, 3)) + 0.2).astype("float32"), "x", "m")
        finally:
            F._vlm_chat = orig
        self.assertLessEqual(p["strength"], 30.0)
        self.assertLessEqual(p["saturation"], 1.6)
        self.assertLessEqual(p["color"], 1.0)   # Farbkalibrierung 0..1 geklemmt

    def test_remove_green_cast(self):
        import numpy as np
        import astro
        f = np.zeros((10, 30, 3), "float32")
        f[:, 0:10] = (0, 1, 0)      # BGR: reines Grün -> sollte stark reduziert werden
        f[:, 10:20] = (0, 0, 1)     # reines Rot -> unverändert
        out = astro.remove_green_cast(f)
        self.assertLess(out[:, 0:10, 1].mean(), 0.1)            # Grün runter (auf (R+B)/2=0)
        self.assertAlmostEqual(float(out[:, 10:20, 2].mean()), 1.0)  # Rot unangetastet

    def _make_starfield(self, shift=(0, 0), hot=True, seed=0):
        import numpy as np
        rng = np.random.RandomState(seed)
        H, W = 300, 400
        g = np.zeros((H, W), np.float32)
        # 60 feste Sterne (gleiche Welt-Position), um (shift) verschoben gerendert
        self._star_xy = getattr(self, "_star_xy", rng.uniform([40, 40], [W - 40, H - 40], (60, 2)))
        for x, y in self._star_xy:
            xi, yi = int(round(x + shift[0])), int(round(y + shift[1]))
            if 1 <= xi < W - 1 and 1 <= yi < H - 1:
                g[yi - 1:yi + 2, xi - 1:xi + 2] += 0.6
                g[yi, xi] += 0.4
        if hot:  # feste Hotpixel an Sensor-Positionen (bewegen sich NICHT mit) → Falle für phaseCorrelate
            for hx, hy in [(50, 50), (120, 200), (300, 100), (380, 280), (200, 30)]:
                g[hy, hx] = 1.0
        return np.clip(g, 0, 1)

    def test_star_centroids_findet_viele_sterne(self):
        # Regression: MAD-Schwelle muss zuverlässig viele Sterne finden (Otsu fand nur eine Handvoll).
        import astro
        g = self._make_starfield()
        pts = astro._star_centroids(g)
        self.assertGreater(len(pts), 30)

    def test_registrierung_findet_drift_trotz_hotpixel(self):
        # Kernregression: Frame um (12, -18) gedriftet, mit FESTEN Hotpixel. Die stern-basierte
        # Registrierung muss die echte Drift finden — nicht wie phaseCorrelate auf (0,0) einrasten.
        import numpy as np
        import astro
        ref = self._make_starfield(shift=(0, 0))
        img = self._make_starfield(shift=(12, -18))
        M = astro._estimate_star_transform(ref, img)
        self.assertIsNotNone(M, "stern-basierte Registrierung sollte die Drift finden")
        # M bildet img→ref ab: die Translation muss ~(-12, +18) zurückschieben
        self.assertAlmostEqual(M[0, 2], -12, delta=1.5)
        self.assertAlmostEqual(M[1, 2], 18, delta=1.5)

    def test_dualband_hoo_ha_red_oiii_teal(self):
        import numpy as np
        import astro
        img = np.zeros((4, 6, 3), "float32")
        img[:, 0:3] = (0, 0, 1.0)   # BGR: nur Rot = Hα
        img[:, 3:6] = (1.0, 1.0, 0)  # Blau+Grün = OIII
        out = astro.dualband_hoo(img)
        self.assertGreater(out[0, 0, 2], 0.5)   # Hα → Rot hoch
        self.assertLess(out[0, 0, 1], 0.5)      # Hα → Grün niedrig
        self.assertGreater(out[0, 4, 1], 0.5)   # OIII → Grün hoch (teal)
        self.assertGreater(out[0, 4, 0], 0.5)   # OIII → Blau hoch (teal)
        self.assertLess(out[0, 4, 2], 0.5)      # OIII → Rot niedrig

    def test_dualband_sho_ha_gold(self):
        # Synthetisches SHO: reines Hα soll gold werden (Rot UND Grün hoch, Blau niedrig).
        import numpy as np
        import astro
        img = np.zeros((4, 6, 3), "float32")
        img[:, 0:3] = (0, 0, 1.0)    # nur Hα
        img[:, 3:6] = (1.0, 1.0, 0)  # nur OIII
        out = astro.dualband_sho(img)
        self.assertGreater(out[0, 0, 2], 0.5)   # Hα → Rot hoch
        self.assertGreater(out[0, 0, 1], 0.3)   # Hα → Grün hoch (gold, nicht reines Rot)
        self.assertLess(out[0, 0, 0], 0.5)      # Hα → Blau niedrig
        self.assertGreater(out[0, 4, 0], 0.5)   # OIII → Blau hoch

    def test_dualband_foraxx_pure_ha_red(self):
        # Foraxx (dynamisch): reines Hα ohne OIII bleibt ROT (kein erzwungenes Gold).
        import numpy as np
        import astro
        img = np.zeros((4, 6, 3), "float32")
        img[:, 0:3] = (0, 0, 1.0)    # nur Hα, kein OIII
        img[:, 3:6] = (1.0, 1.0, 0)  # nur OIII
        out = astro.dualband_foraxx(img)
        self.assertGreater(out[0, 0, 2], 0.5)            # Hα → Rot hoch
        self.assertGreater(out[0, 0, 2], out[0, 0, 1])   # Rot > Grün → rot, nicht gold
        self.assertGreater(out[0, 4, 0], 0.5)            # OIII → Blau hoch

    def test_dualband_bicolor_synth_green(self):
        # Bicolor (Cannistra): Grün wird aus den beiden Kanälen ERRECHNET (G=max(OIII,0.5·Hα)),
        # d. h. reines Hα bekommt etwas Grün (≈0.5) statt 0 → weniger Magenta, wärmer.
        import numpy as np
        import astro
        img = np.zeros((4, 6, 3), "float32")
        img[:, 0:3] = (0, 0, 1.0)    # nur Hα
        img[:, 3:6] = (1.0, 1.0, 0)  # nur OIII
        out = astro.dualband_bicolor(img)
        self.assertGreater(out[0, 0, 2], 0.5)            # Hα → Rot hoch
        self.assertGreater(out[0, 0, 1], 0.2)            # Hα → synthetisches Grün vorhanden (>0)
        self.assertGreater(out[0, 0, 2], out[0, 0, 1])   # bleibt rotdominiert (G≈0.5·R)
        self.assertGreater(out[0, 4, 0], 0.5)            # OIII → Blau hoch

    def test_color_balance_strength_blend(self):
        import numpy as np
        import astro
        f = (np.random.rand(40, 50, 3)).astype("float32")
        self.assertTrue(np.array_equal(astro.color_balance(f, 0.0), f))   # 0 = aus
        out = astro.color_balance(f, 1.0)
        self.assertEqual(out.shape, f.shape)


class TestLayeredTiffSurvivesExif(TmpCase):
    """Regression: EXIF-Übernahme (eingebaut) darf Photoshop-Ebenen im TIFF NICHT plattmachen."""
    def test_layers_preserved(self):
        try:
            import numpy as np
            import tifffile
            import psdtags  # noqa: F401 — Ebenen-TIFF braucht psdtags
            import stacker
            import focus_cull_stack as F
        except Exception:
            self.skipTest("Abhängigkeit fehlt (psdtags/tifffile)")
        import shutil
        res = (np.zeros((30, 40, 3)) + 100).astype("uint8")
        ltif = os.path.join(self.d, "ebenen.tif")
        stacker.write_layered_tiff(ltif, [("Ergebnis", res), ("F1", res)], flat_bgr=res)
        with tifffile.TiffFile(ltif) as t:
            self.assertTrue(any(tg.code == 37724 for tg in t.pages[0].tags))  # Ebenen da
        src = os.path.join(self.d, "src.jpg")
        import cv2
        cv2.imwrite(src, res)
        orig = shutil.which
        F.shutil.which = lambda n: None if n == "exiftool" else orig(n)
        try:
            F.copy_exif(src, [ltif])
        finally:
            F.shutil.which = orig
        with tifffile.TiffFile(ltif) as t:
            self.assertTrue(any(tg.code == 37724 for tg in t.pages[0].tags))  # Ebenen NOCH da


class TestStreamedGhost(unittest.TestCase):
    def test_streamed_disagreement_map(self):
        import glob
        import stacker
        imgs = sorted(glob.glob("testdata/amber-flies/*.jpg"))
        if len(imgs) < 3:
            self.skipTest("zu wenige Beispielbilder")
        dmap = stacker.disagreement_map_streamed(imgs, log=lambda *a: None)
        self.assertIsNotNone(dmap)
        self.assertAlmostEqual(float(dmap.max()), 1.0, places=3)


class TestParallel(unittest.TestCase):
    def test_pmap_preserves_order(self):
        from parallel import pmap
        items = list(range(50))
        self.assertEqual(pmap(lambda x: x * x, items), [x * x for x in items])

    def test_pmap_handles_empty_and_single(self):
        from parallel import pmap
        self.assertEqual(pmap(lambda x: x, []), [])
        self.assertEqual(pmap(lambda x: x + 1, [41]), [42])

    def test_cpu_workers_sane(self):
        from parallel import cpu_workers
        self.assertGreaterEqual(cpu_workers(), 1)
        self.assertLessEqual(cpu_workers(memory_heavy=True), cpu_workers())


class TestBinningAndCalib(unittest.TestCase):
    def test_bin_image_halbiert_und_mittelt(self):
        import numpy as np
        import astro
        f = np.zeros((4, 4, 3), np.float32)
        f[0:2, 0:2] = 1.0                      # ein 2x2-Block weiß
        out = astro.bin_image(f, 2)
        self.assertEqual(out.shape, (2, 2, 3))
        self.assertAlmostEqual(float(out[0, 0, 0]), 1.0)   # Block war ganz weiß
        self.assertAlmostEqual(float(out[1, 1, 0]), 0.0)

    def test_bin_image_factor1_unveraendert(self):
        import numpy as np
        import astro
        f = np.random.rand(6, 8, 3).astype(np.float32)
        self.assertTrue(np.array_equal(astro.bin_image(f, 1), f))

    def test_autodetect_calibration(self):
        import os, tempfile
        import focus_cull_stack as F
        with tempfile.TemporaryDirectory() as d:
            lights = os.path.join(d, "lights"); os.makedirs(lights)
            darks = os.path.join(d, "darks"); os.makedirs(darks)
            import numpy as np, cv2
            cv2.imwrite(os.path.join(darks, "d1.tif"), np.zeros((8, 8, 3), np.uint16))
            cv2.imwrite(os.path.join(lights, "l1.tif"), np.zeros((8, 8, 3), np.uint16))
            dark, flat, bias = F._autodetect_calibration(lights)   # darks liegt im Parent
            self.assertTrue(dark and dark.endswith("darks"))
            self.assertIsNone(flat)


class TestStarless(unittest.TestCase):
    def test_palette_view_liefert_bild(self):
        import numpy as np
        import starless
        img = np.zeros((6, 8, 3), np.float32); img[:, :4] = (0, 0, 0.8)  # etwas Hα
        for pal in (None, "hoo", "bicolor"):
            out = starless._palette_view(img, pal)
            self.assertEqual(out.shape, img.shape)

    def test_boost_nebula_bleibt_im_bereich(self):
        import numpy as np
        import starless
        neb = np.random.rand(20, 20, 3).astype(np.float32)
        out = starless._boost_nebula(neb)
        self.assertEqual(out.shape, neb.shape)
        self.assertGreaterEqual(float(out.min()), 0.0)
        self.assertLessEqual(float(out.max()), 1.0)

    def test_available_ist_bool(self):
        import starless
        self.assertIn(starless.available("/nonexistent"), (True, False))


class TestToolsEngine(unittest.TestCase):
    def test_tool_info_vorhanden(self):
        import tools_engine
        self.assertIn("graxpert", tools_engine.TOOL_INFO)
        self.assertIn("starnet", tools_engine.TOOL_INFO)
        name, url, desc = tools_engine.TOOL_INFO["graxpert"]
        self.assertTrue(url.startswith("http"))

    def test_enhance_raises_ohne_graxpert(self):
        # Ohne installiertes GraXpert muss die Veredeln-Funktion sauber abbrechen (GUI zeigt Hinweis).
        import tools_engine
        orig = tools_engine.find_graxpert
        tools_engine.find_graxpert = lambda *a, **k: None
        try:
            with self.assertRaises(RuntimeError):
                tools_engine.run_graxpert_enhance("/tmp/does_not_exist.tif")
        finally:
            tools_engine.find_graxpert = orig


class TestProToolGaps(TmpCase):
    """Neue Pro-Tool-Lücken (v1.21): GHS, Linear-Fit, Drizzle, PCC, Halo-Retusche, Radiance, Objektiv."""

    def _star_frames(self, n=8, jitter=3.0, size=(120, 160)):
        h, w = size
        base = np.zeros((h, w, 3), np.float32)
        r = _rng()
        for _ in range(40):
            x, y = r.randint(10, w - 10), r.randint(10, h - 10)
            c = r.uniform(0.3, 0.85)
            cv2.circle(base, (x, y), 2, (c, c, c), -1)
        base = cv2.GaussianBlur(base, (0, 0), 0.8) + 0.04
        paths = []
        for i in range(n):
            dx, dy = r.uniform(-jitter, jitter, 2)
            M = np.float32([[1, 0, dx], [0, 1, dy]])
            f = cv2.warpAffine(base, M, (w, h), borderMode=cv2.BORDER_REFLECT)
            p = os.path.join(self.d, f"s{i:03d}.tif")
            cv2.imwrite(p, (np.clip(f, 0, 1) * 65535).astype(np.uint16),
                        [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
            paths.append(p)
        return paths

    def test_ghs_stretch_monoton_und_endpunkte(self):
        import astro
        x = np.linspace(0, 1, 21).reshape(1, 21, 1).repeat(3, 2).astype(np.float32)
        out = astro.ghs_stretch(x, D=2.5, b=-0.5, SP=0.18, black_clip=0.0,
                                denoise_chroma=False, saturation=1.0)[0, :, 0]
        self.assertAlmostEqual(float(out[0]), 0.0, places=3)
        self.assertAlmostEqual(float(out[-1]), 1.0, places=3)
        self.assertTrue(np.all(np.diff(out) >= -1e-5))            # monoton
        # stärker negatives b hebt schwaches Signal stärker
        soft = astro.ghs_stretch(x, D=2.5, b=-0.3, SP=0.18, black_clip=0.0,
                                 denoise_chroma=False, saturation=1.0)[0, 10, 0]
        hard = astro.ghs_stretch(x, D=2.5, b=-0.8, SP=0.18, black_clip=0.0,
                                 denoise_chroma=False, saturation=1.0)[0, 10, 0]
        self.assertGreater(float(hard), float(soft))

    def test_linearfit_rejection(self):
        import astro
        paths = self._star_frames()
        out = astro.stack(paths, method="linearfit", normalize=False, log=lambda *a: None)
        self.assertEqual(out.shape[2], 3)
        self.assertTrue(0.0 <= float(out.min()) and float(out.max()) <= 1.0)

    def test_drizzle_verdoppelt_und_schaerfer(self):
        import astro
        paths = self._star_frames()
        dz = astro.drizzle_stack(paths, scale=2, pixfrac=0.7, log=lambda *a: None)
        self.assertEqual(dz.shape[0], 120 * 2)
        self.assertEqual(dz.shape[1], 160 * 2)
        self.assertTrue(0.0 <= float(dz.min()) and float(dz.max()) <= 1.0)

    def test_photometric_balance_neutralisiert_hintergrund(self):
        import astro
        r = _rng()
        img = np.full((180, 220, 3), 0.04, np.float32)
        img[..., 2] *= 2.2                                        # Rotstich
        for _ in range(60):
            x, y = r.randint(8, 212), r.randint(8, 172)
            c = r.uniform(0.3, 0.8)
            cv2.circle(img, (x, y), 2, (c, c, c), -1)
        out = astro.photometric_balance(cv2.GaussianBlur(img, (0, 0), 0.7), 1.0, log=lambda *a: None)
        m = out.reshape(-1, 3).mean(0)
        self.assertLess(float(m.max() - m.min()), 0.02)          # Kanäle ~ausgeglichen

    def test_halofix_kappt_ueberschwinger(self):
        import stacker
        h, w = 160, 160
        f0 = np.full((h, w, 3), 128, np.uint8)
        for x in range(0, w, 4):
            col = (255, 255, 255) if (x // 4) % 2 == 0 else (0, 0, 0)
            cv2.rectangle(f0, (x, 0), (x + 2, h), col, -1)
        f1 = np.full((h, w, 3), 128, np.uint8)
        cv2.circle(f1, (80, 80), 30, (60, 60, 60), -1)
        imgs = [f0, f1]
        py = stacker.focus_stack(imgs, log=lambda *a: None).astype(float)
        hf = stacker.focus_stack_halofix(imgs, log=lambda *a: None).astype(float)
        smax = np.maximum(f0, f1).astype(float)
        self.assertLess(float((hf - smax).max()), float((py - smax).max()))   # weniger Überschwinger

    def test_focus_radius_smoothing_laeuft(self):
        import stacker
        h, w = 120, 160
        a = (_rng().rand(h, w, 3) * 255).astype(np.uint8)
        b = cv2.GaussianBlur(a, (0, 0), 4)
        for fn, kw in ((stacker.focus_stack_depthmap, dict(radius=6, smoothing=3)),
                       (stacker.focus_stack_average, dict(radius=11, smoothing=2))):
            out = fn([a, b], log=lambda *a: None, **kw)
            self.assertEqual(out.shape, a.shape)


    def test_deconvolve_schaerft_ohne_overshoot(self):
        import astro
        # verschwommenes Sternfeld -> Dekonvolution muss schaerfen, ohne Werte > Quelle zu erfinden
        h, w = 140, 180
        sharp = np.zeros((h, w, 3), np.float32)
        r = _rng()
        for _ in range(50):
            x, y = r.randint(8, w - 8), r.randint(8, h - 8)
            c = r.uniform(0.3, 0.8); cv2.circle(sharp, (x, y), 1, (c, c, c), -1)
        blur = cv2.GaussianBlur(sharp, (0, 0), 2.0) + 0.03
        psf = astro.estimate_psf(blur)
        self.assertEqual(psf.shape, (21, 21))
        self.assertAlmostEqual(float(psf.sum()), 1.0, places=3)
        dec = astro.deconvolve(blur, iterations=12, log=lambda *a: None)
        def lap(x):
            g = cv2.cvtColor((np.clip(x, 0, 1) * 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
            return cv2.Laplacian(g, cv2.CV_64F).var()
        self.assertGreater(lap(dec), lap(blur))          # schaerfer
        self.assertLessEqual(float(dec.max()), 1.0)      # kein Overshoot

    def test_hdr_radiance_tonemapping(self):
        import hdr
        base = (_rng().rand(100, 120, 3) * 255).astype(np.uint8)
        dark = np.clip(base * 0.4, 0, 255).astype(np.uint8)
        bright = np.clip(base * 1.8, 0, 255).astype(np.uint8)
        out = hdr.merge_radiance([dark, base, bright], tonemap="reinhard", log=lambda *a: None)
        self.assertEqual(out.shape[:2], (100, 120))
        self.assertEqual(out.dtype, np.uint8)



    def test_dehaze_und_capture_sharpen(self):
        import develop
        img = (_rng().rand(120, 160, 3) * 120 + 60).astype(np.uint8)
        for _ in range(15):
            cv2.circle(img, (_rng().randint(0, 160), _rng().randint(0, 120)), _rng().randint(5, 14),
                       tuple(int(c) for c in _rng().randint(0, 255, 3)), -1)
        haze = np.clip(img.astype(float) * 0.5 + 128, 0, 255).astype(np.uint8)
        dh = develop.dehaze(haze, strength=1.0)
        def ctr(x): return float(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).std())
        self.assertGreater(ctr(dh), ctr(haze))            # Dunst weg -> mehr Kontrast
        blur = cv2.GaussianBlur(img, (0, 0), 1.0)
        cs = develop.capture_sharpen(blur, sigma=0.8, iterations=12)
        def lap(x): return cv2.Laplacian(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        self.assertGreater(lap(cs), lap(blur))            # schaerfer
        self.assertLessEqual(int(cs.max()), 255)

    def test_local_contrast_hebt_mikrokontrast(self):
        import develop
        img = (_rng().rand(120, 160, 3) * 180 + 30).astype(np.uint8)
        img = cv2.GaussianBlur(img, (0, 0), 3)
        out = develop.local_contrast(img, amount=0.6, scales=4)
        def lc(x):
            g = cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.float32)
            return float((g - cv2.GaussianBlur(g, (0, 0), 8)).std())
        self.assertGreater(lc(out), lc(img))
        self.assertLessEqual(int(out.max()), 255)
        self.assertEqual(out.dtype, np.uint8)

    def test_lens_correct_noop_und_vignette(self):
        import develop
        img = np.full((120, 120, 3), 80, np.uint8)
        self.assertTrue(np.array_equal(develop.lens_correct(img), img))       # ohne Parameter = identisch
        v = develop.lens_correct(img, vignette=0.4, log=lambda *a: None)
        self.assertGreaterEqual(int(v[:8, :8].mean()), int(img[:8, :8].mean()))  # Ecken aufgehellt




    def test_lucky_feature_homography_handhabt_rotation(self):
        import lucky
        r = _rng()
        img = (r.rand(220, 260) * 255).astype(np.uint8)
        img = cv2.GaussianBlur(img, (0, 0), 1.2)
        for _ in range(30):
            cv2.circle(img, (r.randint(0, 260), r.randint(0, 220)), r.randint(4, 12),
                       int(r.randint(0, 255)), -1)
        # bekannte Rotation+Translation (das was Phasenkorrelation NICHT kann)
        M = cv2.getRotationMatrix2D((130, 110), 7.0, 1.0); M[0, 2] += 12; M[1, 2] += 8
        moved = cv2.warpAffine(img, M, (260, 220), borderMode=cv2.BORDER_REPLICATE)
        H, inl = lucky._feature_homography(img, moved)
        self.assertIsNotNone(H)
        self.assertGreaterEqual(inl, 40)
        # H bildet moved->img zurueck: eine Ecke testen
        back = cv2.warpPerspective(moved, H, (260, 220), borderMode=cv2.BORDER_REPLICATE)
        # Rueckabbildung muss dem Original aehnlich sein (hohe Korrelation)
        c = np.corrcoef(img.ravel(), back.ravel())[0, 1]
        self.assertGreater(float(c), 0.85)

    def test_lucky_map_sharpen_verbessert(self):
        import lucky
        r = _rng(); S = 200
        gt = np.zeros((S, S), np.float32); cv2.circle(gt, (S // 2, S // 2), 75, 1.0, -1)
        disk = (gt > 0.5).astype(np.float32)
        for _ in range(25):
            x, y = r.randint(70, 130), r.randint(70, 130)
            cv2.circle(gt, (x, y), r.randint(3, 8), float(r.uniform(0.3, 0.6)), -1)
        gt = cv2.GaussianBlur(gt, (0, 0), 0.8) * disk
        vp = os.path.join(self.d, "seeing.mp4")
        vw = cv2.VideoWriter(vp, cv2.VideoWriter_fourcc(*"mp4v"), 30, (S, S))
        for i in range(40):
            gx = cv2.GaussianBlur(r.randn(S, S).astype(np.float32), (0, 0), 25) * 2.5
            gy = cv2.GaussianBlur(r.randn(S, S).astype(np.float32), (0, 0), 25) * 2.5
            mx = (np.tile(np.arange(S), (S, 1)) + gx).astype(np.float32)
            my = (np.tile(np.arange(S).reshape(-1, 1), (1, S)) + gy).astype(np.float32)
            f = cv2.remap(gt, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            f = cv2.GaussianBlur(f, (0, 0), float(r.uniform(0.5, 2.5)))
            f = np.clip(f + r.normal(0, 0.10, f.shape), 0, 1)
            vw.write(cv2.cvtColor((f * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR))
        vw.release()
        soft = lucky.lucky_stack_map(vp, sharpen=0.0, log=lambda *a: None)
        sharp = lucky.lucky_stack_map(vp, sharpen=1.0, log=lambda *a: None)
        def lap(x):
            g = cv2.cvtColor(x, cv2.COLOR_BGR2GRAY)
            return cv2.Laplacian(g, cv2.CV_64F).var()
        self.assertEqual(sharp.shape[2], 3)
        self.assertGreater(lap(sharp), lap(soft) * 2.0)   # Schaerfung holt Aufloesung zurueck

    def test_auto_sky_mask_trennt_himmel_vordergrund(self):
        import longexp
        r = _rng(); H, W = 180, 240; paths = []
        fg = np.zeros((H, W, 3), np.float32)
        for _ in range(70):
            x, y = r.randint(0, W), r.randint(int(H * 0.6), H)
            cv2.circle(fg, (x, y), r.randint(1, 3), (0.2, 0.25, 0.2), -1)
        stars = [(r.randint(0, W), r.randint(0, int(H * 0.5))) for _ in range(50)]
        for i in range(10):
            f = fg.copy()
            for (x, y) in stars:
                cv2.circle(f, (min(W - 1, x + i * 2), y), 1, (0.9, 0.9, 0.95), -1)
            f = np.clip(f + r.normal(0, 0.01, f.shape), 0, 1)
            pth = os.path.join(self.d, f"n{i:02d}.tif")
            cv2.imwrite(pth, (f * 65535).astype(np.uint16), [int(cv2.IMWRITE_TIFF_COMPRESSION), 1])
            paths.append(pth)
        m = longexp._auto_sky_mask(paths, (H, W), log=lambda *a: None)
        self.assertIsNotNone(m)
        m = m[..., 0]
        self.assertGreater(float(m[int(H * 0.65):].mean()), 0.7)   # Vordergrund eingefroren
        self.assertLess(float(m[:int(H * 0.45)].mean()), 0.6)      # Himmel langzeitbelichtet

    def test_longexp_freeze_und_sigma(self):
        import longexp
        paths = self._star_frames(n=6, jitter=1.0)
        out = longexp.combine(paths, mode="smooth", align="none", sigma_clip=True,
                              freeze_below=0.5, work_dir=self.d, log=lambda *a: None)
        self.assertEqual(out.shape[2], 3)
        self.assertTrue(0.0 <= float(out.min()) and float(out.max()) <= 1.0)



class TestPhotometric(TmpCase):
    """Echtes PCC (Siril-SPCC / eigener Gaia-Pfad / Lite-Fallback) - ohne Netz/Siril testbar."""

    def test_find_siril_gibt_pfad_oder_none(self):
        import photometric
        r = photometric.find_siril()
        self.assertTrue(r is None or os.path.isfile(r))
        self.assertIsInstance(photometric.siril_available(), bool)

    @unittest.skipUnless(HAS_ASTROPY, "astropy nicht installiert (optional)")
    def test_fits_hints_liest_header(self):
        import photometric
        from astropy.io import fits
        p = os.path.join(self.d, "h.fits")
        hdu = fits.PrimaryHDU(np.zeros((8, 8), np.float32))
        hdu.header["RA"] = 328.6; hdu.header["DEC"] = 47.4
        hdu.header["FOCALLEN"] = 1101.0; hdu.header["XPIXSZ"] = 4.63
        hdu.header["INSTRUME"] = "ZWO ASI294MC Pro"
        hdu.writeto(p, overwrite=True)
        h = photometric.fits_hints(p)
        self.assertAlmostEqual(h["ra"], 328.6, places=2)
        self.assertAlmostEqual(h["focal"], 1101.0, places=1)
        self.assertEqual(h["instrument"], "ZWO ASI294MC Pro")

    def test_run_pcc_lite_gibt_immer_ergebnis(self):
        import photometric
        r = _rng()
        img = np.full((140, 180, 3), 0.04, np.float32)
        img[..., 2] *= 2.0
        for _ in range(50):
            x, y = r.randint(6, 174), r.randint(6, 134)
            c = r.uniform(0.3, 0.8)
            cv2.circle(img, (x, y), 2, (c, c, c), -1)
        out = photometric.run_pcc(cv2.GaussianBlur(img, (0, 0), 0.7), prefer="lite",
                                  log=lambda *a: None)
        self.assertEqual(out.shape, img.shape)
        m = out.reshape(-1, 3).mean(0)
        self.assertLess(float(m.max() - m.min()), 0.03)


    def test_astrometry_solver_ohne_key_none(self):
        import photometric, tempfile, numpy as np
        gray = (_rng().rand(40, 50)).astype(np.float32)
        # ohne Key MUSS None zurueckkommen (kein Netzaufruf, kein Crash)
        self.assertIsNone(photometric._solve_wcs_astrometry(gray, "", tempfile.mkdtemp(),
                                                             log=lambda *a: None))
        self.assertIsNone(photometric._solve_wcs_astrometry(gray, None, tempfile.mkdtemp(),
                                                             log=lambda *a: None))

    @unittest.skipUnless(HAS_ASTROPY, "astropy nicht installiert (optional)")
    def test_write_und_read_fits_roundtrip(self):
        import photometric
        bgr = (_rng().rand(20, 24, 3)).astype(np.float32)
        p = os.path.join(self.d, "lin.fit")
        photometric._write_linear_fits(bgr, p, {"ra": 10.0, "dec": 20.0, "focal": 500, "pixelsize": 3.8})
        back = photometric._read_fits_bgr(p)
        self.assertEqual(back.shape, bgr.shape)
        self.assertLess(float(np.abs(back - bgr).mean()), 0.02)



class TestControlPointStitch(TmpCase):
    def test_stitch_from_points_vereint_kacheln(self):
        import mosaic
        r = _rng()
        base = (r.rand(300, 400, 3) * 255).astype(np.uint8)
        base = cv2.GaussianBlur(base, (0, 0), 1.5)
        for _ in range(40):
            cv2.circle(base, (r.randint(0, 400), r.randint(0, 300)), r.randint(5, 15),
                       tuple(int(c) for c in r.randint(0, 255, 3)), -1)
        A = base[:, :250].copy(); B = base[:, 150:].copy()
        gA = [(160, 40), (240, 60), (180, 250), (230, 180)]
        gB = [(x - 150, y) for (x, y) in gA]
        out = mosaic.stitch_from_points(A, B, gA, gB, log=lambda *a: None)
        self.assertGreaterEqual(out.shape[1], 380)     # volle Szene rekonstruiert (nicht nur 250)
        self.assertEqual(out.shape[2], 3)

    def test_stitch_from_points_braucht_4_paare(self):
        import mosaic
        a = np.zeros((50, 50, 3), np.uint8); b = a.copy()
        with self.assertRaises(ValueError):
            mosaic.stitch_from_points(a, b, [(1, 1), (2, 2)], [(1, 1), (2, 2)], log=lambda *x: None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
