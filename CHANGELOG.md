# Changelog

*[🇩🇪 Deutsche Version](CHANGELOG.de.md)*

All notable changes to ForgePix. Format based on
[Keep a Changelog](https://keepachangelog.com/), versioning per
[SemVer](https://semver.org/).

## [Unreleased]

### Capture: Moon, autofocus on rising HFR, everything in the window and on the server

* **New: Moon as a condition.** Maximum Moon altitude, minimum distance to the target, maximum
  illumination. These apply only while the Moon is up.
  * The own calculation needs no network.
  * Against astropy at 200 times in 2025–2027: position median 0.085° (95 %: 0.22°), altitude
    median 0.05° (95 %: 0.14°), illumination at most 0.002 off.
  * Without parallax the altitude would be 0.84° off.
* **New: autofocus when the stars grow** (HFR rise in percent).
  * The median of the last 3 frames is compared with that of the first 3 after focusing. The HFR
    is written to the FITS header.
  * Measured on real series:
    * ASI294 M27 drifts from 1.75 to 1.95 px and has one outlier at 4.15 px.
    * Seestar IC 5146 scatters ±10 %.
    * With 15 % there was no false trigger on either. Synthetic blur from frame 13 triggered
      after frame 14. With 10 %, M27 would have triggered on the drift.
  * Frames without measurable stars do not count. No placeholder enters the comparison.
* **Added to the window what the sequence could already do:**
  * End time (local time; daylight saving of the target day is respected).
  * What happens on star loss: repeat the frame or keep it.
* **Server:** Moon, HFR trigger, star loss and end time are passed through.
  * New direct commands for the dome (open, close, azimuth, park) and the flat panel (on, off).
  * All 15 direct commands now have buttons in the client and work against the ASCOM Alpaca
    simulators.
* **Tests:** Every sequence parameter must appear in the window and on the server, and every
  server action needs a button. Counter-check: a new parameter that exists only in the core makes
  the test fail.

### Interface: every function reachable

Counted: 44 of 184 command-line switches could not be reached from the interface.

* **Fixed:** The GraXpert path under "External tools" was saved but never passed to the run. The
  pipeline searched for GraXpert itself and did not find a program in a custom location.
* **Astro → More processing settings → "More settings":** 17 new controls.
  * Background limit, drizzle drop size, crop borders.
  * Deconvolution star protection and smoothing, DDP sharpness.
  * Stripe patterns, Larson-Sekanina with comet nucleus, image formula on the linear stack.
  * GraXpert denoising and GPU.
  * Own AI models: off, experimental, strength, device, model folder.
* **Combine & result:** sharpening radius, AI upscale 2×, memory limit.
* **Untouched controls produce no switch.** The run is then exactly as before.
* **New windows:**
  * Lucky imaging with share, sharpening, drizzle, refine and alignment points.
  * "Run Siril script": shows only the folders the chosen script needs.
* **Extended windows:**
  * Light curve: observer code (before, every AAVSO file said "UNKNOWN") and comparison-star
    magnitude.
  * Blink: frame duration. Larson-Sekanina: comet nucleus.
  * PixelMath: recipe choice and custom image names (the recipes call their images Ha, OIII …).
* **Capture → ForgePix at the telescope:** "Make this computer a capture server".
  * Starts the server as its own process, which outlives the window.
  * The token goes through the environment, not the command line.
* **New test `test_gui_abdeckung`:** Every switch is in the interface or listed as an exception
  with the place that calls the same function directly (13 of them). Counter-check: removing a
  control makes the test fail.
* **`test_gui_verbindung`:** checks on the real main window.
  * Changed controls arrive in the arguments.
  * The server button yields a server the client talks to.

### Run Siril's bundled scripts from ForgePix

* **New: `--siril-skript NAME`** (e.g. OSC_Preprocessing) and `--siril-skripte-liste`.
  * ForgePix reads from the script which folders it needs.
  * It creates the folders, copies lights, darks, flats and biases into them and runs Siril.
  * If a folder is missing, it refuses before starting and names the folder.
* **Measured:** OSC_Preprocessing with 5 real M27 lights (ASI294MC Pro) ran in 12–14 s.
  * Noise relative to signal range 0.0142 → 0.0063, factor 2.25 (expected √5 = 2.24).
  * Biases, darks and flats were synthetic: there are no real flats for this series.
* **Fixed:** FITS files with `ROWORDER=BOTTOM-UP` were shown upside down.
  * Siril writes its results that way. Similarity to a single frame was −0.01 before, 0.76 now.
  * For Bayer raw data the pattern moves along.
  * Camera lights (ASI294, Seestar) carry no ROWORDER and are unaffected.
* **Fixed:** The command line exited with code 0 even after refusing.
  * `main()` ran without `sys.exit`, and the interface reported "Done ✓".
  * This affected every `return 1`, such as "capture server does not start".

### Capture: ForgePix as server and client, robust PHD2, camera and automation

* **New: ForgePix controls ForgePix.**
  * `--aufnahme-server [HOST:]PORT` turns ForgePix into a capture station at the telescope. A
    second ForgePix connects as a client: tab "ForgePix at the telescope (server)".
  * The client connects devices, starts and stops the plan, and fetches new frames.
  * Without a token the server only listens on this computer. On the network a token of at least
    12 characters is required. A UDP broadcast on port 32228 finds the server on the network.
* **New: camera and automation in the sequence.**
  * Cooling to a target temperature, gain, offset and binning.
  * Autofocus at the start, after N lights, after minutes, on temperature change and on filter
    change.
  * Minimum target altitude, twilight (civil, nautical, astronomical) and an end time, using an
    own offline sky calculation. Against astropy: sun 0.01°, M27 0.24°.
  * If the safety monitor reports unsafe: stop PHD2, park and wait. Then unpark and slew to the
    target again.
  * Flat assistant: finds the exposure for half level and always switches the flat panel off
    afterwards.
* **New: more Alpaca devices.** Rotator, safety monitor, cover with flat panel and dome; mount
  park, unpark and tracking rate.
* **PHD2, measured against the real PHD2 2.6.14 with its simulator profile.** Four bugs found that
  the own fake did not show:
  * Calibration time counted into the settle timeout (still "Calibrating" after 270 s). There
    are now two timeouts.
  * PHD2 refused to dither while still settling. ForgePix now waits for that.
  * The state stayed at its value at connect time. It now follows the events.
  * A settle timeout or a lost guide star ("LostLock") at dither time ended the whole plan.
    ForgePix now waits for guiding or restarts it. If neither works, it skips the dither, reports
    and counts that, and capture continues.
  * Result: 3 of 3 lights with a dither after every frame, LostLock included. GUIDRMS in the
    FITS header 0.151 / 0.109 / 0.325 px. 4 frames were repeated after star loss.
  * New: pause and resume around autofocus, and starting PHD2 from ForgePix. A frame that loses
    the guide star is repeated or kept (selectable).
* **Checked against the official ASCOM Alpaca simulators:** 42 of 42 checks
  (`docs/vergleich/omnisim_pruefung.py`, report `docs/vergleich/GERAETE_SIMULATOR.md`).
  * Gain without driver support passed raw error 1024 through. There is now a clear message, and
    list-mode gain works too.
* **GraXpert:** object and star sharpening selectable. If the installed version lacks it (3.0.2
  does), ForgePix says so clearly.

### Siril Python scripts: the bridge never returned a processed image

Measured with Siril 1.4.2 and AutoBGE on an image with a gradient of 0.0901. Three bugs of the
same shape: it ran through, and the result was the input image.

* **Hang:** AutoBGE only switches to command-line mode when it gets at least one argument.
  Without one it opened its Qt window under siril-cli and waited 30 minutes.
* **Nothing changed:** With an argument it failed in `undo_save_state`, because undo is not
  supported without a window. Siril still reported "script execution successful".
  * The gradient stayed at 0.0900.
  * All 12 scripts with a command-line mode use undo or an image lock.
  * On top of that, `pyscript` does not wait for the script: the following `save` ran first.
* **Upside down:** A loaded TIFF came back as FITS flipped, despite `ROWORDER=TOP-DOWN`. Measured
  difference 0.498, flipped 0.00002.
* **Now:**
  * Window-only scripts and missing arguments are refused before starting.
  * An unchanged image is an error, and Siril's reason is included.
  * Output is TIFF and the right way up.
  * `skripte()` lists all scripts with their licence per file: 91 installed, 18 can start
    without a window. Count: 69 GPL-3.0-or-later, 9 MIT, 10 unstated.
  * The photometry bridge (FITS in, FITS out) is not affected; measured.

### Registration: two hidden bugs fixed, sharper debayer selectable

* **Fixed:** the shift-only search accepted false matches instead of refusing.
  * A 180°-rotated field (meridian flip) gave −23 / −38 px; an 8° rotation gave 3.8 / 6.3 px.
  * Every offset must now be confirmed on at least 30 % of the stars, and both cases are refused.
  * Real series stay complete: IC 5146 28/28, NGC 6888 40/40, with rotation and with shift only.
* **Fixed:** the feature-based registration did not see faint stars.
  * The linear image went straight to 8 bit, so the star fell below one step.
  * Its solution was confirmed with a 3 px tolerance (measured 1.2 px off).
  * It is now stretched, refined on star centroids and confirmed at 1.5 px.
  * Both bugs were hidden in the tests by the sensor defects built into them.
* **New: `--astro-debayer mhc`** (GUI: Astro → Advanced → “Colour from raw data”).
  * Malvar-He-Cutler with a star-safe hot-pixel correction in front of it. On test images it
    finds 99–100 % of hot pixels and changes 0 star-core pixels.
  * ASI294 series: noise like Siril, 0 black artefact dots (bilinear 171).
  * At equal sharpness it has less noise than bilinear and Siril.
  * Bilinear stays the default: very small, faint stars (σ 0.8 px) are detected less often
    after it.
* The licence notes in the “Add-on programs” window were checked first-hand:
  * Cosmic Clarity is no longer free; its models are only allowed inside SASpro.
  * GraXpert models are CC BY-NC-SA 4.0.
* The exact capture gap against N.I.N.A. is documented (`docs/plan/01_AUFNAHME.md`): server mode,
  PHD2 pause and star loss, camera cooling, autofocus and conditions in the sequence.
  There are no redistributable free AI models for astro (`docs/plan/06_KI.md`).

### Colour accuracy measured, colour profile from a colour chart

* **Measured:** ΔE 2000 on a Fuji X-T4 shot with a ColorChecker Classic
  (`docs/vergleich/FARBKARTE.md`), each after white balance on the grey patches: camera JPEG
  7.9, ForgePix “Like the camera” 8.0, ForgePix neutral **3.5**. The neutral development is
  therefore more colour-accurate than the camera itself.
* **New: colour profile from a colour chart** (`core/farbkarte.py`), like “Calibration” in
  Camera Raw.
  * The chart is found automatically, in any orientation, at most 6.8 px from hand-placed marks.
  * The result is a 3×3 matrix. With it, the neutral development reaches ΔE **2.4**, or 2.7
    when checked honestly (leave one out).
  * GUI: RAW → Colour profile → “From colour chart …”. Command line: `--farbprofil-erstellen`
    and `--raw-farbprofil`.
  * ΔE 2000 is computed in-house and checked against the test pairs of Sharma et al. 2005.

### HDR as bright as the camera, brackets detected correctly

* **Measured** on 8 Sony brackets (−1/0/+1 EV) against the camera's normal exposure
  (`docs/vergleich/HDR.md`).
  * The old HDR was **worse than the single frame**: half as bright (0.44), 14 % near-black area
    and less shadow detail (0.43 vs 0.53).
  * New default look **“Like the camera”**: develop at 16 bit, fuse, then match to the camera
    picture of the normal exposure. Result: brightness 1.00, clipped 0.10 % (camera 0.51 %),
    detail in highlights 0.71 and shadows 1.14 (camera 0.33 / 0.53).
  * The old looks remain selectable. Adding “natural” on top makes it measurably worse.
* **Fixed: bracket detection.** 462 frames became **one** bracket.
  * PIL reads no exposure time from ARW, and the code then silently treated everything as one
    bracket.
  * The jump rule failed on Sony's 0/−1/+1 order.
  * exifread now reads the times, and ForgePix looks for the repeating exposure pattern: 154
    brackets of 3. Without a pattern there is a clear message.
* **Fixed: reference frame.** The “normal” exposure was the middle frame by file name, which on
  Sony is the −1 EV frame. It also supplied the file name and EXIF. Frames are now sorted by
  exposure time, or by brightness without EXIF. Unreadable frames in a bracket are named.

### Long exposure measured, new handheld alignment

* **Measured** on a handheld waterfall video (90 frames, `docs/vergleich/LANGZEIT.md`): mean and
  median are exact. Sharpness of fixed rocks relative to a single frame was 0.77 / **0.22** with
  the suggested star alignment “shift”, and 0.67 / 0.34 with “feature” (143 s).
* **New alignment “perspective”** (handheld with water/clouds; ECC homography, coarse to fine):
  0.61 / 0.60 in 36 s. Auto mode picks it when it detects shake; via the command line 0.62 / 0.63.
  Also selectable in the GUI.
* **Fixed:**
  * An unknown long-exposure mode silently became “smooth”.
  * The strength was silently clipped.
  * Unreadable frames were dropped without a word.
  * “shift” ended on daytime scenes with “no frames to stack”; it now says that stars are
    missing and points to “perspective”.

### Focus stacking measured, “average” repaired

* **Focus stacking measured for the first time** (`docs/vergleich/FOKUS.md`, repeatable with
  `docs/vergleich/fokus_vergleich.py`): sharpness per tile against the sharpest single frame at
  the same spot, on focus-stack's PCB series with its result as the reference. pyramid,
  pyramid-consistent, halofix, depthmap and wavelet hit focus everywhere (0 % missed; focus-stack
  2.6 %) and overshoot less (11–22 % of spots against 47 %).
* **Fixed: `--focus-method average` was a blur.** Weights rose linearly with sharpness, so the
  sharp frame barely outweighed the blurred ones: yield 0.33, focus missed at 100 % of spots.
  Now weight ∝ sharpness⁵ (chosen from 1–16 on two series): yield 1.07, missed 0.7 %. Test with
  counter-check: `tests/test_fokus_average.py`.

### Sigma stacking three times faster

* Sigma and winsor stacking now work in row bands: each frame is read once instead of four
  times, and the bands run in parallel. On 28 Seestar frames (IC 5146): stacking 30 s → 10 s,
  the full run against Siril 51 s → 21 s (Siril 5 s). The result is bit-identical;
  `tests/test_stapeln_streifen.py` sends the same frames through both paths, with a satellite
  trail, a cosmic-ray hit, uneven edges and mixed exposures. Files that cannot be read row by
  row (FITS, compressed TIFFs) and local normalisation still take the old path.

### Camera Raw editor completed, stacking measured against Siril

* **Checked what the editor can really adjust.** New in Edit → Camera Raw: noise reduction
  (luminance, colour), colour grading (shadows/midtones/highlights with hue and amount, balance),
  effect vignette, grain with grain size, vertical/horizontal perspective. Measured: luminance 50
  lowers brightness noise 0.030 → 0.014 with the edge kept; colour grading shifts colour without
  brightness (deviation < 0.01); grain is tied to the image width, so the preview shows the same
  grain as the saved full image (0.0109 vs 0.0114). On a 61 MP photo: everything together takes
  0.3 s in the preview and 9 s when saving.
* **Fixed:** dehaze and capture sharpening swallowed errors (`except: pass`) — the slider then did
  nothing without a word. The error is now shown in red in the window.
* The Camera Raw gap list was wrong in one place: the HSL colour mixer already existed.
* **Astro stacking against Siril on the same 28 Seestar frames** (IC 5146, sigma 3/3, no
  post-processing, one measurement for both; `docs/vergleich/SIRIL.md`, repeatable with
  `docs/vergleich/siril_vergleich.py`): ForgePix has 29 % less noise (4.3e-5 vs 6.0e-5), Siril has
  2 % sharper stars (HFR 2.011 vs 2.056 px) and is 10× faster (5 s vs 51 s). The lead comes from
  colour reconstruction, not softer interpolation — that guess was wrong, Siril smooths more when
  registering (16 % vs 3 %).

### RAW like the camera

* **New look “Like the camera”** (`core/kameralook.py`, default; `--raw-look kamera|neutral`, in
  the GUI under RAW → Look): the development is matched to the picture the camera itself stores in
  the RAW file — exposure, tone curve and saturation, the same way for every manufacturer, without
  third-party camera profiles. Where the camera JPEG burns out but the RAW still has detail, a soft
  shoulder runs instead. Without a preview (Sigma fp): a reported filmic curve with median 0.40.
  HDR brackets are still developed neutral.
* Measured on 19 RAWs from 18 manufacturers: brightness relative to the camera, median
  **0.58 → 0.989** (0.81 … 1.28), true white clipping as with neutral (one overexposed landscape
  14.3 → 15.7 %), colour within ±5 % on average.
* Found and fixed along the way: the first version copied the camera JPEG's burn-out (Phase One
  26 %, Samsung 25 % white pixels instead of 6 % and 0 %), drove one channel into the limit on dark,
  colourful pictures (Sigma fp 52 % of pixels), squeezed the top 10 % of the RAW into 0.0003 of
  brightness, and the fallback landed at median 0.45 instead of 0.40 while the report said 0.40.
  Now: curve per channel, shoulder with limited slope (0.0072), median searched and measured on
  the result.
* What a complete Camera Raw still needs: `docs/plan/08_QUALITAET.md`.

### Test data from all manufacturers, RAW formats

* `testdaten_holen.py` fetches freely usable test data into `testdata/` (not in the repository): RAW
  from 18 manufacturers (raw.pixls.us, CC0), two focus series (focus-stack, MIT; one with a reference
  result), a waterfall video for long exposure (Wikimedia, CC0), the own sample data. Described in
  `docs/TESTDATEN.md`.
* Measured: 19 of 20 real RAWs developed (18 manufacturers plus Sony A7 V and A7 III), orientation
  19/19 like the camera, colour on average like the camera (B/G 1.00, R/G 0.99), brightness only
  0.58 of the camera preview in the median (decision pending).
* **Bug fixed:** Hasselblad (.fff/.3fr), Phase One (.iiq), Leica (.rwl), Nikon compacts (.nrw) and
  older formats were missing from the extension list — such files were not even recognised as
  images in a folder, although they develop fine.
* Unreadable RAWs now name the file and the reason instead of "Out of order call of libraw
  function"; GoPro .gpr points to GoPro's free converter gpr_tools (MIT/Apache), also in Add-on
  programs.

### ASTAP blind, add-on programs with download links

* **Blind solving with ASTAP** (`core/astap.py`): without a hint `-fov 0 -r 180`, with a hint fast.
  Colour calibration no longer needs RA/Dec when ASTAP is present; centering uses ASTAP when the own
  solver fails. Recommends the matching ASTAP star database per field (Seestar → D80/D50). Checked
  against a stand-in that records the command line — **not** against real ASTAP (not installed here).
* **Bug fixed (found in the code):** the previous ASTAP fallback read the solution from
  `<image>.fit`, but with `-wcs` ASTAP writes `<image>.wcs` — so it never found a solution.
* **New "Add-on programs" menu**: ASTAP, GraXpert, Siril, StarNet2, Cosmic Clarity, PHD2, N.I.N.A.,
  ASCOM, INDI, astrometry.net — found or not, what for, which systems, and a button to the official
  download page (all eleven pages answered HTTP 200 on 23.11.2026). On the test machine detected
  correctly: GraXpert, Siril, PHD2, N.I.N.A., ASCOM present; ASTAP, StarNet2, Cosmic Clarity, INDI not.
  When a program is missing the workbench shows the link clickable and `einrichten.py` prints it.
  None is bundled — their licences do not allow it.
* StarNet2 (file name `starnet2…`) is called with `-i/-o` instead of positional files (per
  research, unverified).

### Meridian flip, plate solve with centering, framing, sky mosaic, colour calibration without Siril

* **Centering** (like N.I.N.A. "Slew and Center"): expose, solve with the own solver, sync the
  mount, slew again until the centre is within 1′. On a synthetic sky with a mount pointing
  0.12°/−0.08° off: within 1′. Without stars: an error, no guessing.
* **Meridian flip** in the sequence: before an exposure that would cross the limit, wait, slew to
  the same target, check the pier side changed (warning otherwise), re-center, restart guiding;
  exactly once per target. If the mount reports no sidereal time it is off — with a message.
* **Framing and mosaic planner** in the capture window: field of view from focal length/pixel/sensor
  (Seestar S30 = 3.99 ″/px), panel grid with overlap and rotation, preview with stars from the local
  catalogue, online name lookup; the panels are visited one after another in the sequence.
* **Sky mosaic** from solved images (Astro tools): common TAN grid, reprojection via WCS,
  backgrounds matched by least squares, feathered edges; no WCS or no overlap is an error. On a
  synthetic sky the 0.03 offset was found and a rotated panel lands in place.
* **Colour calibration against Gaia colours** in the workbench, without Siril (own plate solve +
  `pcc_echt`, G2V white point like PixInsight's PCC): a built-in channel error B×0.7/R×1.4 is
  recovered within 0.2 %. Not SPCC (no sensor/filter curves).
* Gaia archive maintenance now reports as such (previously "no valid job address"); ASTAP is also
  searched in the Windows program folder (unverified, not installed here).

All checked against synthetic data or simulated devices — a real run against Gaia was not possible
on 23.11.2026 (ESA archive in maintenance, VizieR unreachable).

### Capture: autofocus, mount in the window, PHD2 with dithering

Autofocus like N.I.N.A.: step the focuser (always from the same direction), measure HFR at each
position, fit a hyperbola, move to the minimum; minimum outside the range or too few stars → back
to the start instead of a wrong position. Against simulated optics with a known focus: within 30
steps; HFR on real Seestar frames 1.9 px, after blurring 4.5 px. Mount in the capture window: slew,
tracking, park, stop (Alpaca and INDI). PHD2 via its event server: state, start guiding, dither
every N lights in the sequence, waiting for "SettleDone" (not after the last frame). All checked
against simulated devices — **not** on a real focuser, mount or PHD2. Found while building: the
first HFR measurement reached into neighbouring stars (focus 99 steps off), and a device without a
name crashed the status line inside a Qt slot without any test failing — the GUI tests now collect
such exceptions.

### Workbench: ACDNR, HDR, StarNet, alignment

Four new tools (now 49): denoise brightness and colour separately (like ACDNR; −33 % colour noise
in the background of a real stack), compress dynamic range via wavelets (like
HDRMultiscaleTransform) and via gradients (like GradientsHDRCompression, method after Fattal 2002)
— both exactly unchanged at strength "off" —, StarNet++ as an external program. Second images are
now aligned via the stars (like StarAlignment): a real Seestar frame laid onto the stack,
correlation 0.07 → 0.955; a scale 8 % off is rejected instead of being distorted (counter-check
without the guard: silently accepted).

### Workbench: several images, curves, MaskedStretch, GraXpert, trial on a crop

Eight new tools (now 45): PixelMath over the open image and up to two more, insert luminance
(LRGB), subtract continuum with k estimated from the stars, replace channel (RGB/HOO/SHO from mono
frames), curves with a draggable editor, MaskedStretch, GraXpert and Cosmic Clarity as external
programs. Second images of another size are an error instead of being silently scaled. Tested
against known truths: continuum hits a built-in k = 0.37 within ±0.02 and removes the stars;
MaskedStretch reaches the target background within ±0.01 and keeps stars smaller than an equally
bright MTF stretch; the curve y = x changes nothing, values outside 0…1 stay untouched. GraXpert ran
for real (test gradient more than halved; full stack 6 s). Overview: nine numbered groups in the
order of a usual workflow, each tool says whether it belongs before or after stretching, programs
that are not installed are shown grey. New: "Try on a crop" shows before | after without applying
anything. Research on free AI models in `docs/plan/06_KI.md`: no freely licensed astro model found;
GraXpert's models are CC BY-NC-SA 4.0 (read from the license files on the test machine).

### PixInsight-style workbench

New window "Processing → Workbench …" (Ctrl+Shift+W): one image open, 37 tools on it — ForgePix's
Siril-, PixInsight- and RC-Astro-like operations in one place, searchable by their names too, each
naming its model. Any mask (stars, background, nebula, brightness range) on any tool, undo/redo,
history as a recipe for other images, history as HISTORY in the FITS, screen stretch for display
only, pixel values and statistics. New small PixInsight processes: Invert, Rescale, exponent,
saturation, unsharp mask, convolution, morphology, crop, rotate, mirror, resize. The own AI models
are included, only after explicit confirmation. Measured on a real stack (8 Seestar frames IC 5146,
1884×1047): all 37 tools ran (first written here as 39 by mistake), undo/redo and replaying a recipe are bit-identical. Equivalence with
the models is **not** established.

### Masks changed the image outside the mask

`masken.anwenden` silently clipped the result to 0..1. On a real linear stack with negative
background, denoising through a star mask therefore changed **100 %** of the pixels outside the
mask (up to 0.019); now 0 %. In the existing pipeline this had no effect — it only blends the
already stretched image (0..1); it would have hit the workbench on linear data. Test in
`test_prozesse` (fails with the old code).

### INDI: devices on Linux and macOS

The capture window now offers INDI next to ASCOM Alpaca — the driver world on Linux and macOS
(indiserver, e.g. on a Raspberry Pi at the telescope; ZWO via `indi_asi_ccd`). ForgePix is an INDI
client per the protocol description 1.7: device list with type, camera with frame type
(Light/Dark/Bias/Flat; Alpaca only knows light/dark) and FITS image, filter wheel (slots from 1
converted to ForgePix's count from 0), focuser, mount. Checked against a simulated indiserver that
sends the image in 97-byte pieces, also through the buttons — **not** against a real indiserver.
Found and fixed while building: filter names were read before the server had sent them (empty),
and a device answering faster than the client sets "Busy" would have hung until timeout (test fails
with the old order). When connecting, one failing device no longer takes the others down: it is
named and the rest connect.

### `--superbias` now has an effect

The superbias model was built only after calibration and stored in a variable nobody read
afterwards; the bias frames were also read debayered (H×W×3) while every other master is read
raw (H×W). The log still said "Superbias: model from 3 frames". Measured on 8 real Seestar frames
(IC 5146) with 3 bias frames: old code with vs. without superbias — largest difference **0.0**.
The model is now read raw and applied before flat and dark: difference up to 0.006, mean
4.6·10⁻⁵. Fewer than 3 readable bias frames is now an error instead of being skipped silently.
Test `test_superbias_wirkung` (fails with the old code).

### Setup and launch on Windows, macOS and Linux

`run.sh` hard-coded `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`, so ForgePix
did not start on Linux or on any other Mac; `run.bat` never installed a package. New:
`einrichten.py` (standard library only) creates `.venv`, installs the packages (one by one on
failure, naming the missing one), checks that the GUI really starts (Linux: prints the command
for the Qt system libraries) and reports Siril/GraXpert/StarNet/ASTAP without installing them.
`run.sh`, `run.bat` and `ForgePix.app` run it on first launch and whenever requirements.txt
changes. Starting without PySide6/OpenCV/numpy now says what to do instead of ending in an
ImportError. Checked on Windows; macOS and Linux only through the CI tests, not on a real machine.

### Capture control: own devices (ASCOM Alpaca) and N.I.N.A.

New "Capture" menu. Own devices via ASCOM Alpaca (network, all operating systems): network
discovery, camera, filter wheel, focuser, mount, test exposure and a sequence (N × exposure ×
type × filter) writing FITS with full headers into a folder ForgePix can live-stack. Checked
against a simulated device built from the Alpaca description — **not** on real hardware. Plus a
bridge to an existing N.I.N.A. via the "Advanced API" plugin: checked live against N.I.N.A.
3.2.0.9001 / Advanced API 2.2.15.2 (version, devices, connect simulator camera, 1 s test exposure
as 640×480 preview, disconnect). Measured: single exposures come back only as a stretched PNG,
even with `raw_fits=true`; raw data only for images from a N.I.N.A. sequence.

### Hidden tools in the new "Astro tools" menu

Blink, superbias, Larson-Sekanina, Fourier stripe filter, light curve (photometry/AAVSO) and lucky
imaging were command-line only; annotating a solved image (coordinate grid, Gaia stars, objects
from CSV) was not reachable at all. Annotation now converts ForgePix's WCS (PC + CDELT) to CD form
via astropy and makes CRPIX zero-based — checked against astropy to under 0.01 px. Blink ran on 12
real Seestar frames, Larson and the stripe filter on a real frame of C/2024 E1. Values outside
0..1 are reported before clipping.

### Star-less image: no more star-shape advice from placeholders

`astro_quality.analyze_frame` reports FWHM 99.0 and eccentricity 9.0 when it finds no stars —
placeholders for "not measured". The measurement report passed them on to the rule engine as
measurements. Reproduced on a star-less noise image: report "FWHM 99.0, roundness 9.0", rule
engine "stars clearly elongated, axis ratio 9.00" and the recommendation `--astro-synthstar` —
re-drawing star shapes where there are no stars. With header data for the image scale the same
FWHM 99 would also have entered the sampling verdict as "oversampled". Spotted on the
single-frame drizzle result from the entry below.

The report now sets shape and FWHM to `None` when the shape measurement finds no stars, and says
so in `quelle`. The placeholders stay at the source: sub grading deliberately reads them as "no
stars". Counter-check: without the change the new test fails with `99.0 is not None`.

### Nothing alignable: a clear message instead of a crash — and instead of "Done" with a single frame

Four star-less FITS lights with `--astro`: the log said "registriert 0/4 (Pass 1)", entered
PHASE:stack and then died with `ValueError: max() iterable argument is empty` — the list of
exposure times was empty, and `all([])` is True. On real data this happens with clouds or the
wrong folder.

Re-measured on the same four frames, two siblings turned up:

* **True drizzle** (`--astro-drizzle-true`) did not crash but reported **"Done"** — with a
  "stack" of 1 out of 4 frames. The reference always aligns to itself, so a single used frame
  means nothing matched. The rule engine even gave advice on that single frame.
* **Hybrid focus+astro** (`--hybrid-fa`) died with `RuntimeError: keine Frames zum Stacken`.

All three paths now abort as soon as fewer than two frames remain after registration — before
PHASE:stack, with exit code 1 and a message saying how many of how many were aligned and what
the likely cause is. The reference's stars are counted with the registration's own star finder
(it gives up below 8); depending on the result the message says "too few stars" (clouds, focus,
wrong folder), "alignment is set to shift" or "the frames do not match the reference"
(different target, camera, binning). In the hybrid path the message names the position and
suggests `--no-register` for shots that are already registered — with it, the same series was
measured to run through.

Counter-check: with the old `focus_cull_stack.py` all four new tests
(`test_zu_wenig_ausgerichtet`) fail, each with the original error.

## [1.28.0] – 2026-09-13

### `--blink` crashed in every core install — and CI had been red for days

The GitHub tests had been red on all three systems since 6 September while they were green
locally. Two causes, both visible only away from the development machine:

* **Pillow was missing from `requirements-core.txt`.** `klassiker.blink` writes the flip-book as
  an animated GIF with Pillow. Pillow happened to be installed on the development machine but not
  in CI — and the release build installs exactly those core dependencies. The shipped program
  would have crashed on `--blink` with `ModuleNotFoundError: No module named 'PIL'`. Reproduced
  locally by blocking the import: the same two errors as in CI. Pillow is now a core dependency.
* **A path comparison in the test, not in the program.** The observation report writes the
  resolved path of the reference frame, which is correct. The test compared it with the
  unresolved one. On macOS the temp directory is an alias (`/var` → `/private/var`), on Windows
  a short name (`RUNNER~1` → `runneradmin`), on Ubuntu neither — hence red on two systems and
  green on the third. Reproduced locally with the temp directory as a directory junction: exactly
  the same mismatch. The test now canonicalises its root path, as `test_project_store` has done
  since `5677d8b`.

### Drizzle cropped away two thirds of the field — and M51 with it

After true drizzle 2x the crop kept **30.4 % of the field** on M51, and the galaxy lay outside.
The geometry of the 203 registrations, recomputed from drizzle's own log, allowed **93.3 %**;
the meridian flip (35 of 203 frames rotated by 180 degrees) made no difference.

The cause is the **reference value** of the crop rule: the threshold was 80 % of the
99th percentile. For the smooth contribution count of the normal stack, that is the true
maximum. For drizzle weights it is not — on M51 their 99th percentile was 12.82 and the median
11.63, 10 % above. 80 % of that is 88 % of the typical value, and whole regions with slightly
less weight fell below it.

Proven on the **uncropped** weight map (a dedicated run without cropping), with the crop
procedure step by step — it reproduced the delivered crop exactly (top 36, left 90,
6480x2196). Then one knob at a time:

| changed | kept |
|---|---|
| nothing | 30.4 % |
| **median instead of 99th percentile as reference** | **91.6 %** |
| median filter 5 instead of 3 | 38.8 % |
| cell fraction instead of hard erosion (99 / 95 / 90 %) | 30.4 / 37.2 / 37.4 % |

Two guesses along the way were wrong and are listed because they are tempting: the weights did
not vary "by a factor of 2" (uncropped: 0.92 / 1.00 / 1.07 of the median at the 5th / 50th /
95th percentile), and scattered outliers inflated into holes by the erosion were not it either
(only 2.9 % of inner cells contain one; no filter variant recovers more than 39 %).

Now drizzle weights use the **median** as reference; the normal stack keeps the 99th percentile
(verified there: 92 % on v20). With the changed function on the uncropped map: **7938x5400 =
91.6 %**, thinnest point 80 % of the centre, 1.12x noise — the same quality criterion as the
normal stack.

Also: the line *"thinnest point now X % of the centre"* was measured on the 3x3 median right up
to the edge of the rectangle. At a corner where two border strips meet, the outside pixels form
the majority — a test map reported "20 %" although nothing inside the rectangle was below 85 %.
It is now measured without the 1-pixel rim.

### Drizzle: a message that contradicted itself, and two hours for an abort

**"Only 100.00 % fully colour-covered."** That is what the M51 log said. 0.9999998 of the
pixels were covered; the warning fires on ANY gap but rounds to two decimals. It now states
the number: *"N of M pixels without full colour coverage"*.

**Drizzle without cropping, plus post-processing.** `--no-autocrop` leaves the coverage gaps in
place, and `_astro_write` then refuses background correction, deconvolution, star correction
and denoising — by design, since those steps are not defined on gaps. But the refusal only came
**after** the drizzle: on M51 after 203 of 203 steps, about two hours, with not a single file
written. There is now a warning **beforehand**. Deliberately not an abort: a gap-free series
would tolerate the combination. The warning does say that both measured runs had gaps.

### The grid pattern in the drizzle result: two causes ruled out

True drizzle on M51 shows a column pattern with a 2-pixel period (Fourier power 38x above the
median; the normal stack from the same data: 0.8x). On 34 quiet sky tiles, per colour channel:

| channel | even minus odd columns | rows | weights, columns |
|---|---|---|---|
| B | +0.62 % | +0.06 % | +0.01 % |
| G | +0.80 % | +0.10 % | +0.01 % |
| R | +0.56 % | +0.05 % | +0.01 % |

* **Not the normalisation:** the weights are practically flat per channel, while the pattern in
  the image is stable and just as strong where the weights are flat.
* **Not the Bayer phase:** all three channels show it at similar strength.
* **Probably not a sensor fixed pattern either:** the normal stack from the same raw data, also
  without dark and flat, does not show it.

What remains is that it arises inside the drizzle path itself without appearing in the weight
map.

**The lever is the drop size.** The same 12 frames, directly through `astro.drizzle_stack`, only
`pixfrac` changed:

| even minus odd columns | pixfrac 0.7 | pixfrac 1.0 |
|---|---|---|
| image B / G / R | +0.35 / +0.44 / +0.29 % | **+0.15 / +0.05 / +0.15 %** |
| weights | +7.1 % | **0.00 %** |
| runtime | 503 s | 750 s |

At pixfrac 1.0 the drops tile the grid without gaps, the weights become exactly flat, and the
pattern shrinks to about a third. **It does not vanish entirely** (0.05 to 0.15 %), and how the
geometry gets through despite a clean division is not explained yet. **No new default derived
from it:** one experiment on 12 frames of one object, and pixfrac 1.0 costs exactly the
sharpness drizzle is used for.

### Four to seven tests failed at random — and the "load" explanation was a guess

Every full run of the test suite had four to seven red tests, different ones each time, all
green when re-run individually. The error:

    OSError: [WinError 6] The handle is invalid
    subprocess.py:1430, while CREATING the process

The obvious and wrong explanation was "under load the machine runs out of process handles". It
even made it into a commit message. The counter-test refuted it: the same call runs any number
of times outside pytest, under full load too.

The cause is `capture_output=True` **without** `stdin=`:

* `capture_output=True` redirects stdout and stderr into pipes, **but not stdin** — the child
  inherits that from the parent.
* pytest replaces `sys.stdin` with an object that has no real handle. If capturing switches to
  that mode during a run, the parent has no handle left to pass on, and Windows refuses to
  duplicate it.

That also explains the apparent randomness: **it depends on what ran before.** Two tests in one
file, one with and one without `stdin=`, show it immediately — the one without fails reliably
under pytest, the one with runs.

17 call sites across five test files now go through `tests/prozesshilfe.py`, which sets
`stdin=subprocess.DEVNULL` unless the caller says otherwise (`input=` is left alone —
`subprocess.run` rejects both together). **No retrying:** a process that runs and comes back
with an error code is a finding about the program and must get through. The first draft had a
retry — nothing supported it, and it is gone again.

Afterwards: **1117 tests green, two full runs in a row, with a stacking job running.**

One test pins the cause down and skips itself once the naked call goes through again — at that
point the file may be removed.

### Drizzle 2x measured on real data — and it costs more than it gives

For undersampled material the rule engine has been recommending
`--astro-drizzle 2 --astro-drizzle-true` for twenty runs. It had never been executed. Now it
has: the same M51 stack (203 frames) once normally, once with true CFA drizzle, all other
switches identical.

The comparison is **scale-corrected**: the drizzle result has twice as many pixels, so every
size in pixels would be twice as large without anything having improved. So it was binned 2x2
back, both images aligned by cross-correlation (offset 45/18 px, match 0.83), measured in the
**common** region and with **one** mask taken from the reference — otherwise you measure
different pixel populations and call the result a difference.

| | normal | drizzle 2x |
|---|---|---|
| star width on 194 COMMON stars | 4.65 px | **4.65 px** (factor 1.00) |
| background noise | 0.000024 | **0.000057** (2.42x) |
| fine structure | 0.014508 | 0.016821 (1.16x) |
| detail per noise | **614** | 294 |
| usable field after cropping | 3978x2709 (92 %) | **3240x1098 (33 %)** |
| runtime | about 1.5 h | about 2.5 h |

**No sharpening, 2.4x the noise, two thirds of the field gone.**

Why: the sampling rule switches to "undersampled" below a star half-width of **2.0 px**
(Nyquist). M51 measures **1.99 px** — the threshold tipped by 0.01 px. That close below it,
there is nothing to recover that is not already there. The crop was brutal on top of that
because the series drifts 218 px across several nights: 8288x5644 became 6480x2196.

The advice stays — drizzle is the right tool for clearly undersampled material — but it now
**carries this measurement** and says: the closer to 2 px, the less it pays; just below, compare
the result rather than switching it on blindly. No second threshold is invented in the process:
there is ONE measured point, and a boundary is not derived from one point.

### `--dark-skalieren` could never convert the temperature

A dark test on NGC 7023 was meant to compare three runs. Two of them aborted — including the
one with `--dark-skalieren`:

    Calibration/series mismatch: sensor temperature -15.0 instead of -20.2

The data matched in everything else: ASI533MC Pro, 60 s, gain 95, offset 30, RGGB, 3008x3008.
Only the temperature differed by 5.2 degrees — **exactly the case the switch exists for**. Two
independent barriers stood in front of it:

1. `validate()` exempted `scale_dark` only for the **exposure time**. The temperature was
   always checked against 2 K, so the abort came before anything could be scaled at all.
2. And even without that barrier it would not have helped: `dark_skalieren()` was only called
   when the **exposure times** differed. With equal times and a differing temperature — the
   normal case for a dark library — the conversion never ran, even though the function handles
   the temperature term (`2^((T_target-T_dark)/6)`) and its own docstring says so.

Now the temperature tolerance follows the switch (2 K without, 10 K with), and exposure time
**or** temperature (from 0.5 K) triggers the conversion. A real run now prints

    Dark scaling: factor 0.548 (60 s -> 60 s, -15.0 -> -20.2 °C)

The **10 K is a model limit, not a measurement**, and the code says so: `2^(dT/6)` describes
the mean dark current, not the behaviour of individual hot pixels, and those stop following the
same factor across larger jumps. The darks **among themselves** stay at 2 K — a master built
from frames at different temperatures is wrong before any scaling.

What was **not** changed: without `--dark-skalieren` the abort stands. 5.2 K is roughly 80 %
more dark current; subtracting it uncorrected would be wrong, and doing so silently would be
worse than aborting.

### A single wrong header entry advised taking the folder apart

The pre-check reports when a folder holds several sky fields — sound advice, because when
stacking, the frames of the second target drop out as "not alignable" without anyone learning
they existed. But the span was computed as *distance to the mean x 2*, and a single outlier
both drags the mean and sets the maximum.

Measured on NGC 7023: **215 frames, exactly one with DEC +28.81 instead of +68.18** (a mount
misreport during the exposure). The pre-check then reported "orientations up to **78.4
degrees** apart" and advised CRITICALLY to split the folder by object. The other 214 frames lay
within 0.12 degrees. There was nothing to split.

The directions are now grouped into fields (the function for that already existed) and the span
is measured over the RETAINED frames: **0.43 degrees** instead of 78.4 — below the threshold,
no warning. The outlier does not disappear; it gets its own note, because a broken header is a
different message from a second target and needs different advice: nothing to do, alignment
works on the stars, not on the header entry.

The outlier rule requires **both**: fewer than three frames AND less than 5 % of the series. A
pure ratio threshold does not work — with 50 frames, 2 % is exactly one, and the broken header
would slip through. A pure count threshold does not work either — with three frames in total,
one of them is a third of the data. Both cases are covered by tests.

The counter-test that matters: on the `whirl` folder with genuinely five targets the span stays
at **24.3 degrees** and the critical warning still fires.

### Three-channel AI models — and the first one is trained

Our own models were single-channel so far: each colour channel separately through the same
network. That was a deliberate choice (a three-channel network can average the channels and
destroy colour), but it was no longer the only possible one. `core/ai_restore.py` now knows
both contracts: the manifest says `channels: 1` or `3`, and that decides whether it computes
per channel or once with all three. The strict shape check of the ONNX file stays — it simply
takes the expected channel count from that manifest instead of from the code.

The first colour model is trained: NAFNet width 128, three-channel, 4,000 steps on **24,000
tiles from our own nights** (Seestar S30, ASI294MC Pro, ASI533MC Pro).

And the number that counts is not the pretty one: on the synthetic test bench it reaches a
factor of **69**, on REAL leave-one-out pairs **2.32** (median 2.71; 7.3 % of tiles get worse).
That gap is known and expensive — an earlier model reported 73.4 synthetically and did nothing
on real frames (1.05). The model manifest therefore now carries the real-pair measurement
itself, under `echte_paare`.

On a real single frame (M51, ASI294MC Pro, 120 s): background noise **0.001003 to 0.000161**,
total flux 1.00036, star width unchanged (16 pixels above half maximum). On a FINISHED stack of
203 frames, by contrast: factor **1.02** — there is nothing left to do there, stacking has
already done the work. So the model belongs where few frames are available, not behind a deep
stack. It stays `experimental` and runs only with `--ki-experimentell`.

### 90 % of the "noise pairs" was not noise

The real training pairs are built leave-one-out: `rauschig` is ONE registered frame, `sauber`
the mean of the remaining frames of the same series. One step was missing, and it was the
important one — the **sky level**. It varies from frame to frame (altitude, moon, haze), and
the mean of the others averages across that variation. Measured over the whole bank of 5,760
pairs: **90.1 % of the difference between noisy and clean was pure brightness offset**, mean
squared error 5.84e-05 against 5.81e-06 after levelling. Per tile, 5 to 95 % of the offsets
lay between −0.40 and +0.33 of the tile scale.

That has two consequences, both expensive:

* **Training on it would have taught the model to guess the brightness.** The offset is not a
  property of the image but an accident of the night — it is not predictable, and a model that
  tries anyway becomes arbitrary.
* **Any measurement on such pairs measures the offset 90 % of the time.** The same colour model
  scored **1.03 with** and **1.35 without** the offset on identical pairs (median 1.90).

`pegel_angleichen()` sets the pedestal of the CLEAN tile to that of the noisy one, per tile and
per channel, using the median — stars pull the mean around and appear at different brightness
in the two images. It is the truth that gets adjusted, not the input: the input is the real
measurement and stays untouched. The known limit that remains: a transparency change (clouds)
would be multiplicative and cannot be estimated reliably from a single tile.

### Colour calibration instead of white balance — and `--astro-pcc auto` tried no catalogue at all

`--astro-pcc` was called "photometric colour calibration", but in its default `auto` it did
something else: it fell through to the native star white balance without a single catalogue
attempt. That balance neutralises the AVERAGE STAR of the image and therefore pulls every star
towards the middle. Measured on M51, the colour spread of the stars fell **from 27 to 5** (BGR
factors 1.67 / 1.00 / 1.18 from 286 reference stars). The switch did exactly what our own
advice warns against: guessing instead of measuring.

`auto` now takes the **local Gaia catalogue** first when one is present — no network, no
foreign solver. And the calibration is a real one: `core/pcc_echt.py` measures each star's flux
in B, G and R (aperture minus a local ring background), plots `log(B/G)` and `log(R/G)` against
the KNOWN catalogue colour Gaia BP-RP, fits a robust line (Theil-Sen) and sets the zero point
at **BP-RP = 0.82** — the colour of the Sun. A sun-like star comes out white, everything else
keeps its colour RELATIVE to that; which stars happen to be in the field hardly matters. On
M51: **216 usable stars**, colour range BP-RP −0.32 to 2.64, factors B = 1.603 and R = 1.225,
scatter about the line 0.022 / 0.009.

Honestly: without a stored camera sensitivity curve this is an EMPIRICAL calibration — it makes
the colours consistent with each other and sets the zero point, it does not give absolute
colour temperatures. The G2V white point is a convention and is therefore named in the report.
If fewer than 20 stars survive the rejection (saturated, negative flux, mismatched), the
calibration aborts rather than guessing from too few.

### The star threshold was guessed from three examples

`_MIN_SPITZE_SIGMA` decides how bright above the LOCAL background a source must be to count as
a ring-prone star rather than a knot in a spiral arm. The value 2000 came from exactly three
observed examples — in the delivered image a star at **744 sigma** still ringed visibly. It is
now **200**. The mask then covers 11.6 % of the galaxy window; with no threshold at all it
would be 28.5 %, and then the galaxy is not sharpened at all (measured on v11 its fine
structure fell to 0.001515 — below the 0.001655 with no deconvolution whatsoever). 11.6 % is
less than the 17.7 % the sky-level path covers anyway, so it costs nothing there.

**The lesson that outweighs the number:** a threshold from three examples is a guess. Setting a
boundary requires knowing the distribution on BOTH sides — and then looking at the image to see
whether it holds.

### True drizzle aborted after registration instead of deciding beforehand

True CFA drizzle works on the raw sensor samples; hot-pixel and banding correction shift
exactly those values and would break flux conservation. `drizzle_stack` therefore raised — but
only AFTER registration, that is after minutes of work. And for undersampled material the rule
engine recommends `--astro-drizzle 2 --astro-drizzle-true` without withdrawing the cosmetics:
anyone following the clickable advice ran reliably into that abort. Seen on M51: sub grading
and preparation run all the way through, and only then does it abort.

`astro.ist_rohes_cfa()` now reads the Bayer entry from the header before the run and the
pipeline withdraws hot-pixel and banding correction itself, with one line saying why. The
exception in `drizzle_stack` stays as the last line of defence — it is the library's contract.
The withdrawal appears as a warning in the report.

### Four classical tools without AI — and masks for EVERY step

The PixInsight comparison listed them as gaps. All four are purely computational, each checked
against a KNOWN truth and each with a counter-test.

**Superbias** (`--superbias`). A master bias from N frames still carries 1/sqrt(N) of the
single-frame noise into EVERY calibrated frame. But a bias is almost entirely structure:
pedestal, column and row patterns of the readout electronics. Superbias keeps those and
discards the noise. Measured against a known structure: mean error **0.000431 for a plain
median of 20 frames, 0.000078 for the model** — a factor of 5.5. The tests check the
counter-side too: the column pattern must survive (correlation above 0.95), otherwise any blur
would score "better".

**Larson-Sekanina** (`--astro-larson DEGREES`). The rotational gradient that reveals cometary
jets and shells: two rotated copies are subtracted, everything rotationally symmetric drops
out. On a computed comet with a known jet: visibility **0.22 to 0.65** standard deviations. And
the counter-test that matters: a symmetric ball WITHOUT a jet produces no structure — a method
that invents structure would be the worst possible failure in astrophotography. It runs on the
VIEW only; the linear result stays measurable, because the brightnesses afterwards are
differences with no physical meaning.

**Periodic patterns** (`--astro-periodisch STRENGTH`). A Fourier notch filter against stripes
from readout electronics or a wobbling mount. On a real stack with imprinted stripes: error
**0.002918 to 0.000440**, 85 % removed. More important is the counter-test: a CLEAN image
changes by **0.000001**. Building it revealed that the notch must include neighbouring
frequencies — without that, 47 to 53 % remained across every threshold and window size; with
it, 40 %.

**Blink** (`--blink`). Many frames as an animated GIF: clouds, tracking errors and trails stand
out immediately in sequence while they vanish in a single frame. One broken file does not cost
the whole animation.

**Annotation** (`core/annotation.py`). Coordinate grid, field, scale and centre computed from
the astrometry; bright stars with magnitudes from the local Gaia catalogue; deep-sky objects
from a supplied CSV. ForgePix deliberately ships NO built-in object list — invented coordinates
would be worse than none. The projection is checked against known values: the reference point
lands on the reference pixel, and 0.1 degrees north is exactly 285.7 px at 3.5e-4 degrees per
pixel.

**Masks for every step.** The comparison named this gap: the building blocks are in
`core/masken.py`, but only the astro steps use them; in PixInsight ANY process can be applied
through ANY mask. Rather than giving every step its own mask switch, the masks move into
**PixelMath**: `maske_sterne`, `maske_hintergrund`, `maske_nebel`, `maske_hell(A, from, to)`
and `mische(bottom, top, mask)`. Every combination is now a formula — scriptable, reachable in
batch processing, and the rule engine can suggest it. Denoising only the background reads:

    mische(A, blur(A, 2), maske_hintergrund(A))

### Registration on processes — threads achieved nothing

The most expensive step in stacking is alignment: 2.7 s per frame, about 80 % of the per-image
time. It ran in a THREAD pool and gained nothing, because triangle matching is Python code and
holds the interpreter. Measured on 8 M51 frames:

| | Time | |
|---|---|---|
| serial | 19.10 s | |
| 2 threads | 16.90 s | 1.13x |
| 4 threads | 22.24 s | **0.86x — slower than serial** |
| 6 threads | 20.71 s | 0.92x |

On a 24-core machine the most expensive step ran on one core. It now runs in processes (a
separate interpreter each), which receive only an index per frame and return a path — no image
data travels back and forth.

Honest about the gain: the isolated benchmark predicted 3.84x, the real run delivers **about
1.3x** (203 frames in 450 s instead of an estimated 600 s). The difference: in the real run the
processes also write the registered TIFFs at 140 MB each, and the disk becomes the limit. The
benchmark had left the writing out.

Disable with `FORGEPIX_KEINE_PROZESSE=1`; below 12 frames and on any failure it falls back to
the previous path by itself.

### Why the graphics card does not help with stacking

Measured, per frame: reading and debayering the FITS 1.09 s, finding stars 0.50 s, **determining
the alignment 2.71 s**, warping 0.07 s. The most expensive step is triangle matching on star
lists — many comparisons and branches on tiny amounts of data, the opposite of what a graphics
card is built for. The one step that suits it perfectly (sigma rejection across all frames)
accounts for an extrapolated 3.1 minutes out of roughly 90.

For the AI models it is the other way round — there it delivers a factor of 17 to 46.

### Stars in FRONT of an object kept their ring — the mask used the wrong reference

Star protection looked for stars as connected regions above the SKY LEVEL. A star sitting on a
galaxy or inside a nebula merges with that object into ONE region, gets none of its own, and
drops out of the protection along with the object.

Measured on M51: the galaxy is a single region of 139664 px, and inside it lie **88 compact
peaks** — stars and bright knots — of which **not one** was protected. In the finished image
those were black and white rings exactly where stars sit in front of the galaxy.

Stars are now found above the LOCAL background: a wide smoothing is subtracted from the
luminance (four ring radii wide, so it does not eat the star itself). The galaxy's smooth
emission disappears, leaving compact sources — including those inside it. Measured: of eight
stars checked inside the galaxy, seven are now protected; the eighth is not a point source but
part of the core. The galaxy core itself stays unprotected and is still sharpened.

### ForgePix now says when the graphics card is going unused

`ai_restore` takes the GPU by itself (`device="auto"` tries CUDA, then DirectML on Windows,
then CoreML on macOS). But the bundled `onnxruntime` is the CPU-only build; the GPU providers
live in a different package. Until now the log only said "processing on CPU" — without saying
what was missing.

Measured on an RTX 3060 Ti, per 256-pixel tile:

| | CPU | GPU (DirectML) | |
|---|---|---|---|
| denoise width 16 | 0.062 s | 0.004 s | **17x** |
| deblur width 256 | 3.967 s | 0.087 s | **46x** |

On an image of 3978x2691 (315 tiles) that is **21 minutes against 27 seconds** for the large
model. The hint now names the package (`onnxruntime-directml` on Windows, `onnxruntime-gpu` on
Linux). Without it, someone with a graphics card computes for hours on the CPU and never learns
why.

### Robust loss for training (`--robuster-verlust`)

Squared error is dominated by the BRIGHTEST pixels. Astro data has an enormous brightness
range: synthetic stars run up to amplitude 1.26 and are accumulated twelve times, plus scene
tiles with values far above 1. Charbonnier (square root of error² + eps²) behaves like squared
error for small errors and like absolute error for large ones — bright areas count without
dominating.

Measured on `deblur`: loss variation between adjacent steps fell from 800 % to 10 %, but the
spikes remained (factor 4.5 instead of 7). They come from the scene generator itself, whose
batches differ greatly in difficulty.

**The real finding along the way:** the successful earlier runs (factors 6.64 and 13.89) were
`denoise`, not `deblur`. Blindly inverting a random blur is a considerably harder task. For
comparison, both at width 128 with identical settings:

| | Loss after 400 steps | Spike | Validation |
|---|---|---|---|
| deblur | 0.0525 (baseline 0.0115) | factor 4.5 | 1.06 |
| denoise | 0.00457 (baseline 0.0066, **falling**) | factor 1.6 | **1.53** |

The default remains squared error so previously trained models stay comparable.

### The scene bank was tearing training apart — values up to 1036 instead of 1

A width-256 run thrashed, a width-128 run thrashed too — and both produced **almost identical
loss values** (0.00514/0.01596/0.00513 against 0.00520/0.01598/0.00505). Two networks of
different sizes cannot do that by chance: the loss was coming from the data, not the model.

The large Hubble bank (48955 tiles from 239 files) holds values up to **1036.8**, where a
normalised image should sit around 0 to 1. 45 % of tiles have a maximum above 2, 17 % above 10,
1.1 % above 100. The cause: normalisation is per IMAGE using the 0.1/99.9 percentiles, and in a
field with a large brightness range the core lands far above 1. On such a tile the squared
error is a million times larger than on a normal one — those few dominate loss and gradients.

Training now normalises **per tile** using the 99.9th percentile (not the maximum: a single hot
pixel should not darken the whole tile). Tiles are NOT rejected; the selection stays unbiased.
Measured: output bias fell by a factor of 12 (mean_bias −6.2e-5 to −5.3e-6) and validation rose
to a factor of 1.19.

The loss spikes are smaller but not gone — they partly come from the synthetic stars
themselves, whose amplitude runs up to 1.26 and is accumulated twelve times. Under a squared
error the brightest pixels decide the outcome. A more robust loss would be the next step.

### SNR weighting is now the default — 30 % less noise for free

`--astro-weight` was off. Measured on the same 203 M51 frames, each on the RAW stack (before
any post-processing, so nothing else interferes):

| | Noise | Signal/noise | Gradient | Star width |
|---|---|---|---|---|
| without weighting | 0.00054 | 5.39 | 7.9 % | 1.98 |
| **with weighting** | **0.00038** | **7.48** | **6.8 %** | 1.99 |

30 % less noise and 39 % more signal-to-noise, without a single additional frame and with no
measurable downside. Weighting by signal-to-noise (1/σ²) is the statistically optimal way to
combine frames of differing quality; when all frames are equally good, all weights are equal
and nothing changes. Turn it off with `--no-astro-weight`.

That settles the three defaults that affected this stack: colour-preserving stretch, SNR
weighting, and the image-size-relative star area limit. All three existed, all three were off,
and all three cost visible quality.

### The learning rate is configurable — large networks were thrashing otherwise

`--lr` (default 2e-4, as before). The fixed value was right for width 16 (1.8 M parameters);
at width 256 (107 M) and batch size 4 the training visibly thrashed: the loss jumped between
0.00016 and 0.0153 from step to step, across two orders of magnitude, and validation fell from
a factor of 1.38 to **0.86** — the model was making the image worse than it came in. With
`--lr 5e-5` and batch size 16 it runs calmly.

A rule for future runs: **large networks need either a smaller learning rate or larger
batches, preferably both.** A model whose loss swings across two orders of magnitude is not
converging — it is not worth letting it finish.

And a practical limit that belongs with model size: width 256 took **574 seconds on the CPU**
for an 800x800 crop, width 16 only 8 — a factor of 72. Extrapolated to a full image (11
megapixels) that is roughly 2.5 hours without a GPU.

### The largest stars kept their ring — the area limit was in the wrong place

Star protection only counted regions up to **2000 px** as a star; anything larger was treated
as an extended object (galaxy, nebula) and left unprotected so it would still be sharpened. The
brightest stars are exactly what exceeds that limit. Measured on the M51 stack, regions above 8
sigma:

| | Area | Size | Roundness |
|---|---|---|---|
| galaxy | 139664 px | 370x599 | 0.62 |
| brightest star | 11738 px | 181x190 | 0.95 |
| next star | 3627 px | 95x103 | 0.92 |
| median of all | 28 px | | |

The two stars above 2000 px kept their black ring in the finished image — visible, and
identifiable by their coordinates as exactly those two. There is a factor of 12 between the
largest star and the galaxy; the limit belongs in between and is now **relative to the image
area** (0.3 %, here 32114 px) so it fits any sensor size. With that, 1975 of 1976 regions count
as stars — only the galaxy does not.

A small distant object below the limit is protected too, and therefore not sharpened. That
costs sharpness but produces no rings; the other way round would be a visible defect.

### Colour-preserving stretch is now the default

`--astro-color-stretch` was 0 (off). Without it each channel runs through the stretch curve on
its own, the strongest heads for white and the weaker ones catch up — all channels converge and
stars turn white. The function that avoids this has existed all along; it was simply unused.

Measured on M51, colour spread of stars in a brightness band **below** saturation (the
brightest pixels are clipped and inherently have no spread — that was a measurement trap of its
own):

| | Star colour | Pixels brighter than 200 |
|---|---|---|
| with colour-preserving stretch | **25** and **22** | 0.354 % and 0.430 % |
| without | 8 and 8 | 0.541 % and 0.528 % |

So a third of the colour and 50 % more blown-out area. In the LINEAR result the colour is
equally present in every case (B/G 0.597 against 0.603) — it is lost only in the stretch.

The default is now **1.8**. At 1.0 (hue preserved only) half the colour came back — star
colour 15 instead of 8. At 1.8 it is **27**, just above the reference image without
deconvolution (25), at practically the same blown-out area (0.12 against 0.11 %). Checked
on the image: star colours as in the reference, not overdone. The UI follows suit.

### Training now emulates MEASURED cameras instead of random ranges

The training noise model was built correctly in physical terms — Poisson shot noise, Gaussian
read noise, correlated noise, row noise — but its parameters came from arbitrary ranges: full
scale 250 to 125000 electrons, a factor of 500. A model spreads its capacity across sensors it
will never see. Hot pixels were missing entirely.

`training/sensoren.py` now holds values MEASURED from real frames:

| | Full scale | Gain | Hot pixels |
|---|---|---|---|
| ZWO ASI294MC Pro | 17694 e- | 0.270 e-/ADU | 0.0071 % |
| ZWO ASI533MC Pro | 18415 e- | 0.281 e-/ADU | 0.1438 % |
| Seestar S30 | 5243 e- | 0.080 e-/ADU | 0.0309 % |

The training range shrinks from a factor of 500 to a factor of 17 (2383 to 40513 electrons),
and hot pixels are in the model for the first time — they span two orders of magnitude.

The measurement needs no extra exposures: temporal noise from the DIFFERENCE of two
consecutive frames (sky, object and fixed pattern cancel), gain from sky divided by variance.
The **pedestal** is what matters: a first attempt without it produced 2.1 and 4.4 e-/ADU for
the same camera at identical settings. Two series sharing gain AND offset settings determine
gain and pedestal together; cross-checked over four series with two offset and two gain
settings this gives a consistent 0.28 to 0.30 e-/ADU.

Not included and therefore not claimed: read noise on its own. That needs bias frames.

### The scene bank no longer occupies compute memory

The bank grew from 851 to 48955 tiles and weighs 12.8 GB. It was placed alongside the model in
full, although only `batch` tiles are needed per step — at batch size 4 that is 1 MB instead of
12.8 GB. A width-256 model (roughly 21 GB) now fits even when the machine is not empty.

### The bundled AI models can finally reach the stacking pipeline at all

ForgePix ships four of its own models — background, denoise, deblur, star separation — and
`core/focus_cull_stack.py` imported `ai_restore` **nowhere**. They were reachable only through
dialogs in the UI, through recipes, and through `--model`. Anyone stacking never saw one, not
even when the external tool that was supposed to do the same step was missing.

The models now hook into three points of the pipeline (background, deconvolution, denoising),
under one rule:

* **approved** (`release_approved`) -> runs **automatically**
* **experimental** -> only with `--ki-experimentell`
* `--ki-aus` -> nothing at all, not even approved models

If a model fails, that is stated and the classical path is taken — never a silent continue.

None of the four is approved today, so normal operation does not change. That is deliberate,
and measured. On M51 (800x800 crops, against the classical path):

| | classical | own model |
|---|---|---|
| Background, gradient | 0.91 -> **0.43 %** | 0.91 -> 0.99 % |
| Denoise, fine structure at equal noise | 0.001692 -> 0.001308 | 0.001692 -> **0.001503** |
| Sharpen, fine structure on the galaxy | **x2.4** | x1.18 |
| Sharpen, star FWHM in the star field | 4.79 (unchanged) | **4.51** |

The background model is worse than doing nothing, and the deblur model is clearly weaker than
Richardson-Lucy on extended objects. The denoise model, however, keeps **15 % more fine
structure** at the same noise reduction.

And one finding that points beyond today: **the deblur model produces no rings.** Radial
profile around stars, excess over the sky:

    r:        1      2      3      4      5      6      7      8
    without +0.342 +0.236 +0.138 +0.066 +0.030 +0.014 +0.007 +0.004
    model   +0.376 +0.250 +0.137 +0.061 +0.023 +0.009 +0.005 +0.004

It sharpens the core and falls monotonically beyond it — exactly what Richardson-Lucy cannot
do in principle. The effect is weak today (NAFNet width 16). A larger model could replace
deconvolution and restore the star sharpening that the ring protection currently costs.

New switches: `--ki-experimentell`, `--ki-aus`, `--ki-staerke`, `--ki-geraet`,
`--ki-modellordner`.

### The bright ring around every star — the other half of the deconvolution rings

The black ring was gone, the bright one was not. Richardson-Lucy oscillates in both directions
around point sources: first a trough, then a wall. The per-channel floor only addressed the
trough.

Radial profile around 200 stars of the M51 stack, excess over the sky level in multiples of it
— v1 was stacked without deconvolution:

| r | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|
| without deconvolution | +0.187 | +0.082 | +0.038 | +0.019 | +0.010 | +0.007 | +0.005 | +0.003 | +0.003 | +0.002 |
| with, previous state | +0.073 | +0.005 | +0.004 | +0.004 | +0.004 | +0.004 | +0.011 | **+0.024** | **+0.026** | +0.017 |

Without deconvolution the profile falls monotonically. With it there is a wall at r=11,
**eight times as high**. After stretching that becomes 2.5x the sky brightness — the visible
bright ring.

The star protection did not help, for two reasons:

* **It almost never triggered.** It blended back to the original above luminance 0.85. Across
  the whole M51 stack (4144x2822) **nine regions** were above that threshold, the largest 86
  pixels — with over 2000 stars present.
* **It covered the wrong place.** The saturated core ends at radius 3-4 px; the wall sits at
  10-13 px.

Stars are now found above the NOISE (8 sigma instead of a fixed luminance) and the protection
is dilated to the ring radius, which follows from the PSF size. Extended bright areas stay
excluded — galaxy cores and nebulae are meant to be sharpened, and nothing rings there.
Measured: the profile around stars is now **digit for digit the one without deconvolution**,
while the galaxy still gains fine structure by a **factor of 1.46** (0.002928 -> 0.004274). 419
stars protected, 15.9 % of the area.

The price, stated plainly: stars are no longer sharpened (profile at r=1 stays at +0.942
instead of +1.651). An annulus protecting only the ring zone and leaving the core free was
tested — it restores the sharpening but leaves half the ring standing (+0.013 against +0.008
natural). Ring-freedom won.

### The halo check measured the wrong image

`ringtiefe` and `ringfarbe` exist to find deconvolution rings — and ran **before**
deconvolution in the pipeline. They could not see the defect they were built for. Demonstrated
by `ringtiefe` being identical to 16 digits across three different runs whose output images
differed. Re-measured on the written 32-bit linear, the same three stacks give:

| | ring depth | halo colour B/G |
|---|---|---|
| no per-channel floor | -139 % of sky | undefined (black ring) |
| floor from one surface | -29 % | **2.821** (violet) |
| per-channel floor | +4 % | 0.617 (natural: 0.681) |

Both rules would have caught the first two cases — they simply never ran on them. The written
file is measured now: what gets judged should be what is delivered.

### Colour scene bank from individual Hubble filters

`training/prepare_scenes_farbe.py` builds a three-channel scene bank from the archive. Same
programme, same visit, same instrument, different filters — and, verified on M16, M81 and M8,
**on the same pixel grid**: identical image size, identical CRVAL1/CRVAL2 and CRPIX1/CRPIX2 to
five decimal places. Nothing needs registering. It is verified per group anyway.

On the current holdings: 102 pointings, 5 of them with three usable filters (M16 with
f814w/f555w/f435w, for instance). Wide and medium bands are preferred, and adjacent channels
must be at least 40 nm apart — otherwise it would be the same thing twice: for the planetary
nebulae the first pick was f658n/f656n/f502n, with red and green two nanometres apart.

What the bank is NOT, and this belongs in the judgement: the channels come from separate
exposures, so their noise is independent. In a colour camera it is coupled through debayering.
The bank from the user's own cameras (`prepare_scenes_eigene.py --farbe`) belongs mixed in, not
replaced.

### Scene bank from the user's own cameras, optionally in colour

`prepare_scenes_eigene.py --farbe` keeps the three channels. Registration still runs on a
greyscale image — triangle matching looks for stars, not colours — but the colour frame is
what gets accumulated. The training script checks the channel count against the bank and names
the command that builds the matching bank, instead of failing with a message from deep inside
PyTorch.

### Deconvolution no longer eats black rings around the stars

An M51 stack with `--astro-deconv` grew a black ring around **every** star; they looked like
bubbles. For that same run the report showed nothing but better numbers:

| | without deconvolution | with |
|---|---|---|
| signal-to-noise | 5.4 | **7.5** |
| sky noise | 0.00054 | **0.00038** |
| gradient | 7.9 % | **6.8 %** |
| ring depth around stars | **+0.034** | **−0.114** |

Everything was measured except the thing that broke.

**The mechanism.** `ratio = est / lum` may fall to 0.3, so a pixel may drop to 30 %.
Richardson-Lucy moves light from the stellar wings into the core and pushes the surroundings
below the sky level. In the **linear** image this is tiny — 0.0019 against a background of
0.0381, i.e. 5 %. The stretch is nearly vertical near zero and turns that into black.

**Regularisation does not help.** Measured at reg = 0 / 0.02 / 0.05 / 0.1 the ring depth stayed
at −0.0019. The fault is not too little smoothing but that light is taken out of the sky at all.
There is now a floor: the result may never fall below the minimum of the original pixel and the
background surface. Measured: −0.00199 → **+0.00086**.

### The report now sees star halos

The point of the case above is not the single fault but that nothing noticed it. `messbericht`
now measures ring depth and `regeln` reports it. The value is **relative to the sky level**: the
first attempt took the −0.005 from the *stretched* image as an absolute limit — on the linear
stack at −0.00217 the rule would never have fired. Relative to the sky both are about −6 %.

The rule explicitly does **not** recommend regularisation, because it demonstrably does nothing.
Advice without effect is worse than none.

### Drizzle and post-processing no longer exclude each other

`_astro_write` refused background extraction, deconvolution, star correction and denoising as
soon as coverage had gaps — and a drizzle stack always has them. Yet the two together are exactly
the recommended path for undersampled data. The crop now also works on the drizzle path
(`drizzle_info["weights"]` is the same thing as `stack_info["beitraege"]`) and runs **before** the
coverage check, removing the very gaps it trips over.

### Two switches that existed only on paper

* **`--filter-liste`** was in the help ("list of all keys: --filter-liste") and still failed
  **every** time with `the following arguments are required: --input`. Pure listings no longer
  need an input folder.
* **`--astro-pcc`** could be recommended by the rule engine but not set by the interface — the
  control existed, it was simply missing from the mapping table. Found by the mechanical check
  `test_rat_vorschlag`, which exists for exactly this.

### Image expressions: four missing functions, CLI, recipes, advisor

`core/pixelmath.py` has existed for a while and is wired into the interface. It lacked four
functions that appear in almost every astro expression: **`med`** (`A - med(A)` — subtract the
background, the most common expression there is), **`mad`**, **`mtf`** (the midtone curve) and
**`blur`** (for building masks).

Every error also produced the **same** message: `med(A)` (a typo) and `__import__("os")` (an
escape attempt) were both answered with "unknown image name or disallowed operation". The message
now names what actually went wrong.

Also new:

* **`--astro-pixelmath EXPRESSION|RECIPE`** — a step *inside* the pipeline, on the linear stack
  before colour calibration and stretching.
* **`--pixelmath`** and **`--pixelmath-liste`** for standalone use, plus eight named recipes.
* **The advisor may propose expressions.** This is defensible because `pixelmath` checks every
  node against an allow-list: attribute access, indexing, imports and foreign calls do not get
  through. An expression from a language model can do nothing a typed one could not — the safety
  is structural, not a matter of trust. Rejected proposals are named with a reason.

### `--astro-bg-faktor`

The threshold above which a frame is dropped for a bright sky was hardwired to 1.6 and
unreachable from outside. On M51 this dropped two entire moonlit nights — 136 frames, 4.5 of 11.3
hours. With a higher value plus `--astro-weight` they contribute by weight instead of vanishing.

### Trail detection never fired on real data

`analyze_frame` calls `detect_trail`, the result lands as `"trail"` in the report, and
`select_subs` rejects the frame accordingly — so the wiring was correct. The detection simply
found nothing. Measured across all 340 M51 frames:

| | hits |
|---|---|
| old version | **0 of 340** |
| new version | **1 of 340** — exactly the one with a trail, no false positives |

That one frame (20230528-025013) carries a textbook satellite trail right across the image and
ended up as a visible streak through the galaxy in the finished stack.

**Why it slipped through.** The old version used `np.std` over the whole image as its noise
measure:

| | |
|---|---|
| background | 9.801 |
| robust sigma (MAD) | 0.278 |
| `np.std` over everything | **1.548** |
| `np.std` without the brightest 0.47 % of pixels | **0.253** |

**0.47 % of the pixels — the stars — account for the entire inflation**; the brightest pixel sits
883 sigma above the background. `bg + 4*std` is therefore four times the spread of stellar
brightness rather than four times the noise. The trail, at an excess of 2.42 (8.7 robust sigma),
sat at 12.09 while the threshold was 15.99. Only 1399 pixels (0.08 %) in the whole image cleared
the threshold, although the trail alone is about 1900 pixels long. The error grows with the
number of bright stars: detection was blindest in rich fields.

New in addition is a **directional opening** before the Hough vote. Without it thousands of stars
sit in the mask and dominate the vote; a single thin line disappears among them.

### Normalisation no longer computes the same thing three times

Noticed while stacking M51 (204 frames at 4144x2822, ASI294MC Pro): several minutes passed
between the `PHASE:stack` marker and the first progress line, with no output at all. The cause
sat in the normalisation loop, and it was three things at once:

| | before | now |
|---|---|---|
| background median per frame | 0.545 s — copy and sort 35M values | **0.013 s** over a grid of ~200,000 points |
| `first * skal[0]` | a 140 MB copy in **every** one of the 204 iterations | once, before the loop |
| `valid(paths[0])` | re-read and re-validated each iteration (`np.isin` over 11.7M values) | cached |

The median was computed exactly **twice per frame**, one of those for a value that never
changes. Measured on real data:

```
exact     0.03803123      grid      0.03803252      difference 1.3e-06
time 0.545 s              time 0.013 s              factor 42
```

The difference is **1770x smaller than the image noise** (MAD 0.0024) and therefore irrelevant
to the result. Together this saved roughly four minutes of pure computation on this series that
contributed nothing.

**Small images are still computed exactly.** Below twice the target sample count the
approximation does not engage — sorting costs nothing there, and behaviour is unchanged. If the
mask covers only a thin strip that the grid would miss, the exact median is used as well rather
than inventing a value.

### A whole night no longer drops out unnoticed

Found on real data (M51, 340 frames, ASI294MC Pro, 11.3 hours across 5 nights):

| night | gain | subs | sky background | kept |
|---|---|---|---|---|
| **2023-04-06** | **120** | **136** | **0.1305** | **0 / 136** |
| 2023-04-21 | 130 | 23 | 0.0390 | 23/23 |
| 2023-04-22 | 130 | 91 | 0.0370 | 91/91 |
| 2023-05-27 | 130 | 14 | 0.0470 | 14/14 |
| 2023-05-28 | 130 | 76 | 0.0440 | 76/76 |

6 April 2023 was a full moon and the sky there was 3.4x brighter than on the other nights, so
the rejection is correct. The log wrote **136 individual lines** saying "bright background" and
nowhere that an **entire night** was gone: four and a half of eleven hours. Anyone not reading
all 340 lines still believes the integration time is 11 hours.

There is now one line that names the pattern:

```
Die Nacht 2023-04-06 faellt VOLLSTAENDIG heraus: alle 136 Aufnahmen verworfen.
```

A night that keeps less than half of its frames is reported too. With only one night in the
series the message stays silent — "a night drops out" says nothing useful there.

### The pre-flight now checks gain as well

`GAIN` was already read from the headers and **never evaluated**, even though camera, exposure,
image size, temperature and pointing are all checked. In the same M51 data two gains sat in one
folder — 136x gain 120, 204x gain 130 — and nothing said so.

Gain determines how many electrons lie behind one count: the same sky then produces different
values, darks match only part of the set, and outlier rejection compares frames with different
noise behaviour. When the header field is missing nothing is triggered — a non-measurement must
never produce a finding.

### The astro stack is cropped to full per-pixel contribution

Registration shifts the frames against each other, so at the border only a few subs contribute
and those pixels are correspondingly noisier. Measured on a real stack (IC 434, 133 of 224 subs,
Seestar S30): the outer 5 px were **1.6x** noisier than the centre, still 1.3x at 80 px — after
stretching, a clearly visible blue-red fringe.

`--autocrop` is documented as on by default but was **never applied in astro mode** (only in
macro and mosaic). The coverage mask is binary (only "at least one frame") and cannot see the
falloff; the per-pixel contribution count was computed during stacking and thrown away. It is
now returned (`sigma`, `winsor`, `linearfit`) and drives the crop.

The fringe spoils not only the look but the **measurement** — and therefore the advice the rule
engine derives from it. The crop now happens *before* the report is produced. Measured on the
same stack:

| | before | after |
|---|---|---|
| image size | 1080 x 1920 | 991 x 1790 |
| background gradient | 41.9 % | **30.3 %** |
| G/R at the top edge | 0.680 | **1.003** |
| G/R in the centre | 0.963 | 0.955 |
| edge noise | 1.6x | **1.1-1.25x** |

**Three attempts were wrong**, and all three are kept as tests in
`tests/test_astro_zuschnitt.py`:

1. Keep rows in which *every* pixel has enough contributions. Sigma rejection discards scattered
   individual pixels everywhere, so no row qualified and the crop did **nothing, silently**.
2. The median per row and per column. Robust against those holes, but blind to **field
   rotation**: the Seestar is alt-azimuth, the field rotates, and the thin spots then sit at the
   *ends* of each row — a median taken across the row never sees them. That was the residual
   blue cast left at the left and right edges of the finished image (G/B 0.78 against 1.00 in
   the centre).
3. Repeatedly trim whichever of the four edges is thinnest. A thin **corner** belongs to two
   edges, so the affected edge looks permanently bad and gets shaved down to the area limit. On
   a map with *no* rotation at all this left a vertical strip.

The correct answer — exactly solvable rather than guessed — is the **largest axis-aligned
rectangle** inside the well-covered area (histogram method, O(h*w), 0.05 s at 4144x2822).
Scattered rejection holes are removed first with a 3x3 median: on a uniform map with 3.3 %
holes this raises the minimum from 18 to 60 out of 60, while a linear ramp is unchanged.

The threshold therefore controls **quality**, and the area follows from it:

| field rotation | area kept | noise at the thinnest point |
|---|---|---|
| 0° | 90.9 % | 1.14x |
| 8° | 78.1 % | 1.15x |
| 20° | 58.3 % | 1.14x |

For comparison, the same 8° case under the median method: 90.6 % area but **1.44x** noise. The
log now reports both — how much area remained and how much the thinnest point still exceeds the
centre. Every path that skips the crop says so as well.

### Registration validates its result against physics

`_estimate_star_transform_robust` accepted any transform as soon as RANSAC found three point
pairs — and three pairs occur by chance in almost any two star fields. The result was therefore
not a refusal but an **invented match**, which is more dangerous than a failure because it
reports itself as success. Measured on Seestar S30 (3.99 arcsec per pixel) against ASI533MC Pro
(0.776), scale ratio 5.14:

| attempt | result |
|---|---|
| ASI533 to Seestar, direct | "ok", scale **0.5826** — 0.195 expected |
| Seestar to ASI533, direct | no alignment |
| same data pre-scaled | 4 of 4 "ok", residual scale 3.05 / **0.996** / 2.72 / 4.24 |

One correct alignment and three invented ones, all reported identically. New:
`transform_kennwerte` and `transform_plausibel` check the recovered scale against the expected
one (1.0 for identical equipment, otherwise from the headers). All three false matches are
rejected, the correct alignment survives. Field rotation up to 179 degrees and scale drift up to
15 % pass unchanged — the Seestar is alt-azimuth, where field rotation is the normal case.

**Mixing cameras and telescopes still does not work.** Header-based pre-scaling alone is not
enough; it produces three false matches per correct one. What is new is only that those false
matches are now caught instead of silently entering the result.

### The rule engine no longer recommends what just ran

A run with `--bg-extract` removed the background and then advised turning on background
removal — with `--bg-extract`. Following that advice costs 20 minutes and yields the identical
image.

The cause is ordering: `_astro_write` binds `result = astro.background_extract(result)` locally,
so the caller's report sees the stack **before** removal. The measured 16.1 % gradient is real —
just measured on the raw stack. `regeln.pruefen` now takes `bereits=[...]`, the switches already
applied; advice naming an already-set switch is downgraded to a note that says so instead of
recommending an action. The finding itself does not disappear.

### The Siril bridge finds its scripts on Windows

`_scripts_dir()` knew only the macOS and Linux paths. Siril 1.4 stores its Python scripts under
`%LOCALAPPDATA%/siril-scripts` on Windows. Checked against a real installation (Siril 1.4.2):
**58 scripts were present, 0 were found** — the entire bridge did nothing, silently, on Windows.
`LOCALAPPDATA` and `APPDATA` are now checked as well.

On licensing, counted per file rather than per collection: the collection is MIT (Team
Free-astro), the individual files are not — **52x GPL-3.0(-or-later), 4x MIT, 2 unstated**.
ForgePix only *drives* Siril externally and bundles nothing, so no licence compatibility is
required.

### The scene bank takes cameras in turn

The builder sorted series strictly by sub count, descending. The Seestar S30 takes very many
short exposures, so its series all came first. Measured on the first six series of scene bank
v2: **96 Seestar tiles against 24 each for the two ZWO cameras** — 4:1:1.

This is not cosmetic: a denoiser learns the noise profile of the sensor it sees most often.
ForgePix is meant to serve all astrophotographers, not only those with the same camera. Series
are now taken from each camera in turn, so the ratio holds at *every* point in time — which is
what counts for runs that take hours and get interrupted. Also new: `--max-je-kamera N` caps a
single camera; resumed runs count towards that cap.

### The background method is now selectable in the interface

`--astro-bg-backend {own,graxpert}` existed only on the command line. In the interface, GraXpert
was reachable solely as a **separate tool for the finished image**, not as the method used
*during* the run. Next to "remove background" there is now a choice: built-in (RBF/DBE style) or
GraXpert.

Noticed while comparing all 157 command-line options against what the interface can produce. 27
are unreachable there; most of them rightly so (utility commands such as `--filter-liste`). Two
whole areas, however, have **no** access at all: **photometry**
(`--photometrie --stern --vergleich --blende --aavso …`) and **lucky imaging** (`--lucky …`).
Both work on the command line and are absent from the interface.

### One command-line option with no effect at all

A mechanical check of all **157** options for whether their destination is read anywhere found
exactly one: **`--astro-banding-vertical`**. It appears in the help ("correct banding by column
instead of by row"), argparse accepted it — and nothing evaluated it. `astro.fix_banding` has
always supported the direction; the value was simply never passed through.

Measured, why it matters:

| Image with column banding | column spread |
|---|---|
| before | 0.01082 |
| corrected by row | **0.01082** (exactly nothing) |
| corrected by column | **0.00317** (−71%) |

Anyone with column banding set the option and got no effect whatsoever, with nothing anywhere to
say otherwise. The direction is now passed through to the correction on both stacking paths
(normal and drizzle). The check itself remains as a test: an option nobody reads is a promise
without effect.

### The astro mode ignored `--export` and `--web-jpg`

Both options appear in the help, are accepted — and did nothing in the **astro mode**. No export,
no message. `run_lucky` and `run_hdr` called `export_web_jpg` but not `export_targets`.

| Mode | `--web-jpg` | `--export` |
|---|---|---|
| Macro (`run_own_engine`) | ✓ | ✓ |
| Long exposure | ✓ | ✓ |
| Mosaic | ✓ | ✓ |
| Lucky imaging | ✓ | **missing** |
| HDR | ✓ | **missing** |
| **Astro** | **missing** | **missing** |

Both now run in all six modes, and a test checks each of them individually.

**Only the finished image is exported.** The astro output folder also holds the linear
intermediates (16- and 32-bit TIFF) and the coverage mask; without that restriction they produced
a `..._linear_32bit_instagram.jpg` and a 12 MB `..._linear_print.tif`, both effectively black.
Verified on real data: exactly six files now, all with an image mean of 58–59 instead of 0.

`export_targets` also accepts a string now. argparse hands it a list; passing `"instagram,web"` by
mistake made the loop iterate over **characters** — no known target, no export, no message.

### Training series: binned and unbinned do not belong together

The folder `owl` holds 1504×1504 and 3008×3008 side by side, same night, same exposure time. The
reference happened to be the small one, and every large frame dropped out during stacking as "not
alignable": **57 of 59 frames**. Image size therefore belongs in the series key — separated, the
same data yields a usable series of 57 frames.

A stack of two frames is also not a deep stack — the scene bank depends on the noise being
averaged away, and with two frames it only drops by a factor of 1.4. The `owl` series nevertheless
produced 24 tiles. Series with fewer than eight surviving frames are now skipped, with a reason in
the log.

### Comet stacking: it invented a track

The mode aligns on the **nucleus** instead of the stars. For that it fits a line through the
brightest "moving" spots — **even when those spots jump across the frame**. On real data
(C/2024 E1, 9 frames over 4 minutes) this produced:

| Measurement | Value | plausible would be |
|---|---|---|
| mean distance from the fitted line | **422.7 px** | 1–2 px |
| "travel" across the series | **640.9 px** | fractions of a pixel in 4 minutes |
| shift applied to the last frame | **(−231, −598) px** | — |

The result looked like a comet stack and was nonsense. The track is now checked: if the mean
distance exceeds 6 px, or the travel exceeds the frame diagonal, it is not treated as a nucleus
track and normal stacking proceeds — with a reason in the log, not silently.

**The first version of that check was itself wrong** and was caught on the same data: it allowed a
residual of `0.2 × travel` and walked into its own trap, because a nonsense track produces a huge
travel that raises the tolerance with it. 387.5 px of residual were checked against 395 px of
tolerance and let through. The residual is now checked in absolute terms.

**The time axis was wrong too.** The track was computed over registered TIFF copies, which carry
no `DATE-OBS` — so over the frame index, although the timestamps sit in the originals. With cloud
gaps or rejected frames the nucleus then lands in the wrong place. The originals are now passed
along, matched through the index in the file name.

### The rule set gave harmful advice during comet stacking

In this mode the stars are **meant** to be streaks — that is the point. The rule set saw
"roundness 1.63" and recommended `--astro-synthstar`, which would have destroyed exactly that
result. The streaks also distort the background measurement: noise 0.010 instead of 0.0003 and a
brightness gradient of 133% on an image that contains nothing but streaks — both produced advice
about something that was never measured.

Star shape, brightness gradient and trails are no longer judged in this mode, and a note says why.
What counts is what **actually** happened: if no nucleus track is found and normal stacking runs,
the rules apply again.

### The pre-flight states the time span

Integration time does not say over what period the frames were taken. For comets that is the
decisive quantity. On the real data: 3.5 minutes of integration but a span of 4 minutes 23
seconds — in that time a comet moves fractions of a pixel at 3.99"/px.

### The sub grading disabled itself

`analyze_frame` sets the placeholders **FWHM 99.0** and **eccentricity 9.0** for a frame with no
detected stars. That means "not measured", not "very blurry". Those values nevertheless entered
the medians the thresholds hang on — and disabled exactly the checks that are needed. Measured on
6 clouded frames out of 8:

| Check | median with placeholders | condition | fires? |
|---|---|---|---|
| few stars | 0 | `med_stars > 0` | **no** |
| blurry | 99.0 | `99 > 1.5 × 99` | **no** |
| elongated stars | — | `9.0 > 1.7` | yes — by accident |

The clouded frames were therefore rejected **only by coincidence**, because the placeholder 9.0
happens to exceed the elongation threshold. Had it been 1.0, all six would have gone into the
stack. And the stated reason was wrong: "elongated stars (elongation 9.00) — guiding error" for a
frame with no stars at all — which sends the user to check their mount when clouds are to blame.

The reference values now come only from frames where stars were actually found, and a starless
frame gets its own, correct reason. Re-measured on a series of 2 sharp, 2 blurry and 6 starless
frames: the blurry ones used to pass; now only the sharp ones remain.

### The mosaic mode could not read FITS

`cv2.imread` does not read FITS and returns `None`. The tiles were then silently discarded, and
`stitch` reported "at least 2 overlapping tiles required" — a statement about overlap, when the
problem was **reading**. Every mosaic run on astronomy data therefore failed, because FITS is the
format astronomy cameras record in. Verified on real Seestar mosaic data (M 31, 124 tiles).

FITS tiles now go through the project's own reader and are stretched for stitching — a linear
frame in 8 bits is nearly black, and no feature detector finds anything in it. Unreadable tiles
are counted and named instead of vanishing.

**A second defect in the same place: an expected failure arrived as a traceback.** On a star field
the panorama stitcher estimates focal length from feature pairs; without texture that goes badly
wrong. On the real data it tried to allocate **2.7 TB**. The user found a `cv2.error` traceback in
the log. It now says what happened: the panorama path is meant for moon and sun (plenty of surface
texture); for deep-sky tiles the astro stacker with star registration is the right route. All the
module's errors are now `ForgePixFehler` and appear as a line rather than a wall of traceback.

### "Too few images" now says where the images are

The Seestar puts the finished result in `<object>/` and the subframes in `<object>_sub/`. Choosing
the former often leaves exactly **one** file, and the message was just "too few images for astro"
— while up to **362 frames** sat next door. In the archive, **18 of 21** such folders have a
usable neighbour. It is now named.

### 35 of 70 folders could not be opened at all

`fits_lights` skips files whose name begins with `Stacked_` or `DSO_Stacked_`, so that a finished
result is not integrated again together with its own subframes. The intent is right, the effect
was not: if a folder contains **only** such results, nothing remained, and the run ended with "too
few images for astro" — without a word that files existed.

Measured on the archive, this affected **35 of 70 folders**. And the hazard the filter guards
against occurs **not once** in this layout: the Seestar puts its subs in `<object>_sub/` and the
result in `<object>/` — there was no mixed folder at all.

If a folder holds only finished stacks, they are now used and combined into a deeper image; the
log says so. If subframes sit alongside them, they are still skipped — and that too is stated
rather than done silently.

### Total integration time of finished stacks was 66× too small

The Seestar writes `STACKCNT` and `TOTALEXP` into its results. The report read only `EXPTIME` and
announced **"3 minutes of integration"** for six combined M 42 results — they actually hold
11940 s, that is **199 minutes from 398 subframes**.

Kept separate: the **computation** still uses `EXPTIME`. A finished stack is the mean of its subs
and carries the signal level of a single sub; scaling it up to `TOTALEXP` would make it too bright
by the number of subs. Only the **report** uses the true integration time.

### Pre-flight detects differing image sizes

The same folder held 1080×1920 and 2160×3840 side by side — the Seestar writes a larger output
next to the normal one. That is in `NAXIS1`/`NAXIS2` and is now reported before the run instead of
surfacing during stacking.

### Long exposure: triangle matching was missing from the alignment chain

`longexp._star_affine` tried offset voting and then fell straight back to ORB — the middle step,
triangle matching, was missing. That is exactly where it matters most, because an **untracked**
series has the largest field rotation of all. Measured on five subs of a real series (IC 434, up
to −27.6° rotation): **old chain 1 of 5, new chain 5 of 5.** ORB caught none of them — on a
textureless star field it is considerably weaker.

The chain now matches the astro stacker: offset voting → triangle matching → ORB.

### Photometry: the stars drifted out of the aperture, and it measured anyway

The coordinates of target and comparison stars were treated as **fixed for every frame**; the
search covered only about 1.5 aperture radii. On twenty real frames (IC 417, Seestar S30) the
stars drifted by **112 px** against a 7.5 px search radius — **3 of 20 measurements** survived.

And that was the good case. Measuring stubbornly at the old position eventually hits the
neighbouring star, or half of it, and returns a flux that looks plausible: **a smooth, invented
light curve**. For a function whose purpose is an AAVSO report, that is the worst possible defect.

Every frame is now referred to the first through the existing, tested registration, and the
coordinates are carried along. If a frame cannot be registered, the search starts from the last
found position and says so. The same series afterwards: **14 of 20**. The measured drift appears
in the log and in the result.

**A second defect in the same module.** The comparison stars' fluxes were appended *during* the
loop and the loop broke on the first failure — the lists ended up with different lengths, and the
condition for the scatter (equal lengths) was never satisfied on real data. It then reported "not
determinable (only one comparison star)" although three were given: a wrong reason for a number
that should have existed. It now reads **0.1388 mag** — the honest measurement precision the
docstring promises.

Measured against drift strength (synthetic series, 200×200 px): 0 px r=0.97 · 10 px r=0.98 ·
30 px r=0.99 · 60 px r=0.59 (beyond which the comparison stars leave the frame).

### The pre-flight detects two targets in one folder

The same silent fault that spoiled the training series hits the user too: frames of two objects in
one directory go into the same stack, and those of the second target drop out as "not alignable" —
without anyone learning they existed. The pre-flight watched camera and filter, but not pointing.

The spread of pointings is now in the report, and beyond one degree it is a critical finding.
Verified on a real folder: **8.99 degrees** detected and reported before the computation starts. A
dithered series of a single target shows 0.00 degrees and triggers nothing.

### Series are separated by pointing direction

While building the scene bank, one series stood out by losing 76% of its frames as "not
alignable", while nine others lost none. The cause was in the header: **RA/DEC jump from
(202.47 | 47.19) to (210.74 | 54.29)**, about 11 degrees. The folder `whirl` holds frames of
**five different targets**, some on the same night with the same exposure time. Without the
pointing in the key they ended up in one series — and the second target's frames were discarded.
They are not bad frames; they show something else.

Grouping now also uses the pointing, and does so **by angular distance rather than by grid**. A
grid of `round(ra / 0.5)` cuts a field in two exactly when it sits on a cell boundary — which
happened: RA 210.75 and 210.80 landed in cells 421 and 422, turning 84 frames of one target into
55 and 29. Distance is computed as a true angular separation, with the cosine of declination and
across the zero point.

Tolerance 0.5 degrees: dithering and tracking errors move by arcminutes, a mosaic panel or a new
target by degrees. If RA/DEC is missing from the header, grouping works as before and the log
says so.

Measured on the `whirl` folder: instead of six series with heavy loss, now **eleven clean series
holding 634 frames**; the split fields are whole again (55 + 29 → 94, 110 + 30 → 140).

### Live stacking: 4 of 10 frames, and 231 messages for 10 files

Found in a real live run (IC 417, 10 Seestar frames, fed in as they would arrive at night). Two
defects that together made the whole mode useless:

**Alignment could only translate.** The live stacker used `_estimate_star_shift`. The Seestar is
alt-azimuth — after four frames it rejected every further one. Worse: at small rotation angles
that method does not return "cannot do it" at all, but a **wrong translation** (measured on an 8°
rotation: 3.8 / 6.3 px). It does not reject the frame, it registers it wrongly, and the stack gets
doubled stars without anything announcing itself.

**Rejected frames were retried forever.** The watch mode remembered only *successful* frames. A
frame that can never be aligned was therefore recomputed every two seconds — 231 identical log
messages for ten files. `hinzufuegen` now distinguishes three cases: accepted, permanently
rejected, and "try again later" for a file still being written. Only the last is retried.

The same run after the fix: **10 of 10 frames in the stack, not a single retry message.**

### Star shape is measured on the stack, not on a sub

The measurement report took FWHM and roundness from a single frame, because the tested analysis
needs a file path. That produced wrong advice: across six real Seestar series the roundness of the
subs was 1.63 to 1.66, that of the finished stack **1.26 to 1.37**. The rule threshold is 1.6 — so
the rule set recommended `--astro-synthstar`, a measure that makes photometry unusable, in **four
of six cases**, for images with no distorted stars. Registration averages the per-frame distortion
away; the stack is the right thing to measure. It is briefly written to a temporary file for that.

Re-measured on IC 417: roundness 1.65 (sub) against 1.40 (stack), and the false recommendation is
gone.

### Two defects in header-based calibration detection

Finding calibration frames through the FITS header solves a real problem: anyone keeping their
darks loose among the lights, or naming the folder "Kalibrierung 2026-09", silently got an
uncalibrated integration. Two defects made this path unusable.

**It crashed on its first hit.** `_autodetect_calibration` returns two shapes: a folder path from
the name search, or a **file list** from the header search. The message afterwards called
`os.path.basename(val)` for both — with a list, the entire run died with
`expected str, bytes or os.PathLike object, not list`. Since the header search only engages when
the name search found nothing, that crash was the only possible outcome of a hit: **the path was
never once exercised.**

**It picked up foreign calibration frames.** The search covers the parent folder, recursively —
choosing `D:\astro\M31` searches all of `D:\astro` with every other target, camera and exposure
time. Hits went into the list unchecked, and the run then died in
`calibration_metadata.validate` with "calibration does not match the series" — instead of simply
continuing without calibration. Exactly that happened during development: test files in the
parent folder crashed an entirely unrelated test.

Now only calibration frames matching **these** lights are used: same camera, same sensor size,
for darks the same exposure time (±0.5 s), for flats the same filter. If nothing matches, the log
says so and the run proceeds without. A dark of the wrong length is the most treacherous kind — it
subtracts the wrong dark current, and you cannot see it in the finished image.

### Critical pre-flight findings appear in the interface

A critical finding used to live in the log only. Anyone with two cameras in one folder should not
have to discover that after twenty minutes of computation, in a text they do not read — it now
appears as a red bar under the image while the run is still going. Without a button: two cameras
are separated by separating the frames, not by a switch.

### Pre-flight: what the headers already say need not be computed

The rule set judges the finished stack. For part of its findings that is too late: that there are
only four frames, that two cameras sit in one folder, or that Ha and L were mixed, is in the FITS
headers. Learning it after twenty minutes of computation is an avoidable disappointment.

`core/vorpruefung.py` reads headers only before stacking — not a single image, seconds instead of
minutes — and states the count, camera, filter, exposure, temperature span and nights up front.
With very many frames it samples evenly; the total count stays correct.

Two findings matter more than the rest, because they go wrong **silently**:

- **Several cameras in one series** (critical). Different sensors have different pixel scales and
  therefore differently wide stars. The stack runs through, the result looks like an image, and
  the stars are mush — nothing about it announces itself.
- **Alt-azimuth mount with `--astro-align shift`.** The Seestar rotates its field over the night;
  see the measurement above. This is only reported when translation-only alignment is explicitly
  selected — on the default (`rotate`) everything is fine.

Verified on real data: "5 frames, 2 minutes total · Seestar S30 · IRCUT · 30 s · 14.6 to 18.3
degrees · 2025-12-26 to 2025-12-27" plus two findings, all before the first image was read.

### Stage 4: the local AI is found, not bundled

ForgePix ships **no** language model. The program is about 30 MB; a usable small model is 300 to
900 MB, ten to thirty times that. The majority who never type a free-text wish would pay for it
too. A model is something you **offer**.

New is the **"Find local AI"** button. Ollama, llama.cpp (`llama-server`), LM Studio and vLLM all
speak the same OpenAI-compatible language and listen on known ports — `core/lokales_modell.py`
finds them and fills in address and model. Anyone who installed one of them for entirely
different reasons has nothing to configure. If Ollama is installed but not running (the most
common case), it is started. If no model is present, ForgePix **asks** before downloading one.

Nothing is downloaded on its own — not at startup, not while searching, not as a silent fallback.
A program that fetches several hundred megabytes because it would be convenient is a program you
stop trusting. Two tests check exactly that.

What is *not* claimed: that a 1.5B model does the job well. That is unmeasured. The advisor
validates every suggestion against its catalogue anyway — a weak model cannot break anything, it
can only fail to contribute.

### Side finding: the `subprocess` encoding check looked at one line only

The test that finds `text=True` without `encoding=` was a line-based search. It reported a
correct multi-line call as a violation — and would conversely have missed a genuinely absent
parameter when `text=True` ended a line. It now inspects the call itself through the syntax tree,
with a counter-check against a real violation.

### The denoiser, measured at full resolution

The four bundled ONNX models are marked experimental and are not enabled on any default path.
For the denoiser there are now numbers from real runs ([docs/KI_MODELLE.md](docs/KI_MODELLE.md))
— on two targets, at full resolution, with no scaling:

| Strength | Noise (noisy image) | Noise (deep stack) | Star flux |
|---|---|---|---|
| 0.3 | −16.0% | −10.7% | +0.05 to +0.16% |
| 0.5 | −25.7% | −17.7% | +0.09 to +0.26% |
| 1.0 | −43.0% | −32.1% | +0.17 to +0.52% |

Star flux stays within 0.6% — the model invents no brightness. The price is the faintest stars:
on the noisy image, full strength lost 13 of 118 detected stars; on the deep stack, none.
Recommended 0.3 to 0.5; never full strength before photometry.

Why this had to be re-measured: an earlier verdict on the sharpening model was wrong because the
test image had been scaled down to 35%. The models work on 256×256 tiles and are trained on stars
of a certain width — a downscaled image pushes them outside that range. **Measuring a model
outside its working range produces a number that means nothing and still reads like a finding.**

### Field rotation: 98% of the Seestar frames were silently discarded

Both training modules aligned frames with `_estimate_star_shift` — **translation only, no
rotation**. The Seestar S30 sits on an alt-azimuth mount, so its field rotates over the night.
Measured on a real series (IC 434, 224 subs): up to **−27.6° of rotation** relative to the first
frame.

The result looked like success. The log said "239 subs -> 24 tiles"; the progress log recorded
next to it that 234 of them had been dropped. Across the first 17 series: Seestar series kept 2
to 27% of their frames, the tracked ASI series 90 to 100%.

And the frames that were kept were not fine — they were smeared. Measured on 40 subs:

| | translation only | with rotation |
|---|---|---|
| frames used | 18 of 40 | **40 of 40** |
| background noise | 0.000166 | **0.000118** (−29%) |
| FWHM | 4.63 px | **2.63 px** (−43%) |
| eccentricity | 2.31 | **1.32** |

Both modules now use `_estimate_star_transform_robust` (triangle matching, which needs no
translation assumption). **The processing pipeline was never affected**: it defaults to
`--astro-align rotate` and correctly falls back to the same method.

### Scene bank: tiles are written immediately

The build collected every tile in memory and wrote only at the end. After 17 of 71 series the run
held 5.2 GB — all 71 would have been over 20 GB, and a crash in series 70 would have cost
everything, because not a single `.npy` was on disk until then. Now one shard is written per
series and assembled at the end through a memory map; never more than one shard is in memory.

### The advice becomes clickable — and one piece of it was wrong

After a run, a bar below the image shows what ForgePix measured on the finished stack and what
follows from it — in words, not as switches. A button applies the settings. It does **not**
restart automatically: the change should be visible before starting a run that takes minutes to
hours. Whatever the button cannot set is listed as a raw switch in the text instead of quietly
disappearing.

This surfaced a real defect: the most frequently triggered rule recommended
`--astro-bg-extract` — **that option does not exist**, it is called `--bg-extract`. Anyone
following the advice got an argparse error instead of an image. The advice read perfectly
plausible, with a measured justification and all. A test now checks every switch a rule can emit
against the pipeline's `--help`; the counter-check with an invented switch makes it fail.

### Measurement report and rule set: measure first, then advise

After every astro run the **linear** stack is measured — before any stretch, because afterwards
the median, the noise and the channel ratios would be distorted and the report worthless.
Measured are image dimensions and clipped pixels, sky median, noise and brightness gradient,
star count, FWHM and roundness, channel ratios, signal-to-noise ratio, equipment from the FITS
header, and the series. The report goes to the log and to `messbericht.json` in the output
folder.

A **rule set** runs on those numbers and turns them into advice: reason, action, and the
concrete switch. Deliberately a rule set and not a model — the same numbers always give the same
advice, and every rule is a test. Two properties matter more than the individual thresholds: on
clean data it stays largely silent (on a real M27 stack it reports exactly one item), and
**missing measurements trigger no rule** — a rule that fires on a missing value invents a
finding out of a non-measurement.

Verified on 5 real Seestar subs: 4 of 5 used, complete report, three pieces of advice, suggestion
`--astro-synthstar --bg-extract`.

**The camera is detected from the header** (`INSTRUME`). Without a camera key there would be no
colour verdict, and in beginner mode nobody types in a camera by hand. On ambiguity the key stays
empty: `ASI294MC` (IMX294, 4.63 µm) and `ASI294MM` (IMX492, 2.315 µm) differ by one letter and by
a factor of two in pixel size — a misdetected sensor would be an invented finding that reads like
a measurement. The report states whether the key was detected or supplied.

### Training material from the user's own nights

- **Noise2Noise pairs** (`core/trainingspaare.py`): two independently noisy exposures of the same
  scene suffice for learning to denoise; a clean target is not required (Lehtinen et al., 2018).
  Grouping is by camera, exposure time, night and folder — **not** by object name, because the
  same galaxy appears as `M51`, `whirl` and `Whirlpool Galaxy` in the archive. Mixed exposure
  times are never paired: then the signal, not just the noise, would differ, and the network would
  learn to rescale brightness instead of denoising. Frames that cannot be aligned are dropped
  rather than paired askew. On real M27 frames: noise ratio 0.99 for `n2n`, 1.36 for `tief`.
- **Star synthesis with an exact mask** (`core/sternsynthese.py`): stars with known position,
  known brightness and known profile placed into a real background. The mask therefore comes from
  the construction and not from a detector — a mask produced by the project's own star finder
  could only teach a model to imitate that same star finder, faults included.
- **Scene bank** (`training/prepare_scenes_eigene.py`): builds tiles from the whole raw archive,
  resumable via a progress log. Series containing more than one camera are skipped, the manifest
  lists the cameras individually, and `--kamera` narrows the run. Truncated FITS files are sorted
  out: astropy pads the missing part with zeros — the file reads fine, has the right shape, and is
  still half empty.

### Further fixes

- **FITS files are no longer asked for EXIF.** `exifread` answered with
  "File format not recognized." straight to the console; stacking five subs put that line in the
  log five times and it read like an error. FITS has its own header and no EXIF. Not cosmetic: a
  log full of meaningless messages stops being read, and then the message that does mean something
  goes unnoticed too.
- **Calibration frames are found via the FITS header**, not only via folder names.
- **PixelMath can address colour channels**: `blau(x)`, `gruen(x)`, `rot(x)`, `rgb(b,g,r)`,
  `grau(x)`. Indexing and imports remain rejected.
- **The RAW developer no longer hangs**; the camera is visible in beginner mode.
- **Live view during the run**, showing the stars used for registration.
- Green cast in the previews, an ineffective palette selection and the unused own solver fixed.
- The test suite did not run locally at all: a `MagicMock` on a QObject class caused an access
  violation.

### Live stacking: correctness and recovery

- Reject outliers with separate channel weights, preserving neutral colours.
- Stop/SIGINT exports the result; temporarily unreadable frames are retried.
- Incoming files must keep a stable size and modification time throughout the settling interval.
- Checkpoints preserve processing options and are replaced atomically. Legacy checkpoints without a format version are rebuilt from the original frames, which must remain available.
- Share core dependencies across installation, CI and packages; include SciPy for mosaic optimisation while keeping basic cropping independent of it.
- Run regression tests on Windows, macOS and Linux; require a packaged CLI smoke test before publishing native artifacts.

### Live stacking, measurement photometry, a local Gaia catalogue — and a sourced PixInsight comparison

**Incremental live stacking** (`--live`, together with `--watch`). The previous watch mode
re-stacks the entire set for EVERY new frame: at the 200th sub it reads 200 files although
exactly one changed. Running sums are carried forward instead. Measured on real subs: **deviation
from stacking at the end 0.077 % of the image range, SNR 62.90 against 62.94**, and for a result
after every frame 2.8 s instead of 7.5 s (12 subs — the gap widens because re-stacking grows
quadratically: *n* against *n(n+1)/2* read operations). The state is saved after every sub; a
crash at three in the morning does not cost half the night. Three decisions are argued in the
code: outlier rejection only from 5 frames on (before that the running statistics are too thin),
the weight per PIXEL rather than per frame (a sub with a satellite trail should only drop out
along the trail), and a frame that cannot be aligned does NOT go into the stack unshifted — it
would double the stars.

**Measurement photometry** (`--photometrie`, `core/photometrie.py`). Aperture photometry with an
annulus background, differential against several comparison stars: variable stars, eclipses,
exoplanet transits. Checked against a known truth (40 frames over 6 h, 3 h period, 0.35 mag
amplitude, plus a transparency variation and a drifting field):

| | residual |
|---|---|
| differential against three comparison stars | **0.058 mag** |
| the same series measured raw | 0.189 mag |

The factor of 3.3 *is* the reason for the method — transparency hits every star equally and drops
out. The period came out at 2.95 h against 3.00 h. Three places where nothing is glossed over: a
**dead time axis** is detected (the test TIFFs carried no `DATE-OBS` and all shared one write
second — the light curve looked entirely normal and the period search returned 24.00 h instead of
3.00 h), **blown stars** give a systematically too-small flux and are kept out of the report file,
and **without a catalogue reference** the values are instrumental — stated in the AAVSO header AND
in the notes field of every line. No interface: choosing target and comparison stars is an expert
decision, and saying so honestly beats an interface that guesses.

**Local Gaia catalogue** (`core/gaia_lokal.py`, `--gaia-feld-laden`, PCC backend `lokal`). Colour
calibration without internet. The Gaia catalogue is **not** bundled — terabytes and its own terms
of use; instead you fetch the regions of sky you photograph once while online. Measured on
300 000 stars: **query 0.2 ms instead of 22 ms** (about 100×), file size 22 bytes per star. No
HEALPix, and for a stated reason: it would require `healpy` or `astropy_healpix` and brings
nothing at this size — declination bands with 1/cos-scaled cells do the same job. If the local
catalogue does not cover a field, the process stops cleanly instead of guessing a channel scaling
from ten stars that would look measured.
*Honest limitation:* plate solving still needs a solver; Siril and ASTAP solve offline, the
Astrometry.net route does not.

**The test found exactly the kind of defect that otherwise never surfaces:** the cell width was
computed from the declination of the INDIVIDUAL STAR rather than from its band. Two stars in the
same band therefore had different grids, and at declination 78° **six out of 21 stars went
missing** without anything failing. On top of that, the right-ascension span was computed at the
pole-farthest rather than the pole-nearest point of the circle. Every test now checks against
brute-force search for exact equality, across eight fields including the pole, the
right-ascension origin and a large radius.

**PixInsight comparison, process by process** ([docs/PIXINSIGHT.md](docs/PIXINSIGHT.md)). The
previous attempt produced a list from an aborted agent whose eleven downloaded pages were all 404
error pages — an unsourced claim. This time from the **source code**: the PixInsight Class
Library is open and every process sits there as a `…Process.cpp`. Four public mirrors enumerated,
union **91 processes**, each backed by a file. The official documentation still answers with HTTP
403 — that is stated in the document too, as is the fact that the closed modules (Deconvolution,
TGVDenoise, SCNR, StarMask, StarAlignment …) do not appear there and are therefore marked *from
knowledge*.
The three real gaps, named plainly: **PixelMath**, **general mask logic** (the building blocks
exist but only the astro steps are wired to them) and **device control**.

### Star shapes, comets, mixed exposures and a mask system

**Re-rendering star shapes** (`--astro-synthstar`). Coma at the edges, sensor tilt and tracking
errors distort the STARS while the nebulosity barely shows it. That cannot be undone by
calculation — but the stars can be put back: measure them, remove them, write them back as round
Moffat profiles carrying the same flux. On real data (M27, ASI294MC Pro, 300 s, artificial 7 px
tracking error): **distortion 0.790 → 0.388 at a total flux of 1.0000**, nebulosity untouched.
The same frame without the tracking error measures 0.420 — the result lands at the level of an
image that never had the fault. Moffat rather than Gauss, because seeing gives real stars wider
wings; Gaussian stars look like pasted-on dots.
*Honest limit, stated in the help text too:* the star shape is invented. What was a line on the
sensor becomes a round dot — unusable for photometry and astrometry.

**Comet stacking on the nucleus** (`--astro-komet`). A comet moves against the stars between
frames; aligned on the stars it becomes a streak — the very object the night outside was spent
on. Siril and most others require **clicking** the nucleus in two frames. Here the program finds
it itself: subtract the median of the star-aligned frames, look for the brightest *extended* blob
in the residual (the minimum area rules out noise spikes — a comet is diffuse), and fit a robust
straight line through the positions. Checked against a known trajectory: **nucleus found in 12 of
12 frames, residual to the line 0.33 px, largest error 1.30 px, peak brightness of the nucleus up
by a factor of 3.75.** The time axis comes from `DATE-OBS` where available — cloud breaks make the
spacing uneven. If the timestamp is missing, that is reported rather than silently using the frame
index.

**Mixed exposure times.** The obvious part is the level; the important part is outlier rejection:
without exposure information, sigma clipping compares a 60 s sub with a 300 s sub and treats the
short one as an outlier — it spends its rejection budget on the short subs and lets real artefacts
through. Measured (12 subs, a satellite in one short sub):

| | SNR | satellite residual |
|---|---|---|
| sigma without exposures | 87.0 | 0.0423 |
| sigma with exposures | 66.4 | 0.0161 |
| sigma with exposures + weighting | **85.8** | **0.0161** |

Scaling *alone* therefore costs signal-to-noise — the scaled-up short subs bring their noise with
them. That is why the pipeline switches SNR weighting on by itself once mixed exposures are
detected, rather than letting the user end up in the worse half. Uniform exposures leave the
result bit-for-bit unchanged.

*Built, measured and removed again:* DeepSkyStacker's "Entropy Weighted Average". A satellite
trail carries the highest local variance of anything in the frame and therefore receives the
highest weight. On the same series the trail then stood at **0.845 against a sky of 0.036** (sigma
with exposures: 0.013 against 0.010, i.e. essentially gone), and the sky variance rose by a factor
of **414**. The method reliably promotes exactly the artefacts that are supposed to be rejected.
The reasoning stays in the code and a test keeps the method from coming back.

**Mask system** (`core/masken.py`, `--astro-hintergrund-entrauschen`, `--astro-nebelkontrast`).
This is what really separates a fixed tool chain from PixInsight: there, every step can be applied
only where it belongs. Denoise into the background, local contrast into the nebulosity. On real
data (10 subs of M27, stacked, stretched):

| | sky noise | star peak |
|---|---|---|
| untreated | 0.0252 | 0.948 |
| denoise without mask | 0.0155 | 0.919 |
| denoise **with** mask | 0.0161 | **0.938** |
| local contrast without mask | 0.0640 | — |
| local contrast **with** mask | **0.0255** | — |

The mask costs almost nothing in effect and prevents the damage. *Honestly:* local contrast does
not help M27 even masked (0.0406 → 0.0343 inside the nebulosity) — CLAHE compresses more there
than it brings out. In this case the mask only limits the damage.

**Three defects this measuring exposed:**
- **Star detection used `cv2.subtract`**, which clips negative values to 0. That flattens half the
  noise distribution, the MAD collapses to 0 and the threshold falls back to its floor of 3/255.
  On a real sub: **MAD 0.000 instead of 10.378, threshold 3.0 instead of 51.9, 39.9 % of pixels
  flagged as star candidates instead of 4.0 %.** Invisible on linear subs, devastating on
  stretched ones.
- **Every blob from ONE pixel upwards counted as a star** (`area < 1` excluded nothing). With a
  minimum area of 4: 165 → 70 blobs linear, 8313 → 2079 stretched.
- **`synthstar` ran on the stretched image.** There the star mask covered 65 %, re-rendering cost
  27 % of the total flux and halved the sky. It now runs on the LINEAR data (mask 0.13 %, total
  flux 1.0000) **and** carries an emergency brake: above 10 % mask coverage the image is left
  alone.

*Side finding, fixed along the way:* an unknown stacking method fell **silently** into the sigma
branch. Through the library interface a typo would have quietly computed something other than
what was asked for.

### Siril and PixInsight counterparts — four small tools and two post-processing steps

**`--astro-stretch-mode ddp` — Digital Development (Okano).** The curve `y = x/(x+k)` with the
sky level `k` as its inflection point: weak signal is lifted hard, bright areas are compressed so
stars do not turn into white blobs. The honest comparison is not against the original but against
a stretch that **blows out just as much** — at 135 versus 134 blown pixels, DDP delivers **2.2x
the nebula contrast** of a gamma curve (0.18 versus 0.083). A gamma curve could not reach that
contrast at all: it peaked at 0.098 and fell again afterwards. Optionally with the unsharp mask
that belongs to the original (`--astro-ddp-schaerfe`).

**`--astro-unpurple` — purple fringing around bright stars.** Optics focus blue and red in a
different plane than green, which leaves a magenta halo. The give-away is that **both** channels
sit above green — something that essentially does not occur in real astronomical objects. That is
what the correction tests for, instead of simply damping magenta: the magenta share drops from
0.0020 to 0.0002 while a red Hα nebula in the same frame stays **unchanged to five decimal
places**. Mistaking Hα for a colour defect would have been the most expensive possible error
here.

**`--dark-skalieren` — rescale a master dark to a different exposure time/temperature.**
The trap is in the physics: dark current grows linearly with time (and doubles about every 6 °C),
but the **bias pedestal does not**. Multiplying the dark scales the pedestal along with it —
measured error 0.020, whereas `bias + (dark − bias) · factor` hits the truth **exactly**. Without
a bias frame the pedestal is estimated from the 1st percentile, which on a realistic dark (most
pixels with almost no dark current plus a tail of hot pixels) is still **35x closer** than naive
doubling (0.0006 versus 0.020). The limit is documented and pinned down by a test: with dark
current uniform across the sensor the estimate misses, and only a real bias frame helps.
When the exposure times of lights and darks do not match, the pipeline now **warns** even without
this switch — but only rescales when explicitly told to, because for the IMX294 (ASI294MC Pro)
the manufacturer explicitly advises against it.

**`astro.linear_match()` — put one image on the linear scale of another.** For two nights, two
filters, two sessions at different levels. Robust fit with iterative outlier rejection so the
line follows the background and the nebula rather than a few bright stars: mean deviation
0.130 → 0.0005, and with outliers present the robust variant is 27x more accurate than the plain
one (0.0005 versus 0.0144).

**Local contrast and edge-preserving denoise** (counterparts to the PixInsight processes
`LocalHistogramEqualization` and `TGVDenoise`). Both building blocks already existed but were
unreachable: CLAHE sat in `hdr.py` (at 0 in every preset there), the TV step only *inside*
deconvolution against ringing. Both now act on **luminance only** — otherwise the channels tilt
against each other and colour blotches appear.
- **An OpenCV trap found along the way:** `cv2.createCLAHE` **ignores `clipLimit` for 16-bit
  input**. The limit is computed as `clipLimit × tile area / histogram size`; with 65536 bins that
  falls below 1 and rounds to zero — so no clipping happens at all, just full histogram
  equalisation with the noise pulled up. Measured, `clipLimit` 1, 2, 4 and 8 produced
  **bit-identical** results (std 13337.7 for all four), versus 6.5 against 16.2 in 8-bit. Now
  luminance is equalised in 8-bit and applied as a *ratio* at full precision. On a real result
  (NGC7380): local contrast 0.183 → 0.194 / 0.209 / 0.241 / 0.274 — properly graded, where every
  step used to be identical.
- **TV denoise:** noise 0.1084 → 0.0960 (−11 %) at only −5 % local contrast, so it removes more
  noise than detail.

In the interface, purple fringing and dark rescaling live under "Advanced"; the image style sets
purple fringing along with it (off for "Natural", full for "Emphasise stars" — emphasising stars
is exactly when the fringe shows most). 17 new tests (272 → 289, all green).

### Astro pass on real data — stretching, filter knowledge, equipment
Everything below was measured on Alfred's own frames (ASI294MC Pro, 120 s, gain 121, −10 °C,
SVBONY SV220 7 nm dual-band — without darks and flats, which do not exist for this camera).

**The core finding: stars too bright and nebula too weak are THE SAME problem.**
The white point of a stretch is always set by the brightest pixels — and those are stars. The
nebula signal sat only 6 % above the sky; after normalising to the 99.9 % quantile (= a star),
the nebula was left at 3.5 % of the value range.
- **Starless stretch** (`--astro-starless-stretch`): remove the stars, stretch the nebula (which
  now sets the white point itself), bring the stars back **linearly**. Measured: nebula
  0.513 → 0.628, blown pixels 0.573 % → 0.041 %.
  Important: the star layer must **not** be stretched with the same curve — the first attempt did
  exactly that and cancelled the benefit (5.0 % of pixels above 0.8, practically as without it).
- **Colour-preserving stretch** (`--astro-color-stretch`): only the brightness runs through the
  curve, the channel ratios stay. A per-channel stretch desaturates heavily because the strongest
  channel runs towards white and everything converges to grey — saturation fell from 0.257 to
  0.075, and the stretch's own saturation control recovered only 0.108 even at 2.0.
  Colour-preserving: **saturation 0.510, cyan share 39 % → 55 %** at the same nebula brightness.

**Further fixes:**
- **Background extraction could not remove coloured gradients.** It estimated ONE greyscale
  surface and subtracted it from all three channels alike. On real dual-band data that made the
  red channel **twice as bad** (11.6 % → 24.0 %), because red sits much lower than blue. Now
  per channel: all below 0.2 %.
- **The gradient only appeared during stretching.** Both linear exports were completely flat
  (0.0 %), the finished JPG had 35.6 %. The existing correction ran only in the broadband branch —
  in the dual-band path nothing happened after the stretch. Now for both, and after a
  colour-preserving stretch by **division** instead of subtraction (the residual is multiplicative
  there): 47.4 % → 3.0 %.
- **Star desaturation drained the colour from the whole image.** The fixed 13×13 halo dilation
  merged into a blanket in star-rich fields: 1.3 % real star cores → 33 % mask → 65 % affected
  area, and saturation fell from 0.472 to 0.257. Now capped: 0.460, with stars still neutralised.
- **`winsor` barely clipped outliers.** It used the thresholds from the first, uncleaned pass — an
  outlier inflates the spread itself and ends up inside its own threshold. On the stack 16.7 % of
  a cosmic hit survived, nearly as much as a plain mean (19.6 %). With iterative refinement: 0.46 %.

**New features:**
- **Filter knowledge** (`core/filters.py`, `--filter`): 20 entries with the emission lines they
  pass, bandwidth and an unmixing starting value. Documented manufacturer figures — SVBONY SV220
  7 nm, Optolong L-eXtreme 7 nm / L-Ultimate 3 nm, Antlia ALP-T 3/5 nm, ZWO Duo-Band
  Hα 15 nm / OIII 35 nm. Detected from the FITS `FILTER` field, brand names included. Plus the
  honest statement: an SHO palette from dual-band data is synthetic, because SII was never measured.
- **Equipment maths** (`core/equipment.py`): image scale from focal length, pixel size and
  corrector — and from that the decision ForgePix used to make blind. Well sampled is 2–3 px per
  star FWHM; below that drizzle helps, above it binning. The seeing is not estimated but measured.
  Reducers/flatteners/barlows, telescope and camera presets, and all of it **user-editable** (an
  own entry with the same key replaces the preset).
- **Dither detection**: the condition under which drizzle helps at all. Previously only mentioned
  in comments.
- **Row banding** (`--astro-banding`): sensor readout offset that dark/flat/bias do not remove.
  Measured factor 4–12 reduction, the real gradient preserved.
- **Recolour blown star cores** (`--astro-unclip-stars`): recover the colour from the intact
  wings. 12 of 16 colourless cores → 0, colour error −82 %, brightness unchanged.
- **Shrink stars** (`--astro-star-reduce`), **best sub as registration reference**, **second merge
  and slabs as retouching brush sources** (`--alt-merge`, `--slabs`).

**Interface:** the astro tools are wired up — but as **one plain-language choice** (true to nature ·
emphasise nebula · emphasise stars · clean up sensor defects), not a wall of sliders. The
individual values appear only under "Advanced". If an external tool is missing, a button opens its
download page.

**What was NOT shipped although tried** — each failed on measurement:
a glow master from the median of the unregistered subs (removed 99 % of the glow but ate the
nebula: 2.2 % left), a higher ghosting threshold (blinded the detector for small ghosts), a
star-free normalisation (65 % of the image blew out), automatic slabbing (measurably pointless —
flat 59.6 versus slabs 58.9–59.1 against a target of 60.0), and framing modes (the edges were
already clean, edge noise identical to the centre).

**Honest limit:** in the 14 subs examined, Hα sits at SNR 0.75 and OIII at 0.72 — both below 1, the
signal is weaker than the noise. Real OIII regions exist, but they drown. More colour needs more
exposure time, not more computation. And without darks/flats the residual glow and vignetting stay
uncalibrated — no post-processing can replace them.

### New features — from the comparison with Zerene, Helicon and Siril
- **Best sub as the registration reference** instead of the middle one. The reference determines
  what every frame is fitted to; sub grading only removed outliers so far, not mediocrity. The
  data (FWHM, eccentricity, star count) was already being measured.
  Measured: ±0 % with comparable subs, **7 % tighter stars** when the middle sub is weak
  (48 instead of 85 stars, eccentricity 1.14 — still passing the grading).
- **Row banding removal** (`--astro-banding`). Sensor readout offset that dark/flat/bias do NOT
  remove: it differs per shot and does not average out in the stack either.
  Measured against known ground truth: banding reduced by a **factor of 4–12**, the real
  gradient preserved (left/right 0.0801/0.1510 → 0.0800/0.1508). Column banding too.
- **A second merge as a brush source** (`--alt-merge`). The standard move in Zerene/Helicon: the
  depth map keeps colours and smooth areas clean, the pyramid picks up detail in hair and
  bristles — take one as the base and paint in the strengths of the other. Computed during the
  stack, not when the dialog opens: one merge takes a measured 30 s at 24 MP × 16 frames, which
  would freeze the interface.
- **Slabbing** (`--slabs N`): partial merges over groups of neighbouring shots, also as brush
  sources ("Group 2 (shots 04-06)"). The final result deliberately stays unchanged — measurements
  show grouping brings no benefit to the automatic merge (flat 59.6, tree merge 58.7, slabs of
  3/4/6: 59.0/58.9/59.1 against a target of 60.0). The value is in the painting, not the merging.

### Fixed
- **Retouching sources only covered the start of the focus series.** The FIRST 16 frames were
  loaded — in a 150-frame series those all sit in the frontmost focus plane, so nothing in the
  rear half of the subject could be painted over. Now spread evenly across the series, at
  unchanged memory cost.

### Quality pass — measured against synthetic ground truth, not estimated
- **The stack score rated gapped focus series BETTER than complete ones.** Measured on a
  focus series built from a known sharp original: 9 gap-free frames scored 85/100 at 144 % of
  the original sharpness, 3 gapped frames scored 92/100 at only 45 %. Cause: the gap penalty
  was a flat −8 while ghosting cost −15 — yet a focus gap is the only one of those defects
  that cannot be fixed afterwards. Now proportional to the missing coverage
  (`focus_analysis.focus_gap_penalty`), and the text says what to do about it.
  After the fix: 85 vs 67 — correct ordering.
- **The ghosting heuristic asserted motion where there was none.** The measured ranges
  overlap: a completely static focus series reaches 0.00–0.81 % ghost area depending on the
  degree of defocus, a series with real motion 0.56–2.67 %. An area threshold cannot separate
  those (an attempt with a higher threshold blinded the detector for small ghosts and was
  discarded). Sensitivity is therefore unchanged, but the finding now states a possibility
  rather than a diagnosis and points at the ghost map; the penalty drops from 15 to 8. The
  measurements are recorded as a comment in the code.
- **`winsor` barely clipped outliers at all.** It used the thresholds from the first,
  uncleaned pass — but an outlier inflates the spread itself and thus ends up inside its own
  threshold. Worked through for 9× 0.06 + 1× 1.00: hi=0.859, result 133 % too bright. On a
  real stack 16.7 % of a cosmic hit survived — nearly as much as a plain mean (19.6 %).
  `winsor` now uses the same iterative threshold refinement as `sigma`: 0.46 % left (36×).

### Windows portability pass — ForgePix was practically unusable on Windows
ForgePix was built on a Mac, where paths and the console are UTF-8. On Windows the locale
code page applies (cp1252 on German systems). Every finding below was reproduced, fixed and
re-verified — none of it was inferred from reading the code.

**Images were never loaded / results silently lost:**
- **`cv2.imread` returned `None` for EVERY non-ASCII path** — even a German `Blüte_01.jpg`
  or a user folder `C:\Users\Jürgen\`. The pipeline ran with zero images and still reported
  success.
- **`cv2.imwrite` returned `True` but wrote NO file** when the target path contained an
  umlaut. ForgePix said "done" and the finished stack was gone. The most dangerous finding.
- Fix: `constants.imread`/`imwrite` read and write the bytes themselves
  (`np.fromfile`/`imdecode` and `imencode`/`tofile`); OpenCV only decodes. The originals'
  `None`/`False` semantics are preserved. 75 call sites migrated.

**The pipeline crashed on its own log output:**
- The code contains 1134 characters cp1252 cannot encode (`→` 378×, `─` 462×, `σ`, `α` …).
  Every `print` of those raised `UnicodeEncodeError` and aborted the run. Measured: `--help`
  crashed; the HDR run died on its first log line with exit code 1.
- Fix: `constants.force_utf8_stdio()` in both entry points; the GUI child process also gets
  `PYTHONIOENCODING=utf-8` (which also covers the PyInstaller binary). `constants.log_print()`
  replaces `log=print` as the default in 62 engine signatures — a log line must never abort a
  running computation.
- 15 `subprocess` calls decoded the UTF-8 output of Siril/GraXpert/exiftool with the locale
  code page (`Frühling→` arrived as `FrÃ¼hlingâ†'`) → `encoding="utf-8"` set.

**External tools were never found on Windows:**
- All four finders knew macOS paths only (`/Applications`, `/usr/local/bin`). Evidence:
  Siril 1.4.2 sat in `C:\Program Files\Siril\bin\siril-cli.exe` and `find_siril()` returned
  `None`. Windows installers typically do not add themselves to PATH.
- New: `siril_engine._windows_cands()` (Program Files, Program Files (x86),
  `%LOCALAPPDATA%\Programs`, `%ProgramData%`) for Siril, GraXpert, StarNet++ (including the
  v2.5 names) and Cosmic Clarity. Nothing changes on macOS/Linux.
- `graxpert_engine.find_cli()` had a SECOND, divergent candidate list and now delegates to
  `tools_engine.find_graxpert()` — maintaining one of them only fixed half the code.

**Being honest with the user:**
- **A run that produced nothing exited with code 0** → the GUI showed a green "Done ✓" and
  announced "Stack finished 🎉" although every frame had been culled and nothing was written.
  Now exit code 1; `--no-stack` remains an intentional success. Batch mode counts the stacks
  actually produced ("3/5" instead of "5").
- **A missing astropy produced a 20-line traceback wall.** `constants.require_astropy()` now
  states the cause, the fix (`pip install astropy`) and the reassurance (JPG/TIFF/PNG/RAW keep
  working). Four previously unguarded sites covered — including the GraXpert backend, which
  required astropy without that being documented anywhere.
- `constants.ForgePixFehler` separates expected, user-fixable errors (one plain-text line) from
  genuine program errors (full traceback for bug reports). Ctrl-C now ends with "Abgebrochen.".

**Tests:** new file `tests/test_windows_gaps.py` (16 tests). Two of the six failing tests were
test defects, not code defects: the i18n tests read UTF-8 sources without `encoding=`, and the
FITS tests reported the missing OPTIONAL astropy as a failure instead of skipping.
Before: 165 tests / 6 errors → now: 181 tests / 0 errors (6 skipped: optional deps).

## [1.27.1] – 2026-07-22
### Big cleanup/correctness pass — 4 review + 3 fix agents across the whole codebase
No new features; ~70 verified findings fixed (bugs > leaks > dead code > duplication).
All 165 tests green; GUI + pipeline verified together.

**Pipeline bugs (the silent, nasty kind):**
- **Real PCC/SPCC never ran on the default path:** a duplicate `_broadband` definition in
  `_astro_write` shadowed the Siril/Gaia path with the lite fallback — the whole three-tier
  chain (Siril SPCC → Gaia → lite) was only reachable with `--no-astro-stretch`. Fixed.
- **Bias master was accepted, reported — and never applied** (own engine). Now: without a dark,
  lights are calibrated with light−bias and the flat is bias-corrected; with a dark, no double
  subtraction.
- **Drizzle-lite only scaled the translation,** not the image content → frames sat unscaled in
  the 2× canvas. The full matrix is scaled now (matching the true-drizzle path).
- **FITS normalization used each frame's own maximum** (a hot pixel/satellite shifted whole-sub
  brightness) → fixed scale via one shared helper (`siril_engine.fits_scale01`) for
  astro/Siril/GraXpert.
- **Wavelet focus stacking had zero effect on color images** (the fusion was discarded) and
  clipped 16-bit to 255 → luma transfer + dtype-correct clipping.
- **Mosaic exposure compensation was a no-op** (applied to a discarded copy) → works now.
- **Highlight reconstruction** desaturated partially clipped pixels instead of filling them from
  intact channels (`.any` → `.all`).
- Double sharpening in `--auto`, dedup culling compared against already-removed frames, median
  stack ignored local normalization, `align_mode`/`detector` were no-op parameters (wired now,
  incl. triangle matching as fallback), star counting: nebula blobs ate the budget, one corrupt
  image aborted the whole analysis, lucky: top-N frames counted twice + ~5 GB RAM spike, HDR was
  missing from three GUI mode checks.

**GUI:**
- GraXpert/StarNet/starless ran **synchronously on the GUI thread** (beachball for up to 30 min)
  → now a background thread with live log.
- API keys were echoed in clear text into the log → masked. SSH password no longer visible in
  the process list via `sshpass -p` (now `sshpass -e`).
- Hard-coded `/tmp` (all previews broken on Windows) → `tempfile.gettempdir()`; Windows Explorer
  `/select` fixed; garbled umlauts in the live log (UTF-8 chunk buffering); extra sessions stuck
  to every astro run until app restart; preview/thumbnail cache is actually used now; Ctrl+5 +
  shortcut help for HDR.
- ~30 hard-coded dialog strings wrapped in `tr()` + 32 new English translations.

**Cleanup:**
- Dead code removed (ShineStacker relics, unused engine finders, `fast_denoise`, `refine_mask`);
  duplicates consolidated: `to_uint8()`/`luma()` (Rec. 709 instead of a 601/709 mix!) in
  `constants.py`, `write_tiff16`/`read_fits_bgr`/`find_siril` in `siril_engine`,
  `app_settings()`/`save_image()`/`_is_makro()` in the GUI.
- External tools: stale-output trap (an old run passed as the result) + return-code checks;
  temp-dir leaks (Siril bridge, SPCC) with try/finally; Cosmic Clarity no longer wipes foreign
  files from input/output; exiftool as ONE batch call instead of a process per file.
- Honesty fix: **AutoBGE/Statistical_Stretch** removed from the Siril bridge — advertised in
  1.27.0 but never callable from the app (only AberrationRemover is wired).

**Second round (the previously deferred rebuilds):**
- **One clarity implementation:** preview (GUI) and final pipeline used two different "clarity"
  algorithms → same slider value, different result. Now the multi-scale, halo-safe equalizer
  everywhere; verified: preview ≡ final result (max deviation 1/255 = quantization).
- **One decode instead of three:** the tile sharpness matrix is computed inside `analyze` —
  the blur filter and focus-coverage check no longer re-decode the series (identical culling
  verified on a synthetic series).
- **Astro stacking IO:** registered 16-bit TIFFs are read **row-wise** via memmap during
  median/linear-fit stacking (before: every file fully decoded per band — 100 frames × 20 bands
  = 2000 full reads); normalization median + SNR sigma in ONE pre-pass (was two); result
  verified bit-identical.
- **Registration: ~120× faster offset voting** (KD-tree instead of the O(n²) Python loop,
  30/30 test cases identical to the old semantics; fallback without scipy included).
- **Machine-readable status markers:** the pipeline now emits `PHASE:`/`RESULT:`/`RATIONALE:`
  (like the proven `PREVIEW:`) — the GUI's status line, result detection and "why?" panel no
  longer depend on German log phrasing (the old keyword matching remains as fallback for older
  pipeline versions).

## [1.27.0] – 2026-06-28
### Siril Python bridge, AI super-resolution, optional remote GPU — all local-first
- **Siril Python bridge** (`core/siril_pyscript.py`): runs Siril's bundled Python scripts **headless**
  (load → pyscript → save). Wired: **AberrationRemover** (AI star-shape correction, optional before
  StarNet), **AutoBGE** (background), **Statistical_Stretch**. SCUNet/DeepSNR are GUI-only → honestly
  not headless.
- **AI super-resolution** (`--upscale`, `core/superres.py`): Real-ESRGAN 2× (BSD-3, ONNX) via
  onnxruntime (CoreML/CUDA/CPU) — fully local, no external app, across modules. Graceful if
  onnxruntime/model missing. Sharpness 20→134, no artifacts.
- **GraXpert: optional remote GPU host** (e.g. DGX Spark) via `FORGEPIX_GRAXPERT_REMOTE` — only when
  configured; default and fallback are ALWAYS local (not everyone has a Spark).
- **Cosmic Clarity sharpening** slightly milder (less plastic, from VLLM feedback).
- Honest open item: GraXpert CUDA on the Spark ARM needs an onnxruntime-gpu build (pip is CPU-only);
  the local Mac path (CoreML) is the fast default.

## [1.26.0] – 2026-06-27
### Pro AI-tool chain (StarNet → GraXpert → Cosmic Clarity), correct order, robustness
External AI tools fully wired as optional backends (ForgePix stays MIT — tools are called, not bundled).
Core rule: **enhancement filters NEVER touch the stars.**
- **Starless workflow reordered:** stretch → **StarNet** (remove stars → untouched star layer) →
  **GraXpert** (background + AI denoise) → **Cosmic Clarity** (AI sharpening, free BlurXTerminator
  alternative, MIT) — all three on the STARLESS nebula only — → nebula boost → untouched stars back.
  Background pulled color-neutral (no blue/green cast). VLLM on real IC5146: **grade 1–2**.
- **GraXpert** now runs on GPU (CoreML/CUDA) and does background extraction **+** denoising by default;
  selectable astro backend (`--astro-bg-backend graxpert`).
- **Cosmic Clarity** newly integrated (`core/cosmicclarity_engine.py`, AppleSilicon CLI/MPS) + GUI path.
- **Siril** engine now also uses `subsky` (background) + `rmgreen` (SCNR), not just stacking.
- **Panorama:** `--no-autocrop` now applies here too (mosaic always cropped before).
- **Robustness:** 10 runs per module with varied settings — focus/panorama/HDR/long-exposure/astro 10/10,
  RAW 9/10 — no crashes, no black/miscolored results.

## [1.25.1] – 2026-06-27
### Verified on REAL footage (own captures) + objectively graded by a vision model — default-path bugs fixed
Every module tested on real own captures and the result graded by a vision model (instead of "by eye");
this surfaced several defects in the **default path** that are now fixed.
- **Astro – default output was BLACK:** `--astro-stretch` defaulted OFF, `color_balance` hard-clipped the
  sky to 0, and the default stretch (`asinh`) normalised to the bright stars. Now: stretch ON by default,
  neutral background pedestal, default **MTF**; asinh/ghs lift faint signal via a sky anchor (all three
  modes work). VLLM: black → **good (2-)**.
- **Astro – blue/green cast:** the aggressive stretch amplified tiny per-channel imbalances into a cast →
  exact background neutralisation before the stretch + SCNR/neutralisation after. Neutral background.
- **Astro – gradient removal** now rejects support points residually (vs a 2D trend) instead of globally.
- **HDR – fusion blue cast/flatness:** auto white balance + more bite (VLLM 4 → 2). Radiance path uses real
  EXIF exposure times + chroma denoise; local Durand tonemapping no longer overexposes.
- **Long exposure:** `suggest_mode` detects camera pan (phase correlation) and auto-aligns.
- **Panorama:** auto-crop to the largest interior rectangle (no black wedges; VLLM 4 → 1).
- **Focus stacking:** alignment borders are auto-cropped (`--no-autocrop` keeps the full frame).
- **GUI:** astro stretch default is now MTF (color-neutral), clearer labels.

## [1.25.0] – 2026-06-27
### Every remaining deep gap built — 6 parallel module agents + integration
The full `DEEP_GAPS.md` backlog implemented as real engine algorithms (one subagent per module, then
verification + fixes + CLI/GUI wiring). Pure OpenCV/NumPy/scipy. +55 tests (161 total, all green).
- **Focus:** focus-breathing correction (smoothed scale, `--focus-breathing`), cross-scale-consistent
  pyramid merge (`--focus-method pyramid-consistent`), edge-aware depth-map regularization
  (`--focus-regularize`), window-energy selector + sharpest-frame deghost.
- **Astro:** triangle/asterism star matching (rotation/mirror invariant), per-frame SNR weighting +
  iterative sigma (`--astro-weight`), regularized + deringing + tiled-PSF deconvolution
  (`--astro-deconv-regularize`), classic morphological star removal (`--astro-starless-classic`).
- **Lucky:** drizzle / super-resolution 1.5×/3× (`--lucky-drizzle`), iteratively-refined reference
  (`--lucky-refine`), adaptive alignment-point density (`--lucky-adaptive-ap`).
- **HDR / long exposure:** point-star stacking with field-rotation compensation (`--longexp-mode stars`),
  local Durand tonemapping (`--hdr-tonemap local`), gradient/adaptive + optical-flow deghosting
  (`--hdr-deghost-flow`), spatially-constrained sky mask.
- **Panorama:** own scipy bundle adjuster that self-calibrates lens distortion a/b/c, photometric
  vignette+exposure optimization, manual N-image control points, per-image include/exclude masks.
- **RAW:** real color management (camera matrix → Rec2020/ProPhoto/sRGB working space + Bradford),
  scene-referred filmic tonemapping (hue-preserving highlight rolloff), separated luma/chroma denoise
  (16-bit-faithful), parametric masks (by luminance/hue/saturation).
- Honestly not feasible: Jupiter derotation (ephemerides), AMaZE/RCD demosaic (GPL LibRaw build),
  the ML tools (BlurX/NoiseX/StarXTerminator). Panorama distortion BA and RAW color management are
  engine-ready; full pipeline-default wiring of color management is a follow-up.

## [1.24.0] – 2026-06-27
### Deep gap-closing — algorithm-level fixes from the pro-tool audit (`docs/DEEP_GAPS.md`)
A module-by-module **algorithm** audit (not feature checkboxes) found substantive gaps; the quick-wins:
- **Focus — ECC sub-pixel align was dead code:** `align_local.ecc_refine` (brightness-invariant) existed
  but was never called — the focus path only used ORB→affine, which is weak on defocused stack ends. Now
  wired as a refine stage (defocused-frame residual −39% in tests).
- **Astro — luminance noise reduction** (`--astro-denoise`): there was *no* luminance NR (only a chroma
  blur), so the stretch pulled up background noise. Multi-scale wavelet NR on the linear data (−42% bg noise
  on IC5146, nebula preserved).
- **Astro — RBF background extraction** (DBE/GraXpert principle): the old lowpass blur followed extended
  nebula and ate it; now a thin-plate-spline surface through robust sky samples (nebula samples sigma-clipped
  out). Gradient residual 0.0000 vs 0.0035.
- **Lucky — quality metric + robust patch combine:** brightness-normalized, pre-blurred sharpness score
  (was noise²-driven); per-AP **sigma-clip** + correlation-confidence rejection (one bad match no longer
  pulls the point). Plus the earlier **feature-homography auto-align** that de-streaks panning captures.
- **Panorama — `WAVE_CORRECT_AUTO`** instead of hardwired HORIZ (a real bug that warped multi-row/grid mosaics).
- **RAW — dehaze + capture sharpening:** dark-channel-prior dehaze and RL capture-sharpening (recovers real
  resolution, not just edge contrast) as editor sliders — the RL engine previously lived only in the astro path.
- **Long exposure — hotpixel-robust `bright`:** normalize to the 99.95th percentile, not max (one hot pixel
  no longer darkens the whole frame).
- `docs/DEEP_GAPS.md` documents every gap honestly, incl. the big ones left as separate projects (RAW color
  management, lucky drizzle, panorama distortion/photometric BA, true star-point field-rotation stacking, ML tools).
- +5 tests (106 total, green).

## [1.23.0] – 2026-06-27
### Closing the last comparison gaps — deconvolution, sky-mask, lucky fix, control points
The remaining 🟡/❌ items from the pro-tool scorecard, built and tested:
- **Astro — deconvolution** (`--astro-deconv`): Richardson-Lucy with a PSF estimated from the stars,
  applied to the linear master, with soft star-protection against ringing. The one missing astro
  *technique* — verified on IC5146 (tighter stars, no overshoot).
- **Long exposure — automatic sky mask** (`--longexp-freeze-auto`): separates sky (moving stars) from
  the static foreground via temporal pixel variance, instead of a fixed height split (Sequator-style).
- **Focus — paint-from-frame retouch:** the retouch editor already painted from a chosen source frame;
  the fallback now aligns those frames to the result on-the-fly, so it works without the layered file.
- **Lucky imaging — the real fix:** the MAP stack was over-smoothed because it never sharpened. Now it
  wavelet-sharpens inside `lucky_stack_map` (AutoStakkert/RegiStax principle: stack averages noise,
  sharpening restores resolution) and stacks fewer frames per point. On realistic noise, MAP+sharpen now
  **beats the single best frame** (validated against synthetic-seeing ground truth). *(Honest: needs a real
  telescope capture — static target + seeing — to shine; a panning flythrough isn't a lucky scenario.)*
- **RAW — local-contrast equalizer:** the "Clarity" slider now uses a multi-scale (halo-arm) local
  contrast equalizer (darktable/RawTherapee module) instead of a single-radius unsharp.
- **Panorama — manual control points:** `mosaic.stitch_from_points` + a `ControlPointDialog` (Tools menu)
  to stitch two tiles by hand when auto-stitch fails (homography from ≥4 user point pairs, feathered blend).
  First version for a pair; the full N-image Hugin optimizer remains a larger project.
- +6 engine tests (104 total, green).

## [1.22.1] – 2026-06-27
### Astrometry.net online plate-solving for PCC (bring-your-own key)
- The Gaia PCC path can now blind-solve via the **nova.astrometry.net online API** when no Siril/local
  solver is available — solver order is **Siril → Astrometry.net → ASTAP/solve-field**.
- **Your own API key**, supplied at runtime — **never hardcoded or committed**: GUI field under
  *Setup → External tools* (password‑masked, stored only in local app settings), `--astrometry-key`, or
  the `ASTROMETRY_API_KEY` env var. Uploads the luminance, polls the job, downloads the WCS (with the
  required `Referer` header), then runs the Gaia DR3 match as usual.

## [1.22.0] – 2026-06-27
### Real photometric color calibration (PCC/SPCC) with a three-tier fallback
PCC was upgraded from the star-based lite version to **real catalog photometry** (`core/photometric.py`),
with graceful degradation so it never hard-fails:
1. **Siril SPCC** (preferred): drives an installed Siril headless — plate-solve + Spectrophotometric
   Color Calibration against the **Gaia DR3** catalog. No extra Python deps.
2. **Own Gaia path** (MIT): plate-solve (reuses Siril's solver, or ASTAP / astrometry.net) →
   Gaia DR3 cone search via `astroquery` → match catalog stars to image stars via WCS → per-channel fit.
3. **PCC-lite** (always available): star-based neutral white balance from the image itself — no catalog,
   no network.
- `--astro-pcc-backend {auto,siril,gaia,lite}`, `--astro-oscsensor`, `--astro-narrowband`; GUI combo +
  sensor field + narrowband toggle; verified on real IC5146 subs (plate-solve + WCS confirmed; the catalog
  query needs network/Gaia access, which the sandbox blocked — the chain degrades to lite there).
- Note: AI/LLMs are deliberately **not** used for the photometry — PCC is a measurement (star colors vs
  catalog), not a judgement.
- `astroquery`/`scipy`/`lensfunpy` documented as optional deps. +4 tests (97 total, green).

## [1.21.0] – 2026-06-27
### Pro-tool gap-closing wave — every remaining 🟡/❌ scorecard item built in
Closes the last partials and open items from the pro-tool comparison (Helicon/Zerene, Siril/PixInsight/APP,
Photomatix/Lightroom, Sequator/StarStaX, Hugin/PTGui, RawTherapee/darktable). Pure OpenCV/NumPy(/scipy).
- **GraXpert/StarNet now run automatically:** fixed the LZW-TIFF bug (cv2 writes LZW by default, which
  GraXpert/StarNet's `tifffile` can't read) — inputs are rewritten uncompressed transparently, so the
  starless/gradient steps just work.
- **Astro — full GHS stretch** (`--astro-stretch-mode ghs`, `--astro-ghs-d/-b/-sp`): fully parametric
  Generalised Hyperbolic Stretch (intensity D, character b, symmetry point SP), built by numerical
  integration → guaranteed monotonic, maps [0,1]→[0,1].
- **Astro — linear-fit clipping** (`--astro-method linearfit`): PixInsight-style per-pixel line fit +
  residual rejection — better than sigma-clipping with few subs.
- **Astro — TPS local registration** (`--astro-tps`): thin-plate-spline against residual field
  distortion (wide-angle/refractor field curvature) → round stars across the whole field.
- **Astro — true drizzle** (`--astro-drizzle-true`, `--astro-pixfrac`): real variable-pixel linear
  reconstruction (inverse point-kernel with pixfrac, flux+weight accumulation) → resolution recovery
  from dithered subs, not just upscaling.
- **Astro — photometric color calibration** (`--astro-pcc`): star-based neutral white balance from many
  unsaturated stars (PCC-lite, no online catalog needed).
- **HDR — radiance-map tonemapping** (`--hdr-method radiance`, `--hdr-tonemap reinhard|mantiuk|drago`):
  Debevec radiance map + tonemapping as a dramatic alternative to Exposure Fusion.
- **Long exposure — sigma-clipping** (`--longexp-sigma`) and **freeze foreground** (`--longexp-freeze`,
  Sequator-style: sky long-exposed, ground sharp from a single frame).
- **Focus — Helicon-style Radius/Smoothing** (`--focus-radius`, `--focus-smoothing`) for depthmap/average,
  and **halo retouch** (`--focus-method halofix`): dual-output — PMax sharpness clamped to the per-pixel
  source envelope → sharpness without halo over/undershoot.
- **RAW — lens corrections** (`--lens-auto` via lensfun if installed, else `--lens-vignette/-distortion/-ca`)
  and AMaZE demosaic attempt with graceful fallback.
- All wired into CLI + GUI + i18n; +9 engine tests (93 total, green).

## [1.20.0] – 2026-07-13
### Pro-tool parity wave — every module upgraded (researched against Helicon/Zerene, AutoStakkert/PSS, Siril/PixInsight, Photomatix/Sequator/Hugin, RawTherapee/darktable)
The recurring cross-cutting insight — **local (non-rigid) alignment** — plus the highest-impact
technique from each pro tool, implemented in pure OpenCV/NumPy. See `docs/ROADMAP.md`.
- **Local alignment foundation (`core/align_local.py`):** ECC sub-pixel refine (brightness-invariant)
  + capped dense optical-flow warp — shared building block.
- **Lucky imaging — real multi-point (MAP):** alignment-point grid, per-region best-frame selection +
  sub-pixel local shift, seamless Hann blend (`lucky_stack_map`). Always also saves the sharpest single
  frame. (Honest: on featureless/low-res discs the single frame can still win; MAP shines on detailed
  Moon/planet targets.)
- **Wavelet sharpening (`core/wavelet.py`):** à-trous multi-scale boost + denoise (RegiStax-style),
  colour-faithful. Shared by lucky/astro/editor.
- **Astro:** local normalization before rejection (`--astro-local-norm`, against gradients/multi-session)
  + MTF/histogram stretch (`--astro-stretch-mode mtf`, PixInsight AutoSTF-style, reversible).
- **HDR:** deghosting (`--hdr-deghost`, motion-masked reference fusion — no more ghosted leaves/people).
- **Long exposure:** comet mode + star-trail gap-fill (`--longexp-gapfill`).
- **Panorama:** explicit `cv2.detail` pipeline (projection, exposure compensation, GraphCut seams,
  MultiBand blending) replacing the black-box stitcher, with fallback.
- **RAW editor (`core/develop.py`):** highlight reconstruction (`--raw-highlights`), demosaic choice
  (`--raw-demosaic`), tone curves (PCHIP), NLM denoise, local-adjustment masks.
- **Focus stacking:** Method A (weighted average) + wavelet merge with consistency vote + colour
  reassignment (`--focus-method average|wavelet`).
- All wired into CLI + GUI, bilingual, +13 tests (83 total green).

## [1.19.3] – 2026-07-12
### Focus map reads better (only colour the sharp areas)
- The focus-origin map used to show colourful **random noise** in **flat/out-of-focus areas**
  (e.g. bokeh background) — there is no real "sharpest" frame there. Such areas are now left
  **neutral grey** (confidence from the absolute tile sharpness); only areas with real **sharp
  edges/detail** get coloured. The subject's shape is readable at a glance.
  (`focus_analysis.focus_map(mask_flat=True)`, on by default)

## [1.19.2] – 2026-07-11
### Camera-Raw editor everywhere + HDR classified correctly
- **"Edit" (Camera Raw) now works everywhere:** always enabled, and with no run result it opens a
  file dialog for **any image — including RAW** (developed faithfully). HDR results land in the
  `stack/` folder like everything else, so they are directly editable.
- **HDR mode classified correctly:** `is_hdr` is no longer mistaken for "macro" — the focus map and
  retouch tools (both for focus stacking) no longer appear in HDR mode.

## [1.19.1] – 2026-07-11
### HDR looks (presets against the flat fusion look)
- Exposure Fusion (Mertens) looks **flat** by nature — new **tone-look presets** add pop, faithfully
  (tones only, no invented content): `--hdr-look {neutral,natural,vivid,dramatic}` or the GUI "Look"
  selector in HDR mode. **Default = `natural`** (subtle contrast/pop) so HDRs no longer come out flat.
  `vivid` is stronger, `dramatic` adds strong local contrast (CLAHE, clouds/structure), `neutral`
  leaves the raw fusion result. Done in LAB space: black point, contrast S-curve (sigmoid), clarity
  (local contrast), saturation. (`hdr.apply_look`)

## [1.19.0] – 2026-07-10
### New — 📸 HDR module (Exposure Fusion) + more robust focus alignment
- **HDR from exposure brackets (`core/hdr.py`, mode "📸 HDR"/`--hdr`):** Merges AEB brackets
  (e.g. −1/0/+1 EV) via **Mertens Exposure Fusion** into a well-balanced image — highlights from the
  darker, shadows from the brighter frames, with no tonemapping artefacts and without needing exposure
  times. **Multiple brackets** in one folder are detected automatically (`--hdr-bracket` for a fixed
  group size) and merged individually. **Handheld brackets are feature-aligned (rigid) before fusion**
  → no ghosting. Made clear in the UI: HDR ≠ focus stacking.
- **Pairwise/sequential alignment (`--align-sequential`, GUI "Pairwise align"):** Aligns each frame to
  its **direct neighbour** (2→1, 3→2, …) and accumulates the transforms — instead of all to one global
  reference. Neighbouring frames are nearly identical → very robust estimate. For deep tripod series
  with a large focus range, it makes the difference between "holds" and "breaks".
- **Hierarchical tree merge (`--merge tree`, GUI "Tree merge"):** Merges pairwise (1+2, 3+4, …) and the
  results onward — often cleaner than merging everything flat at once with many frames.

## [1.18.8] – 2026-07-09
### Macro: moving subject + depth-map method
- **Moving subject (subject alignment):** New option "Moving subject (align on the subject)"
  (Alignment group) or `--moving-subject`. For subjects that drift slightly during the focus series
  (a flower in the wind, an insect), the photos are aligned **on the subject** instead of the whole
  frame; shots where the subject moved too far are **discarded** — preventing double edges. **Auto mode
  detects** moving subjects on its own (centroid drift of colour saturation) and switches on subject
  alignment with a plain-language beginner hint (tripod/windless). The confidence display no longer
  mistakes the (intentionally) shifted, blurred background zone for ghosting.
- **Depth-map merge (Helicon "DMap" style):** New "Merge method" selection or
  `--focus-method {pyramid,depthmap}`. `depthmap` picks the **sharpest photo** per pixel
  (power-weighted, hole-free) — strong on **hard depth edges** (insects, coins, circuit boards). The
  default remains the **Laplacian pyramid**, which is clearly sharper on fine/soft structures (flowers,
  fur) in tests; the method is labelled honestly so you can pick the right one per subject.

## [1.18.7] – 2026-07-08
### Starless workflow: nebula + stars adjustable live
- StarNet runs **once**, after which **nebula boost** and **star strength** can be tuned **instantly**
  via two sliders (Astro section: "Starless: nebula / stars") — the preview updates in ~30 ms without
  StarNet recomputing (the layers are cached). So you get stars subtler or stronger, nebula flatter or
  fuller — all visible in the preview. (To be clear: the final image of course contains the stars; only
  the separate `*_nebula` file is starless.)

## [1.18.6] – 2026-07-07
### Starless workflow: stronger, core-preserving nebula boost
- The nebula boost in the starless workflow now lifts **weak/medium nebula regions noticeably**
  (asinh lift), but leaves the **already-bright core unchanged** (core mask) — so e.g. the M42
  Trapezium core does not blow out further while the outer Hα wings show visibly more structure. Plus
  local contrast + gentle saturation.

## [1.18.5] – 2026-07-06
### New — ⭐ Starless workflow (StarNet++ integration)
Fully automated "pro path" for astro: **separate stars → enhance nebula (local contrast + gentle
saturation) → screen-blend the stars back cleanly** (`1−(1−nebula)·(1−stars)`). Before that, GraXpert
(gradient) runs on the linear image, then our palette/stretch. Pulls out far more nebula structure
without bloating stars. (`core/starless.py`.)
- **Mode-dependent, always explained:** In **beginner mode** "✨ Enhance" does the full workflow
  automatically (when StarNet is present). In **pro mode** "Enhance" stays lean (GraXpert only) and the
  full workflow lives under **Tools → Starless workflow**; individual steps (StarNet only / GraXpert
  only) are there too. Every step is explained in the log.
- **StarNet++ auto-detection** already extended in v1.18.4. **macOS note** (guide + when the tool is
  missing): unblock the unsigned StarNet binary once with `xattr -dr com.apple.quarantine <folder>`.

## [1.18.4] – 2026-07-05
### Astro: polish after feedback
- **Softer auto-stretch:** black point lowered from median+0.5·MAD to **0.25·MAD** and core protection
  earlier (from 80 % instead of 85 %). Shows **more of the faint outer nebula** without lifting the
  noise; the bright core stays protected (no further blowout). Stars unchanged.
- **Palettes renamed & reordered** (clearer, sensible default order):
  **HOO — true to nature (dual-band)** · **Bicolor — warm/natural** · **Foraxx — dynamic** ·
  **SHO Gold — synthetic Hubble look**.
### External tools
- **StarNet++ auto-detection extended:** now also searches `~/siril/starnet`, `~/Documents/starnet`,
  `~/StarNet` and the Siril app folder. (Note: macOS may quarantine the unsigned StarNet binary —
  `xattr -dr com.apple.quarantine <folder>` needed once.)
- **Siril now reads OSC in colour:** during conversion the CFA is **debayered automatically**
  (`-debayer`, when BAYERPAT is in the header) — previously the Siril path produced greyscale only.

## [1.18.3] – 2026-07-04
### Cleaned up (code)
- **Dead imports removed** (pyflakes): ~18 unused imports in main_window.py/components.py (incl.
  hashlib, subprocess, unused Qt classes, unused components re-imports), one unused variable (`peaks`)
  and an f-string without a placeholder. No behaviour change.
- README screenshots updated to the current v1.18.2 state (translated UI, collapsible astro).

## [1.18.2] – 2026-07-03
### UI cleaned up + style consolidated (stabilization)
- **Astro panel decluttered:** rarely used options (engine, bias, FITS, hot/cold pixel, drizzle,
  binning) now sit in a **collapsible "Advanced" section** (collapsed by default). Common settings
  (method, kappa, alignment, dark/flat, auto-calibration, filter, palette, sessions) stay directly
  visible. New reusable `CollapsibleSection`.
- **Layout bug fixed:** two astro elements were on the same grid row (overlapping) — separated.
- **Style consolidated:** recurring inline styles (green section headers, grey hints) replaced by
  central THEME rules (`QLabel#sectionHeader`, `QLabel#hint`) — fewer magic strings, more consistent
  look.
- No behaviour change, no new features.

## [1.18.1] – 2026-07-02
### Stabilization (translations + docs)
- **English UI was half German — fixed.** About 90 visible strings were not in `tr()` (incl. the
  **entire Edit/Retouch dialog** in components.py, where `tr` was not even imported) and appeared in
  German in the English UI. All wrapped + English translations added (en.json grew noticeably). DE
  stays unchanged (key = German text).
- **i18n test tightened:** new regression guard that detects raw German UI strings (in QLabel/
  QPushButton/QCheckBox/QGroupBox/setToolTip/setWindowTitle/setPlaceholderText/_row) not in `tr()` —
  so the gap doesn't come back.
- **Manual (DE):** the dual-band/narrowband block was wrongly in the **macro** chapter; now correctly
  in the **astro** section (as in the EN guide).
- No new features — a deliberate stabilization round.

## [1.18.0] – 2026-07-01
### Faster
- **Parallel registration:** the alignment loop now uses all cores (OpenCV releases the GIL) instead
  of running serially — much faster with many frames.
- **Switch palette instantly:** a dual-band palette change (HOO/SHO/Foraxx/Bicolor) recolours the
  finished 32-bit linear image **in milliseconds**, instead of restacking everything.

### Better (result)
- **Recover widely dithered frames:** frames that won't align to the reference are rescued via a
  **cluster bridge** (sub-reference → ORB bridge → chaining) — EACH recovered frame is verified (stars
  must fall cleanly onto the reference), otherwise it stays out. (In testing: 15 → 17 of 20 frames,
  without smearing.)
- **Auto-detect calibration:** dark/flat/bias subfolders are found in the capture folder (and above)
  and applied — removes amp glow/vignetting without manual work.
- **Binning (2×/3×):** combines pixels → higher SNR, rounder/smaller stars (good for oversampled data).
- **Combine multiple nights/sessions:** "➕ Another night/session" merges several capture folders of
  the same object into ONE stack (more integration = better result).

### Easier
- **Live preview:** during stacking (astro & macro/focus) ForgePix continuously shows an intermediate
  result instead of only at the end.

### CLI
- New: `--bin {1,2,3}`, `--also <folder…>` (additional sessions), `--no-auto-calib`.

### Tests
- +3 tests (binning, calibration auto-detect). 62 green.

## [1.17.0] – 2026-06-30
### New — one-click "✨ Enhance" (GraXpert integration)
- **Enhance button in the result bar (astro/long-exposure/hybrid):** sends the finished 32-bit linear
  image through **GraXpert** with ONE click — first gradient/background extraction, then AI denoising —
  and re-imports the result automatically. The usual post-stacking step, without switching tools.
  (`tools_engine.run_graxpert_enhance`.)
- **Friendly hint instead of an error when a tool is missing:** if GraXpert (or StarNet) is not
  installed, ForgePix explains in a dialog what the tool does and where to get it **for free**
  (graxpert.com / starnetastro.com), and offers to show the finished linear image in the file manager.
  Paths under **Setup → External tools** (or auto-detection). Also applies to the individual
  GraXpert/StarNet calls in the Tools menu.
- Note: RC-Astro (BlurXTerminator/StarX/NoiseX) are proprietary AI models and can't be reproduced —
  ForgePix integrates the free tools GraXpert/StarNet.

### Tests
- +2 tests for the tool integration (hint info, clean abort without GraXpert). 59 green.

## [1.16.19] – 2026-06-29
### Fixed (astro: cyan stars neutralized, colours calmer)
- **Stars glowed bright cyan/turquoise.** In narrowband, star colour is an artefact (a dual-band filter
  passes only Hα-red + OIII-cyan → turquoise star spheres). Star desaturation previously caught only the
  brightest cores (brightness gate too high) and left the coloured **glow/halo** standing. Now: lower
  gate (also medium-bright stars) **plus dilating the mask onto the star halos** → stars become
  neutral/white, the nebula keeps its colour.
- **Saturation default 1.1 → 1.05** (CLI/GUI/AI) — calmer, more natural colours.

## [1.16.18] – 2026-06-28
### Fixed (astro: real processing instead of "comic" — round stars, less noise)
Thorough diagnosis on real IC 5146 data (dual-band, ASI294MC Pro) uncovered and fixed two serious bugs:

- **Stars were teardrop-shaped (with a ghost) — registration bug.** `cv2.phaseCorrelate` locked onto
  the **fixed pattern** (hot pixels/amp glow) in astro frames and completely missed the stars that
  **drifted over the night** (residual up to ~27 px → smeared stars). Replaced with **star-based offset
  voting** (robust against hot pixels) + RANSAC fine alignment; ORB as a fallback for large dither
  jumps. Star detection switched from Otsu (found only ~5 stars) to a **noise-adaptive MAD threshold**
  (100–200 stars). Residual now **<1 px = round stars**. Frames that can't be aligned safely (e.g. far
  dithered, little overlap) are **skipped rather than averaged in smeared**.
- **Result far too garish/noisy — stretch defaults toned down.** Black point now sits at the **robust
  sky background** (median + 0.5·MAD) instead of a fixed 0.08 % → background goes dark, noise isn't
  lifted. **Chroma denoising** (smooth colour, keep luminance sharp) kills the colourful grain. Default
  stretch 14 → **6**, saturation 1.3 → **1.1**; AI suggestion capped too (strength ≤12, saturation
  ≤1.25). GUI slider defaults adjusted.

### Tests
- +2 registration regression tests (find drift despite a fixed hot-pixel pattern; MAD star detection).
  57 green.

## [1.16.17] – 2026-06-27
### Tests & docs (dual-band palettes caught up)
- **Tests for all palettes:** previously only HOO was test-covered. Now also **SHO** (Hα→gold),
  **Foraxx** (pure Hα stays red) and **Bicolor** (synthetic green present) — 55 tests green.
- **Manual (DE/EN) updated:** the astro section described HOO only. Now the **filter selection**
  (SVBony SV220 / L-eXtreme, auto-detection) and all **four palettes** (HOO · SHO · Foraxx · Bicolor)
  are documented.

## [1.16.16] – 2026-06-27
### Added (dual-band: Bicolor palette)
- **Fourth palette "Bicolor" (Cannistra technique):** the missing channel is **synthesized** from the
  two available narrowband channels (Hα, OIII) — here the **green** as G = max(OIII, 0.5·Hα). Result: a
  more natural, warmer amber/gold, **less magenta** and more neutral stars than pure HOO. Selection now:
  **HOO · SHO (gold) · SHO Foraxx · Bicolor** — GUI dropdown + CLI `--palette hoo|sho|foraxx|bicolor`.
  As always: SII stays out (only Hα+OIII present).

## [1.16.15] – 2026-06-26
### Added (dual-band: Foraxx palette)
- **Third palette "SHO Foraxx" (dynamic):** researched (thecoldestnights.com / Foraxx method) and
  built in — the green channel is mixed depending on Hα·OIII strength: G = f·Hα + (1−f)·OIII with
  f = (Hα·OIII)^(1−Hα·OIII). So **pure Hα → red, Hα+OIII mixed → gold, pure OIII → blue** (more nuanced
  than flat SHO; pure-Hα targets stay correctly red instead of forced gold). Selection now:
  **HOO · SHO (gold) · SHO Foraxx (dynamic)** — GUI dropdown + CLI `--palette hoo|sho|foraxx`. SII stays
  synthetic (no real SII in dual-band).

## [1.16.14] – 2026-06-26
### Added (dual-band palette: synthetic SHO)
- **SHO/Hubble palette from dual-band (faked SII):** new palette choice for dual-band — **HOO**
  (red+teal, data-true) or **SHO synthetic** (Hubble gold+blue). Since dual-band has **no real SII**,
  SII is **synthesized** from Hα (common narrowband practice): Red=SII(≈Hα), Green=0.8·Hα+0.2·OIII,
  Blue=OIII → Hα regions become gold, OIII blue. Clearly labelled "synthetic, not scientific". GUI
  palette dropdown + CLI `--palette hoo|sho`. Stars stay desaturated, nebula coloured.

## [1.16.13] – 2026-06-26
### Changed (astro: filter selectable)
- **Filter selection in the astro module** instead of a simple checkbox: dropdown **"No filter /
  broadband"** vs. **"Dual-band Ha+OIII (e.g. SVBony SV220, L-eXtreme)"**. Also auto-detected from the
  FITS header. Dual-band → HOO processing (red+teal), broadband → colour calibration+SCNR. The setting
  is remembered.

## [1.16.12] – 2026-06-26
### Added / changed (astro quality)
- **Star-based registration:** for "Translation + field rotation", real **star centres** are now
  detected and matched (RANSAC affine) instead of generic image features (ORB stays fallback) — more
  accurate alignment.
- **Star desaturation in HOO:** small, high-contrast points (stars = continuum) are pulled neutral → no
  more red/teal colour fringe (Bayer R/B offset + chromatic aberration); **extended nebulae keep their
  colour** (local-contrast mask, not just brightness).
- Together with the clean Hα/OIII separation: red nebulae, neutral background, neutral stars.

## [1.16.11] – 2026-06-26
### Changed (dual-band: cleaner line separation)
- **HOO now separates Hα and OIII cleanly into two signals:** Hα from the **red** channel, OIII from
  the **blue** channel (instead of `max(G,B)` — green is most Hα-contaminated on OSC). Plus per-channel
  background subtraction + **slight linear unmixing** (Hα −= k·OIII, OIII −= k·Hα) against residual
  crosstalk. Result: purer red/teal, neutral background — clearly two tones.

## [1.16.10] – 2026-06-26
### Added (dual-band colour — HOO)
- **Dual-band is now processed as HOO:** for dual-band/narrowband (Ha+OIII) the lines are **separated**
  — Hα (red, red channel) and OIII (teal, green+blue) — **normalized individually** (so the often
  weaker OIII becomes visible) and recombined (Red=Hα, Green+Blue=OIII). Result: red Hα nebulae **and**
  teal OIII regions instead of red-dominated; stars get natural (teal/white) colours, neutral
  background. Applies automatically in dual-band mode (switch or header detection). +1 test (52).
### Note
- Hα-dominated targets (e.g. IC 5146 Cocoon) stay mostly red — that's astrophysically correct (little
  OIII). Teal shows clearly on OIII-rich targets (Cirrus, planetary nebulae).
- Star shape: rotate alignment makes stars round; a residual offset remains due to registration (a
  star-based registration as a future step would sharpen them further).

## [1.16.9] – 2026-06-26
### Added
- **Mask brush in the editor (local brightness/clarity):** in addition to the auto mask, the adjustment
  can now be **painted by hand** — **+ Add** (applies there) or **− Protect** (removes it there), soft
  edge, adjustable brush size, "Clear mask". Starts from the auto mask (if active), otherwise empty.
  Works for **astro & macro**. **Keys:** B brush on/off · A/S Add/Protect · [ ] brush size · Backspace
  clear mask. +1 test (51).

## [1.16.8] – 2026-06-26
### Changed (cleanup — project structure)
- **Engine modules moved to `core/`:** the project root now contains only the launcher
  `focus_stack_gui.py` (+ `ui/`, `core/`, `assets/`, `docs/`, `lang/`, `tests/`) instead of 13 loose
  `.py` files — clearer, less overwhelming. No behaviour change: the engine
  (astro/stacker/focus_*/longexp/mosaic/parallel/siril/tools/constants/i18n) lives in `core/`, included
  by path (`--paths core` in the build, hidden-imports unchanged). i18n still finds `lang/` (source +
  bundle), `SCRIPT` points to `core/`. 50 tests green, app + pipeline + i18n verified in source mode.

## [1.16.7] – 2026-06-26
### Added
- **Auto mask in the editor (local brightness, no painting):** new option "🎯 Auto mask: brighten only
  the subject" — exposure/clarity/levels act only on the **midtones** (nebula/subject) while the
  **bright core/stars and dark background stay protected** (soft luminance mask). Works for **astro AND
  macro**, one click — ideal for beginners. +1 test (50).
- **Dual-band filter also auto-detected:** if the filter name is in the FITS header
  (Dual/Duo/Extreme/Enhance/OIII/SHO/HOO …), green removal is switched off automatically (OIII stays).
  Otherwise the manual switch applies. So: detected WHEN in the metadata — otherwise adjustable.

## [1.16.6] – 2026-06-26
### Fixed/added (dual-band correctness)
- **Green removal no longer forced — new option "Dual-band/narrowband filter (Ha+OIII)":** with a
  dual-band filter, green is real **OIII signal** (partly lands in the green channel on OSC sensors);
  automatic SCNR green removal would have destroyed it (→ "red only"). With the switch on, NO green
  removal is done, OIII (teal) is preserved. Without a filter/broadband, SCNR stays active (removes
  green cast + green hot pixels). CLI: `--dualband`. Persisted, +i18n.
  Note: for serious dual-band/narrowband processing (HOO/SHO palette), the **linear 32-bit/FITS export
  → PixInsight/Siril/GraXpert** is the right path — that stays untouched.

## [1.16.5] – 2026-06-26
### Fixed (astro colour)
- **Green cast removed (SCNR):** the astro preview clamps green to the average of red/blue — in deep
  sky, green is practically never real signal (comes from OSC Bayer/light pollution). Also removes green
  hot-pixel/star speckles. Subtractive/faithful, runs BEFORE stretching. +1 test (49). (Residuals like
  faint amp glow/satellite trails need dark frames — calibration.)

## [1.16.4] – 2026-06-26
### Fixed (astro quality — found during the verification run)
- **Default alignment was `shift` (translation only):** on real datasets with field rotation this led
  to **elongated, colour-split stars** and a flat image (shown on IC 5146 / ASI294). The default is now
  **`rotate` (translation + field rotation)** — also corrects rotated fields and works equally for pure
  tracking. Stars become round.
- **Hot/cold pixel correction on by default:** removes the coloured single-pixel dots (Bayer/sensor hot
  pixels) that were previously visible as colour speckle.
- Astro screenshot = real IC 5146 (Cocoon Nebula) with round stars.

## [1.16.3] – 2026-06-26
### Fixed (CI)
- **tests.yml:** `psdtags` was missing from the CI dependencies → the new layered-TIFF regression test
  broke in GitHub Actions (green locally). psdtags added; the test also skips cleanly if psdtags is
  missing. CI green again.

## [1.16.2] – 2026-06-26 — Beta stabilization
### Fixed (found during the verification run)
- **Photoshop layers preserved during EXIF copy:** the built-in EXIF copy rewrote TIFFs and would have
  **flattened a layered TIFF** (losing Photoshop ImageSourceData). Such files are now detected (tag
  37724) and skipped when writing EXIF — layers are preserved. Regression test added (48 tests).
### Changed (docs)
- **README EXIF bullet clarified** (DE/EN): "EXIF/provenance is copied where possible — JPEG with EXIF,
  TIFF with core provenance, full TIFF metadata optionally via exiftool" instead of a blanket "EXIF is
  preserved".
### Verified (real data, locally on macOS)
- Macro stack (JPG series) + ghost map · export JPG/16-bit TIFF/Photoshop layered TIFF + EXIF copy ·
  Seestar FITS M 42 (GRBG, field rotation, colour) · ASI294MC FITS IC 5146 (RGGB auto-detect,
  translation, colour) · Sony ARW development (16-bit + EXIF) · streamed ghost map. AI path end-to-end
  via Spark (Qwen3.6-27B). Open: native Win/macOS launch tests (CI build only); star colour fringing on
  OSC = polish.

## [1.16.1] – 2026-06-26
### Added (astro processing: adjustable + AI)
- **Three astro sliders for the preview image — auto (AI) or manual:** **brightness** (5–30),
  **saturation** (1.0–1.6) and **colour calibration** (0–1). Default = "Processing automatic
  (AI / standard)": the AI now also detects the **colour cast** and suggests the colour calibration (in
  addition to brightness/saturation). Uncheck → set everything yourself (GUI sliders or CLI
  `--astro-bright/--astro-saturation/--astro-color`). Values are remembered.
- `astro.color_balance(strength)` is now **blendable** (0 = off … 1 = full). Affects the preview JPG
  only; linear exports stay faithful.
- +1 test (47). Folder note: build artefacts are already excluded via `.gitignore`.

## [1.16.0] – 2026-06-26
### Added / changed (astro colour & quality)
- **Debayering of OSC FITS:** colour cameras (Seestar, ZWO ASI …) deliver Bayer raw data as 2D FITS —
  previously read as greyscale (grey result). Now debayered → **real colour**.
- **Bayer pattern auto-detection:** `BAYERPAT` is read from the header; if missing, the pattern is
  **detected automatically** (tries all 4, picks the one with the fewest colour artefacts). Verified:
  GRBG (Seestar) and RGGB (ASI294MC) correctly detected from the raw data.
- **Colour calibration for the preview image:** neutralize the background per channel + balance stars
  neutral → against the red cast of OSC/LP filters, real nebula colours (blue reflection, red Ha). The
  linear exports (16/32-bit, FITS) stay faithful for GraXpert/StarNet/PixInsight.
- **Highlight/core protection when stretching:** bright areas are stretched more gently (the core stays
  structured instead of a white blob) + a slight colour boost.
- **AI suggests brightening for the finished astro image** (strength/saturation/core protection), with
  the explicit instruction NOT to brighten the core further — only the faint signal.
- +3 tests (46 total). Real M 42 stack (Seestar, field rotation, Spark AI) as 03_astro.png.

## [1.15.1] – 2026-06-26
### Fixed (critical)
- **Result display crashed:** since the modularization (v1.10.1), `ui/result_view.py` was missing the
  `IMG_EXTS` import — `_find_result`/`_show_result` threw a `NameError` after **every** run, and the
  result wasn't shown. Import added. A new regression test covers the entire display path; a pyflakes
  scan confirms: no further missing imports.
### Changed
- **Real astro screenshot:** `03_astro.png` now shows a real ForgePix stack of **M 42 (Orion)** from 49
  Seestar subs (field rotation + sigma rejection), incl. AI sub rating.

## [1.15.0] – 2026-06-26
### Added
- **EXIF in 16-bit TIFF too — without exiftool:** TIFF outputs now get core provenance (camera/model/
  date as baseline tags + a readable summary with focal length/aperture/ISO/exposure in the image
  description) embedded via `tifffile` — **pixel-identical** (read/write via tifffile, no BGR/RGB swap).
  The full per-tag EXIF sub-IFD remains the exiftool bonus (automatically preferred when present).
- **Ghost map also for large/streamed stacks:** new memory-friendly `disagreement_map_streamed()`
  (loads ONE frame at a time, online variance via Welford, downscaled + aligned). So the ghost map/AI
  retouch hint is now available in the RAM-friendly large-stack path too (previously unavailable there).
- +2 tests (42 total).

## [1.14.3] – 2026-06-26
### Added (self-contained)
- **EXIF copy without exiftool — bundled:** camera/lens/focal length/aperture/ISO/exposure are now
  **built-in** transferred onto the **JPEG outputs** (via `piexif`; source JPEG/TIFF directly or RAW via
  the core fields). So the installer needs **no** extra install for EXIF copy. exiftool is still
  **preferred** automatically when present, and remains the bonus for full metadata on 16-bit TIFF.
- `piexif` as a dependency (requirements + CI + installer bundle). +1 test (40 total).

## [1.14.2] – 2026-06-26
### Added / changed
- **EXIF reading without exiftool:** focal length/aperture/ISO/exposure (for the DOF calculator, AI
  context, module detection) are now read **built-in** via `ExifRead` (pure Python, JPEG **and** RAW) —
  exiftool is **no longer** needed for this. exiftool remains needed only to **transfer** the full
  metadata onto the output files (documented clearly). exiftool is still preferred when present;
  otherwise the fallback kicks in automatically.
- `ExifRead` as a dependency (requirements + CI + installer bundle). +2 tests (39 total).
### Repo
- GitHub topics set: focus-stacking, astrophotography, computational-photography and more (the repo
  description already correctly reads "ForgePix (Beta) …").

## [1.14.1] – 2026-06-26
### Changed (honesty/claim check + Beta)
- **Claim check of the docs:** dependencies clearly marked — **EXIF copy/"read from photo" need
  `exiftool`** (otherwise skipped), **FITS** needs `astropy` (optional, included in the installer).
  Photoshop layered TIFF and FITS were really verified (written + read back). GraXpert/StarNet++/Siril
  stay clearly described as optional + auto-detection + file fallback.
- **Privacy note** about the AI now consistent: in **Setup** (already there), **README** and **both
  guides** — only preview frames, sharpness profile, EXIF key facts, optionally the focus/ghost map and
  your wish go to the AI; **no** original files, **no** location data. A local server = nothing leaves
  the machine.
- **Beta marking:** README lead + "Beta" in the "About" dialog. Positioning: "automatic focus stacking
  and computational photography for macro, astro and long-exposure series — locally usable, AI
  optional".

## [1.14.0] – 2026-06-26
### Added (AI hints, optional)
- **Ghost map to the AI:** after stacking, the post-stack AI (polish) optionally gets the **ghost map**
  and names concrete **retouch spots** ("where is ghosting?"). The map is generated internally for this,
  even without `--ghost-map`. Appears as "AI retouch hint" in the log; without an AI server nothing
  happens.
- **Astro sub selection in plain language:** for astro the AI (if a server is present) summarizes in
  1–3 sentences **which subs are dropped and why** (clouds/guiding/FWHM/trails) — purely text-based,
  data-frugal. New pure function `astro_quality.subs_summary_text()`.
- +2 tests (37 total).

## [1.13.0] – 2026-06-26
### Added (AI context + transparency)
- **Richer AI suggestion:** the AI settings suggestion now additionally gets **EXIF key facts**
  (focal length/aperture/exposure/ISO/lens) and — for macro — the **focus-origin map as an image**. So
  the AI can spot focus gaps and judge "more shots needed?".
- **Free-text wish:** new field "Wish (optional)" in the AI section (e.g. "silky water, people sharp").
  Taken into account **verbatim** for the AI suggestion (CLI: `--wish`).
- **Transparency:** Setup shows clearly **what** goes to the AI (a few preview frames, sharpness
  profile, EXIF key facts, your wish) — **no** original files, **no** location data.
- Extension point `suggest_settings(context=…)` + `build_ai_context()`; +3 tests (35 total).
### Documentation
- **Beginner vs. pro comparison table** (who can do what, how, why, when it makes sense) in both guides
  (DE/EN).

## [1.12.0] – 2026-06-26
### Added (easier)
- **Zero-click in beginner mode:** dropping a folder on the window **starts the automatic run
  immediately** — in → done, no button at all. (Pro mode: still series analysis first.)
- **Guess the module automatically:** when dropping a folder (from the module selection), ForgePix
  guesses the right module from file types, file names and a short EXIF sample — FITS/"light/dark/flat"
  → astro, very long exposure at high ISO → astro, long exposure → long-exposure, otherwise macro.
  Preselected + justified in the log/status; the user can switch anytime. New engine function
  `focus_analysis.guess_module()` (+3 tests, 32 total).

## [1.11.0] – 2026-06-26
### Changed (speed)
- **Multi-core processing:** RAW development and sharpness analysis now run across **all CPU cores**
  (ThreadPool; rawpy/OpenCV release the GIL). The order is preserved exactly. Much faster on multi-core
  machines — most of all on RAW series.
- **Sharpness cache:** analysis results are cached per file (key = path + modification time). Repeat
  runs/"continue where you left off" skip the recomputation (~19× faster on the 2nd run in testing,
  identical results).
- **Embedded JPEG for culling:** for sharpness analysis alone, the RAW's embedded camera JPEG is used —
  if large enough — instead of fully developing (safe fallback to full development). Stack quality is
  untouched (development for the result unchanged).
- New shared `parallel.py` helper (`pmap`/`cpu_workers`) + 3 tests (29 total).

## [1.10.1] – 2026-06-26
### Fixed
- **Crash on quit made avoidable:** the update check ran as a `QThread` and could trigger a
  `qFatal`/abort when quitting quickly right after launch (thread still active during cleanup). Now runs
  as a plain Python daemon thread → that can no longer happen.
### Changed (internal modularization 2/n — no behaviour change)
- **`ui/main_window.py` slimmed from ~2340 to ~1940 lines.** Further coherent parts extracted:
  `ui/settings_io.py` (load/save settings), `ui/export.py` (quick export + export dialog),
  `ui/result_view.py` (result/preview display, view switcher, decision panel). Function and UI unchanged
  (26 tests green, offscreen rendering checked).

## [1.10.0] – 2026-06-26
### Changed (internal modularization — no behaviour change)
- **`ui/main_window.py` slimmed from ~2640 to ~2340 lines.** Coherent parts extracted into their own
  modules: `ui/theme.py` (Qt stylesheet), `ui/workers.py` (background threads + version comparison),
  `ui/welcome.py` (welcome screen & "About" dialog as a mixin), `ui/appinfo.py` (shared path/name
  constants). Eases future work; function and UI unchanged (26 tests green, identical rendering).

## [1.9.5] – 2026-06-26
### Added
- **Auto-update hint:** on launch ForgePix quietly checks the GitHub releases once and shows a subtle
  hint on the welcome screen "New version available → download" if a newer version exists. Fully
  **switchable off** (Setup → "Check for updates on start"), runs in a background thread and stays quiet
  when offline/on error. No data is sent (a pure read of the public releases API).

## [1.9.4] – 2026-06-25
### Added
- **"Continue where you left off"** on the welcome screen: a chip reloads the last used folder and
  module with one click — appears only if the folder still exists.

## [1.9.3] – 2026-06-25
### Added
- **Clickable findings** in the decision panel: a finding jumps on click to the matching view/tool —
  "Ghosting" → ghost map, "Halos" → retouch, "Focus/coverage" → focus map. The link appears only when
  the target is available. Diagnosis becomes one click to the fix.

## [1.9.2] – 2026-06-25
### Added
- **Quick-export chips** in the decision panel: 📷 Instagram · 🌐 Web · 🖨 Print as one-click right next
  to the result — exports the finished image straight into the chosen format (no dialog) and opens the
  folder. The detailed export dialog (⌘E) stays for multiple targets/layers/16-bit. Chips are active as
  soon as a result is present.

## [1.9.1] – 2026-06-25
### Added
- **"Why these settings?"** in the decision panel: the reasoning of the auto/AI (subject, suggestion,
  rationale) is captured live from the run log and shown next to the result — the software visibly
  explains *why* it decided that way.

## [1.9.0] – 2026-06-25
### Added
- **3-column layout (Lightroom style):** settings on the left · large image in the centre with a **view
  switcher** (Result / Focus map / Ghost map) + actions + filmstrip · **decision panel** on the right
  (stack confidence score, "X of Y used", findings, next steps) and log.
- **Code-signing scaffold:** the macOS build is ad-hoc signed; real Developer-ID signing + notarization
  switch on automatically once the Apple secrets are set (guide: docs/SIGNING.md).

## [1.8.1] – 2026-06-25
### Fixed (from audit)
- **AI suggestion button** launched a second GUI instead of the pipeline in the bundled binary — now
  frozen-safe (shared `_start_pipeline` helper for all subprocess launches).
- **FITS** was dead in every installer: `astropy` was missing from the build — now in build.yml +
  tests.yml.
- **macOS dock icon** (pyobjc) added in the Mac build.
- **Settings migration** from "StackForge" → "ForgePix" (old users keep paths/mode/window).
- Dead `SHINESTACKER` reference + orphaned `StackForge.iconset` removed; FITS test added (26 tests).

## [1.8.0] – 2026-06-25
### Added
- **Ready-made installers for macOS · Windows · Linux** (PyInstaller via GitHub Actions, attached to
  the release automatically) — no Python needed anymore. Download on the releases page.
- The bundled binary serves as the GUI **and** (via `--cli`) as the pipeline backend.
### Fixed
- cv2 recursion error in the bundled binary (path pollution in frozen mode).

## [1.7.0] – 2026-06-25
### Changed
- **Renamed from "StackForge" to "ForgePix"** — the old name was taken multiple times on GitHub/PyPI.
  ForgePix is verified free on PyPI and GitHub. App, icons, bundle, repo, docs all switched over.
- Folder cleaned up: outdated screenshots removed, asset files renamed.

## [1.6.0] – 2026-06-25
### Changed (photo-centric layout)
- **Image large on top, log small below** — the result gets the main area, the log is secondary.
- **Real status line** instead of a green strip: Ready · Folder loaded · Running · Analyzing · Stacking
  · Done (colour-coded, derived from the live log).
- **Larger header:** logo + "ForgePix" + subtitle "Computational Photography Suite".
- **README:** "Why ForgePix?" bullets sharpened + **image strip** (input → analysis → focus map →
  result) with real photos; screenshots updated to the new layout.

## [1.5.0] – 2026-06-25
### Changed (UX polish)
- **Welcome screen:** higher-quality cards — large icons, title, category and examples (e.g. "Products ·
  Coins · Insects · Food") + recommendation pill. **Settings & "What is this?"** already at the start
  (language/beginner-pro/AI).
- **Main window:** noticeably **larger image area** (~⅔), an empty result as a clear drag-&-drop zone,
  many buttons tidied into a **"🛠 Tools" menu** (only Before/After · Edit · Export visible).
- **Editor:** larger **histogram** and larger **image area**.
- **README** fully polished: "Why ForgePix?" section + screenshot gallery (6 views).
- **Sliders** themed (v1.4.1).

## [1.4.1] – 2026-06-25
### Fixed
- **Sliders themed throughout** (green gradient + light handle instead of Qt-default blue) — affected
  mainly the Camera-Raw editor ("Edit").
- Last purple canvas remnants (compare/curves background) switched to anthracite.

## [1.4.0] – 2026-06-25
### Changed
- **Welcome screen redesigned:** logo + tagline, tidy module cards with emoji, a short description and a
  green recommendation pill (image count), centred with a fixed maximum width.

## [1.3.0] – 2026-06-25
### Added
- **Export dialog:** target selection (Web JPG/Instagram/WhatsApp/Web/4K/Print 16-bit TIFF), output
  sharpening, JPG quality, **Photoshop layered file** and 16-bit TIFF. Visible "📦 Export" button + ⌘E.
- First public release on GitHub incl. CI (GitHub Actions) and a tests badge.
### Changed
- Welcome screen clearer ("Step 1: choose a module" + 3-step flow).
- App launcher portable (relative project directory).

## [1.2.0] – 2026-06-25
### Added
- **Photo keyboard control:** space (before/after), ← → (switch image), A/S/E/G/F/R, ⌘E (export).
  **Drag & drop:** folder onto the window → adopt it + start analysis in pro macro.
### Changed
- **Theme** to anthracite + chili green (GreenChili brand) instead of purple.
- Metric reasons when culling ("sharpness value 41 % of the series median").

## [1.1.0] – 2026-06-25
### Added
- **Keyboard shortcuts** (⌘O/⌘↩/⌘1–4/F1 …) + help dialog.
- **Test suite** (24 unittest tests, `./run_tests.sh`), incl. an i18n completeness test.
### Fixed
- None/empty guards (astro/long-exposure), timeout handling (GraXpert/StarNet/Siril), analysis in a
  background thread (GUI no longer blocks).

## [1.0.0] – 2026-06-24
### Added
- Four modules: **Macro/focus stacking, Astro, Hybrid, Long exposure** with a start selection.
- **Focus intelligence:** blur filter, series analysis, stack optimizer, DOF/bracketing assistant with
  EXIF reading, stack confidence score, focus map.
- Astro: calibration, translation/field rotation, hot pixel, drizzle, sub rating, FITS,
  GraXpert/StarNet/Siril with one click.
- Camera-Raw editor, retouch, export presets, batch/watch, DE/EN, optional AI.
