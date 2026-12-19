// Silhouet-wisselaar — besturing met één stappenmotor.
//
// Alle lagen hangen via vaste tandwielverhoudingen aan één as. De stand van de
// as ("psi", in asomwentelingen vanaf de montagestand) bepaalt dus exact hoe
// elke laag staat. Op bepaalde, door de generator berekende asstanden vormen
// de lagen samen een silhouet (vormen.h).
//
// Nulstand zoeken: één hallsensor ziet een magneet in het aswiel (1x per
// asomwenteling), een tweede ziet een magneet in de onderste laag (1x per
// laagomwenteling). Uit de afstand tussen die twee pulsen volgt welke van de
// mogelijke laagomwentelingen het is -> absolute positie, zonder eindschakelaar.

#include <Arduino.h>
#include <ESPmDNS.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <time.h>

#include "FastAccelStepper.h"
#include "instellingen.h"
#include "vormen.h"
#include "webpagina.h"

// ---------------------------------------------------------------------------
enum class Toestand { Rust, Zoeken, Onderweg, Vasthouden, Slaap, Fout };
enum class ZoekFase { VrijLaag, ZoekLaag, ZoekAs, Stoppen };

static const char* toestandNaam(Toestand t) {
  switch (t) {
    case Toestand::Rust: return "rust";
    case Toestand::Zoeken: return "zoeken";
    case Toestand::Onderweg: return "onderweg";
    case Toestand::Vasthouden: return "vasthouden";
    case Toestand::Slaap: return "slaap";
    case Toestand::Fout: return "fout";
  }
  return "?";
}

struct Hal {
  uint8_t pin;
  uint8_t teller = 0;
  bool actief = false;
  bool flank = false;  // werd deze ronde actief
  explicit Hal(uint8_t p) : pin(p) {}
  void lees() {
    bool ruw = digitalRead(pin) == LOW;  // A3144 trekt laag bij een zuidpool
    bool was = actief;
    if (ruw) {
      if (teller < 3) teller++;
    } else {
      teller = 0;
    }
    actief = teller >= 3;
    flank = actief && !was;
  }
};

// ---------------------------------------------------------------------------
static FastAccelStepperEngine engine;
static FastAccelStepper* motor = nullptr;
static Preferences opslag;
static WebServer server(80);
static Hal halAs(PIN_HAL_AS);
static Hal halLaag(PIN_HAL_LAAG);

static Toestand toestand = Toestand::Rust;
static ZoekFase zoekFase = ZoekFase::VrijLaag;
static bool kalibratieRun = false;
static int32_t zoekStart = 0, posLaag = 0, posAs = 0, vrijVanaf = 0;

static bool kalOk = false;
static int32_t kalLaag = 0, kalAs = 0;
static bool positieBekend = false;

static bool showAan = true;
static float snelheidRpm = SNELHEID_STANDAARD;
static int huidigeVorm = -1;      // -1 = geen silhouet / chaos
static int volgendeVorm = -1;     // na een chaos-omweg
static uint32_t vasthoudenTot = 0;
static String foutTekst;

static const double S = STAPPEN_PER_AS_OMW;
static const double T = HAL_LAAG_PERIODE * STAPPEN_PER_AS_OMW;

// ---------------------------------------------------------------------------
static int32_t psiNaarStap(double psi) { return (int32_t)lround(psi * S); }
static double stapNaarPsi(int32_t s) { return s / S; }
static uint32_t rpmNaarHz(float rpm) { return (uint32_t)max(1.0, rpm / 60.0 * S); }

static int32_t minStap() { return psiNaarStap(VENSTER_MIN); }
static int32_t maxStap() {
  int32_t m = psiNaarStap(VENSTER_MAX);
  if (kalOk) {
    // elke magneetfase mag maar één keer in het venster voorkomen
    int32_t uniek = kalLaag + (int32_t)(HAL_FASEN * T) - psiNaarStap(0.3);
    m = min(m, uniek);
  }
  return m;
}
static int32_t begrens(int32_t s) {
  if (!kalOk) return s;  // vóór kalibratie vrij bijdraaien
  return constrain(s, minStap(), maxStap());
}

static void bewaarInstellingen() {
  opslag.putBool("show", showAan);
  opslag.putFloat("rpm", snelheidRpm);
}

static void zetFout(const String& t) {
  foutTekst = t;
  toestand = Toestand::Fout;
  motor->forceStop();
  Serial.println("FOUT: " + t);
}

static void beweegNaar(int32_t doel, float rpm) {
  motor->enableOutputs();  // kan uit staan na de nachtrust
  motor->setSpeedInHz(rpmNaarHz(rpm));
  motor->setAcceleration(VERSNELLING);
  motor->moveTo(begrens(doel));
  toestand = Toestand::Onderweg;
}

static void gaNaarVorm(int i) {
  if (i < 0 || i >= AANTAL_VORMEN) return;
  volgendeVorm = -1;
  huidigeVorm = -1;
  beweegNaar(psiNaarStap(VORM_PSI[i]), snelheidRpm);
  volgendeVorm = i;
}

static void gaNaarChaos() {
  // willekeurige stand, maar minstens 3 asomwentelingen van hier (anders weinig chaos)
  int32_t nu = motor->getCurrentPosition();
  int32_t doel = nu;
  for (int poging = 0; poging < 20 && labs(doel - nu) < psiNaarStap(3.0); poging++) {
    doel = minStap() + (int32_t)(random(0, 10000) / 10000.0 * (maxStap() - minStap()));
  }
  huidigeVorm = -1;
  volgendeVorm = -1;
  beweegNaar(doel, snelheidRpm);
}

// ---------------------------------------------------------------------------
// Nulstand zoeken / kalibreren
// ---------------------------------------------------------------------------
static void startZoeken(bool kalibreren) {
  kalibratieRun = kalibreren;
  foutTekst = "";
  motor->enableOutputs();
  if (kalibreren) {
    // Aanname: de lagen staan in de montagestand (alle streepjes naar voren).
    motor->forceStopAndNewPosition(0);
  }
  motor->setSpeedInHz(rpmNaarHz(SNELHEID_ZOEKEN));
  motor->setAcceleration(VERSNELLING * 2);
  zoekStart = motor->getCurrentPosition();
  if (halLaag.actief) {
    zoekFase = ZoekFase::VrijLaag;
    vrijVanaf = INT32_MIN;
    motor->runForward();
  } else {
    zoekFase = ZoekFase::ZoekLaag;
    motor->runBackward();
  }
  toestand = Toestand::Zoeken;
  huidigeVorm = -1;
  volgendeVorm = -1;
  Serial.println(kalibreren ? "Kalibreren..." : "Nulstand zoeken...");
}

static void zoekStap() {
  int32_t pos = motor->getCurrentPosition();
  switch (zoekFase) {
    case ZoekFase::VrijLaag:
      if (!halLaag.actief && vrijVanaf == INT32_MIN) vrijVanaf = pos;
      if (vrijVanaf != INT32_MIN && pos - vrijVanaf > psiNaarStap(0.1)) {
        zoekStart = pos;
        zoekFase = ZoekFase::ZoekLaag;
        motor->runBackward();
      }
      if (pos - zoekStart > (int32_t)(T + S)) zetFout("Magneet onderste laag blijft actief");
      break;
    case ZoekFase::ZoekLaag:
      if (halLaag.flank) {
        posLaag = pos;
        zoekFase = ZoekFase::ZoekAs;
      } else if (zoekStart - pos > (int32_t)(T + 0.5 * S)) {
        zetFout("Magneet in onderste laag niet gevonden (sensor/magneet controleren)");
      }
      break;
    case ZoekFase::ZoekAs:
      if (halAs.flank) {
        posAs = pos;
        motor->stopMove();
        zoekFase = ZoekFase::Stoppen;
      } else if (posLaag - pos > (int32_t)(1.3 * S)) {
        zetFout("Magneet in aswiel niet gevonden (sensor/magneet controleren)");
      }
      break;
    case ZoekFase::Stoppen:
      if (motor->isRunning()) break;
      if (kalibratieRun) {
        kalLaag = posLaag;
        kalAs = posAs;
        kalOk = true;
        opslag.putInt("kalLaag", kalLaag);
        opslag.putInt("kalAs", kalAs);
        opslag.putBool("kalOk", true);
        Serial.printf("Gekalibreerd: laagpuls %ld, aspuls %ld\n", (long)kalLaag, (long)kalAs);
      } else {
        // Welke laagpuls was dit? Vergelijk de gemeten afstand met alle verwachte.
        double gemeten = posLaag - posAs;
        int beste = -1;
        double besteAfw = 1e9;
        for (int k = 0; k < HAL_FASEN; k++) {
          double ev = kalLaag + k * T;
          double dk = fmod(ev - kalAs, S);
          if (dk < 0) dk += S;
          double afw = fmod(gemeten - dk + 1.5 * S, S) - 0.5 * S;
          if (fabs(afw) < besteAfw) {
            besteAfw = fabs(afw);
            beste = k;
          }
        }
        double tolerantie = 0.4 * S / HAL_FASEN;
        if (beste < 0 || besteAfw > tolerantie) {
          zetFout("Positie niet eenduidig (afwijking " + String(besteAfw / S * 360, 1) +
                  "°). Opnieuw kalibreren?");
          return;
        }
        // Aspulsen liggen exact op kalAs + n*S; rond af naar de dichtstbijzijnde
        // (voorkomt een fout van één omwenteling als laag- en aspuls vlak bij elkaar liggen).
        double ruw = kalLaag + beste * T - gemeten;
        int32_t absAs = kalAs + (int32_t)lround((ruw - kalAs) / S) * (int32_t)S;
        int32_t nu = motor->getCurrentPosition();
        motor->setCurrentPosition(absAs + (nu - posAs));
        Serial.printf("Nulstand gevonden: puls %d, afwijking %.1f°, psi = %.3f\n", beste,
                      besteAfw / S * 360, stapNaarPsi(motor->getCurrentPosition()));
      }
      positieBekend = true;
      toestand = Toestand::Rust;
      if (!showAan) gaNaarVorm(0);
      break;
  }
}

// ---------------------------------------------------------------------------
// Nachtrust
// ---------------------------------------------------------------------------
static bool isSlaaptijd() {
  if (SLAAP_VAN == SLAAP_TOT) return false;
  struct tm t;
  if (!getLocalTime(&t, 0)) return false;  // tijd onbekend -> gewoon doorgaan
  int u = t.tm_hour;
  return SLAAP_VAN < SLAAP_TOT ? (u >= SLAAP_VAN && u < SLAAP_TOT)
                               : (u >= SLAAP_VAN || u < SLAAP_TOT);
}

// ---------------------------------------------------------------------------
// Hoofdlogica
// ---------------------------------------------------------------------------
static bool naarBedVorm = false;

static void regel() {
  halAs.lees();
  halLaag.lees();

  switch (toestand) {
    case Toestand::Zoeken:
      zoekStap();
      break;

    case Toestand::Onderweg:
      if (motor->isRunning()) break;
      if (naarBedVorm) {
        naarBedVorm = false;
        huidigeVorm = 0;
        motor->disableOutputs();
        toestand = Toestand::Slaap;
        Serial.println("Slaap");
        break;
      }
      if (volgendeVorm >= 0 && motor->getCurrentPosition() == begrens(psiNaarStap(VORM_PSI[volgendeVorm]))) {
        huidigeVorm = volgendeVorm;
        volgendeVorm = -1;
        vasthoudenTot = millis() + VASTHOUDEN_SEC * 1000UL;
        toestand = showAan ? Toestand::Vasthouden : Toestand::Rust;
      } else if (volgendeVorm >= 0) {
        gaNaarVorm(volgendeVorm);  // na een chaos-omweg
      } else {
        toestand = Toestand::Rust;
      }
      break;

    case Toestand::Vasthouden:
      if ((int32_t)(millis() - vasthoudenTot) >= 0) toestand = Toestand::Rust;
      break;

    case Toestand::Rust:
      if (!positieBekend) break;
      if (isSlaaptijd()) {
        naarBedVorm = true;
        volgendeVorm = -1;
        beweegNaar(psiNaarStap(VORM_PSI[0]), snelheidRpm);
        break;
      }
      if (showAan) {
        int v;
        do { v = random(0, AANTAL_VORMEN); } while (AANTAL_VORMEN > 1 && v == huidigeVorm);
        // Bij één vorm (of dezelfde als nu) altijd via de chaos, anders gebeurt er niets.
        if (random(0, 100) < CHAOS_KANS || v == huidigeVorm) {
          gaNaarChaos();
          volgendeVorm = v;
        } else {
          gaNaarVorm(v);
        }
      }
      break;

    case Toestand::Slaap:
      if (!isSlaaptijd()) {
        Serial.println("Wakker: nulstand opnieuw zoeken");
        startZoeken(false);  // iemand kan 's nachts aan de lagen hebben gedraaid
      }
      break;

    case Toestand::Fout:
      break;
  }
}

// ---------------------------------------------------------------------------
// Web en serieel
// ---------------------------------------------------------------------------
static bool bezig() { return toestand == Toestand::Zoeken; }

static String statusJson() {
  String j = "{";
  j += "\"toestand\":\"" + String(toestandNaam(toestand)) + "\",";
  j += "\"psi\":" + String(stapNaarPsi(motor->getCurrentPosition()), 3) + ",";
  j += "\"vorm\":" + String(huidigeVorm) + ",";
  j += "\"doel\":" + String(volgendeVorm) + ",";
  j += "\"show\":" + String(showAan ? "true" : "false") + ",";
  j += "\"rpm\":" + String(snelheidRpm, 1) + ",";
  j += "\"rpmMax\":" + String(SNELHEID_MAX, 1) + ",";
  j += "\"gekalibreerd\":" + String(kalOk ? "true" : "false") + ",";
  j += "\"positieBekend\":" + String(positieBekend ? "true" : "false") + ",";
  j += "\"venster\":[" + String(stapNaarPsi(minStap()), 2) + "," + String(stapNaarPsi(maxStap()), 2) + "],";
  j += "\"fout\":\"" + foutTekst + "\",";
  struct tm t;
  char buf[8] = "--:--";
  if (getLocalTime(&t, 0)) strftime(buf, sizeof(buf), "%H:%M", &t);
  j += "\"tijd\":\"" + String(buf) + "\",";
  j += "\"vormen\":[";
  for (int i = 0; i < AANTAL_VORMEN; i++) {
    if (i) j += ",";
    j += "{\"naam\":\"" + String(VORM_NAMEN[i]) + "\",\"psi\":" + String(VORM_PSI[i], 3) + "}";
  }
  j += "]}";
  return j;
}

static void antwoord() { server.send(200, "application/json", statusJson()); }

static void setupWeb() {
  server.on("/", [] { server.send_P(200, "text/html", WEBPAGINA); });
  server.on("/api/status", antwoord);
  server.on("/api/vorm", [] {
    if (!bezig() && positieBekend && toestand != Toestand::Fout) {
      showAan = false;
      bewaarInstellingen();
      gaNaarVorm(server.arg("i").toInt());
    }
    antwoord();
  });
  server.on("/api/chaos", [] {
    if (!bezig() && positieBekend && toestand != Toestand::Fout) {
      showAan = false;
      bewaarInstellingen();
      gaNaarChaos();
    }
    antwoord();
  });
  server.on("/api/show", [] {
    showAan = server.arg("aan") == "1";
    bewaarInstellingen();
    antwoord();
  });
  server.on("/api/snelheid", [] {
    snelheidRpm = constrain(server.arg("rpm").toFloat(), 0.5f, SNELHEID_MAX);
    bewaarInstellingen();
    if (toestand == Toestand::Onderweg) {
      motor->setSpeedInHz(rpmNaarHz(snelheidRpm));
      motor->applySpeedAcceleration();
    }
    antwoord();
  });
  server.on("/api/stap", [] {  // fijn bijdraaien (asomwentelingen)
    if (!bezig() && toestand != Toestand::Onderweg) {
      showAan = false;
      huidigeVorm = -1;
      volgendeVorm = -1;
      motor->enableOutputs();
      beweegNaar(motor->getCurrentPosition() + psiNaarStap(server.arg("omw").toFloat()), 2.0f);
    }
    antwoord();
  });
  server.on("/api/zoek", [] {
    if (kalOk && !bezig()) startZoeken(false);
    antwoord();
  });
  server.on("/api/kalibreer", [] {
    if (!bezig() && server.arg("zeker") == "ja") startZoeken(true);
    antwoord();
  });
  server.on("/api/stop", [] {
    motor->stopMove();
    showAan = false;
    volgendeVorm = -1;
    bewaarInstellingen();
    if (toestand != Toestand::Zoeken && toestand != Toestand::Fout) toestand = Toestand::Rust;
    antwoord();
  });
  server.onNotFound([] { server.send(404, "text/plain", "Niet gevonden"); });
  server.begin();
}

static void serieel() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c >= '0' && c <= '9' && !bezig() && positieBekend) {
    showAan = false;
    gaNaarVorm(c - '0');
  } else if (c == 'h') {
    if (kalOk) startZoeken(false);
  } else if (c == 'K') {
    startZoeken(true);
  } else if (c == 's') {
    showAan = !showAan;
  } else if (c == '?') {
    Serial.println(statusJson());
  } else if (c == 'x') {
    motor->stopMove();
    showAan = false;
  }
}

static void setupWifi() {
  WiFi.setHostname(MDNS_NAAM);
  bool verbonden = false;
  if (strlen(WIFI_NAAM) > 0) {
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_NAAM, WIFI_WACHTWOORD);
    uint32_t t0 = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) delay(200);
    verbonden = WiFi.status() == WL_CONNECTED;
  }
  if (verbonden) {
    Serial.print("WiFi verbonden: http://");
    Serial.println(WiFi.localIP());
    configTzTime(TIJDZONE, "pool.ntp.org", "time.google.com");
  } else {
    WiFi.mode(WIFI_AP);
    WiFi.softAP(AP_NAAM, AP_WACHTWOORD);
    Serial.print("Eigen netwerk '" AP_NAAM "': http://");
    Serial.println(WiFi.softAPIP());
  }
  if (MDNS.begin(MDNS_NAAM)) MDNS.addService("http", "tcp", 80);
}

// ---------------------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\nSilhouet-wisselaar");
  pinMode(PIN_HAL_AS, INPUT_PULLUP);
  pinMode(PIN_HAL_LAAG, INPUT_PULLUP);
  randomSeed(esp_random());

  engine.init();
  motor = engine.stepperConnectToPin(PIN_STEP);
  if (!motor) {
    Serial.println("Stappenmotor kon niet worden gekoppeld");
    while (true) delay(1000);
  }
  motor->setDirectionPin(PIN_DIR, !RICHTING_OMKEREN);
  motor->setEnablePin(PIN_ENABLE, true);  // TMC2209: EN laag = aan
  motor->setAutoEnable(false);
  motor->enableOutputs();
  motor->setSpeedInHz(rpmNaarHz(SNELHEID_STANDAARD));
  motor->setAcceleration(VERSNELLING);
  motor->setCurrentPosition(0);

  opslag.begin("silhouet", false);
  kalOk = opslag.getBool("kalOk", false);
  kalLaag = opslag.getInt("kalLaag", 0);
  kalAs = opslag.getInt("kalAs", 0);
  showAan = opslag.getBool("show", true);
  snelheidRpm = opslag.getFloat("rpm", SNELHEID_STANDAARD);

  setupWifi();
  setupWeb();

  // sensoren een paar keer lezen zodat de ontdendering klopt
  for (int i = 0; i < 5; i++) {
    halAs.lees();
    halLaag.lees();
    delay(2);
  }

  if (kalOk) {
    startZoeken(false);
  } else {
    // Eerste start na montage: de lagen staan nog in de montagestand (psi = 0).
    positieBekend = false;
    showAan = false;
    foutTekst = "Nog niet gekalibreerd. Controleer dat alle streepjes naar voren wijzen en kies 'Kalibreren'.";
    Serial.println(foutTekst);
  }
}

void loop() {
  regel();
  server.handleClient();
  serieel();
  delay(1);
}
