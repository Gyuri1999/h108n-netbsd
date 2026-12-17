/*
 * RAM boot image for the ZTE H108N, entered from the stock boot loader.
 *
 * The boot loader's console command "tftpm" fetches a file to
 * RAMBOOT_ADDR and then, as shipped, boots the firmware from flash
 * anyway.  With one instruction of the loader patched in RAM (see
 * docs/ramboot.md) it jumps to the start of the file instead.  Nothing
 * is written to the flash.
 *
 * This image is that file: this code, stage 2b and the compressed
 * kernel in one piece.  It stops the boot loader's network DMA, moves the
 * compressed kernel and stage 2b to the top of RAM, exactly as stage 2a
 * does for the Linux path, and starts stage 2b, which inflates the kernel
 * over the space this image occupied.
 */
#include "bare.h"
#include "loader.h"

__asm__(
"	.section .rodata\n"
"	.balign 4\n"
"stage2b_start:\n"
"	.incbin \"" STAGE2B "\"\n"
"	.balign 4\n"
"stage2b_end:\n"
"	.balign 16\n"
"payload_start:\n"
"	.incbin \"" PAYLOAD "\"\n"
"payload_end:\n"
"	.text\n"
);
extern const unsigned char stage2b_start[], stage2b_end[];
extern const unsigned char payload_start[], payload_end[];

void	ramboot_main(void);

static void
copy(unsigned char *dst, const unsigned char *src, unsigned long n)
{
	while (n-- > 0)
		*dst++ = *src++;
}

void
ramboot_main(void)
{
	const unsigned long len = (unsigned long)(payload_end - payload_start);
	unsigned char *high;

	WDTCNR = WDT_STOP;
	swnic_stop();	/* the boot loader's network DMA, before any copy */

	puts_("\nh108n ramboot: ");
	puthex(len);
	puts_(" bytes of compressed kernel\n");

	high = (unsigned char *)(STAGE2B_ADDR - ((len + 15) & ~15ul));
	copy(high, payload_start, len);
	copy((unsigned char *)STAGE2B_ADDR, stage2b_start,
	    (unsigned long)(stage2b_end - stage2b_start));

	puts_("h108n ramboot: moved to ");
	puthex((unsigned long)high);
	puts_(", starting stage 2b\n");
	uart_drain();

	cache_flush_all();
	((void (*)(unsigned long, unsigned long, unsigned long, unsigned long))
	    STAGE2B_ADDR)((unsigned long)high, len, LOAD_ADDR, ENTRY_ADDR);
	for (;;)
		continue;
}
