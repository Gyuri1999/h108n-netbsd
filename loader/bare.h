#ifndef BARE_H
#define BARE_H

/*
 * Bare-metal helpers shared by the loader stages: polled serial output,
 * the watchdog, and the Lexra cache control register.
 */

#define UART_BASE	0xB8002100u
#define UART_REG(n)	(*(volatile unsigned char *)(UART_BASE + 4 * (n)))
#define UART_THR	UART_REG(0)
#define UART_LSR	UART_REG(5)
#define LSR_THRE	0x20
#define LSR_TEMT	0x40

#define WDTCNR		(*(volatile unsigned int *)0xB800311Cu)
#define WDT_STOP	0xA5000000u

/* On-chip Ethernet MAC (offsets from the vendor boot loader). */
#define NIC_BASE	0xB8018000u
#define NIC_IDR0	(*(volatile unsigned int *)(NIC_BASE + 0x00))
#define NIC_IDR1	(*(volatile unsigned int *)(NIC_BASE + 0x04))
#define NIC_CR		(*(volatile unsigned char *)(NIC_BASE + 0x3B))
#define NIC_IMR		(*(volatile unsigned short *)(NIC_BASE + 0x3C))
#define NIC_IOCMD	(*(volatile unsigned int *)(NIC_BASE + 0x1434))
#define NIC_CR_RESET	0x01

#define NIC_R8(o)	(*(volatile unsigned char *)(NIC_BASE + (o)))
#define NIC_R16(o)	(*(volatile unsigned short *)(NIC_BASE + (o)))
#define NIC_R32(o)	(*(volatile unsigned int *)(NIC_BASE + (o)))

/* Print the MAC's registers, to compare Linux's working setup with ours. */
static void __attribute__((unused))
nic_dump(const char *what)
{
	puts_("h108boot nic ");
	puts_(what);
	puts_(": CR=");		puthex(NIC_R8(0x3b));
	puts_(" MSR=");		puthex(NIC_R8(0x58));
	puts_(" IMR=");		puthex(NIC_R16(0x3c));
	puts_(" ISR=");		puthex(NIC_R16(0x3e));
	puts_("\n  IOCMD=");	puthex(NIC_R32(0x1434));
	puts_(" RCR=");		puthex(NIC_R32(0x44));
	puts_(" TCR=");		puthex(NIC_R32(0x40));
	puts_("\n  TXFDP=");	puthex(NIC_R32(0x1300));
	puts_(" TXCDO=");	puthex(NIC_R16(0x1304));
	puts_(" RXFDP=");	puthex(NIC_R32(0x13f0));
	puts_(" RXCDO=");	puthex(NIC_R16(0x13f4));
	puts_("\n  RXRING=");	puthex(NIC_R8(0x13f6));
	puts_(" RXCPU=");	puthex(NIC_R8(0x1430));
	puts_(" IDR0=");	puthex(NIC_R32(0x00));
	puts_(" IDR1=");	puthex(NIC_R32(0x04));
	puts_("\n  MIIAR=");	puthex(NIC_R32(0x5c));
	puts_(" LEDCR=");	puthex(NIC_R32(0x70));
	puts_("\n");
}

/*
 * Stop the Ethernet MAC.  Linux leaves its receive DMA running when it is
 * taken over: its descriptors are still handed to the NIC, so every frame
 * that arrives (ARP, DHCP and other broadcasts are constant on a LAN) would
 * be written into what is about to become the new kernel's memory.
 */
static inline void
nic_stop(void)
{
	/* The station address Linux programmed; the reset clears it. */
	unsigned int id0 = NIC_IDR0, id1 = NIC_IDR1;
	unsigned long n;

	NIC_IMR = 0;
	NIC_IOCMD = 0;			/* receiver and transmitter off */
	NIC_CR = NIC_CR_RESET;
	for (n = 0; n < 1000000ul && (NIC_CR & NIC_CR_RESET) != 0; n++)
		continue;

	/* Hand it on to the next kernel, which reads it from here. */
	NIC_IDR0 = id0;
	NIC_IDR1 = id1;
}

static inline void
putc_(int c)
{
	while ((UART_LSR & LSR_THRE) == 0)
		continue;
	UART_THR = (unsigned char)c;
}

static void __attribute__((unused))
puts_(const char *s)
{
	while (*s != '\0') {
		if (*s == '\n')
			putc_('\r');
		putc_(*s++);
	}
}

static void __attribute__((unused))
puthex(unsigned long v)
{
	int i;

	for (i = 28; i >= 0; i -= 4)
		putc_("0123456789abcdef"[(v >> i) & 0xf]);
}

static inline void
uart_drain(void)
{
	while ((UART_LSR & LSR_TEMT) == 0)
		continue;
}

/* Lexra cache control: an operation starts when its bit goes 0 -> 1. */
static inline void
cctl_pulse(unsigned int bit)
{
	unsigned int v;

	__asm__ volatile("mfc0 %0, $20\n\tnop" : "=r"(v));
	v |= bit;
	__asm__ volatile("mtc0 %0, $20\n\tnop\n\tnop" : : "r"(v ^ bit));
	__asm__ volatile("mtc0 %0, $20\n\tnop\n\tnop" : : "r"(v));
}

/* Write everything back to RAM and drop all cached instructions. */
static inline void
cache_flush_all(void)
{
	cctl_pulse(0x200);
	cctl_pulse(0x002);
}

#endif
