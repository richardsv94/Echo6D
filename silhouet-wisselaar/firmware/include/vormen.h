// Kiest welk ontwerp de firmware bestuurt. De bestanden vormen_<naam>.h worden
// gemaakt door de generator. Kies met een build-vlag (zie platformio.ini).
#pragma once
#if defined(ONTWERP_KAFKA)
  #include "vormen_kafka.h"
#else
  #include "vormen_silhouet.h"
#endif
