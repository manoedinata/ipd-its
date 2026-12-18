#!/usr/bin/env python3
"""Fill in the ITS SIAKAD IPM/IPD questionnaires from nilai.yaml files.

  ./ipd.py list                  show the live status of every questionnaire
  ./ipd.py sync                  create nilai.yaml files for unfilled ones
  ./ipd.py isi mk|dosen|semua    submit course / lecturer / all ratings (asks first)
       --matkul TEXT             only courses whose name contains TEXT
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from ipd_its.app import App
from ipd_its.cookies import ChromeCookies
from ipd_its.models import IpdError
from ipd_its.site import Siakad

PROFILE = "Default"  # folder name of the Chrome profile logged in to SIAKAD
RATINGS_DIR = Path(__file__).resolve().parent / "matkul"


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("list", "sync", "isi"):
        s = sub.add_parser(name)
        if name == "isi":
            s.add_argument("target", choices=["mk", "dosen", "semua"])
        s.add_argument("--matkul", default="", metavar="TEXT")
    return ap.parse_args()


def main():
    args = parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            ctx = browser.new_context()
            ctx.add_cookies(ChromeCookies(PROFILE).load(Siakad.HOST))
            app = App(Siakad(ctx.new_page()), RATINGS_DIR, args.matkul)
            if args.command == "isi":
                app.submit(args.target)
            elif args.command == "sync":
                app.sync()
            else:
                app.list()
        except (IpdError, Error) as e:
            sys.exit(f"FAILED: {e}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
