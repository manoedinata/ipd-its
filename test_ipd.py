"""Uji alur lengkap terhadap situs tiruan. Semua request dicegat, tidak ada yang sampai ke ITS."""
import tempfile
from urllib.parse import parse_qs, urlparse

import yaml
from playwright.sync_api import sync_playwright

from ipd_its.aplikasi import Aplikasi
from ipd_its.model import Gagal, Kuesioner
from ipd_its.pertanyaan import TANYA_DOSEN, TANYA_MK
from ipd_its.situs import Siakad

DOSEN = {"111": ("Budi Santoso", "Dr. Budi Santoso, M.Kom."), "222": ("Ani Wijaya", "Ani Wijaya, S.T.")}
terkirim, pilihan = {}, {"mk": "", "nip": ""}


def form(awalan, tanya):
    return '<input type="hidden" name="act" id="act" value="inputKuesioner"><table class="FilterBox">' + "".join(
        f'<tr><td>{i}</td><td><div style="font-weight:bold">{t}</div>'
        + "".join(f'<input type="radio" name="{awalan}{i}" value="{n}">' for n in range(1, 5)) + "</td></tr>"
        for i, t in enumerate(tanya, 1)) + """</table><textarea name="txtKomentar" id="txtKomentar"></textarea>
        <input type="checkbox" name="chkPermanent" id="chkPermanent" value="1"><input type="submit" name="button">"""


def situs(route, req):
    u = urlparse(req.url)
    data = {k: v[0] for k, v in parse_qs(req.post_data or "").items()}
    di_dosen = u.path.endswith("ipd_kuesionerdosen.php")
    if di_dosen and u.query:
        pilihan["nip"] = parse_qs(u.query)["nip"][0]
    if data.get("act") == "mkchange":
        pilihan["mk"] = data["mk_kuesioner"]
    if data.get("act") == "inputKuesioner":
        terkirim[pilihan["nip"] if di_dosen else "mk"] = data
    if di_dosen:
        isi = f"<h3>X1 - Uji / Coba [A]</h3><h3>{DOSEN[pilihan['nip']][0]} [{pilihan['nip']}]</h3>" + form("DO", TANYA_DOSEN)
        # seperti situs asli: halaman dosen tidak punya #sipform
        return route.fulfill(content_type="text/html", body=f'<form id="form2" name="form2" method="post">{isi}</form>')
    if not pilihan["mk"]:
        isi = ""
    elif "mk" not in terkirim:
        isi = "<h3>XX1 - Uji / Coba [A]</h3>" + form("MK", TANYA_MK)
    else:
        isi = ("<h3>XX1 - Uji / Coba [A]</h3>Anda sudah mengisi kuesioner untuk matakuliah ini<table class='FilterBox'>"
               + "".join(f"<tr><td>{n} - {d[0]}</td><td>" + ("[Kuesioner sudah dilakukan]" if n in terkirim else
                         f"<a href='ipd_kuesionerdosen.php?nip={n}'>Isi Kuesioner</a>") + "</td></tr>"
                         for n, d in DOSEN.items()) + "</table>")
    route.fulfill(content_type="text/html", body=f"""<form id="sipform" name="sipform" method="post">
        <select name="semesterTerm" id="semesterTerm"><option value="1" selected></select>
        <select name="thnAjaran" id="thnAjaran"><option selected>2026</select><input type="hidden" name="act" id="act">
        <select name="mk_kuesioner" id="mk_kuesioner"><option><option value="V1">XX1 - Uji / Coba [A] -- B</select></form>
        <table class="GridStyle_yudisium"><tr><td>1<td>XX1<td>Uji / Coba<td>TEAM TEACHING<td><td></tr>"""
        + "".join(f"<tr><td><td><td><td>{d[1]}<td>BELUM<td>BELUM</tr>" for d in DOSEN.values())
        + f'</table><form id="form2" name="form2" method="post">{isi}</form>')


def isi_berkas(f, nilai, komentar):
    d = yaml.safe_load(f.read_text())
    for p, n in zip(d["penilaian"], nilai):
        p["nilai"] = n
    d["komentar"] = komentar
    f.write_text(yaml.safe_dump(d, allow_unicode=True))


with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    page = p.chromium.launch(channel="chrome", headless=True).new_page()
    page.route("**/*", situs)
    jawab = "ya"
    app = Aplikasi(Siakad(page), tmp, tanya=lambda _: jawab)
    mk = app.mks[0]
    f_mk, f_budi, f_ani = (app.nilai.path(Kuesioner(mk, d)) for d in (None, *mk.dosen))
    app.sync()
    n_mk, n_budi = [1, 2, 3, 4, 1, 2, 3, 4, 1, 2], [4, 3, 2, 1, 4, 3, 2, 1, 4, 3]

    app.isi("semua")  # semua masih null
    assert not terkirim
    isi_berkas(f_budi, n_budi, "baik & jelas")
    app.isi("dosen")  # MK belum terisi
    assert not terkirim
    isi_berkas(f_mk, n_mk, "oke")
    app.sync()  # tidak boleh menimpa isian
    jawab = ""  # tidak dikonfirmasi
    app.isi("semua")
    assert not terkirim
    jawab = "ya"
    app.isi("semua")
    assert set(terkirim) == {"mk", "111"}  # Ani masih kosong, dilewati
    assert [terkirim["mk"][f"MK{i}"] for i in range(1, 11)] == list(map(str, n_mk))
    assert [terkirim["111"][f"DO{i}"] for i in range(1, 11)] == list(map(str, n_budi))
    assert terkirim["111"]["txtKomentar"] == "baik & jelas" and terkirim["111"]["chkPermanent"] == "1"

    # pertanyaan di situs berubah: harus menolak tanpa mengirim
    isi_berkas(f_ani, n_budi, "ok")
    form_asli = form
    form = lambda awalan, tanya: form_asli(awalan, tanya[::-1])
    try:
        app.isi("dosen")
        raise SystemExit("seharusnya gagal")
    except Gagal as e:
        assert "berbeda" in str(e)
    assert "222" not in terkirim
print("SEMUA LULUS")
