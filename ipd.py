#!/usr/bin/env python3
"""Fill in the ITS SIAKAD IPM/IPD questionnaires from nilai.yaml files.

  ./ipd.py list                  show the live status of every questionnaire
  ./ipd.py sync                  create nilai.yaml files for unfilled ones
  ./ipd.py isi mk|dosen|semua    submit course / lecturer / all ratings (asks first)
       --matkul TEXT             only courses whose name contains TEXT
       --profile NAME            Chrome profile to use, by display or folder name
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from ipd_its.app import App
from ipd_its.cookies import ChromeCookies
from ipd_its.models import IpdError
from ipd_its.site import Siakad

DEFAULT_PROFILE = "Default"  # folder name of the Chrome profile used without --profile
ROOT = Path(__file__).resolve().parent


def ratings_dir(profile):
    """Each profile has its own ratings, so one person's are never submitted for another."""
    return ROOT / "matkul" if profile == DEFAULT_PROFILE else ROOT / "profiles" / profile / "matkul"


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("list", "sync", "isi"):
        s = sub.add_parser(name)
        if name == "isi":
            s.add_argument("target", choices=["mk", "dosen", "semua"])
        s.add_argument("--matkul", default="", metavar="TEXT")
        s.add_argument("--profile", default=DEFAULT_PROFILE, metavar="NAME")
    return ap.parse_args()


def main():
    args = parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            ctx = browser.new_context()
            cookies = ChromeCookies(args.profile)
            ctx.add_cookies(cookies.load(Siakad.HOST))
            app = App(Siakad(ctx.new_page()), ratings_dir(cookies.profile), args.matkul)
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
