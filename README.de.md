# Vierfarbige Lithophanie

[English](README.md) · [Nederlands](README.nl.md) · [Deutsch](README.de.md) · [Français](README.fr.md)

Übertrage ein Foto auf eine Kugel und exportiere ausgerichtete 3MF-Teile für den Mehrmaterialdruck.

![Vorschau · Vierfarbige Lithophanie](preview.png)

[Verwende Version 0.1.1 oder neuer mit aktualisierten Abhängigkeiten](https://github.com/omnitechs/colour-lithophane/releases/latest).

## Erster Export

Nutze eine neue virtuelle Umgebung mit Python 3.12. Mit dem eingebauten Farbkreis kannst du ohne Foto testen.

```sh
python -m pip install ".[dev]"
python generate.py --image wheel --diameter 80 --nozzle 0.4 --output wheel.zip
```

Nutze für den Editor die [lokale Einrichtung](docs/OPERATIONS.md) mit Node.js 24. Lies vor dem Slicen die Hinweise zur [Geometrie](docs/GEOMETRY.md) und die [Forschungsnotizen](docs/RESEARCH.md).

## Foto und Beleuchtung

Die lokale Anwendung erzeugt eine beleuchtete Weihnachtskugel für einen Bambu Lab P1S mit AMS. Ein Foto bedeckt beide Hälften. Innenlicht zeigt Cyan, Magenta, Gelb und Weiß. Die Öse gehört zur oberen Hälfte.

Ziehe zum Drehen, mit rechts zum Verschieben und zoome mit dem Mausrad. Die Kamera zeigt Vorderseite, Rückseite, Seite oder Öse. Wähle unter **Size** die Baumbeleuchtung für die passende Öffnung. Das Foto zeigt nur die Platzierung. Prüfe die Schichten im Slicer.

## Kalibrieren

Die Farben sind **simuliert und unkalibriert**, bis du die Kalibrierplatte druckst, mit derselben LED hinterleuchtest, fotografierst und das gemessene JSON-Profil lädst. Die Anwendung erfindet keine Messdaten.

Lade in den erweiterten Einstellungen `calibration-profile.json` und `plate-layout.json` aus demselben Paket und dann das Foto. Erfasse LED und vier Filamente. Wähle die Ecken ab links oben im Uhrzeigersinn oder gib die Pixelkoordinaten des Originals ein. Wähle **Measure and use profile** und lade das gemessene JSON-Profil herunter.

Geänderte Eingaben löschen die aktive Messung. Ein geladenes Profil setzt Düse und Schichthöhe für Vorschau und Export. Ein Düsenwechsel aktiviert die Simulation. Das Foto belegt keine Farbtreue der gedruckten Kugel.

## Inhalt des Archivs

Die 3MF enthält zwei mehrteilige Halbkugeln und einen Verschlussring. Bei mehreren Platten liegt jede 3MF in `plates/`. Trenne die Objekte beim Import nicht. Ordne in Bambu Studio Cyan, Magenta, Gelb und Weiß den Filamenten zu, auch den weißen Ring. Starte pro Platte einen Druckauftrag.

`assembly/*.stl` nutzt einen gemeinsamen Ursprung. `print/*.stl` enthält die Drucklagen der Bauteile. `manifest.json` nennt Wechselzahl, Materialschätzung, Farbstatus und Plattenzuordnung für den STL-Import.

Standard sind P1S mit AMS, 0,2-mm-Düse, 0,10 mm Schichthöhe, 90 mm Kugeldurchmesser, zwei Hälften, 0,25 mm Spiel und eine weiße LED nahe der Mitte. Wählbar sind auch 0,4-mm-Düse, 60–120 mm oder eigener Durchmesser und 0,15–0,50 mm Spiel.

```text
python generate.py --image family.jpg --diameter 90 --mode hemisphere --nozzle 0.2 --output family-ornament.zip
```

## Module und Grenzen

`color_bauble.color_math`, `mapping`, `meshes`, `ornament` und `calibration` importieren weder FastAPI noch den Editor. `api` und `cli` sind Adapter. `frontend/` nutzt nur die HTTP-API.

Diese Version wurde nicht mit Bambu Studio und LED praktisch geprüft. Pigmentwerte dienen nur zum Testen. Zeit und Wechselzahl sind Schätzungen mit angenommenen 120 mm³ Spülvolumen pro Wechsel. Mehrere Fotos, Gesichtserkennung, Hintergrundentfernung, Schneeflockenkappen, NFC und Bestellexport fehlen.

## Lokal testen

Führe die Tests nach der Installation im Projektverzeichnis aus.

```sh
python -m pytest
npm ci --prefix frontend
npm run build --prefix frontend
```

## Herkunft und Dokumentation

Entwickelt von [OmniTechs](https://omnitechs.nl/de) in den Niederlanden. [Zum Leitfaden](https://omnitechs.nl/de/foto-3d-drucken-relief-lithophanie-oder-vollstaendiges-modell)

[Versionen](https://github.com/omnitechs/colour-lithophane/releases) · [Mitmachen](CONTRIBUTING.md) · [Zitieren](CITATION.cff) · [MIT-Lizenz](LICENSE)
