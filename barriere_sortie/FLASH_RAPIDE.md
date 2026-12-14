# Flasher les ESP8266 de la barrière de sortie

Carte : **ESP8266** (NodeMCU / Wemos) — **pas** un ESP32. Le sketch utilise
`ESP8266WiFi.h`, il ne compile pas sur une carte ESP32.

## 1. Matériel et logiciel
| Élément | Valeur |
|---|---|
| Carte Arduino IDE | **NodeMCU 1.0 (ESP-12E Module)** (paquet *esp8266 by ESP8266 Community*) |
| Bibliothèque | **MFRC522** (GithubCommunity) — `Servo.h` est fourni avec la carte |
| Débit série | 115200 bauds |

## 2. Créer le fichier `secrets.h` (obligatoire)
Le Wi-Fi et l'adresse du serveur ne sont **pas** sur GitHub (fichier ignoré par git).
Dans le dossier du sketch choisi, copie `secrets.example.h` en **`secrets.h`** puis remplis :

```cpp
const char* WIFI_NOM          = "S22+ ";                  // espace finale obligatoire
const char* WIFI_MOT_DE_PASSE = "btvq1514";
const char* SERVEUR           = "http://10.255.78.147:5002";
```

Sans ce fichier, la compilation s'arrête sur `secrets.h: No such file or directory`.

## 3. Adresse du serveur selon le mode
| Où tourne le serveur | `SERVEUR` dans `secrets.h` | Remarque |
|---|---|---|
| Raspberry Pi (déployé) | `http://10.255.78.147:5002` | mode **simulation** (pas de caméra sur la Pi) |
| PC avec la caméra Heden | `http://<IP_DU_PC>:5000` | vraie double sécurité badge + plaque, IP donnée par `ipconfig` |

Vérifie l'IP de la Pi avant de flasher : elle est en DHCP sur le partage du téléphone,
elle peut changer (`ip a` sur la Pi, ou le dashboard qui l'affiche).

## 4. Compiler et téléverser
1. Ouvrir `arduino/barriere_sortie_wifi/barriere_sortie_wifi.ino` (ou `barriere_entree_camera`).
2. Sélectionner la carte NodeMCU 1.0 et le port COM.
3. Téléverser.
4. Ouvrir le moniteur série (115200) : le SSID, l'IP obtenue et l'adresse du serveur s'affichent.

## 5. Test
- Passer un badge : la barrière s'ouvre seulement si le serveur répond `OUVRIR;plaque;nom`.
- Dans le doute : `curl http://10.255.78.147:5002/api/etat` doit renvoyer du JSON.
- Si "serveur injoignable" : vérifier le Wi-Fi, l'IP, et que le service tourne
  (`systemctl status barriere-sortie`).

## Note sur le délai
Le partage de connexion du téléphone est lent (RTT > 1 s par moments) : le sketch
attend jusqu'à 10 s (sortie) ou 25 s (entrée + caméra) la réponse du serveur.
