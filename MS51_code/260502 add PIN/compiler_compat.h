#ifndef MS51_COMPILER_COMPAT_H
#define MS51_COMPILER_COMPAT_H
#ifdef __SDCC
#define code __code
#define xdata __xdata
#define data __data
#define idata __idata
#define pdata __pdata
#define bit __bit
#define reentrant __reentrant
#define MS51_ISR(number) __interrupt(number)
#define MS51_CALLBACK __reentrant
#else
#define MS51_ISR(number) interrupt number
#define MS51_CALLBACK
#endif
#endif
