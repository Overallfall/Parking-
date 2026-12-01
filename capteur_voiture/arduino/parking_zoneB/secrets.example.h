// Modele de configuration locale pour l'ESP32 de la zone B.
// Copier ce fichier en "secrets.h" puis renseigner les vraies valeurs.
// "secrets.h" est ignore par Git : ne jamais le commiter.
#pragma once

const char* WIFI_SSID = "NOM_DU_WIFI";
const char* WIFI_MDP  = "MOT_DE_PASSE";

// Serveur central SmartParking (Flask sur la Raspberry Pi), sans "/" a la fin.
const char* SERVEUR   = "http://IP_DE_LA_PI:5000";
