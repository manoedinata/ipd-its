"""Objek data: mata kuliah dan kuesioner."""
from dataclasses import dataclass, field

from .pertanyaan import TANYA_DOSEN, TANYA_MK


class Gagal(Exception):
    """Galat yang menghentikan program, dengan pesan untuk pengguna."""


@dataclass
class MataKuliah:
    kode: str
    nama: str
    opsi: str = ""  # nilai <option> di dropdown situs
    dosen: list[str] = field(default_factory=list)
    terisi: bool = False
    dosen_terisi: set[str] = field(default_factory=set)

    def kuesioner_belum(self):
        """Kuesioner yang belum terisi: MK dulu, lalu dosennya."""
        mk = [] if self.terisi else [Kuesioner(self)]
        return mk + [Kuesioner(self, d) for d in self.dosen if d not in self.dosen_terisi]


@dataclass
class Kuesioner:
    """Kuesioner mata kuliah, atau kuesioner dosen jika `dosen` diisi."""
    mk: MataKuliah
    dosen: str | None = None

    @property
    def label(self):
        return f"{self.mk.nama} / {self.dosen}" if self.dosen else self.mk.nama

    @property
    def tanya(self):
        return TANYA_DOSEN if self.dosen else TANYA_MK

    @property
    def awalan(self):
        """Awalan nama field radio di form: MK1..MK10 atau DO1..DO10."""
        return "DO" if self.dosen else "MK"


def rapi(teks):
    return " ".join(teks.split())
