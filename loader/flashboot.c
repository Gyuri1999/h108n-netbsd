/*
 * Flash boot stub for the ZTE H108N.
 *
 * The stock boot loader LZMA-decompresses the kernel partition of a ZTE
 * image to 0x80002000 and jumps there.  tools/zteimg.py builds that
 * partition from this stub, padding up to the kernel's load address,
 * and the flat NetBSD kernel.  So by the time this runs the kernel is
 * already in place at its link address.  What is left: stop the
 * watchdog and the boot loader's network DMA, flush the caches, and
 * enter the kernel the way stage 2b does.
 */
#include "bare.h"
#include "loader.h"

void	flashboot_main(void);

void
flashboot_main(void)
{
	/*
	 * Scratchpads off, as the stock kernel does first thing: CCTL
	 * IMEM0OFF (0x20) and DMEM0OFF (0x800), each on a 0->1 edge.
	 */
	__asm volatile(
		".set push\n\t.set noreorder\n\t"
		"mtc0	$0, $20\n\tnop\n\tnop\n\t"
		"li	$8, 0x20\n\t"
		"mtc0	$8, $20\n\tnop\n\tnop\n\t"
		"mtc0	$0, $20\n\tnop\n\tnop\n\t"
		"li	$8, 0x800\n\t"
		"mtc0	$8, $20\n\tnop\n\tnop\n\t"
		"mtc0	$0, $20\n\tnop\n\tnop\n\t"
		".set pop"
		: : : "$8", "memory");
	WDTCNR = WDT_STOP;
	swnic_stop();

	puts_("h108n flashboot: jumping to ");
	puthex(ENTRY_ADDR);
	puts_("\n");
	uart_drain();

	cache_flush_all();
	((void (*)(long, long, long, long))ENTRY_ADDR)(0, 0, 0, 0);
	for (;;)
		continue;
}
