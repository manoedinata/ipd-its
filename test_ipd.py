"""Tests the whole flow against a fake site. Every request is intercepted; none reach ITS."""
import json
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml
from playwright.sync_api import sync_playwright

from ipd_its.app import App
from ipd_its.cookies import ChromeCookies
from ipd_its.models import IpdError, Questionnaire
from ipd_its.questions import LECTURER_QUESTIONS_S1, LECTURER_QUESTIONS_S2
from ipd_its.site import Siakad

LECTURERS = {"111": ("Budi Santoso", "Dr. Budi Santoso, M.Kom."), "222": ("Ani W", "Ani Wijaya, S.T.")}
COURSE_QUESTIONS = [f"Pertanyaan {i}?" for i in range(1, 11)]
programme = "S-1 UJI"
submitted, selected = {}, {"course": "", "nip": ""}


def form(prefix, questions):
    return '<input type="hidden" name="act" id="act" value="inputKuesioner"><table class="FilterBox">' + "".join(
        f'<tr><td>{i}</td><td><div style="font-weight:bold">{q}</div>'
        + "".join(f'<input type="radio" name="{prefix}{i}" value="{n}">' for n in range(1, 5)) + "</td></tr>"
        for i, q in enumerate(questions, 1)) + """</table><textarea name="txtKomentar" id="txtKomentar"></textarea>
        <input type="checkbox" name="chkPermanent" id="chkPermanent" value="1"><input type="submit" name="button">"""


def fake_site(route, req):
    url = urlparse(req.url)
    data = {k: v[0] for k, v in parse_qs(req.post_data or "").items()}
    on_lecturer_page = url.path.endswith("ipd_kuesionerdosen.php")
    if on_lecturer_page and url.query:
        selected["nip"] = parse_qs(url.query)["nip"][0]
    if data.get("act") == "mkchange":
        selected["course"] = data["mk_kuesioner"]
    if data.get("act") == "inputKuesioner":
        submitted[selected["nip"] if on_lecturer_page else "course"] = data
    if on_lecturer_page:
        nip = selected["nip"]
        body = f"<h3>X1 - Uji / Coba [A]</h3><h3>{LECTURERS[nip][0]} [{nip}]</h3>" + (
            "Anda sudah mengisi kuesioner untuk dosen di matakuliah ini" if nip in submitted
            else form("DO", LECTURER_QUESTIONS_S1))
        # like the real site: the lecturer page has no #sipform
        return route.fulfill(content_type="text/html", body=f'<form id="form2" name="form2" method="post">{body}</form>')
    if not selected["course"]:
        body = ""
    elif "course" not in submitted:
        body = "<h3>XX1 - Uji / Coba [A]</h3>" + form("MK", COURSE_QUESTIONS)
    else:
        body = ("<h3>XX1 - Uji / Coba [A]</h3>Anda sudah mengisi kuesioner untuk matakuliah ini<table class='FilterBox'>"
                + "".join(f"<tr><td>{nip} - {names[0]}</td><td>" + (
                    # like the real site: the course page may keep linking to a filled form (here 111)
                    "[Kuesioner sudah dilakukan]" if nip in submitted and nip != "111" else
                    f"<a href='ipd_kuesionerdosen.php?nip={nip}'>Isi Kuesioner</a>") + "</td></tr>"
                    for nip, names in LECTURERS.items()) + "</table>")
    route.fulfill(content_type="text/html", body=f"""<p>User ID: 5000, Tes Hak Akses: -</p><select id="sJur"><option selected>1 - {programme}</select><form id="sipform" name="sipform" method="post">
        <select name="semesterTerm" id="semesterTerm"><option value="1" selected></select>
        <select name="thnAjaran" id="thnAjaran"><option selected>2026</select><input type="hidden" name="act" id="act">
        <select name="mk_kuesioner" id="mk_kuesioner"><option><option value="V1">XX1 - Uji / Coba [A] -- B</select></form>
        <table class="GridStyle_yudisium"><tr><td>1<td>XX1<td>Uji / Coba<td>TEAM TEACHING<td><td></tr>"""
        + "".join(f"<tr><td><td><td><td>{names[1]}<td>BELUM<td>BELUM</tr>" for names in LECTURERS.values())
        + f'</table><form id="form2" name="form2" method="post">{body}</form>')


def fill(f, ratings, comment):
    data = yaml.safe_load(f.read_text())
    for item, rating in zip(data["penilaian"], ratings):
        item["nilai"] = rating
    data["komentar"] = comment
    f.write_text(yaml.safe_dump(data, allow_unicode=True))


with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    page = p.chromium.launch(channel="chrome", headless=True).new_page()
    page.route("**/*", fake_site)
    answer = "yes"
    app = App(Siakad(page), tmp, ask=lambda _: answer)
    assert app.account == "5000, Tes"
    programme = "S-2 UJI"
    assert Siakad(page).courses()[0].lecturer_questions == LECTURER_QUESTIONS_S2
    programme = "S-1 UJI"
    course = app.courses[0]
    course_file, budi_file, ani_file = (app.store.path(Questionnaire(course, n)) for n in (None, *course.lecturers))
    app.sync()
    course_ratings, budi_ratings = [1, 2, 3, 4, 1, 2, 3, 4, 1, 2], [4, 3, 2, 1, 4, 3, 2, 1, 4, 3]

    app.submit("semua")  # everything is still null
    assert not submitted
    fill(budi_file, budi_ratings, "baik & jelas")
    app.submit("dosen")  # the course is not filled yet
    assert not submitted
    fill(course_file, course_ratings, "oke")
    app.sync()  # must not overwrite filled files
    answer = ""  # not confirmed
    app.submit("semua")
    assert not submitted
    answer = "yes"
    app.submit("semua")
    assert set(submitted) == {"course", "111"}  # Ani is still empty, so skipped
    assert [submitted["course"][f"MK{i}"] for i in range(1, 11)] == list(map(str, course_ratings))
    assert [submitted["111"][f"DO{i}"] for i in range(1, 11)] == list(map(str, budi_ratings))
    assert submitted["111"]["txtKomentar"] == "baik & jelas" and submitted["111"]["chkPermanent"] == "1"

    # the questions on the site changed: must refuse without submitting
    fill(ani_file, budi_ratings, "ok")
    original_form = form
    form = lambda prefix, questions: original_form(prefix, questions[::-1])
    try:
        app.submit("dosen")
        raise SystemExit("should have failed")
    except IpdError as e:
        assert "differ" in str(e)
    assert "222" not in submitted
# profiles are found by folder or display name, and unknown names are refused
with tempfile.TemporaryDirectory() as tmp:
    ChromeCookies.ROOT = Path(tmp)
    cache = {"Default": {"name": "Me"}, "Profile 5": {"name": "Budi"}}
    (Path(tmp) / "Local State").write_text(json.dumps({"profile": {"info_cache": cache}}))
    assert [ChromeCookies(n).profile for n in ("Default", "budi", "Profile 5")] == ["Default", "Profile 5", "Profile 5"]
    try:
        ChromeCookies("Ani")
        raise SystemExit("should have failed")
    except IpdError as e:
        assert "Budi (Profile 5)" in str(e)
print("ALL PASSED")
