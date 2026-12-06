"""Takip listesi, çalışma durumu ve fiyat geçmişi.

veri/takip.json   -> takip edilen oyunlar ve ayarlar
veri/durum.json   -> Telegram mesaj sırası, son çalışma zamanları vb.
veri/fiyatlar.csv -> fiyat geçmişi (sadece değişince ya da günde bir kayıt eklenir)
"""
import csv
from datetime import datetime, timedelta

from ayar import VARSAYILAN_ORAN, VERI, json_oku, json_yaz, simdi

GECMIS_DOSYA = "fiyatlar.csv"
ALANLAR = ["zaman", "appid", "steam_fiyat", "steam_ilk", "steam_indirim",
           "en_ucuz", "en_ucuz_magaza", "dip_fiyat"]


def _sayi(s):
    return float(s) if s not in ("", None) else None


class Depo:
    def __init__(self):
        self.takip = json_oku("takip.json", {
            "ayarlar": {"oran": VARSAYILAN_ORAN, "steam_id": None},
            "oyunlar": [],
            "sonraki_no": 1,
        })
        self.durum = json_oku("durum.json", {
            "telegram_offset": 0, "son_calisma": {}, "hatalar": {},
            "epic_bildirilen": [], "epic_simdi": [], "epic_yakinda": [], "magazalar": {},
        })
        self.gecmis: dict[int, list[dict]] = {}
        self._yeni_satirlar: list[dict] = []
        self.degisti = False  # web sayfası yeniden oluşturulsun mu
        yol = VERI / GECMIS_DOSYA
        if yol.exists():
            with yol.open(encoding="utf-8", newline="") as f:
                for s in csv.DictReader(f):
                    self.gecmis.setdefault(int(s["appid"]), []).append(self._satir_coz(s))

    @staticmethod
    def _satir_coz(s: dict) -> dict:
        return {
            "zaman": datetime.fromisoformat(s["zaman"]),
            "steam_fiyat": _sayi(s["steam_fiyat"]), "steam_ilk": _sayi(s["steam_ilk"]),
            "steam_indirim": _sayi(s["steam_indirim"]), "en_ucuz": _sayi(s["en_ucuz"]),
            "en_ucuz_magaza": s["en_ucuz_magaza"], "dip_fiyat": _sayi(s["dip_fiyat"]),
        }

    # ------------------------------------------------------------ oyunlar
    @property
    def ayarlar(self) -> dict:
        return self.takip["ayarlar"]

    @property
    def oyunlar(self) -> list[dict]:
        return self.takip["oyunlar"]

    def oyun(self, no: int):
        return next((o for o in self.oyunlar if o["no"] == no), None)

    def oyun_appid(self, appid: int):
        return next((o for o in self.oyunlar if o["appid"] == appid), None)

    def oyun_ekle(self, appid: int, ad: str | None, kaynak: str, hedef: float | None = None):
        mevcut = self.oyun_appid(appid)
        if mevcut:
            if hedef is not None:
                mevcut["hedef"] = hedef
            return mevcut, False
        oyun = {"no": self.takip["sonraki_no"], "appid": appid, "ad": ad, "kaynak": kaynak,
                "hedef": hedef, "cs_id": None, "eklendi": simdi().isoformat(timespec="seconds"),
                "son_bildirim": None}
        self.takip["sonraki_no"] += 1
        self.oyunlar.append(oyun)
        self.degisti = True
        return oyun, True

    def oyun_sil(self, no: int):
        oyun = self.oyun(no)
        if oyun:
            self.oyunlar.remove(oyun)
            self.degisti = True
        return oyun

    # ------------------------------------------------------------ geçmiş
    def son_kayit(self, appid: int):
        satirlar = self.gecmis.get(appid)
        return satirlar[-1] if satirlar else None

    def fiyat_kaydet(self, appid: int, steam: dict | None, cs: dict | None, magaza_adi: str = ""):
        """Fiyat değiştiyse ya da son kayıttan bu yana 24 saat geçtiyse kaydeder."""
        satir = {
            "zaman": simdi().replace(microsecond=0),
            "steam_fiyat": steam["fiyat"] if steam else None,
            "steam_ilk": steam["ilk_fiyat"] if steam else None,
            "steam_indirim": steam["indirim"] if steam else None,
            "en_ucuz": cs["en_ucuz"] if cs else None,
            "en_ucuz_magaza": magaza_adi if cs else "",
            "dip_fiyat": cs["dip_fiyat"] if cs else None,
        }
        son = self.son_kayit(appid)
        if son and son["steam_fiyat"] == satir["steam_fiyat"] and son["en_ucuz"] == satir["en_ucuz"] \
                and satir["zaman"] - son["zaman"] < timedelta(hours=24):
            return
        self.gecmis.setdefault(appid, []).append(satir)
        self._yeni_satirlar.append({"appid": appid, **satir})
        self.degisti = True

    # ------------------------------------------------------------ kaydet
    def kaydet(self):
        json_yaz("takip.json", self.takip)
        json_yaz("durum.json", self.durum)
        if self._yeni_satirlar:
            yol = VERI / GECMIS_DOSYA
            yeni_dosya = not yol.exists()
            with yol.open("a", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=ALANLAR)
                if yeni_dosya:
                    w.writeheader()
                for s in self._yeni_satirlar:
                    w.writerow({k: ("" if s[k] is None else
                                    s[k].isoformat() if k == "zaman" else s[k]) for k in ALANLAR})
            self._yeni_satirlar.clear()
