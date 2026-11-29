# Changelog

*[🇬🇧 English version](CHANGELOG.md)*

Alle nennenswerten Änderungen an ForgePix. Format orientiert an
[Keep a Changelog](https://keepachangelog.com/de/), Versionierung nach
[SemVer](https://semver.org/lang/de/).

## [Unreleased]

### Aufnahme: Mond, Autofokus bei steigender HFR, alles im Fenster und am Server

* **Neu: Mond als Bedingung.** Höchste Mondhöhe, kleinster Abstand zum Ziel, höchste
  Beleuchtung. Das gilt nur, solange der Mond aufgegangen ist.
  * Die eigene Rechnung braucht kein Netz.
  * Gegen astropy an 200 Zeitpunkten 2025–2027: Ort Median 0,085° (95 %: 0,22°), Höhe Median
    0,05° (95 %: 0,14°), Beleuchtung höchstens 0,002 daneben.
  * Ohne Parallaxe läge die Höhe 0,84° daneben.
* **Neu: Autofokus, wenn die Sterne größer werden** (HFR-Anstieg in Prozent).
  * Verglichen wird der Median der letzten 3 Aufnahmen mit dem der ersten 3 nach dem Fokus. Die
    HFR steht im FITS-Kopf.
  * An echten Serien gemessen:
    * ASI294 M27 driftet von 1,75 auf 1,95 px und hat einen Ausreißer mit 4,15 px.
    * Seestar IC 5146 streut ±10 %.
    * Mit 15 % gab es an beiden keine Fehlauslösung. Künstliche Unschärfe ab Bild 13 löste nach
      Bild 14 aus. Mit 10 % hätte M27 bei der Drift ausgelöst.
  * Aufnahmen ohne messbare Sterne zählen nicht. Kein Platzhalter kommt in den Vergleich.
* **Im Fenster ergänzt, was der Ablaufplan schon konnte:**
  * Endzeit (Ortszeit, die Sommerzeit des Zieltags wird beachtet).
  * Was bei Sternverlust geschieht: Aufnahme wiederholen oder behalten.
* **Server:** Mond, HFR-Auslöser, Sternverlust und Endzeit werden durchgereicht.
  * Neue Direktbefehle für Kuppel (auf, zu, Azimut, parken) und Leuchtfeld (an, aus).
  * Alle 15 Direktbefehle haben jetzt Knöpfe im Client und gehen gegen die
    ASCOM-Alpaca-Simulatoren durch.
* **Tests:** Jeder Parameter des Ablaufplans muss im Fenster und im Server vorkommen, jede
  Server-Aktion braucht einen Knopf. Gegenprobe: Ein neuer Parameter, der nur im Kern steht,
  lässt den Test fallen.

### Oberfläche: jede Funktion erreichbar

Abgezählt: 44 von 184 Schaltern der Kommandozeile waren aus der Oberfläche nicht erreichbar.

* **Fehler behoben:** Der GraXpert-Pfad unter „Externe Tools“ wurde gespeichert, aber nie an den
  Lauf weitergegeben. Die Pipeline suchte GraXpert selbst und fand ein Programm am eigenen Ort
  nicht.
* **Astro → Weitere Verarbeitungseinstellungen → „Weitere Einstellungen“:** 17 neue Regler.
  * Hintergrund-Grenze, Drizzle-Tropfengröße, Ränder abschneiden.
  * Stern-Schutz und Glättung der Dekonvolution, DDP-Schärfe.
  * Streifenmuster, Larson-Sekanina mit Kometenkern, Bildformel auf den linearen Stapel.
  * GraXpert-Entrauschen und -GPU.
  * Eigene KI-Modelle: aus, experimentell, Stärke, Rechenwerk, Modellordner.
* **Zusammenrechnen & Ergebnis:** Schärfungs-Radius, KI-Vergrößerung 2×, Arbeitsspeicher-Grenze.
* **Unberührte Regler erzeugen keinen Schalter.** Der Lauf ist dann genau wie vorher.
* **Neue Fenster:**
  * Lucky Imaging mit Anteil, Nachschärfen, Drizzle, Nachbessern und Ausrichtpunkten.
  * „Siril-Skript ausführen“: zeigt nur die Ordner, die das gewählte Skript braucht.
* **Ergänzte Fenster:**
  * Lichtkurve: Beobachterkürzel (vorher stand in jeder AAVSO-Datei „UNKNOWN“) und Helligkeit
    der Vergleichssterne.
  * Daumenkino: Bilddauer. Larson-Sekanina: Kometenkern.
  * PixelMath: Rezeptauswahl und eigene Bildnamen (die Rezepte nennen ihre Bilder Ha, OIII …).
* **Aufnahme → ForgePix am Teleskop:** „Diesen Rechner zum Aufnahme-Server machen“.
  * Startet den Server als eigenen Prozess, der das Fenster überlebt.
  * Das Token geht über die Umgebung, nicht über die Befehlszeile.
* **Neuer Test `test_gui_abdeckung`:** Jeder Schalter steht in der Oberfläche oder als Ausnahme
  mit der Stelle, die dieselbe Funktion direkt aufruft (13 Stück). Gegenprobe: Ein entfernter
  Regler lässt den Test fallen.
* **`test_gui_verbindung`:** prüft am echten Hauptfenster.
  * Verstellte Regler kommen in den Argumenten an.
  * Der Server-Knopf liefert einen Server, mit dem der Client spricht.

### Sirils mitgelieferte Skripte aus ForgePix aufrufen

* **Neu: `--siril-skript NAME`** (z. B. OSC_Preprocessing) und `--siril-skripte-liste`.
  * ForgePix liest aus dem Skript, welche Ordner es braucht.
  * Es legt die Ordner an, kopiert Lights, Darks, Flats und Bias hinein und ruft Siril auf.
  * Fehlt ein Ordner, kommt die Absage vor dem Start, mit Namen.
* **Gemessen:** OSC_Preprocessing mit 5 echten M27-Lights (ASI294MC Pro) lief in 12–14 s.
  * Rauschen zur Signalspanne 0,0142 → 0,0063, Faktor 2,25 (erwartet √5 = 2,24).
  * Bias, Darks und Flats waren künstlich: Zu der Serie gibt es keine echten Flats.
* **Fehler behoben:** FITS mit `ROWORDER=BOTTOM-UP` standen auf dem Kopf.
  * Siril schreibt seine Ergebnisse so. Ähnlichkeit zum Einzelbild vorher −0,01, jetzt 0,76.
  * Bei Bayer-Rohdaten wandert das Muster mit.
  * Kamera-Lights (ASI294, Seestar) tragen kein ROWORDER und bleiben unberührt.
* **Fehler behoben:** Die Kommandozeile endete auch nach einer Absage mit Exit-Code 0.
  * `main()` lief ohne `sys.exit`, und die Oberfläche meldete „Fertig ✓“.
  * Das betraf jedes `return 1`, etwa „Aufnahme-Server startet nicht“.

### Aufnahme: ForgePix als Server und Client, PHD2 robust, Kamera und Automatik

* **Neu: ForgePix steuert ForgePix.**
  * `--aufnahme-server [HOST:]PORT` macht ForgePix zur Aufnahmestation am Teleskop. Ein zweites
    ForgePix verbindet sich als Client: Reiter „ForgePix am Teleskop (Server)“.
  * Der Client verbindet Geräte, startet und stoppt den Plan und holt neue Bilder ab.
  * Ohne Token lauscht der Server nur auf diesem Rechner. Im Netz ist ein Token mit mindestens
    12 Zeichen Pflicht. Im Netz findet ein Rundruf auf UDP 32228 den Server.
* **Neu: Kamera und Automatik im Ablaufplan.**
  * Kühlen auf eine Zieltemperatur, Gain, Offset und Binning.
  * Autofokus zu Beginn, nach N Lights, nach Minuten, bei Temperaturänderung und bei
    Filterwechsel.
  * Mindesthöhe des Ziels, Dämmerung (bürgerlich, nautisch, astronomisch) und eine Endzeit, mit
    eigener Himmelsrechnung ohne Netz. Gegen astropy: Sonne 0,01°, M27 0,24°.
  * Ist der Sicherheitsmonitor auf „unsicher“: PHD2 stoppen, parken und warten. Danach wieder
    entparken und neu anfahren.
  * Flat-Assistent: sucht die Belichtung für halben Pegel und schaltet das Leuchtfeld danach
    immer aus.
* **Neu: weitere Alpaca-Geräte.** Rotator, Sicherheitsmonitor, Abdeckung mit Flat-Leuchtfeld und
  Kuppel; Parken, Entparken und Nachführrate der Montierung.
* **PHD2, gemessen am echten PHD2 2.6.14 mit Simulator-Profil.** Vier Fehler gefunden, die der
  eigene Nachbau nicht zeigte:
  * Die Kalibrierzeit zählte in die Einschwing-Frist (nach 270 s noch „Calibrating“). Jetzt gibt
    es zwei Fristen.
  * PHD2 lehnte das Dithern ab, solange es noch einschwang. Jetzt wartet ForgePix das ab.
  * Der Zustand blieb auf dem Wert beim Verbinden stehen. Jetzt folgt er den Ereignissen.
  * Ein Einschwing-Timeout oder ein verlorener Leitstern („LostLock“) beim Dithern beendete den
    ganzen Plan. Jetzt wartet ForgePix auf die Führung oder startet sie neu. Klappt beides
    nicht, lässt es das Dithern aus, meldet und zählt das, und die Aufnahmen laufen weiter.
  * Ergebnis: 3 von 3 Lights mit Dithern nach jedem Bild, auch bei LostLock. GUIDRMS im FITS-Kopf
    0,151 / 0,109 / 0,325 px. 4 Aufnahmen wurden wegen Sternverlust wiederholt.
  * Neu: Pause und Fortsetzen um den Autofokus und PHD2 aus ForgePix starten. Wird der Leitstern
    während einer Aufnahme verloren, wird sie wiederholt oder behalten (wählbar).
* **Gegen die offiziellen ASCOM-Alpaca-Simulatoren geprüft:** 42 von 42 Prüfungen
  (`docs/vergleich/omnisim_pruefung.py`, Bericht `docs/vergleich/GERAETE_SIMULATOR.md`).
  * Gain ohne Treiberunterstützung gab den rohen Fehler 1024 durch. Jetzt kommt eine klare
    Meldung, und der Listen-Gain geht auch.
* **GraXpert:** Schärfen von Objekt und Sternen wählbar. Fehlt es in der installierten Fassung
  (3.0.2 hat es nicht), sagt ForgePix das klar.

### Siril-Python-Skripte: die Brücke lieferte nie ein bearbeitetes Bild

Gemessen an Siril 1.4.2 mit AutoBGE an einem Bild mit Gradient 0,0901. Drei Fehler derselben
Form: Es lief durch, und das Ergebnis war das Eingabebild.

* **Hängen:** AutoBGE schaltet nur mit mindestens einem Argument in den Kommandozeilen-Modus.
  Ohne Argument öffnete es unter siril-cli seine Qt-Oberfläche und wartete 30 Minuten.
* **Nichts verändert:** Mit Argument scheiterte es an `undo_save_state`, weil Rückgängig ohne
  Fenster nicht unterstützt wird. Siril meldete trotzdem „Script-Ausführung erfolgreich“.
  * Der Gradient blieb 0,0900.
  * Alle 12 Skripte mit Kommandozeilen-Modus nutzen Rückgängig oder eine Bildsperre.
  * Dazu wartet `pyscript` nicht auf das Skript: Das folgende `save` lief schon vorher.
* **Auf dem Kopf:** Ein geladenes TIFF kam als FITS gespiegelt zurück, trotz `ROWORDER=TOP-DOWN`.
  Gemessene Abweichung 0,498, gespiegelt 0,00002.
* **Jetzt:**
  * Reine Fenster-Skripte und fehlende Argumente werden vor dem Start abgelehnt.
  * Ein unverändertes Bild ist ein Fehler, und Sirils Grund steht dabei.
  * Die Ausgabe ist TIFF und richtig herum.
  * `skripte()` listet alle Skripte mit Lizenz je Datei: 91 installiert, 18 ohne Fenster
    startbar. Zählung: 69 GPL-3.0-or-later, 9 MIT, 10 ohne Angabe.
  * Die Photometrie-Brücke (FITS rein, FITS raus) ist nicht betroffen; nachgemessen.

### Ausrichtung: zwei verdeckte Fehler behoben, schärferer Debayer wählbar

* **Fehler behoben:** Die reine Verschiebungssuche nahm falsche Treffer an, statt abzulehnen.
  * Bei einem um 180° gedrehten Feld (Meridian-Flip) kam −23 / −38 px heraus, bei 8° Drehung
    3,8 / 6,3 px.
  * Jetzt muss sich jeder Versatz an mindestens 30 % der Sterne bestätigen. Beide Fälle werden
    abgelehnt.
  * Echte Serien bleiben vollständig: IC 5146 28/28, NGC 6888 40/40 mit Drehung und mit reiner
    Verschiebung.
* **Fehler behoben:** Die Merkmals-Ausrichtung sah schwache Sterne nicht.
  * Das lineare Bild ging direkt in 8 bit, der Stern lag unter einer Stufe.
  * Ihre Lösung wurde mit 3 px Toleranz bestätigt (gemessen 1,2 px daneben).
  * Jetzt wird gestreckt, an Sternmitten verfeinert und mit 1,5 px bestätigt.
  * Beide Fehler waren in den Tests von eingebauten Sensorfehlern verdeckt.
* **Neu: `--astro-debayer mhc`** (Oberfläche: Astro → Erweitert → „Farbe aus Rohdaten“).
  * Malvar-He-Cutler mit vorgeschalteter, sternschonender Hotpixel-Korrektur. An Testbildern
    findet sie 99–100 % der Hotpixel und verändert 0 Sternkern-Pixel.
  * ASI294-Serie: Rauschen wie Siril, 0 schwarze Artefaktpunkte (bilinear 171).
  * Bei gleicher Schärfe rauscht sie weniger als bilinear und Siril.
  * Standard bleibt bilinear: Sehr kleine, schwache Sterne (σ 0,8 px) erkennt die Sternsuche
    danach seltener.
* Die Lizenzhinweise im Fenster „Zusatzprogramme“ sind selbst nachgelesen:
  * Cosmic Clarity ist nicht mehr frei, die Modelle sind nur in SASpro erlaubt.
  * Die GraXpert-Modelle stehen unter CC BY-NC-SA 4.0.
* Genaue Lücke der Aufnahme gegen N.I.N.A. dokumentiert (`docs/plan/01_AUFNAHME.md`): Server-Betrieb,
  PHD2-Pause und Sternverlust, Kamerakühlung, Autofokus und Bedingungen im Ablaufplan.
  Freie KI-Modelle für Astro gibt es keine weitergebbaren (`docs/plan/06_KI.md`).

### Farbtreue gemessen, Farbprofil aus Farbkarte

* **Gemessen:** ΔE 2000 an einer Fuji-X-T4-Aufnahme mit ColorChecker Classic
  (`docs/vergleich/FARBKARTE.md`), jeweils nach Weißabgleich über Grau: Kamera-JPEG 7,9,
  ForgePix „Wie die Kamera“ 8,0, ForgePix neutral **3,5**. Die neutrale Entwicklung ist also
  farbtreuer als die Kamera selbst.
* **Neu: Farbprofil aus Farbkarte** (`core/farbkarte.py`), wie „Kalibrierung“ in Camera Raw.
  * Die Karte wird selbst gefunden, in jeder Lage. Die Abweichung zu Hand-Markierungen beträgt
    höchstens 6,8 px.
  * Daraus entsteht eine 3×3-Matrix. Mit ihr liegt die neutrale Entwicklung bei ΔE **2,4**,
    ehrlich geprüft (eins ausgelassen) bei 2,7.
  * Oberfläche: RAW → Farbprofil → „Aus Farbkarte …“. Kommandozeile: `--farbprofil-erstellen`
    und `--raw-farbprofil`.
  * ΔE 2000 ist selbst gerechnet und an den Testpaaren von Sharma et al. 2005 geprüft.

### HDR so hell wie die Kamera, Reihen richtig erkannt

* **Gemessen** an 8 Sony-Reihen (−1/0/+1 EV) gegen die normale Kamera-Aufnahme
  (`docs/vergleich/HDR.md`).
  * Das alte HDR war **schlechter als das Einzelbild**: halb so hell (0,44), 14 % fast schwarze
    Fläche und weniger Schattenzeichnung (0,43 gegen 0,53).
  * Neuer Standard-Look **„Wie die Kamera“**: 16 bit entwickeln, verschmelzen, an das Kamerabild
    der normalen Belichtung angleichen. Ergebnis: Helligkeit 1,00, ausgebrannt 0,10 % (Kamera
    0,51 %), Zeichnung in Lichtern 0,71 und Schatten 1,14 (Kamera 0,33 / 0,53).
  * Die alten Looks bleiben wählbar. „natural“ zusätzlich verschlechtert es messbar.
* **Fehler behoben: Reihenerkennung.** 462 Aufnahmen wurden zu **einer** Reihe.
  * PIL liest aus ARW keine Belichtungszeit, und dann galt still „alles eine Reihe“.
  * Die Sprung-Regel griff bei Sony (0/−1/+1) nicht.
  * Jetzt liest exifread die Zeiten, und ForgePix sucht das wiederkehrende Belichtungsmuster:
    154 Reihen zu 3. Ohne Muster gibt es eine klare Meldung.
* **Fehler behoben: Bezugsbild.** Als normale Belichtung galt das mittlere Bild nach Dateiname,
  bei Sony also die −1-EV-Aufnahme. Von ihr kamen auch Dateiname und EXIF. Jetzt wird nach
  Belichtungszeit sortiert, ohne EXIF nach Helligkeit. Unlesbare Bilder einer Reihe werden
  genannt.

### Langzeitbelichtung gemessen, neue Freihand-Ausrichtung

* **Gemessen** an einem Freihand-Wasserfall-Video (90 Bilder, `docs/vergleich/LANGZEIT.md`):
  Mittel und Median sind exakt. Die Schärfe fester Felsen gegenüber dem Einzelbild lag mit der
  vorgeschlagenen Stern-Ausrichtung „shift“ bei 0,77 / **0,22**, mit „feature“ bei 0,67 / 0,34
  (143 s).
* **Neue Ausrichtung „perspective“** (Freihand mit Wasser/Wolken; ECC-Homographie, grob nach fein):
  0,61 / 0,60 in 36 s. Die Automatik wählt sie bei Verwackeln; über die Kommandozeile 0,62 / 0,63.
  Auch in der Oberfläche wählbar.
* **Fehler behoben:**
  * Ein unbekannter Langzeit-Modus wurde still zu „smooth“.
  * Die Stärke wurde still beschnitten.
  * Unlesbare Bilder fielen ohne Meldung heraus.
  * „shift“ endete an Tagesszenen mit „keine Frames zum Stacken“; jetzt sagt es, dass Sterne
    fehlen, und nennt „perspective“.

### Fokus-Stacking gemessen, „average“ repariert

* **Fokus-Stacking erstmals gemessen** (`docs/vergleich/FOKUS.md`, wiederholbar mit
  `docs/vergleich/fokus_vergleich.py`): Schärfe je Kachel gegen das schärfste Einzelbild an
  derselben Stelle, an der Platinen-Reihe von focus-stack mit deren Ergebnis als Referenz.
  pyramid, pyramid-consistent, halofix, depthmap und wavelet treffen überall den Fokus (0 %
  verpasst; focus-stack 2,6 %) und überzeichnen weniger (11–22 % der Stellen gegen 47 %).
* **Fehler behoben: `--focus-method average` war ein Weichzeichner.** Die Gewichte stiegen linear
  mit der Schärfe, das scharfe Bild bekam so kaum mehr Gewicht als die unscharfen: Ausbeute 0,33,
  an 100 % der Stellen Fokus verpasst. Jetzt Gewicht ∝ Schärfe⁵ (gewählt aus 1–16 an zwei
  Reihen): Ausbeute 1,07, verpasst 0,7 %. Test mit Gegenprobe: `tests/test_fokus_average.py`.

### Sigma-Stapeln dreimal so schnell

* Sigma- und Winsor-Stapeln rechnen jetzt in Zeilenstreifen: jede Aufnahme wird einmal gelesen
  statt viermal, die Streifen laufen parallel. An 28 Seestar-Aufnahmen (IC 5146): Stapeln
  30 s → 10 s, ganzer Lauf gegen Siril 51 s → 21 s (Siril 5 s). Das Ergebnis ist bitgenau
  dasselbe; `tests/test_stapeln_streifen.py` schickt dieselben Aufnahmen durch beide Wege, mit
  Satellitenspur, kosmischem Treffer, ungleichen Rändern und gemischten Belichtungen. Dateien,
  die sich nicht zeilenweise lesen lassen (FITS, komprimierte TIFFs) und die lokale
  Normalisierung nehmen weiter den alten Weg.

### Camera-Raw-Editor vervollständigt, Stapeln gegen Siril gemessen

* **Geprüft, was im Editor wirklich einstellbar ist.** Neu im Fenster Bearbeiten → Camera-Raw:
  Rauschminderung (Luminanz, Farbe), Color Grading (Schatten/Mitten/Lichter mit Farbton und
  Stärke, Balance), Effekt-Vignette, Körnung mit Korngröße, Perspektive senkrecht/waagerecht.
  Gemessen: Luminanz 50 senkt das Helligkeitsrauschen 0,030 → 0,014 bei erhaltener Kante;
  Color Grading verschiebt die Farbe ohne die Helligkeit (Abweichung < 0,01); das Korn hängt an der
  Bildbreite, die Vorschau zeigt dasselbe Korn wie das gespeicherte Vollbild (0,0109 gegen 0,0114).
  An einem 61-MP-Foto: alles zusammen 0,3 s in der Vorschau, 9 s beim Speichern.
* **Fehler behoben:** Dunst entfernen und Capture-Schärfung verschluckten Fehler (`except: pass`) —
  der Regler tat dann kommentarlos nichts. Jetzt steht der Fehler rot im Fenster.
* Die Lückenliste zu Camera Raw war an einer Stelle falsch: der HSL-Farbmischer war schon da.
* **Astro-Stapeln gegen Siril an denselben 28 Seestar-Aufnahmen** (IC 5146, Sigma 3/3, ohne
  Nachbearbeitung, eine Messung für beide; `docs/vergleich/SIRIL.md`, wiederholbar mit
  `docs/vergleich/siril_vergleich.py`): ForgePix rauscht 29 % weniger (4,3·10⁻⁵ gegen 6,0·10⁻⁵),
  Siril hat 2 % schärfere Sterne (HFR 2,011 gegen 2,056 px) und ist 10× schneller (5 s gegen 51 s).
  Der Vorsprung kommt aus der Farbrekonstruktion, nicht aus weicherer Interpolation — die Vermutung
  war falsch, Siril glättet beim Ausrichten stärker (16 % gegen 3 %).

### RAW wie die Kamera

* **Neues Aussehen „Wie die Kamera“** (`core/kameralook.py`, Vorgabe; `--raw-look kamera|neutral`,
  in der Oberfläche unter RAW → Aussehen): die Entwicklung wird an das Bild angeglichen, das die
  Kamera selbst in die RAW-Datei legt — Belichtung, Tonkurve und Sättigung, für jeden Hersteller
  gleich, ohne fremde Kameraprofile. Wo das Kamera-JPEG ausbrennt, das RAW aber noch Zeichnung hat,
  läuft eine weiche Schulter statt des Ausbrennens. Ohne Vorschau (Sigma fp): gemeldete Filmkurve
  mit Median 0,40. HDR-Reihen werden weiter neutral entwickelt.
* Gemessen an 19 RAWs von 18 Herstellern: Helligkeit gegenüber der Kamera im Median **0,58 → 0,989**
  (0,81 … 1,28), echtes Weiß-Clipping wie bei neutral (eine überbelichtete Landschaft 14,3 → 15,7 %),
  Farbe im Mittel ±5 %.
* Auf dem Weg gefunden und behoben: die erste Fassung übernahm das Ausbrennen des Kamera-JPEGs
  (Phase One 26 %, Samsung 25 % weiße Pixel statt 6 % bzw. 0 %), ließ bei dunklen, bunten Bildern
  einen Kanal an den Anschlag laufen (Sigma fp 52 % der Pixel), drückte die obersten 10 % des RAW
  in 0,0003 Helligkeit, und der Rückfall landete bei Median 0,45 statt 0,40, während der Bericht
  0,40 meldete. Jetzt: Kurve je Kanal, Schulter mit begrenzter Steigung (0,0072), Median gesucht
  und am Ergebnis gemessen.
* Liste, was zu einem vollständigen Camera Raw noch fehlt: `docs/plan/08_QUALITAET.md`.

### Testdaten aller Hersteller, RAW-Formate

* `testdaten_holen.py` holt frei nutzbare Testdaten nach `testdata/` (nicht im Repository): RAW von
  18 Herstellern (raw.pixls.us, CC0), zwei Fokusreihen (focus-stack, MIT; eine mit Referenz-
  Ergebnis), ein Wasserfall-Video fuer Langzeit (Wikimedia, CC0), die eigenen Beispieldaten.
  Beschreibung in `docs/TESTDATEN.md`.
* Gemessen: 19 von 20 echten RAWs entwickelt (18 Hersteller plus Sony A7 V und A7 III),
  Ausrichtung 19/19 wie die Kamera, Farbe im Mittel wie die Kamera (B/G 1,00, R/G 0,99), Helligkeit
  im Median nur 0,58 der Kamera-Vorschau (Entscheidung offen).
* **Fehler behoben:** Hasselblad (.fff/.3fr), Phase One (.iiq), Leica (.rwl), Nikon-Kompakte (.nrw)
  und aeltere Formate fehlten in der Endungsliste — solche Dateien wurden in einem Ordner gar nicht
  als Bilder erkannt, obwohl sie sich entwickeln lassen.
* Unlesbare RAWs nennen jetzt Datei und Grund statt „Out of order call of libraw function“; GoPro
  .gpr verweist auf GoPros freien Umwandler gpr_tools (MIT/Apache), auch im Menue Zusatzprogramme.

### ASTAP blind, Zusatzprogramme mit Download-Links

* **Blind loesen mit ASTAP** (`core/astap.py`): ohne Hinweis `-fov 0 -r 180`, mit Hinweis schnell.
  Die Farbkalibrierung braucht dadurch kein RA/Dec mehr, wenn ASTAP da ist; Zentrieren nimmt
  ASTAP, wenn der eigene Solver scheitert. Empfehlung der passenden ASTAP-Sterndatenbank je
  Bildfeld (Seestar → D80/D50). Gegen einen Nachbau geprueft, der die Kommandozeile mitschreibt —
  **nicht** gegen echtes ASTAP (hier nicht installiert).
* **Fehler behoben (am Code gefunden):** der bisherige ASTAP-Rueckfall las die Loesung aus
  `<Bild>.fit`, ASTAP schreibt sie mit `-wcs` aber nach `<Bild>.wcs` — er fand so nie eine Loesung.
* **Neues Menue „Zusatzprogramme“**: ASTAP, GraXpert, Siril, StarNet2, Cosmic Clarity, PHD2,
  N.I.N.A., ASCOM, INDI, astrometry.net — gefunden oder nicht, wofuer, auf welchen Systemen, und ein
  Knopf zur offiziellen Download-Seite (alle elf Seiten am 23.11.2026 mit HTTP 200 erreichbar). Auf
  dem Testrechner richtig erkannt: GraXpert, Siril, PHD2, N.I.N.A., ASCOM da; ASTAP, StarNet2,
  Cosmic Clarity, INDI nicht. Fehlt ein Programm, nennt der Arbeitsplatz den Link anklickbar, und
  `einrichten.py` gibt ihn aus. Mitgeliefert wird keines — ihre Lizenzen erlauben es nicht.
* StarNet2 (Dateiname `starnet2…`) wird mit `-i/-o` aufgerufen statt mit Dateien der Reihe nach
  (laut Recherche, ungeprueft).

### Meridian-Flip, Plate-Solve mit Zentrieren, Framing, Himmelsmosaik, Farbkalibrierung ohne Siril

* **Zentrieren** (wie N.I.N.A. „Slew and Center“): belichten, mit dem eigenen Solver loesen,
  Montierung abgleichen, nachschwenken, bis die Mitte unter 1′ liegt. Am kuenstlichen Himmel mit
  einer Montierung, die 0,12°/−0,08° daneben zeigt: unter 1′. Ohne Sterne: Fehler, kein Raten.
* **Meridian-Flip** im Ablaufplan: vor einer Belichtung, die ueber die Grenze liefe, warten,
  dasselbe Ziel neu anfahren, Seitenwechsel pruefen (sonst Warnung), neu zentrieren, Fuehrung neu
  starten; genau einmal je Ziel. Meldet die Montierung keine Sternzeit, ist er aus — mit Meldung.
* **Framing und Mosaikplaner** im Aufnahme-Fenster: Bildfeld aus Brennweite/Pixel/Sensor (Seestar
  S30 = 3,99 ″/px), Panel-Raster mit Ueberlappung und Drehung, Vorschau mit Sternen aus dem lokalen
  Katalog, Namenssuche online; die Panele werden im Ablaufplan nacheinander angefahren.
* **Himmelsmosaik** aus geloesten Bildern (Astro-Werkzeuge): gemeinsames TAN-Raster, Umrechnung
  ueber die WCS, Hintergruende per Ausgleichsrechnung angeglichen, weiche Raender; ohne WCS oder
  ohne Ueberlappung ein Fehler. Am kuenstlichen Himmel Versatz 0,03 erkannt, gedrehtes Panel sitzt.
* **Farbkalibrierung gegen Gaia-Farben** im Arbeitsplatz, ohne Siril (eigener Plate-Solve +
  `pcc_echt`, G2V-Weisspunkt wie PixInsights PCC): ein eingebauter Kanalfehler B×0,7/R×1,4 wird auf
  0,2 % zurueckgerechnet. Kein SPCC (keine Sensor-/Filterkurven).
* Gaia-Archiv in Wartung meldet sich jetzt als solche (vorher „keine gueltige Auftragsadresse“);
  ASTAP wird unter Windows auch im Programmordner gesucht (ungeprueft, hier nicht installiert).

Alles gegen kuenstliche Daten bzw. nachgebaute Geraete geprueft — ein echter Lauf gegen Gaia war
am 23.11.2026 nicht moeglich (ESA-Archiv in Wartung, VizieR nicht erreichbar).

### Aufnahme: Autofokus, Montierung im Fenster, PHD2 mit Dithern

Autofokus wie N.I.N.A.: Fokussierer in Schritten durchfahren (immer aus derselben Richtung),
HFR je Stelle messen, Hyperbel anpassen, Minimum anfahren; Minimum ausserhalb der Spanne oder zu
wenige Sterne → zurueck an den Start statt einer falschen Stelle. Gegen eine nachgebaute Optik mit
bekanntem Fokus: Treffer unter 30 Schritten; die HFR an echten Seestar-Aufnahmen 1,9 px, nach
Weichzeichnen 4,5 px. Montierung im Aufnahme-Fenster: hinschwenken, Nachfuehrung, parken, stoppen
(Alpaca und INDI). PHD2 ueber dessen Ereignis-Server: Zustand, Fuehren starten, Dithern alle N
Lights im Ablaufplan mit Warten auf „SettleDone“ (nicht nach der letzten Aufnahme). Alles gegen
nachgebaute Geraete geprueft — **nicht** an echtem Fokussierer, echter Montierung oder echtem PHD2.
Beim Bauen gefunden: die erste HFR-Messung griff in Nachbarsterne (Fokus 99 Schritte daneben), und
ein Geraet ohne Namen liess die Statuszeile in einem Qt-Slot abstuerzen, ohne dass ein Test fiel —
die Oberflaechentests sammeln solche Ausnahmen jetzt ein.

### Arbeitsplatz: ACDNR, HDR, StarNet, Ausrichten

Vier neue Werkzeuge (jetzt 49): Entrauschen getrennt nach Helligkeit und Farbe (wie ACDNR; am
echten Stapel −33 % Farbrauschen im Hintergrund), Dynamik zusammendruecken ueber Wavelets (wie
HDRMultiscaleTransform) und ueber Gradienten (wie GradientsHDRCompression, Verfahren nach Fattal
2002) — beide bei Staerke „aus“ exakt unveraendert —, StarNet++ als externes Programm. Zweite
Bilder werden jetzt ueber die Sterne ausgerichtet (wie StarAlignment): eine echte Seestar-Aufnahme
auf den Stapel gelegt, Uebereinstimmung 0,07 → 0,955; ein um 8 % anderer Massstab wird abgelehnt
statt verzerrt uebernommen (Gegenprobe ohne Pruefung: still uebernommen).

### Arbeitsplatz: mehrere Bilder, Kurven, MaskedStretch, GraXpert, Ausschnitt-Probe

Acht neue Werkzeuge (jetzt 45): PixelMath ueber das offene Bild und bis zu zwei weitere,
Luminanz einsetzen (LRGB), Kontinuum abziehen mit aus den Sternen geschaetztem k, Kanal ersetzen
(RGB/HOO/SHO aus Mono-Aufnahmen), Kurven mit ziehbarem Editor, MaskedStretch, GraXpert und Cosmic
Clarity als externe Programme. Zweitbilder anderer Groesse sind ein Fehler statt still skaliert.
Gegen bekannte Wahrheiten getestet: Kontinuum trifft ein eingebautes k = 0,37 auf ±0,02 und laesst
die Sterne verschwinden; MaskedStretch erreicht den Zielhintergrund auf ±0,01 und haelt Sterne
kleiner als ein gleich heller MTF-Stretch; die Kurve y = x aendert nichts, Werte ausserhalb 0…1
bleiben unangetastet. GraXpert echt gelaufen (Testverlauf mehr als halbiert; ganzer Stapel 6 s).
Uebersicht: neun nummerierte Gruppen in der Reihenfolge eines ueblichen Ablaufs, jedes Werkzeug
sagt, ob es vor oder nach dem Strecken gehoert, nicht installierte Programme stehen grau da. Neu:
„Am Ausschnitt probieren“ zeigt vorher | nachher, ohne etwas zu uebernehmen. Recherche zu freien
KI-Modellen in `docs/plan/06_KI.md`: kein frei lizenziertes Astro-Modell gefunden; GraXperts
Modelle stehen unter CC BY-NC-SA 4.0 (an den Lizenzdateien auf dem Testrechner gelesen).

### Arbeitsplatz im PixInsight-Stil

Neues Fenster „Bearbeitung → Arbeitsplatz …“ (Strg+Umschalt+W): ein Bild offen, 37 Werkzeuge
darauf — die Siril-, PixInsight- und RC-Astro-artigen Rechnungen von ForgePix an einer Stelle,
durchsuchbar auch mit deren Namen, jedes mit Vorbild. Jede Maske (Sterne, Hintergrund, Nebel,
Helligkeitsbereich) auf jedes Werkzeug, Rueckgaengig/Wiederholen, Verlauf als Rezept fuer andere
Bilder, Verlauf als HISTORY im FITS, Bildschirm-Streckung nur fuer die Anzeige, Pixelwerte und
Statistik. Neu dazu die kleinen PixInsight-Prozesse Invert, Rescale, Exponent, Saettigung,
Unscharf maskieren, Faltung, Morphologie, Zuschneiden, Drehen, Spiegeln, Groesse aendern. Die
eigenen KI-Modelle stehen dabei, nur nach ausdruecklicher Zusage. Gemessen an einem echten Stapel
(8 Seestar-Aufnahmen IC 5146, 1884×1047): alle 37 Werkzeuge gelaufen (hier stand zuerst
irrtuemlich 39), Rueckgaengig/Wiederholen
und das Nachspielen eines Rezepts bitgleich. **Nicht** gleichwertig mit den Vorbildern
nachgewiesen.

### Masken veraenderten das Bild auch ausserhalb der Maske

`masken.anwenden` beschnitt das Ergebnis still auf 0..1. Am echten linearen Stapel mit negativem
Hintergrund aenderte Entrauschen durch eine Sternmaske dadurch **100 %** der Pixel ausserhalb der
Maske (bis 0,019); jetzt 0 %. In der bisherigen Pipeline blieb das folgenlos — dort wird nur das
schon gestreckte Bild (0..1) gemischt; getroffen haette es den Arbeitsplatz mit linearen Daten.
Test in `test_prozesse` (faellt mit dem alten Code).

### INDI: Geräte unter Linux und macOS

Im Aufnahme-Fenster ist neben ASCOM Alpaca jetzt INDI waehlbar — die Treiberwelt unter Linux
und macOS (indiserver, z. B. auf einem Raspberry Pi am Teleskop; ZWO ueber `indi_asi_ccd`).
ForgePix ist INDI-Client nach der Protokollbeschreibung 1.7: Geraeteliste mit Typ, Kamera mit
Bildtyp (Light/Dark/Bias/Flat, bei Alpaca nur hell/dunkel) und FITS-Bild, Filterrad (Faecher ab
1 auf ForgePix-Zaehlung ab 0 umgerechnet), Fokussierer, Montierung. Geprueft gegen einen
nachgebauten indiserver, der das Bild in 97-Byte-Stuecken schickt, auch ueber die Knoepfe —
**nicht** gegen einen echten indiserver. Gefunden und behoben beim Bauen: Filternamen wurden
gelesen, bevor der Server sie geschickt hatte (leer), und ein Gerät, das schneller antwortet als
der Client „Busy“ setzt, haette bis zur Zeitueberschreitung gehangen (Test faellt mit der alten
Reihenfolge). Beim Verbinden reisst ein scheiterndes Geraet die anderen nicht mehr mit: es wird
genannt, der Rest wird verbunden.

### `--superbias` wirkt jetzt

Das Superbias-Modell wurde erst nach der Kalibrierung gebaut und in eine Variable geschrieben,
die danach niemand mehr las; ausserdem wurden die Bias-Aufnahmen debayert gelesen (H×B×3), alle
anderen Master roh (H×B). Das Protokoll meldete trotzdem „Superbias: Modell aus 3 Aufnahmen“.
Gemessen an 8 echten Seestar-Aufnahmen (IC 5146) mit 3 Bias: alter Code mit gegen ohne Superbias
— groesste Abweichung **0,0**. Jetzt wird das Modell roh gelesen und vor der Verrechnung mit Flat
und Dark eingesetzt: Abweichung bis 0,006, mittel 4,6·10⁻⁵. Weniger als 3 lesbare
Bias-Aufnahmen sind jetzt ein Fehler statt eines stillen Uebergehens. Test
`test_superbias_wirkung` (faellt mit dem alten Code).

### Einrichtung und Start auf Windows, macOS und Linux

`run.sh` startete fest `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3` — unter
Linux und auf jedem anderen Mac startete ForgePix darum nicht; `run.bat` installierte nie ein
Paket. Neu: `einrichten.py` (nur Standardbibliothek) legt `.venv` an, installiert die Pakete
(bei Fehlschlag einzeln, mit Namen des fehlenden), prueft, dass die Oberflaeche wirklich startet
(Linux: nennt den Befehl fuer die Qt-Systembibliotheken) und meldet Siril/GraXpert/StarNet/ASTAP,
ohne sie zu installieren. `run.sh`, `run.bat` und `ForgePix.app` rufen es beim ersten Start und
nach jeder Aenderung an requirements.txt selbst auf. Ein Start ohne PySide6/OpenCV/numpy sagt
jetzt, was zu tun ist, statt mit einem ImportError zu enden. Geprueft unter Windows; macOS und
Linux nur ueber die Tests in der CI, nicht an einem echten Rechner.

### Aufnahme steuern: eigene Geraete (ASCOM Alpaca) und N.I.N.A.

Neues Menue „Aufnahme“. Eigene Geraete ueber ASCOM Alpaca (Netzwerk, alle Betriebssysteme):
Suche im Netz, Kamera, Filterrad, Fokussierer, Montierung, Testaufnahme und ein Ablaufplan
(N × Belichtung × Typ × Filter), der FITS mit vollstaendigen Kopfdaten in einen Ordner schreibt,
den ForgePix live stapeln kann. Geprueft gegen ein nachgebautes Geraet nach der
Alpaca-Beschreibung — **nicht** an echter Hardware. Dazu eine Bruecke zu einem vorhandenen
N.I.N.A. ueber das Plugin „Advanced API“: live geprueft gegen N.I.N.A. 3.2.0.9001 / Advanced API
2.2.15.2 (Version, Geraete, Simulatorkamera verbinden, 1-s-Testaufnahme als 640×480-Vorschau,
trennen). Gemessen: Einzelaufnahmen liefert N.I.N.A. dort nur als gestrecktes PNG, auch mit
`raw_fits=true`; Rohdaten nur fuer Bilder aus einem N.I.N.A.-Ablaufplan.

### Versteckte Werkzeuge im Menue „Astro-Werkzeuge“

Blink, Superbias, Larson-Sekanina, Fourier-Streifenfilter, Lichtkurve (Photometrie/AAVSO) und
Lucky Imaging gab es nur auf der Kommandozeile, das Beschriften eines geloesten Bildes
(Koordinatengitter, Gaia-Sterne, Objekte aus CSV) gar nicht. Beim Beschriften wird das von
ForgePix geschriebene WCS (PC + CDELT) jetzt ueber astropy in die CD-Form umgerechnet und CRPIX
nullbasiert gemacht — gegen astropy geprueft auf unter 0,01 px. Blink an 12 echten
Seestar-Aufnahmen, Larson und Streifenfilter an einer echten Aufnahme von C/2024 E1 gelaufen.
Werte ausserhalb 0..1 werden vor dem Begrenzen gemeldet.

### Sternloses Bild: kein Sternform-Rat mehr aus Platzhaltern

`astro_quality.analyze_frame` meldet ohne Sterne FWHM 99,0 und Exzentrizitaet 9,0 — Platzhalter
fuer „nicht gemessen“. Der Messbericht reichte sie als Messwerte an das Regelwerk weiter.
Nachgestellt an einem sternlosen Rauschbild: Bericht „FWHM 99.0, Rundheit 9.0“, Regelwerk
„Sterne deutlich verzogen, Achsenverhaeltnis 9.00“ und die Empfehlung `--astro-synthstar` —
Sternformen neu setzen, wo es keine Sterne gibt. Mit Kopfdaten zur Bildskala waere dieselbe
FWHM 99 auch noch als „ueberabgetastet“ ins Abtasturteil gegangen. Aufgefallen am
Drizzle-Einzelbild aus dem Eintrag unten.

Der Bericht setzt Form und FWHM jetzt auf `None`, wenn die Formmessung keine Sterne findet, und
nennt das in `quelle`. Die Platzhalter an der Quelle bleiben: die Sub-Bewertung wertet sie
gezielt als „keine Sterne“ aus. Gegenprobe: ohne die Aenderung faellt der neue Test mit
`99.0 is not None`.

### Nichts ausrichtbar: klare Meldung statt Absturz — und statt „Fertig“ mit einem Einzelbild

Vier sternlose FITS-Lights mit `--astro`: das Protokoll meldete „registriert 0/4 (Pass 1)“,
ging in PHASE:stack und starb dann an `ValueError: max() iterable argument is empty` — die
Liste der Belichtungszeiten war leer, und `all([])` ist True. An echten Daten passiert das bei
Wolken oder im falschen Ordner.

Nachgemessen an denselben vier Aufnahmen kamen zwei Geschwister dazu:

* **Echtes Drizzle** (`--astro-drizzle-true`) stuerzte nicht ab, sondern meldete **„Fertig“** —
  mit einem „Stapel“ aus 1 von 4 Aufnahmen. Die Referenz richtet sich immer an sich selbst aus;
  eine einzige verwendete Aufnahme heisst also: nichts passte. Das Regelwerk gab zu diesem
  Einzelbild sogar noch Rat.
* **Hybrid Fokus+Astro** (`--hybrid-fa`) starb an `RuntimeError: keine Frames zum Stacken`.

Jetzt bricht der Lauf in allen drei Wegen ab, sobald nach der Registrierung weniger als zwei
Aufnahmen uebrig sind — vor PHASE:stack, mit Exit-Code 1 und einer Meldung, die sagt, wie viele
von wie vielen ausgerichtet wurden und woran es vermutlich liegt. Die Sterne der Referenz
werden dafuer mit dem Sternsucher der Registrierung gezaehlt (unter 8 gibt sie auf); je nach
Befund heisst es „zu wenig Sterne“ (Wolken, Fokus, falscher Ordner), „Ausrichtung steht auf
shift“ oder „die Aufnahmen passen nicht zur Referenz“ (anderes Ziel, Kamera, Binning). Im
Hybrid-Weg nennt die Meldung die Position und `--no-register` fuer deckungsgleiche Shots —
damit laeuft dieselbe Serie nachgemessen durch.

Gegenprobe: mit dem alten `focus_cull_stack.py` fallen alle vier neuen Tests
(`test_zu_wenig_ausgerichtet`), jeweils mit dem urspruenglichen Fehler.

## [1.28.0] – 2026-09-13

### `--blink` stuerzte in jeder Kern-Installation ab — und die CI war seit Tagen rot

Die Tests auf GitHub liefen seit dem 6. September auf allen drei Systemen rot, lokal waren sie
gruen. Zwei Ursachen, beide nur ausserhalb des Entwicklungsrechners sichtbar:

* **Pillow fehlte in `requirements-core.txt`.** `klassiker.blink` schreibt das Daumenkino als
  animiertes GIF mit Pillow. Auf dem Entwicklungsrechner war Pillow zufaellig installiert, in der
  CI nicht — und der Release-Build installiert genau diese Kern-Abhaengigkeiten. Das
  ausgelieferte Programm waere bei `--blink` mit `ModuleNotFoundError: No module named 'PIL'`
  abgestuerzt. Lokal nachgestellt, indem der Import gesperrt wurde: dieselben zwei Fehler wie in
  der CI. Pillow steht jetzt in den Kern-Abhaengigkeiten.
* **Ein Pfadvergleich im Test, nicht im Programm.** Der Beobachtungsbericht schreibt den
  aufgeloesten Pfad der Referenzaufnahme, und das ist richtig. Der Test verglich mit dem
  unaufgeloesten. Unter macOS ist das Temp-Verzeichnis ein Alias (`/var` → `/private/var`),
  unter Windows ein Kurzname (`RUNNER~1` → `runneradmin`), unter Ubuntu keines von beiden —
  daher rot auf zwei Systemen und gruen auf dem dritten. Lokal nachgestellt mit einem
  Temp-Verzeichnis als Verzeichnis-Verknuepfung: exakt dieselbe Abweichung. Der Test
  kanonisiert jetzt seinen Wurzelpfad, wie `test_project_store` es seit `5677d8b` tut.

### Drizzle schnitt zwei Drittel des Feldes weg — und M51 mit

Nach echtem Drizzle 2x behielt der Zuschnitt an M51 **30,4 % des Feldes**, und die Galaxie lag
ausserhalb. Die Geometrie der 203 Registrierungen, aus dem eigenen Drizzle-Protokoll
nachgerechnet, erlaubte **93,3 %**; der Meridianflip (35 von 203 Aufnahmen um 180 Grad
gedreht) aenderte daran nichts.

Die Ursache ist der **Bezugswert** der Zuschnittregel: die Schwelle war 80 % des
99. Perzentils. Bei der glatten Beitragszahl des normalen Stapels ist das der echte
Hoechstwert. Bei den Drizzle-Gewichten nicht — an M51 lag ihr 99. Perzentil bei 12,82, der
Median bei 11,63, also 10 % darueber. 80 % davon sind 88 % des Typischen, und ganze Bereiche
mit leicht weniger Gewicht fielen darunter.

Nachgewiesen an der **ungeschnittenen** Gewichtskarte (eigener Lauf ohne Zuschnitt), mit dem
Zuschnitt-Verfahren Schritt fuer Schritt — es fand exakt den gelieferten Zuschnitt wieder
(oben 36, links 90, 6480x2196). Danach jeweils ein Stellrad geaendert:

| geaendert | behalten |
|---|---|
| nichts | 30,4 % |
| **Bezug Median statt 99. Perzentil** | **91,6 %** |
| Median-Filter 5 statt 3 | 38,8 % |
| Zellanteil statt harter Erosion (99 / 95 / 90 %) | 30,4 / 37,2 / 37,4 % |

Zwei Vermutungen auf dem Weg dorthin waren falsch und stehen hier, weil sie naheliegen: die
Gewichte schwankten nicht „um Faktor 2" (ungeschnitten 0,92 / 1,00 / 1,07 des Medians im 5. /
50. / 95. Perzentil), und verstreute Ausreisser, die die Erosion zu Loechern aufblaeht, waren
es auch nicht (nur 2,9 % der inneren Zellen enthalten einen; keine Filtervariante rettet mehr
als 39 %).

Neu: bei Drizzle-Gewichten ist der **Median** der Bezug, beim normalen Stapel bleibt es beim
99. Perzentil (dort belegt: 92 % an v20). Mit der geaenderten Funktion an der ungeschnittenen
Karte: **7938x5400 = 91,6 %**, duennste Stelle 80 % der Mitte, 1,12-faches Rauschen — dasselbe
Guetekriterium wie beim normalen Stapel.

Nebenbei: die Zeile *„Duennste Stelle jetzt X % der Mitte"* mass auf dem 3x3-Median bis exakt
an den Rand des Rechtecks. An einer Ecke, an der zwei Randstreifen zusammenstossen, stellen die
Aussenpixel die Mehrheit — eine Testkarte meldete „20 %", obwohl im Rechteck nichts unter 85 %
lag. Jetzt ohne den 1-Pixel-Rand gemessen.

### Drizzle: eine Meldung, die sich selbst widersprach, und zwei Stunden fuer einen Abbruch

**„Nur 100.00 % vollstaendig farbig belegt."** So stand es an M51 im Protokoll. Belegt waren
0,9999998 der Pixel; die Warnung feuert bei JEDER Luecke, rundet aber auf zwei Stellen. Jetzt
nennt sie die Zahl: *„N von M Pixeln ohne vollstaendige Farbbelegung"*.

**Drizzle ohne Zuschnitt mit Nachbearbeitung.** `--no-autocrop` laesst die Abdeckungsluecken
stehen, und `_astro_write` verweigert dann Hintergrundkorrektur, Dekonvolution,
Sternkorrektur und Entrauschen — so gewollt, denn auf Luecken sind diese Schritte nicht
definiert. Nur kam die Ablehnung erst **nach** dem Drizzle: an M51 nach 203 von 203
Schritten, rund zwei Stunden, ohne eine einzige geschriebene Datei. Jetzt steht **vorher**
eine Warnung. Bewusst kein Abbruch: eine lueckenlose Serie vertruege die Kombination. Die
Warnung sagt aber, dass beide gemessenen Laeufe Luecken hatten.

### Das Gittermuster im Drizzle-Ergebnis: zwei Ursachen ausgeschlossen

Das echte Drizzle an M51 zeigt ein Spaltenmuster mit 2 Pixel Periode (Fourier-Leistung
38-fach ueber dem Median; der normale Stapel aus denselben Daten: 0,8-fach). An 34 ruhigen
Himmelskacheln, je Farbkanal:

| Kanal | Spalten gerade minus ungerade | Zeilen | Gewichte, Spalten |
|---|---|---|---|
| B | +0,62 % | +0,06 % | +0,01 % |
| G | +0,80 % | +0,10 % | +0,01 % |
| R | +0,56 % | +0,05 % | +0,01 % |

* **Nicht die Normierung:** die Gewichte sind je Kanal praktisch flach, das Muster im Bild
  bleibt stabil und ist dort, wo die Gewichte flach sind, genauso stark.
* **Nicht die Bayer-Phase:** alle drei Kanaele zeigen es in aehnlicher Staerke.
* **Wahrscheinlich auch kein Festmuster des Sensors:** der normale Stapel aus denselben
  Rohdaten, ebenfalls ohne Dark und Flat, zeigt es nicht.

Uebrig bleibt, dass es im Drizzle-Pfad selbst entsteht, ohne in der Gewichtskarte zu
erscheinen.

**Der Hebel ist die Tropfengroesse.** Dieselben 12 Aufnahmen, direkt ueber
`astro.drizzle_stack`, nur `pixfrac` geaendert:

| Spalten gerade minus ungerade | pixfrac 0,7 | pixfrac 1,0 |
|---|---|---|
| Bild B / G / R | +0,35 / +0,44 / +0,29 % | **+0,15 / +0,05 / +0,15 %** |
| Gewichte | +7,1 % | **0,00 %** |
| Rechenzeit | 503 s | 750 s |

Bei pixfrac 1,0 kacheln die Tropfen das Raster lueckenlos, die Gewichte werden exakt flach, und
das Muster schrumpft auf etwa ein Drittel. **Ganz weg ist es nicht** (0,05 bis 0,15 %), und wie
die Geometrie trotz sauberer Division durchschlaegt, ist noch nicht erklaert. **Keine neue
Vorgabe daraus:** ein Versuch an 12 Aufnahmen eines Objekts, und pixfrac 1,0 kostet genau die
Schaerfe, fuer die man Drizzle nimmt.

### Vier bis sieben Tests fielen zufaellig um — und die Erklaerung „Last" war geraten

Bei jedem Vollauf der Testsuite waren vier bis sieben Tests rot, jedes Mal andere, einzeln
nachgefahren alle gruen. Der Fehler:

    OSError: [WinError 6] Das Handle ist ungueltig
    subprocess.py:1430, beim ANLEGEN des Prozesses

Naheliegend und falsch war die Erklaerung „unter Last gehen dem Rechner die Prozess-Handles
aus". Sie stand sogar in einem Commit-Text. Die Gegenprobe hat sie widerlegt: derselbe Aufruf
laeuft ausserhalb von pytest beliebig oft durch, auch unter voller Last.

Die Ursache ist `capture_output=True` **ohne** `stdin=`:

* `capture_output=True` leitet stdout und stderr in Rohre um, **stdin aber nicht** — das erbt
  der Kindprozess vom Elternprozess.
* pytest ersetzt `sys.stdin` durch ein Objekt ohne echtes Handle. Wird waehrend eines Laufs auf
  diese Art der Abfangung umgeschaltet, hat der Elternprozess kein Handle mehr zu vererben, und
  Windows lehnt das Duplizieren ab.

Daraus folgt auch die scheinbare Zufaelligkeit: **es haengt davon ab, was vorher lief.** Zwei
Tests in einer Datei, einer mit und einer ohne `stdin=`, zeigen es auf Anhieb — der ohne faellt
unter pytest zuverlaessig um, der mit laeuft.

17 Aufrufstellen in fuenf Testdateien laufen jetzt ueber `tests/prozesshilfe.py`, das
`stdin=subprocess.DEVNULL` setzt, wenn der Aufrufer nichts anderes sagt (`input=` bleibt
unangetastet — `subprocess.run` lehnt beides zusammen ab). **Kein Wiederholen:** ein Prozess,
der laeuft und mit einem Fehlercode zurueckkommt, ist ein Befund am Programm und muss
durchschlagen. Der erste Entwurf hatte eine Wiederholung — sie war durch nichts belegt und ist
wieder raus.

Danach: **1117 Tests gruen, zwei Vollaeufe hintereinander, bei laufender Stapelverarbeitung.**

Ein Test haelt die Ursache fest und meldet sich ab (`skip`), sobald der nackte Aufruf wieder
durchlaeuft — dann darf die Datei weg.

### Drizzle 2x an echten Daten gemessen — und es kostet mehr, als es bringt

Das Regelwerk empfiehlt bei unterabgetastetem Material seit zwanzig Laeufen
`--astro-drizzle 2 --astro-drizzle-true`. Ausgefuehrt wurde es nie. Jetzt schon: derselbe
M51-Stapel (203 Aufnahmen) einmal normal, einmal mit echtem CFA-Drizzle, sonst identische
Schalter.

Verglichen wird **massstabsbereinigt**: das Drizzle-Ergebnis hat doppelt so viele Pixel, jede
Groesse in Pixeln waere also doppelt so gross, ohne dass irgendetwas besser geworden waere.
Also 2x2 zurueckgebinnt, beide Bilder ueber Kreuzkorrelation aufeinander gelegt (Versatz 45/18
px, Uebereinstimmung 0,83), im **gemeinsamen** Bereich gemessen und mit **einer** Maske aus
dem Referenzbild — sonst misst man verschiedene Pixelmengen und nennt das Ergebnis Unterschied.

| | normal | Drizzle 2x |
|---|---|---|
| Sternbreite an 194 GEMEINSAMEN Sternen | 4,65 px | **4,65 px** (Faktor 1,00) |
| Untergrundrauschen | 0,000024 | **0,000057** (2,42x) |
| Feinstruktur | 0,014508 | 0,016821 (1,16x) |
| Detail je Rauschen | **614** | 294 |
| nutzbares Feld nach Zuschnitt | 3978x2709 (92 %) | **3240x1098 (33 %)** |
| Rechenzeit | rund 1,5 h | rund 2,5 h |

**Kein Schaerfegewinn, 2,4-faches Rauschen, zwei Drittel des Feldes weg.**

Warum: die Abtastungsregel schaltet bei einer Sternhalbwertsbreite unter **2,0 px** auf
„unterabgetastet" (Nyquist). M51 misst **1,99 px** — die Schwelle kippte um 0,01 px. So knapp
darunter ist nichts zurueckzuholen, was nicht schon da waere. Der Zuschnitt fiel zusaetzlich
brutal aus, weil die Serie ueber mehrere Naechte 218 px wandert: aus 8288x5644 blieben
6480x2196.

Der Rat bleibt bestehen — Drizzle ist fuer deutlich unterabgetastetes Material das richtige
Werkzeug —, aber er **traegt jetzt diese Messung** und sagt: je knapper unter 2 px, desto
weniger lohnt es; knapp darunter erst das Ergebnis vergleichen, nicht blind einschalten.
Erfunden wird dabei keine zweite Schwelle: es liegt EIN gemessener Punkt vor, und aus einem
Punkt wird keine Grenze abgeleitet.

### `--dark-skalieren` konnte die Temperatur nie umrechnen

Ein Dark-Test an NGC 7023 sollte drei Laeufe vergleichen. Zwei davon brachen ab — auch der
mit `--dark-skalieren`:

    Kalibrierung/Aufnahmeserie passt nicht: Sensortemperatur -15.0 statt -20.2

Die Daten passten in allem zusammen: ASI533MC Pro, 60 s, Gain 95, Offset 30, RGGB, 3008x3008.
Nur die Temperatur wich um 5,2 Grad ab — **genau der Fall, fuer den es den Schalter gibt**.
Davor lagen zwei unabhaengige Sperren:

1. `validate()` nahm `scale_dark` nur fuer die **Belichtungszeit** aus der Pruefung. Die
   Temperatur wurde immer mit 2 K geprueft, der Abbruch kam also, bevor ueberhaupt etwas
   skaliert werden konnte.
2. Und selbst ohne diese Sperre haette es nichts genutzt: `dark_skalieren()` wurde nur
   aufgerufen, wenn die **Belichtungszeiten** auseinanderlagen. Bei gleichen Zeiten und
   abweichender Temperatur — dem Normalfall einer Dark-Bibliothek — lief die Umrechnung nie
   an, obwohl die Funktion den Temperaturteil kann (`2^((T_ziel-T_dark)/6)`) und ihre
   Beschreibung ihn ausdruecklich nennt.

Neu: die Temperaturtoleranz haengt am Schalter (2 K ohne, 10 K mit), und Belichtungszeit
**oder** Temperatur (ab 0,5 K) loesen die Umrechnung aus. Im echten Lauf steht jetzt

    Dark-Skalierung: Faktor 0.548 (60 s -> 60 s, -15.0 -> -20.2 °C)

Die **10 K sind eine Modellgrenze, keine Messung**, und im Code steht das auch so: `2^(dT/6)`
beschreibt den mittleren Dunkelstrom, nicht das Verhalten einzelner heisser Pixel, und die
werden bei groesseren Spruengen nicht mehr vom selben Faktor getroffen. Die Darks
**untereinander** bleiben bei 2 K — ein Master aus Aufnahmen verschiedener Temperatur ist
schon vor jeder Skalierung falsch.

Was **nicht** geaendert wurde: ohne `--dark-skalieren` bleibt der Abbruch. 5,2 K sind rund
80 % mehr Dunkelstrom; ihn unkorrigiert abzuziehen waere falsch, und stillschweigend waere es
schlimmer als ein Abbruch.

### Ein einziger falscher Kopfeintrag riet dazu, den Ordner zu zerlegen

Die Vorpruefung meldet, wenn in einem Ordner mehrere Himmelsausschnitte stecken — ein sinnvoller
Rat, denn beim Stapeln fallen die Aufnahmen des zweiten Ziels als „nicht ausrichtbar" heraus,
ohne dass jemand erfaehrt, dass es sie gab. Nur war die Spanne als *Abstand zum Mittelwert x 2*
gerechnet, und ein einziger Ausreisser zieht den Mittelwert weg UND setzt das Maximum.

An NGC 7023 gemessen: **215 Aufnahmen, davon eine einzige mit DEC +28,81 statt +68,18** (eine
Fehlmeldung der Montierung waehrend der Aufnahme). Die Vorpruefung meldete daraufhin
„Ausrichtungen bis **78,4 Grad** auseinander" und riet KRITISCH dazu, den Ordner nach Objekten
zu trennen. Die anderen 214 Aufnahmen lagen innerhalb von 0,12 Grad. Es gab nichts zu trennen.

Jetzt werden die Richtungen zu Feldern gruppiert (die Funktion dafuer gab es schon) und die
Spanne ueber die BEHALTENEN Aufnahmen bestimmt: **0,43 Grad** statt 78,4 — unter der Schwelle,
keine Warnung. Der Ausreisser verschwindet nicht, er bekommt seinen eigenen Hinweis, weil ein
kaputter Kopf eine andere Nachricht ist als ein zweites Ziel und einen anderen Rat braucht:
nichts zu tun, die Ausrichtung arbeitet an den Sternen, nicht am Kopfeintrag.

Die Ausreisser-Regel fordert **beides**: weniger als drei Aufnahmen UND unter 5 % der Serie.
Eine reine Verhaeltnisschwelle taugt nicht — bei 50 Aufnahmen waeren 2 % genau eine, und der
kaputte Kopf kaeme durch. Eine reine Stueckzahlschwelle taugt auch nicht — bei drei Aufnahmen
insgesamt ist eine davon ein Drittel der Daten. Beide Faelle stehen als Test.

Die Gegenprobe, die zaehlt: am Ordner `whirl` mit wirklich fuenf Zielen bleibt die Spanne bei
**24,3 Grad** und die kritische Warnung kommt weiter.

### Dreikanalige KI-Modelle — und das erste ist trainiert

Die eigenen Modelle waren bisher einkanalig: jeder Farbkanal einzeln durch dasselbe Netz. Das
war eine bewusste Entscheidung (ein dreikanaliges Netz kann die Kanaele mitteln und so Farbe
zerstoeren), aber sie war nicht mehr die einzige moegliche. `core/ai_restore.py` kennt jetzt
beide Vertraege: der Ausweis sagt `channels: 1` oder `3`, und danach richtet sich, ob je Kanal
oder einmal mit allen dreien gerechnet wird. Die harte Formpruefung der ONNX-Datei bleibt — sie
nimmt die erwartete Kanalzahl nur nicht mehr fest aus dem Code, sondern aus eben diesem Ausweis.

Das erste Farbmodell ist trainiert: NAFNet width 128, dreikanalig, 4 000 Schritte auf **24 000
Kacheln aus eigenen Naechten** (Seestar S30, ASI294MC Pro, ASI533MC Pro).

Und die Zahl, auf die es ankommt, ist nicht die schoene: am synthetischen Pruefstand erreicht
es Faktor **69**, an ECHTEN Leave-one-out-Paaren **2,32** (Median 2,71; 7,3 % der Kacheln
werden schlechter). Diese Luecke ist bekannt und teuer — ein frueheres Modell meldete 73,4
synthetisch und tat an echten Aufnahmen nichts (1,05). Darum traegt der Modellausweis die
Messung an echten Paaren jetzt selbst, unter `echte_paare`.

An einer echten Einzelaufnahme (M51, ASI294MC Pro, 120 s): Untergrundrauschen **0,001003 auf
0,000161**, Gesamtfluss 1,00036, Sternbreite unveraendert (16 Pixel ueber halber Hoehe). Auf
einem FERTIGEN Stapel aus 203 Aufnahmen dagegen: Faktor **1,02** — dort ist nichts mehr zu
tun, das Stapeln hat die Arbeit schon gemacht. Das Modell gehoert also dorthin, wo wenige
Aufnahmen vorliegen, nicht hinter einen tiefen Stapel. Es bleibt `experimental` und laeuft nur
mit `--ki-experimentell`.

### 90 % der „Rauschpaare" waren gar kein Rauschen

Die echten Trainingspaare entstehen leave-one-out: `rauschig` ist EINE registrierte Aufnahme,
`sauber` das Mittel der uebrigen derselben Serie. Ein Schritt fehlte, und es war der
wichtigste — der **Himmelspegel**. Er schwankt von Aufnahme zu Aufnahme (Hoehe ueber dem
Horizont, Mond, Dunst), und das Mittel der uebrigen mittelt darueber hinweg. Ueber die ganze
Bank von 5 760 Paaren gemessen: **90,1 % des Unterschieds zwischen rauschig und sauber war
reiner Helligkeitsversatz**, mittlerer quadratischer Fehler 5,84e-05 gegen 5,81e-06 nach dem
Angleich. Je Kachel lagen 5 bis 95 % der Versaetze zwischen −0,40 und +0,33 der Kachelskala.

Das hat zwei Folgen, und beide sind teuer:

* **Ein Training darauf haette dem Modell beigebracht, die Helligkeit zu wuerfeln.** Der
  Sockel ist keine Bildeigenschaft, sondern Zufall der Nacht — er ist nicht vorhersagbar, und
  ein Modell, das es trotzdem versucht, wird beliebig.
* **Jede Messung an solchen Paaren misst zu 90 % den Sockel.** Dasselbe Farbmodell kam an
  denselben Paaren auf Faktor **1,03 mit** und **1,35 ohne** den Versatz (Median 1,90).

`pegel_angleichen()` setzt den Sockel des SAUBEREN Bildes je Kachel und Kanal auf den des
rauschigen — ueber den Median, weil Sterne den Mittelwert verziehen und in beiden Bildern
verschieden hell dastehen. Angeglichen wird die Wahrheit, nicht der Eingang: der Eingang ist
die echte Messung und bleibt unangetastet. Als bekannte Grenze bleibt stehen, dass eine
Durchsichtsaenderung (Wolken) multiplikativ waere und aus einer einzelnen Kachel nicht
verlaesslich zu schaetzen ist.

### Farbkalibrierung statt Weissabgleich — und `--astro-pcc auto` probierte gar keinen Katalog

`--astro-pcc` hiess "photometrischer Farbabgleich", tat aber in der Vorgabe `auto` etwas
anderes: es fiel ohne einen einzigen Katalogversuch auf den nativen Stern-Weissabgleich durch.
Der macht den DURCHSCHNITTSSTERN des Bildes neutral — und zieht damit alle Sterne zur Mitte.
An M51 gemessen fiel die Farbspreizung der Sterne dadurch **von 27 auf 5** (BGR-Faktoren
1,67 / 1,00 / 1,18 aus 286 Referenzsternen). Der Schalter tat also genau das, wovon der eigene
Rat abraet: raten statt messen.

Jetzt nimmt `auto` zuerst den **lokalen Gaia-Katalog**, wenn einer da ist — ohne Netz, ohne
fremden Solver. Und die Kalibrierung ist eine echte: `core/pcc_echt.py` misst je Stern die
Fluesse in B, G und R (Blende minus lokalem Ring-Untergrund), traegt `log(B/G)` und `log(R/G)`
gegen die BEKANNTE Katalogfarbe Gaia BP-RP auf, legt robust (Theil-Sen) eine Gerade hindurch
und setzt den Nullpunkt auf **BP-RP = 0,82** — die Farbe der Sonne. Ein sonnenaehnlicher Stern
wird damit weiss, alles andere behaelt seine Farbe RELATIV dazu; welche Sterne zufaellig im
Feld stehen, ist fast egal. An M51: **216 brauchbare Sterne**, Farbspanne BP-RP −0,32 bis 2,64,
Faktoren B = 1,603 und R = 1,225, Streuung um die Gerade 0,022 / 0,009.

Ehrlich dazu: ohne hinterlegte Kamera-Empfindlichkeitskurve ist das eine EMPIRISCHE
Kalibrierung — sie macht die Farben untereinander stimmig und setzt den Nullpunkt, sie liefert
keine absoluten Farbtemperaturen. Der G2V-Weisspunkt ist eine Konvention und steht darum im
Bericht. Bleiben nach dem Aussortieren (gesaettigt, negativer Fluss, Fehlzuordnung) weniger als
20 Sterne uebrig, bricht die Kalibrierung ab, statt mit zu wenigen zu raten.

### Die Sternschwelle war aus drei Beispielen geraten

`_MIN_SPITZE_SIGMA` entscheidet, ab welcher Helligkeit ueber dem LOKALEN Untergrund eine Quelle
als ringgefaehrdeter Stern gilt und nicht als Knoten in einem Spiralarm. Der Wert 2000 stammte
aus genau drei beobachteten Beispielen — im fertigen Bild ringte ein Stern bei **744 Sigma**
weiter sichtbar. Neu ist **200**. Damit deckt die Maske 11,6 % des Galaxienfensters ab; ganz
ohne Schwelle waeren es 28,5 %, und dann wird die Galaxie gar nicht mehr geschaerft (an v11
gemessen fiel ihre Feinstruktur auf 0,001515 — unter die 0,001655 ganz ohne Dekonvolution).
11,6 % liegt unter den 17,7 %, die der Himmelspegel-Weg ohnehin abdeckt, kostet dort also
nichts.

**Die Lehre, die mehr wiegt als die Zahl:** eine Schwelle aus drei Beispielen ist geraten. Wer
eine Grenze setzt, muss die Verteilung auf BEIDEN Seiten kennen — und danach im Bild nachsehen,
ob sie haelt.

### Echtes Drizzle brach nach der Registrierung ab, statt vorher zu entscheiden

Echtes CFA-Drizzle rechnet auf den rohen Sensorsamples; Hotpixel- und Banding-Korrektur
verschieben genau diese Werte und wuerden den Flusserhalt brechen. `drizzle_stack` warf darum
eine Ausnahme — aber erst NACH der Registrierung, also nach Minuten Arbeit. Und das Regelwerk
empfiehlt bei unterabgetastetem Material `--astro-drizzle 2 --astro-drizzle-true`, ohne die
Kosmetik zurueckzunehmen: wer den anklickbaren Rat befolgte, lief zuverlaessig in diesen
Abbruch — an M51 erlebt: Sub-Bewertung und Vorbereitung laufen komplett durch, der
Abbruch kommt erst danach.

Jetzt liest `astro.ist_rohes_cfa()` vor dem Lauf den Bayer-Eintrag aus dem Header und der
Ablauf nimmt Hotpixel- und Banding-Korrektur selbst zurueck, mit einer Zeile, die sagt warum.
Die Ausnahme in `drizzle_stack` bleibt als letzte Absicherung stehen — sie ist der Vertrag der
Bibliothek. Im Bericht steht die Ruecknahme als Warnung.

### Vier klassische Werkzeuge ohne KI — und Masken fuer JEDEN Schritt

Der PixInsight-Vergleich nannte sie als Luecken. Alle vier sind rein rechnerisch, jedes gegen
eine BEKANNTE Wahrheit geprueft und jedes mit Gegenprobe.

**Superbias** (`--superbias`). Ein Master-Bias aus N Aufnahmen traegt noch 1/sqrt(N) des
Einzelrauschens in JEDE kalibrierte Aufnahme hinein. Ein Bias besteht aber fast nur aus
Struktur: Sockel, Spalten- und Zeilenmuster der Ausleseelektronik. Superbias behaelt sie und
wirft das Rauschen weg. Gegen eine bekannte Struktur gemessen: mittlerer Fehler **0,000431 beim
schlichten Median aus 20 Aufnahmen, 0,000078 beim Modell** — Faktor 5,5. Die Gegenprobe pruefen
die Tests mit: das Spaltenmuster muss ueberleben (Korrelation ueber 0,95), sonst waere jeder
Weichzeichner "besser".

**Larson-Sekanina** (`--astro-larson GRAD`). Der Rotationsgradient, der Kometenstrahlen und
-schalen sichtbar macht: zwei gedrehte Kopien werden abgezogen, alles Rotationssymmetrische
faellt heraus. An einem gerechneten Kometen mit bekanntem Jet: Sichtbarkeit **0,22 auf 0,65**
Streuungen. Und die Gegenprobe, die zaehlt: aus einer symmetrischen Kugel OHNE Jet entsteht
keine Struktur — ein Verfahren, das Strukturen erfindet, waere in der Astrofotografie der
schlimmste Fehler. Es laeuft NUR auf die Ansicht; das lineare Ergebnis bleibt messbar, weil die
Helligkeiten danach Differenzen sind und keine physikalische Bedeutung mehr haben.

**Periodische Muster** (`--astro-periodisch STAERKE`). Fourier-Kerbfilter gegen Streifen aus
der Ausleseelektronik oder einer schwankenden Nachfuehrung. An einem echten Stapel mit
aufgepraegten Streifen: Fehler **0,002918 auf 0,000440**, also 85 % weg. Wichtiger noch die
Gegenprobe: ein SAUBERES Bild aendert sich um **0,000001**. Beim Bauen kam heraus, dass die
Kerbe die Nachbarfrequenzen mitnehmen muss — ohne blieben ueber alle Schwellen und
Fenstergroessen hinweg 47 bis 53 % stehen, mit 40 %.

**Blink** (`--blink`). Viele Aufnahmen als animiertes GIF hintereinander: Wolken,
Nachfuehrfehler und Spuren fallen im Wechsel sofort auf, waehrend sie im Einzelbild untergehen.
Eine kaputte Datei kostet nicht das ganze Daumenkino.

**Annotation** (`core/annotation.py`). Koordinatengitter, Bildfeld, Massstab und Mitte aus der
Astrometrie gerechnet; helle Sterne mit Helligkeit aus dem lokalen Gaia-Katalog;
Deep-Sky-Objekte aus einer mitgegebenen CSV. ForgePix bringt bewusst KEINE eingebaute
Objektliste mit — erfundene Koordinaten waeren schlimmer als gar keine. Die Projektion ist gegen
bekannte Werte geprueft: der Bezugspunkt landet auf dem Bezugspixel, und 0,1 Grad noerdlich sind
bei 3,5e-4 Grad je Pixel genau 285,7 px.

**Masken fuer jeden Schritt.** Der Vergleich nannte als Luecke: die Bausteine stehen in
`core/masken.py`, aber nur die Astro-Schritte haengen dran; bei PixInsight laesst sich JEDER
Prozess durch JEDE Maske anwenden. Statt jedem Schritt einen eigenen Maskenschalter zu geben,
kommen die Masken in **PixelMath**: `maske_sterne`, `maske_hintergrund`, `maske_nebel`,
`maske_hell(A, von, bis)` und `mische(unten, oben, maske)`. Damit ist jede Verknuepfung eine
Formel — skriptbar, in der Stapelverarbeitung erreichbar, und das Regelwerk kann sie
vorschlagen. Nur den Hintergrund entrauschen heisst jetzt:

    mische(A, blur(A, 2), maske_hintergrund(A))

### Registrierung ueber Prozesse — Threads brachten nichts

Der teuerste Schritt beim Stapeln ist die Ausrichtung: 2,7 s je Aufnahme, rund 80 % der Zeit
pro Bild. Sie lief in einem THREAD-Pool und brachte damit nichts, weil der Dreiecksabgleich
Python-Code ist und den Interpreter haelt. An 8 M51-Aufnahmen gemessen:

| | Zeit | |
|---|---|---|
| seriell | 19,10 s | |
| 2 Threads | 16,90 s | 1,13x |
| 4 Threads | 22,24 s | **0,86x — langsamer als seriell** |
| 6 Threads | 20,71 s | 0,92x |

Auf einer 24-Kern-Maschine lief der teuerste Schritt also auf einem Kern. Jetzt laeuft er in
Prozessen (eigener Interpreter je Prozess), die je Aufnahme nur einen Index bekommen und einen
Pfad zurueckgeben — es wandern keine Bilddaten hin und her.

Ehrlich zum Gewinn: der isolierte Prueflauf sagte 3,84-fach voraus, im echten Lauf sind es
**rund 1,3-fach** (203 Aufnahmen in 450 s statt geschaetzten 600 s). Der Unterschied: im echten
Lauf schreiben die Prozesse auch die registrierten TIFFs mit 140 MB je Stueck, und da bremst
die Platte. Der Pruefstand hatte das Schreiben weggelassen.

Abschaltbar mit `FORGEPIX_KEINE_PROZESSE=1`; unter 12 Aufnahmen und bei jedem Fehler faellt es
von selbst auf den bisherigen Weg zurueck.

### Warum die Grafikkarte beim Stapeln nicht hilft

Gemessen, je Aufnahme: FITS lesen und debayern 1,09 s, Sterne finden 0,50 s, **Ausrichtung
bestimmen 2,71 s**, Ausrichten 0,07 s. Der teuerste Schritt ist Dreiecksabgleich auf
Sternlisten — viele Vergleiche und Verzweigungen auf winzigen Datenmengen, also das Gegenteil
dessen, wofuer eine Grafikkarte gebaut ist. Der eine Schritt, der ideal dazu passt (die
Sigma-Rejection ueber alle Aufnahmen), macht hochgerechnet 3,1 Minuten von rund 90 aus.

Fuer die KI-Modelle ist es umgekehrt — dort bringt sie Faktor 17 bis 46.

### Sterne VOR einem Objekt behielten ihren Ring — die Maske suchte am falschen Bezug

Der Stern-Schutz suchte Sterne als zusammenhaengende Bereiche ueber dem HIMMELSPEGEL. Ein
Stern, der auf einer Galaxie oder in einem Nebel steht, verschmilzt dabei mit dem Objekt zu
EINEM Bereich, bekommt keinen eigenen und faellt mit dem Objekt aus dem Schutz.

An M51 gemessen: die Galaxie ist ein Bereich von 139664 px, und darin liegen **88 kompakte
Spitzen** — Sterne und helle Knoten —, von denen **keine einzige** geschuetzt war. Im fertigen
Bild waren das schwarze und weisse Ringe genau dort, wo Sterne vor der Galaxie stehen.

Gesucht wird jetzt ueber dem LOKALEN Untergrund: von der Helligkeit wird eine grossflaechige
Glaettung abgezogen (vier Ringradien breit, damit sie den Stern nicht mitfrisst). Die glatte
Emission der Galaxie verschwindet dabei, uebrig bleiben kompakte Quellen — auch die mitten
darin. Gemessen: von acht geprueften Sternen in der Galaxie sind jetzt sieben geschuetzt, der
achte ist keine Punktquelle sondern Teil des Kerns. Der Galaxienkern selbst bleibt ungeschuetzt
und wird weiter geschaerft.

### ForgePix sagt jetzt, wenn die Grafikkarte brachliegt

`ai_restore` nimmt die GPU von selbst (`device="auto"` versucht CUDA, dann DirectML unter
Windows, dann CoreML unter macOS). Das mitgelieferte `onnxruntime` ist aber die reine
CPU-Fassung; die GPU-Anbieter stecken in einem anderen Paket. Bisher stand im Protokoll nur
"Verarbeitung auf CPU" — ohne zu sagen, was fehlt.

Auf einer RTX 3060 Ti gemessen, je 256er-Kachel:

| | CPU | GPU (DirectML) | |
|---|---|---|---|
| denoise width 16 | 0,062 s | 0,004 s | **17-fach** |
| deblur width 256 | 3,967 s | 0,087 s | **46-fach** |

Auf ein Bild von 3978x2691 (315 Kacheln) sind das beim grossen Modell **21 Minuten gegen 27
Sekunden**. Der Hinweis nennt jetzt das Paket (`onnxruntime-directml` unter Windows,
`onnxruntime-gpu` unter Linux). Ohne ihn rechnet jemand mit Grafikkarte stundenlang auf der
CPU und weiss nicht, warum.

### Robustes Fehlermass fuer das Training (`--robuster-verlust`)

Der quadratische Fehler wird von den HELLSTEN Pixeln bestimmt. Bei Astro-Daten ist der
Helligkeitsumfang riesig: die synthetischen Sterne laufen bis Amplitude 1,26 und werden
zwoelffach aufsummiert, dazu kommen Szenenkacheln mit Werten weit ueber 1. Charbonnier
(Wurzel aus Fehler² + eps²) verhaelt sich bei kleinen Fehlern wie der quadratische und bei
grossen wie der absolute — helle Stellen zaehlen mit, dominieren aber nicht.

Gemessen an `deblur`: die Verlust-Schwankung ging von 800 % auf 10 % zwischen benachbarten
Schritten zurueck, die Ausschlaege blieben aber (Faktor 4,5 statt 7). Sie kommen aus dem
Szenengenerator selbst, dessen Stapel sich stark im Schwierigkeitsgrad unterscheiden.

**Der eigentliche Befund dabei:** die erfolgreichen frueheren Laeufe (Faktor 6,64 und 13,89)
waren `denoise`, nicht `deblur`. Blindes Zurueckrechnen einer zufaelligen Unschaerfe ist eine
erheblich schwerere Aufgabe. Zum Vergleich, jeweils width 128 mit denselben Einstellungen:

| | Verlust nach 400 Schritten | Ausschlag | Pruefung |
|---|---|---|---|
| deblur | 0,0525 (Basis 0,0115) | Faktor 4,5 | 1,06 |
| denoise | 0,00457 (Basis 0,0066, **fallend**) | Faktor 1,6 | **1,53** |

Vorgabe bleibt der quadratische Fehler, damit frueher trainierte Modelle vergleichbar bleiben.

### Die Szenenbank riss das Training auseinander — Werte bis 1036 statt bis 1

Ein width-256-Lauf schlingerte, ein width-128-Lauf ebenso — und beide lieferten **fast
identische Verlustwerte** (0,00514/0,01596/0,00513 gegen 0,00520/0,01598/0,00505). Zwei
verschieden grosse Modelle koennen das nicht zufaellig: der Verlust kam nicht vom Modell,
sondern von den Daten.

Die grosse Hubble-Bank (48955 Kacheln aus 239 Dateien) hat Werte bis **1036,8**, wo ein
normiertes Bild bei etwa 0 bis 1 liegen sollte. 45 % der Kacheln haben ein Maximum ueber 2,
17 % ueber 10, 1,1 % ueber 100. Grund: normiert wird je BILD mit den 0,1/99,9-Perzentilen, und
in einem Feld mit grossem Helligkeitsumfang landet der Kern weit ueber 1. Auf so einer Kachel
ist der quadratische Fehler millionenfach groesser als auf einer normalen — diese wenigen
bestimmen Verlust und Gradienten allein.

Das Training normiert jetzt **je Kachel** mit dem 99,9-Perzentil (nicht mit dem Maximum: ein
einzelnes heisses Pixel soll die Kachel nicht dunkel machen). Kacheln werden dabei NICHT
verworfen, die Auswahl bleibt unverzerrt. Gemessen: die Verzerrung des Ergebnisses sank um
Faktor 12 (mean_bias −6,2e-5 auf −5,3e-6), die Pruefung stieg auf Faktor 1,19.

Die Verlust-Ausschlaege sind damit kleiner, aber nicht weg — sie kommen zum Teil aus den
synthetischen Sternen selbst, deren Amplitude bis 1,26 laeuft und zwoelfmal aufsummiert wird.
Bei einem quadratischen Fehler bestimmen die hellsten Pixel das Ergebnis. Der naechste Schritt
waere ein robusteres Fehlermass.

### SNR-Gewichtung ist jetzt die Vorgabe — 30 % weniger Rauschen geschenkt

`--astro-weight` stand auf aus. An denselben 203 M51-Aufnahmen gemessen, jeweils am ROHEN
Stapel (also vor jeder Nachbearbeitung, damit nichts anderes hineinspielt):

| | Rauschen | Signal/Rauschen | Gradient | Sternbreite |
|---|---|---|---|---|
| ohne Gewichtung | 0,00054 | 5,39 | 7,9 % | 1,98 |
| **mit Gewichtung** | **0,00038** | **7,48** | **6,8 %** | 1,99 |

30 % weniger Rauschen und 39 % mehr Signal/Rauschen, ohne eine einzige zusaetzliche Aufnahme
und ohne messbaren Nachteil. Nach Signal/Rauschen zu gewichten (1/σ²) ist die statistisch
optimale Art, Aufnahmen verschiedener Guete zu kombinieren; sind alle gleich gut, sind alle
Gewichte gleich und es aendert nichts. Abschalten mit `--no-astro-weight`.

Damit stehen die drei Vorgaben, die diesen Stapel betrafen, richtig: farberhaltendes Strecken,
SNR-Gewichtung und die bildgroessenabhaengige Sternflaechen-Grenze. Alle drei waren vorhanden,
alle drei waren aus, und alle drei kosteten sichtbar Qualitaet.

### Die Lernrate ist einstellbar — grosse Netze schlingerten sonst

`--lr` (Vorgabe 2e-4 wie bisher). Fuer width 16 (1,8 Mio Parameter) war der feste Wert
richtig; bei width 256 (107 Mio) und Stapelgroesse 4 schlingerte das Training sichtbar: der
Verlust sprang von Schritt zu Schritt zwischen 0,00016 und 0,0153, also ueber zwei
Groessenordnungen, und die Pruefung fiel von Faktor 1,38 auf **0,86** — das Modell machte das
Bild schlechter, als es hereinkam. Mit `--lr 5e-5` und Stapelgroesse 16 laeuft es ruhig.

Merksatz fuer kuenftige Laeufe: **grosse Netze brauchen entweder eine kleinere Lernrate oder
groessere Stapel, am besten beides.** Ein Modell, dessen Verlust ueber zwei Groessenordnungen
springt, konvergiert nicht — es lohnt nicht, es fertig rechnen zu lassen.

Und eine praktische Grenze, die zur Modellgroesse gehoert: width 256 brauchte fuer einen
800x800-Ausschnitt **574 Sekunden auf der CPU**, width 16 nur 8 — Faktor 72. Auf ein volles
Bild (11 Megapixel) hochgerechnet waeren das rund 2,5 Stunden ohne Grafikkarte.

### Die groessten Sterne behielten ihren Ring — die Flaechengrenze lag falsch

Der Stern-Schutz nahm nur Bereiche bis **2000 px** als Stern; alles Groessere galt als
ausgedehntes Objekt (Galaxie, Nebel) und blieb ungeschuetzt, damit dort weiter geschaerft wird.
Genau die hellsten Sterne fallen aber ueber diese Grenze. Am M51-Stapel gemessen, Bereiche
ueber 8 Sigma:

| | Flaeche | Groesse | Rundheit |
|---|---|---|---|
| Galaxie | 139664 px | 370x599 | 0,62 |
| hellster Stern | 11738 px | 181x190 | 0,95 |
| naechster Stern | 3627 px | 95x103 | 0,92 |
| Median aller | 28 px | | |

Die beiden Sterne ueber 2000 px behielten im fertigen Bild ihren schwarzen Ring — sichtbar,
und mit ihren Koordinaten eindeutig denselben zuzuordnen. Zwischen dem groessten Stern und der
Galaxie liegt Faktor 12 Luft; die Grenze gehoert dazwischen und ist jetzt **relativ zur
Bildflaeche** (0,3 %, hier 32114 px), damit sie bei jeder Sensorgroesse passt. Danach gelten
1975 von 1976 Bereichen als Stern — nur die Galaxie nicht.

Ein kleines fernes Objekt unter der Grenze wird mitgeschuetzt und also nicht geschaerft. Das
kostet Schaerfe, macht aber keine Ringe; andersherum waere es ein sichtbarer Fehler.

### Farberhaltendes Strecken ist jetzt die Vorgabe

`--astro-color-stretch` stand auf 0 (aus). Ohne es laeuft jeder Kanal einzeln durch die
Streckungskurve, der staerkste laeuft gegen Weiss und die schwaecheren holen auf — alle Kanaele
konvergieren, die Sterne werden weiss. Die Funktion dagegen gibt es laengst, sie lag nur brach.

An M51 gemessen, Farbspreizung der Sterne in einem Helligkeitsband **unterhalb** der Saettigung
(die hellsten Pixel sind geklippt und haben naturgemaess keine Spreizung — das war eine eigene
Messfalle):

| | Sternfarbe | Pixel heller als 200 |
|---|---|---|
| mit farberhaltender Streckung | **25** und **22** | 0,354 % und 0,430 % |
| ohne | 8 und 8 | 0,541 % und 0,528 % |

Also ein Drittel der Farbe und 50 % mehr ausgebrannte Flaeche. Im LINEAREN Ergebnis ist die
Farbe in allen Faellen gleich vorhanden (B/G 0,597 gegen 0,603) — verloren geht sie erst beim
Strecken.

Vorgabe ist jetzt **1.8**. Mit 1.0 (nur Farbton erhalten) kam die Haelfte zurueck —
Sternfarbe 15 statt 8. Mit 1.8 sind es **27**, also knapp ueber dem Bezugsbild ohne
Dekonvolution (25), bei praktisch gleicher ausgebrannter Flaeche (0,12 gegen 0,11 %). Am
Bild geprueft: Sternfarben wie im Bezugsbild, nicht ueberzeichnet. Die Oberflaeche zieht mit.

### Das Training bildet jetzt GEMESSENE Kameras nach statt Zufallsbereiche

Das Rauschmodell im Training war physikalisch richtig gebaut — Poisson-Schrotrauschen,
gaussches Ausleserauschen, korreliertes Rauschen, Zeilenrauschen —, aber seine Parameter kamen
aus willkuerlichen Bereichen: Vollskala 250 bis 125000 Elektronen, ein Faktor 500. Ein Modell
verteilt seine Kapazitaet damit ueber Sensoren, die es nie zu sehen bekommt. Hotpixel fehlten
ganz.

`training/sensoren.py` haelt jetzt Kennwerte, die an echten Aufnahmen GEMESSEN sind:

| | Vollskala | Gain | Hotpixel |
|---|---|---|---|
| ZWO ASI294MC Pro | 17694 e- | 0,270 e-/ADU | 0,0071 % |
| ZWO ASI533MC Pro | 18415 e- | 0,281 e-/ADU | 0,1438 % |
| Seestar S30 | 5243 e- | 0,080 e-/ADU | 0,0309 % |

Der Trainingsbereich schrumpft damit von Faktor 500 auf Faktor 17 (2383 bis 40513 Elektronen),
und Hotpixel sind erstmals ueberhaupt im Modell — sie streuen ueber zwei Groessenordnungen.

Das Messverfahren, ohne Zusatzaufnahmen: das zeitliche Rauschen aus der DIFFERENZ zweier
aufeinanderfolgender Aufnahmen (Himmel, Objekt und festes Muster fallen heraus), der Gain aus
Himmel geteilt durch Varianz. Entscheidend ist dabei der **Sockel**: ein erster Anlauf ohne ihn
lieferte fuer dieselbe Kamera bei identischer Einstellung 2,1 und 4,4 e-/ADU. Mit zwei Serien
gleicher Gain- UND Offset-Einstellung lassen sich Gain und Sockel zusammen bestimmen; ueber
vier Serien mit zwei Offset- und zwei Gain-Einstellungen gegengeprueft ergibt das durchgehend
0,28 bis 0,30 e-/ADU.

Nicht enthalten und darum auch nicht behauptet: das reine Ausleserauschen. Dafuer braucht es
Bias-Aufnahmen.

### Die Szenenbank belegt den Rechenspeicher nicht mehr

Die Bank ist von 851 auf 48955 Kacheln gewachsen und wiegt 12,8 GB. Sie wurde komplett neben
das Modell gelegt, obwohl je Schritt nur `batch` Kacheln gebraucht werden — bei Stapelgroesse 4
sind das 1 MB statt 12,8 GB. Damit passt ein width-256-Modell (rund 21 GB) auch dann, wenn der
Rechner nicht leer ist.

### Die eigenen KI-Modelle kommen im Stapel-Ablauf ueberhaupt erst an

ForgePix liefert vier eigene Modelle mit — Hintergrund, Entrauschen, Schaerfen,
Sterntrennung — und `core/focus_cull_stack.py` importierte `ai_restore` an **keiner Stelle**.
Erreichbar waren sie nur ueber Dialoge in der Oberflaeche, ueber Rezepte und ueber `--model`.
Wer stapelt, bekam nie eines zu sehen, auch dann nicht, wenn das externe Werkzeug fehlte, das
denselben Schritt haette machen sollen.

Die Modelle haengen jetzt an drei Stellen des Ablaufs (Hintergrund, Dekonvolution,
Entrauschen), nach einer Regel:

* **freigegeben** (`release_approved`) -> laeuft **automatisch** mit
* **experimentell** -> nur mit `--ki-experimentell`
* `--ki-aus` -> gar nichts, auch nichts Freigegebenes

Faellt ein Modell aus, wird das gesagt und der klassische Weg genommen — nicht stillschweigend
weitergelaufen.

Heute ist keines der vier freigegeben, der Normalbetrieb aendert sich also nicht. Das ist
Absicht, und zwar gemessen. An M51 (800x800-Ausschnitte, gegen den klassischen Weg):

| | klassisch | eigenes Modell |
|---|---|---|
| Hintergrund, Gradient | 0,91 -> **0,43 %** | 0,91 -> 0,99 % |
| Entrauschen, Feinstruktur bei gleichem Rauschen | 0,001692 -> 0,001308 | 0,001692 -> **0,001503** |
| Schaerfen, Feinstruktur Galaxie | **x2,4** | x1,18 |
| Schaerfen, Sterne FWHM im Sternfeld | 4,79 (unveraendert) | **4,51** |

Das Hintergrund-Modell ist schlechter als gar nichts, das Schaerfen-Modell auf ausgedehnten
Objekten deutlich schwaecher als Richardson-Lucy. Das Entrauschen-Modell dagegen behaelt bei
gleicher Rauschunterdrueckung **15 % mehr Feinstruktur**.

Und ein Befund, der ueber den Tag hinausweist: **das Schaerfen-Modell macht keine Ringe.**
Radialprofil um die Sterne, Ueberschuss ueber den Himmel:

    r:        1      2      3      4      5      6      7      8
    ohne  +0.342 +0.236 +0.138 +0.066 +0.030 +0.014 +0.007 +0.004
    KI    +0.376 +0.250 +0.137 +0.061 +0.023 +0.009 +0.005 +0.004

Es schaerft den Kern und faellt dahinter durchgehend ab — genau das, was Richardson-Lucy
prinzipiell nicht kann. Heute ist die Wirkung schwach (NAFNet width 16). Ein groesseres Modell
koennte die Dekonvolution ersetzen und die Sternschaerfung zurueckbringen, die der Ringschutz
gerade kostet.

Neue Schalter: `--ki-experimentell`, `--ki-aus`, `--ki-staerke`, `--ki-geraet`,
`--ki-modellordner`.

### Der helle Ring um jeden Stern — der zweite Teil der Dekonvolutionsringe

Der schwarze Ring war weg, der helle nicht. Richardson-Lucy schwingt an Punktquellen in beide
Richtungen: erst ein Graben, dann ein Wall. Der Riegel je Kanal traf nur den Graben.

Radialprofil um 200 Sterne des M51-Stapels, Ueberschuss ueber den Himmelspegel in Vielfachen
davon — v1 ist ohne Dekonvolution gestapelt:

| r | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|
| ohne Dekonvolution | +0,187 | +0,082 | +0,038 | +0,019 | +0,010 | +0,007 | +0,005 | +0,003 | +0,003 | +0,002 |
| mit, alter Stand | +0,073 | +0,005 | +0,004 | +0,004 | +0,004 | +0,004 | +0,011 | **+0,024** | **+0,026** | +0,017 |

Ohne Dekonvolution faellt das Profil monoton. Mit ihr sitzt bei r=11 ein Wall, **achtmal so
hoch**. Nach der Streckung wird daraus das 2,5-fache der Himmelshelligkeit — der sichtbare
helle Ring.

Der Stern-Schutz half aus zwei Gruenden nicht:

* **Er griff fast nie.** Er blendete ab Helligkeit 0,85 aufs Original zurueck. Ueber dieser
  Schwelle lagen im ganzen M51-Stapel (4144x2822) **neun Bereiche**, der groesste 86 Pixel —
  bei ueber 2000 Sternen.
* **Er deckte die falsche Stelle ab.** Der gesaettigte Kern endet bei Radius 3-4 px, der Wall
  sitzt bei 10-13 px.

Jetzt werden Sterne ueber dem RAUSCHEN gesucht (8 Sigma statt fester Helligkeit) und der
Schutz bis an den Ringradius aufgeblasen, der aus der PSF-Groesse folgt. Ausgedehnte helle
Flaechen bleiben ausgenommen — im Galaxienkern und im Nebel soll geschaerft werden, dort ringt
nichts. Gemessen: das Profil um die Sterne ist jetzt **Ziffer fuer Ziffer das ohne
Dekonvolution**, waehrend die Galaxie ihre Feinstruktur weiter um den **Faktor 1,46** gewinnt
(0,002928 -> 0,004274). 419 Sterne geschuetzt, 15,9 % der Flaeche.

Der Preis, offen gesagt: die Sterne werden nicht mehr geschaerft (Profil bei r=1 bleibt bei
+0,942 statt +1,651). Ein Kranz, der nur die Ringzone schuetzt und den Kern frei laesst, wurde
geprueft — er bringt die Schaerfung zurueck, laesst aber die Haelfte des Ringes stehen
(+0,013 gegen +0,008 natuerlich). Ringfreiheit ging vor.

### Die Hof-Pruefung mass das falsche Bild

`ringtiefe` und `ringfarbe` sollen die Dekonvolutionsringe finden — und liefen im Ablauf
**vor** der Dekonvolution. Sie konnten den Fehler, fuer den sie gebaut wurden, nicht sehen.
Belegt daran, dass `ringtiefe` ueber drei verschiedene Durchgaenge auf 16 Stellen identisch
war, obwohl die Ergebnisbilder sich unterschieden. Am geschriebenen 32-bit-Linear nachgemessen
ergaben dieselben drei Staepel:

| | Ringtiefe | Hoffarbe B/G |
|---|---|---|
| ohne Kanal-Riegel | -139 % des Himmels | unbestimmt (schwarzer Ring) |
| Riegel aus einer Flaeche | -29 % | **2,821** (violett) |
| Riegel je Kanal | +4 % | 0,617 (Natur: 0,681) |

Beide Regeln haetten die ersten beiden Faelle erkannt — sie liefen nur nie darauf. Gemessen
wird jetzt die geschriebene Datei: was beurteilt wird, soll das sein, was auch ankommt.

### Farb-Szenenbank aus den Hubble-Einzelfiltern

`training/prepare_scenes_farbe.py` baut eine dreikanalige Szenenbank aus dem Archiv. Dasselbe
Programm, derselbe Besuch, dasselbe Instrument, verschiedene Filter — und, an M16, M81 und M8
nachgerechnet, **auf demselben Pixelraster**: gleiche Bildgroesse, gleiches CRVAL1/CRVAL2 und
CRPIX1/CRPIX2 auf fuenf Nachkommastellen. Es muss nichts registriert werden. Geprueft wird es
trotzdem bei jeder Gruppe.

Am aktuellen Bestand: 102 Zeiger, davon 5 mit drei brauchbaren Filtern (etwa M16 mit
f814w/f555w/f435w). Breit- und Mittelbaender werden bevorzugt, und zwischen benachbarten
Kanaelen muessen mindestens 40 nm liegen — sonst waeren es zwei Mal dasselbe: fuer die
planetarischen Nebel kam zuerst f658n/f656n/f502n heraus, Rot und Gruen zwei Nanometer
auseinander.

Was die Bank NICHT ist, und das gehoert zum Urteil dazu: die Kanaele stammen aus getrennten
Belichtungen, ihr Rauschen ist also unabhaengig. Bei einer Farbkamera ist es ueber das
Debayering verbunden. Die Bank aus den eigenen Kameras (`prepare_scenes_eigene.py --farbe`)
gehoert dazugemischt, nicht ersetzt.

### Szenenbank aus den eigenen Kameras auf Wunsch in Farbe

`prepare_scenes_eigene.py --farbe` behaelt die drei Kanaele. Die Ausrichtung laeuft weiter
ueber ein Graubild — der Dreiecksabgleich sucht Sterne, keine Farben —, aufsummiert wird aber
das Farbbild. Das Trainingsskript prueft die Kanalzahl gegen die Bank und nennt im
Konfliktfall den Befehl, der die passende Bank baut, statt mit einer Meldung aus dem Innersten
von PyTorch abzubrechen.

### Die Dekonvolution frisst keine schwarzen Ringe mehr um die Sterne

Ein M51-Stapel mit `--astro-deconv` bekam um **jeden** Stern einen schwarzen Ring; die Sterne
sahen aus wie Bläschen. Der Messbericht meldete für genau diesen Lauf lauter bessere Zahlen:

| | ohne Dekonvolution | mit |
|---|---|---|
| Signal/Rauschen | 5,4 | **7,5** |
| Himmelsrauschen | 0,00054 | **0,00038** |
| Gradient | 7,9 % | **6,8 %** |
| Ringtiefe um die Sterne | **+0,034** | **−0,114** |

Gemessen wurde alles außer dem, was kaputtging.

**Der Mechanismus.** `ratio = est / lum` darf bis auf 0,3 fallen, ein Pixel also auf 30 %.
Richardson-Lucy schiebt Licht aus den Sternflanken in den Kern und drückt das Umfeld unter den
Himmelspegel. Im **linearen** Bild ist das winzig — 0,0019 bei einem Hintergrund von 0,0381,
also 5 %. Die Streckung ist nahe Null fast senkrecht und macht daraus Schwarz.

**Die Regularisierung hilft nicht.** Gemessen mit reg = 0 / 0,02 / 0,05 / 0,1 blieb die
Ringtiefe bei −0,0019. Der Fehler ist nicht zu wenig Glättung, sondern dass überhaupt Licht aus
dem Himmel genommen wird. Neu ist darum eine Untergrenze: das Ergebnis darf nirgends unter das
Minimum aus Originalpixel und Hintergrundfläche fallen. In einem Staubband (Original unter dem
Himmel) bleibt alles erlaubt, an einer Sternflanke höchstens bis auf den Himmel. Gemessen:
−0,00199 → **+0,00086**.

### Der Messbericht sieht Sternhöfe

Der eigentliche Punkt am obigen Fall ist nicht der eine Fehler, sondern dass ihn nichts bemerkte.
Neu misst `messbericht` die Ringtiefe und `regeln` beanstandet sie. Der Wert ist **relativ zum
Himmelspegel**: der erste Anlauf nahm die −0,005 aus dem *gestreckten* Bild als absolute
Schranke — am linearen Stapel mit −0,00217 wäre die Regel nie angesprungen. Bezogen auf den
Himmel sind es in beiden Fällen rund −6 %.

Die Regel empfiehlt ausdrücklich **nicht** die Regularisierung, weil die nachweislich nichts
bewirkt. Ein Rat ohne Wirkung ist schlimmer als keiner.

### Drizzle und Nachbearbeitung schließen sich nicht mehr aus

`_astro_write` verweigerte Hintergrund-Entfernung, Dekonvolution, Sternkorrektur und Entrauschen,
sobald die Abdeckung Lücken hatte — und ein Drizzle-Stack hat immer welche. Beides zusammen ist
aber genau der empfohlene Weg für unterabgetastetes Material. Der Zuschnitt arbeitet jetzt auch
auf dem Drizzle-Weg (`drizzle_info["weights"]` ist dasselbe wie `stack_info["beitraege"]`) und
läuft **vor** der Abdeckungsprüfung — er schneidet genau die Lücken weg, an denen sie scheitert.

### Zwei Schalter, die es nur auf dem Papier gab

* **`--filter-liste`** stand in der Hilfe („Liste aller Schlüssel: --filter-liste") und scheiterte
  trotzdem **immer** an `the following arguments are required: --input`. Reine Auflistungen
  brauchen jetzt keinen Eingabeordner mehr.
* **`--astro-pcc`** konnte das Regelwerk empfehlen, aber die Oberfläche nicht setzen — das
  Bedienelement gab es, es fehlte nur in der Zuordnungstabelle. Gefunden von der mechanischen
  Prüfung `test_rat_vorschlag`, die genau dafür da ist.

### Bildformeln: vier fehlende Funktionen, Kommandozeile, Rezepte, Berater

`core/pixelmath.py` gab es längst und hängt in der Oberfläche unter „PixelMath: Bildformeln".
Es fehlten aber vier Funktionen, die im Astro-Alltag in fast jedem Ausdruck vorkommen: **`med`**
(`A - med(A)` — den Hintergrund abziehen, der häufigste Ausdruck überhaupt), **`mad`**, **`mtf`**
(die Midtone-Kurve) und **`blur`** (Masken bauen).

Dazu bekam jeder Fehlerfall bisher **dieselbe** Meldung: `med(A)` (ein Tippfehler) und
`__import__("os")` (ein Ausbruchsversuch) wurden beide mit „Unbekannter Bildname oder nicht
erlaubte Rechenoperation" quittiert. Jetzt nennt die Meldung, was tatsächlich nicht ging.

Neu ist außerdem:

* **`--astro-pixelmath AUSDRUCK|REZEPT`** — ein Schritt *im* Ablauf, am linearen Stapel vor
  Farbkalibrierung und Streckung.
* **`--pixelmath`** und **`--pixelmath-liste`** für den Einzelaufruf, plus acht benannte Rezepte
  (`scnr`, `hintergrund-ab`, `sternmaske`, `strecken`, `hoo`, `sho` …).
* **Der Berater darf Formeln vorschlagen.** Das ist verantwortbar, weil `pixelmath` jeden Knoten
  gegen eine Positivliste prüft: Attributzugriff, Indizes, Importe und fremde Funktionen kommen
  nicht durch. Ein Ausdruck vom Sprachmodell kann nichts anrichten, was ein getippter nicht auch
  könnte — die Sicherheit ist baulich, nicht Vertrauenssache. Abgelehnte Vorschläge werden mit
  Begründung genannt, nicht verschluckt.

### `--astro-bg-faktor`

Die Schwelle, ab der eine Aufnahme wegen zu hellem Himmel herausfällt, war fest auf 1,6 verdrahtet
und von außen nicht erreichbar. An M51 gemessen fielen damit zwei ganze Mondnächte heraus — 136
Aufnahmen, 4,5 von 11,3 Stunden. Mit einem höheren Wert plus `--astro-weight` tragen sie
gewichtet bei, statt zu fehlen.

### Die Strichspur-Erkennung hat an echten Daten nie angeschlagen

`analyze_frame` ruft `detect_trail` auf, das Ergebnis landet als `"trail"` im Befund, und
`select_subs` verwirft die Aufnahme daraufhin — die Verkabelung stimmte also. Nur fand die
Erkennung nichts. Über alle 340 M51-Aufnahmen gemessen:

| | Treffer |
|---|---|
| alte Fassung | **0 von 340** |
| neue Fassung | **1 von 340** — genau die eine mit einer Spur, kein Fehlalarm |

Die eine Aufnahme (20230528-025013) trägt eine lehrbuchhafte Satellitenspur quer durchs Bild und
landete als sichtbarer Strich durch die Galaxie im fertigen Stapel.

**Warum sie durchfiel.** Die alte Fassung nahm `np.std` über das ganze Bild als Rauschmaß:

| | |
|---|---|
| Hintergrund | 9,801 |
| robustes Sigma (MAD) | 0,278 |
| `np.std` über alles | **1,548** |
| `np.std` ohne die hellsten 0,47 % der Pixel | **0,253** |

**0,47 % der Pixel — die Sterne — machen die ganze Überhöhung aus**, das hellste Pixel liegt
883 Sigma über dem Hintergrund. `bg + 4·std` ist damit faktisch viermal die Streuung der
Sternhelligkeiten statt viermal das Rauschen. Die Spur mit einem Überschuss von 2,42 (8,7
robuste Sigma) lag bei 12,09, die Schwelle bei 15,99 — darunter. Im ganzen Bild kamen nur 1399
Pixel (0,08 %) über die Schwelle, obwohl allein die Spur rund 1900 Pixel lang ist. Der Fehler
wird größer, je mehr helle Sterne im Feld stehen: die Erkennung war in reichen Feldern am
blindesten.

Neu ist zusätzlich ein **gerichtetes Öffnen** vor der Hough-Abstimmung. Ohne es stehen Tausende
Sterne in der Maske und beherrschen die Abstimmung; eine einzelne dünne Linie geht darin unter.

### Die Normalisierung rechnet nicht mehr dreimal dasselbe

Aufgefallen beim Stapeln von M51 (204 Aufnahmen à 4144×2822, ASI294MC Pro): zwischen der Meldung
`PHASE:stack` und der ersten Fortschrittszeile lagen mehrere Minuten ohne jede Ausgabe. Der
Grund steckte in der Normalisierungsschleife, und es waren drei Dinge auf einmal:

| | vorher | jetzt |
|---|---|---|
| Hintergrund-Median je Aufnahme | 0,545 s — 35 Mio Werte kopieren und sortieren | **0,013 s** über ein Raster von ~200 000 Punkten |
| `first * skal[0]` | 140-MB-Kopie in **jedem** der 204 Durchläufe | einmal vor der Schleife |
| `valid(paths[0])` | je Durchlauf neu einlesen und prüfen (`np.isin` über 11,7 Mio Werte) | zwischengespeichert |

Der Median wurde dabei **zweimal je Aufnahme** exakt gerechnet, einmal davon für einen Wert, der
sich gar nicht ändert. An echten Daten gemessen:

```
exakt     0,03803123      Raster    0,03803252      Abweichung 1,3e-06
Zeit 0,545 s              Zeit 0,013 s              Faktor 42
```

Die Abweichung ist **1770-mal kleiner als das Rauschen des Bildes** (MAD 0,0024) und damit ohne
jede Bedeutung fürs Ergebnis. Zusammen sparte das an dieser Serie rund vier Minuten reine
Rechenzeit, die nichts beitrug.

**Kleine Bilder werden weiterhin exakt gerechnet.** Unterhalb der doppelten Zielpunktzahl greift
die Näherung nicht — dort kostet die Sortierung nichts, und das Verhalten bleibt unverändert.
Deckt die Maske nur einen dünnen Streifen ab, an dem das Raster vorbeiträfe, wird ebenfalls
exakt gerechnet statt einen Wert zu erfinden.

### Eine ganze Nacht fällt nicht mehr unbemerkt heraus

An echten Daten gefunden (M51, 340 Aufnahmen, ASI294MC Pro, 11,3 Stunden aus 5 Nächten):

| Nacht | Gain | Subs | Himmelshintergrund | behalten |
|---|---|---|---|---|
| **2023-04-06** | **120** | **136** | **0,1305** | **0 / 136** |
| 2023-04-21 | 130 | 23 | 0,0390 | 23/23 |
| 2023-04-22 | 130 | 91 | 0,0370 | 91/91 |
| 2023-05-27 | 130 | 14 | 0,0470 | 14/14 |
| 2023-05-28 | 130 | 76 | 0,0440 | 76/76 |

Der 6. April 2023 war Vollmond, der Himmel dort 3,4-mal so hell wie in den anderen Nächten —
die Verwerfung ist sachlich richtig. Das Protokoll schrieb dazu **136 Einzelzeilen** „heller
Hintergrund" und nirgends, dass damit eine **ganze Nacht** fehlt: viereinhalb von elf Stunden.
Wer nicht alle 340 Zeilen liest, hält die Gesamtbelichtung weiter für 11 Stunden.

Neu steht dort eine Zeile, die das Muster nennt:

```
Die Nacht 2023-04-06 faellt VOLLSTAENDIG heraus: alle 136 Aufnahmen verworfen.
Ist das nicht gewollt, war der Himmel dort vermutlich heller (Mond) — dann
diese Nacht getrennt stapeln statt sie zu verlieren.
```

Auch eine Nacht, von der weniger als die Hälfte übrig bleibt, wird genannt. Bei nur einer Nacht
in der Serie schweigt die Meldung — dann ist „eine Nacht fällt heraus" keine nützliche Aussage.

### Die Vorprüfung prüft jetzt auch die Verstärkung

`GAIN` wurde längst aus den Kopfdaten gelesen und **nie ausgewertet**, obwohl Kamera,
Belichtung, Bildgröße, Temperatur und Blickrichtung alle geprüft werden. Bei denselben
M51-Daten steckten zwei Verstärkungen im selben Ordner — 136× Gain 120, 204× Gain 130 — und
nichts sagte es.

Die Verstärkung bestimmt, wie viele Elektronen hinter einem Zahlenschritt stehen: derselbe
Himmel ergibt dann verschiedene Werte, Darks passen nur zu einem Teil, und die
Ausreißer-Erkennung vergleicht Aufnahmen mit verschiedenem Rauschverhalten miteinander. Fehlt
das Feld im Header, löst weiterhin nichts aus — eine Nicht-Messung darf keinen Befund erzeugen.

### Der Astro-Stapel wird auf die volle Beitragszahl zugeschnitten

Beim Ausrichten wandern die Aufnahmen gegeneinander. Am Bildrand tragen darum nur wenige Subs
bei, und diese Pixel rauschen entsprechend stärker. An einem echten Stapel gemessen (IC 434,
133 von 224 Subs, Seestar S30): die äußeren 5 px rauschten **1,6-mal** so stark wie die Mitte,
bei 80 px noch 1,3-mal — nach dem Strecken ein deutlich sichtbarer blau-roter Saum.

`--autocrop` ist als Standard-an dokumentiert, wurde im Astro-Modus aber **überhaupt nicht
angewandt** (nur im Makro- und Mosaik-Modus). Die Abdeckungsmaske ist binär (nur „mindestens
eine Aufnahme“) und sieht den Abfall gar nicht; die Beitragszahl je Pixel wurde beim Stapeln
berechnet und weggeworfen. Sie wird jetzt zurückgegeben (`sigma`, `winsor`, `linearfit`) und
trägt den Zuschnitt.

Der Saum verdirbt nicht nur den Anblick, sondern auch die **Messung** — und damit den Rat, den
das Regelwerk daraus ableitet. Deshalb wird jetzt zugeschnitten, *bevor* der Messbericht
entsteht. Am selben Stapel gemessen:

| | vorher | nachher |
|---|---|---|
| Bildgröße | 1080 × 1920 | 991 × 1790 |
| Helligkeitsverlauf | 41,9 % | **30,3 %** |
| G/R am oberen Rand | 0,680 | **1,003** |
| G/R in der Mitte | 0,963 | 0,955 |
| Rauschen am Rand | 1,6-fach | **1,1–1,25-fach** |

**Drei Anläufe waren falsch**, alle drei stehen als Test in
`tests/test_astro_zuschnitt.py`:

1. Zeilen nehmen, in denen *jedes* Pixel genug Beiträge hat. Die Sigma-Rejection verwirft aber
   überall verstreute Einzelpixel — damit qualifizierte sich keine einzige Zeile, und der
   Zuschnitt tat **wortlos nichts**.
2. Der Median je Zeile und je Spalte. Robust gegen die Löcher, aber bei **Bildfeldrotation**
   blind: der Seestar steht azimutal, das Feld dreht sich, und die dünnen Stellen sitzen dann an
   den *Enden* der Zeilen — der Median in ihrer Mitte merkt davon nichts. Das war der
   Rest-Blaustich, der links und rechts im fertigen Bild blieb (G/B 0,78 gegen 1,00 in der
   Mitte).
3. Von außen immer die dünnste der vier Kanten abtragen. Eine dünne **Ecke** gehört zu zwei
   Kanten; die betroffene Kante sieht darum dauerhaft schlecht aus und wird bis zur
   Flächengrenze abgehobelt. An einer Karte ganz *ohne* Rotation blieb so ein senkrechter
   Streifen übrig.

Richtig — und exakt lösbar statt geraten — ist das **größte achsenparallele Rechteck** innerhalb
der gut abgedeckten Fläche (Histogramm-Verfahren, O(h·w), 0,05 s bei 4144×2822). Verstreute
Rejection-Löcher werden vorher mit einem 3×3-Median weggeräumt: an einer gleichmäßigen Karte mit
3,3 % Löchern steigt das Minimum dadurch von 18 auf 60 von 60, während eine lineare Rampe
unverändert bleibt.

Damit steuert die Schwelle die **Qualität**, und die Fläche ergibt sich:

| Bildfeldrotation | verbleibende Fläche | Rauschen an der dünnsten Stelle |
|---|---|---|
| 0° | 90,9 % | 1,14-fach |
| 8° | 78,1 % | 1,15-fach |
| 20° | 58,3 % | 1,14-fach |

Zum Vergleich derselbe Fall mit 8° und dem Median-Verfahren: 90,6 % Fläche, aber **1,44-faches**
Rauschen. Das Protokoll nennt jetzt beides — wieviel Fläche blieb und wie stark die dünnste
Stelle noch rauscht. Jeder Weg, auf dem nicht zugeschnitten wird, sagt das ebenfalls.

### Die Ausrichtung prüft ihr Ergebnis gegen die Physik

`_estimate_star_transform_robust` nahm jede Abbildung an, sobald RANSAC drei Punktpaare fand —
und drei Paare findet man in zwei Sternfeldern fast immer zufällig. Das Ergebnis war darum keine
Absage, sondern ein **erfundener Treffer**, und der ist gefährlicher als ein Fehlschlag, weil er
sich wie ein Erfolg meldet. Gemessen an Seestar S30 (3,99 Bogensekunden je Pixel) gegen
ASI533MC Pro (0,776), Maßstabsverhältnis 5,14:

| Versuch | Ergebnis |
|---|---|
| ASI533 nach Seestar, direkt | „ok“, Maßstab **0,5826** — erwartet war 0,195 |
| Seestar nach ASI533, direkt | keine Ausrichtung |
| dieselben Daten vorskaliert | 4 von 4 „ok“, Restmaßstab 3,05 / **0,996** / 2,72 / 4,24 |

Also eine richtige Ausrichtung und drei erfundene, alle ununterscheidbar gemeldet. Neu prüfen
`transform_kennwerte` und `transform_plausibel` den gefundenen Maßstab gegen den erwarteten
(1,0 bei gleicher Ausrüstung, sonst aus den Kopfdaten). Alle drei Fehltreffer werden verworfen,
die richtige Ausrichtung bleibt. Feldrotation bis 179 Grad und Maßstabsdrift bis 15 % gehen
unverändert durch — der Seestar steht azimutal, Bildfeldrotation ist dort der Normalfall.

**Kameras und Teleskope mischen geht damit noch nicht.** Die Vorskalierung aus den Kopfdaten
allein reicht nicht; sie erzeugt drei Fehltreffer auf einen Treffer. Neu ist nur, dass diese
Fehltreffer jetzt auffallen, statt still ins Ergebnis zu wandern.

### Das Regelwerk empfiehlt nicht mehr, was gerade gelaufen ist

Ein Lauf mit `--bg-extract` entfernte den Hintergrund und riet danach, die
Hintergrund-Entfernung einzuschalten — mit `--bg-extract`. Wer folgt, rechnet 20 Minuten neu und
bekommt exakt dasselbe Bild.

Die Ursache ist die Reihenfolge: `_astro_write` bindet `result = astro.background_extract(result)`
nur lokal, der Messbericht des Aufrufers sieht also den Stapel **vor** der Entfernung. Die
gemessenen 16,1 % Verlauf sind echt — nur eben am Rohstapel. `regeln.pruefen` nimmt darum jetzt
`bereits=[…]` mit den angewandten Schaltern entgegen; ein Rat auf einen bereits gesetzten
Schalter wird zum Hinweis herabgestuft, der das dazusagt, statt eine Handlung zu empfehlen. Der
Befund selbst verschwindet nicht.

### Siril-Brücke findet ihre Skripte auf Windows

`_scripts_dir()` kannte nur die Pfade von macOS und Linux. Siril 1.4 legt seine Python-Skripte
auf Windows unter `%LOCALAPPDATA%/siril-scripts` ab. An einer echten Installation (Siril 1.4.2)
nachgesehen: **58 Skripte lagen da, gefunden wurden 0** — die ganze Brücke tat auf Windows
wortlos nichts. Jetzt werden `LOCALAPPDATA` und `APPDATA` mitgeprüft.

Zur Lizenzfrage, je Datei gezählt statt je Sammlung: die Sammlung steht unter MIT (Team
Free-astro), die einzelnen Dateien nicht — **52 mal GPL-3.0(-or-later), 4 mal MIT, 2 ohne
Angabe**. ForgePix *steuert* Siril nur von außen an und bündelt nichts; dafür braucht es keine
Lizenzverträglichkeit.

### Die Szenenbank nimmt die Kameras reihum

Der Bau sortierte die Serien streng nach Sub-Anzahl absteigend. Der Seestar S30 nimmt sehr viele
kurze Aufnahmen, seine Serien standen damit alle vorn. Gemessen an den ersten sechs Serien von
Szenenbank v2: **96 Kacheln Seestar gegen je 24 der beiden ZWO-Kameras**, also 4:1:1.

Das ist kein Schönheitsfehler: ein Entrauscher lernt das Rauschprofil des Sensors, den er am
häufigsten sieht. ForgePix soll für alle Astrofotografen taugen, nicht nur für die mit derselben
Kamera. Serien werden jetzt reihum aus jeder Kamera genommen — damit stimmt das Verhältnis zu
*jedem* Zeitpunkt, was bei Läufen zählt, die Stunden dauern und unterbrochen werden. Neu
außerdem `--max-je-kamera N`, das eine Kamera deckelt; fortgesetzte Läufe zählen dabei mit.

### Das Hintergrund-Verfahren ist jetzt in der Oberfläche wählbar

`--astro-bg-backend {own,graxpert}` gab es nur auf der Kommandozeile. In der Oberfläche war
GraXpert allein als **separates Werkzeug für das fertige Bild** erreichbar, nicht als Verfahren
*während* des Laufs. Neben „Hintergrund entfernen" steht jetzt eine Auswahl: eingebaut
(RBF/DBE-Stil) oder GraXpert.

Aufgefallen bei einem Vergleich aller 157 Kommandozeilen-Optionen mit dem, was die Oberfläche
erzeugen kann. 27 sind dort nicht erreichbar; die meisten zu Recht (Hilfsbefehle wie
`--filter-liste`). Zwei ganze Bereiche haben allerdings **gar keinen** Zugang: **Photometrie**
(`--photometrie --stern --vergleich --blende --aavso …`) und **Lucky Imaging** (`--lucky …`).
Beides funktioniert auf der Kommandozeile und ist in der Oberfläche nicht vorhanden.

### Eine Kommandozeilen-Option ohne jede Wirkung

Eine mechanische Prüfung aller **157** Optionen darauf, ob ihr Ziel überhaupt irgendwo gelesen
wird, hat genau eine gefunden: **`--astro-banding-vertical`**. Sie stand in der Hilfe („Banding
spaltenweise statt zeilenweise korrigieren"), wurde von argparse angenommen — und nirgends
ausgewertet. `astro.fix_banding` kann die Richtung seit jeher, der Wert wurde nur nie
durchgereicht.

Gemessen, warum das zählt:

| Bild mit Spalten-Banding | Spaltenstreuung |
|---|---|
| vorher | 0,01082 |
| zeilenweise korrigiert | **0,01082** (exakt nichts) |
| spaltenweise korrigiert | **0,00317** (−71 %) |

Wer Spalten-Banding hatte, setzte die Option und bekam keinerlei Wirkung — ohne dass irgendwo
etwas dagegen sprach. Die Richtung wird jetzt bis zur Korrektur durchgereicht, auf beiden
Stapelwegen (normal und Drizzle). Die Prüfung selbst ist als Test geblieben: eine Option, die
niemand liest, ist ein Versprechen ohne Wirkung.

### Der Astro-Modus hat `--export` und `--web-jpg` ignoriert

Beide Optionen stehen in der Hilfe, werden angenommen — und taten im **Astro-Modus** nichts.
Kein Export, keine Meldung. `run_lucky` und `run_hdr` riefen `export_web_jpg`, aber nicht
`export_targets`.

| Betriebsart | `--web-jpg` | `--export` |
|---|---|---|
| Makro (`run_own_engine`) | ✓ | ✓ |
| Langzeit | ✓ | ✓ |
| Mosaik | ✓ | ✓ |
| Lucky Imaging | ✓ | **fehlte** |
| HDR | ✓ | **fehlte** |
| **Astro** | **fehlte** | **fehlte** |

Beide laufen jetzt in allen sechs Betriebsarten, und ein Test prüft das für jede einzeln.

**Exportiert wird nur das fertige Bild.** Im Astro-Ergebnisordner liegen daneben die linearen
Zwischenstände (16- und 32-bit-TIFF) und die Abdeckungsmaske; ohne diese Einschränkung entstanden
daraus ein `..._linear_32bit_instagram.jpg` und ein 12-MB-`..._linear_print.tif`, beide praktisch
schwarz. An echten Daten geprüft: jetzt genau sechs Dateien, alle mit Bildmittel 58–59 statt 0.

Außerdem nimmt `export_targets` jetzt auch eine Zeichenkette an. Aus argparse kommt eine Liste;
wer versehentlich `"instagram,web"` übergibt, ließ die Schleife über **Buchstaben** laufen — kein
bekanntes Ziel, kein Export, keine Meldung.

### Trainingsserien: gebinnt und ungebinnt gehören nicht zusammen

Im Ordner `owl` liegen 1504×1504 und 3008×3008 nebeneinander, dieselbe Nacht, dieselbe
Belichtungszeit. Die Referenz war zufällig die kleine, und alle großen fielen beim Stapeln als
„nicht ausrichtbar" heraus: **57 von 59 Aufnahmen**. Die Bildgröße gehört damit in den
Seriengrundschlüssel — getrennt ergeben dieselben Daten eine brauchbare Serie mit 57 Aufnahmen.

Ein Stapel aus zwei Aufnahmen ist außerdem kein tiefer Stapel — die Szenenbank lebt davon, dass
das Rauschen weggemittelt ist, und bei zwei Aufnahmen sinkt es nur um den Faktor 1,4. Aus der
`owl`-Serie wurden trotzdem 24 Kacheln erzeugt. Serien, von denen weniger als acht Aufnahmen
übrig bleiben, werden jetzt übersprungen, mit Begründung im Protokoll.

### Kometen-Stacking: es hat eine Bahn erfunden

Der Modus richtet auf den **Kern** aus statt auf die Sterne. Dafür legt er eine Gerade durch die
hellsten „bewegten" Flecken — **auch wenn diese Flecken quer über das Bild springen**. An echten
Daten (C/2024 E1, 9 Aufnahmen über 4 Minuten) kam dabei heraus:

| Messwert | Wert | plausibel wäre |
|---|---|---|
| mittlerer Abstand zur Geraden | **422,7 px** | 1–2 px |
| „Wanderung" über die Serie | **640,9 px** | Bruchteile eines Pixels in 4 Minuten |
| Verschiebung der letzten Aufnahme | **(−231, −598) px** | — |

Das Ergebnis sah aus wie ein Kometen-Stack und war Unsinn. Jetzt wird die Bahn geprüft: liegt der
mittlere Abstand über 6 px oder ist die Wanderung größer als die Bilddiagonale, gilt sie nicht als
Kernbahn und es wird normal gestapelt — mit Begründung im Protokoll, nicht still.

**Die erste Fassung dieser Prüfung war selbst falsch** und ist an denselben Daten aufgeflogen: sie
erlaubte einen Rest von `0,2 × Wanderung` und lief damit in die eigene Falle, weil eine
Unsinns-Bahn eine riesige Wanderung erzeugt, die die Toleranz mit anhebt. 387,5 px Rest wurden
gegen 395 px Toleranz geprüft und durchgelassen. Der Rest wird jetzt absolut geprüft.

**Die Zeitachse war ebenfalls falsch.** Die Bahn wurde über registrierte TIFF-Kopien gerechnet,
die kein `DATE-OBS` tragen — also über die Bildnummer, obwohl die Zeitstempel in den Originalen
stehen. Bei Wolkenpausen oder verworfenen Aufnahmen sitzt der Kern damit falsch. Die Originale
werden jetzt mitgegeben, zugeordnet über den Index im Dateinamen.

### Das Regelwerk gab beim Kometen-Stacking schädlichen Rat

Bei diesem Modus **sollen** die Sterne Striche sein — das ist sein Zweck. Das Regelwerk sah
„Rundheit 1,63" und empfahl `--astro-synthstar`, was genau dieses Ergebnis zerstört hätte.
Außerdem verzerren die Striche die Messung des Hintergrunds: Rauschen 0,010 statt 0,0003 und ein
Helligkeitsverlauf von 133 % bei einem Bild, das nur Striche enthält — beides führte zu Rat über
etwas, das nicht gemessen wurde.

Sternform, Helligkeitsverlauf und Strichspuren werden in diesem Modus nicht mehr beurteilt, und
ein Hinweis sagt warum. Maßgeblich ist dabei, was **tatsächlich** passiert ist: wird mangels
Kernbahn normal gestapelt, gelten die Regeln wieder.

### Die Vorprüfung nennt den Zeitraum

Die Gesamtbelichtung sagt nicht, über welche Zeit aufgenommen wurde. Für Kometen ist genau das
entscheidend. An den echten Daten: 3,5 Minuten Belichtung, aber 4 Minuten 23 Sekunden Zeitraum —
in dieser Zeit bewegt sich ein Komet bei 3,99 "/px um Bruchteile eines Pixels.

### Die Sub-Bewertung schaltete sich selbst ab

`analyze_frame` setzt für eine Aufnahme ohne gefundene Sterne die Platzhalter **FWHM 99,0** und
**Exzentrizität 9,0**. Das heißt „nicht gemessen", nicht „sehr unscharf". Diese Werte gingen aber
in die Mediane ein, an denen die Schwellen hängen — und schalteten genau die Prüfungen ab, die
gebraucht werden. Bei 6 bewölkten von 8 Aufnahmen gemessen:

| Prüfung | Median mit Platzhaltern | Bedingung | greift? |
|---|---|---|---|
| wenige Sterne | 0 | `med_stars > 0` | **nein** |
| unscharf | 99,0 | `99 > 1,5 × 99` | **nein** |
| längliche Sterne | — | `9,0 > 1,7` | ja — aber zufällig |

Die bewölkten Aufnahmen fielen also **nur durch Zufall** heraus, weil der Platzhalter 9,0 über
der Elongations-Schwelle liegt. Wäre er 1,0 gewesen, wären alle sechs im Stapel gelandet. Und die
Begründung war falsch: „längliche Sterne (Elongation 9,00) — Guidingfehler" für eine Aufnahme, die
gar keine Sterne hat — das schickt den Benutzer die Nachführung prüfen, obwohl Wolken schuld sind.

Die Vergleichswerte kommen jetzt nur aus Aufnahmen, in denen tatsächlich Sterne gefunden wurden,
und eine sternlose Aufnahme bekommt ihren eigenen, richtigen Grund. Nachgemessen an einer Serie
aus 2 scharfen, 2 unscharfen und 6 sternlosen Aufnahmen: vorher kamen die unscharfen durch, jetzt
bleiben nur die scharfen übrig.

### Der Mosaik-Modus konnte keine FITS lesen

`cv2.imread` liest keine FITS und gibt `None` zurück. Die Kacheln wurden danach still verworfen,
und `stitch` meldete „Mindestens 2 überlappende Kacheln nötig" — eine Aussage über die
Überlappung, obwohl das Problem das **Lesen** war. Damit scheiterte **jeder** Mosaik-Lauf mit
Astro-Daten, denn FITS ist das Format, in dem Astrokameras aufnehmen. An echten
Seestar-Mosaikdaten (M 31, 124 Kacheln) geprüft.

FITS-Kacheln werden jetzt über den eigenen Leser geholt und für das Zusammensetzen gestreckt —
eine lineare Aufnahme in 8 Bit ist fast schwarz, darin findet kein Merkmalsdetektor etwas. Nicht
lesbare Kacheln werden gezählt und genannt statt stillschweigend verworfen.

**Zweiter Fehler an derselben Stelle: ein erwartbarer Fehlschlag kam als Traceback.** Auf einem
Sternfeld schätzt der Panorama-Zusammensetzer die Brennweite aus Merkmalspaaren; ohne Textur geht
das gründlich daneben. An den echten Daten wollte er **2,7 TB** belegen. Der Benutzer fand einen
`cv2.error`-Traceback im Protokoll. Jetzt steht dort, was los ist: der Panorama-Weg ist für Mond
und Sonne gedacht (viel Oberflächenstruktur), für Deep-Sky-Kacheln ist der Astro-Stapel mit
Sternausrichtung der richtige Weg. Alle Fehler des Moduls sind jetzt `ForgePixFehler` und
erscheinen als Zeile statt als Traceback-Wand.

### „Zu wenige Bilder" sagt jetzt, wo die Bilder liegen

Der Seestar legt das fertige Ergebnis in `<Objekt>/` und die Einzelaufnahmen in `<Objekt>_sub/`.
Wer den erstgenannten wählt, hat oft genau **eine** Datei und las nur „Zu wenige Bilder für
Astro" — während nebenan bis zu **362 Aufnahmen** liegen. Im Bestand haben **18 von 21** solcher
Ordner einen brauchbaren Nachbarn. Der wird jetzt genannt.

### 35 von 70 Ordnern liessen sich gar nicht öffnen

`fits_lights` überspringt Dateien, deren Name mit `Stacked_` oder `DSO_Stacked_` beginnt — damit
ein fertiges Ergebnis nicht zusammen mit seinen eigenen Einzelaufnahmen noch einmal eingerechnet
wird. Die Absicht ist richtig, die Wirkung war es nicht: enthält ein Ordner **nur** solche
Ergebnisse, blieb nichts übrig, und der Lauf endete mit „Zu wenige Bilder für Astro" — ohne ein
Wort darüber, dass es Dateien gab.

An Alfreds Bestand gemessen betraf das **35 von 70 Ordnern**. Und die Gefahr, gegen die der Filter
schützt, tritt in diesem Layout **kein einziges Mal** auf: der Seestar legt seine Subs in
`<Objekt>_sub/` und das Ergebnis in `<Objekt>/` — es gab keinen gemischten Ordner.

Enthält ein Ordner nur fertige Stapel, werden sie jetzt benutzt und zu einem tieferen Bild
zusammengefasst; das steht im Protokoll. Liegen Subs daneben, bleibt es beim Auslassen — auch das
wird gesagt, statt still zu geschehen.

### Die Gesamtbelichtung fertiger Stapel war um Faktor 66 zu klein

Der Seestar schreibt `STACKCNT` und `TOTALEXP` in seine Ergebnisse. Der Bericht las nur `EXPTIME`
und meldete für sechs zusammengefasste M-42-Ergebnisse **„3 Minuten Gesamtbelichtung"** —
tatsächlich stecken darin 11940 s, also **199 Minuten aus 398 Einzelaufnahmen**.

Getrennt gehalten: das **Rechnen** benutzt weiterhin `EXPTIME`. Ein fertiger Stapel ist der
Mittelwert seiner Subs und hat denselben Signalpegel wie ein einzelner Sub; wer ihn auf `TOTALEXP`
hochskalierte, machte ihn um die Sub-Anzahl zu hell. Nur der **Bericht** rechnet mit der wahren
Gesamtbelichtung.

### Vorprüfung erkennt verschiedene Bildgrößen

Im selben Ordner lagen 1080×1920 und 2160×3840 nebeneinander — der Seestar schreibt neben dem
normalen Ergebnis auch ein größeres. Das steht in `NAXIS1`/`NAXIS2` und wird jetzt vor dem Lauf
gemeldet, statt erst beim Stapeln aufzufallen.

### Langzeitbelichtung: das Dreiecks-Matching fehlte in der Ausrichtungskette

`longexp._star_affine` versuchte Offset-Voting und fiel dann direkt auf ORB zurück — der
mittlere Schritt, das Dreiecks-Matching, fehlte. Ausgerechnet dort zählt er am meisten, weil
eine **nicht nachgeführte** Serie die größte Feldrotation überhaupt hat. An fünf Subs einer
echten Serie gemessen (IC 434, bis −27,6° Drehung): **alte Kette 1 von 5, neue Kette 5 von 5.**
ORB fing keinen einzigen auf — auf einem Sternfeld ohne Textur ist es deutlich schwächer.

Die Kette ist jetzt dieselbe wie beim Astro-Stapeln: Offset-Voting → Dreiecks-Matching → ORB.

### Photometrie: die Sterne wanderten aus der Blende, gemessen wurde trotzdem

Die Koordinaten von Ziel- und Vergleichsstern galten **starr für jede Aufnahme**; gesucht wurde
nur im Umkreis von etwa 1,5 Blendenradien. An zwanzig echten Aufnahmen (IC 417, Seestar S30)
wanderten die Sterne um **112 px** bei 7,5 px Suchradius — es kamen **3 von 20 Messpunkten**
zustande.

Und das war noch der gute Fall. Wer stur an der alten Stelle misst, trifft irgendwann den
Nachbarstern oder halb daneben und bekommt einen Fluss, der plausibel aussieht: **eine glatte,
erfundene Lichtkurve**. Bei einer Funktion, deren Zweck eine AAVSO-Meldung ist, ist das der
schlimmstmögliche Fehler.

Jetzt wird jede Aufnahme mit der vorhandenen, getesteten Registrierung auf die erste bezogen und
die Koordinaten werden mitgerechnet. Lässt sich eine Aufnahme nicht ausrichten, wird ab der
zuletzt gefundenen Position gesucht und das gemeldet. Dieselbe Serie danach: **14 von 20**. Der
gemessene Versatz steht im Protokoll und im Ergebnis.

**Zweiter Fehler im selben Modul.** Die Flüsse der Vergleichssterne wurden *während* der Schleife
eingetragen und beim ersten Fehlschlag abgebrochen — die Listen liefen unterschiedlich lang, und
die Bedingung für die Streuung (gleiche Länge) war auf echten Daten nie erfüllt. Gemeldet wurde
dann „nicht bestimmbar (nur ein Vergleichsstern)", obwohl drei angegeben waren: eine falsche
Begründung für eine Zahl, die es hätte geben müssen. Jetzt steht dort **0,1388 mag** — die
ehrliche Messgenauigkeit, die der Docstring verspricht.

Gemessen über die Driftstärke (synthetische Serie, 200×200 px): 0 px r=0,97 · 10 px r=0,98 ·
30 px r=0,99 · 60 px r=0,59 (ab dort verlassen die Vergleichssterne das Bild).

### Die Vorprüfung erkennt zwei Ziele in einem Ordner

Derselbe stille Fehler, der die Trainingsserien verdorben hat, trifft auch den Benutzer: liegen
Aufnahmen von zwei Objekten in einem Verzeichnis, laufen sie in denselben Stapel, und die des
zweiten Ziels fallen als „nicht ausrichtbar" heraus — ohne dass jemand erfährt, dass es sie gab.
Die Vorprüfung achtete bisher auf Kamera und Filter, aber nicht auf die Richtung.

Jetzt steht die Spanne der Ausrichtungen im Bericht, und über einem Grad gibt es einen kritischen
Befund. An einem echten Ordner geprüft: **8,99 Grad** erkannt und gemeldet, bevor die Rechenzeit
anfängt. Eine geditherte Serie desselben Ziels zeigt 0,00 Grad und löst nichts aus.

### Serien werden nach Himmelsrichtung getrennt

Beim Bau der Szenenbank fiel eine Serie auf, die 76 % ihrer Aufnahmen als „nicht ausrichtbar"
verlor, während neun andere keine einzige verloren. Die Ursache stand im Header: **RA/DEC
springen von (202,47 | 47,19) auf (210,74 | 54,29)**, also rund 11 Grad. Im Ordner `whirl` liegen
Aufnahmen von **fünf verschiedenen Zielen**, teils in derselben Nacht mit derselben
Belichtungszeit. Ohne die Richtung im Schlüssel landeten sie in einer Serie — und die Aufnahmen
des zweiten Ziels wurden weggeworfen. Sie sind aber nicht schlecht, sie zeigen etwas anderes.

Gruppiert wird jetzt zusätzlich nach der Himmelsrichtung, und zwar **nach Winkelabstand statt
nach Raster**. Eine Rasterung nach `round(ra / 0,5)` zerschneidet ein Feld genau dann, wenn es
auf einer Zellgrenze liegt — genau passiert: RA 210,75 und 210,80 landeten in den Zellen 421 und
422, aus 84 zusammengehörenden Aufnahmen wurden 55 und 29. Der Abstand wird als echter
Winkelabstand gerechnet, mit Kosinus der Deklination und über den Nullpunkt hinweg.

Toleranz 0,5 Grad: Dithering und Nachführfehler bewegen sich im Bogenminutenbereich, ein
Mosaik-Feld oder ein neues Ziel dagegen um Grad. Fehlt RA/DEC im Header, wird wie bisher
gruppiert und das steht im Protokoll.

Am Ordner `whirl` gemessen: statt sechs Serien mit hohem Verlust jetzt **elf saubere Serien mit
634 Aufnahmen**; die zerschnittenen Felder sind wieder zusammen (55 + 29 → 94, 110 + 30 → 140).

### Live-Stacking: 4 von 10 Aufnahmen, und 231 Meldungen für 10 Dateien

Am echten Live-Lauf aufgefallen (IC 417, 10 Seestar-Aufnahmen, nachgeschoben wie in der
Nacht). Zwei Fehler, die zusammen den ganzen Modus unbrauchbar machten:

**Die Ausrichtung konnte nur verschieben.** Der Live-Stapler nahm `_estimate_star_shift`. Der
Seestar steht azimutal — nach vier Aufnahmen lehnte er jede weitere ab. Schlimmer noch: bei
kleinen Drehwinkeln gibt dieses Verfahren gar kein „geht nicht" zurück, sondern eine
**falsche Verschiebung** (an einer 8°-Drehung gemessen: 3,8 / 6,3 px). Es lehnt den Frame also
nicht ab, es registriert ihn falsch, und der Stapel bekommt doppelte Sterne, ohne dass sich
etwas meldet.

**Abgelehnte Aufnahmen wurden endlos wiederholt.** Der Beobachtungsmodus merkte sich nur
*erfolgreiche* Aufnahmen. Ein Frame, der sich nie ausrichten lässt, wurde damit alle zwei
Sekunden neu gerechnet — 231 identische Meldungen im Protokoll für zehn Dateien. `hinzufuegen`
unterscheidet jetzt drei Fälle: aufgenommen, endgültig abgelehnt, und „später noch einmal" für
eine Datei, die gerade erst geschrieben wird. Nur der letzte Fall wird wiederholt.

Derselbe Lauf nach der Reparatur: **10 von 10 Aufnahmen im Stapel, keine einzige
Wiederholungsmeldung.**

### Sternform wird am Stapel gemessen, nicht an einem Sub

Der Messbericht nahm FWHM und Rundheit von einem Einzelbild, weil die getestete Analyse einen
Dateipfad braucht. Das führte zu falschen Ratschlägen: an sechs echten Seestar-Serien lag die
Rundheit der Subs bei 1,63 bis 1,66, die des fertigen Stapels aber bei **1,26 bis 1,37**. Die
Regelschwelle liegt bei 1,6 — das Regelwerk empfahl also in **vier von sechs Fällen**
`--astro-synthstar`, eine Maßnahme, die die Photometrie unbrauchbar macht, für Bilder ohne
verzogene Sterne. Die Ausrichtung mittelt die Verformung der Einzelaufnahmen weg; der Stapel ist
das richtige Messobjekt. Er wird dafür kurz in eine temporäre Datei geschrieben.

An IC 417 nachgemessen: Rundheit 1,65 (Sub) gegen 1,40 (Stapel), und die falsche Empfehlung ist
verschwunden.

### Zwei Fehler in der Kalibrier-Erkennung über die Kopfdaten

Die Suche nach Kalibrierbildern über den FITS-Header löst ein echtes Problem: wer seine Darks
lose zwischen den Lights liegen hat oder den Ordner „Kalibrierung 2026-09" nennt, bekam
stillschweigend eine unkalibrierte Verrechnung. Zwei Fehler machten diesen Weg unbrauchbar.

**Er stürzte beim ersten Treffer ab.** `_autodetect_calibration` gibt zwei Formen zurück: einen
Ordnerpfad aus der Namenssuche oder eine **Dateiliste** aus der Header-Suche. Die Meldung danach
rief `os.path.basename(val)` für beide — bei einer Liste starb der ganze Lauf mit
`expected str, bytes or os.PathLike object, not list`. Da die Header-Suche nur greift, wenn die
Ordnersuche nichts fand, war der Absturz die einzig mögliche Folge eines Treffers: **der Weg
wurde nie durchlaufen.**

**Er nahm fremde Kalibrierbilder.** Gesucht wird im übergeordneten Ordner, und zwar rekursiv —
wer `D:\astro\M31` wählt, durchsucht damit `D:\astro` mit allen anderen Objekten, Kameras und
Belichtungszeiten. Die Treffer landeten ungeprüft in der Liste, und der Lauf starb anschliessend
an `calibration_metadata.validate` mit „Kalibrierung/Aufnahmeserie passt nicht" — statt einfach
ohne Kalibrierung weiterzurechnen. Genau das ist beim Entwickeln passiert: Testdateien im
übergeordneten Ordner haben einen ganz anderen Test zum Absturz gebracht.

Jetzt werden nur Kalibrierbilder genommen, die zu **diesen** Lights passen: gleiche Kamera,
gleiche Sensorgröße, bei Darks dieselbe Belichtungszeit (±0,5 s), bei Flats derselbe Filter.
Passt nichts, steht das im Protokoll und es wird ohne gerechnet. Ein Dark der falschen Länge ist
dabei die tückischste Sorte — es zieht den falschen Dunkelstrom ab, und im fertigen Bild sieht
man das nicht.

### Kritische Vorprüfungs-Befunde erscheinen in der Oberfläche

Ein kritischer Befund stand bisher nur im Protokoll. Wer zwei Kameras in einem Ordner hat, soll
das nicht erst nach zwanzig Minuten Rechenzeit in einem Text finden, den er ohnehin nicht liest —
jetzt erscheint er als roter Balken unter dem Bild, solange der Lauf noch läuft. Ohne Knopf: zwei
Kameras trennt man, indem man die Aufnahmen trennt, nicht mit einem Schalter.

### Vorprüfung: was in den Kopfdaten steht, muss man nicht errechnen

Das Regelwerk urteilt über den fertigen Stapel. Für einen Teil der Befunde ist das zu spät: dass
nur vier Aufnahmen da sind, dass zwei Kameras im Ordner liegen oder dass Ha und L gemischt
wurden, steht in den FITS-Kopfdaten. Das nach zwanzig Minuten Rechnen zu erfahren, ist eine
vermeidbare Enttäuschung.

`core/vorpruefung.py` liest vor dem Stapeln nur Kopfdaten — kein einziges Bild, Sekunden statt
Minuten — und stellt Anzahl, Kamera, Filter, Belichtung, Temperaturspanne und Nächte voran. Bei
sehr vielen Aufnahmen wird gleichmäßig ausgedünnt; die Gesamtzahl bleibt richtig.

Zwei Befunde zählen dabei mehr als die übrigen, weil sie **still** danebengehen:

- **Mehrere Kameras in einer Serie** (kritisch). Verschiedene Sensoren haben verschiedene
  Pixelmaßstäbe und damit verschieden breite Sterne. Der Stapel läuft durch, das Ergebnis sieht
  aus wie ein Bild, und die Sterne sind Matsch — nichts daran meldet sich von selbst.
- **Azimutale Montierung mit `--astro-align shift`.** Der Seestar dreht sein Bildfeld im Lauf der
  Nacht; siehe die Messung oben. Gemeldet wird das nur, wenn reine Verschiebung ausdrücklich
  eingestellt ist — im Standard (`rotate`) ist alles in Ordnung.

An echten Daten geprüft: „5 Aufnahmen, 2 Minuten gesamt · Seestar S30 · IRCUT · 30 s · 14,6 bis
18,3 Grad · 2025-12-26 bis 2025-12-27" plus zwei Hinweise, alles vor dem ersten gelesenen Bild.

### Stufe 4: die lokale KI wird gefunden statt mitgeliefert

ForgePix liefert **kein** Sprachmodell mit. Das Programm ist rund 30 MB groß; ein brauchbares
kleines Modell liegt bei 300 bis 900 MB, also beim Zehn- bis Dreißigfachen. Das zahlte auch die
Mehrheit mit, die nie einen freien Wunsch eintippt. Ein Modell ist etwas, das man **anbietet**.

Neu ist der Knopf **„Lokale KI suchen"**. Ollama, llama.cpp (`llama-server`), LM Studio und vLLM
sprechen alle dieselbe OpenAI-kompatible Sprache und horchen auf bekannten Ports —
`core/lokales_modell.py` sucht sie und trägt Adresse und Modell ein. Wer eines davon aus ganz
anderen Gründen installiert hat, muss nichts einstellen. Ist Ollama installiert, aber nicht
gestartet (der häufigste Fall), wird es gestartet. Ist noch kein Modell da, **fragt** ForgePix,
bevor es eines herunterlädt.

Von selbst wird nichts geladen — nicht beim Start, nicht beim Suchen, nicht als stiller Rückfall.
Ein Programm, das mehrere hundert Megabyte holt, weil es gerade praktisch wäre, ist ein Programm,
dem man nicht mehr traut. Zwei Tests prüfen genau das.

Was NICHT behauptet wird: dass ein 1,5-B-Modell die Aufgabe gut löst. Das ist ungemessen. Der
Berater prüft ohnehin jeden Vorschlag gegen seinen Katalog — ein schwaches Modell kann nichts
kaputtmachen, nur nichts beitragen.

### Nebenbefund: die Prüfung auf `subprocess`-Kodierung sah nur eine Zeile

Der Test, der `text=True` ohne `encoding=` findet, war eine Zeilensuche. Er meldete einen
korrekten mehrzeiligen Aufruf als Fehler — und hätte umgekehrt einen wirklich fehlenden
Parameter übersehen, wenn `text=True` am Zeilenende stand. Jetzt wird der Aufruf selbst über den
Syntaxbaum untersucht, mit Gegenprobe an einem echten Verstoß.

### Der Entrauscher, bei voller Auflösung gemessen

Die vier mitgelieferten ONNX-Modelle sind als experimentell geführt und in keinem Standardweg
eingeschaltet. Für den Entrauscher liegen jetzt Zahlen aus echten Läufen vor
([docs/KI_MODELLE.de.md](docs/KI_MODELLE.de.md)) — an zwei Motiven, bei voller Auflösung, ohne
Skalierung:

| Stärke | Rauschen (verrauschtes Bild) | Rauschen (tiefer Stapel) | Sternfluss |
|---|---|---|---|
| 0,3 | −16,0 % | −10,7 % | +0,05 bis +0,16 % |
| 0,5 | −25,7 % | −17,7 % | +0,09 bis +0,26 % |
| 1,0 | −43,0 % | −32,1 % | +0,17 bis +0,52 % |

Der Sternfluss bleibt unter 0,6 % Abweichung — das Modell erfindet keine Helligkeit. Der Preis
sind die schwächsten Sterne: auf dem verrauschten Bild verschwanden bei voller Stärke 13 von 118
gefundenen Sternen, auf dem tiefen Stapel keiner. Empfehlung 0,3 bis 0,5; volle Stärke nie vor
einer Photometrie.

Warum das nachgemessen werden musste: eine frühere Beurteilung des Schärfe-Modells war falsch,
weil das Testbild auf 35 % verkleinert war. Die Modelle arbeiten auf 256×256-Kacheln und sind auf
Sterne einer bestimmten Breite trainiert — ein verkleinertes Bild schiebt sie aus dem
Arbeitsbereich. **Ein Modell außerhalb seines Arbeitsbereichs zu messen ergibt eine Zahl, die
nichts bedeutet und sich trotzdem wie ein Befund liest.**

### Feldrotation: 98 % der Seestar-Aufnahmen wurden still weggeworfen

Die beiden Trainingsmodule richteten Aufnahmen mit `_estimate_star_shift` aus — **reine
Verschiebung, keine Drehung**. Der Seestar S30 steht auf einer azimutalen Montierung, sein
Bildfeld dreht sich also im Lauf der Nacht. An einer echten Serie (IC 434, 224 Subs) gemessen:
bis **−27,6° Rotation** gegenüber der ersten Aufnahme.

Was dabei herauskam, sah nach Erfolg aus. Das Protokoll meldete „239 Subs → 24 Kacheln"; im
Fortschrittsprotokoll stand daneben, dass 234 davon verworfen worden waren. Über die ersten 17
Serien: Seestar-Serien behielten 2 bis 27 % der Aufnahmen, die nachgeführten ASI-Serien 90 bis
100 %.

Und die behaltenen Aufnahmen waren nicht etwa in Ordnung — sie waren verschmiert. An 40 Subs
gemessen:

| | reine Verschiebung | mit Drehung |
|---|---|---|
| verwendete Aufnahmen | 18 von 40 | **40 von 40** |
| Hintergrundrauschen | 0,000166 | **0,000118** (−29 %) |
| FWHM | 4,63 px | **2,63 px** (−43 %) |
| Exzentrizität | 2,31 | **1,32** |

Beide Module nutzen jetzt `_estimate_star_transform_robust` (Dreiecks-Matching, kommt ohne
Translationsannahme aus). **Die Bearbeitungs-Pipeline war nie betroffen**: sie steht standardmäßig
auf `--astro-align rotate` und fällt korrekt auf dasselbe Verfahren zurück.

### Szenenbank: Kacheln werden sofort geschrieben

Der Bau sammelte alle Kacheln im Speicher und schrieb erst am Ende. Nach 17 von 71 Serien belegte
der Lauf 5,2 GB — bei allen 71 wären es über 20 GB gewesen, und ein Absturz in Serie 70 hätte
alles gekostet, weil bis dahin keine einzige `.npy` auf der Platte lag. Jetzt wird je Serie eine
Scherbe geschrieben und am Ende über eine Speicherabbildung zusammengesetzt; im Speicher liegt
nie mehr als eine Scherbe.

### Der Rat wird anklickbar — und einer davon war falsch

Nach dem Lauf zeigt ein Balken unter dem Bild, was ForgePix am fertigen Stapel gemessen hat und
was daraus folgt — in Worten, nicht als Schalter. Ein Knopf setzt die Einstellungen. Neu
gestartet wird **nicht** automatisch: die Änderung soll sichtbar sein, bevor ein Lauf beginnt,
der Minuten bis Stunden dauert. Was der Knopf nicht setzen kann, steht als Schalter im Text,
statt still zu verschwinden.

Dabei fiel auf: die am häufigsten ausgelöste Regel empfahl `--astro-bg-extract` — **diese Option
gibt es nicht**, sie heißt `--bg-extract`. Wer dem Rat folgte, bekam von argparse einen Fehler
statt eines Bildes. Der Rat las sich dabei vollkommen plausibel, mit gemessener Begründung und
allem. Ein Test prüft jetzt jeden Schalter, den eine Regel aussprechen kann, gegen die `--help`
der Pipeline; die Gegenprobe mit einem erfundenen Schalter lässt ihn fallen.

### Messbericht und Regelwerk: erst messen, dann raten

Nach jedem Astro-Lauf wird der **lineare** Stapel vermessen — vor jeder Streckung, weil danach
Median, Rauschen und Kanalverhältnisse verzerrt wären und der Bericht wertlos. Gemessen werden
Bildmaße und ausgebrannte Pixel, Himmelsmedian, Rauschen und Helligkeitsverlauf, Sternanzahl,
FWHM und Rundheit, Kanalverhältnisse, Signal-Rausch-Abstand, Ausrüstung aus dem FITS-Header und
die Serie. Der Bericht steht im Protokoll und als `messbericht.json` im Ergebnisordner.

Auf diesen Zahlen läuft ein **Regelwerk**, das daraus einen Rat macht: Grund, Maßnahme und der
konkrete Schalter. Bewusst als Regelwerk und nicht als Modell — dieselben Zahlen ergeben immer
denselben Rat, und jede Regel ist ein Test. Zwei Eigenschaften zählen mehr als die einzelnen
Schwellen: auf sauberen Daten schweigt es (an einem echten M27-Stapel meldet es genau einen
Punkt), und **fehlende Messwerte lösen keine Regel aus** — eine Regel, die auf einem fehlenden
Wert anspringt, erfindet einen Befund aus einer Nicht-Messung.

An 5 echten Seestar-Subs geprüft: 4 von 5 verwendet, Bericht vollständig, drei Räte, Vorschlag
`--astro-synthstar --bg-extract`.

**Die Kamera wird aus dem Header erkannt** (`INSTRUME`). Ohne Kameraschlüssel gäbe es kein
Farburteil, und im Anfänger-Modus trägt niemand eine Kamera von Hand ein. Bei Mehrdeutigkeit
bleibt der Schlüssel leer: `ASI294MC` (IMX294, 4,63 µm) und `ASI294MM` (IMX492, 2,315 µm)
unterscheiden sich um einen Buchstaben und um den Faktor zwei in der Pixelgröße — ein falsch
erkannter Sensor wäre ein erfundener Befund, der sich wie eine Messung liest. Im Bericht steht,
ob der Schlüssel erkannt oder vorgegeben wurde.

### Trainingsmaterial aus den eigenen Nächten

- **Noise2Noise-Paare** (`core/trainingspaare.py`): zwei unabhängig verrauschte Aufnahmen
  derselben Szene genügen zum Entrauschen-Lernen, ein sauberes Zielbild ist nicht nötig
  (Lehtinen u. a., 2018). Gruppiert wird nach Kamera, Belichtungszeit, Nacht und Ordner —
  **nicht** nach Objektnamen, weil dieselbe Galaxie im Bestand `M51`, `whirl` und
  `Whirlpool Galaxy` heißt. Gemischte Belichtungszeiten werden nie gepaart: dann unterschiede
  sich das Signal und nicht nur das Rauschen, und das Netz lernte Helligkeit umzurechnen statt
  zu entrauschen. Nicht ausrichtbare Aufnahmen fallen raus statt schief einzugehen. An echten
  M27-Aufnahmen: Rauschverhältnis 0,99 bei `n2n`, 1,36 bei `tief`.
- **Sternsynthese mit exakter Maske** (`core/sternsynthese.py`): Sterne mit bekanntem Ort,
  bekannter Helligkeit und bekanntem Profil in echten Hintergrund setzen. Die Maske stammt damit
  aus der Konstruktion und nicht aus einem Detektor — eine mit dem eigenen Sternfinder erzeugte
  Maske könnte einem Modell nur beibringen, denselben Sternfinder nachzuahmen, samt seiner
  Fehler.
- **Szenenbank** (`training/prepare_scenes_eigene.py`): baut aus dem gesamten Rohdatenbestand
  Kacheln, fortsetzbar über ein Fortschrittsprotokoll. Serien mit mehr als einer Kamera werden
  übersprungen, das Manifest weist die Kameras einzeln aus, und `--kamera` grenzt gezielt ein.
  Abgeschnittene FITS-Dateien werden aussortiert: astropy füllt den fehlenden Teil mit Nullen
  auf — die Datei lässt sich also lesen, hat die richtige Form und ist trotzdem zur Hälfte leer.

### Weitere Korrekturen

- **FITS wird nicht mehr nach EXIF gefragt.** `exifread` meldete darauf
  „File format not recognized." direkt auf die Konsole; beim Stapeln von fünf Subs stand die
  Zeile fünfmal im Protokoll und las sich wie ein Fehler. FITS hat einen eigenen Header und kein
  EXIF. Kein Schönheitsfehler: ein Protokoll voller bedeutungsloser Meldungen wird nicht mehr
  gelesen, und dann fällt auch die Meldung nicht auf, die etwas bedeutet.
- **Kalibrierbilder werden über den FITS-Header gefunden**, nicht nur über Ordnernamen.
- **PixelMath kann Farbkanäle ansprechen**: `blau(x)`, `gruen(x)`, `rot(x)`, `rgb(b,g,r)`,
  `grau(x)`. Indizierung und Importe bleiben abgewiesen.
- **Der RAW-Entwickler hängt sich nicht mehr auf**; die Kamera ist im Anfänger-Modus sichtbar.
- **Live-Anzeige während des Laufs**, mit den Sternen, die zur Ausrichtung benutzt werden.
- Grünstich in den Vorschauen, wirkungslose Palettenwahl und der ungenutzte eigene Solver
  behoben.
- Die Testsuite lief lokal gar nicht durch: ein `MagicMock` auf einer QObject-Klasse führte zu
  einer Speicherzugriffsverletzung.

### Live-Stacking: Korrektheit und Wiederherstellung

- Farbkanäle behalten beim Ausreißer-Verwerfen getrennte Gewichte; neutrale Pixel erhalten keinen künstlichen Farbstich.
- Stop/SIGINT exportiert das Ergebnis; temporär unlesbare Aufnahmen werden erneut versucht.
- Neue Dateien müssen über das Ruheintervall eine stabile Größe und Änderungszeit haben.
- Zustände speichern alle Verarbeitungsoptionen und werden atomar ersetzt. Alte Zustände ohne Formatversion werden aus den weiterhin vorhandenen Originalaufnahmen neu aufgebaut.
- Gemeinsame Kern-Abhängigkeiten für Installation, CI und Pakete; SciPy ist für die Mosaik-Optimierung enthalten, einfacher Zuschnitt benötigt es nicht.
- Regressionstests auf Windows, macOS und Linux; native Pakete müssen vor Veröffentlichung einen CLI-Funktionstest bestehen.

### Live-Stacking, Messphotometrie, lokaler Gaia-Katalog — und der belegte PixInsight-Vergleich

**Inkrementelles Live-Stacking** (`--live`, nur zusammen mit `--watch`). Der bisherige
Beobachtungsmodus stapelt bei JEDER neuen Aufnahme den ganzen Bestand neu: beim 200. Sub werden
200 Dateien gelesen, obwohl sich genau eine geändert hat. Jetzt werden laufende Summen
fortgeschrieben. An echten Subs gemessen: **Abweichung zum Stapeln am Ende 0,077 % der
Bildspanne, SNR 62,90 gegen 62,94**, und für ein Ergebnis nach jeder Aufnahme 2,8 s statt 7,5 s
(12 Subs — der Abstand wächst, weil das Neustapeln quadratisch zulegt: *n* gegen *n(n+1)/2*
Lesevorgänge). Der Zustand wird nach jedem Sub gesichert; ein Absturz um drei Uhr nachts kostet
nicht die halbe Nacht. Drei Entscheidungen stehen begründet im Code: Ausreisser-Verwurf erst ab
5 Frames (vorher ist die laufende Statistik zu dünn), das Gewicht je PIXEL statt je Frame (ein
Sub mit Satellitenspur soll nur an der Spur wegfallen), und ein Frame, der sich nicht ausrichten
lässt, kommt NICHT unverschoben in den Stapel — er würde die Sterne verdoppeln.

**Messphotometrie** (`--photometrie`, `core/photometrie.py`). Blenden-Photometrie mit
Ringhintergrund, differentiell gegen mehrere Vergleichssterne: veränderliche Sterne,
Bedeckungen, Exoplaneten-Transite. Gegen eine bekannte Wahrheit geprüft (40 Aufnahmen über 6 h,
3-h-Periode, 0,35 mag Amplitude, dazu eine Durchsicht-Schwankung und eine wandernde Bildlage):

| | Restabweichung |
|---|---|
| differentiell gegen drei Vergleichssterne | **0,058 mag** |
| dieselbe Reihe roh gemessen | 0,189 mag |

Der Faktor 3,3 *ist* der Grund für das Verfahren — die Durchsicht trifft alle Sterne gleich und
fällt heraus. Die Periode kam mit 2,95 h gegen 3,00 h heraus. Drei Stellen, an denen bewusst
nicht geschummelt wird: eine **tote Zeitachse** wird erkannt (die Test-TIFFs trugen kein
`DATE-OBS`, alle hatten dieselbe Schreibsekunde — die Lichtkurve sah völlig normal aus, die
Periodensuche lieferte 24,00 h statt 3,00 h), **ausgefressene Sterne** liefern einen systematisch
zu kleinen Fluss und werden aus der Meldedatei herausgehalten, und **ohne Katalogbezug** sind die
Werte instrumentell — das steht im Kopf der AAVSO-Datei UND im Bemerkungsfeld jeder Zeile.
Keine Oberfläche: die Wahl von Ziel- und Vergleichssternen ist eine Expertenentscheidung, und
das ehrlich zu sagen ist besser als eine Oberfläche, die rät.

**Lokaler Gaia-Katalog** (`core/gaia_lokal.py`, `--gaia-feld-laden`, PCC-Backend `lokal`).
Farbkalibrierung ohne Internet. Der Gaia-Katalog wird **nicht** mitgeliefert — Terabytes und
eigene Nutzungsbedingungen; stattdessen lädt man einmal mit Netz die Himmelsgegenden nach, die
man fotografiert. An 300 000 Sternen gemessen: **Abfrage 0,2 ms statt 22 ms** (Faktor rund 100),
Datei 22 Byte je Stern. Kein HEALPix, und zwar begründet: es bräuchte `healpy` oder
`astropy_healpix` und bringt bei dieser Grösse nichts — Deklinationsbänder mit 1/cos-skalierten
Zellen leisten dasselbe. Deckt der eigene Katalog ein Feld nicht ab, wird sauber abgebrochen
statt aus zehn Sternen eine Kanal-Skalierung zu raten, die aussieht wie gemessen.
*Ehrliche Einschränkung:* das Plate-Solving braucht weiterhin einen Solver; Siril und ASTAP lösen
offline, der Astrometry.net-Weg nicht.

**Der Test hat dabei genau den Fehler gefunden, der sonst nie auffällt:** die Zellenbreite wurde
aus der Deklination des EINZELNEN STERNS gerechnet statt aus seinem Band. Damit hatten zwei
Sterne im selben Band verschiedene Raster, und bei Deklination 78° gingen **sechs von 21 Sternen
verloren**, ohne dass irgendetwas fehlgeschlagen wäre. Dazu wurde die Rektaszensions-Spanne an
der polfernsten statt an der polnächsten Stelle des Kreises gerechnet. Jeder Test prüft jetzt
gegen die stumpfe Vollsuche auf exakte Gleichheit, an acht Feldern einschliesslich Pol,
Nullpunkt der Rektaszension und grossem Radius.

**PixInsight-Vergleich, Prozess für Prozess** ([docs/PIXINSIGHT.de.md](docs/PIXINSIGHT.de.md)).
Beim letzten Anlauf kam die Liste aus einem abgebrochenen Agenten, dessen elf heruntergeladene
Seiten allesamt 404-Fehlerseiten waren — das war eine unbelegte Behauptung. Diesmal aus dem
**Quelltext**: die PixInsight Class Library ist offen, jeder Prozess liegt dort als
`…Process.cpp`. Vier öffentliche Spiegel ausgezählt, Vereinigung **91 Prozesse**, jeder mit Datei
belegt. Die offizielle Dokumentation antwortet weiterhin mit HTTP 403 — auch das steht im
Dokument, ebenso dass die geschlossenen Module (Deconvolution, TGVDenoise, SCNR, StarMask,
StarAlignment …) dort nicht auftauchen und darum als *aus Kenntnis* gekennzeichnet sind.
Die drei echten Lücken, klar benannt: **PixelMath**, **allgemeine Maskenlogik** (die Bausteine
stehen, aber nur die Astro-Schritte sind angebunden) und **Gerätesteuerung**.

### Sternformen, Kometen, gemischte Belichtungen und ein Maskensystem

**Sternformen neu setzen** (`--astro-synthstar`). Koma am Bildrand, Sensorverkippung und
Nachführfehler verformen die STERNE, während der Nebel es kaum zeigt. Rechnerisch entzerren
lässt sich das nicht — die Sterne aber neu setzen: messen, entfernen, als runde Moffat-Profile
mit demselben Fluss zurückschreiben. An echten Daten (M27, ASI294MC Pro, 300 s, künstlicher
Nachführfehler von 7 px): **Verformung 0,790 → 0,388 bei einem Gesamtfluss von 1,0000** und
unangetastetem Nebel. Dieselbe Aufnahme ohne Nachführfehler misst 0,420 — das Ergebnis landet
also auf dem Niveau eines Bildes, das den Fehler nie hatte. Moffat statt Gauss, weil echte
Sterne durch das Seeing breitere Flanken haben; Gauss-Sterne wirken wie aufgeklebte Punkte.
*Ehrliche Grenze, auch im Hilfetext:* die Sternform wird dabei erfunden. Was auf dem Sensor
eine Linie war, wird ein runder Punkt — für Photometrie und Astrometrie ist das Ergebnis
unbrauchbar.

**Kometen-Stacking auf den Kern** (`--astro-komet`). Ein Komet wandert zwischen den Aufnahmen
vor den Sternen; sternausgerichtet wird er zum Streifen — genau das Objekt, wegen dem die Nacht
draussen verbracht wurde. Siril und die meisten anderen verlangen, den Kern in zwei Frames
**anzuklicken**. Hier findet ihn das Programm selbst: Median der sternausgerichteten Frames
abziehen, im Rest den hellsten *ausgedehnten* Fleck suchen (die Mindestfläche schliesst
Rauschspitzen aus — ein Komet ist diffus), und durch die Fundorte eine robuste Gerade legen.
Gegen eine bekannte Bahn geprüft: **Kern in 12 von 12 Frames gefunden, Rest zur Geraden 0,33 px,
grösster Fehler 1,30 px, Spitzenhelligkeit des Kerns Faktor 3,75.** Die Zeitachse kommt aus
`DATE-OBS`, wenn vorhanden — bei Wolkenpausen sind die Abstände ungleich. Fehlt der Zeitstempel,
wird das gemeldet statt stillschweigend die Bildnummer zu nehmen.

**Gemischte Belichtungszeiten.** Der offensichtliche Teil ist der Pegel; der wichtigere ist die
Ausreisser-Erkennung: ohne Zeitangabe vergleicht das Sigma-Clipping ein 60-s-Sub mit einem
300-s-Sub und hält das kurze für einen Ausreisser — es verschwendet sein Verwurfsbudget auf die
kurzen Subs und lässt dafür echte Störungen stehen. Gemessen (12 Subs, ein Satellit in einem
kurzen Sub):

| | SNR | Satellitenrest |
|---|---|---|
| sigma ohne Zeiten | 87,0 | 0,0423 |
| sigma mit Zeiten | 66,4 | 0,0161 |
| sigma mit Zeiten + Gewicht | **85,8** | **0,0161** |

Skalieren *allein* kostet also Rauschabstand — die hochgerechneten kurzen Subs bringen ihr
Rauschen mit. Deshalb schaltet die Pipeline bei erkannt gemischten Zeiten die SNR-Gewichtung
selbst mit, statt den Nutzer in die schlechtere Hälfte laufen zu lassen. Einheitliche Zeiten
ändern das Ergebnis Bit für Bit nicht.

*Gebaut, gemessen und wieder ausgebaut:* DeepSkyStackers „Entropy Weighted Average". Eine
Satellitenspur trägt die höchste örtliche Streuung überhaupt und bekommt damit das höchste
Gewicht. Auf derselben Serie stand die Spur danach bei **0,845 gegen einen Himmel von 0,036**
(Sigma mit Zeiten: 0,013 gegen 0,010, also praktisch weg), und die Himmelsstreuung stieg auf das
**414-fache**. Das Verfahren belädt zuverlässig genau die Störungen, die weggerechnet werden
sollen. Begründung steht im Code, ein Test hält fest, dass die Methode nicht zurückkommt.

**Maskensystem** (`core/masken.py`, `--astro-hintergrund-entrauschen`, `--astro-nebelkontrast`).
Das ist der eigentliche Unterschied zwischen einer Kette fester Werkzeuge und PixInsight: dort
lässt sich jeder Schritt nur dort anwenden, wo er hingehört. Entrauschen in den Hintergrund,
lokaler Kontrast in den Nebel. An echten Daten (10 Subs M27, gestapelt, gestreckt):

| | Himmelrauschen | Sternspitze |
|---|---|---|
| unbehandelt | 0,0252 | 0,948 |
| Entrauschen ohne Maske | 0,0155 | 0,919 |
| Entrauschen **mit** Maske | 0,0161 | **0,938** |
| lokaler Kontrast ohne Maske | 0,0640 | — |
| lokaler Kontrast **mit** Maske | **0,0255** | — |

Die Maske kostet fast nichts an Wirkung und verhindert den Schaden. *Ehrlich dazu:* der lokale
Kontrast hilft M27 auch maskiert nicht (im Nebel 0,0406 → 0,0343) — CLAHE komprimiert dort mehr,
als es hervorholt. Die Maske begrenzt in diesem Fall nur den Schaden.

**Drei Fehler, die erst durch dieses Messen sichtbar wurden:**
- **Die Sternerkennung rechnete mit `cv2.subtract`**, das negative Werte auf 0 abschneidet. Damit
  ist die halbe Rauschverteilung platt, MAD fällt auf 0 und die Schwelle rutscht auf ihren
  Notwert von 3/255. An einem echten Sub: **MAD 0,000 statt 10,378, Schwelle 3,0 statt 51,9,
  39,9 % der Pixel als Sternkandidat statt 4,0 %.** Auf linearen Subs fällt das nicht auf, auf
  gestreckten ist es verheerend.
- **Jeder Blob ab EINEM Pixel galt als Stern** (`area < 1` schloss nichts aus). Mit Mindestfläche
  4: linear 165 → 70 Blobs, gestreckt 8313 → 2079.
- **`synthstar` lief auf dem gestreckten Bild.** Dort deckte die Sternmaske 65 % ab, das
  Neusetzen kostete 27 % des Gesamtflusses und halbierte den Himmel. Jetzt auf den LINEAREN
  Daten (Maske 0,13 %, Gesamtfluss 1,0000) **und** mit Notbremse: über 10 % Maskendeckung bleibt
  das Bild unangetastet.

*Nebenbefund, mit behoben:* eine unbekannte Stacking-Methode fiel **still** in den Sigma-Zweig.
Über die Bibliotheks-Schnittstelle hätte ein Tippfehler klaglos etwas anderes gerechnet als
verlangt.

### Siril- und PixInsight-Gegenstücke — vier kleine Werkzeuge und zwei Nachbearbeitungsschritte

**`--astro-stretch-mode ddp` — Digital Development nach Okano.** Die Kurve `y = x/(x+k)` mit dem
Himmelspegel `k` als Wendepunkt: schwaches Signal wird kräftig angehoben, Helles komprimiert,
sodass Sterne keine weißen Klumpen werden. Der ehrliche Vergleich ist nicht der gegen das
Original, sondern der gegen eine Streckung, die **gleich viel ausbrennt** — bei 135 gegen 134
ausgebrannten Pixeln erreicht DDP den **2,2-fachen Nebelkontrast** einer Gamma-Kurve
(0,18 gegen 0,083). Eine Gamma-Kurve kam an diesen Kontrast überhaupt nicht heran: ihr Maximum
lag bei 0,098, danach fiel er wieder. Optional mit Unschärfemaskierung
(`--astro-ddp-schaerfe`), die im Original dazugehört.

**`--astro-unpurple` — Violettsaum um helle Sterne.** Die Optik bündelt Blau und Rot in einer
anderen Ebene als Grün, darum bleibt ein magentafarbener Hof stehen. Erkennungsmerkmal ist, dass
**beide** Kanäle über Grün liegen — das gibt es in echten astronomischen Objekten praktisch
nicht. Genau darauf prüft die Korrektur, statt einfach Magenta zu dämpfen: gemessen sinkt der
Magenta-Anteil von 0,0020 auf 0,0002, während ein roter Hα-Nebel im selben Bild **auf fünf
Nachkommastellen unverändert** bleibt. Der teuerste denkbare Fehlgriff wäre gewesen, Hα für
einen Farbfehler zu halten.

**`--dark-skalieren` — Master-Dark auf eine andere Belichtungszeit/Temperatur umrechnen.**
Die Falle steckt in der Physik: der Dunkelstrom wächst linear mit der Zeit (und verdoppelt sich
je rund 6 °C), der **Bias-Sockel aber nicht**. Wer das Dark einfach multipliziert, skaliert den
Sockel mit — gemessen ein Fehler von 0,020, während `bias + (dark − bias) · Faktor` die Wahrheit
**exakt** trifft. Ohne Bias-Frame wird der Sockel aus dem 1. Perzentil geschätzt, was an einem
realistischen Dark (die meisten Pixel fast ohne Dunkelstrom, dazu ein Schwanz heißer Pixel)
immer noch **35-mal näher** liegt als das naive Verdoppeln (0,0006 gegen 0,020). Die Grenze ist
mitdokumentiert und als Test festgehalten: bei über die Fläche gleichmäßigem Dunkelstrom greift
die Schätzung daneben, dort hilft nur ein echtes Bias-Frame.
Passen die Zeiten von Lights und Darks nicht zusammen, **warnt** die Pipeline jetzt auch ohne
diesen Schalter — umgerechnet wird aber nur auf ausdrückliche Anweisung, denn für den IMX294
(ASI294MC Pro) rät der Hersteller ausdrücklich davon ab.

**`astro.linear_match()` — ein Bild auf die lineare Skala eines anderen ziehen.** Für zwei
Nächte, zwei Filter, zwei Sessions mit unterschiedlichen Pegeln. Robuste Anpassung mit
iterativem Ausreißer-Verwurf, damit die Gerade dem Hintergrund und dem Nebel folgt und nicht ein
paar hellen Sternen: mittlere Abweichung 0,130 → 0,0005, mit Ausreißern im Bild ist die robuste
Variante 27-mal genauer als die einfache (0,0005 gegen 0,0144).

**Lokaler Kontrast und kantenerhaltendes Entrauschen** (Gegenstücke zu PixInsights
`LocalHistogramEqualization` und `TGVDenoise`). Beide Bausteine waren schon da, aber nicht
erreichbar: CLAHE steckte in `hdr.py` (dort in allen Voreinstellungen auf 0), der TV-Schritt nur
*innerhalb* der Dekonvolution gegen Ringing. Beide wirken jetzt **nur auf die Helligkeit**, sonst
kippen die Kanäle gegeneinander und es entstehen Farbflecken.
- **Dabei eine OpenCV-Falle gefunden:** `cv2.createCLAHE` **ignoriert den `clipLimit` bei
  16-bit-Eingabe**. Die Grenze wird als `clipLimit × Kachelfläche / Histogrammgröße` gerechnet;
  bei 65536 Klassen wird das kleiner als 1 und rundet auf null — es findet also gar keine
  Begrenzung statt, sondern volle Histogrammausgleichung samt hochgezogenem Rauschen. Gemessen
  lieferten `clipLimit` 1, 2, 4 und 8 **bitgleiche** Ergebnisse (Std 13337,7 bei allen vieren),
  in 8 bit dagegen 6,5 gegen 16,2. Jetzt wird in 8 bit ausgeglichen und das Ergebnis als *Faktor*
  auf die volle Genauigkeit angewandt. An einem echten Ergebnis (NGC7380): lokaler Kontrast
  0,183 → 0,194 / 0,209 / 0,241 / 0,274 — sauber gestuft, vorher waren alle Stufen identisch.
- **TV-Entrauschen:** Rauschen 0,1084 → 0,0960 (−11 %) bei nur −5 % lokalem Kontrast, es nimmt
  also mehr Rauschen als Detail.

In der Oberfläche sind Violettsaum und Dark-Skalierung unter „Erweitert" erreichbar; der
Bildstil setzt den Violettsaum mit (bei „Naturgetreu" aus, bei „Sterne betonen" voll — wer Sterne
betont, sieht den Saum am stärksten). 17 neue Tests (272 → 289, alle grün).

### Astro-Pass an echten Daten — Streckung, Filterkunde, Ausrüstung
Alles Folgende wurde an Alfreds eigenen Aufnahmen gemessen (ASI294MC Pro, 120 s, Gain 121,
−10 °C, SVBONY SV220 7 nm Dual-Band — ohne Darks und Flats, die es für diese Kamera nicht gibt).

**Der Kernbefund: zu helle Sterne und zu schwacher Nebel sind DASSELBE Problem.**
Der Weißpunkt einer Streckung wird immer von den hellsten Pixeln bestimmt — und das sind Sterne.
Das Nebelsignal lag nur 6 % über dem Himmel; nach der Normierung auf das 99,9-%-Quantil (= ein
Stern) blieb der Nebel bei 3,5 % des Wertebereichs liegen.
- **Starless-Streckung** (`--astro-starless-stretch`): Sterne raus, Nebel strecken (der jetzt
  selbst den Weißpunkt setzt), Sterne **linear** zurück. Gemessen: Nebel 0,513 → 0,628,
  ausgebrannte Pixel 0,573 % → 0,041 %.
  Wichtig: die Sternebene darf **nicht** mit derselben Kurve gestreckt werden — der erste Versuch
  tat das und hob die Wirkung auf (5,0 % der Pixel über 0,8, praktisch wie ganz ohne Starless).
- **Farberhaltende Streckung** (`--astro-color-stretch`): nur die Helligkeit läuft durch die
  Kurve, die Kanalverhältnisse bleiben. Eine kanalweise Streckung entsättigt massiv, weil der
  stärkste Kanal gegen Weiß läuft und alles zu Grau konvergiert — gemessen fiel die Sättigung
  von 0,257 auf 0,075, und der Sättigungsregler holte selbst auf 2,0 nur 0,108 zurück.
  Farberhaltend: **Sättigung 0,510, Cyan-Anteil 39 % → 55 %** bei gleicher Nebelhelligkeit.

**Weitere behobene Fehler:**
- **Die Hintergrund-Entfernung konnte farbige Verläufe nicht entfernen.** Sie schätzte EINE
  Graustufen-Fläche und zog sie von allen drei Kanälen gleich ab. An echten Dual-Band-Daten
  machte das den Rotkanal sogar **doppelt so schlecht** (11,6 % → 24,0 %), weil Rot viel
  niedriger liegt als Blau. Jetzt je Kanal: alle unter 0,2 %.
- **Der Gradient entstand erst beim Strecken.** Beide Linear-Exporte waren vollkommen flach
  (0,0 %), das fertige JPG hatte 35,6 %. Die vorhandene Nachkorrektur lief nur im Breitband-Zweig
  — im Dual-Band-Pfad passierte nach dem Strecken gar nichts. Jetzt für beide, und nach
  farberhaltender Streckung per **Division** statt Subtraktion (der Rest ist dort multiplikativ):
  47,4 % → 3,0 %.
- **Die Sternentsättigung entfärbte das ganze Bild.** Die feste 13×13-Hofaufweitung verschmolz in
  sternreichen Feldern zu einer Decke: 1,3 % echte Sternkerne → 33 % Maske → 65 % Wirkfläche, und
  die Sättigung fiel von 0,472 auf 0,257. Jetzt gedeckelt: 0,460 bei weiterhin neutralen Sternen.
- **`winsor` beschnitt Ausreißer praktisch nicht.** Es rechnete mit den Schwellen des ersten,
  unbereinigten Durchlaufs — ein Ausreißer bläht die Streuung selbst auf und landet innerhalb
  seiner eigenen Schwelle. Am Stack blieben 16,7 % eines kosmischen Treffers stehen, fast so viel
  wie beim simplen Mittelwert (19,6 %). Mit der iterativen Nachschätzung: 0,46 %.

**Neue Funktionen:**
- **Filterkunde** (`core/filters.py`, `--filter`): 20 Einträge mit durchgelassenen
  Emissionslinien, Halbwertsbreite und Entmischungs-Startwert. Belegte Herstellerangaben — SVBONY
  SV220 7 nm, Optolong L-eXtreme 7 nm / L-Ultimate 3 nm, Antlia ALP-T 3/5 nm, ZWO Duo-Band
  Hα 15 nm / OIII 35 nm. Erkennung aus dem FITS-Feld `FILTER`, inklusive Markennamen. Und die
  ehrliche Ansage: eine SHO-Palette aus Dual-Band-Daten ist synthetisch, weil SII gar nicht
  gemessen wurde.
- **Ausrüstungsrechnung** (`core/equipment.py`): Abbildungsskala aus Brennweite, Pixelgröße und
  Korrektor — und daraus die Entscheidung, die ForgePix bisher blind traf. Gut abgetastet sind
  2–3 px pro Sternhalbwertsbreite; darunter hilft Drizzle, darüber Binning. Das Seeing wird nicht
  geschätzt, sondern gemessen. Reducer/Flattener/Barlow, Teleskop- und Kamera-Vorgaben, und alles
  **selbst eintragbar** (eigener Eintrag mit gleichem Schlüssel ersetzt die Vorgabe).
- **Dithering-Erkennung**: die Bedingung, unter der Drizzle überhaupt etwas bringt. Stand vorher
  nur in Kommentaren.
- **Zeilen-Banding** (`--astro-banding`): Sensor-Ausleseversatz, den Dark/Flat/Bias nicht
  beseitigen. Gemessen Faktor 4–12 weniger, Gradient bleibt erhalten.
- **Ausgefressene Sternkerne einfärben** (`--astro-unclip-stars`): Farbe aus den intakten Flanken
  zurückholen. 12 von 16 farblosen Kernen → 0, Farbfehler −82 %, Helligkeit unverändert.
- **Sterne verkleinern** (`--astro-star-reduce`), **bestes Sub als Registrier-Referenz**,
  **zweite Verschmelzung und Slabs als Retusche-Pinselquellen** (`--alt-merge`, `--slabs`).

**Oberfläche:** die Astro-Werkzeuge sind angebunden — aber als **eine Auswahl in Klartext**
(Naturgetreu · Nebel betonen · Sterne betonen · Sensorfehler bereinigen), nicht als Reglerwand.
Die Einzelwerte erscheinen erst über „Erweitert". Fehlt ein externes Werkzeug, öffnet ein Knopf
die Download-Seite.

**Was NICHT eingebaut wurde, obwohl ausprobiert** — jeweils an Messungen gescheitert:
ein Glow-Master aus dem Median der unregistrierten Subs (entfernte 99 % des Glühens, fraß aber
den Nebel: 2,2 % Restamplitude), eine höhere Ghosting-Schwelle (machte den Detektor blind für
kleine Geister), eine sternfreie Normierung (65 % des Bildes brannten aus), automatisches
Slabbing (messbar wirkungslos — flach 59,6 gegen Slabs 58,9–59,1 bei Sollwert 60,0), und
Framing-Modi (die Ränder waren bereits sauber, Rauschen am Rand exakt wie in der Mitte).

**Ehrliche Grenze:** in den geprüften 14 Subs liegt Hα bei SNR 0,75 und OIII bei 0,72 — beide
unter 1, das Signal ist schwächer als das Rauschen. Es gibt echte OIII-Gebiete, aber sie ersaufen.
Mehr Farbe braucht mehr Belichtungszeit, nicht mehr Rechnung. Und ohne Darks/Flats bleiben
Restglühen und Vignettierung unkalibriert — das kann keine Nachbearbeitung ersetzen.

### Neue Funktionen — aus dem Vergleich mit Zerene, Helicon und Siril
- **Bestes Sub als Registrier-Referenz** statt des mittleren. Die Referenz bestimmt, worauf alle
  Frames gefittet werden; die Sub-Bewertung sortierte bisher nur Ausreißer aus, nicht das
  Mittelmaß. Die Daten (FWHM, Elongation, Sternzahl) lagen längst vor.
  Gemessen: bei gleichwertigen Subs ±0 %, bei schwachem mittleren Sub (48 statt 85 Sterne,
  Elongation 1,14 — besteht die Bewertung noch) **7 % kompaktere Sterne**.
- **Zeilen-Banding entfernen** (`--astro-banding`). Sensor-Ausleseversatz, den Dark/Flat/Bias
  NICHT beseitigen: er ist je Aufnahme anders und mittelt sich auch im Stack nicht weg.
  Gemessen gegen die bekannte Wahrheit: Banding um **Faktor 4–12** reduziert, der echte
  Gradient bleibt erhalten (links/rechts 0,0801/0,1510 → 0,0800/0,1508). Auch spaltenweise.
- **Zweite Verschmelzung als Pinselquelle** (`--alt-merge`). Der Standardgriff bei
  Zerene/Helicon: die Tiefenkarte hält Farben und glatte Flächen sauber, die Pyramide holt
  Detail an Haaren und Borsten — eine als Basis, die Stärken der anderen hineinpinseln. Läuft
  während des Stacks, nicht beim Öffnen des Dialogs: eine Verschmelzung dauert bei 24 MP ×
  16 Frames gemessen 30 s, das wäre ein Einfrieren der Oberfläche.
- **Slabbing** (`--slabs N`): Teilverschmelzungen über Gruppen benachbarter Aufnahmen, ebenfalls
  als Pinselquellen („Gruppe 2 (Aufnahmen 04-06)"). Das Endergebnis bleibt bewusst unverändert —
  nachgemessen bringt Gruppieren beim automatischen Verschmelzen keinen Vorteil (flach 59,6,
  Baum-Merge 58,7, Slabs zu 3/4/6: 59,0/58,9/59,1 bei Sollwert 60,0). Der Nutzen liegt im
  Übermalen, nicht im Zusammenrechnen.

### Behoben
- **Retusche-Quellen deckten nur den Anfang der Fokusreihe ab.** Es wurden die ERSTEN 16 Frames
  geladen — bei einer 150er-Serie liegen die alle in der vordersten Fokusebene, in der hinteren
  Hälfte des Motivs ließ sich nichts übermalen. Jetzt gleichmäßig über die Serie verteilt, bei
  unverändertem Speicherbedarf.

### Qualitäts-Pass — an synthetischer Wahrheit gemessen, nicht geschätzt
- **Die Stack-Note bewertete lückenhafte Fokusserien BESSER als lückenlose.** Gemessen an
  einer Fokusreihe aus einem bekannten scharfen Original: 9 Aufnahmen ohne Lücken bekamen
  85/100 bei 144 % der Originalschärfe, 3 Aufnahmen mit Lücken 92/100 bei nur 45 %. Ursache:
  der Lückenabzug war pauschal −8, während Ghosting −15 kostete — dabei ist die Fokuslücke
  der einzige dieser Mängel, den man nachträglich nicht beheben kann. Jetzt proportional zur
  fehlenden Abdeckung (`focus_analysis.focus_gap_penalty`), und der Text sagt, was zu tun ist.
  Nach dem Fix: 85 gegen 67 — Reihenfolge korrekt.
- **Die Ghosting-Heuristik behauptete Bewegung, wo keine war.** Gemessen überlappen die
  Wertebereiche: eine völlig statische Fokusreihe erreicht je nach Unschärfegrad 0,00–0,81 %
  Geisterfläche, eine Serie mit echter Bewegung 0,56–2,67 %. Eine Flächenschwelle kann das
  grundsätzlich nicht trennen (ein Versuch mit höherer Schwelle machte den Detektor für
  kleine Geister blind und wurde verworfen). Die Empfindlichkeit bleibt daher unverändert,
  aber der Befund benennt jetzt eine Möglichkeit statt einer Diagnose und verweist auf die
  Geister-Karte; der Abzug sinkt von 15 auf 8. Die Messwerte stehen als Kommentar im Code.
- **`winsor` beschnitt Ausreißer praktisch nicht.** Es rechnete mit den Schwellen des ersten,
  unbereinigten Durchlaufs — ein Ausreißer bläht die Streuung aber selbst auf und landet
  innerhalb seiner eigenen Schwelle. Nachgerechnet an 9× 0,06 + 1× 1,00: hi=0,859, Ergebnis
  133 % zu hell. Am Stack blieben 16,7 % eines kosmischen Treffers stehen — fast so viel wie
  beim simplen Mittelwert (19,6 %). `winsor` nutzt jetzt dieselbe iterative Schwellen-
  Nachschätzung wie `sigma`: 0,46 % Rest (Faktor 36).

### Windows-Portierungs-Pass — ForgePix war auf Windows praktisch unbenutzbar
ForgePix wurde auf einem Mac gebaut (Pfade und Konsole sind dort UTF-8). Unter Windows gilt
die Locale-Codepage (deutsch: cp1252). Jeder Befund unten wurde reproduziert, behoben und
gegengeprüft — nicht aus dem Code abgeleitet.

**Bilder wurden nicht geladen / Ergebnisse still verloren:**
- **`cv2.imread` gab bei JEDEM Nicht-ASCII-Pfad `None` zurück** — schon bei einem deutschen
  `Blüte_01.jpg` oder einem Nutzerordner `C:\Users\Jürgen\`. Die Pipeline lief mit null
  Bildern durch und meldete trotzdem Erfolg.
- **`cv2.imwrite` meldete `True`, schrieb aber KEINE Datei**, wenn der Zielpfad einen Umlaut
  enthielt. ForgePix sagte „Fertig", und das fertige Stack-Ergebnis war weg. Der gefährlichste
  der Befunde.
- Behebung: `constants.imread`/`imwrite` lesen und schreiben die Bytes selbst
  (`np.fromfile`/`imdecode` bzw. `imencode`/`tofile`); OpenCV dekodiert nur noch. Die `None`-
  bzw. `False`-Semantik der Originale bleibt erhalten. 75 Aufrufstellen umgestellt.

**Die Pipeline stürzte an ihrer eigenen Logausgabe ab:**
- Im Code stehen 1134 Zeichen, die cp1252 nicht kodieren kann (`→` 378×, `─` 462×, `σ`, `α` …).
  Jedes `print` damit warf `UnicodeEncodeError` und riss den Lauf ab. Gemessen: `--help`
  stürzte ab; der HDR-Lauf starb an seiner ersten Logzeile mit Exit-Code 1.
- Behebung: `constants.force_utf8_stdio()` in beiden Einstiegspunkten; der GUI-Kindprozess
  bekommt zusätzlich `PYTHONIOENCODING=utf-8` (greift auch im PyInstaller-Binary).
  `constants.log_print()` ersetzt `log=print` als Vorgabe in 62 Engine-Signaturen — eine
  Logzeile darf eine laufende Berechnung nie abbrechen.
- 15 `subprocess`-Aufrufe dekodierten die UTF-8-Ausgabe von Siril/GraXpert/exiftool mit der
  Locale-Codepage (`Frühling→` kam als `FrÃ¼hlingâ†'` an) → `encoding="utf-8"` gesetzt.

**Fremdtools wurden unter Windows nie gefunden:**
- Alle vier Sucher kannten nur macOS-Pfade (`/Applications`, `/usr/local/bin`). Belegt:
  Siril 1.4.2 lag unter `C:\Program Files\Siril\bin\siril-cli.exe` und `find_siril()` lieferte
  `None`. Windows-Installer tragen sich üblicherweise nicht in den PATH ein.
- Neu: `siril_engine._windows_cands()` (Program Files, Program Files (x86),
  `%LOCALAPPDATA%\Programs`, `%ProgramData%`) für Siril, GraXpert, StarNet++ (inkl. der
  v2.5-Namen) und Cosmic Clarity. Auf macOS/Linux ändert sich nichts.
- `graxpert_engine.find_cli()` hatte eine ZWEITE, abweichende Kandidatenliste und delegiert
  jetzt an `tools_engine.find_graxpert()` — wer eine pflegte, reparierte nur die Hälfte.

**Ehrlichkeit gegenüber dem Nutzer:**
- **Ein Lauf ohne Ergebnis endete mit Exit-Code 0** → die GUI zeigte grün „Fertig ✓" und
  meldete „Stack fertig 🎉", obwohl alle Frames aussortiert waren und nichts entstand.
  Jetzt Exit-Code 1; `--no-stack` bleibt ein gewollter Erfolg. Der Batch-Modus zählt die
  tatsächlich erzeugten Stacks („3/5" statt „5").
- **Fehlendes astropy warf eine 20-zeilige Traceback-Wand.** `constants.require_astropy()`
  nennt jetzt Grund, Lösung (`pip install astropy`) und Entwarnung (JPG/TIFF/PNG/RAW laufen
  weiter). Vier bisher ungeschützte Stellen abgesichert — darunter das GraXpert-Backend, das
  astropy brauchte, ohne dass das irgendwo dokumentiert war.
- `constants.ForgePixFehler` trennt erwartete, behebbare Fehler (eine Klartextzeile) von
  echten Programmfehlern (voller Traceback für Bugreports). Strg-C endet mit „Abgebrochen.".

**Tests:** neue Datei `tests/test_windows_gaps.py` (16 Tests). Zwei der sechs roten Tests waren
Testfehler, keine Codefehler: die i18n-Tests lasen UTF-8-Quellen ohne `encoding=`, die
FITS-Tests meldeten das fehlende OPTIONALE astropy als Fehlschlag statt zu überspringen.
Vorher 165 Tests / 6 Fehler → jetzt 181 Tests / 0 Fehler (6 übersprungen: optionale Deps).

## [1.27.1] – 2026-07-22
### Großer Aufräum-/Korrektheits-Pass — 4 Review- + 3 Fix-Agenten über die ganze Codebasis
Kein neues Feature, dafür ~70 verifizierte Befunde gefixt (Bugs > Leaks > toter Code > Duplikate).
Alle 165 Tests grün; GUI + Pipeline gegeneinander verifiziert.

**Pipeline-Bugs (die stillen, gemeinen):**
- **Echtes PCC/SPCC lief im Standard-Pfad NIE:** eine doppelte `_broadband`-Definition in
  `_astro_write` überschrieb den Siril/Gaia-Pfad mit dem Lite-Fallback — die ganze
  dreistufige Kette (Siril-SPCC → Gaia → Lite) war nur mit `--no-astro-stretch` erreichbar. Gefixt.
- **Bias-Master wurde angenommen, gemeldet — und nie verrechnet** (eigene Engine). Jetzt: ohne
  Dark wird Licht−Bias kalibriert, Flat wird bias-korrigiert; mit Dark kein Doppelabzug.
- **Drizzle-lite skalierte nur die Translation,** nicht den Bildinhalt → Frames lagen unskaliert
  im 2×-Canvas. Jetzt wird die volle Matrix skaliert (wie im True-Drizzle-Pfad).
- **FITS-Normierung aufs frame-eigene Maximum** (Hotpixel/Satellit verschob die Helligkeit ganzer
  Subs) → feste Skala, ein gemeinsamer Helper (`siril_engine.fits_scale01`) für astro/siril/GraXpert.
- **Wavelet-Fokus-Stacking hatte bei Farbbildern null Effekt** (Fusion wurde verworfen) und clippte
  16-bit auf 255 → Luma-Übertrag + dtype-korrektes Clipping.
- **Mosaik-Belichtungsausgleich war ein No-Op** (Kompensation auf verworfener Kopie) → wirkt jetzt.
- **Highlight-Rekonstruktion** entsättigte teil-geclippte Pixel statt sie aus den intakten Kanälen
  zu füllen (`.any` → `.all`).
- Doppel-Schärfen im `--auto`-Modus, Dedup-Culling gegen bereits entfernte Frames, Median-Stack
  ignorierte die lokale Normalisierung, `align_mode`/`detector` waren No-Op-Parameter (jetzt
  verdrahtet, inkl. Dreiecks-Matching als Fallback), Sub-Bewertung: Nebel-Blobs fraßen das
  Sternzähl-Budget, ein korruptes Bild brach die ganze Analyse ab, Lucky: Top-N-Frames doppelt
  gezählt + ~5 GB RAM-Spitze beim Mittelbild, HDR fehlte in drei Modus-Checks der GUI.

**GUI:**
- GraXpert/StarNet/Starless liefen **synchron im GUI-Thread** (Beachball bis 30 min) → jetzt
  Hintergrund-Thread mit Live-Log.
- API-Schlüssel wurden im Klartext ins Log geechot → maskiert. SSH-Passwort nicht mehr per
  `sshpass -p` in der Prozessliste sichtbar (`sshpass -e`).
- `/tmp` hart kodiert (alle Vorschauen unter Windows kaputt) → `tempfile.gettempdir()`;
  Explorer-`/select` unter Windows gefixt; zerhackte Umlaute im Live-Log (UTF-8-Chunk-Puffer);
  Zusatz-Sessions klebten bis zum App-Neustart an jedem Astro-Lauf; Vorschau-/Thumbnail-Cache
  wird jetzt wirklich genutzt (statt jedes Mal neu zu rechnen); Ctrl+5 + Kürzel-Hilfe für HDR.
- ~30 hartkodierte Dialog-Strings durch `tr()` ersetzt + 32 neue EN-Übersetzungen.

**Aufräumen:**
- Toter Code raus (u. a. ShineStacker-Relikte, ungenutzte Engine-Finder, `fast_denoise`,
  `refine_mask`); Duplikate konsolidiert: `to_uint8()`/`luma()` (Rec.709 statt 601/709-Mix!)
  in `constants.py`, `write_tiff16`/`read_fits_bgr`/`find_siril` in `siril_engine`,
  `app_settings()`/`save_image()`/`_is_makro()` in der GUI.
- Extern-Tools: Stale-Output-Falle (alter Lauf galt als Ergebnis) + returncode-Prüfung;
  Tempdir-Leaks (Siril-Brücke, SPCC) mit try/finally; Cosmic Clarity wischt nicht mehr fremde
  Dateien aus input/output; exiftool als EIN Batch-Aufruf statt Prozess pro Datei.
- Ehrlichkeits-Korrektur: **AutoBGE/Statistical_Stretch** aus der Siril-Brücke entfernt — sie
  waren in 1.27.0 beworben, aber nie von der App aus aufrufbar (nur AberrationRemover ist verdrahtet).

**Zweite Runde (die vorher zurückgestellten Umbauten):**
- **Eine Klarheit-Implementierung:** Vorschau (GUI) und finale Pipeline nutzten zwei verschiedene
  „Klarheit"-Algorithmen → gleicher Reglerwert, anderes Ergebnis. Jetzt überall der multiskalige,
  halo-arme Equalizer; belegt: Preview ≡ Endergebnis (max. Abweichung 1/255 = Quantisierung).
- **Ein Decode statt drei:** die Kachel-Schärfematrix wird direkt in `analyze` mitgerechnet —
  Verwackelt-Filter und Fokus-Abdeckung dekodieren die Serie nicht mehr erneut (identisches
  Culling an synthetischer Serie belegt).
- **Astro-Stacking-IO:** registrierte 16-bit-TIFFs werden beim Median/Linearfit-Stacking per
  memmap **zeilenweise** gelesen (vorher: pro Band jede Datei komplett dekodiert — bei 100 Frames
  × 20 Bändern 2000 Voll-Reads); Normalisierungs-Median + SNR-Sigma in EINEM Vorab-Pass
  (vorher zwei); Ergebnis bit-identisch verifiziert.
- **Registrierung ~120× schnelleres Offset-Voting** (KD-Baum statt O(n²)-Python-Schleife,
  30/30 Testfälle identisch zur alten Semantik; Fallback ohne scipy vorhanden).
- **Maschinenlesbare Status-Marker:** die Pipeline meldet jetzt `PHASE:`/`RESULT:`/`RATIONALE:`
  (wie das bewährte `PREVIEW:`) — Statuszeile, Ergebnis-Erkennung und „Warum?"-Panel der GUI
  hängen nicht mehr an deutschen Log-Formulierungen (alte Schlüsselwort-Erkennung bleibt als
  Fallback für ältere Pipeline-Versionen).

## [1.27.0] – 2026-06-28
### Siril-Python-Brücke, KI-Super-Resolution, optionaler Remote-GPU — alles lokal-first
- **Siril-Python-Brücke** (`core/siril_pyscript.py`): treibt Sirils mitgelieferte Python-Skripte
  **headless** (load → pyscript → save). Eingebaut: **AberrationRemover** (KI-Sternform-Korrektur,
  optional vor StarNet), **AutoBGE** (Background), **Statistical_Stretch**. SCUNet/DeepSNR sind
  reine GUI → ehrlich nicht headless.
- **KI-Super-Resolution** (`--upscale`, `core/superres.py`): Real-ESRGAN 2× (BSD-3, ONNX) über
  onnxruntime (CoreML/CUDA/CPU) — rein lokal, kein externes Programm, modulübergreifend (Fokus/
  Panorama …). Graceful, wenn onnxruntime/Modell fehlen. Schärfe 20→134 ohne Artefakte.
- **GraXpert: optionaler Remote-GPU-Host** (z. B. DGX Spark) per `FORGEPIX_GRAXPERT_REMOTE` —
  NUR wenn konfiguriert; Default und Fallback sind IMMER lokal (nicht jeder hat einen Spark).
- **Cosmic-Clarity-Schärfung** etwas milder (weniger plastisch, VLLM-Feedback).
- Ehrlich offen: GraXpert-CUDA auf der Spark-ARM braucht ein onnxruntime-gpu-Build (pip-CPU-only);
  lokaler Mac-Weg (CoreML) ist der schnelle Default.

## [1.26.0] – 2026-06-27
### Profi-KI-Tool-Kette (StarNet → GraXpert → Cosmic Clarity), korrekte Reihenfolge, Robustheit
Externe KI-Tools als optionale Backends voll eingebunden (ForgePix bleibt MIT — Tools werden nur
aufgerufen, nicht gebündelt). Kern-Regel: **Bearbeitungs-Filter wirken NIE auf die Sterne.**
- **Starless-Workflow neu geordnet:** Strecken → **StarNet** (Sterne raus, unbearbeitete Sternebene) →
  **GraXpert** (Hintergrund + KI-Entrauschen) → **Cosmic Clarity** (KI-Schärfung, freie BlurXTerminator-
  Alternative, MIT) — alle drei NUR auf dem sternenlosen Nebel — → Nebel-Boost → Sterne unbearbeitet
  zurück. Hintergrund wird farbneutral gezogen (kein Blau-/Grünstich). VLLM am echten IC5146: **Note 1–2**.
- **GraXpert** läuft jetzt mit GPU (CoreML/CUDA) und macht standardmäßig Background-Extraction **+**
  Denoising; als Astro-Backend wählbar (`--astro-bg-backend graxpert`).
- **Cosmic Clarity** neu integriert (`core/cosmicclarity_engine.py`, AppleSilicon-CLI/MPS) +
  GUI-Tool-Pfad.
- **Siril**-Engine nutzt jetzt zusätzlich `subsky` (Background) + `rmgreen` (SCNR), nicht nur Stack.
- **Panorama:** `--no-autocrop` wirkt jetzt auch hier (Mosaik cropte vorher immer).
- **Robustheit:** je 10 Läufe pro Modul mit variierenden Einstellungen — Fokus/Panorama/HDR/Langzeit/
  Astro 10/10, RAW 9/10 — keine Abstürze, keine schwarzen/verfärbten Ergebnisse.

## [1.25.1] – 2026-06-27
### An ECHTEM Material verifiziert (eigene Aufnahmen) + objektiv per VLLM bewertet — Default-Bugs gefixt
Jedes Modul mit echten eigenen Aufnahmen getestet und das Ergebnis von einem Vision-Modell (statt „per
Auge") benoten lassen; dabei mehrere Defekte im **Standard-Pfad** gefunden und behoben.
- **Astro – Standardausgabe war SCHWARZ:** `--astro-stretch` war standardmäßig AUS, `color_balance`
  clippte den Himmel hart auf 0, und der Default-Stretch (`asinh`) normierte auf die hellen Sterne.
  Jetzt: Stretch standardmäßig AN, neutraler Hintergrund-Sockel, Default **MTF**; asinh/ghs holen das
  schwache Signal über einen Sky-Anker heraus (alle drei Modi funktionieren). VLLM: schwarz → **gut (2-)**.
- **Astro – Blau-/Grünstich:** der aggressive Stretch blies winzige Kanal-Differenzen zum Farbstich auf →
  exakte Hintergrund-Neutralisierung vor dem Stretch + SCNR/Neutralisierung danach. Hintergrund farbneutral.
- **Astro – Gradienten-Entfernung:** verwirft Stützpunkte jetzt residuenbasiert (2D-Trend) statt global.
- **HDR – Fusion-Blaustich/Flachheit:** Auto-Weißabgleich + mehr Biss (VLLM 4 → 2). Radiance-Pfad nutzt
  echte EXIF-Belichtungszeiten + Chroma-Denoise; lokales Durand-Tonemapping überbelichtet nicht mehr.
- **Langzeit:** `suggest_mode` erkennt Kameraschwenk (Phasenkorrelation) und richtet automatisch aus.
- **Panorama:** Auto-Zuschnitt auf das größte randvolle Rechteck (keine schwarzen Zacken; VLLM 4 → 1).
- **Fokus-Stacking:** Ausrichtungs-Ränder werden automatisch weggeschnitten (`--no-autocrop` für vollen Rahmen).
- **GUI:** Astro-Stretch-Default jetzt MTF (farbneutral), klarere Labels.

## [1.25.0] – 2026-06-27
### Alle restlichen tiefen Lücken gebaut — 6 parallele Modul-Agenten + Integration
Der komplette `DEEP_GAPS.md`-Backlog als echte Engine-Algorithmen umgesetzt (ein Subagent je Modul,
dann Verifikation + Fixes + CLI/GUI-Verdrahtung). Reines OpenCV/NumPy/scipy. +55 Tests (161 gesamt, grün).
- **Fokus:** Focus-Breathing-Korrektur (`--focus-breathing`), cross-scale-konsistenter Pyramiden-Merge
  (`--focus-method pyramid-consistent`), kantenerhaltende Tiefenkarten-Regularisierung (`--focus-regularize`),
  Fenster-Energie-Selektor + Schärfster-Frame-Deghost.
- **Astro:** Dreiecks-/Asterismus-Stern-Matching (rotations-/spiegel-invariant), Per-Frame-SNR-Gewichtung +
  iteratives Sigma (`--astro-weight`), regularisierte+Deringing+Tiled-PSF-Dekonvolution
  (`--astro-deconv-regularize`), klassisches morphologisches Star-Removal (`--astro-starless-classic`).
- **Lucky:** Drizzle/Super-Resolution 1.5×/3× (`--lucky-drizzle`), iterativ verfeinerte Referenz
  (`--lucky-refine`), adaptive Alignment-Punkt-Dichte (`--lucky-adaptive-ap`).
- **HDR/Langzeit:** Punkt-Stern-Stacking mit Feldrotations-Ausgleich (`--longexp-mode stars`), lokales
  Durand-Tonemapping (`--hdr-tonemap local`), Gradient/adaptives + Optical-Flow-Deghosting
  (`--hdr-deghost-flow`), räumlich beschränkte Sky-Maske.
- **Panorama:** eigener scipy-Bündelausgleich mit Linsen-Verzeichnungs-Selbstkalibrierung (a/b/c),
  photometrische Vignette+Belichtungs-Optimierung, manuelle N-Bild-Kontrollpunkte, Include/Exclude-Masken.
- **RAW:** echtes Farb-Management (Kamera-Matrix → Rec2020/ProPhoto/sRGB-Arbeitsraum + Bradford),
  szenenbezogenes filmic-Tonemapping (hue-erhaltend), getrenntes Luma/Chroma-Denoise (16-bit-treu),
  parametrische Masken (nach Luminanz/Hue/Sättigung).
- Ehrlich nicht machbar: Jupiter-Derotation (Ephemeriden), AMaZE/RCD-Demosaic (GPL-LibRaw), ML-Tools.
  Panorama-Verzeichnungs-BA und RAW-Farb-Management sind engine-fertig; die Default-Verdrahtung des
  Farb-Managements in die Haupt-Pipeline ist ein Folgeschritt.

## [1.24.0] – 2026-06-27
### Tiefe Lücken geschlossen — Algorithmus-Fixes aus dem Profi-Tool-Audit (`docs/DEEP_GAPS.md`)
Ein Modul-für-Modul-**Algorithmus**-Audit (keine Feature-Häkchen) fand substanzielle Lücken; die Quick-Wins:
- **Fokus — ECC-Subpixel war toter Code:** `align_local.ecc_refine` (helligkeitsinvariant) war gebaut, aber
  nie aufgerufen — der Pfad nutzte nur ORB→Affine (schwach an defokussierten Stack-Enden). Jetzt als
  Verfeinerungsstufe verdrahtet (defokussierter Restfehler −39%).
- **Astro — Luminanz-Rauschreduktion** (`--astro-denoise`): es gab KEINE Luminanz-NR (nur Chroma-Blur) →
  der Stretch zog Hintergrundrauschen hoch. Multi-Skalen-Wavelet-NR auf den linearen Daten (−42% Bg-Rauschen
  auf IC5146, Nebel erhalten).
- **Astro — RBF-Hintergrund-Extraktion** (DBE/GraXpert-Prinzip): der alte Tiefpass folgte dem Nebel und fraß
  ihn; jetzt Thin-Plate-Spline-Fläche durch robuste Sky-Stützpunkte (Nebel-Stützpunkte sigma-geclippt).
  Gradient-Rest 0.0000 vs 0.0035.
- **Lucky — Quality-Metrik + robustes Patch-Mittel:** helligkeitsnormierte, vorgeglättete Schärfe (war
  rausch²-getrieben); pro AP **Sigma-Clip** + Korrelations-Konfidenz (ein Fehl-Match zieht den Punkt nicht mehr).
  Plus die frühere **Feature-Homographie-Auto-Ausrichtung** gegen Streifen bei Schwenks.
- **Panorama — `WAVE_CORRECT_AUTO`** statt hartem HORIZ (echter Bug bei Multi-Row/Gitter-Mosaiken).
- **RAW — Dehaze + Capture-Sharpening:** Dark-Channel-Prior-Dehaze und RL-Capture-Sharpening (holt echte
  Auflösung) als Editor-Regler — die RL-Engine lag vorher nur im Astro-Pfad.
- **Langzeit — hotpixel-robuster `bright`:** Normierung aufs 99.95%-Perzentil statt max.
- `docs/DEEP_GAPS.md` dokumentiert jede Lücke ehrlich, inkl. der großen Brocken als eigene Projekte (RAW-
  Farb-Management, Lucky-Drizzle, Panorama-Verzeichnungs/Photometrie-BA, echtes Punkt-Stern-Stacking, ML-Tools).
- +5 Tests (106 gesamt, grün).

## [1.23.0] – 2026-06-27
### Die letzten Vergleichs-Lücken geschlossen — Dekonvolution, Sky-Maske, Lucky-Fix, Kontrollpunkte
Die restlichen 🟡/❌ aus der Profi-Tool-Scorecard, gebaut und getestet:
- **Astro — Dekonvolution** (`--astro-deconv`): Richardson-Lucy mit aus den Sternen geschätzter PSF,
  auf dem linearen Master, mit weichem Stern-Schutz gegen Ringe. Die eine fehlende Astro-*Technik* —
  an IC5146 verifiziert (engere Sterne, kein Overshoot).
- **Langzeit — automatische Himmel-Maske** (`--longexp-freeze-auto`): trennt Himmel (bewegte Sterne)
  vom statischen Vordergrund über die zeitliche Pixel-Streuung statt festem Höhen-Split (Sequator-Stil).
- **Fokus — Paint-from-Frame-Retusche:** der Retusche-Editor malte schon aus einem gewählten Quell-Frame;
  der Fallback richtet diese Frames jetzt on-the-fly aufs Ergebnis aus → funktioniert auch ohne Ebenen-Datei.
- **Lucky-Imaging — der echte Fix:** der MAP-Stack war zu weich, weil er nie geschärft hat. Jetzt
  Wavelet-Schärfung INNERHALB `lucky_stack_map` (AutoStakkert/RegiStax-Prinzip: Stack mittelt Rauschen,
  Schärfung holt die Auflösung zurück), weniger Frames je Punkt. Bei realistischem Rauschen schlägt
  MAP+Schärfung jetzt das beste Einzelbild (gegen synthetisches Seeing mit Ground-Truth validiert).
  *(Ehrlich: braucht eine echte Teleskop-Aufnahme — statisches Ziel + Seeing; ein Schwenk-Flythrough ist
  kein Lucky-Szenario.)*
- **RAW — lokaler Kontrast-Equalizer:** der „Klarheit"-Regler nutzt jetzt einen multiskaligen (halo-armen)
  lokalen Kontrast-Equalizer (darktable/RawTherapee-Modul) statt Einzel-Radius-Unsharp.
- **Panorama — manuelle Kontrollpunkte:** `mosaic.stitch_from_points` + ein `ControlPointDialog`
  (Werkzeuge-Menü), um zwei Kacheln von Hand zusammenzusetzen, wenn die Automatik versagt (Homographie
  aus ≥4 Nutzer-Punktpaaren, gefederte Blende). Erstversion für ein Paar; voller N-Bild-Hugin-Optimierer offen.
- +6 Engine-Tests (104 gesamt, grün).

## [1.22.1] – 2026-06-27
### Astrometry.net-Online-Plate-Solving für PCC (eigener Key)
- Der Gaia-PCC-Pfad kann jetzt über die **nova.astrometry.net-Online-API** blind plate-solven, wenn kein
  Siril/lokaler Solver da ist — Solver-Reihenfolge **Siril → Astrometry.net → ASTAP/solve-field**.
- **Dein eigener API-Key**, zur Laufzeit eingegeben — **nie hardcodiert oder committet**: GUI-Feld unter
  *Setup → Externe Tools* (passwort-maskiert, nur in den lokalen App-Einstellungen gespeichert),
  `--astrometry-key` oder Env-Var `ASTROMETRY_API_KEY`. Lädt die Luminanz hoch, pollt den Job, lädt die
  WCS-Datei (mit dem nötigen `Referer`-Header) und macht dann das Gaia-DR3-Matching wie gehabt.

## [1.22.0] – 2026-06-27
### Echte photometrische Farbkalibrierung (PCC/SPCC) mit dreistufigem Fallback
PCC wurde von der stern-basierten Lite-Version auf **echte Katalog-Photometrie** aufgewertet
(`core/photometric.py`), mit sauberem Abstieg, sodass es nie hart scheitert:
1. **Siril-SPCC** (bevorzugt): steuert ein installiertes Siril headless — Plate-Solve +
   Spektrophotometrische Farbkalibrierung gegen den **Gaia-DR3**-Katalog. Keine weiteren Python-Abhängigkeiten.
2. **Eigener Gaia-Pfad** (MIT): Plate-Solve (nutzt Sirils Solver, sonst ASTAP / astrometry.net) →
   Gaia-DR3-Kegelsuche via `astroquery` → Katalogsterne über WCS den Bildsternen zuordnen → Kanal-Abgleich.
3. **PCC-lite** (immer verfügbar): stern-basierter neutraler Weißabgleich aus dem Bild selbst — kein
   Katalog, kein Netz.
- `--astro-pcc-backend {auto,siril,gaia,lite}`, `--astro-oscsensor`, `--astro-narrowband`; GUI-Combo +
  Sensorfeld + Schmalband-Schalter; an echten IC5146-Subs verifiziert (Plate-Solve + WCS bestätigt; die
  Katalog-Abfrage braucht Netz/Gaia-Zugang, den die Sandbox blockierte — die Kette fällt dort auf Lite zurück).
- Hinweis: KI/LLMs werden für die Photometrie bewusst **nicht** genutzt — PCC ist eine Messung
  (Sternfarben gegen Katalog), kein Ermessen.
- `astroquery`/`scipy`/`lensfunpy` als optionale Abhängigkeiten dokumentiert. +4 Tests (97 gesamt, grün).

## [1.21.0] – 2026-06-27
### Profi-Tool-Lücken-Welle — alle restlichen 🟡/❌ aus dem Vergleich eingebaut
Schließt die letzten Teil- und offenen Punkte aus dem Profi-Tool-Vergleich (Helicon/Zerene,
Siril/PixInsight/APP, Photomatix/Lightroom, Sequator/StarStaX, Hugin/PTGui, RawTherapee/darktable).
Reines OpenCV/NumPy(/scipy).
- **GraXpert/StarNet laufen jetzt automatisch:** LZW-TIFF-Bug behoben (cv2 schreibt TIFFs per Default
  LZW-komprimiert, was GraXpert/StarNet via `tifffile` nicht lesen können) — Eingaben werden transparent
  unkomprimiert umgeschrieben, der Starless-/Gradienten-Schritt greift jetzt von selbst.
- **Astro — volles GHS-Strecken** (`--astro-stretch-mode ghs`, `--astro-ghs-d/-b/-sp`): voll parametrischer
  Generalised Hyperbolic Stretch (Intensität D, Charakter b, Symmetriepunkt SP), numerisch integriert →
  garantiert monoton, bildet [0,1]→[0,1].
- **Astro — Linear-Fit-Clipping** (`--astro-method linearfit`): PixInsight-artiger Geraden-Fit je Pixel +
  Residuen-Verwerfung — besser als Sigma-Clipping bei wenigen Subs.
- **Astro — TPS-Feinregistrierung** (`--astro-tps`): Thin-Plate-Spline gegen Restverzeichnung
  (Feldkrümmung bei Weitwinkel/Refraktor) → runde Sterne über das ganze Feld.
- **Astro — echtes Drizzle** (`--astro-drizzle-true`, `--astro-pixfrac`): echte Variable-Pixel Linear
  Reconstruction (inverser Punktkernel mit pixfrac, Fluss+Gewicht) → Auflösungsrückgewinnung aus
  geditherten Subs statt nur Hochskalieren.
- **Astro — photometrischer Farbabgleich** (`--astro-pcc`): stern-basierter neutraler Weißabgleich aus
  vielen ungesättigten Sternen (PCC-lite, kein Online-Katalog nötig).
- **HDR — Radiance-Tonemapping** (`--hdr-method radiance`, `--hdr-tonemap reinhard|mantiuk|drago`):
  Debevec-Radiance-Map + Tonemapping als dramatische Alternative zur Exposure Fusion.
- **Langzeit — Sigma-Clipping** (`--longexp-sigma`) und **Vordergrund einfrieren** (`--longexp-freeze`,
  Sequator-Stil: Himmel langzeitbelichtet, Boden scharf aus einem Einzelbild).
- **Fokus — Helicon-Regler Radius/Smoothing** (`--focus-radius`, `--focus-smoothing`) für depthmap/average
  und **Halo-Retusche** (`--focus-method halofix`): Dual-Output — PMax-Schärfe auf die Pixel-Hülle der
  Quellen begrenzt → Schärfe ohne Halo-Über/Unterschwinger.
- **RAW — Objektivkorrekturen** (`--lens-auto` via lensfun wenn installiert, sonst
  `--lens-vignette/-distortion/-ca`) und AMaZE-Demosaic-Versuch mit sauberem Fallback.
- Alles in CLI + GUI + i18n verdrahtet; +9 Engine-Tests (93 gesamt, grün).

## [1.20.0] – 2026-07-13
### Profi-Tool-Welle — jedes Modul aufgewertet (recherchiert gegen Helicon/Zerene, AutoStakkert/PSS, Siril/PixInsight, Photomatix/Sequator/Hugin, RawTherapee/darktable)
Die modulübergreifende Erkenntnis — **lokale (nicht-rigide) Ausrichtung** — plus die wirkungsvollste
Technik je Profi-Tool, in reinem OpenCV/NumPy. Siehe `docs/ROADMAP.de.md`.
- **Fundament lokale Ausrichtung (`core/align_local.py`):** ECC-Subpixel (helligkeitsinvariant) +
  gedeckelter dichter Optical-Flow — gemeinsamer Baustein.
- **Lucky Imaging — echtes Multi-Point (MAP):** AP-Raster, pro Region beste Frames + Subpixel-Versatz,
  nahtloser Hann-Blend (`lucky_stack_map`). Speichert immer auch das schärfste Einzelbild. (Ehrlich:
  bei strukturarmen/niedrig aufgelösten Scheiben kann das Einzelbild gewinnen; MAP glänzt bei
  detailreichen Mond-/Planeten-Zielen.)
- **Wavelet-Schärfung (`core/wavelet.py`):** à-trous Multi-Skalen-Boost + Entrauschen (RegiStax-Stil),
  farbtreu. Geteilt von Lucky/Astro/Editor.
- **Astro:** lokale Normalisierung vor der Rejection (`--astro-local-norm`) + MTF-/Histogramm-Stretch
  (`--astro-stretch-mode mtf`, PixInsight-AutoSTF-Stil, reversibel).
- **HDR:** Deghosting (`--hdr-deghost`, bewegungsmaskierte Referenz-Fusion).
- **Langzeit:** Kometen-Modus + Strichspuren-Lückenfüllung (`--longexp-gapfill`).
- **Panorama:** explizite `cv2.detail`-Pipeline (Projektion, Belichtungsausgleich, GraphCut-Nähte,
  MultiBand-Blending) statt Black-Box-Stitcher, mit Rückfall.
- **RAW-Editor (`core/develop.py`):** Lichter-Rekonstruktion (`--raw-highlights`), Demosaic-Wahl
  (`--raw-demosaic`), Tonwertkurven (PCHIP), NLM-Entrauschen, lokale Anpassungs-Masken.
- **Fokus-Stacking:** Method A + Wavelet-Merge mit Konsistenz-Vote + Farb-Neuzuweisung
  (`--focus-method average|wavelet`).
- Alles in CLI + GUI verdrahtet, zweisprachig, +13 Tests (83 grün).

## [1.19.3] – 2026-07-12
### Fokus-Map liest sich besser (nur scharfe Bereiche färben)
- Die Fokus-Herkunfts-Karte zeigte in **strukturlosen/unscharfen Flächen** (z. B. Bokeh-Hintergrund)
  buntes **Zufallsrauschen** — dort gibt es keinen echten „schärfsten" Frame. Jetzt werden solche
  Flächen **neutral-grau** gelassen (Konfidenz aus der absoluten Kachel-Schärfe); gefärbt wird nur,
  wo wirklich **scharfe Kanten/Details** liegen. Die Form des Motivs ist sofort lesbar.
  (`focus_analysis.focus_map(mask_flat=True)`, Standard an)

## [1.19.2] – 2026-07-11
### Camera-Raw-Editor überall + HDR korrekt
- **„Bearbeiten" (Camera-Raw) funktioniert jetzt überall:** ist immer aktiv und öffnet ohne Lauf-
  Ergebnis einen Datei-Dialog für **jedes beliebige Bild — auch RAW** (wird treu entwickelt). HDR-
  Ergebnisse landen wie alle anderen im `stack/`-Ordner und sind damit direkt im Editor bearbeitbar.
- **HDR-Modus korrekt eingestuft:** `is_hdr` wird nicht mehr fälschlich als „Makro" behandelt —
  Fokus-Map und Retusche (beides fürs Fokus-Stacking) tauchen im HDR-Modus nicht mehr auf.

## [1.19.1] – 2026-07-11
### HDR-Looks (Presets gegen den flachen Fusion-Look)
- Exposure Fusion (Mertens) wirkt von Natur aus **flach** — neue **Tonlook-Presets** geben Pop, treu
  (nur Tonwerte, keine erfundenen Inhalte): `--hdr-look {neutral,natural,vivid,dramatic}` bzw.
  GUI-Auswahl „Look" im HDR-Modus. **Standard = `natural`** (dezenter Kontrast/Pop), damit HDRs nicht
  mehr flach rauskommen. `vivid` kräftiger, `dramatic` mit starkem lokalem Kontrast (CLAHE, Wolken/
  Struktur), `neutral` lässt das reine Fusion-Ergebnis. Umgesetzt im LAB-Raum: Schwarzpunkt,
  Kontrast-S-Kurve (Sigmoid), Clarity (lokaler Kontrast), Sättigung. (`hdr.apply_look`)

## [1.19.0] – 2026-07-10
### Neu — 📸 HDR-Modul (Exposure Fusion) + robustere Fokus-Ausrichtung
- **HDR aus Belichtungsreihen (`core/hdr.py`, Modus „📸 HDR"/`--hdr`):** Verrechnet AEB-Reihen
  (z. B. −1/0/+1 EV) per **Mertens Exposure Fusion** zu einem durchgezeichneten Bild — Lichter aus
  den dunkleren, Schatten aus den helleren Aufnahmen, ohne Tonemapping-Artefakte und ohne bekannte
  Belichtungszeiten. **Mehrere Reihen** in einem Ordner werden automatisch erkannt (`--hdr-bracket`
  für feste Gruppengröße) und einzeln verrechnet. **Freihand-Reihen werden vor der Fusion
  feature-basiert (rigide) ausgerichtet** → kein Ghosting. Klarstellung in der UI: HDR ≠ Fokus-Stacking.
- **Paarweise/sequenzielle Ausrichtung (`--align-sequential`, GUI „Paarweise ausrichten"):** Richtet
  jedes Frame an seinem **direkten Nachbarn** aus (2→1, 3→2, …) und kettet die Transformationen auf —
  statt alle auf ein globales Referenzbild. Benachbarte Frames sind fast identisch → sehr robuste
  Schätzung. Macht bei tiefen Stativ-Reihen mit großem Fokusbereich den Unterschied zwischen „hält"
  und „bricht".
- **Hierarchischer Baum-Merge (`--merge tree`, GUI „Baum-Merge"):** Verschmilzt paarweise
  (1+2, 3+4, …) und die Ergebnisse weiter — bei vielen Frames oft sauberer als alles flach auf einmal.

## [1.18.8] – 2026-07-09
### Makro: bewegtes Motiv + Depth-Map-Methode
- **Bewegtes Motiv (Motiv-Ausrichtung):** Neue Option „Bewegtes Motiv (auf das Motiv ausrichten)"
  (Ausrichtung-Gruppe) bzw. `--moving-subject`. Bei Motiven, die während der Schärfereihe leicht
  wandern (Blüte im Wind, Insekt), werden die Fotos **am Motiv** ausgerichtet statt am ganzen Bild;
  Aufnahmen, in denen sich das Motiv zu weit bewegt hat, werden **verworfen** — gegen Doppelkonturen.
  Die **Automatik erkennt** bewegte Motive selbst (Schwerpunkt-Wanderung der Farbsättigung) und
  schaltet die Motiv-Ausrichtung mit Anfänger-Klartext-Hinweis (Stativ/windstill) automatisch ein.
  Die Konfidenz-Anzeige wertet die (gewollt) verschobene, unscharfe Hintergrund-Zone nicht mehr
  fälschlich als Ghosting.
- **Depth-Map-Verschmelzung (Helicon „DMap"-Stil):** Neue Auswahl „Verschmelzungs-Methode" bzw.
  `--focus-method {pyramid,depthmap}`. `depthmap` wählt pro Bildpunkt das **schärfste Foto**
  (potenzgewichtet, lochfrei) — stark bei **harten Tiefenkanten** (Insekten, Münzen, Platinen).
  Standard bleibt die **Laplace-Pyramide**, die bei feinen/weichen Strukturen (Blüten, Fell) in
  Tests klar schärfer ist; die Methode ist ehrlich beschriftet, damit man je Motiv das Richtige wählt.

## [1.18.7] – 2026-07-08
### Starless-Workflow: Nebel + Sterne live einstellbar
- StarNet läuft **einmal**, danach lassen sich **Nebel-Boost** und **Stern-Stärke** über zwei Regler
  (Astro-Bereich: „Starless: Nebel / Sterne") **sofort** nachregeln — die Vorschau aktualisiert in
  ~30 ms, ohne dass StarNet neu rechnet (die Ebenen werden gecacht). So bekommt man Sterne dezenter
  oder kräftiger, Nebel flacher oder voller — alles sichtbar im Vorschaubild. (Klarstellung: das
  Endbild enthält selbstverständlich die Sterne; nur die separate `*_nebula`-Datei ist sternenlos.)

## [1.18.6] – 2026-07-07
### Starless-Workflow: kräftigerer, kernschonender Nebel-Boost
- Der Nebel-Boost im Starless-Workflow hebt jetzt **schwache/mittlere Nebelbereiche deutlich an**
  (asinh-Lift), lässt aber den **bereits hellen Kern unverändert** (Kern-Maske) — so brennt z. B.
  der M42-Trapez-Kern nicht weiter aus, während die äußeren Hα-Schwingen sichtbar mehr Struktur
  zeigen. Plus lokaler Kontrast + dezente Sättigung.

## [1.18.5] – 2026-07-06
### Neu — ⭐ Starless-Workflow (StarNet++ Anbindung)
Voll automatisierter „Profi-Weg" für Astro: **Sterne trennen → Nebel verstärken (lokaler Kontrast +
dezente Sättigung) → Sterne per Screen-Blend sauber zurück** (`1−(1−Nebel)·(1−Sterne)`). Davor läuft
GraXpert (Gradient) auf dem Linearbild, danach unsere Palette/Streckung. Holt deutlich mehr
Nebelstruktur raus, ohne Sterne aufzublähen. (`core/starless.py`.)
- **Modus-abhängig, immer erklärt:** Im **Anfänger-Modus** macht „✨ Veredeln" den vollen Workflow
  automatisch (wenn StarNet da ist). Im **Profi-Modus** bleibt „Veredeln" schlank (nur GraXpert) und
  der volle Workflow liegt unter **Werkzeuge → Starless-Workflow**; einzelne Schritte (nur StarNet /
  nur GraXpert) ebenfalls dort. Jeder Schritt wird im Log erklärt.
- **StarNet++ Auto-Erkennung** schon in v1.18.4 erweitert. **macOS-Hinweis** (Guide + bei fehlendem
  Tool): unsignierte StarNet-Binärdatei einmal mit `xattr -dr com.apple.quarantine <ordner>` entsperren.

## [1.18.4] – 2026-07-05
### Astro: Feinschliff nach Feedback
- **Weicherer Auto-Stretch:** Schwarzpunkt von Median+0.5·MAD auf **0.25·MAD** gesenkt und Kern-Schutz
  früher (ab 80 % statt 85 %). Zeigt **mehr von schwachen Nebel-Außenbereichen**, ohne das Rauschen
  hochzuziehen; der helle Kern bleibt geschützt (keine weitere Überstrahlung). Sterne bleiben gleich.
- **Paletten umbenannt & neu sortiert** (verständlicher, sinnvolle Default-Reihenfolge):
  **HOO — naturgetreu (Dual-Band)** · **Bicolor — warm/natürlich** · **Foraxx — dynamisch** ·
  **SHO Gold — synthetischer Hubble-Look**.
### Externe Tools
- **StarNet++ Auto-Erkennung erweitert:** sucht jetzt auch in `~/siril/starnet`, `~/Documents/starnet`,
  `~/StarNet` und im Siril-App-Ordner. (Hinweis: macOS kann die unsignierte StarNet-Binärdatei
  quarantänen — einmalig `xattr -dr com.apple.quarantine <ordner>` nötig.)
- **Siril liest OSC jetzt farbig:** beim Konvertieren wird **CFA automatisch debayert** (`-debayer`,
  wenn BAYERPAT im Header) — vorher kam aus dem Siril-Pfad nur Graustufen.

## [1.18.3] – 2026-07-04
### Aufgeräumt (Code)
- **Tote Imports entfernt** (pyflakes): ~18 ungenutzte Imports in main_window.py/components.py
  (u. a. hashlib, subprocess, ungenutzte Qt-Klassen, nicht genutzte components-Re-Importe),
  eine ungenutzte Variable (`peaks`) und ein f-string ohne Platzhalter. Keine Funktionsänderung.
- README-Screenshots auf den aktuellen v1.18.2-Stand gebracht (übersetzte UI, ausklappbares Astro).

## [1.18.2] – 2026-07-03
### UI aufgeräumt + Style konsolidiert (Stabilisierung)
- **Astro-Panel entrümpelt:** selten gebrauchte Optionen (Engine, Bias, FITS, Hot-/Cold-Pixel,
  Drizzle, Binning) sitzen jetzt in einem **ausklappbaren „Erweitert"-Abschnitt** (standardmäßig
  eingeklappt). Häufiges (Methode, Kappa, Ausrichten, Dark/Flat, Auto-Kalibrierung, Filter, Palette,
  Sessions) bleibt direkt sichtbar. Neue wiederverwendbare `CollapsibleSection`.
- **Layout-Bug behoben:** zwei Astro-Elemente lagen auf derselben Grid-Zeile (überlappten) — getrennt.
- **Style konsolidiert:** wiederkehrende Inline-Stile (grüne Abschnitts-Überschriften, graue Hinweise)
  durch zentrale THEME-Regeln (`QLabel#sectionHeader`, `QLabel#hint`) ersetzt — weniger Magie-Strings,
  einheitlicheres Aussehen.
- Keine Funktionsänderung, keine neuen Features.

## [1.18.1] – 2026-07-02
### Stabilisierung (Übersetzungen + Doku)
- **Englisches UI war zur Hälfte deutsch — behoben.** Rund 90 sichtbare Strings standen nicht in
  `tr()` (u. a. der **komplette Bearbeiten-/Retusche-Dialog** in components.py, wo `tr` nicht mal
  importiert war) und erschienen im englischen UI auf Deutsch. Alle gewrappt + englische
  Übersetzungen ergänzt (en.json deutlich gewachsen). DE bleibt unverändert (Schlüssel = deutscher Text).
- **i18n-Test verschärft:** neuer Regressions-Schutz, der rohe deutsche UI-Strings (in QLabel/
  QPushButton/QCheckBox/QGroupBox/setToolTip/setWindowTitle/setPlaceholderText/_row) erkennt, die
  nicht in `tr()` stehen — damit die Lücke nicht zurückkommt.
- **Handbuch (DE):** Der Dual-Band/Schmalband-Block stand fälschlich im **Makro**-Kapitel; jetzt
  korrekt im **Astro**-Abschnitt (wie in der EN-Anleitung).
- Keine neuen Features — bewusste Stabilisierungsrunde.

## [1.18.0] – 2026-07-01
### Schneller
- **Parallele Registrierung:** die Ausricht-Schleife nutzt jetzt alle Kerne (OpenCV gibt den GIL
  frei) statt seriell zu laufen — deutlich schneller bei vielen Frames.
- **Palette sofort umschalten:** ein Dual-Band-Palettenwechsel (HOO/SHO/Foraxx/Bicolor) färbt das
  fertige 32-bit-Linearbild **in Millisekunden neu ein**, statt den ganzen Stack neu zu rechnen.

### Besser (Ergebnis)
- **Weit geditherte Frames zurückholen:** Frames, die sich nicht an die Referenz ausrichten lassen,
  werden über eine **Cluster-Brücke** (Sub-Referenz → ORB-Brücke → Verkettung) gerettet — JEDER
  zurückgeholte Frame wird verifiziert (Sterne müssen sauber auf die Referenz fallen), sonst bleibt
  er außen vor. (Im Test: 15 → 17 von 20 Frames, ohne Verschmieren.)
- **Kalibrierung automatisch erkennen:** dark-/flat-/bias-Unterordner werden im Aufnahme-Ordner
  (und darüber) gefunden und angewendet — entfernt Amp-Glow/Vignette ohne Handarbeit.
- **Binning (2×/3×):** fasst Pixel zusammen → höheres SNR, rundere/kleinere Sterne (gut bei
  überabgetasteten Daten).
- **Mehrere Nächte/Sessions kombinieren:** „➕ Weitere Nacht/Session" führt mehrere Aufnahme-Ordner
  desselben Objekts zu EINEM Stack zusammen (mehr Integration = besseres Ergebnis).

### Einfacher
- **Live-Vorschau:** während des Stackens (Astro & Makro/Fokus) zeigt ForgePix laufend ein
  Zwischenergebnis, statt erst am Ende.

### CLI
- Neu: `--bin {1,2,3}`, `--also <ordner…>` (weitere Sessions), `--no-auto-calib`.

### Tests
- +3 Tests (Binning, Kalibrier-Auto-Erkennung). 62 grün.

## [1.17.0] – 2026-06-30
### Neu — One-Click „✨ Veredeln" (GraXpert-Anbindung)
- **Veredeln-Button in der Ergebnis-Leiste (Astro/Langzeit/Hybrid):** schickt das fertige
  32-bit-Linearbild mit EINEM Klick durch **GraXpert** — erst Gradienten-/Hintergrund-Extraktion,
  dann KI-Entrauschung — und reimportiert das Ergebnis automatisch. Der übliche Schritt nach dem
  Stacken, ohne Tool-Wechsel. (`tools_engine.run_graxpert_enhance`.)
- **Freundlicher Hinweis statt Fehler, wenn ein Tool fehlt:** ist GraXpert (oder StarNet) nicht
  installiert, erklärt ForgePix in einem Dialog, was das Tool macht und wo es das **kostenlos** gibt
  (graxpert.com / starnetastro.com), und bietet an, das fertige Linearbild im Dateimanager zu zeigen.
  Pfade unter **Setup → Externe Tools** (oder Auto-Erkennung). Gilt auch für die Einzel-Aufrufe
  GraXpert/StarNet im Werkzeuge-Menü.
- Hinweis: RC-Astro (BlurXTerminator/StarX/NoiseX) sind proprietäre KI-Modelle und lassen sich nicht
  nachbauen — ForgePix bindet die freien Tools GraXpert/StarNet ein.

### Tests
- +2 Tests für die Tool-Anbindung (Hinweis-Infos, sauberer Abbruch ohne GraXpert). 59 grün.

## [1.16.19] – 2026-06-29
### Behoben (Astro: türkise Sterne neutralisiert, Farben ruhiger)
- **Sterne leuchteten knallig cyan/türkis.** In Schmalband ist Sternfarbe ein Artefakt (durchs
  Dual-Band-Filter kommen nur Hα-Rot + OIII-Cyan → türkise Sternkugeln). Die Stern-Entsättigung
  erfasste bisher nur die hellsten Kerne (Helligkeits-Gate zu hoch) und ließ den farbigen **Glow/Hof**
  stehen. Jetzt: niedrigeres Gate (auch mittelhelle Sterne) **plus Aufweiten der Maske auf die
  Sternhöfe** → Sterne werden neutral/weiß, der Nebel behält seine Farbe.
- **Sättigung-Default 1.1 → 1.05** (CLI/GUI/KI) — ruhigere, natürlichere Farben.

## [1.16.18] – 2026-06-28
### Behoben (Astro: echte Bearbeitung statt „Comic" — Sterne rund, Rauschen runter)
Gründliche Diagnose an echten IC-5146-Daten (Dual-Band, ASI294MC Pro) hat zwei ernste Fehler
aufgedeckt und behoben:

- **Sterne waren tropfenförmig (mit Geist) — Registrierungs-Bug.** `cv2.phaseCorrelate` rastete
  bei Astro-Frames auf dem **festen Fixed-Pattern** (Hotpixel/Amp-Glow) ein und verfehlte die über
  die Nacht **gewanderten Sterne** komplett (Residuum bis ~27 px → verschmierte Sterne). Ersetzt
  durch **stern-basiertes Offset-Voting** (robust gegen Hotpixel) + RANSAC-Feinausrichtung; ORB als
  Fallback für große Dither-Sprünge. Sterndetektion von Otsu (fand nur ~5 Sterne) auf eine
  **rauschadaptive MAD-Schwelle** (100–200 Sterne) umgestellt. Residuum jetzt **<1 px = runde
  Sterne**. Frames, die sich nicht sicher ausrichten lassen (z. B. weit weggedithert, kaum
  Überlappung), werden **übersprungen statt verschmiert reingemittelt**.
- **Ergebnis viel zu knallig/verrauscht — Stretch-Defaults entschärft.** Schwarzpunkt liegt jetzt
  am **robusten Himmelshintergrund** (Median + 0.5·MAD) statt bei festen 0,08 % → Hintergrund wird
  dunkel, Rauschen wird nicht hochgezogen. **Chroma-Entrauschung** (Farbe glätten, Luminanz scharf)
  killt den bunten Grieß. Default-Stretch von 14 → **6**, Sättigung 1.3 → **1.1**; KI-Vorschlag
  ebenso gedeckelt (Strength ≤12, Sättigung ≤1.25). GUI-Regler-Defaults angepasst.

### Tests
- +2 Registrierungs-Regressionstests (Drift trotz fester Hotpixel finden; MAD-Sterndetektion). 57 grün.

## [1.16.17] – 2026-06-27
### Tests & Doku (Dual-Band-Paletten nachgezogen)
- **Tests für alle Paletten:** Bisher war nur HOO testabgedeckt. Jetzt auch **SHO** (Hα→gold),
  **Foraxx** (reines Hα bleibt rot) und **Bicolor** (synthetisches Grün vorhanden) — 55 Tests grün.
- **Handbuch (DE/EN) aktualisiert:** Der Astro-Abschnitt beschrieb nur HOO. Jetzt sind **Filter-Auswahl
  (SVBony SV220 / L-eXtreme, Auto-Erkennung)** und alle **vier Paletten** (HOO · SHO · Foraxx · Bicolor)
  dokumentiert.

## [1.16.16] – 2026-06-27
### Hinzugefügt (Dual-Band: Bicolor-Palette)
- **Vierte Palette „Bicolor" (Cannistra-Technik):** Aus den zwei vorhandenen Schmalband-Kanälen
  (Hα, OIII) wird der fehlende **synthetisch errechnet** — hier das **Grün** als G = max(OIII, 0.5·Hα).
  Ergebnis: natürlicheres, wärmeres Bernstein/Gold, **weniger Magenta** und neutralere Sterne als
  reines HOO. Auswahl jetzt: **HOO · SHO (gold) · SHO Foraxx · Bicolor** — GUI-Dropdown + CLI
  `--palette hoo|sho|foraxx|bicolor`. Wie immer: SII bleibt außen vor (nur Hα+OIII vorhanden).

## [1.16.15] – 2026-06-26
### Hinzugefügt (Dual-Band: Foraxx-Palette)
- **Dritte Palette „SHO Foraxx" (dynamisch):** Recherchiert (thecoldestnights.com / Foraxx-Methode)
  und eingebaut — der Grün-Kanal wird je nach Hα·OIII-Stärke gemischt: G = f·Hα + (1−f)·OIII mit
  f = (Hα·OIII)^(1−Hα·OIII). Dadurch **reines Hα → rot, Hα+OIII gemischt → gold, reines OIII → blau**
  (nuancierter als das flache SHO; rein-Hα-Ziele bleiben korrekt rot statt erzwungenem Gold).
  Auswahl jetzt: **HOO · SHO (gold) · SHO Foraxx (dynamisch)** — GUI-Dropdown + CLI `--palette
  hoo|sho|foraxx`. SII bleibt synthetisch (kein echtes SII in Dual-Band).

## [1.16.14] – 2026-06-26
### Hinzugefügt (Dual-Band-Palette: synthetisches SHO)
- **SHO/Hubble-Palette aus Dual-Band (gefaktes SII):** Neue Palette-Auswahl bei Dual-Band —
  **HOO** (rot+teal, datentreu) oder **SHO synthetisch** (Hubble gold+blau). Da Dual-Band **kein
  echtes SII** enthält, wird SII aus Hα **synthetisiert** (gängige Narrowband-Praxis): Rot=SII(≈Hα),
  Grün=0.8·Hα+0.2·OIII, Blau=OIII → Hα-Bereiche werden gold, OIII blau. Klar als „synthetisch,
  nicht wissenschaftlich" gekennzeichnet. GUI-Palette-Dropdown + CLI `--palette hoo|sho`. Sterne
  bleiben entsättigt, Nebel farbig.

## [1.16.13] – 2026-06-26
### Geändert (Astro: Filter einstellbar)
- **Filter-Auswahl im Astro-Modul** statt einfachem Häkchen: Dropdown **„Kein Filter / Breitband"**
  vs. **„Dual-Band Ha+OIII (z. B. SVBony SV220, L-eXtreme)"**. Wird zusätzlich automatisch aus dem
  FITS-Header erkannt. Dual-Band → HOO-Verarbeitung (rot+teal), Breitband → Farbkalibrierung+SCNR.
  Einstellung wird gemerkt.

## [1.16.12] – 2026-06-26
### Hinzugefügt / Geändert (Astro-Qualität)
- **Stern-basierte Registrierung:** Bei „Translation + Feldrotation" werden jetzt echte
  **Sternzentren** erkannt und gematcht (RANSAC-Affine), statt allgemeiner Bildmerkmale (ORB bleibt
  Fallback) — genauere Ausrichtung.
- **Stern-Entsättigung in HOO:** kleine, kontrastreiche Punkte (Sterne = Kontinuum) werden neutral
  gezogen → kein rot/teal-Farbsaum mehr (Bayer-R/B-Versatz + chromatische Aberration); **ausgedehnte
  Nebel behalten ihre Farbe** (lokale-Kontrast-Maske, nicht nur Helligkeit).
- Zusammen mit der sauberen Hα/OIII-Trennung: rote Nebel, neutraler Hintergrund, neutrale Sterne.

## [1.16.11] – 2026-06-26
### Geändert (Dual-Band: sauberere Linien-Trennung)
- **HOO trennt Hα und OIII jetzt sauber in zwei Signale:** Hα aus dem **Rot**-Kanal, OIII aus dem
  **Blau**-Kanal (statt `max(G,B)` — Grün ist beim OSC am stärksten Hα-kontaminiert). Zusätzlich
  Hintergrund pro Kanal abziehen + **leichte lineare Entmischung** (Hα −= k·OIII, OIII −= k·Hα)
  gegen Restkreuztalk. Ergebnis: reineres Rot/Teal, neutraler Hintergrund — klar zwei Töne.

## [1.16.10] – 2026-06-26
### Hinzugefügt (Dual-Band-Farbe — HOO)
- **Dual-Band wird jetzt als HOO verarbeitet:** Bei Dual-Band/Schmalband (Ha+OIII) werden die
  Linien **getrennt** — Hα (rot, Rot-Kanal) und OIII (teal, Grün+Blau) — **einzeln normalisiert**
  (damit das oft schwächere OIII sichtbar wird) und neu kombiniert (Rot=Hα, Grün+Blau=OIII). Ergebnis:
  rote Hα-Nebel **und** tealfarbene OIII-Bereiche statt rot-dominiert; Sterne bekommen natürliche
  (teal/weiß) Farben, Hintergrund neutral. Greift automatisch im Dual-Band-Modus (Schalter oder
  Header-Erkennung). +1 Test (52).
### Hinweis
- Hα-dominierte Ziele (z. B. IC 5146 Kokon) bleiben überwiegend rot — das ist astrophysikalisch
  korrekt (wenig OIII). Teal wird bei OIII-reichen Zielen (Cirrus, planetarische Nebel) deutlich.
- Sternform: rotate-Ausrichtung macht Sterne rund; ein Restversatz bleibt registrierungsbedingt
  (eine stern-basierte Registrierung als künftiger Schritt würde sie weiter schärfen).

## [1.16.9] – 2026-06-26
### Hinzugefügt
- **Masken-Pinsel im Editor (Helligkeit/Klarheit lokal):** Zusätzlich zur Auto-Maske lässt sich
  die Anpassung jetzt **von Hand malen** — **+ Aufnehmen** (wirkt dort) bzw. **− Schützen** (nimmt
  es dort weg), weicher Rand, einstellbare Pinselgröße, „Maske löschen". Start ist die Auto-Maske
  (falls aktiv), sonst leer. Funktioniert für **Astro & Makro**. **Tastensteuerung:** B Pinsel
  ein/aus · A/S Aufnehmen/Schützen · [ ] Pinselgröße · Backspace Maske löschen. +1 Test (51).

## [1.16.8] – 2026-06-26
### Geändert (Aufräumen — Projektstruktur)
- **Engine-Module nach `core/` verschoben:** Der Projekt-Root enthält jetzt nur noch die
  Start-Datei `focus_stack_gui.py` (+ `ui/`, `core/`, `assets/`, `docs/`, `lang/`, `tests/`) statt
  13 lose `.py`-Dateien — übersichtlicher, weniger erschlagend. Kein Verhaltenswechsel: Engine
  (astro/stacker/focus_*/longexp/mosaic/parallel/siril/tools/constants/i18n) liegt in `core/`,
  per Pfad eingebunden (`--paths core` im Build, hidden-imports unverändert). i18n findet `lang/`
  weiterhin (Quelle + Bundle), `SCRIPT` zeigt auf `core/`. 50 Tests grün, App + Pipeline + i18n
  in Source-Mode verifiziert.

## [1.16.7] – 2026-06-26
### Hinzugefügt
- **Auto-Maske im Editor (lokale Helligkeit, ohne Malen):** Neue Option „🎯 Auto-Maske: nur Motiv
  aufhellen" — Belichtung/Klarheit/Tonwerte wirken nur auf die **mittleren Helligkeiten** (Nebel/
  Motiv), während **heller Kern/Sterne und dunkler Hintergrund geschützt** bleiben (weiche
  Luminanz-Maske). Funktioniert für **Astro UND Makro**, ein Klick — ideal für Anfänger. +1 Test (50).
- **Dual-Band-Filter wird auch automatisch erkannt:** Steht der Filtername im FITS-Header
  (Dual/Duo/Extreme/Enhance/OIII/SHO/HOO …), wird die Grün-Entfernung automatisch ausgeschaltet
  (OIII bleibt). Sonst greift der manuelle Schalter. Also: erkannt, WENN in den Metadaten — sonst
  einstellbar.

## [1.16.6] – 2026-06-26
### Behoben/Hinzugefügt (Dual-Band-Korrektheit)
- **Grün-Entfernung nicht mehr erzwungen — neue Option „Dual-Band/Schmalband-Filter (Ha+OIII)":**
  Mit Dual-Band-Filter ist Grün echtes **OIII-Signal** (landet beim OSC-Sensor teils im Grün-Kanal);
  die automatische SCNR-Grün-Entfernung hätte es zerstört (→ „nur rot"). Ist der Schalter an, wird
  KEINE Grün-Entfernung gemacht, OIII (Teal) bleibt erhalten. Ohne Filter/Breitband bleibt SCNR aktiv
  (entfernt Grünstich + grüne Hotpixel). CLI: `--dualband`. Persistiert, +i18n.
  Hinweis: Für ernsthafte Dual-Band-/Narrowband-Bearbeitung (HOO/SHO-Palette) ist der **lineare
  32-bit/FITS-Export → PixInsight/Siril/GraXpert** der richtige Weg — der bleibt unangetastet.

## [1.16.5] – 2026-06-26
### Behoben (Astro-Farbe)
- **Grünstich entfernt (SCNR):** Astro-Vorschau begrenzt Grün auf den Schnitt von Rot/Blau — in
  Deep-Sky ist Grün praktisch nie echtes Signal (kommt von OSC-Bayer/Lichtverschmutzung). Entfernt
  zugleich grüne Hot-Pixel-/Stern-Sprenkel. Subtraktiv/treu, läuft VOR dem Strecken. +1 Test (49).
  (Reste wie schwache Amp-Glow-/Satelliten-Spur brauchen Dark-Frames — Kalibrierung.)

## [1.16.4] – 2026-06-26
### Behoben (Astro-Qualität — beim Verifikations-Lauf gefunden)
- **Standard-Ausrichtung war `shift` (nur Translation):** Bei realen Datensätzen mit Feldrotation
  führte das zu **länglichen, farbig getrennten Sternen** und einem flachen Bild (am IC 5146 / ASI294
  nachgewiesen). Standard ist jetzt **`rotate` (Translation + Feldrotation)** — korrigiert auch
  gedrehte Felder, funktioniert ebenso bei reiner Nachführung. Sterne werden rund.
- **Hot-/Cold-Pixel-Korrektur standardmäßig an:** entfernt die farbigen Einzelpixel-Punkte
  (Bayer-/Sensor-Hotpixel), die vorher als Farbsprenkel sichtbar waren.
- Astro-Screenshot = realer IC 5146 (Kokonnebel) mit runden Sternen.

## [1.16.3] – 2026-06-26
### Behoben (CI)
- **tests.yml:** `psdtags` fehlte unter den CI-Abhängigkeiten → der neue Ebenen-TIFF-Regressionstest
  brach in GitHub Actions (lokal grün). psdtags ergänzt; Test überspringt zusätzlich sauber, falls
  psdtags fehlt. CI wieder grün.

## [1.16.2] – 2026-06-26 — Beta-Stabilisierung
### Behoben (beim Verifikations-Lauf gefunden)
- **Photoshop-Ebenen blieben bei EXIF-Übernahme erhalten:** Die eingebaute EXIF-Übernahme schrieb
  TIFFs neu und hätte dabei ein **Ebenen-TIFF flachgemacht** (Photoshop-ImageSourceData verloren).
  Solche Dateien werden jetzt erkannt (Tag 37724) und beim EXIF-Schreiben übersprungen — Ebenen
  bleiben erhalten. Regressionstest ergänzt (48 Tests).
### Geändert (Doku)
- **README EXIF-Bullet präzisiert** (DE/EN): „EXIF/Provenienz wird übernommen, wo möglich — JPEG mit
  EXIF, TIFF mit Kern-Provenienz, vollständige TIFF-Metadaten optional via exiftool" statt pauschal
  „EXIF bleibt erhalten".
### Verifiziert (echte Daten, lokal auf macOS)
- Makro-Stack (JPG-Serie) + Ghost-Map · Export JPG/16-bit-TIFF/Photoshop-Ebenen-TIFF + EXIF-Übernahme
  · Seestar-FITS M 42 (GRBG, Feldrotation, Farbe) · ASI294MC-FITS IC 5146 (RGGB-Auto-Erkennung,
  Translation, Farbe) · Sony-ARW-Entwicklung (16-bit + EXIF) · Streamed-Ghost-Map. KI-Pfad end-to-end
  über Spark (Qwen3.6-27B). Offen: native Win/macOS-Starttests (nur CI-Build); Stern-Farbfransen bei
  OSC = Feinschliff.

## [1.16.1] – 2026-06-26
### Hinzugefügt (Astro-Aufbereitung: einstellbar + KI)
- **Drei Astro-Regler für das Vorschau-Bild — Auto (KI) oder manuell:** **Aufhellung** (5–30),
  **Sättigung** (1.0–1.6) und **Farbkalibrierung** (0–1). Standard = „Aufbereitung automatisch
  (KI / Standard)": die KI erkennt jetzt auch den **Farbstich** und schlägt die Farbkalibrierung
  vor (zusätzlich zu Aufhellung/Sättigung). Haken entfernen → alles selbst einstellen
  (GUI-Regler bzw. CLI `--astro-bright/--astro-saturation/--astro-color`). Werte werden gemerkt.
- `astro.color_balance(strength)` ist jetzt **blendbar** (0 = aus … 1 = voll). Wirkt nur aufs
  Vorschau-JPG; lineare Exports bleiben faithful.
- +1 Test (47). Ordner-Hinweis: Build-Artefakte sind bereits per `.gitignore` ausgeschlossen.

## [1.16.0] – 2026-06-26
### Hinzugefügt / Geändert (Astro-Farbe & -Qualität)
- **Debayering von OSC-FITS:** Farbkameras (Seestar, ZWO ASI …) liefern Bayer-Rohdaten als 2D-FITS
  — die wurden bisher als Graustufen gelesen (graues Ergebnis). Jetzt wird debayert → **echte Farbe**.
- **Bayer-Muster-Auto-Erkennung:** `BAYERPAT` wird aus dem Header gelesen; fehlt er, wird das Muster
  **selbst erkannt** (probiert alle 4, wählt das mit den geringsten Farb-Artefakten). Verifiziert:
  GRBG (Seestar) und RGGB (ASI294MC) korrekt aus den Rohdaten erkannt.
- **Farbkalibrierung fürs Vorschau-Bild:** Hintergrund pro Kanal neutralisieren + Sterne neutral
  abgleichen → gegen den Rotstich von OSC/LP-Filter, echte Nebelfarben (blaue Reflexion, rotes Ha).
  Die linearen Exports (16/32-bit, FITS) bleiben faithful für GraXpert/StarNet/PixInsight.
- **Highlight-/Kern-Schutz beim Strecken:** helle Bereiche werden sanfter gestreckt (Kern bleibt
  strukturiert statt weißem Klecks) + leichter Farb-Boost.
- **KI schlägt Aufhellung fürs fertige Astro-Bild vor** (Stärke/Sättigung/Kern-Schutz), mit der
  ausdrücklichen Vorgabe, den Kern NICHT weiter aufzuhellen — nur das schwache Signal.
- +3 Tests (46 gesamt). Echter M 42-Stack (Seestar, Feldrotation, Spark-KI) als 03_astro.png.

## [1.15.1] – 2026-06-26
### Behoben (kritisch)
- **Ergebnis-Anzeige stürzte ab:** Seit der Modularisierung (v1.10.1) fehlte in `ui/result_view.py`
  der Import von `IMG_EXTS` — `_find_result`/`_show_result` warf nach **jedem** Lauf einen
  `NameError`, das Ergebnis wurde nicht angezeigt. Import ergänzt. Neuer Regressionstest deckt
  den kompletten Anzeige-Pfad ab; pyflakes-Scan bestätigt: keine weiteren fehlenden Importe.
### Geändert
- **Echter Astro-Screenshot:** `03_astro.png` zeigt jetzt einen realen ForgePix-Stack von **M 42
  (Orion)** aus 49 Seestar-Subs (Feldrotation + Sigma-Rejection), inkl. KI-Sub-Bewertung.

## [1.15.0] – 2026-06-26
### Hinzugefügt
- **EXIF auch in 16-bit-TIFF — ohne exiftool:** TIFF-Ausgaben bekommen jetzt die Kern-Provenienz
  (Kamera/Modell/Datum als Baseline-Tags + lesbare Zusammenfassung mit Brennweite/Blende/ISO/
  Belichtung in der Bildbeschreibung) eingebaut via `tifffile` — **pixelidentisch** (Lesen/Schreiben
  über tifffile, kein BGR/RGB-Swap). Die vollständige EXIF-Unter-IFD je Einzeltag bleibt der
  exiftool-Kür vorbehalten (wird automatisch bevorzugt, wenn vorhanden).
- **Geister-Karte auch bei großen/gestreamten Stacks:** Neue speicherschonende
  `disagreement_map_streamed()` (lädt EIN Frame nach dem anderen, Online-Varianz nach Welford,
  downscaled + ausgerichtet). Damit gibt es Ghost-Map/KI-Retusche-Hinweis jetzt auch im
  RAM-schonenden Großstack-Pfad (vorher dort nicht verfügbar).
- +2 Tests (42 gesamt).

## [1.14.3] – 2026-06-26
### Hinzugefügt (selbst-enthaltend)
- **EXIF-Übernahme ohne exiftool — mitgeliefert:** Kamera/Objektiv/Brennweite/Blende/ISO/Belichtung
  werden jetzt **eingebaut** auf die **JPEG-Ausgaben** übertragen (via `piexif`; Quelle JPEG/TIFF
  direkt oder RAW über die Kernfelder). Damit braucht der Installer **keine** Zusatz-Installation
  mehr für die EXIF-Übernahme. exiftool wird weiter automatisch **bevorzugt**, wenn vorhanden, und
  bleibt die Kür für vollständige Metadaten auf 16-bit-TIFF.
- `piexif` als Abhängigkeit (requirements + CI + Installer-Bundle). +1 Test (40 gesamt).

## [1.14.2] – 2026-06-26
### Hinzugefügt / Geändert
- **EXIF-Lesen ohne exiftool:** Brennweite/Blende/ISO/Belichtung (für DOF-Rechner, KI-Kontext,
  Modul-Erkennung) werden jetzt **eingebaut** via `ExifRead` (pure-Python, JPEG **und** RAW)
  gelesen — exiftool wird dafür **nicht mehr** gebraucht. exiftool bleibt nur noch für das
  **Übertragen** der vollständigen Metadaten auf die Ausgabedateien nötig (klar so dokumentiert).
  exiftool wird weiter bevorzugt, wenn vorhanden; sonst greift automatisch der Fallback.
- `ExifRead` als Abhängigkeit (requirements + CI + Installer-Bundle). +2 Tests (39 gesamt).
### Repo
- GitHub-Themen (Topics) gesetzt: focus-stacking, astrophotography, computational-photography u. a.
  (Repo-Beschreibung steht bereits korrekt auf „ForgePix (Beta) …").

## [1.14.1] – 2026-06-26
### Geändert (Ehrlichkeit/Claim-Check + Beta)
- **Claim-Check der Doku:** Abhängigkeiten klar markiert — **EXIF-Übernahme/„Aus Foto lesen"
  brauchen `exiftool`** (sonst übersprungen), **FITS** braucht `astropy` (optional, im Installer
  enthalten). Photoshop-Ebenen-TIFF und FITS wurden real verifiziert (geschrieben + zurückgelesen).
  GraXpert/StarNet++/Siril bleiben klar als optional + Auto-Erkennung + Datei-Fallback beschrieben.
- **Datenschutz-Hinweis** zur KI jetzt einheitlich: in **Setup** (schon da), **README** und **beiden
  Guides** — es gehen nur Vorschau-Frames, Schärfeprofil, EXIF-Eckdaten, optional Fokus-/Geister-Karte
  und der Wunsch an die KI; **keine** Originaldateien, **keine** Standortdaten. Lokaler Server = nichts
  verlässt den Rechner.
- **Beta-Kennzeichnung:** README-Lead + „Beta" im „Über"-Dialog. Positionierung: „automatisches
  Fokus-Stacking und Computational Photography für Makro, Astro und Langzeitserien — lokal nutzbar,
  KI optional".

## [1.14.0] – 2026-06-26
### Hinzugefügt (KI-Hinweise, optional)
- **Geister-Karte an die KI:** Nach dem Stacken bekommt die Post-Stack-KI (Feinschliff) optional
  die **Geister-Karte** mit und nennt konkrete **Retusche-Stellen** („wo ist Ghosting?"). Die
  Karte wird dafür intern erzeugt, auch ohne `--ghost-map`. Erscheint als „KI-Retusche-Hinweis"
  im Log; ohne KI-Server passiert nichts.
- **Astro-Sub-Auswahl in Klartext:** Bei Astro fasst die KI (falls Server da) in 1–3 Sätzen
  zusammen, **welche Subs warum** rausfliegen (Wolken/Guiding/FWHM/Spuren) — rein textbasiert,
  datensparsam. Neue reine Funktion `astro_quality.subs_summary_text()`.
- +2 Tests (37 gesamt).

## [1.13.0] – 2026-06-26
### Hinzugefügt (KI-Kontext + Transparenz)
- **Reicherer KI-Vorschlag:** Der KI-Settings-Vorschlag bekommt jetzt zusätzlich **EXIF-Eckdaten**
  (Brennweite/Blende/Belichtung/ISO/Objektiv) und – bei Makro – die **Fokus-Herkunfts-Karte als
  Bild** mit. So kann die KI Fokus-Lücken erkennen und „mehr Aufnahmen nötig?" beurteilen.
- **Freitext-Wunsch:** Neues Feld „Wunsch (optional)" im KI-Bereich (z. B. „seidiges Wasser,
  Personen scharf"). Wird beim KI-Vorschlag **wörtlich berücksichtigt** (CLI: `--wish`).
- **Transparenz:** Setup zeigt klar, **was** an die KI geht (einige Vorschau-Frames, Schärfeprofil,
  EXIF-Eckdaten, dein Wunsch) — **keine** Originaldateien, **keine** Standortdaten.
- Erweiterungspunkt `suggest_settings(context=…)` + `build_ai_context()`; +3 Tests (35 gesamt).
### Dokumentation
- **Anfänger- vs. Profi-Vergleichstabelle** (wer kann was, wie, warum, wann sinnvoll) in beiden
  Guides (DE/EN).

## [1.12.0] – 2026-06-26
### Hinzugefügt (einfacher)
- **Null-Klick im Anfänger-Modus:** Ordner aufs Fenster ziehen startet **sofort die Automatik** —
  rein → fertig, ganz ohne Knopf. (Profi-Modus: weiterhin erst Reihen-Analyse.)
- **Modul automatisch erraten:** Beim Ablegen eines Ordners (von der Modul-Auswahl) rät ForgePix
  das passende Modul aus Dateitypen, Dateinamen und einer kurzen EXIF-Stichprobe — FITS/„light/
  dark/flat" → Astro, sehr lange Belichtung bei hoher ISO → Astro, lange Belichtung → Langzeit,
  sonst Makro. Wird vorgewählt + im Log/Status begründet; der Nutzer kann jederzeit umschalten.
  Neue Engine-Funktion `focus_analysis.guess_module()` (+3 Tests, 32 gesamt).

## [1.11.0] – 2026-06-26
### Geändert (Tempo)
- **Mehrkern-Verarbeitung:** RAW-Entwicklung und Schärfe-Analyse laufen jetzt über **alle
  CPU-Kerne** (ThreadPool; rawpy/OpenCV geben den GIL frei). Reihenfolge bleibt exakt erhalten.
  Auf Mehrkern-Maschinen deutlich schneller — bei RAW-Serien am stärksten.
- **Schärfe-Cache:** Analyse-Ergebnisse werden pro Datei (Schlüssel = Pfad + Änderungszeit)
  zwischengespeichert. Erneute Läufe/„Weiter wo du warst" überspringen die Neuberechnung
  (im Test ~19× schneller beim 2. Lauf, identische Ergebnisse).
- **Embedded-JPEG fürs Culling:** Für die reine Schärfe-Analyse wird – wenn groß genug – das
  eingebettete Kamera-JPEG des RAW genutzt statt voll zu entwickeln (sicherer Fallback auf
  volle Entwicklung). Die Stack-Qualität bleibt unberührt (Entwicklung fürs Ergebnis unverändert).
- Neuer geteilter `parallel.py`-Helfer (`pmap`/`cpu_workers`) + 3 Tests (29 gesamt).

## [1.10.1] – 2026-06-26
### Behoben
- **Absturz beim Beenden vermeidbar gemacht:** Der Update-Check lief als `QThread` und konnte beim
  schnellen Beenden kurz nach dem Start einen `qFatal`/Abort auslösen (Thread beim Aufräumen noch
  aktiv). Läuft jetzt als reiner Python-Daemon-Thread → das kann nicht mehr passieren.
### Geändert (interne Modularisierung 2/n — keine Verhaltensänderung)
- **`ui/main_window.py` von ~2340 auf ~1940 Zeilen** verschlankt. Weitere zusammenhängende Teile
  ausgelagert: `ui/settings_io.py` (Einstellungen laden/speichern), `ui/export.py`
  (Schnell-Export + Export-Dialog), `ui/result_view.py` (Ergebnis-/Vorschau-Anzeige, Ansicht-
  Umschalter, Entscheidungs-Panel). Funktion und Oberfläche unverändert (26 Tests grün,
  Rendering offscreen geprüft).

## [1.10.0] – 2026-06-26
### Geändert (interne Modularisierung — keine Verhaltensänderung)
- **`ui/main_window.py` von ~2640 auf ~2340 Zeilen verschlankt.** Zusammenhängende Teile in
  eigene Module ausgelagert: `ui/theme.py` (Qt-Stylesheet), `ui/workers.py`
  (Hintergrund-Threads + Versionsvergleich), `ui/welcome.py` (Startbildschirm & „Über"-Dialog
  als Mixin), `ui/appinfo.py` (geteilte Pfad-/Namens-Konstanten). Erleichtert künftige Arbeit;
  Funktion und Oberfläche unverändert (26 Tests grün, identisches Rendering).

## [1.9.5] – 2026-06-26
### Hinzugefügt
- **Auto-Update-Hinweis:** Beim Start prüft ForgePix einmal leise die GitHub-Releases und zeigt
  auf dem Startbildschirm einen dezenten Hinweis „Neue Version verfügbar → herunterladen", wenn
  eine neuere Version vorliegt. Vollständig **abschaltbar** (Setup → „Beim Start auf Updates
  prüfen"), läuft im Hintergrund-Thread und bleibt bei Offline/Fehler still. Es werden keine
  Daten gesendet (reiner Lese-Aufruf der öffentlichen Releases-API).

## [1.9.4] – 2026-06-25
### Hinzugefügt
- **„Weiter wo du warst"** auf dem Startbildschirm: Ein Chip lädt den zuletzt verwendeten Ordner
  samt Modul mit einem Klick wieder — erscheint nur, wenn der Ordner noch existiert.

## [1.9.3] – 2026-06-25
### Hinzugefügt
- **Klickbare Befunde** im Entscheidungs-Panel: Ein Befund springt per Klick zur passenden
  Ansicht/Werkzeug — „Ghosting" → Geister-Karte, „Halos" → Retusche, „Fokus/Abdeckung" →
  Fokus-Map. Der Link erscheint nur, wenn das Ziel verfügbar ist. Aus Diagnose wird ein Klick
  zur Lösung.

## [1.9.2] – 2026-06-25
### Hinzugefügt
- **Schnell-Export-Chips** im Entscheidungs-Panel: 📷 Instagram · 🌐 Web · 🖨 Druck als
  Ein-Klick direkt neben dem Ergebnis — exportiert das fertige Bild sofort ins gewählte Format
  (ohne Dialog) und öffnet den Ordner. Der ausführliche Export-Dialog (⌘E) bleibt für
  Mehrfach-Ziele/Ebenen/16-bit. Chips sind aktiv, sobald ein Ergebnis vorliegt.

## [1.9.1] – 2026-06-25
### Hinzugefügt
- **„Warum diese Einstellungen?"** im Entscheidungs-Panel: Die Begründung der Automatik/KI
  (Motiv, Vorschlag, Begründung) wird live aus dem Lauf-Log mitgeschnitten und rechts neben dem
  Ergebnis angezeigt — die Software erklärt sichtbar, *warum* sie so entschieden hat.

## [1.9.0] – 2026-06-25
### Hinzugefügt
- **3-Spalten-Layout (Lightroom-Stil):** links Einstellungen · Mitte großes Bild mit
  **Ansicht-Umschalter** (Ergebnis / Fokus-Map / Geister-Karte) + Aktionen + Filmstreifen ·
  rechts **Entscheidungs-Panel** (Stack-Konfidenz-Score, „X von Y verwendet", Befunde,
  nächste Schritte) und Log.
- **Code-Signing-Gerüst:** macOS-Build signiert ad-hoc; echte Developer-ID-Signierung +
  Notarisierung schalten sich automatisch ein, sobald die Apple-Secrets gesetzt sind
  (Anleitung: docs/SIGNING.md).

## [1.8.1] – 2026-06-25
### Behoben (aus Audit)
- **KI-Vorschlag-Knopf** startete im gebündelten Binary eine zweite GUI statt der Pipeline —
  jetzt frozen-sicher (gemeinsamer `_start_pipeline`-Helfer für alle Subprozess-Starts).
- **FITS** war in jedem Installer tot: `astropy` fehlte im Build — jetzt in build.yml + tests.yml.
- **macOS-Dock-Icon** (pyobjc) im Mac-Build ergänzt.
- **Einstellungs-Migration** von „StackForge" → „ForgePix" (alte Nutzer behalten Pfade/Modus/Fenster).
- Tote `SHINESTACKER`-Referenz + verwaiste `StackForge.iconset` entfernt; FITS-Test ergänzt (26 Tests).

## [1.8.0] – 2026-06-25
### Hinzugefügt
- **Fertige Installer für macOS · Windows · Linux** (PyInstaller via GitHub Actions, automatisch ans
  Release gehängt) — kein Python mehr nötig. Download auf der Releases-Seite.
- Gebündeltes Binary dient als GUI **und** (über `--cli`) als Pipeline-Backend.
### Behoben
- cv2-Rekursionsfehler im gebündelten Binary (Pfad-Verschmutzung im frozen-Modus).

## [1.7.0] – 2026-06-25
### Geändert
- **Umbenannt von „StackForge" zu „ForgePix"** — der alte Name war auf GitHub/PyPI mehrfach belegt.
  ForgePix ist auf PyPI und GitHub verifiziert frei. App, Icons, Bundle, Repo, Docs durchgängig umgestellt.
- Ordner aufgeräumt: veraltete Screenshots entfernt, Asset-Dateien umbenannt.

## [1.6.0] – 2026-06-25
### Geändert (foto-zentriertes Layout)
- **Bild groß oben, Log klein unten** — das Ergebnis bekommt die Hauptfläche, der Log ist Nebensache.
- **Echte Statuszeile** statt grünem Strich: Bereit · Ordner geladen · Läuft · Analysiere · Stacke · Fertig
  (farbcodiert, aus dem Live-Log abgeleitet).
- **Größerer Header:** Logo + „ForgePix" + Untertitel „Computational Photography Suite".
- **README:** „Warum ForgePix?"-Bullets geschärft + **Bilderstrecke** (Input → Analyse → Fokus-Map →
  Ergebnis) mit echten Fotos; Screenshots auf das neue Layout aktualisiert.

## [1.5.0] – 2026-06-25
### Geändert (UX-Politur)
- **Startbildschirm:** hochwertigere Karten — große Icons, Titel, Kategorie und Beispiele
  (z. B. „Produkte · Münzen · Insekten · Food“) + Empfehlungs-Pill. **Einstellungen & „Was ist das?“**
  schon am Start (Sprache/Anfänger-Profi/KI).
- **Hauptfenster:** deutlich **größere Bildfläche** (~⅔), leeres Ergebnis als klare Drag-&-Drop-Zone,
  viele Buttons in ein **„🛠 Werkzeuge“-Menü** aufgeräumt (nur Vorher/Nachher · Bearbeiten · Export sichtbar).
- **Editor:** größeres **Histogramm** und größere **Bildfläche**.
- **README** komplett aufpoliert: „Warum ForgePix?“-Sektion + Screenshot-Galerie (6 Ansichten).
- **Schieberegler** gethemt (v1.4.1).

## [1.4.1] – 2026-06-25
### Behoben
- **Schieberegler durchgängig gethemt** (grüner Verlauf + heller Griff statt Qt-Standard-Blau) —
  betraf v. a. den Camera-Raw-Editor („Bearbeiten").
- Letzte lila Canvas-Reste (Vergleichs-/Kurven-Hintergrund) auf Anthrazit umgestellt.

## [1.4.0] – 2026-06-25
### Geändert
- **Startbildschirm neu gestaltet:** Logo + Tagline, aufgeräumte Modul-Karten mit Emoji,
  Kurzbeschreibung und grünem Empfehlungs-Pill (Bildanzahl), zentriert mit fester Maximalbreite.

## [1.3.0] – 2026-06-25
### Hinzugefügt
- **Export-Dialog:** Auswahl der Ziele (Web-JPG/Instagram/WhatsApp/Web/4K/Druck-16-bit-TIFF),
  Ausgabe-Schärfung, JPG-Qualität, **Photoshop-Ebenen-Datei** und 16-bit-TIFF. Sichtbarer
  „📦 Export"-Knopf + ⌘E.
- Erstes öffentliches Release auf GitHub inkl. CI (GitHub Actions) und Tests-Badge.
### Geändert
- Welcome-Screen klarer („Schritt 1: Wähle ein Modul" + 3-Schritt-Ablauf).
- App-Launcher portabel (relatives Projektverzeichnis).

## [1.2.0] – 2026-06-25
### Hinzugefügt
- **Foto-Tastatursteuerung:** Leertaste (Vorher/Nachher), ← → (Bild wechseln), A/S/E/G/F/R,
  ⌘E (Export). **Drag&Drop:** Ordner aufs Fenster → übernehmen + im Profi-Makro Analyse starten.
### Geändert
- **Theme** auf Anthrazit + Chili-Grün (GreenChili-Marke) statt Lila.
- Messwert-Begründungen beim Aussortieren („Schärfewert 41 % vom Serien-Median").

## [1.1.0] – 2026-06-25
### Hinzugefügt
- **Tastenkürzel** (⌘O/⌘↩/⌘1–4/F1 …) + Hilfe-Dialog.
- **Test-Suite** (24 unittest-Tests, `./run_tests.sh`), inkl. i18n-Vollständigkeitstest.
### Behoben
- None-/Leer-Guards (Astro/Langzeit), Timeout-Handling (GraXpert/StarNet/Siril),
  Analyse im Hintergrund-Thread (GUI blockiert nicht mehr).

## [1.0.0] – 2026-06-24
### Hinzugefügt
- Vier Module: **Makro/Fokus-Stacking, Astro, Hybrid, Langzeitbelichtung** mit Start-Auswahl.
- **Fokus-Intelligenz:** Verwackelt-Filter, Reihen-Analyse, Stack-Optimizer, DOF-/Bracketing-
  Assistent mit EXIF-Auslesen, Stack-Konfidenz-Score, Fokus-Map.
- Astro: Kalibrierung, Translation/Feldrotation, Hot-Pixel, Drizzle, Sub-Bewertung, FITS,
  GraXpert/StarNet/Siril per Ein-Klick.
- Camera-Raw-Editor, Retusche, Export-Voreinstellungen, Batch/Watch, DE/EN, optionale KI.
