#!/usr/bin/env python3
"""Isi kuesioner IPM/IPD SIAKAD ITS dari file nilai.yaml.

  ./ipd.py list                  status semua kuesioner (langsung dari situs)
  ./ipd.py sync                  buat file nilai.yaml untuk yang belum terisi
  ./ipd.py isi mk|dosen|semua    kirim nilai (minta konfirmasi dulu)
       --matkul TEKS             batasi ke mata kuliah yang namanya memuat TEKS
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from ipd_its.aplikasi import Aplikasi
from ipd_its.cookie import CookieChrome
from ipd_its.model import Gagal
from ipd_its.situs import Siakad

PROFIL = "Default"  # nama folder profil Chrome yang login ke SIAKAD
FOLDER_NILAI = Path(__file__).resolve().parent / "matkul"


def argumen():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("list", "sync", "isi"):
        s = sub.add_parser(c)
        if c == "isi":
            s.add_argument("target", choices=["mk", "dosen", "semua"])
        s.add_argument("--matkul", default="", metavar="TEKS")
    return ap.parse_args()


def main():
    a = argumen()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            ctx = browser.new_context()
            ctx.add_cookies(CookieChrome(PROFIL).ambil(Siakad.HOST))
            app = Aplikasi(Siakad(ctx.new_page()), FOLDER_NILAI, a.matkul)
            if a.cmd == "isi":
                app.isi(a.target)
            elif a.cmd == "sync":
                app.sync()
            else:
                app.list()
        except (Gagal, Error) as e:
            sys.exit(f"GAGAL: {e}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
