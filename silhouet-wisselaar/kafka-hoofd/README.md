# Kafka-hoofd

Een tweede ontwerp op precies hetzelfde mechanisme als de Silhouet-wisselaar: één motor, één as, 14 lagen die elk met een eigen vaste snelheid draaien. Het verschil is dat de lagen hier **plakken van een 3D-hoofd** zijn. Meestal draait er een stapel scheve plakken rond. Eén keer per cyclus vallen ze allemaal goed en staat er een compleet hoofd: van voren, van opzij en van achteren te herkennen.

Het idee komt van het grote draaiende Kafka-hoofd van David Černý in Praag. Dit is geen kopie daarvan. Het is een eigen, gestileerd houten hoofd van 23,5 cm hoog met de kenmerken waaraan je Kafka herkent: grote oren, smal gezicht, donkere naar achteren gekamde haren, hoge boord met das.

![Het hoofd van vier kanten](preview/hoofd.png)

Vlak voordat het hoofd verschijnt:

![Onderweg](preview/onderweg.png)

Animatie: [`preview/animatie.gif`](preview/animatie.gif)

> **Status:** net als de Silhouet-wisselaar is dit ontwerp alleen op de computer gecontroleerd (tandwielen botsen niet, de firmware compileert). Het is nog niet echt gebouwd. Snij eerst `snijbestanden/testset.svg`.

## 1. Wat er anders is dan bij de Silhouet-wisselaar

| | Silhouet-wisselaar | Kafka-hoofd |
|---|---|---|
| per laag | 1 tandkransplaat + 2 zichtbare platen (9 mm) | 1 tandkransplaat + **4** zichtbare platen (15 mm), samen een "blok" |
| vorm | vlak silhouet, van voren te zien | echte 3D-plakken, van alle kanten te zien |
| vormen per cyclus | 3 | 1 (het hoofd, bij asstand 10,6) |
| bovenkant | kapje | vaste **kruin** van 8 platen (de bovenkant van het hoofd) |
| magneet | r = 51 mm | r = 43 mm (de boord is smaller). De voetplaten zijn daarom anders: snij de voet uit déze set |
| platen 300 × 300 | 27 | 20 |

Alles verder (voet, motor, elektronica, homing met twee hallsensoren, webpagina) is hetzelfde. Volg de hoofd-README voor de elektronica en de voet.

## 2. Hoe het hoofd in de lagen past

- Het model is in 14 blokken van 15 mm gesneden. Elke plaat van 3 mm heeft zijn eigen doorsnede, dus de vorm verloopt per 3 mm en niet per blok.
- Elk blok draait met een vaste snelheid. Het script berekent voor elk blok hoe ver het gedraaid is op asstand 10,6 en draait de doorsnede precies zoveel terug. In de montagestand zie je dus nog geen hoofd. Pas als de motor 10,6 asomwentelingen verder is, staat alles goed.
- Binnenin zit de tandwielkolom. Daarvoor moet elk blok in het midden minstens een ring hout van een bepaalde dikte hebben. Het script zet de blokken met kleine planeten op de smalle plekken (nek, kin). Alleen de nek is te smal: daar steekt de kern tot 14 mm buiten het model. Daarom heeft het hoofd een stevige nek. Dat past wel bij de hoge boord.
- De tandkransplaat van elk blok is rondom 2 mm kleiner gesneden. Daardoor zie je om de 15 mm een fijne schaduwlijn. Zo zie je ook welke plakken samen één blok vormen.

![Blokken in de montagestand](preview/blokken.png)

De exacte tanden per blok, de gatmaten en de onderdelenlijst staan in [`onderdelen.md`](onderdelen.md).

## 3. Bouwen

Volg de bouwstappen in de hoofd-README (hoofdstuk 7). Hieronder alleen de verschillen.

1. **Snijden.** Eerst `testset.svg`, daarna `plaat_01` tot `plaat_20`. Elke plaat is gegraveerd met `blok-plaat` (bijv. `07-3`) en een streepje dat naar de voorkant wijst. De tandkransplaten hebben alleen het bloknummer.
2. **Blokken lijmen.** Per blok: tandkransplaat onderop, daarop plaat 1 t/m 4, alle voor-streepjes op één lijn. Gebruik de M8-as of een stuk buis van Ø 8 mm als centreerpen door een geprint hulpstuk, of lijm op de as met vershoudfolie ertussen. Let op: de gaten in de zichtbare platen zijn groot (Ø 76 tot 95 mm). Lijm dus niet tot in de tandkrans.
3. **Zonnekolom.** Zoals in de hoofd-README, maar per blok **4** vulschijven R10 boven elke zon (in plaats van 2).
4. **Staven.** Drie staven van 4 mm, **225 mm** lang. Per blok **4** afstandsringen om elke staaf, boven de planeet.
5. **Stapelen in de montagestand.** Blok 01 (met magneet) onderop, dan 02 t/m 14. Elk blok met het voor-streepje naar voren, net als bij de silhouetversie.
6. **Kruin.** K1 en K2 klemmen het 608-lager en de bovenkant van de drie staven. K3 heeft ruimte voor het lager, K4 en K5 voor de M8-moer bovenop de as. Zet de as vast, controleer dat alles draait, en lijm dan pas K6 t/m K8 erop.
7. **Firmware.** `pio run -e esp32dev-kafka -t upload` (of `-e esp32c3-kafka`). Kalibreren gaat precies als bij de silhouetversie, in de montagestand.

As: M8 draadstang van ongeveer 260 mm.

## 4. Afwerking

- **Haar donker maken.** Zet het hoofd in de hoofdstand (knop "kafka" op de webpagina). Plak de haargrens af met schilderstape en beits de haren donker (walnoot of ebben). Zo wordt het hoofd veel herkenbaarder. Doe dit vóór je de olie of lak aanbrengt.
- **Boord en das** kun je op dezelfde manier wit en donker afzetten.
- Een lamp van opzij of van boven geeft de mooiste schaduwen op de plakken.

## 5. Gedrag

Er is maar één vorm. In de showstand draait het object een tijd chaotisch (steeds minstens 3 asomwentelingen van het hoofd weg), komt dan langzaam terug naar het hoofd, houdt dat even vast en valt weer uit elkaar. Instellingen staan in `firmware/include/instellingen.h` (`VASTHOUDEN_SEC`, `CHAOS_KANS`).

## 6. Een ander hoofd of een echte buste

Het ingebouwde hoofd is een gestileerd model uit eenvoudige wiskundige vormen. Voor een echt portret kun je een eigen 3D-model gebruiken:

```
cd generator
python3 hoofd_ontwerp.py --stl mijn_buste.stl
```

Eisen voor de STL: in millimeters (de schaal maakt niet uit, het script schaalt naar 23,5 cm), z omhoog, gezicht naar −y, onderkant van de nek/boord op de laagste z. Een gesloten (waterdicht) model werkt het best. Het script geeft aan hoe ver de kern ergens buiten het model steekt. Houd dat onder ongeveer 15 mm.

Daarna opnieuw snijden en de firmware opnieuw uploaden. `vormen_kafka.h` wordt automatisch bijgewerkt.

`python3 hoofd_ontwerp.py --snel` slaat de animatie over (dat scheelt een paar minuten).
