# AirFiber Manager (local OpenWrt setup)

A small local web panel and uplink supervisor prepared for one Jio AirFiber AX6000 with an OpenWrt chroot. It helps inspect/connect a Wi-Fi uplink, retain a separate LAN AP, and recover from a failed channel move. It is router firmware tooling: read the limitations and make a backup before installation.

## What this repository contains

- `www/`: mobile-friendly local pages and a CGI Wi-Fi controller.
- `uplink`: supervised Wi-Fi station setup, connection checks, and recovery logic.
- `init`, `firewall`, `provision.sh`: OpenWrt startup, access rules, TLS and web-root setup.
- `upload.py`: SSH deployer that asks for the router password interactively, pins the OpenWrt SSH host key, stages files, checks SHA-256, and saves previous files before replacement.

## Compatibility

Prepared for the household AirFiber/OpenWrt layout used during development: an OpenWrt chroot, `sta0` as the uplink interface, LAN bridge `br-lan`, `/mnt` persistent storage, an existing `/mnt/www`, and management addresses/ports set in the scripts. This is not a generic OpenWrt package and is not for a Jio set-top box. Review those assumptions in `init`, `firewall`, `provision.sh`, and the CGI script before using it on another router. Do not copy a router key, certificate private key, Wi-Fi password, or LuCI password into this repository.

## Quick start

1. Stay connected to the router by Ethernet or its local Wi-Fi. Download this folder to a Windows/Linux PC with Python 3.10+.
2. Review the router address and filesystem assumptions in the scripts. Change them to match your own device before connecting.
3. On Windows, install Python dependencies with `py -3 -m pip install -r requirements.txt`; on Linux use `python3 -m pip install -r requirements.txt`.
4. Run the offline preflight first: `py -3 upload.py --check`. It verifies that deployable files are present and prints their SHA-256 digests without contacting the router.
5. Back up your router configuration and current web pages. Run `py -3 upload.py --host <router-LAN-IP> --openwrt-key-sha256 <verified-port-2222-host-fingerprint>`. It asks for the SSH password without echoing or saving it. Verify the fingerprint through a trusted local router console before use; do not accept an unknown key.
6. The uploader stages and hashes files before replacing anything; its remote backup directory is `/airfiber-backups` (or `/mnt/airfiber-backups` when stock SSH is available). The final fallback route may upload pages without installing/restarting the init service; follow the message it prints and do not assume the latest files are live until checked.
7. Verify LuCI and the manager from a second device on the same LAN. Keep the router reachable through a recovery path until confirmed.

## Important behavior and rollback

`provision.sh` enables a startup service, changes firewall rules, installs pages, adopts an already-connected uplink when no saved profile exists, and removes the legacy `wifi-autoconnect` startup line/process so a deliberate disconnect can persist. This can change network behavior. Review the script before running it. Do not run it over a remote-only connection without a recovery path.

The deployer keeps previous copies under the dated/randomized path it prints in `/airfiber-backups` or `/mnt/airfiber-backups`. Use that backup to restore files if the panel fails. There is no one-click rollback for unrelated UCI or radio settings.

## Verification status

Offline syntax/simulation checks and earlier device uploads were recorded during development. The latest offline-prepared revisions were not confirmed installed on the router, and separate-phone access was not verified. The router address and SSH fingerprint are supplied locally at run time; neither is embedded in the public source. Run `py -3 upload.py --check` for local preflight; it does not test a live router.
