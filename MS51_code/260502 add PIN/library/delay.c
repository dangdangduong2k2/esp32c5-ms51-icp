#ifndef _DELAY_C_
#define _DELAY_C_
#include "delay.h"

#ifdef __SDCC
/* Timer0 is reserved for these blocking delays in the SDCC build. Timer1
 * remains the 1 ms scheduler and Timer3 remains the UART clock. Like the
 * official Nuvoton SDCC BSP, poll a hardware timer instead of calibrating a
 * compiler-dependent C loop. This target runs HIRC at 16.6 MHz. */
static void delay_timer0_ticks(UINT16 ticks)
{
    UINT16 reload = (UINT16)(0u - ticks);
    uint8_t saved_sfrs = SFRS;
    SFRS = 0;
    TR0 = 0;
    ET0 = 0;
    CKCON |= 0x08u; /* Timer0 = Fsys, not Fsys/12. */
    TMOD = (TMOD & 0xF0u) | 0x01u;
    TF0 = 0;
    TH0 = (UINT8)(reload >> 8);
    TL0 = (UINT8)reload;
    TR0 = 1;
    while (!TF0) { }
    TR0 = 0;
    TF0 = 0;
    SFRS = saved_sfrs;
}

#ifdef USE_DELAY_ms
void delay_ms(UINT16 t)
{
    while (t) { delay_timer0_ticks(16600u); --t; }
}
#endif
#ifdef USE_DELAY_us
void delay_us(UINT16 t)
{
    /* Chunk so a 16-bit caller can never overflow the 16-bit timer. */
    while (t >= 1000u) { delay_timer0_ticks(16600u); t -= 1000u; }
    if (t) delay_timer0_ticks((UINT16)(((UINT32)t * 83u + 4u) / 5u));
}
#endif
#else
#ifdef USE_DELAY_ms
void delay_ms(UINT16 t) {
	UINT16 i, j;
	for (i = 0; i < t; i++) {
		for (j = 0; j < 1000; j++) {
			nop;
			nop;
		}
	}
}
#endif

#ifdef USE_DELAY_us
void delay_us(UINT16 t) {
	while (--t) {
		nop;
		nop;
	}
}
#endif
#endif /* __SDCC */
#endif
