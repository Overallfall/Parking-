# Parking intelligent — Mission 4 (zone B + panneau d'entrée)

Fiche unique. Tout ce qu'il faut est ici.

---

## 1. Ce qu'il reste à remplir — 2 lignes

Ouvre `parking_zoneB\parking_zoneB.ino`, tout en haut :

```cpp
const char* WIFI_SSID = "NOM_DU_WIFI";      // ligne 25 : nom de ton partage de connexion
const char* WIFI_MDP  = "MOT_DE_PASSE";     // ligne 26 : son mot de passe
const char* SERVEUR   = "http://172.20.10.2:3000";   // ligne 28 : DEJA FAIT
```

**Sur iPhone : Réglages > Partage de connexion > activer « Maximiser la compatibilité ».**
Sans ça le hotspot émet en 5 GHz et l'ESP32 ne le voit pas. Il ne capte que le 2,4 GHz.
Après l'avoir activé, refais `ipconfig` : si l'IPv4 n'est plus `172.20.10.2`,
corrige la ligne 28.

---

## 2. Câblage

### Écran Grove LCD RGB (câble 4 fils, repérés par la couleur)

| Fil | Signal | ESP32 |
|---|---|---|
| jaune | SCL | **D22** |
| blanc | SDA | **D21** |
| rouge | VCC | **VIN** (5 V) |
| noir | GND | **GND** |

### Capteurs HC-SR04

| Place | TRIG | ECHO | VCC | GND |
|---|---|---|---|---|
| B1 | **D5** | **D34** | 3V3 | GND |
| B2 | **D18** | **D35** | 3V3 | GND |
| B3 (PMR) | **D19** | **D32** | 3V3 | GND |

**L'écran se branche sur VIN (5 V), les capteurs sur 3V3.** C'est le réglage validé
le 04/11.

L'écran a besoin de 5 V pour que les **caractères** soient visibles. En 3,3 V le
rétroéclairage change bien de couleur, la communication I2C passe, mais le texte reste
invisible faute de tension. Si un jour tu ne vois que les couleurs sans texte : le fil
rouge est sur 3V3 au lieu de VIN.

Les capteurs, eux, restent en 3,3 V : leur ECHO sort alors du 3,3 V, donc aucun pont
diviseur et aucune résistance.

Tous les GND sont le même point électrique : un seul fil vers un Wago ou vers la
ligne bleue d'une breadboard suffit, tous les composants s'y raccordent.

---

## 3. Les deux réglages du code

En haut du fichier :

```cpp
const int  NB_PLACES     = 3;       // nombre de capteurs réellement branchés
const bool LED_PRESENTES = false;   // true quand les LED + résistances seront câblées
```

Tant que `LED_PRESENTES` est à `false`, le rétroéclairage de l'écran sert de voyant :
**vert** = il reste des places, **rouge** = COMPLET, **orange** = serveur injoignable.

---

## 4. Lancer

1. **Le serveur** : double-clic sur `LANCER_PARKING.bat`. Laisse la fenêtre noire ouverte,
   c'est lui le serveur. La page s'ouvre sur `http://localhost:3000`.
2. **L'ESP32** : ferme et rouvre l'Arduino IDE, ouvre `parking_zoneB.ino`, téléverse.
3. **Le moniteur série** : onglet Serial Monitor, vitesse **115200**.

---

## 5. Ce que tu dois voir

À l'écran, dans l'ordre : bleu `PARKING BTS / Demarrage...`, puis `WiFi OK` avec l'IP de
l'ESP32 pendant 2 s, puis le panneau en vert avec `Places libres: 6`.

Sur le moniteur série, quand tu passes la main devant un capteur :
`Envoi place B1 (occupee) -> code HTTP 200`

Sur la page web : les 3 places de la zone B changent de couleur, l'historique se remplit,
et le message que tu tapes dans le formulaire s'affiche sur l'écran du parking.

Occupe les 6 places (les 3 vraies + les 3 de la zone A avec les boutons du simulateur) :
l'écran passe au **rouge** et affiche **COMPLET**.

---

## 6. Si ça ne marche pas

| Symptôme | Cause la plus probable |
|---|---|
| Écran noir, aucune lueur | fil rouge pas sur VIN, ou noir pas sur GND |
| Écran allumé mais aucun texte | SDA et SCL inversés (jaune et blanc) |
| `WiFi KO` | hotspot en 5 GHz → activer « Maximiser la compatibilité » |
| `SERVEUR KO` mais WiFi OK | le `.bat` n'est pas lancé, ou mauvaise IP ligne 28 |
| Couleurs OK mais aucun texte | fil rouge sur 3V3 au lieu de VIN |
| Rien ne répond au scanner I2C | fil rouge mal enfoncé sur VIN (vérifier le contact) |
| Une place toujours libre | TRIG et ECHO inversés sur ce capteur |
| Le compteur saute tout seul | capteurs trop proches l'un de l'autre, écarte-les |

Deux programmes de test sont sur le Bureau :
- `test_ecran\test_ecran.ino` : l'écran seul, fait défiler les couleurs. Le plus rapide.
- `scan_i2c\scan_i2c.ino` : scanne le bus I2C et dit quelles adresses répondent.

---

## 7. Ce qu'il reste pour valider la mission

- [ ] Les 3 capteurs branchés et `NB_PLACES = 3`
- [ ] 3 LED bicolores + 1 LED bleue (PMR) + 7 résistances 220 Ω, puis `LED_PRESENTES = true`
- [ ] Une breadboard pour câbler les LED et leurs résistances
- [ ] Faire valider l'écran 16x2 par le prof : la feuille demande un 20x4 ou une matrice MAX7219

**Le dossier `wokwi` est périmé** : il correspond à l'ancien écran 20x4 I2C. Ne t'en sers plus.
