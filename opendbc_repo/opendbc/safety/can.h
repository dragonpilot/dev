#ifndef SAFETY_CAN_H
#define SAFETY_CAN_H

static const unsigned char dlc_to_len[] = {0U, 1U, 2U, 3U, 4U, 5U, 6U, 7U, 8U, 12U, 16U, 20U, 24U, 32U, 48U, 64U};

#define CANPACKET_DATA_SIZE_MAX 64U
// dp - c3: undoes commaai/opendbc@ac6122e2 for the F4 only. The comma three's internal panda
// has no CAN FD and cannot afford the 64-byte packet. Keyed on the F4 rather than on a CANFD
// define so every other build, the tests included, compiles upstream's line above as is.
#ifdef STM32F4
  #undef CANPACKET_DATA_SIZE_MAX
  #define CANPACKET_DATA_SIZE_MAX 8U
#endif

typedef struct {
  unsigned char fd : 1;
  unsigned char bus : 3;
  unsigned char data_len_code : 4;  // lookup length with dlc_to_len
  unsigned char rejected : 1;
  unsigned char returned : 1;
  unsigned char extended : 1;
  unsigned int addr : 29;
  unsigned char checksum;
  unsigned char data[CANPACKET_DATA_SIZE_MAX];
} __attribute__((packed, aligned(4))) CANPacket_t;

#define GET_LEN(msg) ((unsigned int)dlc_to_len[(msg)->data_len_code])

#endif
