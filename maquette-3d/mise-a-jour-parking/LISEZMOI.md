# Maquette 3D SmartParking : Zone B + Station Air

Pièces imprimées en 3D pour la maquette du projet :
- **Parking Zone B** : 3 places (B1, B2 et B3 PMR), un capteur HC-SR04 par place et un panneau d'entrée avec l'écran LCD et 2 LED (voir `capteur_voiture/`).
- **Boîtier Station Air** : ventilateur 80 mm, capteur de gaz MQ, DHT11, ESP32 sur breadboard (voir `station_air/`).

Imprimante : **Creality CR-10S** (plateau 300 × 300 mm). Chaque pièce s'imprime en un seul morceau.

## Fichiers prêts à imprimer (`gcode/`)

Déjà découpés pour la CR-10S, en PLA 1,75 mm, avec une buse de 0,4 mm, la buse à 205 °C (210 °C pour la 1re couche) et le plateau à 60 °C.
Copie le fichier sur la carte SD, puis sur l'imprimante : *Print from SD*.

| Pièce | `qualite/` (couche 0,2 mm) | `rapide/` (couche 0,28 mm) | Filament (environ) |
|---|---|---|---|
| Parking Zone B | 22 h 00 | 14 h 00 | 255 à 290 g |
| Boîtier Station Air | 20 h 15 | 12 h 45 | 230 à 260 g |
| Couvercle du boîtier | 5 h 25 | 3 h 55 | 80 g |

En tout, il faut environ 560 à 630 g de PLA, soit un peu plus d'une demi-bobine de 1 kg.
Les durées sont des estimations du logiciel de découpe. En vrai, ça peut être un peu plus long.

Avant chaque impression : **nivelle le plateau**, car la CR-10S n'a pas de capteur automatique. Le G-code trace d'abord une ligne de purge à gauche du plateau.
Les profils utilisés sont `cr10s_pla.ini` et `cr10s_pla_rapide.ini`, pour PrusaSlicer.

## Autres fichiers

| Dossier ou fichier | Contenu |
|---|---|
| `stl/` | les modèles 3D, à ouvrir dans Cura ou PrusaSlicer si tu veux refaire la découpe |
| `parking.scad`, `boitier_ventilation.scad` | les fichiers source, modifiables dans OpenSCAD |
| `apercus/` | images des pièces |

## Parking Zone B (280 × 220 mm)

- Places **B1** et **B2** de 78 mm de large, place **B3 PMR** de 100 mm, toutes sur 120 mm de profondeur. C'est prévu pour des petites voitures d'environ 75 × 35 mm. Le nom de chaque place est marqué au sol et gravé sur le muret.
- **HC-SR04** : on glisse le module par le haut entre les 2 poteaux à fente, derrière le muret. Les yeux passent dans les trous et regardent la place.
- Une **butée de roue** arrête la voiture à environ 4 cm du capteur. Le programme compte une place comme occupée en dessous de 15 cm, et le HC-SR04 ne mesure pas en dessous de 2 cm.
- **Panneau d'entrée « ZONE B »** : l'écran **Grove LCD RGB 16x2** (83 × 44 × 13 mm) se glisse par le haut, derrière la fenêtre. Il y a 2 trous de 5 mm pour les LED vertes **LIBRE** (D33) et **COMPLET** (D4).
- Une rainure dans le sol derrière le muret fait passer les fils. Ils ressortent sur le côté droit.

## Boîtier Station Air (210 × 135 × 97,5 mm)

- **Ventilo 80 mm** sur la paroi droite, avec les 4 vis du ventilo (entraxe 71,5 mm). Monte-le pour qu'il **souffle vers l'extérieur**.
- **Grille d'entrée d'air** sur la paroi gauche, juste devant le socle du **capteur MQ**. Comme ça, l'air extérieur passe sur le capteur.
- Logement pour la **breadboard 830 points**, et 3 socles à rebord (MQ, DHT11, relais) : fixe les modules avec du scotch double face.
- Ouverture **USB** de l'ESP32 sur la paroi gauche. 2 trous de câble sur la paroi arrière.
- Couvercle emboîtable avec des fentes au-dessus des capteurs. Pour le poser, retourne-le en le basculant vers l'avant.

## Avant d'imprimer, vérifie ces mesures

1. Les yeux du HC-SR04 (trous de 16,8 mm prévus) : sinon change `hc_trou_d`.
2. L'écran Grove LCD (logement de 84 × 45 × 14 mm) : sinon change `lcd_l`, `lcd_h` ou `lcd_ep`.
3. La position de l'USB de l'ESP32 : sinon change `usb_y` et `usb_z`.
4. La breadboard (166 × 56 mm prévus) : sinon change `bb_l` et `bb_w`.

Pour modifier une cote : ouvre le `.scad` dans **OpenSCAD** (gratuit), change la valeur, F6 pour calculer, F7 pour exporter le STL. Ensuite, refais la découpe dans Cura ou PrusaSlicer.
