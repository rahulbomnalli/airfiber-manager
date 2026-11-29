"""Upload the AirFiber manager update over SSH. Run --check while offline."""

import argparse
import base64
from getpass import getpass
import hashlib
import os
from pathlib import Path
import shlex
import sys
import uuid

FILES = {
    "uplink": ("uplink", True),
    "firewall": ("firewall", True),
    "init": ("init", True),
    "provision.sh": ("provision.sh", True),
    "www/index.html": ("www/index.html", False),
    "landing.html": ("landing.html", False),
    "wifi.html": ("wifi.html", False),
}
OPENWRT_KEY = os.environ.get("AIRFIBER_OPENWRT_KEY_SHA256", "")


def load_files():
    root = Path(__file__).resolve().parent
    files = {}
    for name, (destination, shell) in FILES.items():
        data = (root / name).read_bytes()
        if not data or b"\r" in data or not data.endswith(b"\n"):
            raise ValueError(f"{name} must be a nonempty LF-terminated file")
        files[destination] = (data, shell)
    return files


def command(client, cmd, data=b""):
    stdin, out, err = client.exec_command(cmd, timeout=25)
    if data:
        stdin.channel.sendall(data)
    stdin.channel.shutdown_write()
    output = out.read().decode().strip()
    error = err.read().decode().strip()
    if out.channel.recv_exit_status():
        raise RuntimeError(error or output or "Router command failed")
    return output


def fingerprint(key):
    digest = hashlib.sha256(key.asbytes()).digest()
    return base64.b64encode(digest).decode().rstrip("=")


def upload(client, files, base, webroot, backups):
    token = uuid.uuid4().hex
    staged = []
    targets = [(f"{base}/{name}", data, shell) for name, (data, shell) in files.items()]
    targets += [(f"{webroot}/index.html", files["landing.html"][0], False),
                (f"{webroot}/wifi.html", files["wifi.html"][0], False)]
    quote = shlex.quote
    command(client, f"test -d {quote(base)} && test -d {quote(webroot)} && "
                    f"umask 077 && mkdir -p {quote(backups + '/' + token)}")
    try:
        for target, data, shell in targets:
            temp = f"{target}.upload-{token}"
            staged.append((target, temp))
            validate = f"sh -n {quote(temp)} && " if shell else ""
            mode = "755" if shell else "644"
            digest = command(client, f"umask 077; cat > {quote(temp)} && {validate}"
                                     f"chmod {mode} {quote(temp)} && sha256sum {quote(temp)}", data)
            if digest.split()[0] != hashlib.sha256(data).hexdigest():
                raise RuntimeError(f"Upload integrity check failed for {target}")
        commands = ["set -e"]
        for target, _ in staged:
            backup = backups + "/" + token + "/" + target.lstrip("/").replace("/", "_")
            commands.append(f"if [ -e {quote(target)} ]; then cp -p {quote(target)} {quote(backup)}; fi")
        commands.extend(f"mv {quote(temp)} {quote(target)}" for target, temp in staged)
        command(client, "\n".join(commands))
    finally:
        if staged:
            try:
                command(client, "rm -f " + " ".join(quote(temp) for _, temp in staged))
            except Exception:
                pass
    print(f"Verified upload. Previous files are in {backups}/{token}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="validate local files without contacting the router")
    parser.add_argument("--host", default=os.environ.get("AIRFIBER_HOST"),
                        help="router LAN IPv4 address (or set AIRFIBER_HOST)")
    parser.add_argument("--openwrt-key-sha256", default=OPENWRT_KEY,
                        help="trusted SHA-256 fingerprint for the OpenWrt SSH service on port 2222")
    args = parser.parse_args()
    files = load_files()
    if args.check:
        for name, (data, _) in files.items():
            print(f"{hashlib.sha256(data).hexdigest()}  {name}")
        return
    if not args.host:
        parser.error("provide --host or set AIRFIBER_HOST")

    import paramiko

    class PinnedOpenWrt(paramiko.MissingHostKeyPolicy):
        def missing_host_key(self, client, hostname, key):
            if not args.openwrt_key_sha256 or fingerprint(key) != args.openwrt_key_sha256:
                raise paramiko.SSHException(f"OpenWrt key mismatch for {hostname}")

    password = getpass("Router SSH password: ")
    host = args.host
    with paramiko.SSHClient() as client:
        known_hosts = Path.home() / ".ssh" / "known_hosts"
        if known_hosts.is_file():
            client.load_host_keys(str(known_hosts))
        try:
            client.connect(host, port=22, username="root", password=password,
                           allow_agent=False, look_for_keys=False, timeout=4, banner_timeout=4)
        except (OSError, paramiko.SSHException) as exc:
            if isinstance(exc, paramiko.SSHException) and not (
                isinstance(exc, paramiko.ssh_exception.NoValidConnectionsError)
                or str(exc).startswith("Error reading SSH protocol banner")
            ):
                raise RuntimeError(f"Stock SSH authentication or host verification failed: {exc}") from exc
            print(f"Stock SSH unavailable ({type(exc).__name__}). Uploading through OpenWrt SSH.")
        else:
            upload(client, files, "/mnt/airfiber-manager", "/mnt/www", "/mnt/airfiber-backups")
            command(client, "set -e; /mnt/airfiber-manager/firewall panel; "
                            "if [ ! -e /etc/init.d/airfiber-manager.before-update ]; then "
                            "cp -p /etc/init.d/airfiber-manager /etc/init.d/airfiber-manager.before-update; fi; "
                            "cp -p /mnt/airfiber-manager/init /etc/init.d/airfiber-manager.next; "
                            "mv /etc/init.d/airfiber-manager.next /etc/init.d/airfiber-manager; "
                            "/etc/init.d/airfiber-manager restart")
            print("Restarted the manager. Check both panels from another device on your local network.")
            return

    with paramiko.SSHClient() as client:
        client.set_missing_host_key_policy(PinnedOpenWrt())
        client.connect(host, port=2222, username="root", password=password,
                       allow_agent=False, look_for_keys=False, timeout=7)
        upload(client, files, "/airfiber-manager", "/www", "/airfiber-backups")
    print("The page files are live. Restart the router once to reload the uplink script.")
    print("The startup-service change still requires stock SSH access. Rerun this updater over LAN Ethernet when port 22 is available.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Update stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
