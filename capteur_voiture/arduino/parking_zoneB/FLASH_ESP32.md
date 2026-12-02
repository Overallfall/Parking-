# Flasher l'ESP32 — Zone B (`capteur_voiture`)

> Guide autonome pour une personne **ou un agent IA** qui doit flasher cette carte
> sans connaître le reste du projet. Suivre les sections dans l'ordre.

## 0. En 30 secondes

| Élément | Valeur |
|---|---|
| Dossier du sketch | `capteur_voiture/arduino/parking_zoneB/` |
| Fichier à ouvrir et flasher | `parking_zoneB.ino` (ne pas le renommer ni le déplacer) |
| Carte | **ESP32 Dev Module** |
| Bibliothèque | **Grove LCD RGB Backlight** (Seeed) |
| Fichier de config à créer | `secrets.h`, à côté du `.ino` |
| Moniteur série | **115200 bauds** |
| Serveur | Flask central de la Raspberry Pi, **port 5000** |

> ⚠️ `secrets.h` est **ignoré par Git** : il n'existe pas après un `git clone`.
> Il faut le créer (section 5) avec les valeurs fournies par le responsable du projet.
> Ne jamais le commiter.

## 1. Ce que fait cette carte

Trois capteurs à ultrasons HC-SR04 surveillent les places **B1, B2 et B3** (B3 = PMR).
L'ESP32 :

1. compte les places libres et les affiche sur un écran **Grove LCD RGB** ;
2. envoie chaque changement au serveur central :
   `POST http://<IP_DE_LA_PI>:5000/api/place`
   avec `{"zone":"B","place":2,"occupee":true}` ;
3. lit `GET /api/panneau` pour savoir quoi afficher.

La page de supervision correspondante est `http://<IP_DE_LA_PI>:5000/zoneb`.

## 2. Où est le code ?

```
capteur_voiture/
└── arduino/
    └── parking_zoneB/
        ├── parking_zoneB.ino     ← LE programme à flasher
        ├── secrets.example.h     ← modèle de configuration
        └── secrets.h             ← à créer (ignoré par Git)
```

Le dossier **doit** s'appeler `parking_zoneB` et contenir `parking_zoneB.ino` :
Arduino IDE refuse d'ouvrir un sketch si le nom du dossier et celui du `.ino` diffèrent.

Version de secours sans Wi-Fi (non utilisée ici) :
`capteur_voiture/arduino/parking_zoneB_sansWifi/`.

## 3. Matériel et câblage

- ESP32 Dev Module (NodeMCU-ESP32)
- 3 × HC-SR04 (ultrasons)
- Écran Grove LCD RGB Backlight v4.0 (16×2, I2C)
- 2 LED Grove vertes + 1 buzzer Grove (optionnels)
- Breadboard et fils Dupont

### Câblage minimal

| Élément | Broche ESP32 |
|---|---|
| Capteur B1 | TRIG **D5** → ECHO **D34** |
| Capteur B2 | TRIG **D18** → ECHO **D35** |
| Capteur B3 (PMR) | TRIG **D19** → ECHO **D32** |
| Alimentation des capteurs | VCC sur **3V3**, GND sur **GND** |
| Écran Grove — fil jaune (SCL) | **D22** |
| Écran Grove — fil blanc (SDA) | **D21** |
| Écran Grove — fil rouge (VCC) | **VIN (5 V)** |
| Écran Grove — fil noir (GND) | **GND** |
| LED « places libres » | **D33** |
| LED « zone complète » | **D4** |
| Buzzer (optionnel) | **D13** |

> L'écran **doit** être alimenté en **VIN (5 V)**. En 3,3 V le rétroéclairage
> s'allume mais le texte reste invisible. Les capteurs, eux, restent en 3,3 V
> (pas besoin de pont diviseur sur ECHO).

LEDs par place (optionnelles, définies dans le sketch) : vertes **D25/D26/D27**,
rouges **D14/D16/D17**, bleue PMR **D23**.

## 4. Préparer l'ordinateur

### Arduino IDE (méthode recommandée)

1. Installer **Arduino IDE 2.x**.
2. Ajouter le support ESP32 : *Fichier → Préférences → URL de gestionnaire de
   cartes supplémentaires* :
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
3. *Outils → Gestionnaire de cartes* → installer **esp32 by Espressif Systems**.
4. *Outils → Gérer les bibliothèques* → installer
   **Grove LCD RGB Backlight** (Seeed).
   Si elle n'apparaît pas : https://github.com/Seeed-Studio/Grove_LCD_RGB_Backlight
   (télécharger le ZIP, puis *Croquis → Inclure une bibliothèque → Ajouter la
   bibliothèque .ZIP*).
5. Sélectionner la carte **ESP32 Dev Module** et le bon port COM.

### Ligne de commande (utile pour un agent IA)

```bash
# Support ESP32
arduino-cli core update-index --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install esp32:esp32 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json

# Bibliothèque
arduino-cli lib search "Grove LCD"
arduino-cli lib install "Grove LCD RGB Backlight"

# Carte branchée ?
arduino-cli board list

# Compiler puis téléverser (adapter COM5)
arduino-cli compile --fqbn esp32:esp32:esp32 .
arduino-cli upload -p COM5 --fqbn esp32:esp32:esp32 .
```

Si `lib install` ne trouve pas la bibliothèque, l'installer depuis le ZIP :

```bash
arduino-cli lib install --zip-path Grove_LCD_RGB_Backlight.zip
```

## 5. Créer `secrets.h`

Copier `secrets.example.h` en `secrets.h`, puis renseigner **trois** valeurs :

```cpp
#pragma once

const char* WIFI_SSID = "NOM_DU_WIFI";          // réseau 2,4 GHz du projet
const char* WIFI_MDP  = "MOT_DE_PASSE";         // mot de passe du réseau
const char* SERVEUR   = "http://IP_DE_LA_PI:5000";  // Flask central, sans "/" final
```

À demander au responsable du projet (valeurs volontairement absentes du dépôt) :

| Valeur | Remarque |
|---|---|
| SSID du Wi-Fi | **2,4 GHz obligatoire** (l'ESP32 ne voit pas le 5 GHz) |
| Mot de passe Wi-Fi | — |
| IP de la Raspberry Pi | change parfois : sur la Pi, `hostname -I` |

> Le sketch tolère un **espace en trop** dans le nom du réseau, mais recopier le
> SSID exactement est plus sûr (un espace final compte).
>
> `secrets.h` est dans `.gitignore` : ne pas le commiter, ne pas le mettre en pièce
> jointe publique.

## 6. Téléverser

1. Brancher l'ESP32 en USB.
2. Ouvrir `parking_zoneB.ino`.
3. Vérifier : carte **ESP32 Dev Module**, port COM correct.
4. **Fermer le moniteur série** (sinon le port est occupé).
5. Cliquer sur **Téléverser**.
6. Si `Connecting...` bloque : maintenir le bouton **BOOT** pendant le début du
   téléversement, puis relâcher.

## 7. Vérifier que ça marche

### Moniteur série (115200)

Attendu, dans l'ordre :

```
Connexion au Wi-Fi ... OK
Adresse IP : 10.255.78.xxx
Pret.
```

Puis, quand on passe la main devant un capteur : un log du changement de place.
En cas d'échec réseau : `Hors ligne:WiFi` ou `Hors ligne:-1` sur l'écran.

### Côté serveur

Depuis un PC connecté au même Wi-Fi :

```bash
curl http://<IP_DE_LA_PI>:5000/api/zoneb/etat
curl http://<IP_DE_LA_PI>:5000/api/sante
```

- `/api/sante` doit répondre `{"ok": true, ...}`.
- `/api/zoneb/etat` doit refléter l'état des places B1–B3.
- La page `http://<IP_DE_LA_PI>:5000/zoneb` doit s'ouvrir.

## 8. Dépannage

| Symptôme | Cause probable |
|---|---|
| Écran noir | fil rouge pas sur VIN, ou noir pas sur GND |
| Couleurs mais pas de texte | écran alimenté en 3V3 au lieu de VIN (5 V) |
| `Hors ligne:WiFi` | mauvais mot de passe, ou partage en 5 GHz |
| `Hors ligne:-1` | serveur 5000 arrêté, mauvaise IP, ou Pi hors du Wi-Fi |
| Une place toujours libre | TRIG et ECHO inversés sur ce capteur |
| Le compteur saute tout seul | capteurs trop proches l'un de l'autre |
| `Connecting...` à l'infini | maintenir BOOT ; vérifier le câble USB (données, pas charge seule) |

## 9. Checklist pour un agent IA

- [ ] Le dépôt est cloné et le dossier courant est `capteur_voiture/arduino/parking_zoneB/`.
- [ ] `parking_zoneB.ino` est présent (ne pas renommer le dossier).
- [ ] `secrets.h` existe et ne contient **aucun** placeholder (`NOM_DU_WIFI`,
      `MOT_DE_PASSE`, `IP_DE_LA_PI`).
- [ ] Le Wi-Fi configuré est en **2,4 GHz**.
- [ ] La bibliothèque **Grove LCD RGB Backlight** est installée.
- [ ] `arduino-cli board list` (ou l'IDE) voit la carte sur un port COM.
- [ ] La compilation passe.
- [ ] Le téléversement passe.
- [ ] Le moniteur série à 115200 affiche `Connexion au Wi-Fi ... OK`.
- [ ] `GET http://<IP_DE_LA_PI>:5000/api/sante` répond `ok: true`.
- [ ] **Ne pas changer le port 5000** : c'est le serveur central déjà en service.
- [ ] **Ne pas commiter `secrets.h`**.
