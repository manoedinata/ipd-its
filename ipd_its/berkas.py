"""Membaca dan membuat file nilai.yaml."""
from pathlib import Path

import yaml

from .model import rapi

MAX_KOMENTAR = 1000


class FolderNilai:
    def __init__(self, akar, periode):
        self.akar = Path(akar)
        self.periode = periode

    def path(self, k):
        d = self.akar / k.mk.nama.replace("/", "-")
        return (d / k.dosen.replace("/", "-") if k.dosen else d) / "nilai.yaml"

    def buat(self, k):
        """Buat file kosong; False jika sudah ada (tidak pernah menimpa)."""
        f = self.path(k)
        if f.exists():
            return False
        f.parent.mkdir(parents=True, exist_ok=True)
        isi = {"periode": self.periode,
               "penilaian": [{"tanya": t, "nilai": None} for t in k.tanya],
               "komentar": ""}
        f.write_text(f"# {k.mk.kode} {k.label}\n"
                     "# Ganti null dengan: 1=Kurang 2=Cukup 3=Baik 4=Sangat Baik\n"
                     f"# komentar wajib diisi, maksimal {MAX_KOMENTAR} karakter\n"
                     + yaml.safe_dump(isi, allow_unicode=True, sort_keys=False, width=100000))
        return True

    def baca(self, k):
        """(daftar nilai, komentar); ValueError berisi alasan jika belum siap dikirim."""
        f = self.path(k)
        if not f.exists():
            raise ValueError("file belum ada, jalankan sync")
        try:
            d = yaml.safe_load(f.read_text())
            butir = [(rapi(p["tanya"]), p["nilai"]) for p in d["penilaian"]]
            komentar = str(d["komentar"] or "").strip()
            periode = d["periode"]
        except (yaml.YAMLError, KeyError, TypeError, AttributeError) as e:
            raise ValueError(f"format rusak: {e}") from None
        if periode != self.periode:
            raise ValueError(f"periode {periode}, sedangkan situs {self.periode}")
        if [t for t, _ in butir] != k.tanya:
            raise ValueError("teks pertanyaan berubah")
        kosong = [i for i, (_, n) in enumerate(butir, 1) if type(n) is not int or n not in (1, 2, 3, 4)]
        if kosong:
            raise ValueError(f"nilai belum 1-4 di nomor {', '.join(map(str, kosong))}")
        if not komentar:
            raise ValueError("komentar kosong")
        if len(komentar) > MAX_KOMENTAR:
            raise ValueError(f"komentar {len(komentar)} karakter")
        return [n for _, n in butir], komentar
