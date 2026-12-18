"""Takes the SIAKAD session from a Chrome profile that is already logged in."""
import hashlib
import json
import sqlite3
from pathlib import Path

import secretstorage
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .models import IpdError


class ChromeCookies:
    """Reads cookies for a single host; their values are never printed or stored."""

    ROOT = Path.home() / ".config/google-chrome"

    def __init__(self, profile):
        self.profile = self._find(profile)  # folder name, which stays the same if renamed in Chrome
        self.folder = self.ROOT / self.profile

    def _find(self, name):
        """Folder name of the profile whose folder or display name is `name`."""
        try:
            profiles = json.loads((self.ROOT / "Local State").read_text())["profile"]["info_cache"]
        except (OSError, ValueError, KeyError) as e:
            raise IpdError(f"Chrome's profile list could not be read: {e}") from None
        if name in profiles:
            return name
        matches = [f for f, p in profiles.items() if p.get("name", "").casefold() == name.casefold()]
        if len(matches) != 1:
            available = ", ".join(f"{p.get('name')} ({f})" for f, p in profiles.items())
            raise IpdError(f"{len(matches)} Chrome profiles are named '{name}'. Available: {available}")
        return matches[0]

    def load(self, host):
        version, rows = self._read_db(host)
        passwords = self._passwords()
        return [{"name": name, "value": self._decrypt(enc, h, version, passwords) if enc else plain,
                 "domain": h, "path": path, "secure": bool(secure)}
                for h, name, path, secure, enc, plain in rows]

    def _read_db(self, host):
        db = next((p for p in (self.folder / "Network/Cookies", self.folder / "Cookies") if p.exists()), None)
        if not db:
            raise IpdError(f"No cookie database in {self.folder}")
        domains = [host] + ["." + host.split(".", i)[i] for i in range(host.count("."))]
        con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)  # Chrome keeps this file locked
        try:
            version = int(con.execute("select value from meta where key='version'").fetchone()[0])
            return version, con.execute(
                "select host_key,name,path,is_secure,encrypted_value,value from cookies "
                f"where host_key in ({','.join('?' * len(domains))})", domains).fetchall()
        finally:
            con.close()

    @staticmethod
    def _passwords():
        passwords = {b"v10": b"peanuts"}
        item = next(secretstorage.search_items(secretstorage.dbus_init(), {"application": "chrome"}), None)
        if item:
            if item.is_locked():
                raise IpdError("The keyring is locked.")
            passwords[b"v11"] = item.get_secret()
        return passwords

    @staticmethod
    def _decrypt(enc, host, version, passwords):
        if enc[:3] not in passwords:
            raise IpdError("Chrome's cookie key was not found in the keyring.")
        key = hashlib.pbkdf2_hmac("sha1", passwords[enc[:3]], b"saltysalt", 1, 16)
        d = Cipher(algorithms.AES(key), modes.CBC(b" " * 16)).decryptor()
        data = d.update(enc[3:]) + d.finalize()
        data = data[:-data[-1]]
        if version >= 24:  # since v24, prefixed with the SHA-256 of the host
            if data[:32] != hashlib.sha256(host.encode()).digest():
                raise IpdError("Chrome's cookies could not be decrypted.")
            data = data[32:]
        return data.decode()
