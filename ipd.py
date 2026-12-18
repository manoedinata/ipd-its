#!/usr/bin/env python3
"""Isi kuesioner IPM/IPD SIAKAD ITS dari file nilai.yaml.

  ./ipd.py list                  status semua kuesioner (langsung dari situs)
  ./ipd.py sync                  buat file nilai.yaml untuk yang belum terisi
  ./ipd.py isi mk|dosen|semua    kirim nilai (minta konfirmasi dulu)
       --matkul TEKS             batasi ke mata kuliah yang namanya memuat TEKS
"""
import argparse
import hashlib
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import yaml

HOST = "akademik.its.ac.id"
URL = f"https://{HOST}/ipd_kuesionermk.php"
CHROME = Path.home() / ".config/google-chrome"
PROFIL = "Default"  # folder profil Chrome "Hendra"
MATKUL = Path(__file__).resolve().parent / "matkul"
MAX_KOMENTAR = 1000

# Dibandingkan dengan teks di situs sebelum mengirim, supaya nilai tidak salah pertanyaan.
TANYA_MK = [
    "Apakah Rencana Pembelajaran (RP) dijelaskan di awal perkuliahan dan dapat diakses melalui laman resmi Prodi/Departemen? Did the Learning Plan (RP) explained at the beginning of the course?",
    "Apakah Dosen melakukan remidi untuk perbaikan hasil asesmen? - Did the lecturer make remedies to improve assessment results?",
    "Apakah bentuk-bentuk student centered learning (SCL) digunakan dalam pembelajaran? Are forms of student centered learning (SCL) used in lecturing?",
    "Apakah penentuan waktu untuk mengerjakan tugas sesuai dengan beban sks mata kuliah? Is the time allotted for assignments in accordance with the credit load?",
    "Apakah tersedia buku/modul ajar/sumber belajar lain untuk mendukung ketercapaian Capaian Pembelajaran-Mata Kuliah (CP-MK)? Are there any books/teaching modules/other learning resources available to support the achievement of Course Learning Outcomes(CLO)",
    "Apakah jenis test/ujian /asesmen lain sesuai dengan pemenuhan Capaian Pembelajaran-Mata Kuliah (CP-MK)? Are other types of tests/exams/assessments in accordance with the fulfillment of Course Learning Outcomes (CP-MK)?",
    "Apakah diberikan umpan balik dari hasil asesmen? Is feedback provided on the assessment results?",
    "Apakah ringkasan materi pembelajaran diberikan di akhir pertemuan perkuliahan? Is a summary of the learning material provided at the end of the lecture?",
    "Apakah dilakukan remidi untuk perbaikan hasil asesmen? Is remedial work carried out to improve assessment results?",
    "Apakah pelaksanaan asesmen dan tugas sesuai dengan rencana assesmen dan evaluasi (RAE) dan rencana tugas (RT)? Is the implementation of assessments and tasks in accordance with the assessment and evaluation plan (RAE) and task plan (RT)?",
]
TANYA_DOSEN = [
    "Dosen melaksanakan pembelajaran sesuai dengan yang tertulis di rencana pembelajaran semester (RPS). The Lecturer implement the learning process according to what is written in the semester learning plan (RPS).",
    "Dosen membantu meningkatkan kemampuan mahasiswa untuk mencapai capaian pembelajaran-mata kuliah (CP-MK). The lecturer help to improve the ability of students to achieve the learning outcomes of the course (CLO).",
    "Dosen mampu berinteraksi secara aktif untuk mendapatkan hasil maksimal dalam pembelajaran, melalui media online dan/atau offline. The Lecturer able to interact actively to get maximum results in learning, through online and/or offline media.",
    "Dosen memberi motivasi kepada mahasiswa untuk belajar lebih lanjut secara mandiri dengan media online dan /atau offline. The Lecturer motivate students to study further independently using online and/or offline media.",
    "Dosen memberikan persepsi positif atas kemampuan mahasiswa saat berinteraksi secara online dan/atau offline. The Lecturer had a positive perception of students ability to interact with students both online and/ or offline",
    "Dosen membantu mahasiswa untuk meningkatkan rasa percaya diri, melalui media online dan /atau offline. The Lecturer helped student to improve the self confidence through online and / or offline media",
    "Dosen mampu menciptakan suasana pembelajaran yang menyenangkan, kolaboratif, kreatif dan efektif. The Lecturer are able to create a fun, collaborative, creative and effective learning atmosphere.",
    "Dosen memberikan kesempatan belajar yang sama tanpa membedakan latar belakang ekonomi, budaya, dan ras. The Lecturer provide equal learning opportunities without distinguishing between economic, cultural and racial backgrounds.",
    "Dosen menjamin keamanan, kenyamanan, dan pencegahan terhadap tindak kekerasan selama proses pembelajaran. The Lecturer guarantee safety, comfort, and prevention of violence during the learning process.",
    "Dosen melakukan penilaian pembelajaran secara transparan, obyektif, edukatif, otentik, dan akuntabel. The Lecturer used assessments in a transparent, objective, educational, authentic and accountable manner.",
]


class Gagal(Exception):
    pass


def rapi(teks):
    return " ".join(teks.split())


# ---------- sesi ----------

def ambil_cookie():
    """Cookie untuk HOST saja dari profil Chrome; nilainya tidak pernah dicetak atau disimpan."""
    import secretstorage
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    db = next((p for p in (CHROME / PROFIL / "Network/Cookies", CHROME / PROFIL / "Cookies") if p.exists()), None)
    if not db:
        raise Gagal(f"Database cookie tidak ada di {CHROME / PROFIL}")
    con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)  # Chrome mengunci file ini
    versi = int(con.execute("select value from meta where key='version'").fetchone()[0])
    induk = [HOST] + ["." + HOST.split(".", i)[i] for i in range(HOST.count("."))]
    baris = con.execute(
        "select host_key,name,path,is_secure,encrypted_value,value from cookies "
        f"where host_key in ({','.join('?' * len(induk))})", induk).fetchall()
    con.close()

    bus = secretstorage.dbus_init()
    rahasia = next(secretstorage.search_items(bus, {"application": "chrome"}), None)
    sandi = {b"v10": b"peanuts"}
    if rahasia:
        if rahasia.is_locked():
            raise Gagal("Keyring terkunci.")
        sandi[b"v11"] = rahasia.get_secret()

    hasil = []
    for host, nama, path, aman, enc, polos in baris:
        if enc:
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
            polos = data.decode()
        hasil.append({"name": nama, "value": polos, "domain": host, "path": path, "secure": bool(aman)})
    return hasil


def buka(page, url=URL, penanda="#sipform"):
    page.goto(url)
    if urlparse(page.url).hostname != HOST or not page.locator(penanda).count():
        raise Gagal(f"Sesi SIAKAD habis. Buka {URL} di Chrome sampai tabelnya tampil, "
                    "tunggu 30 detik, lalu ulangi.")


# ---------- membaca situs ----------

def periode(page):
    return "-".join(page.locator(s).input_value() for s in ("#thnAjaran", "#semesterTerm"))


def daftar(page):
    """[{kode, nama, nilai_option, dosen: [nama bergelar]}] dari tabel riwayat dan dropdown."""
    buka(page)
    hasil = []
    for sel in page.locator("table.GridStyle_yudisium tr").evaluate_all(
            "rs => rs.map(r => [...r.cells].map(c => c.innerText.trim()))"):
        if len(sel) != 6 or sel[0] == "NO":
            continue
        _, kode, nama, dosen = map(rapi, sel[:4])
        if kode:
            hasil.append({"kode": kode, "nama": nama, "dosen": []})
        if dosen != "TEAM TEACHING":
            hasil[-1]["dosen"].append(dosen)
    opsi = page.locator("#mk_kuesioner option").evaluate_all("os => os.map(o => [o.value, o.text])")
    for mk in hasil:
        cocok = [v for v, t in opsi if v and t.strip().startswith(mk["kode"] + " ")]
        if len(cocok) != 1:
            raise Gagal(f"{mk['kode']}: ada {len(cocok)} pilihan di dropdown, seharusnya 1.")
        mk["nilai_option"] = cocok[0]
    return hasil


def pilih_mk(page, mk):
    """Pilih mata kuliah; True jika kuesioner MK sudah terisi. Situs menyimpan pilihan di sesi."""
    buka(page)
    with page.expect_navigation():
        page.evaluate("""v => { const f = document.forms.sipform;
            f.act.value = 'mkchange'; f.mk_kuesioner.value = v; f.submit(); }""", mk["nilai_option"])
    judul = page.locator("#form2 h3")
    if not judul.count() or not rapi(judul.first.inner_text()).startswith(mk["kode"] + " "):
        raise Gagal(f"{mk['nama']}: situs menampilkan mata kuliah lain.")
    if page.locator("input[name=MK1]").count():
        return False
    if "Anda sudah mengisi kuesioner untuk matakuliah ini" in page.locator("#form2").inner_text():
        return True
    raise Gagal(f"{mk['nama']}: halaman tidak dikenali.")


def cocokkan(polos, bergelar):
    """Nama tanpa gelar (form) -> nama bergelar (tabel). Harus tepat satu yang cocok."""
    kata = lambda s: set(re.findall(r"[^\W_]+", s.lower()))
    cocok = [b for b in bergelar if kata(polos) <= kata(b)]
    if len(cocok) != 1:
        raise Gagal(f"Nama dosen '{polos}' cocok dengan {len(cocok)} dari {bergelar}")
    return cocok[0]


def status_dosen(page, mk):
    """{nama bergelar: url form, atau None jika sudah terisi}. Halaman MK terisi harus sedang terbuka."""
    hasil = {}
    for teks, href in page.locator("#form2 table.FilterBox tr").evaluate_all(
            "rs => rs.map(r => [r.cells[0].innerText, r.querySelector('a')?.getAttribute('href') ?? null])"):
        nama = cocokkan(rapi(teks).split(" - ", 1)[-1], mk["dosen"])
        if nama in hasil:
            raise Gagal(f"{mk['nama']}: dua baris cocok dengan {nama}")
        hasil[nama] = urljoin(URL, href) if href else None
    if set(hasil) != set(mk["dosen"]):
        raise Gagal(f"{mk['nama']}: daftar dosen di form berbeda dengan di tabel.")
    return hasil


def baca_status(page, mk):
    mk["mk_ok"] = pilih_mk(page, mk)
    mk["url"] = status_dosen(page, mk) if mk["mk_ok"] else dict.fromkeys(mk["dosen"], "")


# ---------- file nilai ----------

def berkas(mk, dosen=None):
    d = MATKUL / mk["nama"].replace("/", "-")
    return (d / dosen.replace("/", "-") if dosen else d) / "nilai.yaml"


def buat_berkas(mk, per, dosen=None):
    f = berkas(mk, dosen)
    if f.exists():
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    isi = {"periode": per,
           "penilaian": [{"tanya": t, "nilai": None} for t in (TANYA_DOSEN if dosen else TANYA_MK)],
           "komentar": ""}
    f.write_text(f"# {mk['kode']} {mk['nama']}{' / ' + dosen if dosen else ''}\n"
                 "# Ganti null dengan: 1=Kurang 2=Cukup 3=Baik 4=Sangat Baik\n"
                 f"# komentar wajib diisi, maksimal {MAX_KOMENTAR} karakter\n"
                 + yaml.safe_dump(isi, allow_unicode=True, sort_keys=False, width=100000))
    return True


def baca_berkas(f, per, tanya):
    """(daftar nilai, komentar); ValueError berisi alasan jika belum siap dikirim."""
    if not f.exists():
        raise ValueError("file belum ada, jalankan sync")
    try:
        d = yaml.safe_load(f.read_text())
        butir = [(rapi(p["tanya"]), p["nilai"]) for p in d["penilaian"]]
        komentar = str(d["komentar"] or "").strip()
        per_file = d["periode"]
    except (yaml.YAMLError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"format rusak: {e}") from None
    if per_file != per:
        raise ValueError(f"periode {per_file}, sedangkan situs {per}")
    if [t for t, _ in butir] != tanya:
        raise ValueError("teks pertanyaan berubah")
    kosong = [i for i, (_, n) in enumerate(butir, 1) if type(n) is not int or n not in (1, 2, 3, 4)]
    if kosong:
        raise ValueError(f"nilai belum 1-4 di nomor {', '.join(map(str, kosong))}")
    if not komentar:
        raise ValueError("komentar kosong")
    if len(komentar) > MAX_KOMENTAR:
        raise ValueError(f"komentar {len(komentar)} karakter")
    return [n for _, n in butir], komentar


# ---------- mengirim ----------

def kirim(page, awalan, tanya, nilai, komentar):
    di_situs = [rapi(t) for t in page.locator("#form2 td > div[style*='bold']").all_inner_texts()]
    radio = set(page.locator("#form2 input[type=radio]").evaluate_all("es => es.map(e => e.name)"))
    if di_situs != tanya or radio != {f"{awalan}{i}" for i in range(1, len(tanya) + 1)}:
        raise Gagal("Pertanyaan di situs berbeda dengan di script. Tidak ada yang dikirim.")
    for i, n in enumerate(nilai, 1):
        page.locator(f"#form2 input[name={awalan}{i}][value='{n}']").check()
    page.locator("#txtKomentar").fill(komentar)
    page.locator("#chkPermanent").check()
    with page.expect_navigation():
        page.locator("#form2 input[type=submit]").click()


def isi_mk(page, mk, data):
    if pilih_mk(page, mk):
        raise Gagal(f"{mk['nama']}: sudah terisi.")
    kirim(page, "MK", TANYA_MK, *data)
    if not pilih_mk(page, mk):
        raise Gagal(f"{mk['nama']}: sudah dikirim, tetapi situs masih menandai belum. Cek manual.")


def isi_dosen(page, mk, dosen, data):
    if not pilih_mk(page, mk):
        raise Gagal(f"{mk['nama']}: kuesioner MK harus terisi dulu.")
    url = status_dosen(page, mk)[dosen]
    if not url:
        raise Gagal(f"{dosen}: sudah terisi.")
    nip = parse_qs(urlparse(url).query).get("nip", [""])[0]
    buka(page, url, "#form2")
    judul = rapi(" ".join(page.locator("#form2 h3").all_inner_texts()))
    if not nip or f"[{nip}]" not in judul or mk["nama"] not in judul:
        raise Gagal(f"{dosen}: form yang terbuka bukan milik dosen ini.")
    kirim(page, "DO", TANYA_DOSEN, *data)
    if not pilih_mk(page, mk) or status_dosen(page, mk)[dosen]:
        raise Gagal(f"{dosen}: sudah dikirim, tetapi situs masih menandai belum. Cek manual.")


# ---------- perintah ----------

def perintah_list(page, mks):
    tanda = lambda ok: "OK   " if ok else "BELUM"
    for mk in mks:
        baca_status(page, mk)
        print(f"{tanda(mk['mk_ok'])}  {mk['kode']} {mk['nama']}")
        for d, url in mk["url"].items():
            print(f"  {tanda(url is None)}  {d}")


def perintah_sync(page, mks):
    per = periode(page)
    for mk in mks:
        baca_status(page, mk)
        perlu = ([] if mk["mk_ok"] else [None]) + [d for d, url in mk["url"].items() if url is not None]
        for d in perlu:
            print("dibuat  " if buat_berkas(mk, per, d) else "sudah ada", berkas(mk, d))


def perintah_isi(page, mks, target, tanya=input):
    per = periode(page)
    antre, mk_siap = [], set()
    for mk in mks:
        baca_status(page, mk)
        calon = [None] if target != "dosen" and not mk["mk_ok"] else []
        if target != "mk":
            calon += [d for d, url in mk["url"].items() if url is not None]
        if mk["mk_ok"]:
            mk_siap.add(mk["kode"])
        for d in calon:
            label = mk["nama"] + (f" / {d}" if d else "")
            try:
                data = baca_berkas(berkas(mk, d), per, TANYA_DOSEN if d else TANYA_MK)
                if d and mk["kode"] not in mk_siap:
                    raise ValueError("kuesioner MK harus terisi dulu")
            except ValueError as e:
                print(f"LEWATI  {label}: {e}")
                continue
            if not d:
                mk_siap.add(mk["kode"])
            antre.append((mk, d, data, label))
    if not antre:
        print("Tidak ada yang siap dikirim.")
        return
    print()
    for _, _, (nilai, komentar), label in antre:
        print(f"KIRIM   {label}\n        nilai {' '.join(map(str, nilai))} | {komentar}")
    print(f"\n{len(antre)} kuesioner. Setelah dikirim TIDAK BISA diubah.")
    if tanya("Ketik 'ya' untuk mengirim: ").strip().lower() != "ya":
        print("Batal, tidak ada yang dikirim.")
        return
    for mk, d, data, label in antre:  # galat pertama menghentikan semuanya
        isi_dosen(page, mk, d, data) if d else isi_mk(page, mk, data)
        print("TERKIRIM", label)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("list", "sync", "isi"):
        s = sub.add_parser(c)
        if c == "isi":
            s.add_argument("target", choices=["mk", "dosen", "semua"])
        s.add_argument("--matkul", default="", metavar="TEKS")
    a = ap.parse_args()

    from playwright.sync_api import Error, sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        try:
            ctx = browser.new_context()
            ctx.add_cookies(ambil_cookie())
            page = ctx.new_page()
            mks = [m for m in daftar(page) if a.matkul.lower() in m["nama"].lower()]
            if not mks:
                raise Gagal("Tidak ada mata kuliah yang cocok.")
            if a.cmd == "isi":
                perintah_isi(page, mks, a.target)
            else:
                {"list": perintah_list, "sync": perintah_sync}[a.cmd](page, mks)
        except (Gagal, Error) as e:
            sys.exit(f"GAGAL: {e}")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
