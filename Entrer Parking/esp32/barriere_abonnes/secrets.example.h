// Modele de configuration locale pour la barriere des abonnes.
// Copier ce fichier en "secrets.h" puis renseigner les vraies valeurs.
// "secrets.h" est ignore par Git : ne jamais le commiter.
#pragma once

const char* WIFI_SSID = "NOM_DU_WIFI";
const char* WIFI_MDP  = "MOT_DE_PASSE";

// Serveur des abonnes (Flask, port 5001) sur la Raspberry Pi.
const char* SERVEUR   = "http://IP_DE_LA_PI:5001";
// Serveur central (port 5000) : nombre de places libres.
const char* SERVEUR_CENTRAL = "http://IP_DE_LA_PI:5000";
