#pragma once

// ====================================================================
//  Modèle de configuration locale (fichier versionné)
//  Copier ce fichier en "secrets.h" puis renseigner les vraies valeurs.
//  "secrets.h" est ignoré par Git : ne jamais le commiter.
// ====================================================================

#define WIFI_SSID     "NOM_DU_WIFI"
#define WIFI_PASSWORD "MOT_DE_PASSE"

// Adresse du serveur Flask, par exemple "http://192.168.1.100:5000"
#define SERVEUR_URL   "http://ADRESSE_IP_DU_SERVEUR:5000"

// Clé partagée avec le serveur (API_KEY dans server/.env)
#define API_KEY       "CLE_API"
