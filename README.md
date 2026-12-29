# DX Expedition

FT8-Programm für Windows mit Weltkarte, Alarm und Logbuch – basiert auf WSJT-X (gebaut auf dessen Quelltext).
Entwickelt von Dietmar, DN9REH. Bis Version 1.3.165 hieß das Programm „WSJT-X DX Expedition“.

> **Beta:** Das Programm ist noch jung und bisher nur an einer Station (ICOM IC-7300) im Einsatz.
> Bitte mit Fehlern rechnen und beim Senden die Station im Blick behalten.

## Was drin ist

**Empfang und Senden**
- Alle Betriebsarten von WSJT-X: FT8, FT4, MSK144, Q65, JT65, JT9, JT4, FST4, FST4W, WSPR
- FT8 mit eigenem Decoder aus dem WSJT-X-Quelltext, die übrigen mit dem Original-Decoder jt9/wsprd
  der installierten WS- bzw. WSJT-X-Version; Sendesignale aller Betriebsarten wie WSJT-X
- LQ8 ([lq8.org](https://lq8.org)) mit QSO-Ablauf in vier Schritten und JS8 (wie JS8Call) mit freiem Text –
  Empfang und Senden, Decoder und Sender aus den offenen Quelltexten (lq_lib, JS8Call)
- JTTY, PSK31 und RTTY (schreiben von Hand) und SSTV (Bilder, 13 Bildarten) – Empfang und Senden ohne Zeittakt
- Mitlesen: FT8, LQ8 und JS8 gleichzeitig aus derselben Aufnahme, Spalte „Mode“ in der Bandaktivität
- Funkgerät-Steuerung über CAT (Hamlib), Test CAT / Test PTT, Hamlib aktualisieren
- Funkgerät auch über Ham Radio Deluxe: Rig „Ham Radio Deluxe“, Netzwerkserver 127.0.0.1:7809 (HRD Rig Control behält den COM-Port)
- Funkgerät auch über FLRig: Rig „FLRig FLRig“, Netzwerkserver localhost:12345 (FLRig behält den COM-Port, fldigi & Co. laufen weiter)
- Auto-Seq, CQ-Antwort, Watchdog, Empfangsmeldungen an PSK Reporter
- A-priori-Dekodierung wie WSJT-X mit DX-Rufzeichen und QSO-Stand, dazu a7 und a8
- FT8-Mehrkern-Decoder wie WS (schaltbar, nutzt jt9 aus WS/WSJT-X ab 3.0)
- Warteliste mit Doppel-Nachricht wie DXpeditionen, Wait & Pounce für gesuchte Stationen
- Sperre für CQ DX: Stationen aus dem eigenen Kontinent, die CQ DX rufen, werden nicht angerufen (abschaltbar)
- Contest-Betrieb wie WSJT-X: WW Digi, ARRL Digi und NA VHF (Locator-Austausch), FT Roundup (RST + laufende Nummer)
- Reiter „Contests“: Contest-Kalender aus ICS-Dateien und ICS-Adressen, laufende und FT8/FT4-Conteste hervorgehoben
- Reiter „QRZ“: das öffentliche QRZ.com-Logbuch eines Rufzeichens (letzte QSOs, bestätigte, Gesamtzahl)
- UDP-Schnittstelle wie WSJT-X (Port 2237) für GridTracker, JTAlert, Log4OM, N1MM
- Sekundärer UDP-Server wie WSJT-X: jedes geloggte QSO als ADIF, z. B. ins HRD-Logbuch (QSO Forwarding → UDP Receive, Port 2333)
- Arbeitsfrequenzen wie WSJT-X (Einstellungen → Frequenzen): einfügen, bearbeiten, bevorzugt, laden und speichern (.qrg / .qrg.json)
- Band-Hopping über gewählte Bänder, Senden stoppen bei zu hohem SWR
- Rufzeichen im Wasserfall mit Fahne und Land: Doppelklick beginnt das QSO
- Wasserfall im neuen Look (umschaltbar zum Original aus WSJT-X): NORMAL/3D, REF, FARBE, TEMPO, GROSS
- Band-Spektrum vom Funkgerät (IC-7300, IC-705, IC-9700, IC-7610): SPAN, REF, Klick stimmt ab
- Fahne und Land neben jedem Rufzeichen, Info-Fenster zu jeder Zeile mit „Übernehmen“

**JTTY, PSK31, RTTY und SSTV** (neu ab 1.3.179, bisher mit Testsignalen geprüft, noch nicht im Funkbetrieb)
- Knöpfe in der zweiten Spalte neben FT8 bis JT65 (alle Betriebsarten haben dort einen Knopf) oder Menü Modus. Anstelle der Bandaktivität erscheint ein Schreib- bzw. Bildfenster.
- **Schreiben:** Text eingeben, Enter sendet sofort auf der Rx-Frequenz. Rechte Maustaste auf die Textknöpfe ändert sie.
  Doppelklick auf ein Rufzeichen im Text übernimmt es als DX Call. JTTY zeigt alle Stationen zwischen 200 und 2900 Hz.
- **SSTV:** Die Bildart wird an der Kennung erkannt, ohne Kennung am Zeilentakt. Bilder werden im Datenordner unter
  „SSTV“ gespeichert. Zum Senden ein Bild wählen; Text oben und Rufzeichen unten kommen hinein.
- **Logbuch:** JTTY als MODE MFSK mit SUBMODE JTTY (wie WSJT-X), PSK31 als PSK/PSK31, RTTY und SSTV unter ihrem Namen.

**FT8, LQ8 und JS8 gleichzeitig** (neu ab 1.3.167, bisher mit Testsignalen geprüft, noch nicht im Funkbetrieb)
- **Mitlesen:** Menü Modus → „FT8 mitlesen“, „LQ8 mitlesen“, „JS8 mitlesen“. Die gewählte Betriebsart wird immer
  dekodiert, die anderen nach den Haken. Jede Zeile trägt in der Spalte „Mode“ ihre Betriebsart in eigener Farbe;
  die Statuszeile zählt die Stationen je Betriebsart („FT8 24 · LQ8 3 · JS8 5“).
- **Doppelklick wechselt die Betriebsart:** auf eine FT8- oder LQ8-Zeile beginnt der QSO-Ablauf in dieser Betriebsart,
  auf eine JS8-Zeile öffnet sich die Chat-Seite mit der Station als Empfänger. Frequenz und Fenster bleiben stehen.
- **Wechsel setzt zurück:** Bei jedem Wechsel der Betriebsart endet eine laufende Aussendung, Tx geht aus,
  QSO-Ablauf und Hound werden zurückgesetzt.
- **Hound** (Fox/Hound) gibt es nur in FT8.
- **LQ8:** vier Schritte – CQ · Anruf mit Locator und Rapport (Tx1) · „R + Rapport“ (Tx3) · 73 (Tx4). Rapporte von
  -26 bis +05 dB. Die Sammelantwort einer DX-Station an zwei Anrufer wird verstanden, aber nicht selbst gesendet.
- **JS8:** Seite „JS8“ mit Verlauf, Eingabefeld und „Senden“; Geschwindigkeiten Normal, Schnell, Turbo, Langsam.
  Eine Nachricht geht in Rahmen hinaus, ein Rahmen je Periode, mit Vorschau („4 Rahmen · 60 s“) und Fortschritt.
  Knöpfe CQ, HB, SNR?, GRID?, Rapport, 73. „Tx anhalten“ verwirft den Rest der Nachricht.
- **Nichts von selbst:** In JS8 geht nur hinaus, was abgeschickt wurde – ein Heartbeat nur auf Knopfdruck, keine
  Heartbeat-Schleife, keine selbsttätigen Antworten.
- **Hinweis auf die Frequenz:** Wer in einer Betriebsart auf der Frequenz einer anderen arbeitet (etwa JS8 auf der
  FT8-Frequenz nach einem Doppelklick), sieht das gelb in der Statuszeile. Gesperrt wird nichts.
- **Logbuch:** LQ8 und JS8 stehen als MODE MFSK mit SUBMODE LQ8 bzw. JS8 im Log. Weil LQ8 noch nicht in der
  ADIF-Liste steht, geht es an LoTW und QRZ.com als MODE DATA mit SUBMODE LQ8 und an eQSL als MFSK ohne Submode
  (Vorgabe von lq8.org). „Gearbeitet“ wird je Betriebsart geführt.

**Karte und Beam**
- Tag & Nacht (NASA, mit Stadtlichtern), Satellit, OpenStreetMap, eingebaute Karte ohne Internet
- Karten herunterladen für die Nutzung ohne Internet
- Gehörte Stationen mit Rufzeichen, Info-Fenster (Entfernung, langer Weg, Antennenrichtung, Sonne)
- Großkreis-Linie, Graulinie, animierte Funkwellen
- Funkwetter von N0NBH (hamqsl.com) unten links auf der Karte, ein- und ausschaltbar
- PSK Reporter: wo das eigene Signal gehört wurde
- „Gearbeitet“: alle Länder aus dem Logbuch umrandet – gelb gearbeitet, grün bestätigt, auch je Band
- Reiter „Beam“ (auch als Kartenart): Azimutalkarte um den eigenen Standort mit Beam-Richtung und Keule,
  Grad rundherum am Rand, kurzer und langer Weg zur DX-Station, Stationen im Beam hervorgehoben
- Rotor über PstRotator (UDP-Steuerung): Klick auf die Karte, „Auf DX richten“ oder „Langer Weg“ dreht den Rotor,
  die Keule zeigt jede Sekunde die gemeldete Richtung, Stopp und Parken
- Reiter „Spots“: DX-Cluster (DX Summit und IZ3MEZ-8), POTA und SOTA, Filter nach Band, Mode und Alter, gesuchte Stationen
  und neue Länder farbig, Alarm; Doppelklick stellt bei FT8/FT4 das Funkgerät ein
- Sonnendaten und Bandbedingungen (N0NBH) im Reiter „Spots“ und kurz in der Statusleiste

**Alarm**
- Gesuchte Rufzeichen (mit * und ?) und Länder, DX-Expeditionen-Liste mit eigenem Ton
- Sprachausgabe von Rufzeichen und Ländern (Windows-Stimme)

**Logbuch**
- Automatischer Eintrag bei 73 / RR73, keine doppelten Einträge am selben Tag
- Suche, Filter, Statistik, QSOs nachtragen und löschen (mit Sicherung)
- Reiter „Statistik“: gehört und gearbeitet nach Betriebsart, Band oder Land, mit Zeitraum
- Drucken oder als PDF speichern
- Export (ADI, ADX, Cabrillo, CSV), Upload zu LoTW, QRZ.com, DCL, eQSL, Club Log, Cloudlog/Wavelog

**Außerdem**
- Uhr mit MEZ/MESZ und UTC, Uhrzeit-Abgleich (Zeitserver oder über die DT-Werte der Signale)
- Wasserfall frei oder angedockt, Hell/Dunkel
- Empfangenes bleibt über einen Neustart erhalten (24 Stunden)
- Fehlerbericht (Hilfe → Fehlerbericht erstellen): Beschreibung, Einstellungen, Protokoll und Bilder der Fenster in einer
  ZIP-Datei auf dem Desktop – ohne Kennwörter und Schlüssel. Verschickt wird nichts.

Alle Änderungen je Version: [Versionen.txt](Versionen.txt)

## Voraussetzungen

- Windows 10 oder 11
- [Python 3](https://www.python.org/downloads/) (bei der Installation „Add Python to PATH“ anhaken)
- WSJT-X oder WS installiert für den Decoder jt9 aller Betriebsarten außer FT8, LQ8, JS8, JTTY, PSK31, RTTY und SSTV (beim ersten Start werden Rufzeichen,
  Locator und Funkgerät aus deren Einstellungen übernommen – dort wird nichts verändert). Hamlib für CAT ist dabei
  (Ordner `hamlib-win64`), CAT geht also auch ohne WS oder WSJT-X.
- Funkgerät mit CAT und Soundkarte bzw. USB-Audio, wie bei WSJT-X

## Installation

1. Rechts oben auf **Code → Download ZIP** klicken und die ZIP-Datei in einen eigenen Ordner entpacken
2. Einmalig **Installieren.bat** doppelklicken (installiert PyQt5 und numpy)
3. **DX Expedition starten.bat** doppelklicken

Startet das Programm nicht: **Start pruefen.bat** doppelklicken. Die Prüfung nennt die Ursache,
repariert auf Knopfdruck Bibliotheken und Programmdateien und speichert einen Bericht (ohne Kennwörter, verschickt
wird nichts).

Wer das Programm schon unter dem früheren Namen benutzt hat: Einstellungen, Logbuch-Daten und Karten bleiben,
wo sie sind. Für die Verknüpfung auf dem Desktop einmal **Desktop-Verknuepfung.bat** doppelklicken; die alte
Verknüpfung und die beiden Startdateien mit dem früheren Namen können dann gelöscht werden.

Die eigenen Einstellungen liegen in `%APPDATA%`, nicht im Programmordner.
Ein Update ist also einfach: neue Dateien über die alten kopieren.

## Fertige Apps (Windows und macOS)

Unter **Releases** gibt es das Programm auch fertig eingepackt – Python muss dafür nicht installiert sein:

- **Windows:** `DX-Expedition-<Version>-Windows-x64.zip` entpacken und
  `DX Expedition.exe` starten. Hamlib und Decoder sind dabei.
- **macOS** (Apple Silicon, ab macOS 15): `DX-Expedition-<Version>-macOS-arm64.dmg` öffnen und
  die App nach „Programme“ ziehen. Die App ist nicht von Apple beglaubigt: beim ersten Start mit
  **Rechtsklick → Öffnen** starten (oder Systemeinstellungen → Datenschutz & Sicherheit → „Trotzdem öffnen“).
  Beim ersten Empfang fragt macOS nach dem Mikrofon – das ist die Soundkarte des Funkgeräts, bitte erlauben.

Für alle Betriebsarten außer FT8 braucht es weiterhin ein installiertes WSJT-X (unter macOS `wsjtx.app`
im Ordner „Programme“). Die fertigen Apps aktualisieren sich nicht selbst; sie melden nur, dass es eine
neue Version gibt.

**macOS im Überblick:** Soundkarte über CoreAudio, CAT über Hamlib (z. B. IC-705 an `/dev/cu.usbmodem…`),
Sprachausgabe mit den Mac-Stimmen (`say`), Kennwörter und API-Schlüssel (QRZ.com, LoTW, Cloudlog) im
Schlüsselbund, Uhr stellen mit `sntp`. Die Einstellungen liegen in `~/.local/share/DX Expedition`.

**Selbst bauen:** `packaging/build_mac.sh` (braucht `brew install gcc fftw hamlib python@3.12`) bzw.
`packaging\build_windows.ps1` (braucht Python 3). Aus dem Quelltext starten geht auf dem Mac mit
`pip install PyQt5 numpy sounddevice` und `python3 dxmonitor.py`.

**Automatisch bei GitHub:** `.github/workflows/apps.yml` baut beide Apps bei jedem Push (zum Herunterladen
unter *Actions* → Lauf → *Artifacts*). Ein Tag `v<Version>` (z. B. `v1.3.181`) legt zusätzlich ein Release mit
.dmg und .zip an; ein Tag mit Zusatz (z. B. `v1.3.181-test1`) wird ein Pre-Release. Der Tag muss zu `version.py`
passen.

## Wichtige Hinweise

- **Funkbetrieb:** Verantwortlich für jede Aussendung ist der Inhaber des Rufzeichens.
  Das Programm sperrt keine Bänder – Frequenzen, Leistung und Betriebsarten der eigenen
  Zulassungsklasse sind selbst einzuhalten (AFuG, AFuV).
- **Kein offizielles WSJT-X-Produkt:** Fragen und Fehler bitte hier unter *Issues* melden,
  nicht beim WSJT-X-Team. Am besten mit der Datei aus **Hilfe → Fehlerbericht erstellen**.
- **PSK Reporter:** Beim Spotting werden Rufzeichen, Locator, Frequenz und Zeit öffentlich übertragen.

## Lizenz und Danksagung

Freie Software unter der **GNU General Public License v3** – siehe [LICENSE](LICENSE). Ohne jede Gewährleistung.

- WSJT-X: Joe Taylor K1JT, Steve Franke K9AN, Bill Somerville G4WJS und weitere Autoren (GPL v3)
- LQ8: Bibliothek lq_lib von Luis Quesada HB9IPH (MIT-Lizenz, Text in [decoder/Lizenz-lq_lib.txt](decoder/Lizenz-lq_lib.txt)),
  https://github.com/lquesada/lq_lib
- JS8: Decoder und Nachrichtenformat aus JS8Call, Jordan Sherer KN4CRD und weitere Autoren (GPL v3),
  https://github.com/js8call/js8call
- FFTW (GPL), Hamlib (LGPL/GPL; Hamlib 4.7.2 für Windows liegt unverändert im Ordner `hamlib-win64` bei,
  Quelltext: https://github.com/Hamlib/Hamlib), Qt / PyQt5
- Länderdaten: cty.dat von Jim Reisert AD1C (country-files.com)
- Ländergrenzen: Natural Earth (gemeinfrei)
- Karten: NASA GIBS / Worldview, OpenStreetMap-Mitwirkende (ODbL)
- PSK Reporter: Philip Gladstone N1DQ

Die Quelltexte der Decoder und Sender liegen in [decoder/Quelltext](decoder/Quelltext), siehe [decoder/LIESMICH.txt](decoder/LIESMICH.txt).

73 de DN9REH
