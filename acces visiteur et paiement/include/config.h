#pragma once

// ====================================================================
//  Configuration de la borne ESP32
// ====================================================================
//  Les valeurs réelles (Wi-Fi, adresse du serveur, clé API) sont dans
//  "secrets.h", un fichier local ignoré par Git.
//  Modèle : copier "secrets.example.h" en "secrets.h".
// ====================================================================

#if __has_include("secrets.h")
  #include "secrets.h"
#else
  // Valeurs de secours : le firmware compile, mais ne pourra pas se connecter.
  #define WIFI_SSID     "CHANGER_MOI"
  #define WIFI_PASSWORD "CHANGER_MOI"
  #define SERVEUR_URL   "http://192.168.1.100:5000"
  #define API_KEY       "parking-2026"
#endif
