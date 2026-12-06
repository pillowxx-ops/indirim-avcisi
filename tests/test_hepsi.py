"""Testler.  Çalıştır:  .venv\\Scripts\\python.exe tests\\test_hepsi.py [--canli]

--canli: gerçek Steam/CheapShark/Epic API'lerine bağlanıp Telegram komutlarını taklit eder.
Gerçek veri klasörüne ve Telegram'a dokunmaz.
"""
import os
import shutil
import sys
from datetime import timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
GECICI = KOK / "tests" / "_gecici"
shutil.rmtree(GECICI, ignore_errors=True)
os.environ["INDIRIM_VERI"] = str(GECICI / "veri")
os.environ["INDIRIM_DOCS"] = str(GECICI / "docs")
os.environ["TELEGRAM_TOKEN"] = ""       # .env'deki gerçek token kullanılmasın
os.environ["TELEGRAM_CHAT_ID"] = "111"
sys.path.insert(0, str(KOK))

import telegram  # noqa: E402
from ayar import simdi  # noqa: E402
from depo import Depo  # noqa: E402
from kaynaklar import epic  # noqa: E402
from kurallar import bildirim_gerekli_mi, degerlendir  # noqa: E402

GIDEN: list[str] = []
telegram.gonder = lambda m: GIDEN.append(m)
telegram.resim_gonder = lambda png, a="": GIDEN.append(f"[RESİM {len(png)} bayt] {a}")


def steam_f(fiyat, ilk=None, indirim=0):
    return {"fiyat": fiyat, "ilk_fiyat": ilk or fiyat, "indirim": indirim, "birim": "USD"}


# ------------------------------------------------------------------ çevrimdışı
def test_kurallar():
    oyun = {"no": 1, "appid": 1, "ad": "X", "hedef": None, "son_bildirim": None}
    assert degerlendir(oyun, steam_f(40), None, [], 20) == []
    assert any("%50" in n for n in degerlendir(oyun, steam_f(20, 40, 50), None, [], 20))
    assert degerlendir(oyun, steam_f(36, 40, 10), None, [], 20) == []          # eşik altı
    oyun["hedef"] = 25
    assert any("hedef" in n for n in degerlendir(oyun, steam_f(24.99, 40, 10), None, [], 20))
    oyun["hedef"] = None

    # Takip geçmişinin en düşüğü: en az 1 günlük geçmiş gerekir
    t = simdi()
    gecmis = [{"zaman": t - timedelta(days=3), "steam_fiyat": 40.0},
              {"zaman": t - timedelta(days=1), "steam_fiyat": 35.0}]
    assert any("Takip" in n for n in degerlendir(oyun, steam_f(30, 40, 5), None, gecmis, 20))
    kisa = [{"zaman": t - timedelta(hours=2), "steam_fiyat": 40.0}, {"zaman": t, "steam_fiyat": 40.0}]
    assert degerlendir(oyun, steam_f(30, 40, 5), None, kisa, 20) == []

    # CheapShark: tüm zamanların en düşüğü, ancak indirimdeyse
    cs = {"en_ucuz": 9.99, "indirim": 75, "dip_fiyat": 9.99, "magaza_id": "7", "link": ""}
    n = degerlendir(oyun, steam_f(30), cs, [], 20)
    assert any("Tüm zamanların" in x for x in n) and any("GOG" in x for x in
                                                          degerlendir(oyun, steam_f(30), cs, [], 20, "GOG"))
    cs_indirimsiz = {**cs, "indirim": 0}
    assert not any("Tüm zamanların" in x for x in degerlendir(oyun, None, cs_indirimsiz, [], 20))


def test_tekrar_bildirim_yok():
    oyun = {"son_bildirim": None}
    neden = ["x"]
    assert bildirim_gerekli_mi(oyun, steam_f(20), None, neden) is True
    assert bildirim_gerekli_mi(oyun, steam_f(20), None, neden) is False   # aynı fiyat: tekrar yok
    assert bildirim_gerekli_mi(oyun, steam_f(15), None, neden) is True    # daha da düştü: haber ver
    assert bildirim_gerekli_mi(oyun, steam_f(40), None, []) is False      # zam geldi: sıfırlanır
    assert oyun["son_bildirim"] is None
    assert bildirim_gerekli_mi(oyun, steam_f(20), None, neden) is True    # yeni indirim: haber ver


def test_epic_ayristirma():
    def oyun(ad, grup, yuzde, slug="slug-x"):
        teklif = {"startDate": "2026-12-04T16:00:00.000Z", "endDate": "2026-12-11T16:00:00.000Z",
                  "discountSetting": {"discountPercentage": yuzde}}
        return {"id": ad, "title": ad, "offerMappings": [{"pageSlug": slug}],
                "promotions": {grup: [{"promotionalOffers": [teklif]}]}}
    veri = {"data": {"Catalog": {"searchStore": {"elements": [
        oyun("Bedava", "promotionalOffers", 0),
        oyun("Sadece indirimli", "promotionalOffers", 50),
        oyun("Haftaya", "upcomingPromotionalOffers", 0),
        oyun("Mystery Game 3", "upcomingPromotionalOffers", 0),
        {"id": "z", "title": "Promosyonsuz", "promotions": None},
    ]}}}}
    simdi_, yakinda = epic.ucretsiz_oyunlar(veri)
    assert [o["ad"] for o in simdi_] == ["Bedava"]
    assert [o["ad"] for o in yakinda] == ["Haftaya"]
    assert simdi_[0]["link"] == "https://store.epicgames.com/tr/p/slug-x"


def test_depo_gecmis():
    d = Depo()
    d.oyun_ekle(10, "A", "elle")
    d.fiyat_kaydet(10, steam_f(20), None)
    d.fiyat_kaydet(10, steam_f(20), None)      # değişmedi: kaydedilmez
    d.fiyat_kaydet(10, steam_f(15, 20, 25), None)
    d.kaydet()
    d2 = Depo()
    assert [g["steam_fiyat"] for g in d2.gecmis[10]] == [20, 15]
    assert d2.oyun(1)["ad"] == "A" and d2.takip["sonraki_no"] == 2
    shutil.rmtree(GECICI, ignore_errors=True)


# ------------------------------------------------------------------ canlı
def test_canli_komutlar():
    import main
    import komutlar

    mesajlar = []
    telegram.yeni_mesajlar = lambda offset: [m for m in mesajlar if m["update_id"] >= offset]

    def yaz(*metinler, sohbet=111):
        for m in metinler:
            mesajlar.append({"update_id": len(mesajlar) + 1,
                             "message": {"chat": {"id": sohbet}, "text": m}})

    yaz("/start", "/ekle portal 2 5", "https://store.steampowered.com/app/1091500/Cyberpunk_2077/",
        "/ekle bu oyun kesinlikle yok xqzw", "/liste", "/hedef 1 3", "/oran 30",
        "/grafik 1", "/epic", "/sil 2", "/sil 99", "selam", "/olmayan")
    yaz("/sil 1", sohbet=999)  # yabancı biri: dikkate alınmamalı
    GIDEN.clear()
    main.main([])
    for g in GIDEN:
        print("-" * 60)
        print(g)
    print("-" * 60)
    birlesik = "\n".join(GIDEN)
    assert "komutları" in GIDEN[0]
    assert "Takibe alındı" in GIDEN[1] and "Portal 2" in GIDEN[1] and "Hedef: $5.00" in GIDEN[1]
    assert "Takibe alındı" in GIDEN[2] and "Cyberpunk 2077" in GIDEN[2]
    assert "bulunamadı" in GIDEN[3]
    assert "Takip listen" in GIDEN[4] and "Portal 2" in GIDEN[4]
    assert "$3.00 altına" in GIDEN[5] and "%30" in GIDEN[6]
    assert GIDEN[7].startswith("[RESİM") and "Epic" in GIDEN[8]
    assert "takipten çıkarıldı" in GIDEN[9] and "99 numaralı oyun yok" in GIDEN[10]
    assert "Anlamadım" in GIDEN[11] and "Böyle bir komut yok" in GIDEN[12]

    d = Depo()
    assert [o["ad"] for o in d.oyunlar] == ["Portal 2"]           # yabancının /sil'i işlenmedi
    assert d.durum["telegram_offset"] == len(mesajlar) + 1
    assert d.oyunlar[0]["hedef"] == 3 and d.ayarlar["oran"] == 30
    assert d.durum["son_calisma"].get("fiyat") and d.durum["son_calisma"].get("epic")
    assert (GECICI / "veri" / "fiyatlar.csv").exists()
    html = (GECICI / "docs" / "index.html").read_text(encoding="utf-8")
    assert "Portal 2" in html and "__VERI__" not in html

    # İkinci çalışma: yeni mesaj yok, zamanı gelmemiş görev yok -> hiçbir şey gönderilmemeli
    GIDEN.clear()
    main.main([])
    assert GIDEN == [], GIDEN
    assert komutlar  # noqa


if __name__ == "__main__":
    testler = [test_kurallar, test_tekrar_bildirim_yok, test_epic_ayristirma, test_depo_gecmis]
    if "--canli" in sys.argv:
        testler.append(test_canli_komutlar)
    for t in testler:
        t()
        print("✓", t.__name__)
    print("Tüm testler geçti.")
