#pragma once

#define PANDA_CAN_CNT 3U

#include "opendbc/safety/can.h"

// openpilot v0.11.1 dropped CAN_PACKET_VERSION from opendbc/safety/can.h; pin it in panda_tici
// (must match panda_tici/python/__init__.py). Guarded so a future upstream re-add won't conflict.
#ifndef CAN_PACKET_VERSION
#define CAN_PACKET_VERSION 4
#endif

// openpilot 1.0 moved CANPACKET_HEAD_SIZE out of opendbc/safety/can.h and into upstream's own
// panda/board/can.h, which this firmware does not include.
#ifndef CANPACKET_HEAD_SIZE
#define CANPACKET_HEAD_SIZE 6U  // non-data portion of CANPacket_t
#endif
