"""Perintah list, sync, dan isi."""
from .berkas import FolderNilai
from .model import Gagal


class Aplikasi:
    def __init__(self, situs, folder, matkul="", tanya=input):
        self.situs = situs
        self.tanya = tanya
        self.mks = [m for m in situs.daftar() if matkul.lower() in m.nama.lower()]
        if not self.mks:
            raise Gagal("Tidak ada mata kuliah yang cocok.")
        self.nilai = FolderNilai(folder, situs.periode())

    def list(self):
        def tanda(ok):
            return "OK   " if ok else "BELUM"
        for mk in self.mks:
            self.situs.perbarui_status(mk)
            print(f"{tanda(mk.terisi)}  {mk.kode} {mk.nama}")
            for d in mk.dosen:
                print(f"  {tanda(d in mk.dosen_terisi)}  {d}")

    def sync(self):
        for mk in self.mks:
            self.situs.perbarui_status(mk)
            for k in mk.kuesioner_belum():
                print("dibuat  " if self.nilai.buat(k) else "sudah ada", self.nilai.path(k))

    def isi(self, target):
        antre = self._antrean(target)
        if not antre:
            print("Tidak ada yang siap dikirim.")
            return
        print()
        for k, nilai, komentar in antre:
            print(f"KIRIM   {k.label}\n        nilai {' '.join(map(str, nilai))} | {komentar}")
        print(f"\n{len(antre)} kuesioner. Setelah dikirim TIDAK BISA diubah.")
        if self.tanya("Ketik 'ya' untuk mengirim: ").strip().lower() != "ya":
            print("Batal, tidak ada yang dikirim.")
            return
        for k, nilai, komentar in antre:  # galat pertama menghentikan semuanya
            self.situs.kirim(k, nilai, komentar)
            print("TERKIRIM", k.label)

    def _antrean(self, target):
        """Kuesioner yang siap dikirim; yang belum siap dicetak beserta alasannya."""
        antre = []
        for mk in self.mks:
            self.situs.perbarui_status(mk)
            mk_siap = mk.terisi
            for k in mk.kuesioner_belum():
                if target == ("mk" if k.dosen else "dosen"):
                    continue
                try:
                    nilai, komentar = self.nilai.baca(k)
                    if k.dosen and not mk_siap:
                        raise ValueError("kuesioner MK harus terisi dulu")
                except ValueError as e:
                    print(f"LEWATI  {k.label}: {e}")
                    continue
                if not k.dosen:
                    mk_siap = True
                antre.append((k, nilai, komentar))
        return antre
