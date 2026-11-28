#include "millis.h"

TICK_TYPE millis(void) {
#ifdef __SDCC
    TICK_TYPE current;
    uint8_t saved_ea = EA;
    EA = 0;
    current = millis_second;
    EA = saved_ea;
    return current;
#else
    return millis_second;
#endif
}

bool tick_timeout(TICK_TYPE xdata * xdata tick, TICK_TYPE xdata timeout) {
	TICK_TYPE xdata m = millis();
	if (((TICK_TYPE)(m - *tick)) >= timeout) {
		*tick = m;
		return true;
	}
	return false;
}

void ticks_reset(TICK_TYPE xdata *tick) { *tick = millis(); }