# Lithophanie en quatre couleurs

[English](README.md) · [Nederlands](README.nl.md) · [Deutsch](README.de.md) · [Français](README.fr.md)

Appliquez une photo sur une sphère et exportez des pièces 3MF alignées pour l’impression multimatériau.

![Aperçu · Lithophanie en quatre couleurs](preview.png)

[Utilisez la version 0.1.1 ou ultérieure avec les dépendances mises à jour](https://github.com/omnitechs/colour-lithophane/releases/latest).

## Premier export

Utilisez un environnement virtuel neuf avec Python 3.12. Le cercle chromatique intégré permet un essai sans photo.

```sh
python -m pip install ".[dev]"
python generate.py --image wheel --diameter 80 --nozzle 0.4 --output wheel.zip
```

Pour l’éditeur, suivez [l’installation locale](docs/OPERATIONS.md) avec Node.js 24. Consultez la [géométrie](docs/GEOMETRY.md) avant le tranchage et les [notes de recherche](docs/RESEARCH.md).

## Photo et éclairage

L’application locale crée une boule de Noël rétroéclairée pour Bambu Lab P1S avec AMS. Une photo couvre les deux moitiés. Une lampe interne révèle cyan, magenta, jaune et blanc. L’attache fait partie du haut.

Faites glisser pour tourner, utilisez le bouton droit pour déplacer et la molette pour zoomer. Les vues montrent face, dos, côté et attache. Choisissez la lampe sous **Size** pour adapter l’ouverture. L’image indique uniquement le placement. Vérifiez les couches dans le trancheur.

## Étalonner les couleurs

Les couleurs restent **simulées et non étalonnées** jusqu’à l’impression de la mire, sa photographie en contre-jour avec la même LED et le chargement du profil JSON mesuré. L’application n’invente aucune mesure.

Dans les réglages avancés, chargez `calibration-profile.json` et `plate-layout.json` du même lot puis la photo. Notez la LED et les quatre filaments. Sélectionnez les coins dans le sens horaire depuis le haut gauche ou saisissez les coordonnées en pixels de l’original. Choisissez **Measure and use profile** puis téléchargez le JSON mesuré.

Une modification des données efface la mesure active. Le profil règle buse et hauteur de couche pour l’aperçu et l’export. Changer la buse réactive la simulation. La photo ne garantit pas la fidélité des couleurs de la boule imprimée.

## Contenu de l’archive

Le 3MF contient deux hémisphères en plusieurs parties et une bague de verrouillage. Chaque plateau supplémentaire a son 3MF dans `plates/`. Conservez les objets groupés. Dans Bambu Studio, associez cyan, magenta, jaune et blanc aux filaments, y compris la bague blanche. Lancez une tâche par plateau.

Les fichiers `assembly/*.stl` partagent la même origine. `print/*.stl` donne les positions sur le plateau. Consultez `manifest.json` pour les changements de filament, la matière estimée, l’état des couleurs et la répartition des STL par plateau.

Par défaut, P1S avec AMS, buse de 0,2 mm, couches de 0,10 mm, boule de 90 mm, deux moitiés, jeu de 0,25 mm et LED blanche près du centre. Autres choix possibles, buse de 0,4 mm, diamètres de 60 à 120 mm ou personnalisés et jeu de 0,15 à 0,50 mm.

```text
python generate.py --image family.jpg --diameter 90 --mode hemisphere --nozzle 0.2 --output family-ornament.zip
```

## Modules et limites

`color_bauble.color_math`, `mapping`, `meshes`, `ornament` et `calibration` n’importent ni FastAPI ni l’éditeur. `api` et `cli` sont des adaptateurs. `frontend/` utilise uniquement l’API HTTP.

Cette version n’a pas fait l’objet d’un essai physique avec Bambu Studio et LED. Les coefficients de pigments sont fictifs. Temps et changements sont estimés avec une hypothèse de purge de 120 mm³ par changement. Pas de photos multiples, détection de visage, suppression du fond, bouchons flocons, NFC ou export de commandes.

## Tests en local

Après installation, lancez les tests à la racine du projet.

```sh
python -m pytest
npm ci --prefix frontend
npm run build --prefix frontend
```

## Origine et documentation

Développé par [OmniTechs](https://omnitechs.nl/fr) aux Pays-Bas. [Consulter le guide](https://omnitechs.nl/fr/imprimer-une-photo-en-3d)

[Versions](https://github.com/omnitechs/colour-lithophane/releases) · [Contribuer](CONTRIBUTING.md) · [Citer ce logiciel](CITATION.cff) · [Licence MIT](LICENSE)
