/*
  TEST CAPTEURS SEULS
  Rien d autre : pas d ecran, pas de WiFi, pas de serveur.
  Affiche en continu la distance mesuree par les 3 capteurs.

  Ouvre le moniteur serie a 115200 et passe la main devant chacun.

  Lecture du resultat :
   - la valeur descend quand tu approches la main  -> le capteur MARCHE
   - la valeur reste bloquee sur 999               -> rien ne revient :
       soit Trig et Echo sont inverses,
       soit le capteur ne demarre pas en 3,3 V (il lui faut du 5 V)
   - la valeur saute n importe comment             -> mauvais contact
*/

const int NB = 3;
const int PIN_TRIG[NB] = {5, 18, 19};
const int PIN_ECHO[NB] = {34, 35, 32};
const char* NOM[NB]    = {"B1 (D5/D34)", "B2 (D18/D35)", "B3 (D19/D32)"};

long mesurerCm(int i) {
  digitalWrite(PIN_TRIG[i], LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG[i], HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG[i], LOW);
  long duree = pulseIn(PIN_ECHO[i], HIGH, 30000);
  if (duree == 0) return 999;          // aucun echo recu
  return duree * 0.034 / 2;
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  for (int i = 0; i < NB; i++) {
    pinMode(PIN_TRIG[i], OUTPUT);
    pinMode(PIN_ECHO[i], INPUT);
  }
  Serial.println("\n=== TEST DES 3 CAPTEURS ===");
  Serial.println("Passe la main devant chacun, un par un.\n");
}

void loop() {
  for (int i = 0; i < NB; i++) {
    long cm = mesurerCm(i);
    Serial.printf("%-14s : ", NOM[i]);
    if (cm >= 999) Serial.print("999  (aucun echo)");
    else {
      Serial.printf("%3ld cm  ", cm);
      int barres = cm > 60 ? 30 : cm / 2;        // petite barre visuelle
      for (int k = 0; k < barres; k++) Serial.print('#');
      if (cm < 15) Serial.print("   <<< PLACE OCCUPEE");
    }
    Serial.println();
    delay(60);
  }
  Serial.println("---");
  delay(400);
}
