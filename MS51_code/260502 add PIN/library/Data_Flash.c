#ifndef DATA_FLASH_C_
#define DATA_FLASH_C_
#include "Data_Flash.h"

uint8_t xdata * xdata page_buffer;
uint16_t xdata Size_Buffer   = 0;
uint16_t xdata Address_Flash = 0;

/* Public 0x00..0xD8 and private 0xD9..0xF7 retain their original EEPROM/UART
 * layout. SDCC stores integers little-endian; Keil stores them big-endian.
 * Each row is first byte, byte count, XOR mask within each scalar. The table
 * lives in CODE, and conversion uses no additional EEPROM-sized RAM buffer. */
#ifdef __SDCC
static const uint8_t code eeprom_swap_groups[][3] = {
    {0x01, 16, 3}, {0x2E, 4, 3}, {0x33, 120, 3},
    {0x18, 2, 1}, {0x20, 6, 1}, {0xAB, 24, 1},
    {0xC5, 6, 1}, {0xCC, 2, 1}, {0xD0, 2, 1}, {0xF3, 4, 1}
};
#endif
static uint16_t AP_EEPROM_RAM_Offset(uint16_t index) {
#ifdef __SDCC
    uint8_t group, relative;
    if (index < 248u) {
        for (group = 0; group < sizeof(eeprom_swap_groups) / 3u; ++group) {
            relative = (uint8_t)(index - eeprom_swap_groups[group][0]);
            if (relative < eeprom_swap_groups[group][1])
                return eeprom_swap_groups[group][0] + (relative ^ eeprom_swap_groups[group][2]);
        }
    }
#endif
    return index;
}
uint8_t AP_EEPROM_RAM_Read(uint16_t index) {
    return page_buffer[AP_EEPROM_RAM_Offset(index)];
}
void AP_EEPROM_RAM_Write(uint16_t index, uint8_t xdata value) {
    page_buffer[AP_EEPROM_RAM_Offset(index)] = value;
}
uint16_t AP_EEPROM_RAM_Read16(uint16_t index) {
    return ((uint16_t)AP_EEPROM_RAM_Read(index) << 8) | AP_EEPROM_RAM_Read(index + 1u);
}

uint8_t AP_EEPROM_Read(const uint16_t code *u16_addr) {
	/* Byte addressing is independent of the compiler's uint16_t byte order. */
	return *((const uint8_t code *)u16_addr);
}

void AP_EEPROM_Init(uint16_t flash_total, uint16_t xdata flash_data, uint8_t xdata * xdata buff, uint16_t xdata size) {
	bool     bit_EA = false;
	uint16_t i      = 0;

	bit_EA = EA;
	EA     = 0;

	if (buff != No_Load) {
		page_buffer = buff;
	}

	if (size != No_Load) Size_Buffer = size;
	if (flash_total != No_Load && flash_data != No_Load) Address_Flash = flash_total - flash_data;

	for (i = 0; i < Size_Buffer; i++) {
		AP_EEPROM_RAM_Write(i, AP_EEPROM_Read((const uint16_t code *)(Address_Flash + i)));
	}
	EA = bit_EA;
}

void AP_Erase_Page(uint16_t address, uint8_t page) {
	uint16_t addr = address;
	addr += page * 128;
	// Delete Page Flash
	IAPAL = addr & 0xff;
	IAPAH = (addr >> 8) & 0xff;
	IAPFD = 0xFF;
	TA_protected;
	CHPCON |= SET_BIT0;
	TA_protected;
	IAPUEN |= SET_BIT0;
	IAPCN = 0x22;
	TA_protected;
	IAPTRG |= SET_BIT0;
	// Delete Page Flash
}

void controller_prepare_eeprom(void);
void AP_EEPROM_Commit(void) {
	bool     bit_EA = false;
	uint8_t  page   = Size_Buffer / 128;
	uint16_t i      = 0;

	controller_prepare_eeprom();
	bit_EA = EA;
	EA     = 0;

	if (Size_Buffer == 0) return;
	page++;
	for (i = 0; i < page; i++) {
		AP_Erase_Page(Address_Flash, i);
	}

	// Save Data To Page Flash
	TA_protected;
	CHPCON |= SET_BIT0;
	TA_protected;
	IAPUEN |= SET_BIT0;
	IAPCN = 0x21;
	for (i = 0; i < Size_Buffer; i++) {
		IAPAL = ((Address_Flash + i) & 0xff);
		IAPAH = ((Address_Flash + i) >> 8) & 0xff;
		IAPFD = AP_EEPROM_RAM_Read(i);
		TA_protected;
		IAPTRG |= SET_BIT0;
		TA_protected;
		WDCON |= SET_BIT6;
	}
	TA_protected;
	IAPUEN &= ~SET_BIT0;
	TA_protected;
	CHPCON &= ~SET_BIT0;
	// Save Data To Page Flash

	// Read Data Flash To XRAM
	AP_EEPROM_Init(No_Load, No_Load, No_Load, No_Load);
	EA = bit_EA;
}

#endif
