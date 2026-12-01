# Simulation Wokwi - Parking intelligent (zone B)

Permet de tester le code ESP32 (capteurs, LED, écran LCD) **sans aucun matériel**,
directement dans le navigateur.

## Comment la lancer

1. Va sur **wokwi.com**, clique sur « New Project » puis choisis **ESP32**.
2. Onglet `diagram.json` : efface tout et colle le contenu du fichier `diagram.json`.
3. Onglet `sketch.ino` : efface tout et colle le contenu de `parking_wokwi.ino`.
4. Clique sur la **bibliothèque** (icône « Library Manager », le petit + à droite)
   et ajoute **LiquidCrystal I2C**. (C'est ce que contient `libraries.txt`.)
5. Appuie sur le bouton vert **Play**.

## Comment tester

- Au départ, les 3 capteurs sont réglés sur 100 cm : les 3 places de la zone B sont libres.
- Clique sur un capteur **HC-SR04** pendant que la simulation tourne, et baisse la distance
  en dessous de **15 cm**. Au bout de 3 mesures, la place passe occupée :
  la LED verte s'éteint, la rouge s'allume, et le compteur du LCD baisse.
- La **LED bleue** reste allumée en permanence : c'est la place PMR (B3).
- Occupe les 3 places de la zone B et le LCD affiche **COMPLET**
  (la zone A est simulée comme pleine, voir `PLACES_A_OCCUPEES` dans le code).
- Ouvre le **moniteur série** en bas pour voir chaque changement d'état.

## Différence avec la version réelle

Cette version ne se connecte ni au WiFi ni au serveur : Wokwi ne peut pas joindre le
serveur qui tourne sur ton PC. La logique de détection, les LED et l'affichage sont
exactement les mêmes. Dans `parking_zoneB.ino` (la version réelle), les deux endroits
marqués en commentaire envoient et reçoivent les infos du serveur.

## Câblage utilisé (le même que pour le vrai montage)

| Élément                | Broche ESP32              |
|------------------------|---------------------------|
| LCD 20x4 I2C           | SDA = 21, SCL = 22        |
| Capteur B1             | TRIG = 5,  ECHO = 34      |
| Capteur B2             | TRIG = 18, ECHO = 35      |
| Capteur B3 (PMR)       | TRIG = 19, ECHO = 32      |
| LED vertes B1/B2/B3    | 25 / 26 / 27              |
| LED rouges B1/B2/B3    | 14 / 16 / 17              |
| LED bleue PMR          | 23                        |

Chaque LED passe par une résistance de 220 Ω.
Chaque broche ECHO passe par un pont diviseur 1 kΩ / 2 kΩ, parce que le HC-SR04
sort du 5 V alors que l'ESP32 n'accepte que 3,3 V sur ses entrées.
Ce pont est déjà dans le `diagram.json`, donc tu as le schéma exact à reproduire
quand tu auras le matériel.
