/*
 * h108nstat -- live statistics for the H108N web interface.
 *
 *   h108nstat [-f] -o FILE IF...
 *
 * Every 2 seconds writes FILE (atomically, via FILE.tmp) with JSON members,
 * without the enclosing braces, so the web script can add its own:
 *
 *   "now":T,"cpu":[user,nice,sys,intr,idle],"mem":[total,free],
 *   "swap":[total,used],"net":{"IF":[rxbytes,txbytes],...},
 *   "hosts":[["ip","mac","IF",rxbytes,txbytes,lastseen],...]
 *
 * "hosts" counts the traffic of each device on the listed interfaces (the
 * LAN ports and the access point), with a bpf(4) listener per interface
 * that copies only the Ethernet and IPv4 headers.  rx is what the device
 * received, tx what it sent; only addresses in the interfaces' own IPv4
 * networks count (not the management address's).  A frame counts for the device that sent it
 * only when it arrives (source MAC not ours), and for the device it goes
 * to only when the router sends it (source MAC ours), so traffic between
 * two local devices is not counted twice.
 *
 * Everything is read with memcpy: the Lexra has no unaligned loads.
 */

#include <sys/types.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/sysctl.h>
#include <sys/time.h>
#include <sys/sched.h>
#include <uvm/uvm_extern.h>

#include <net/if.h>
#include <net/if_dl.h>
#include <net/bpf.h>
#include <netinet/in.h>

#include <err.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define MAXIF	4
#define MAXHOST	512
#define SNAP	34		/* Ethernet 14 + IPv4 20 */
#define PERIOD	2
#define MGMT	0xc0a802fa	/* 192.168.2.250, the management address */

struct lif {
	char		name[IFNAMSIZ];
	int		fd;
	uint8_t		mac[6];
	uint32_t	net[4], mask[4];	/* its IPv4 networks */
	int		nnet;
};

struct host {
	uint32_t	ip;
	uint8_t		mac[6];
	uint8_t		ifi;
	uint64_t	rx, tx;
	time_t		seen;
};

static struct lif ifs[MAXIF];
static int nif;
static struct host hosts[MAXHOST];
static int nhost;
static char *buf;
static u_int blen;

/* only frames with ethertype IPv4, and only their headers */
static struct bpf_insn prog[] = {
	BPF_STMT(BPF_LD + BPF_H + BPF_ABS, 12),
	BPF_JUMP(BPF_JMP + BPF_JEQ + BPF_K, 0x0800, 0, 1),
	BPF_STMT(BPF_RET + BPF_K, SNAP),
	BPF_STMT(BPF_RET + BPF_K, 0),
};

/* an address in one of the networks of the listened interfaces */
static int
local(uint32_t ip)
{
	int i, n;

	for (i = 0; i < nif; i++)
		for (n = 0; n < ifs[i].nnet; n++)
			if ((ip & ifs[i].mask[n]) == ifs[i].net[n])
				return 1;
	return 0;
}

static struct host *
host(uint32_t ip)
{
	struct host *h, *old;
	int i;

	for (i = 0; i < nhost; i++)
		if (hosts[i].ip == ip)
			return &hosts[i];
	if (nhost < MAXHOST) {
		h = &hosts[nhost++];
	} else {
		/* full: reuse the one not seen for the longest time */
		old = &hosts[0];
		for (i = 1; i < nhost; i++)
			if (hosts[i].seen < old->seen)
				old = &hosts[i];
		h = old;
	}
	memset(h, 0, sizeof(*h));
	h->ip = ip;
	return h;
}

static void
ourmacs(void)
{
	struct ifaddrs *ifa, *a;
	struct sockaddr_dl *sdl;
	int i;

	if (getifaddrs(&ifa) == -1)
		return;
	for (i = 0; i < nif; i++)
		ifs[i].nnet = 0;
	for (a = ifa; a; a = a->ifa_next) {
		if (a->ifa_addr != NULL && a->ifa_addr->sa_family == AF_INET &&
		    a->ifa_netmask != NULL) {
			struct sockaddr_in sin, msk;

			memcpy(&sin, a->ifa_addr, sizeof(sin));
			memcpy(&msk, a->ifa_netmask, sizeof(msk));
			for (i = 0; i < nif; i++)
				if (strcmp(a->ifa_name, ifs[i].name) == 0 &&
				    ifs[i].nnet < 4 &&
				    ntohl(sin.sin_addr.s_addr) != MGMT) {
					ifs[i].mask[ifs[i].nnet] = ntohl(msk.sin_addr.s_addr);
					ifs[i].net[ifs[i].nnet++] =
					    ntohl(sin.sin_addr.s_addr) & ntohl(msk.sin_addr.s_addr);
				}
			continue;
		}
		if (a->ifa_addr == NULL || a->ifa_addr->sa_family != AF_LINK)
			continue;
		sdl = (struct sockaddr_dl *)a->ifa_addr;
		for (i = 0; i < nif; i++)
			if (strcmp(a->ifa_name, ifs[i].name) == 0 &&
			    sdl->sdl_alen == 6)
				memcpy(ifs[i].mac, CLLADDR(sdl), 6);
	}
	freeifaddrs(ifa);
}

static int
openbpf(struct lif *l)
{
	struct ifreq ifr;
	struct bpf_program bp;
	struct timeval tv;
	u_int one = 1, len = 32768;
	int fd;

	if ((fd = open("/dev/bpf", O_RDONLY)) == -1)
		return -1;
	(void)ioctl(fd, BIOCSBLEN, &len);
	memset(&ifr, 0, sizeof(ifr));
	strlcpy(ifr.ifr_name, l->name, sizeof(ifr.ifr_name));
	bp.bf_len = sizeof(prog) / sizeof(prog[0]);
	bp.bf_insns = prog;
	tv.tv_sec = 1;
	tv.tv_usec = 0;
	if (ioctl(fd, BIOCSETIF, &ifr) == -1 ||
	    ioctl(fd, BIOCSETF, &bp) == -1 ||
	    ioctl(fd, BIOCSSEESENT, &one) == -1 ||
	    ioctl(fd, BIOCGBLEN, &len) == -1) {
		close(fd);
		return -1;
	}
	(void)ioctl(fd, BIOCSRTIMEOUT, &tv);
	if (len > blen) {
		free(buf);
		blen = len;
		if ((buf = malloc(blen)) == NULL)
			err(1, "malloc");
	}
	return fd;
}

static void
frame(int ifi, const uint8_t *p, u_int caplen, u_int len, time_t now)
{
	uint32_t src, dst;
	struct host *h;
	int out;

	if (caplen < SNAP)
		return;
	memcpy(&src, p + 26, 4);
	memcpy(&dst, p + 30, 4);
	src = ntohl(src);
	dst = ntohl(dst);
	out = memcmp(p + 6, ifs[ifi].mac, 6) == 0;	/* the router sends it */
	if (!out && local(src)) {
		h = host(src);
		h->tx += len;
		h->seen = now;
		h->ifi = ifi;
		memcpy(h->mac, p + 6, 6);
	} else if (out && local(dst)) {
		h = host(dst);
		h->rx += len;
		if (h->seen == 0) {
			h->seen = now;
			h->ifi = ifi;
		}
	}
}

static void
drain(int ifi, time_t now)
{
	struct bpf_hdr bh;
	ssize_t n;
	char *p, *end;

	n = read(ifs[ifi].fd, buf, blen);
	if (n <= 0)
		return;
	for (p = buf, end = buf + n; p + sizeof(bh) <= end;) {
		memcpy(&bh, p, sizeof(bh));
		if (p + bh.bh_hdrlen + bh.bh_caplen > end)
			break;
		frame(ifi, (uint8_t *)p + bh.bh_hdrlen, bh.bh_caplen,
		    bh.bh_datalen, now);
		p += BPF_WORDALIGN(bh.bh_hdrlen + bh.bh_caplen);
	}
}

static void
report(const char *path, const char *tmp, time_t now)
{
	uint64_t cp[CPUSTATES];
	struct uvmexp_sysctl u;
	struct ifaddrs *ifa, *a;
	const struct if_data *d;
	size_t len;
	int mib[2], i, first;
	FILE *f;

	if ((f = fopen(tmp, "w")) == NULL)
		return;
	fprintf(f, "\"now\":%lld,", (long long)now);

	len = sizeof(cp);
	if (sysctlbyname("kern.cp_time", cp, &len, NULL, 0) == 0)
		fprintf(f, "\"cpu\":[%llu,%llu,%llu,%llu,%llu],",
		    (unsigned long long)cp[CP_USER], (unsigned long long)cp[CP_NICE],
		    (unsigned long long)cp[CP_SYS], (unsigned long long)cp[CP_INTR],
		    (unsigned long long)cp[CP_IDLE]);

	mib[0] = CTL_VM;
	mib[1] = VM_UVMEXP2;
	len = sizeof(u);
	if (sysctl(mib, 2, &u, &len, NULL, 0) == 0)
		fprintf(f, "\"mem\":[%lld,%lld],\"swap\":[%lld,%lld],",
		    (long long)(u.npages * u.pagesize),
		    (long long)(u.free * u.pagesize),
		    (long long)(u.swpages * u.pagesize),
		    (long long)(u.swpginuse * u.pagesize));

	fputs("\"net\":{", f);
	first = 1;
	if (getifaddrs(&ifa) == 0) {
		for (a = ifa; a; a = a->ifa_next) {
			if (a->ifa_addr == NULL ||
			    a->ifa_addr->sa_family != AF_LINK ||
			    a->ifa_data == NULL ||
			    strncmp(a->ifa_name, "lo", 2) == 0)
				continue;
			d = a->ifa_data;
			fprintf(f, "%s\"%s\":[%llu,%llu]", first ? "" : ",",
			    a->ifa_name, (unsigned long long)d->ifi_ibytes,
			    (unsigned long long)d->ifi_obytes);
			first = 0;
		}
		freeifaddrs(ifa);
	}
	fputs("},\"hosts\":[", f);
	for (i = 0; i < nhost; i++) {
		const struct host *h = &hosts[i];

		fprintf(f, "%s[\"%u.%u.%u.%u\",\"%02x:%02x:%02x:%02x:%02x:%02x\","
		    "\"%s\",%llu,%llu,%lld]", i ? "," : "",
		    h->ip >> 24, (h->ip >> 16) & 255, (h->ip >> 8) & 255,
		    h->ip & 255, h->mac[0], h->mac[1], h->mac[2], h->mac[3],
		    h->mac[4], h->mac[5], ifs[h->ifi].name,
		    (unsigned long long)h->rx, (unsigned long long)h->tx,
		    (long long)h->seen);
	}
	fputs("]\n", f);
	if (fclose(f) == 0)
		rename(tmp, path);
	else
		unlink(tmp);
}

static void
usage(void)
{
	fprintf(stderr, "usage: h108nstat [-f] -o file interface ...\n");
	exit(1);
}

int
main(int argc, char **argv)
{
	struct pollfd pfd[MAXIF];
	char tmp[1024];
	const char *out = NULL;
	time_t now, next, macs;
	int ch, fg = 0, i;

	while ((ch = getopt(argc, argv, "fo:")) != -1) {
		switch (ch) {
		case 'f':
			fg = 1;
			break;
		case 'o':
			out = optarg;
			break;
		default:
			usage();
		}
	}
	argc -= optind;
	argv += optind;
	if (out == NULL || argc > MAXIF)
		usage();
	snprintf(tmp, sizeof(tmp), "%s.tmp", out);
	signal(SIGPIPE, SIG_IGN);
	if (!fg && daemon(0, 0) == -1)
		err(1, "daemon");

	nif = argc;
	for (i = 0; i < nif; i++) {
		strlcpy(ifs[i].name, argv[i], sizeof(ifs[i].name));
		ifs[i].fd = -1;
	}
	ourmacs();
	macs = 0;
	next = 0;
	for (;;) {
		now = time(NULL);
		if (now >= macs) {
			/* an interface may come later (the access point) */
			ourmacs();
			for (i = 0; i < nif; i++)
				if (ifs[i].fd == -1)
					ifs[i].fd = openbpf(&ifs[i]);
			macs = now + 30;
		}
		if (now >= next) {
			report(out, tmp, now);
			next = now + PERIOD;
		}
		for (i = 0; i < nif; i++) {
			pfd[i].fd = ifs[i].fd;
			pfd[i].events = POLLIN;
			pfd[i].revents = 0;
		}
		if (poll(pfd, nif, 1000) == -1 && errno != EINTR)
			err(1, "poll");
		now = time(NULL);
		for (i = 0; i < nif; i++) {
			if (pfd[i].revents & (POLLERR | POLLNVAL)) {
				close(ifs[i].fd);
				ifs[i].fd = -1;
			} else if (pfd[i].revents & POLLIN)
				drain(i, now);
		}
	}
}
