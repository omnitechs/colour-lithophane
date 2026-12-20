# Lithofaan in vier kleuren

[English](README.md) · [Nederlands](README.nl.md) · [Deutsch](README.de.md) · [Français](README.fr.md)

Zet een foto om in een bolvormige lithofaan en exporteer uitgelijnde 3MF-delen voor meerdere materialen.

![Voorbeeld · Lithofaan in vier kleuren](preview.png)

[Gebruik versie 0.1.1 of hoger voor bijgewerkte afhankelijkheden](https://github.com/omnitechs/colour-lithophane/releases/latest).

## Eerste export

Gebruik een nieuwe virtuele omgeving met Python 3.12. Met het ingebouwde kleurenwiel test je zonder foto.

```sh
python -m pip install ".[dev]"
python generate.py --image wheel --diameter 80 --nozzle 0.4 --output wheel.zip
```

Volg de [lokale installatie](docs/OPERATIONS.md) met Node.js 24 voor de editor. Lees vóór het slicen hoe de [geometrie](docs/GEOMETRY.md) werkt. Zie ook de [onderzoeksnotities](docs/RESEARCH.md).

## Foto en verlichting

De lokale toepassing maakt een verlichte kerstbal voor een Bambu Lab P1S met AMS. Eén foto bedekt beide helften. Een lamp in de bol toont cyaan, magenta, geel en wit. Het ophangoog hoort bij de bovenste helft.

Sleep om te draaien, sleep rechts om te verschuiven en zoom met het wiel. De cameraknoppen tonen voor-, achter-, zijkant en oog. Kies bij **Size** de kerstverlichting voor de juiste opening. De afbeelding toont alleen de plaatsing. Controleer de lagen in de slicer.

## Kalibreren

De kleuren zijn **gesimuleerd en ongekalibreerd** totdat je de kalibratieplaat print, met dezelfde led van achteren belicht, fotografeert en het gemeten JSON-profiel laadt. De toepassing verzint geen metingen.

Laad in de geavanceerde instellingen `calibration-profile.json` en `plate-layout.json` uit hetzelfde pakket en daarna de foto. Noteer led en vier filamenten. Selecteer de hoeken met de klok mee vanaf linksboven of vul pixelcoördinaten van het origineel in. Kies **Measure and use profile** en download de gemeten JSON.

Een gewijzigde invoer wist de actieve meting. Een geladen profiel stelt nozzle en laaghoogte in voor voorbeeld en export. Een andere nozzle herstelt de simulatie. De foto bewijst geen kleurnauwkeurigheid van de geprinte bol.

## Inhoud van het archief

De 3MF bevat twee meerdelige halfronden en een sluitring. Bij meerdere platen staat elke 3MF in `plates/`. Houd de objecten bij import bij elkaar. Wijs in Bambu Studio cyaan, magenta, geel en wit aan de juiste filamenten toe, inclusief de witte ring. Start per plaat een aparte opdracht.

`assembly/*.stl` deelt één oorsprong. `print/*.stl` toont de printstand. Gebruik `manifest.json` voor filamentwissels, materiaalraming, kleurstatus en de juiste plaatindeling bij STL-import.

Standaard P1S met AMS, nozzle 0,2 mm, laag 0,10 mm, bol 90 mm, twee helften, speling 0,25 mm en witte led bij het midden. Ook mogelijk zijn 0,4 mm, diameters van 60–120 mm of een eigen diameter en 0,15–0,50 mm speling.

```text
python generate.py --image family.jpg --diameter 90 --mode hemisphere --nozzle 0.2 --output family-ornament.zip
```

## Modules en grenzen

`color_bauble.color_math`, `mapping`, `meshes`, `ornament` en `calibration` werken zonder FastAPI of de editor. `api` en `cli` zijn adapters. `frontend/` gebruikt alleen de HTTP-API.

Deze versie is niet fysiek getest met Bambu Studio en led. Pigmentcoëfficiënten zijn testwaarden. Tijd en wissels zijn schattingen met 120 mm³ aangenomen spoelvolume per wissel. Geen meerdere foto’s, gezichtsdetectie, achtergrondverwijdering, sneeuwvlokkapjes, NFC of orderexport.

## Lokaal testen

Voer na de installatie deze opdrachten uit in de hoofdmap van het project.

```sh
python -m pytest
npm ci --prefix frontend
npm run build --prefix frontend
```

## Herkomst en documentatie

Ontwikkeld door [OmniTechs](https://omnitechs.nl/) in Nederland. [Lees de handleiding](https://omnitechs.nl/kennisbank/een-foto-3d-printen-relief-lithofaan-of-een-volledig-model)

[Versies](https://github.com/omnitechs/colour-lithophane/releases) · [Bijdragen](CONTRIBUTING.md) · [Citeren](CITATION.cff) · [MIT-licentie](LICENSE)
