/*
  Mini-projet "Parking intelligent" - Mission 4 : zone B + panneau d'entree
  Carte     : ESP32 Dev Module
  Afficheur : Grove LCD RGB Backlight v4.0 (16x2, I2C, retroeclairage couleur)

  Bibliotheque : "Grove LCD RGB Backlight" (deja installee dans Documents\Arduino\libraries)

  CABLAGE : 4 fils, par le cable Grove. Les couleurs sont normalisees :
     fil JAUNE  (SCL) -> ESP32 D22
     fil BLANC  (SDA) -> ESP32 D21
     fil ROUGE  (VCC) -> ESP32 VIN   (5 V : indispensable pour que le TEXTE s affiche.
                                      En 3,3 V le retroeclairage marche mais pas les caracteres.)
     fil NOIR   (GND) -> ESP32 GND

  MODULES GROVE SUPPLEMENTAIRES (cable Grove : jaune=SIG, blanc=rien, rouge=VCC, noir=GND)
     Grove Buzzer       fil JAUNE -> D13   rouge -> rail 3V3   noir -> rail GND
     Grove LED verte 1  fil JAUNE -> D33   (allumee tant qu il reste une place)
     Grove LED verte 2  fil JAUNE -> D4    (allumee quand la zone B est complete)

  Le retroeclairage change de couleur selon l'etat du parking :
     VERT   = il reste des places
     ROUGE  = COMPLET
     Si le PC ne repond pas, l ecran compte quand meme les places
     et affiche "Hors ligne" en bas (avec le code d erreur)
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include "rgb_lcd.h"

// ================== CONFIGURATION LOCALE ==================
// Les vraies valeurs (Wi-Fi, adresse du serveur) sont dans "secrets.h",
// un fichier local ignore par Git. Modele fourni : secrets.example.h
#if __has_include("secrets.h")
  #include "secrets.h"
#else
  const char* WIFI_SSID = "NOM_DU_WIFI";     // les espaces avant/apres sont geres tout seuls
  const char* WIFI_MDP  = "MOT_DE_PASSE";   // a remplir, ne pas mettre sur GitHub
  // Serveur central SmartParking sur la Raspberry Pi, sans "/" a la fin
  const char* SERVEUR   = "http://IP_DE_LA_PI:5000";
#endif
// ==========================================================

const int SEUIL_CM = 15;          // en dessous de 15 cm => une voiture est la
const int NB_CONFIRMATIONS = 3;   // 3 mesures identiques de suite (anti-parasites)
const int LARGEUR = 16;           // 16 colonnes, 2 lignes

// Message affiche en bas quand il n'y a plus de place.
// Pas d'accents : l'ecran ne sait pas les afficher.
const char* MESSAGE_COMPLET = "Veuillez acceder a un autre etage";

// ========== AU FUR ET A MESURE QUE TU RECUPERES DU MATERIEL ==========
// Mets 1 pour tester avec un seul capteur, 3 quand tu auras les trois.
const int NB_PLACES = 3;
// Mets true quand tu auras les LED et leurs resistances de 220 ohms.
// A false, les broches des LED ne sont pas touchees : le retroeclairage
// de l'ecran sert de voyant (vert = libre, rouge = complet).
const bool LED_PRESENTES = false;

// Les 3 modules Grove : mets false si tu en debranches un.
const bool BUZZER_PRESENT      = false;  // mets true si le buzzer est branche sur D13
const bool GROVE_LED_PRESENTES = true;
// =====================================================================

// ----- Branchements des capteurs et des LED -----
// Sur une carte 30 broches, GPIO 16 et 17 sont serigraphies RX2 et TX2.
const int MAX_PLACES = 3;                      // B1, B2, B3 (B3 = place PMR)
const int PIN_TRIG[MAX_PLACES]      = {5, 18, 19};
const int PIN_ECHO[MAX_PLACES]      = {34, 35, 32};  // 34 et 35 = entrees seulement
const int PIN_LED_VERTE[MAX_PLACES] = {25, 26, 27};
const int PIN_LED_ROUGE[MAX_PLACES] = {14, 16, 17};
const int PIN_LED_BLEUE = 23;                  // LED bleue de la place PMR

// ----- Modules Grove -----
const int PIN_BUZZER = 13;
// Une LED verte Grove par place, dans l'ordre B1, B2. Il n'y en a que 2 :
// la place B3 (PMR) n'en a pas, c'est l'ecran qui la signale.
const int PIN_LED_LIBRE   = 33;   // allumee tant qu'il reste une place
const int PIN_LED_COMPLET = 4;    // allumee quand la zone B est complete
// L'ecran utilise l'I2C : SDA = GPIO 21, SCL = GPIO 22 (valeurs par defaut de l'ESP32)

rgb_lcd lcd;

bool occupee[MAX_PLACES];
int  compteur[MAX_PLACES];
bool aEnvoyer[MAX_PLACES];

unsigned long derniereMajPanneau = 0;
unsigned long dernierDefilement  = 0;
int  decalage = 0;               // position du texte qui defile sur la ligne 2
int  libresAffiches = -1;
bool completAffiche = false;
String messageAffiche = "";
bool serveurOK = false;
int  dernierCode = 0;            // dernier code HTTP recu (-1 = PC injoignable)

/*
  Petit lecteur de JSON maison.
  Le serveur repond toujours : {"libres":3,"complet":false,"message":"..."}
  On cherche "cle": et on lit ce qui suit.
*/
String extraire(const String& json, const String& cle) {
  String motif = "\"" + cle + "\":";
  int i = json.indexOf(motif);
  if (i < 0) return "";
  i += motif.length();
  while (i < (int)json.length() && json[i] == ' ') i++;

  if (json[i] == '"') {
    int fin = json.indexOf('"', i + 1);
    if (fin < 0) return "";
    return json.substring(i + 1, fin);
  }
  int fin = i;
  while (fin < (int)json.length() && json[fin] != ',' && json[fin] != '}') fin++;
  String valeur = json.substring(i, fin);
  valeur.trim();
  return valeur;
}

// ---------- Affichage ----------

void ecrireLigne(int ligne, String texte) {
  while (texte.length() < LARGEUR) texte += ' ';
  lcd.setCursor(0, ligne);
  lcd.print(texte.substring(0, LARGEUR));
}

String centrer(String texte) {
  int marge = (LARGEUR - texte.length()) / 2;
  String s = "";
  for (int k = 0; k < marge; k++) s += ' ';
  return s + texte;
}

// Les 16 caracteres a montrer sur la ligne 2.
// Si le message est plus long que l'ecran, il defile en boucle.
String faireDefiler(const String& texte) {
  if (texte.length() <= LARGEUR) return texte;
  String boucle = texte + "   ";                   // petit blanc avant de reboucler
  int i = decalage % boucle.length();
  String vue = boucle.substring(i) + boucle;       // on recolle le debut a la fin
  return vue.substring(0, LARGEUR);
}

// Vrai quand les 3 places de la zone B sont occupees.
bool zoneBPleine() {
  for (int i = 0; i < NB_PLACES; i++) if (!occupee[i]) return false;
  return true;
}

// Texte de la ligne 2 : le message d'etage quand c'est plein,
// sinon le message envoye depuis l'interface.
String ligne2() {
  if (completAffiche || zoneBPleine()) return faireDefiler(String(MESSAGE_COMPLET));
  return faireDefiler(messageAffiche);
}

void afficherPanneau() {
  if (!serveurOK) {
    // Pas de reponse du serveur : on compte nous-memes les places de la zone B
    int libresLocal = 0;
    for (int i = 0; i < NB_PLACES; i++) if (!occupee[i]) libresLocal++;
    if (libresLocal == 0) {
      lcd.setRGB(255, 90, 0);
      ecrireLigne(0, centrer("ZONE B COMPLETE"));
    } else {
      lcd.setRGB(0, 180, 0);
      ecrireLigne(0, "Places libres: " + String(libresLocal));
    }
    if (WiFi.status() != WL_CONNECTED) ecrireLigne(1, "Hors ligne:WiFi");
    else ecrireLigne(1, "Hors ligne:" + String(dernierCode));
    return;
  }
  if (completAffiche) {                            // les 6 places sont prises
    lcd.setRGB(255, 0, 0);                         // rouge
    ecrireLigne(0, centrer("COMPLET"));
  } else if (zoneBPleine()) {                      // seule la zone B est pleine
    lcd.setRGB(255, 140, 0);                       // orange
    ecrireLigne(0, centrer("ZONE B COMPLETE"));
  } else {
    lcd.setRGB(0, 180, 0);                         // vert : il reste de la place
    ecrireLigne(0, "Places libres: " + String(libresAffiches));
  }
  ecrireLigne(1, ligne2());
}

// ---------- Capteurs et LED ----------

long mesurerCm(int i) {
  digitalWrite(PIN_TRIG[i], LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG[i], HIGH);       // impulsion de 10 us = "envoie un ultrason"
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG[i], LOW);
  long duree = pulseIn(PIN_ECHO[i], HIGH, 30000);
  if (duree == 0) return 999;            // rien recu = rien devant le capteur
  return duree * 0.034 / 2;              // son = 0,034 cm/us, divise par 2 (aller-retour)
}

void majLeds(int i) {
  if (!LED_PRESENTES) return;            // pas encore de LED cablees : on ne touche a rien
  digitalWrite(PIN_LED_VERTE[i], occupee[i] ? LOW : HIGH);
  digitalWrite(PIN_LED_ROUGE[i], occupee[i] ? HIGH : LOW);
}

// ---------- Buzzer et LED Grove ----------

// Fait sonner le buzzer a une frequence donnee (en Hz) pendant une duree (en ms).
// tone() fait vibrer la broche tres vite : c'est cette vibration qui produit le son.
void bip(int frequence, int duree) {
  if (!BUZZER_PRESENT) return;
  tone(PIN_BUZZER, frequence);
  delay(duree);
  noTone(PIN_BUZZER);
}

// Les LED vertes Grove : allumee = la place est libre.
void majGroveLeds() {
  if (!GROVE_LED_PRESENTES) return;
  bool pleine = zoneBPleine();
  digitalWrite(PIN_LED_LIBRE,   pleine ? LOW : HIGH);
  digitalWrite(PIN_LED_COMPLET, pleine ? HIGH : LOW);
}

// Signal sonore quand la place i vient de changer d'etat.
void signalerChangement(int i) {
  if (!BUZZER_PRESENT) return;

  if (occupee[i]) {                       // une voiture vient de se garer
    if (i == 2) {                         // place B3 = PMR : signal different, plus insistant
      bip(2600, 100); delay(80);
      bip(2600, 100); delay(80);
      bip(2600, 100);
    } else {
      bip(1400, 120);                     // bip grave = occupation
    }
    if (zoneBPleine()) {                  // c'etait la derniere place libre
      delay(150);
      bip(900, 400);                      // alarme longue et grave = zone complete
    }
  } else {
    bip(2200, 100);                       // bip aigu et court = place liberee
  }
}

// ---------- Echanges avec le serveur ----------

void envoyerEtat(int i) {
  if (WiFi.status() != WL_CONNECTED) { aEnvoyer[i] = true; return; }
  HTTPClient http;
  http.begin(String(SERVEUR) + "/api/place");
  http.addHeader("Content-Type", "application/json");
  String corps = "{\"zone\":\"B\",\"place\":" + String(i + 1) + ",\"occupee\":" + (occupee[i] ? "true" : "false") + "}";
  int code = http.POST(corps);
  Serial.printf("Envoi place B%d (%s) -> code HTTP %d\n", i + 1, occupee[i] ? "occupee" : "libre", code);
  aEnvoyer[i] = (code != 200);
  http.end();
}

void recupererPanneau() {
  serveurOK = false;
  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(String(SERVEUR) + "/api/panneau");
    int code = http.GET();
    dernierCode = code;
    Serial.printf("Panneau -> code HTTP %d\n", code);
    if (code == 200) {
      String reponse = http.getString();
      String libres = extraire(reponse, "libres");
      if (libres.length() > 0) {
        libresAffiches = libres.toInt();
        completAffiche = (extraire(reponse, "complet") == "true");
        String nouveau = extraire(reponse, "message");
        if (nouveau != messageAffiche) {           // nouveau message : on repart du debut
          messageAffiche = nouveau;
          decalage = 0;
        }
        serveurOK = true;
      }
    }
    http.end();
  }
  afficherPanneau();
}

// ---------- Programme principal ----------

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < NB_PLACES; i++) {
    pinMode(PIN_TRIG[i], OUTPUT);
    pinMode(PIN_ECHO[i], INPUT);
    if (LED_PRESENTES) {
      pinMode(PIN_LED_VERTE[i], OUTPUT);
      pinMode(PIN_LED_ROUGE[i], OUTPUT);
    }
  }
  if (LED_PRESENTES) {
    pinMode(PIN_LED_BLEUE, OUTPUT);
    digitalWrite(PIN_LED_BLEUE, HIGH);   // place PMR signalee en bleu en permanence
  }
  if (BUZZER_PRESENT) pinMode(PIN_BUZZER, OUTPUT);
  if (GROVE_LED_PRESENTES) {
    pinMode(PIN_LED_LIBRE, OUTPUT);
    pinMode(PIN_LED_COMPLET, OUTPUT);
  }

  Wire.begin(21, 22);                    // I2C : SDA = GPIO 21, SCL = GPIO 22
  lcd.begin(16, 2);                      // 16 colonnes, 2 lignes
  lcd.setRGB(0, 0, 255);                 // bleu pendant le demarrage
  ecrireLigne(0, centrer("PARKING BTS"));
  ecrireLigne(1, centrer("Demarrage..."));
  bip(1800, 110); delay(90); bip(2400, 110);     // petite melodie de demarrage

  // On cherche le vrai nom du reseau : certains telephones ajoutent un espace
  // a la fin du nom. On compare sans les espaces et on prend le nom exact trouve.
  WiFi.mode(WIFI_STA);
  String ssidVoulu = String(WIFI_SSID);
  ssidVoulu.trim();
  String ssidExact = ssidVoulu;
  ecrireLigne(0, centrer("Recherche WiFi"));
  int nb = WiFi.scanNetworks();
  Serial.printf("%d reseaux visibles :\n", nb);
  for (int k = 0; k < nb; k++) {
    String nom = WiFi.SSID(k);
    Serial.println("  [" + nom + "]");
    String nomPropre = nom;
    nomPropre.trim();
    if (nomPropre == ssidVoulu) ssidExact = nom;
  }
  Serial.println("Connexion a [" + ssidExact + "]");
  WiFi.begin(ssidExact.c_str(), WIFI_MDP);
  Serial.print("Connexion WiFi");
  unsigned long debut = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - debut < 15000) {
    delay(500);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi OK : " + WiFi.localIP().toString());
    ecrireLigne(0, centrer("WiFi OK"));
    ecrireLigne(1, WiFi.localIP().toString());     // l'IP s'affiche 2 s, pratique pour depanner
  } else {
    Serial.printf("\nWiFi KO, statut %d. Reseaux visibles :\n", WiFi.status());
    int n = WiFi.scanNetworks();
    for (int k = 0; k < n; k++) Serial.println("  [" + WiFi.SSID(k) + "]");
    ecrireLigne(0, centrer("WiFi KO"));
    ecrireLigne(1, centrer("verifier SSID"));
  }
  delay(2000);

  for (int i = 0; i < NB_PLACES; i++) {
    occupee[i] = mesurerCm(i) < SEUIL_CM;
    compteur[i] = 0;
    majLeds(i);
    envoyerEtat(i);
    delay(50);
  }
  majGroveLeds();          // pas de bip ici : on ne veut pas d'alarme a chaque allumage
  recupererPanneau();
}

void loop() {
  for (int i = 0; i < NB_PLACES; i++) {
    bool vu = mesurerCm(i) < SEUIL_CM;
    if (vu != occupee[i]) {
      compteur[i]++;
      if (compteur[i] >= NB_CONFIRMATIONS) {   // changement confirme
        occupee[i] = vu;
        compteur[i] = 0;
        majLeds(i);
        majGroveLeds();
        signalerChangement(i);
        envoyerEtat(i);
        recupererPanneau();
      }
    } else {
      compteur[i] = 0;
    }
    if (aEnvoyer[i]) envoyerEtat(i);
    delay(60);
  }

  if (millis() - dernierDefilement > 400) {  // fait defiler le message long
    dernierDefilement = millis();
    if (serveurOK && ligne2().length() >= LARGEUR) {
      decalage++;
      ecrireLigne(1, ligne2());
    }
  }

  if (millis() - derniereMajPanneau > 2000) {
    derniereMajPanneau = millis();
    recupererPanneau();
  }
}
