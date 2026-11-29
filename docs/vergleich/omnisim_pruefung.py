#!/usr/bin/env python3
"""Gerätesteuerung gegen die offiziellen ASCOM-Alpaca-Simulatoren („OmniSim“) prüfen.

    python docs/vergleich/omnisim_pruefung.py [host] [port] [arbeitsordner]

Die Simulatoren (https://github.com/ASCOMInitiative/ASCOM.Alpaca.Simulators, frei) sind echte
Alpaca-Treiber-Software — dieselben Wege wie ein echtes Gerät, nur ohne Teleskop. Jede Prüfung
meldet „ok“ mit Messwert oder „FEHLER“ mit Grund; nichts wird verschluckt.
"""
import os
import sys
import tempfile
import time
import traceback

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HIER, "..", "..", "core")]


def main():
    import alpaca
    import aufnahme
    import aufnahmeserver
    import flatassistent
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 32323
    ordner = sys.argv[3] if len(sys.argv) > 3 else tempfile.mkdtemp(prefix="omnisim_")
    s = alpaca.Server(host, port, timeout=30)
    ergebnisse = []

    def pruefen(name, fn):
        t = time.monotonic()
        try:
            wert = fn()
            ergebnisse.append((name, "ok", wert, time.monotonic() - t))
            print("ok     %-42s %s  (%.1f s)" % (name, wert, time.monotonic() - t), flush=True)
        except Exception as e:
            ergebnisse.append((name, "FEHLER", "%s: %s" % (type(e).__name__, e), time.monotonic() - t))
            print("FEHLER %-42s %s: %s" % (name, type(e).__name__, str(e)[:200]), flush=True)
            traceback.print_exc(limit=1, file=sys.stdout)

    k = alpaca.Kamera(s, 0); fr = alpaca.Filterrad(s, 0); fo = alpaca.Fokussierer(s, 0)
    m = alpaca.Montierung(s, 0); ro = alpaca.Rotator(s, 0); si = alpaca.Sicherheit(s, 0)
    ab = alpaca.Abdeckung(s, 0); ku = alpaca.Kuppel(s, 0)

    pruefen("Geräte auflisten", lambda: len(s.geraete()))
    for name, g in (("Kamera", k), ("Filterrad", fr), ("Fokussierer", fo), ("Montierung", m),
                    ("Rotator", ro), ("Sicherheitsmonitor", si), ("Abdeckung", ab), ("Kuppel", ku)):
        pruefen("%s verbinden" % name, g.verbinden)
    pruefen("Kamera info", lambda: {x: k.info()[x] for x in ("name", "breite", "hoehe", "pixel_um", "bayer", "gain")})
    if k.lesen_oder_none("gain") is None:
        pruefen("Kamera ohne Gain: klare Meldung", lambda: _erwartet_fehler(lambda: k.gain_setzen(1)))
    else:
        pruefen("Kamera Gain setzen", lambda: k.gain_setzen(1))
        pruefen("Kamera Gain außerhalb abgelehnt", lambda: _erwartet_fehler(lambda: k.gain_setzen(10 ** 6)))
    pruefen("Kamera Binning 2", lambda: (k.binning_setzen(2), k.lesen("numx")))
    pruefen("Kamera Binning 1", lambda: (k.binning_setzen(1), k.lesen("numx")))
    if k.lesen_oder_none("cansetccdtemperature"):
        pruefen("Kamera kühlen auf Umgebung-2", lambda: k.kuehlen(float(k.temperatur()) - 2, toleranz=1.0, max_warten=300))
    else:
        pruefen("Kamera ohne Kühlung: klare Meldung", lambda: _erwartet_fehler(lambda: k.kuehlen(-10)))
    pruefen("Kamera belichten 0,1 s", lambda: k.belichten(0.1).shape)
    pruefen("Filterrad Namen", fr.namen)
    pruefen("Filterrad auf Fach 2", lambda: fr.wechseln(2))
    pruefen("Fokussierer fahren", lambda: fo.fahren(int(fo.position()) + 100))
    pruefen("Fokussierer Temperatur", fo.temperatur)
    pruefen("Montierung entparken", m.entparken)
    pruefen("Montierung nachführen an", lambda: m.nachfuehren(True))
    pruefen("Montierung schwenken", lambda: m.schwenken((float(m.lesen("siderealtime")) + 1.0) % 24, 40.0))
    pruefen("Montierung Stundenwinkel", m.stundenwinkel)
    pruefen("Montierung Pfeilerseite", m.seite)
    pruefen("Montierung synchronisieren", lambda: m.synchronisieren(*m.position()))
    pruefen("Montierung Nachführrate", lambda: m.nachfuehrrate("siderisch"))
    pruefen("Rotator drehen 30°", lambda: ro.drehen(30))
    pruefen("Sicherheitsmonitor", si.sicher)
    pruefen("Abdeckung zu", ab.schliessen)
    pruefen("Leuchtfeld an", lambda: ab.licht_an(int((ab.lesen("maxbrightness") or 2) // 2)))
    pruefen("Leuchtfeld aus", ab.licht_aus)
    pruefen("Abdeckung auf", ab.oeffnen)
    pruefen("Kuppel öffnen", ku.oeffnen)
    pruefen("Kuppel auf Azimut 90°", lambda: ku.azimut(90))
    pruefen("Kuppel schließen", ku.schliessen)
    pruefen("Ablaufplan 2×2 Lights, 2 Filter, mit Montierung", lambda: len(aufnahme.Lauf(
        k, [aufnahme.Schritt(2, 0.1, filter=fr.namen()[0]), aufnahme.Schritt(2, 0.1, filter=fr.namen()[1])],
        os.path.join(ordner, "plan"), filterrad=fr, montierung=m, log=lambda *a: None).ausfuehren()))

    def unsicher():
        """Der Simulator-Sicherheitsmonitor meldet ab Werk „unsicher“: der Plan muss parken
        und warten, statt zu belichten."""
        import threading
        if si.sicher():
            return "Monitor meldet sicher — Fall nicht prüfbar"
        m.entparken()
        lauf = aufnahme.Lauf(k, [aufnahme.Schritt(2, 0.1)], os.path.join(ordner, "unsicher"),
                             montierung=m, sicherheit=si.sicher, takt=0.5, log=lambda *a: None)
        t = threading.Thread(target=lauf.ausfuehren, daemon=True)
        t.start()
        ende = time.monotonic() + 30
        while not m.lesen_oder_none("atpark") and time.monotonic() < ende:
            time.sleep(0.5)
        geparkt = bool(m.lesen_oder_none("atpark"))
        lauf.abbrechen(); t.join(15)
        if lauf.dateien or not geparkt:
            raise AssertionError("bei „unsicher“ %d Aufnahmen, geparkt=%s" % (len(lauf.dateien), geparkt))
        return "geparkt und gewartet, 0 Aufnahmen"
    pruefen("Sicherheitsmonitor „unsicher“: parken und warten", unsicher)
    pruefen("Montierung entparken nach Unsicher-Probe", m.entparken)
    def flats():
        """Der Simulator macht das Bild mit dem Leuchtfeld nicht heller (sein Bild hängt nicht
        an der Helligkeit) — dann muss der Assistent mit klarer Meldung aufgeben, nicht hängen."""
        try:
            t, d = flatassistent.flats(k, 2, os.path.join(ordner, "flats"), leuchtfeld=ab,
                                       helligkeit=int((ab.lesen("maxbrightness") or 2) // 2),
                                       max_s=2.0, log=lambda *a: None)
            return "%.4g s, %d Flats" % (t, len(d))
        except ValueError as e:
            if ab.lesen_oder_none("brightness") not in (0, None):
                raise AssertionError("Leuchtfeld nach Fehler noch an")
            return "klare Meldung, Licht wieder aus: %s" % str(e)[:70]
    pruefen("Flat-Assistent mit Leuchtfeld", flats)

    def server_kette():
        http, _ = aufnahmeserver.starten(os.path.join(ordner, "server"), port=0, token="omnisim-probe-123",
                                         log=lambda *a: None)
        try:
            c = aufnahmeserver.Fernsteuerung("127.0.0.1", http.server_address[1], token="omnisim-probe-123")
            c.geraete_verbinden(protokoll="alpaca", host=host, port=port,
                                geraete={"camera": 0, "filterwheel": 0, "telescope": 0})
            c.plan_starten(schritte=[{"anzahl": 2, "belichtung": 0.1}], unterordner="probe")
            ende = time.monotonic() + 120
            while c.status()["laeuft"] and time.monotonic() < ende:
                time.sleep(0.2)
            st = c.status()
            if st["fehler"]:
                raise RuntimeError(st["fehler"])
            pfade, _ = c.neue_bilder_holen(os.path.join(ordner, "client"))
            if st["fertig"] != 2 or len(pfade) != 2:      # streng: „ok“ mit 0 Bildern war zu nachsichtig
                raise AssertionError("%d Aufnahmen am Server, %d beim Client (erwartet 2/2)" % (st["fertig"], len(pfade)))
            return "%d Aufnahmen am Server, %d beim Client" % (st["fertig"], len(pfade))
        finally:
            http.shutdown()
    pruefen("Montierung entparken für Server-Kette", m.entparken)
    pruefen("Server und Client (ForgePix ↔ ForgePix)", server_kette)
    pruefen("Montierung parken", m.parken)

    ok = sum(1 for e in ergebnisse if e[1] == "ok")
    print("\n%d von %d Prüfungen ok; Ordner %s" % (ok, len(ergebnisse), ordner))
    return 0 if ok == len(ergebnisse) else 1


def _erwartet_fehler(fn):
    try:
        fn()
    except Exception as e:
        return "abgelehnt: %s" % str(e)[:80]
    raise AssertionError("wurde nicht abgelehnt")


if __name__ == "__main__":
    sys.exit(main())
