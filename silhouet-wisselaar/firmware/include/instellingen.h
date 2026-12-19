// Persoonlijke instellingen — pas deze aan.
#pragma once

// ---- WiFi ---------------------------------------------------------------
// Laat leeg om alleen een eigen toegangspunt te starten ("Silhouet", 192.168.4.1).
#define WIFI_NAAM       ""
#define WIFI_WACHTWOORD ""
#define AP_NAAM         "Silhouet"
#define AP_WACHTWOORD   "silhouet123"   // minimaal 8 tekens
#define MDNS_NAAM       "silhouet"      // -> http://silhouet.local

// ---- Pinnen -------------------------------------------------------------
#if defined(CONFIG_IDF_TARGET_ESP32C3)
  // ESP32-C3 SuperMini (vermijd GPIO 2, 8, 9: opstartpinnen)
  #define PIN_STEP       3
  #define PIN_DIR        4
  #define PIN_ENABLE     5
  #define PIN_HAL_AS     6
  #define PIN_HAL_LAAG   7
#else
  // ESP32 DevKit
  #define PIN_STEP       25
  #define PIN_DIR        26
  #define PIN_ENABLE     27
  #define PIN_HAL_AS     32
  #define PIN_HAL_LAAG   33
#endif

// Draait de beeldhouwwerk de verkeerde kant op? Zet dit op true.
#define RICHTING_OMKEREN false

// ---- Beweging (in asomwentelingen per minuut) ---------------------------
#define SNELHEID_STANDAARD   6.0f    // rustig
#define SNELHEID_MAX        20.0f
#define SNELHEID_ZOEKEN      3.0f    // tijdens het zoeken naar de nulstand
#define VERSNELLING        250       // stappen/s² — laag = zacht op gang komen

// ---- Show ---------------------------------------------------------------
#define VASTHOUDEN_SEC      45       // hoe lang een silhouet blijft staan
#define CHAOS_KANS          50       // % kans op een omweg via een willekeurige stand

// ---- Nachtrust (vereist WiFi-internet voor de tijd) -----------------------
#define TIJDZONE    "CET-1CEST,M3.5.0,M10.5.0/3"   // Nederland/België
#define SLAAP_VAN   23   // uur (0-23); gelijk aan SLAAP_TOT = geen nachtrust
#define SLAAP_TOT    8
