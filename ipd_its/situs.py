"""Membaca dan mengirim kuesioner di SIAKAD lewat halaman Playwright."""
import re
from urllib.parse import parse_qs, urljoin, urlparse

from .model import Gagal, MataKuliah, rapi


class Siakad:
    HOST = "akademik.its.ac.id"
    URL = f"https://{HOST}/ipd_kuesionermk.php"

    def __init__(self, page):
        self.page = page

    # ---------- membaca ----------

    def daftar(self):
        """Semua mata kuliah periode aktif, lengkap dengan nama dosen dari tabel riwayat."""
        self._buka()
        hasil = []
        for sel in self.page.locator("table.GridStyle_yudisium tr").evaluate_all(
                "rs => rs.map(r => [...r.cells].map(c => c.innerText.trim()))"):
            if len(sel) != 6 or sel[0] == "NO":
                continue
            _, kode, nama, dosen = map(rapi, sel[:4])
            if kode:
                hasil.append(MataKuliah(kode, nama))
            if dosen != "TEAM TEACHING":
                hasil[-1].dosen.append(dosen)
        opsi = self.page.locator("#mk_kuesioner option").evaluate_all("os => os.map(o => [o.value, o.text])")
        for mk in hasil:
            cocok = [v for v, t in opsi if v and t.strip().startswith(mk.kode + " ")]
            if len(cocok) != 1:
                raise Gagal(f"{mk.kode}: ada {len(cocok)} pilihan di dropdown, seharusnya 1.")
            mk.opsi = cocok[0]
        return hasil

    def periode(self):
        """Misalnya 2026-1. Halaman kuesioner MK harus sedang terbuka."""
        return "-".join(self.page.locator(s).input_value() for s in ("#thnAjaran", "#semesterTerm"))

    def perbarui_status(self, mk):
        """Isi status `mk` langsung dari form, karena tabel riwayat telat sampai 1 jam."""
        mk.terisi = self._pilih(mk)
        mk.dosen_terisi = {d for d, url in self._url_dosen(mk).items() if not url} if mk.terisi else set()

    # ---------- mengirim ----------

    def kirim(self, k, nilai, komentar):
        """Kirim satu kuesioner lalu pastikan situs mencatatnya. Tidak bisa dibatalkan."""
        self._buka_form(k)
        self._isi_form(k, nilai, komentar)
        self.perbarui_status(k.mk)
        if not (k.dosen in k.mk.dosen_terisi if k.dosen else k.mk.terisi):
            raise Gagal(f"{k.label}: sudah dikirim, tetapi situs masih menandai belum. Cek manual.")

    def _buka_form(self, k):
        terisi = self._pilih(k.mk)
        if not k.dosen:
            if terisi:
                raise Gagal(f"{k.label}: sudah terisi.")
            return
        if not terisi:
            raise Gagal(f"{k.mk.nama}: kuesioner MK harus terisi dulu.")
        url = self._url_dosen(k.mk)[k.dosen]
        if not url:
            raise Gagal(f"{k.label}: sudah terisi.")
        nip = parse_qs(urlparse(url).query).get("nip", [""])[0]
        self._buka(url, "#form2")
        judul = rapi(" ".join(self.page.locator("#form2 h3").all_inner_texts()))
        if not nip or f"[{nip}]" not in judul or k.mk.nama not in judul:
            raise Gagal(f"{k.label}: form yang terbuka bukan milik dosen ini.")

    def _isi_form(self, k, nilai, komentar):
        page = self.page
        di_situs = [rapi(t) for t in page.locator("#form2 td > div[style*='bold']").all_inner_texts()]
        radio = set(page.locator("#form2 input[type=radio]").evaluate_all("es => es.map(e => e.name)"))
        if di_situs != k.tanya or radio != {f"{k.awalan}{i}" for i in range(1, len(k.tanya) + 1)}:
            raise Gagal("Pertanyaan di situs berbeda dengan di script. Tidak ada yang dikirim.")
        for i, n in enumerate(nilai, 1):
            page.locator(f"#form2 input[name={k.awalan}{i}][value='{n}']").check()
        page.locator("#txtKomentar").fill(komentar)
        page.locator("#chkPermanent").check()
        with page.expect_navigation():
            page.locator("#form2 input[type=submit]").click()

    # ---------- navigasi ----------

    def _buka(self, url=URL, penanda="#sipform"):
        self.page.goto(url)
        if urlparse(self.page.url).hostname != self.HOST or not self.page.locator(penanda).count():
            raise Gagal(f"Sesi SIAKAD habis. Buka {self.URL} di Chrome sampai tabelnya tampil, "
                        "tunggu 30 detik, lalu ulangi.")

    def _pilih(self, mk):
        """Pilih mata kuliah; True jika kuesioner MK sudah terisi. Situs menyimpan pilihan di sesi."""
        self._buka()
        with self.page.expect_navigation():
            self.page.evaluate("""v => { const f = document.forms.sipform;
                f.act.value = 'mkchange'; f.mk_kuesioner.value = v; f.submit(); }""", mk.opsi)
        judul = self.page.locator("#form2 h3")
        if not judul.count() or not rapi(judul.first.inner_text()).startswith(mk.kode + " "):
            raise Gagal(f"{mk.nama}: situs menampilkan mata kuliah lain.")
        if self.page.locator("input[name=MK1]").count():
            return False
        if "Anda sudah mengisi kuesioner untuk matakuliah ini" in self.page.locator("#form2").inner_text():
            return True
        raise Gagal(f"{mk.nama}: halaman tidak dikenali.")

    def _url_dosen(self, mk):
        """{nama dosen: url form, atau None jika sudah terisi}. Halaman MK terisi harus sedang terbuka."""
        hasil = {}
        for teks, href in self.page.locator("#form2 table.FilterBox tr").evaluate_all(
                "rs => rs.map(r => [r.cells[0].innerText, r.querySelector('a')?.getAttribute('href') ?? null])"):
            nama = self._cocokkan(rapi(teks).split(" - ", 1)[-1], mk.dosen)
            if nama in hasil:
                raise Gagal(f"{mk.nama}: dua baris cocok dengan {nama}")
            hasil[nama] = urljoin(self.URL, href) if href else None
        if set(hasil) != set(mk.dosen):
            raise Gagal(f"{mk.nama}: daftar dosen di form berbeda dengan di tabel.")
        return hasil

    @staticmethod
    def _cocokkan(polos, bergelar):
        """Nama tanpa gelar (form) -> nama bergelar (tabel). Harus tepat satu yang cocok."""
        def kata(s):
            return set(re.findall(r"[^\W_]+", s.lower()))
        cocok = [b for b in bergelar if kata(polos) <= kata(b)]
        if len(cocok) != 1:
            raise Gagal(f"Nama dosen '{polos}' cocok dengan {len(cocok)} dari {bergelar}")
        return cocok[0]
