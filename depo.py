"""Veri katmanı.

veri/kullanicilar.enc -> ŞİFRELİ: kullanıcılar, takip listeleri, Steam ID'leri (kişisel veri)
veri/oyunlar.json     -> açık: oyun adı ve CheapShark ID önbelleği
veri/fiyatlar.csv     -> açık: fiyat geçmişi (kişisel bilgi içermez)
veri/durum.json       -> açık: Telegram mesaj sırası, son çalışma zamanları, Epic durumu

Depo herkese açık olduğu için kişisel veriler, anahtarı GitHub Secrets'ta duran
Fernet (AES-128 + HMAC) şifrelemesiyle saklanır.
"""
import csv
import json
import os
from datetime import datetime, timedelta

from cryptography.fernet import Fernet

from ayar import VARSAYILAN_ORAN, VERI, json_oku, json_yaz, simdi

GECMIS_DOSYA = "fiyatlar.csv"
SIFRELI = "kullanicilar.enc"
ACIK = "kullanicilar.json"  # sadece anahtarsız yerel testlerde kullanılır
ALANLAR = ["zaman", "appid", "steam_fiyat", "steam_ilk", "steam_indirim",
           "en_ucuz", "en_ucuz_magaza", "dip_fiyat"]


def _sayi(s):
    return float(s) if s not in ("", None) else None


def _sifreleyici():
    anahtar = os.environ.get("VERI_ANAHTARI", "").strip()
    if anahtar:
        return Fernet(anahtar.encode())
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # Bulutta anahtarsız çalışıp kişisel veriyi açık depoya yazmaktansa dur
        raise RuntimeError("VERI_ANAHTARI tanımlı değil")
    return None


def yeni_kullanici(ad: str) -> dict:
    return {"ad": ad, "katildi": simdi().isoformat(timespec="seconds"),
            "oran": VARSAYILAN_ORAN, "steam_id": None, "epic": True,
            "engelli": False, "pasif": False, "oyunlar": [], "sonraki_no": 1}


class Depo:
    def __init__(self):
        self._fernet = _sifreleyici()
        self.kullanicilar: dict[str, dict] = self._kullanicilari_oku()
        self._ilk_hali = self._kullanici_json()
        self.oyun_bilgi: dict[str, dict] = json_oku("oyunlar.json", {})
        self.durum = json_oku("durum.json", {})
        for k, v in {"telegram_offset": 0, "son_calisma": {}, "hatalar": {}, "epic_bildirilen": [],
                     "epic_simdi": [], "epic_yakinda": [], "magazalar": {}}.items():
            self.durum.setdefault(k, v)
        self.gecmis: dict[int, list[dict]] = {}
        self._yeni_satirlar: list[dict] = []
        self._eski_dosya_sil = False
        self.degisti = False  # web sayfası yeniden oluşturulsun mu
        yol = VERI / GECMIS_DOSYA
        if yol.exists():
            with yol.open(encoding="utf-8", newline="") as f:
                for s in csv.DictReader(f):
                    self.gecmis.setdefault(int(s["appid"]), []).append(self._satir_coz(s))
        self._eski_formattan_tasi()

    # ------------------------------------------------------------ okuma / taşıma
    def _kullanicilari_oku(self) -> dict:
        sifreli, acik = VERI / SIFRELI, VERI / ACIK
        if sifreli.exists():
            if not self._fernet:
                raise RuntimeError("Şifreli veri var ama VERI_ANAHTARI yok")
            return json.loads(self._fernet.decrypt(sifreli.read_bytes()))
        if acik.exists() and not self._fernet:
            return json.loads(acik.read_text(encoding="utf-8"))
        return {}

    def _eski_formattan_tasi(self):
        """Tek kullanıcılı ilk sürümün takip.json dosyasını yöneticinin hesabına taşır."""
        eski = json_oku("takip.json", None)
        if eski is None:
            return
        sahip = os.environ.get("TELEGRAM_CHAT_ID", "")
        if sahip:
            k = self.kullanicilar.setdefault(sahip, yeni_kullanici("Yönetici"))
            k["oran"] = eski.get("ayarlar", {}).get("oran", k["oran"])
            k["steam_id"] = eski.get("ayarlar", {}).get("steam_id") or k["steam_id"]
            for o in eski.get("oyunlar", []):
                self.bilgi(o["appid"]).update({x: o[x] for x in ("ad", "cs_id") if o.get(x) is not None})
                self.oyun_ekle(k, o["appid"], o["kaynak"], o.get("hedef"))
        self._eski_dosya_sil = True

    @staticmethod
    def _satir_coz(s: dict) -> dict:
        return {
            "zaman": datetime.fromisoformat(s["zaman"]),
            "steam_fiyat": _sayi(s["steam_fiyat"]), "steam_ilk": _sayi(s["steam_ilk"]),
            "steam_indirim": _sayi(s["steam_indirim"]), "en_ucuz": _sayi(s["en_ucuz"]),
            "en_ucuz_magaza": s["en_ucuz_magaza"], "dip_fiyat": _sayi(s["dip_fiyat"]),
        }

    # ------------------------------------------------------------ kullanıcılar
    def aktif_kullanicilar(self):
        return [(cid, k) for cid, k in self.kullanicilar.items() if not k["engelli"] and not k["pasif"]]

    def tum_appidler(self) -> list[int]:
        return sorted({o["appid"] for _, k in self.aktif_kullanicilar() for o in k["oyunlar"]})

    # ------------------------------------------------------------ oyunlar (kullanıcı bazında)
    @staticmethod
    def oyun(k: dict, no: int):
        return next((o for o in k["oyunlar"] if o["no"] == no), None)

    @staticmethod
    def oyun_appid(k: dict, appid: int):
        return next((o for o in k["oyunlar"] if o["appid"] == appid), None)

    def oyun_ekle(self, k: dict, appid: int, kaynak: str, hedef: float | None = None):
        mevcut = self.oyun_appid(k, appid)
        if mevcut:
            if hedef is not None:
                mevcut["hedef"] = hedef
            return mevcut, False
        oyun = {"no": k["sonraki_no"], "appid": appid, "kaynak": kaynak, "hedef": hedef,
                "son_bildirim": None}
        k["sonraki_no"] += 1
        k["oyunlar"].append(oyun)
        self.bilgi(appid)
        self.degisti = True
        return oyun, True

    def oyun_sil(self, k: dict, no: int):
        oyun = self.oyun(k, no)
        if oyun:
            k["oyunlar"].remove(oyun)
            self.degisti = True
        return oyun

    # ------------------------------------------------------------ ortak oyun bilgisi
    def bilgi(self, appid: int) -> dict:
        return self.oyun_bilgi.setdefault(str(appid), {"ad": None, "cs_id": None})

    def oyun_adi(self, appid: int) -> str:
        return self.bilgi(appid).get("ad") or f"Steam #{appid}"

    def gorunum(self, oyun: dict) -> dict:
        """Mesajlarda kullanılmak üzere oyun + adı."""
        return {**oyun, "ad": self.oyun_adi(oyun["appid"])}

    # ------------------------------------------------------------ fiyat geçmişi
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
    def _kullanici_json(self) -> str:
        return json.dumps(self.kullanicilar, ensure_ascii=False, indent=1, sort_keys=True)

    def kaydet(self):
        VERI.mkdir(parents=True, exist_ok=True)
        veri = self._kullanici_json()
        # Şifreli çıktı her seferinde farklıdır; içerik değişmediyse dosyaya dokunma (gereksiz commit olmasın)
        if veri != self._ilk_hali or not ((VERI / SIFRELI).exists() or (VERI / ACIK).exists()):
            if self._fernet:
                (VERI / SIFRELI).write_bytes(self._fernet.encrypt(veri.encode()))
                (VERI / ACIK).unlink(missing_ok=True)
            else:
                (VERI / ACIK).write_text(veri, encoding="utf-8")
            self._ilk_hali = veri
        json_yaz("oyunlar.json", self.oyun_bilgi)
        json_yaz("durum.json", self.durum)
        if self._eski_dosya_sil:
            (VERI / "takip.json").unlink(missing_ok=True)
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
