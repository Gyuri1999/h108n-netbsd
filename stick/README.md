# Files for the USB stick

The router runs its services and newer web pages from a USB stick that
also carries the full NetBSD userland (see docs/status.md).  This tree is
unpacked onto the stick's root (`/mnt` on the router):

- `etc/h108n/settings.default` — settings and their defaults; the web
  interface writes the user's values to `etc/h108n/settings`.  Wi-Fi
  passphrases are kept apart in `ap.psk` / `sta.psk` (mode 600).
- `etc/h108n/apply` — turns the settings into a running router: access
  point (hostapd) or Wi-Fi client (wpa_supplicant + dhcpcd), DHCP (dhcpd),
  ad-blocking DNS (unbound), NAT (npf).  `apply boot` at boot, `apply`
  after a change, `apply status` for scripts.
- `etc/h108n/adblock-update` — fetches the StevenBlack hosts list and
  turns it into unbound local zones.
- `www/ui`, `www/style.css` — web pages: dashboard with live graphs,
  devices, internet source, Wi-Fi, ad blocking, system.  The ramdisk's
  webui(8) runs `ui` for every request; pages it does not know go to the
  ramdisk's own script.

The boot hook in /etc/h108n.conf (docs/examples/h108n.conf.usb) links the
pages in place and runs `apply boot`.  Runtime files live in /tmp (an
mfs), because the ramdisk root has only about 90 inodes.
