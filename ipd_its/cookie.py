"""Mengambil sesi SIAKAD dari profil Chrome yang sudah login."""
import hashlib
import sqlite3
from pathlib import Path

import secretstorage
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .model import Gagal


class CookieChrome:
    """Membaca cookie untuk satu host saja; nilainya tidak pernah dicetak atau disimpan."""

    AKAR = Path.home() / ".config/google-chrome"

    def __init__(self, profil):
        self.folder = self.AKAR / profil

    def ambil(self, host):
        versi, baris = self._baca_db(host)
        sandi = self._sandi()
        return [{"name": nama, "value": self._dekripsi(enc, h, versi, sandi) if enc else polos,
                 "domain": h, "path": path, "secure": bool(aman)}
                for h, nama, path, aman, enc, polos in baris]

    def _baca_db(self, host):
        db = next((p for p in (self.folder / "Network/Cookies", self.folder / "Cookies") if p.exists()), None)
        if not db:
            raise Gagal(f"Database cookie tidak ada di {self.folder}")
        induk = [host] + ["." + host.split(".", i)[i] for i in range(host.count("."))]
        con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)  # Chrome mengunci file ini
        try:
            versi = int(con.execute("select value from meta where key='version'").fetchone()[0])
            return versi, con.execute(
                "select host_key,name,path,is_secure,encrypted_value,value from cookies "
                f"where host_key in ({','.join('?' * len(induk))})", induk).fetchall()
        finally:
            con.close()

    @staticmethod
    def _sandi():
        sandi = {b"v10": b"peanuts"}
        rahasia = next(secretstorage.search_items(secretstorage.dbus_init(), {"application": "chrome"}), None)
        if rahasia:
            if rahasia.is_locked():
                raise Gagal("Keyring terkunci.")
            sandi[b"v11"] = rahasia.get_secret()
        return sandi

    @staticmethod
    def _dekripsi(enc, host, versi, sandi):
        if enc[:3] not in sandi:
            raise Gagal("Kunci cookie Chrome tidak ditemukan di keyring.")
        kunci = hashlib.pbkdf2_hmac("sha1", sandi[enc[:3]], b"saltysalt", 1, 16)
        d = Cipher(algorithms.AES(kunci), modes.CBC(b" " * 16)).decryptor()
        data = d.update(enc[3:]) + d.finalize()
        data = data[:-data[-1]]
        if versi >= 24:  # sejak v24 diawali SHA-256 dari host
            if data[:32] != hashlib.sha256(host.encode()).digest():
                raise Gagal("Cookie Chrome tidak bisa didekripsi.")
            data = data[32:]
        return data.decode()
