# Gerätesteuerung gegen die offiziellen ASCOM-Alpaca-Simulatoren

Stand 29.11.2026. Wiederholbar mit
`python docs/vergleich/omnisim_pruefung.py [host] [port] [arbeitsordner]`.

## Aufbau

* **Simulatoren:** ASCOM Alpaca Simulators v0.4.0 (frei, ASCOM-Initiative). Das ist echte
  Alpaca-Treiber-Software mit zehn Geräten:
  * Kamera, Filterrad, Fokussierer, Montierung, Rotator
  * Sicherheitsmonitor, Abdeckung/Flat-Leuchtfeld, Kuppel
  * Wetter, Schalter
* **Laufzeit:** Die Windows-Fassung braucht .NET 8. Die ASP.NET-Core-Laufzeit 8.0.34 wurde nur in
  den Temp-Ordner entpackt, nicht installiert. Start: `dotnet ascom.alpaca.simulators.dll --urls
  http://127.0.0.1:32323`.
* **Netzsuche:** ForgePix findet die Simulatoren über den UDP-Rundruf (Port 32227).

## Ergebnis: 42 von 42 Prüfungen

| Bereich | geprüft |
|---|---|
| Kamera | Verbinden, Kennwerte, Binning 2 und 1 (Bildausschnitt 400 bzw. 800), Belichtung 0,1 s (800×600). Der Simulator hat ab Werk weder Gain noch Kühlung, und ForgePix sagt das klar. |
| Filterrad | Namen (Red, Green, Blue, Clear, Ha, OIII), Wechsel auf Fach 2 |
| Fokussierer | Fahren, Temperatur |
| Montierung | Entparken, Nachführen, Schwenken (10 s), Stundenwinkel, Pfeilerseite, Sync, Nachführrate, Parken |
| Rotator, Abdeckung, Leuchtfeld, Kuppel | Drehen 30°, Kappe auf/zu, Licht an/aus, Spalt auf/zu, Azimut 90° |
| Ablaufplan | 2 × 2 Lights mit 2 Filtern und Montierung: 4 Aufnahmen |
| Sicherheitsmonitor | Er steht ab Werk auf „unsicher“. ForgePix parkt, wartet und belichtet nichts. |
| Flat-Assistent | Das Simulatorbild hängt nicht an der Leuchtfeld-Helligkeit. ForgePix gibt deshalb mit klarer Meldung auf und schaltet das Licht wieder aus. |
| ForgePix ↔ ForgePix | Der Server verbindet die Simulator-Geräte, der Client startet den Plan. Danach liegen 2 Aufnahmen am Server und 2 beim Client. |

## Was die Simulatoren gefunden haben (die eigenen Nachbauten nicht)

* **Gain:**
  * ASCOM kennt zwei Arten: eine Zahl zwischen Min und Max, oder eine Liste, in der der Gain der
    Index ist.
  * Ein Treiber ohne Gain meldet schon beim Lesen den Fehler 1024. ForgePix reichte diesen rohen
    Code durch.
  * Jetzt: Beide Arten gehen (auch per Name), und ohne Gain kommt „Diese Kamera hat keinen
    einstellbaren Gain“.
* **Parken:** ForgePix wartet jetzt auf „geparkt“. Treiber ohne diese Meldung bekommen
  „unbekannt“, statt endlos zu warten.
* **Prüfung zu nachsichtig:** Die erste Fassung meldete die Server-Kette mit 0 Aufnahmen als
  „ok“. Der mitverbundene Sicherheitsmonitor stand auf „unsicher“, und der Server wartete — das
  war richtig. Die Prüfung verlangt jetzt genau 2 Aufnahmen.

## PHD2: gegen das echte PHD2 2.6.14

PHD2 2.6.14 mit seinem Simulator-Profil („sim“), dazu die Kamera aus den Alpaca-Simulatoren.
ForgePix startet PHD2, verbindet das Profil, kalibriert, führt, pausiert, setzt fort und dithert.

| Prüfung | Ergebnis |
|---|---|
| Starten, Profil wählen, Geräte verbinden | ok |
| Kalibrieren und Führen | ok, RMS 0,72 px |
| Pause und Fortsetzen | ok |
| 2 × Dithern | ok |
| Ablaufplan 3 Lights, Dithern nach jedem Bild, PHD2 anfangs in „LostLock“ | 3 von 3 Aufnahmen, GUIDRMS 0,151 / 0,109 / 0,325 px |

Was das echte PHD2 gefunden hat (der eigene Nachbau nicht):

* **Kalibrieren dauert:** Nach 270 s stand PHD2 noch auf „Calibrating“. Diese Zeit zählte in
  die Einschwing-Frist. Jetzt gibt es zwei Fristen: erst bis zum Führen, dann fürs Einschwingen.
* **Dithern beim Einschwingen:** PHD2 lehnt ab („Cannot initiate dither while guide is in
  progress“). ForgePix wartet jetzt, bis das vorige Einschwingen fertig ist.
* **Zustand:** PHD2 meldet „AppState“ nur beim Verbinden. ForgePix folgt jetzt den Ereignissen
  (StartGuiding, StarLost, Paused …).
* **Unruhe und verlorener Leitstern beenden nicht die Nacht:**
  * Ein Einschwing-Timeout wird gemeldet und gezählt.
  * Steht PHD2 beim Dithern auf „LostLock“, wartet ForgePix auf die Führung und startet sie
    sonst neu. Klappt beides nicht, lässt es das Dithern aus. Die Aufnahmen laufen weiter.
  * Im Simulator gingen 4 Aufnahmen durch Sternverlust verloren und wurden wiederholt.

## Offen

* **INDI:** Ein echter `indiserver` mit Simulator-Treibern braucht Linux, etwa einen Raspberry Pi
  oder den Spark. Bisher ist INDI nur gegen den eigenen Nachbau geprüft.
* **Echte Geräte:** Kamera, Montierung, EAF und EFW sind noch nicht geprüft.
