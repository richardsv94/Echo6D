# Silhouet-wisselaar

Een kinetisch object van 14 lasergesneden houten lagen op één verticale as. Eén stappenmotor in de voet laat alle lagen tegelijk draaien, maar elke laag met een **eigen, vaste snelheid**. Meestal ziet het object eruit als een chaotische stapel scherven. Op drie momenten in de cyclus vallen alle lagen precies goed. Van voren gezien (of als schaduw op de muur) verschijnt dan opeens een **vaas**, een **gezicht** of een **golf**.

![Silhouetten](preview/silhouetten.png)

Tussen de silhouetten in:

![Onderweg](preview/onderweg.png)

Animatie: [`preview/animatie.gif`](preview/animatie.gif)

> **Status van dit ontwerp:** de tandwielen zijn in software gecontroleerd (geen overlap, ca. 0,17 mm speling), de silhouetten kloppen in de berekening tot op 0,0 mm en de firmware compileert voor ESP32 en ESP32-C3 (Arduino-ESP32 2.0.9, FastAccelStepper 0.33). Het is nog **niet fysiek gebouwd**. Snij daarom eerst de testset en bouw de voet met 2–3 lagen als proef, voordat je alles snijdt.

---

## 1. Zo werkt het

### Eén motor, veertien snelheden

In het midden zit een draaiende as (M8-draadstang) met daarop een kolom van 14 kleine tandwielen: de **zonnen**. Om die as staan drie **vaste** stalen staven. Op elke staaf zit per laag een tandwiel dat vrij kan draaien: de **planeten**. Elke houten laag heeft in het midden een **binnenvertanding** (tandkrans) die om de drie planeten grijpt.

![Mechaniek](preview/mechaniek.png)

Als de as draait, draaien de planeten op hun plek en nemen ze de laag mee. De laag draait langzamer dan de as en in tegengestelde richting:

```
laagsnelheid = zon-tanden / kranstanden   (bijv. 26/46 = 0,565)
```

Zon + planeet heeft op elk niveau samen 36 tanden. Daardoor kunnen de staven voor alle lagen op dezelfde plek (27 mm uit het midden) staan. Door per laag een andere planeet te kiezen (10 tot 23 tanden) krijgt elke laag een andere verhouding, van 0,565 tot 0,220. Het is één planetair stelsel per laag, allemaal aangedreven door dezelfde as.

### Waarom er toch vormen ontstaan

De stand van de as (`psi`, in omwentelingen vanaf de montagestand) bepaalt dus exact hoe elke laag staat. De generator kiest drie asstanden en rekent voor elke laag uit hoe die dan gedraaid staat. Daarna bepaalt hij de **vorm** van de laag zó, dat zijn linker- en rechterrand op die drie momenten precies het gevraagde silhouet raken.

Dat lukt met een slim trucje. Elk silhouet geeft per laag twee eisen: "op dít moment moet de rand links X mm en rechts Y mm uitsteken". Elke eis is een rechte lijn die de laag moet raken maar niet mag overschrijden. De grootste vorm die aan alle zes eisen voldoet, is de **doorsnede van zes halfvlakken**: een onregelmatige zeshoek. Die raakt elke lijn exact, tenzij dat meetkundig onmogelijk is. De generator zoekt de asstanden en de volgorde van de lagen waarbij alles klopt. Met 3 silhouetten lukt dat met 0,0 mm afwijking.

### Absolute positie zonder eindschakelaar

Het patroon herhaalt zich praktisch nooit, dus de ESP32 moet na het aanzetten weten welke omwenteling het is. Daarvoor zijn er twee hallsensoren met magneetjes:

- één ziet het **aswiel**: 1 puls per asomwenteling;
- één ziet de **onderste laag** (26/46): 1 puls per 1,77 asomwentelingen.

De afstand tussen een laagpuls en de eerstvolgende aspuls is voor elk van de 13 laagomwentelingen anders (stappen van 27,7°). Na maximaal ~3 asomwentelingen zoeken weet de besturing dus precies waar alles staat, binnen een werkvenster van 0,5 tot 20,7 asomwentelingen. Een simulatie met 2° meetruis (veel meer dan een hallsensor in de praktijk geeft) gaf in 20.000 pogingen geen enkele fout.

---

## 2. Afmetingen

| | |
|---|---|
| Hoogte | ca. 20 cm (voet 5,7 cm + lagen 12,6 cm + kap) |
| Breedte | maximaal ca. 26 cm (verschilt per silhouet) |
| Voet | Ø 19 cm |
| Lagen | 14 stuks, elk 2 × 3 mm hout + 3 mm 'hals' (zichtbare spleet) |
| Tandwielen | module 1,5, uit 3 mm hout |
| Snelheid | standaard 6 asomwentelingen/min; een silhouetwissel duurt 1–3 min |

---

## 3. Boodschappenlijst

Prijzen zijn indicatief (Nederlandse webshops / AliExpress).

| Onderdeel | Aantal | ca. € |
|---|---|---|
| Populieren- of berkenmultiplex 3 mm, 300 × 300 mm (zie `onderdelen.md` voor het exacte aantal) | ±26 platen | 40–65 |
| NEMA17 "pancake"-stappenmotor (20–25 mm dik, as 5 mm met afplatting, **as max. 20 mm lang**) | 1 | 10–15 |
| TMC2209-stappendriver (module, bijv. BTT of FYSETC) | 1 | 5–8 |
| ESP32 DevKit **of** ESP32-C3 SuperMini | 1 | 4–8 |
| A3144-hallsensor (TO-92) | 2 | 1 |
| Neodymium-magneet 6 × 2 mm | 2 | 2 |
| 608ZZ-kogellager (22 × 8 × 7 mm) | 2 | 2 |
| M8-draadstang (ca. 175 mm nodig) + 3 moeren + 3 sluitringen | 1 | 3 |
| Stalen staaf Ø 4 mm (zilverstaal of RVS), 3 × 141 mm | 1 m | 4 |
| M3-afstandsbus 12 mm **M/F** (buitendraad aan één kant) + M3-moeren + M3×6 bouten | 4 | 3 |
| Stappenmotor-voeding 12 V / 2 A + inbouw-DC-bus 5,5 × 2,1 mm | 1 | 9 |
| Step-down-converter naar 5 V (MP1584 of mini-360) | 1 | 2 |
| Elco 100 µF / 25 V, 2× weerstand 10 kΩ, gaatjesprint, draad | – | 3 |
| Houtschroefjes 3 × 16 mm (bodemplaat) + 3 vilten dopjes | 3 | 1 |
| Houtlijm, 2-componentenlijm (epoxy), kaarsvet of droog PTFE-smeermiddel | – | 8 |
| **Totaal** | | **ca. 100–135** |

Gereedschap: schuifmaat (belangrijk), ijzerzaag of slijptol (draadstang en staven), soldeerbout, multimeter (voor de Vref van de driver).

---

## 4. Wat er in deze map zit

```
silhouet-wisselaar/
├── README.md                 dit document
├── onderdelen.md             gegenereerd: per laag tanden, asstanden, alle onderdelen
├── generator/
│   ├── ontwerp.py            maakt snijbestanden, previews en firmware-instellingen
│   ├── geometrie.py          tandwielen, laagvormen, graveerletters
│   ├── silhouetten.json      HIER pas je de silhouetten aan
│   ├── hoofd.py              3D-model van het Kafka-hoofd (en STL-inlezer)
│   └── hoofd_ontwerp.py      maakt de variant kafka-hoofd/
├── kafka-hoofd/              tweede ontwerp: draaiend hoofd, zie kafka-hoofd/README.md
├── snijbestanden/
│   ├── testset.svg           EERST snijden: pastest, kerfblok, één tandwielset
│   └── plaat_01..NN.svg      alle onderdelen, genest op 300 × 300 mm
├── preview/                  plaatjes en animatie
└── firmware/                 PlatformIO-project voor de ESP32
    ├── platformio.ini
    ├── include/instellingen.h   WiFi, pinnen, snelheden, nachtrust
    ├── include/vormen.h         kiest het ontwerp (silhouet of kafka)
    ├── include/vormen_silhouet.h  gegenereerd: asstanden van de silhouetten
    ├── include/vormen_kafka.h     gegenereerd door hoofd_ontwerp.py
    ├── include/webpagina.h      bedieningspagina
    └── src/main.cpp
```

**Kleuren in de SVG's:** rood = snijden, blauw = graveren/scoren (nummers en uitlijnstreepjes).

---

## 5. Laser: eerst testen

De xTool M1 (diodelaser) snijdt 3 mm populier of berken goed. Begin met de materiaalinstellingen van xTool Creative Space en snij eerst `testset.svg`:

1. **Kerfblok 50 × 20 mm**: meet het blok. Is het bijvoorbeeld 49,8 mm, dan is de snijbreedte 0,2 mm. Zet `KERF = 0.20` in `ontwerp.py` en genereer opnieuw. Standaard staat er 0,10.
2. **Pastest**: probeer welk gat strak om het lager, de draadstang, de staaf en de magneet past. Pas zo nodig `LAGER_GAT`, `AS_GAT`, `STAAF_GAT` en `MAGNEET_GAT` aan.
3. **Testbord + tandkrans + zon + 3 planeten**: steek een M8-bout door het midden en drie stukjes staaf of M4-bouten door de buitenste gaten. Leg de zon, de planeten en de krans erop en draai met de hand. Het moet soepel lopen met een klein beetje speling. Loopt het stroef, verhoog dan `KERF`. Zit er veel speling op, verlaag hem.
4. **Meet je plaatdikte.** Is die bijvoorbeeld 2,8 mm, zet dan `PLAAT = 2.8`. Snij planeten en lagen uit **dezelfde partij** platen, zodat de hoogtes gelijk oplopen.

Richtwaarden M1 10 W op 3 mm populier: snijden 100 % vermogen, 6–10 mm/s, 1–2 passes. Graveren/scoren: 15–25 % vermogen, 100 mm/s. Gebruik air assist als je die hebt. Controleer na elke plaat of alles los is voordat je hem verwijdert.

---

## 6. Elektronica

```
 12 V adapter ──┬── TMC2209  VM  (+ elco 100 µF tussen VM en GND, dichtbij!)
                └── step-down ── 5 V ──┬── ESP32 5V/VIN
                                        ├── A3144 #1 VCC  (aswiel)
                                        └── A3144 #2 VCC  (onderste laag)
 ESP32 3V3 ──── TMC2209 VIO, MS1, MS2   (MS1 + MS2 hoog = 1/16 microstap)
 GND overal met elkaar verbonden
```

| Signaal | ESP32 DevKit | ESP32-C3 SuperMini |
|---|---|---|
| TMC2209 STEP | GPIO 25 | GPIO 3 |
| TMC2209 DIR | GPIO 26 | GPIO 4 |
| TMC2209 EN | GPIO 27 | GPIO 5 |
| Hall aswiel (OUT) | GPIO 32 | GPIO 6 |
| Hall onderste laag (OUT) | GPIO 33 | GPIO 7 |

- **A3144**: het uitgangssignaal is een open collector. Zet een **10 kΩ pull-up naar 3,3 V** (niet naar 5 V!) op elke OUT-lijn. De sensor reageert op de **zuidpool**: test met de multimeter welke kant van de magneet naar de sensor moet wijzen.
- **TMC2209 Vref**: stel de motorstroom in op ongeveer 60–70 % van de nominale stroom van je motor. Bij de meeste modules (BTT/FYSETC) is I_rms ≈ Vref × 0,71. Controleer dit in de documentatie van jouw module. Zonder UART-aansluiting werkt de TMC2209 standaard in de stille *StealthChop*-modus, precies wat je wilt.
- Motorspoelen: A1/A2 en B1/B2 (zoek de paren met de multimeter; een paar heeft een paar ohm weerstand).

---

## 7. Bouwen

### 7.1 Voet

1. **Montageplaat**: lijm plaat 1 (boven, met "VOOR"-pijl), 2 en 3 (onder) op elkaar. Gebruik de staaf- en asgaten om ze uit te lijnen (steek er even stukjes staaf en de draadstang door).
2. Druk het **608-lager** van onderen in de pocket (plaat 2+3). Het steekt 1 mm onder de plaat uit.
3. Lijm de drie **stalen staven** (141 mm) van boven in de staafgaten, haaks. Gebruik 2K-lijm en laat ze aan de onderkant gelijk eindigen met plaat 3.
4. **Hallsensor onderste laag**: lijm de sensor in het rechthoekige gat in de bovenplaat (links, op 180°), met de platte kant naar boven en gelijk met het oppervlak. De pootjes gaan door het gaatje naar beneden.
5. **Hallsensor aswiel**: lijm de sensor in de sleuf aan de onderkant van plaat 3, met het gevoelige vlak naar beneden. De draadjes lopen via de sleuf naar buiten.
6. **Motor**: leg vóór het lijmen van de montageplaat (stap 1) een M3-moer in elk van de 4 zeskantgaten van plaat 2. Draai daarna de 4 afstandsbussen (12 mm, M/F) van onderen door plaat 3 in die moeren. De bovenkant van de plaat blijft zo helemaal vlak: daar draaien de onderste laag en de planeten. Schuif het **rondsel** (2 lagen, op elkaar gelijmd) op de motoras zodat het op dezelfde hoogte zit als het aswiel. Schroef daarna de motor met M3×6 tegen de bussen. **De motoras mag niet boven de plaat uitsteken**; kort hem zo nodig in.
7. **Voetstroken**: buig de drie stroken met het levend scharnier voorzichtig rond. Licht bevochtigen of even warm maken helpt. Lijm ze rond de rand van plaat 3, tegen de onderkant van plaat 2. Strook 1 (met het gat voor de DC-bus) komt aan de **achterkant**. Lijm onderin de **randbogen** in twee lagen, verspringend als metselwerk; daarin schroeft de bodemplaat.
8. Bouw de elektronica op de bodemplaat of tegen de wand en monteer de DC-bus.

### 7.2 As en zonnekolom

1. Zaag de M8-draadstang op ca. 175 mm. Je kort hem na de montage bovenaan in.
2. Steek de draadstang **van boven** door het lager, zodat er ca. 25 mm onder de montageplaat uitsteekt.
3. Onder de plaat, van boven naar beneden: **sluitring** (tegen de binnenring van het lager), **aswiel** (2 lagen; de laag met het magneetgat boven), **moer**. Lijm het aswiel met 2K-lijm op de draadstang, op dezelfde hoogte als het rondsel. Lijm de magneet in het gat met de zuidpool naar boven, richting sensor.
4. Boven de plaat: leg de **vulschijf R6** in het gat van plaat 1 op de binnenring van het lager.
5. Bouw de **zonnekolom** daarop, van onder naar boven per laag: *zon, vulschijf R10, vulschijf R10*. De volgorde van de zonnen staat in `onderdelen.md` (laag 01 onderaan). Lijm alles met 2K-lijm aan elkaar en aan de draadstang. **Alle graveerstreepjes op de zonnen moeten op één lijn staan en naar rechts (+x) wijzen.** Gebruik een liniaal. De kolom en het aswiel klemmen samen de binnenring van het lager in, zodat de as niet op en neer kan.
6. Laat uitharden. De kolom moet recht en zonder slingeren draaien.

### 7.3 Lagen stapelen (in de montagestand)

Elke laag bestaat uit **1 tandkrans** (met nummer) en **2 zichtbare lagen**. Lijm die drie op elkaar: tandkrans onder, de zichtbare laag met nummer bovenop. Gebruik de **voorkant-streepjes** om ze gelijk te leggen.

De motor moet stilstaan. Zet hem onder spanning zodat hij zijn houdkoppel heeft, of klem de as. De streepjes van de zonnen wijzen naar rechts.

Per laag, van 01 (onder) naar 14 (boven):
1. Schuif op elke staaf een **planeet** van deze laag. Planeten op de grond (laag 01) liggen direct op de montageplaat.
2. Draai de planeten met de hand tot ze in de zon grijpen.
3. Laat de laag over de planeten zakken, met het **voorkant-streepje naar voren** (naar de VOOR-pijl). De krans valt precies over de drie planeten. Gaat het niet: draai de planeten een tand, niet de laag.
4. Schuif op elke staaf **2 afstandsringen** (die vullen de hoogte van de 2 zichtbare lagen).
5. Volgende laag.

Laag 01 krijgt eerst de **magneet** in het gat aan de onderkant van de tandkrans (zuidpool naar beneden).

Daarna: **topkap** (2 lagen gelijmd, lager erin gedrukt) over de staven en de draadstang. Zet het geheel vast met een moer bovenop. Lijm de topkap op de staven.

> **Smering**: wrijf de onderkant van elke tandkrans en de tanden in met kaarsvet of droog PTFE-smeermiddel. Hout op hout loopt zo verrassend licht.

### 7.4 Eerste keer aanzetten

1. Vul `firmware/include/instellingen.h` in (WiFi-naam en -wachtwoord).
2. Upload: `cd firmware && pio run -e esp32dev -t upload` (of `-e esp32c3`). Voor het Kafka-hoofd: `-e esp32dev-kafka` / `-e esp32c3-kafka`.
3. Open `http://silhouet.local` (of het IP-adres uit de seriële monitor). Zonder WiFi start het object een eigen netwerk **"Silhouet"** (wachtwoord `silhouet123`) op `http://192.168.4.1`.
4. Controleer of alle voorkant-streepjes nog naar voren wijzen. Gebruik zo nodig *bijdraaien*. Druk dan op **Kalibreren**. De ESP32 draait een stukje terug, zoekt beide magneten en onthoudt hun stand.
5. Kies een silhouet. Klopt het niet en draait alles de verkeerde kant op? Zet `RICHTING_OMKEREN` op `true`, upload opnieuw en kalibreer opnieuw (in de montagestand).

Daarna zoekt het object bij elke start zelf zijn positie en begint de **automatische show**: willekeurig silhouet, soms met een chaotische omweg, 45 seconden vasthouden, volgende. 's Nachts (23–8 uur) draait hij naar het eerste silhouet, zet de motor stroomloos en zoekt 's ochtends opnieuw zijn positie.

---

## 8. Eigen silhouetten

Pas `generator/silhouetten.json` aan: per silhouet 14 waarden voor `links` en `rechts`, van **onder naar boven**, in mm vanaf de as. Regels:

- minimaal 58 mm (de kern), maximaal ~130 mm;
- 3 silhouetten worden exact gehaald; met 4 ontstaan meestal enkele mm afwijking (het rapport laat zien hoeveel);
- symmetrische silhouetten (links = rechts) en geleidelijke vormen werken het mooist. 14 rijen is grof; denk in "pixels".

Draai dan:

```bash
cd generator
pip install numpy shapely scipy matplotlib pillow
python3 ontwerp.py          # ca. 5 minuten; --snel slaat de animatie over
```

Dit vernieuwt de snijbestanden, de previews, `onderdelen.md` en `firmware/include/vormen_silhouet.h`. **Let op:** nieuwe silhouetten betekenen nieuwe vormen voor de lagen (en vaak een andere volgorde). Snij dus alle zichtbare lagen en tandkransen opnieuw en upload de firmware opnieuw.

Tip: het silhouet klopt maar vanuit **één richting** (de voorkant). Zet het object daarom tegen een muur, of nog mooier: zet er een spotje op 1,5 m of meer achter of opzij. De **schaduw** op de muur wisselt dan van vorm, terwijl het object zelf chaos blijft.

---

## 9. Problemen oplossen

| Probleem | Oplossing |
|---|---|
| Lagen haperen of de motor slaat over | Meer smeren, KERF iets verhogen (meer speling), Vref iets omhoog, lagere snelheid. Controleer of een zichtbare laag ergens tegen een staafring aanloopt. |
| "Magneet niet gevonden" | Sensor omgekeerd of magneet met de verkeerde pool naar de sensor. Afstand magneet–sensor max. ~3 mm. Test met de seriële monitor (`?` geeft de status). |
| "Positie niet eenduidig" | Er is iets doorgeslipt, of de kalibratie is niet in de montagestand gedaan. Zet de lagen met de hand terug in de montagestand (*bijdraaien*) en kalibreer opnieuw. |
| Silhouet net niet strak | Controleer of de lagen met de streepjes naar voren zijn gemonteerd en of de zonnekolom-streepjes op één lijn staan. Eén tand verkeerd = 6–10° verdraaiing van die laag. |
| Motor wordt warm | Vref lager; het mag lauw zijn. |
| Geluid | TMC2209 in StealthChop is vrijwel stil; het meeste geluid komt van hout op hout. Smeer de tandkransen en de onderkant van de lagen. |

Seriële commando's (115200 baud): `0`–`9` silhouet, `h` nulstand zoeken, `K` kalibreren, `s` show aan/uit, `x` stop, `?` status.

---

## 10. Uitbreidingen

- **Schaduwlamp**: een smalle LED-spot (GU10, 4–7 W) op afstand. Optioneel schakelt de ESP32 hem via een MOSFET of relais alleen aan als er een silhouet staat.
- **Aanwezigheid**: een LD2410-radar (UART), zodat het object alleen beweegt als er iemand is.
- **Ledring onder de kap**: WS2812-ring, kleur per silhouet.
- **Meer lagen of andere maten**: alles is geparametriseerd in `ontwerp.py` (`P_TANDEN`, `MODULE`, `PLAAT`, `R_MAX`…). Na elke wijziging opnieuw genereren en eerst de testset snijden.
