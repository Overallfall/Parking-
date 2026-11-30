# 🔌 Raccordement au Serveur Central & Réseau — Parking Intelligent (BTS CIEL)

**Contexte pour l'assistant IA :**
Tu interviens sur l'un des modules de notre projet de groupe **Parking Intelligent (BTS CIEL)**. L'infrastructure centrale (serveur principal + base de données MySQL/MariaDB) est maintenant déployée et opérationnelle sur une **Raspberry Pi**.

Ta mission est d'adapter automatiquement le code de ce poste (ESP32, serveur Node.js/Python ou interface web) pour le connecter au réseau commun et à la base de données centrale, sans casser les fonctionnalités existantes ni le thème sombre néon.

---

## 📡 Paramètres Réseau & Infrastructure Centrale (À appliquer)

* **Wi-Fi commun (Partage de connexion) :**
  * **SSID :** `S22+ ` *(⚠️ Attention : il y a un espace à la fin du nom)*
  * **Mot de passe :** `btvq1514`
* **Serveur Central (Raspberry Pi) :**
  * **Adresse IP :** `10.255.78.147`
  * **Serveur Flask / API principale :** `http://10.255.78.147:5000`
* **Base de données centrale (MariaDB / MySQL) :**
  * **Hôte (`host`) :** `10.255.78.147`
  * **Port :** `3306`
  * **Nom de la base (`database`) :** `parking`
  * **Utilisateur (`user`) :** `parking`
  * **Mot de passe (`password`) :** `parking`

---

## 🗄️ Architecture de la Base Centrale (`parking`)

Tous les modules doivent lire et écrire dans cette base unique (abandonner SQLite local ou les bases séparées) :
* `tickets` & `places` (places A1 à B3, état libre/occupé) : Gestion entrée/sortie visiteurs et occupation.
* `abonnes` & `acces_abonnes` : Gestion des badges RFID abonnés et historique des passages.
* `mesures_air` & `alertes_air` : Relevés et alertes de la station qualité de l'air.
* `messages_panneau` : Affichage extérieur dynamique.
* `borne_etat`, `evenements`, `historique_places` : Logs et supervision générale.

---

## 🛠️ Ce que l'IA doit faire sur ce projet maintenant

1. **Si ce dossier contient un code ESP32 / Arduino (`main.cpp`, `config.h`, `.ino`) :**
   * Remplace les identifiants Wi-Fi par `SSID = "S22+ "` et `PASSWORD = "btvq1514"`.
   * Remplace l'ancienne IP serveur par `http://10.255.78.147:5000` (ou connecte l'ESP32 à l'API centrale).
   * Donne la commande exacte pour compiler et téléverser sur l'ESP32.

2. **Si ce dossier contient un serveur Node.js (ex: Zone B / Noha) ou Python :**
   * Remplace la connexion SQLite ou base locale par une connexion **MySQL** (`mysql2` en Node.js ou `pymysql` en Python) pointant vers `10.255.78.147:3306` (`user: parking`, `password: parking`, `database: parking`).
   * Adapte les requêtes SQL pour utiliser les tables officielles listées ci-dessus.
   * Assure-toi que le serveur écoute sur `0.0.0.0` (et sur un port libre différent du port `5000` déjà pris par Flask, par exemple `3000` ou `5001`).

3. **Si ce dossier contient une interface web :**
   * Conserve impérativement le **thème sombre néon** et les ressources locales (pas de CDN externe).
   * Ajoute un lien de navigation vers le dashboard central (`http://10.255.78.147:5000/dashboard`) pour unifier la navigation entre nos modules.

4. **Vérification finale :**
   * Liste les fichiers que tu as modifiés et indique la commande pour tester la connexion vers `10.255.78.147`.
