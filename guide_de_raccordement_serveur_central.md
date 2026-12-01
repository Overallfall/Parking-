# 🔌 Raccordement au Serveur Central & Réseau — Parking Intelligent (BTS CIEL)

> **Instruction pour les agents IA / membres de l'équipe :**
> L'infrastructure centrale du projet (base de données MariaDB `parking`, serveur principal Flask et serveur web Apache/PHP) est déployée et opérationnelle sur la **Raspberry Pi centrale**.
> Ta mission est d'adapter le code de ce module (ESP32, serveur Node.js/Python ou interface web) pour le connecter au réseau commun et à la base de données unique, sans casser les fonctionnalités existantes ni le thème sombre néon.

---

## 📡 1. Paramètres Réseau & Adresses du Serveur Central

* **Wi-Fi commun (Partage de connexion S22+) :**
  * **SSID :** `S22+ ` *(⚠️ Attention : conserver l'espace à la fin du nom)*
  * **Mot de passe :** `btvq1514`
  * **Bande :** 2,4 GHz

* **Adresses de la Raspberry Pi (`10.255.78.147`) :**
  * **Serveur principal / API Flask :** `http://10.255.78.147:5000`
  * **Dashboard Central (Gérant) :** `http://10.255.78.147:5000/dashboard`
  * **Borne de Paiement Visiteurs :** `http://10.255.78.147:5000/paiement`
  * **Interface Station Air (Younes) :** `http://10.255.78.147/station_air/`

* **Base de données centrale MariaDB / MySQL :**
  * **Hôte (`host`) :** `10.255.78.147`
  * **Port :** `3306`
  * **Base de données (`database`) :** `parking`
  * **Utilisateur (`user`) :** `parking`
  * **Mot de passe (`password`) :** `parking`

---

## 🗄️ 2. Tables Officielles de la Base `parking`

Tous les modules doivent lire et écrire dans cette base unique (abandonner SQLite local ou les bases séparées) :

| Module / Mission | Tables à utiliser | Rôle |
|---|---|---|
| **Entrée / Paiement / Sortie** | `tickets`, `places`, `borne_etat` | Gestion des tickets visiteurs, codes de sortie et places A1–A3 |
| **Zone B (Noha)** | `places`, `historique_places` | État en direct des places B1–B3 (`libre` / `occupe`) |
| **Station Air (Younes)** | `mesures_air`, `alertes_air` | Relevés gaz/température/humidité et seuils d'alerte |
| **Badges RFID Abonnés** | `abonnes`, `acces_abonnes` | Validation des badges et journal des passages |
| **Panneau & Supervision** | `messages_panneau`, `evenements` | Affichage dynamique extérieur et logs généraux |

---

## 🛠️ 3. Actions à exécuter sur ce module

### A. Si ce projet est un firmware ESP32 / Arduino (`.ino`, `main.cpp`, `config.h`)
1. Remplacer les identifiants Wi-Fi par `SSID = "S22+ "` et `PASSWORD = "btvq1514"`.
2. Pointer les requêtes HTTP vers la Raspberry Pi :
   * **API Flask :** `http://10.255.78.147:5000/...`
   * **Station Air (Younes) :** `http://10.255.78.147/station_air/enregistrer.php`
3. Compiler et téléverser sur l'ESP32, puis vérifier dans le Moniteur Série (`115200 bauds`) que l'appareil obtient une IP en `10.255.78.xxx` et reçoit un code HTTP `200`.

### B. Si ce projet est un serveur Node.js (ex: Zone B) ou Python
1. Remplacer la base locale (SQLite) par le pilote **MySQL** (`mysql2` en Node.js ou `pymysql` en Python) connecté à `10.255.78.147:3306` (`user: parking`, `password: parking`, `database: parking`).
2. Adapter les requêtes SQL sur les tables officielles listées ci-dessus.
3. Configurer l'écoute sur `0.0.0.0` et sur un port libre différent de `5000` et `80` (ex: port `3000` ou `5001`).

### C. Si ce projet contient une interface Web
1. Conserver le **thème sombre néon** et les ressources locales.
2. Ajouter un bouton de navigation vers le tableau de bord central :
   ```html
   <a href="http://10.255.78.147:5000/dashboard">← Dashboard central</a>
   ```

---

## ✅ 4. Vérification finale
* Tester la connectivité réseau vers `10.255.78.147` depuis l'appareil ou le PC du module.
* Vérifier qu'une action sur le module (passage de badge, détection de place, mesure capteur) met bien à jour la table correspondante dans la base `parking` sur la Raspberry Pi.