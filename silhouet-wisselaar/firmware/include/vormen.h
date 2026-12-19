// GEGENEREERD door generator/ontwerp.py — niet met de hand aanpassen.
#pragma once

// Mechaniek
constexpr int    MOTOR_STAPPEN_PER_OMW = 3200;   // incl. microstappen
constexpr double ASWIEL_VERHOUDING     = 3.000000;    // 45T / 15T
constexpr double STAPPEN_PER_AS_OMW    = MOTOR_STAPPEN_PER_OMW * ASWIEL_VERHOUDING;

// Absolute positie via twee hallsensoren
// Onderste laag: 26/46 -> één magneetpuls per 1.769231 asomwentelingen.
constexpr double HAL_LAAG_PERIODE = 46.0 / 26.0;   // asomwentelingen
constexpr int    HAL_FASEN        = 13;       // verschillende fasen binnen het venster
constexpr double VENSTER_OMW      = 23.0;      // uniek herkenbaar bereik (asomwentelingen)
constexpr double VENSTER_MIN      = 0.50;
constexpr double VENSTER_MAX      = 20.73;

// Silhouetten: asstand (in asomwentelingen vanaf de montagestand)
constexpr int AANTAL_VORMEN = 3;
static const char* const VORM_NAMEN[AANTAL_VORMEN] = { "gezicht", "vaas", "golf" };
static const double VORM_PSI[AANTAL_VORMEN] = { 1.40669, 9.14947, 16.84743 };
