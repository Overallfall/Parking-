# Maquette 3D : parking 3 places + boîtier ventilation

Imprimante : **Creality CR-10S** (plateau 300 × 300 mm). Toutes les pièces tiennent en un seul morceau.

## Fichiers à imprimer (`stl/`)

| Fichier | Taille (mm) | Orientation sur le plateau |
|---|---|---|
| `parking.stl` | 280 × 220 × 44 | à plat, telle quelle |
| `boitier_boite.stl` | 210 × 135 × 97,5 | ouverture vers le haut |
| `boitier_couvercle.stl` | 210 × 135 × 8,5 | face lisse en bas, lèvre vers le haut |

Réglages conseillés dans Cura : PLA, couche 0,2 mm, 3 périmètres, remplissage 15 %, **pas de supports**, plateau à 60 °C. Les barreaux du trou du ventilo servent de support.

## Fichiers prêts à imprimer (`gcode/`)

Déjà découpés pour la **CR-10S**, en PLA 1,75 mm, avec une buse de 0,4 mm, la buse à 205 °C (210 °C pour la 1re couche) et le plateau à 60 °C.
Copie le fichier sur la carte SD, puis sur l'imprimante : *Print from SD*.

| Pièce | `qualite/` (couche 0,2 mm) | `rapide/` (couche 0,28 mm) | Filament (environ) |
|---|---|---|---|
| Parking | 17 h 45 | 11 h 50 | 220 à 240 g |
| Boîtier | 20 h 15 | 12 h 45 | 230 à 260 g |
| Couvercle | 5 h 25 | 3 h 55 | 80 g |

En tout, il faut environ 550 à 580 g de PLA, soit un peu plus d'une demi-bobine de 1 kg.
Les durées sont des estimations du logiciel de découpe. En vrai, ça peut être un peu plus long.

Avant chaque impression : **nivelle le plateau**, car la CR-10S n'a pas de capteur automatique. Le G-code trace d'abord une ligne de purge à gauche du plateau.
Les profils utilisés sont `cr10s_pla.ini` et `cr10s_pla_rapide.ini`, pour PrusaSlicer.

## Parking

- 3 places de 82 × 120 mm (pour des petites voitures d'environ 75 × 35 mm), numérotées 1, 2, 3.
- **HC-SR04** : on glisse le module par le haut entre les 2 poteaux à fente, derrière le muret. Les yeux passent dans les trous et regardent la place.
- Une butée de roue à 35 mm du muret empêche la voiture d'être trop près : le HC-SR04 ne mesure pas en dessous d'environ 2 cm.
- Une rainure dans le sol derrière le muret fait passer les fils. Ils ressortent sur le côté droit, vers le boîtier.

## Boîtier ventilation

- **Ventilo 80 mm** sur la paroi droite, avec les 4 vis du ventilo (entraxe 71,5 mm). Monte-le pour qu'il **souffle vers l'extérieur**.
- **Grille d'entrée d'air** sur la paroi gauche, juste devant le socle du **capteur MQ**. Comme ça, l'air extérieur passe sur le capteur.
- Logement pour la **breadboard 830 points** au fond, côté avant.
- 3 socles à rebord (MQ, DHT11, relais) : pose les modules dedans avec du scotch double face.
- Ouverture **USB** de l'ESP32 sur la paroi gauche. 2 trous de câble sur la paroi arrière : fils du parking et alimentation.
- Couvercle emboîtable avec des fentes au-dessus des capteurs. Pour le poser, retourne-le en le basculant vers l'avant.

## Modifier les cotes

Ouvre les fichiers `.scad` dans **OpenSCAD** (gratuit). Toutes les cotes sont en haut du fichier, en français. Change une valeur, puis F6 pour calculer et F7 pour exporter le STL.
Si l'USB de l'ESP32 ne tombe pas en face de l'ouverture, change `usb_y` / `usb_z`.
Pour une boîte plus grande, change `IX`, `IY` ou `IZ`.
