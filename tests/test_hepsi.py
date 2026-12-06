"""Testler.  Çalıştır:  .venv\\Scripts\\python.exe tests\\test_hepsi.py [--canli]

--canli: gerçek Steam/CheapShark/Epic API'lerine bağlanıp birden çok kullanıcının
Telegram komutlarını taklit eder. Gerçek veri klasörüne ve Telegram'a dokunmaz.
"""
import json
import os
import shutil
import sys
from datetime import timedelta
from pathlib import Path

from cryptography.fernet import Fernet

KOK = Path(__file__).resolve().parent.parent
GECICI = KOK / "tests" / "_gecici"
VERI = GECICI / "veri"
shutil.rmtree(GECICI, ignore_errors=True)
os.environ["INDIRIM_VERI"] = str(VERI)
os.environ["INDIRIM_DOCS"] = str(GECICI / "docs")
os.environ["TELEGRAM_TOKEN"] = ""        # .env'deki gerçek token kullanılmasın
os.environ["TELEGRAM_CHAT_ID"] = "111"   # yönetici
os.environ["VERI_ANAHTARI"] = Fernet.generate_key().decode()
sys.path.insert(0, str(KOK))

import telegram  # noqa: E402
from ayar import simdi  # noqa: E402
from depo import Depo, yeni_kullanici  # noqa: E402
from kaynaklar import epic  # noqa: E402
from kurallar import bildirim_gerekli_mi, degerlendir  # noqa: E402

GIDEN: list[tuple[str, str]] = []
telegram.gonder = lambda sohbet, m: GIDEN.append((sohbet, m))
telegram.resim_gonder = lambda sohbet, png, a="": GIDEN.append((sohbet, f"[RESİM {len(png)} bayt] {a}"))


def temizle():
    shutil.rmtree(GECICI, ignore_errors=True)


def steam_f(fiyat, ilk=None, indirim=0):
    return {"fiyat": fiyat, "ilk_fiyat": ilk or fiyat, "indirim": indirim, "birim": "USD"}


# ------------------------------------------------------------------ çevrimdışı
def test_kurallar():
    oyun = {"no": 1, "appid": 1, "hedef": None, "son_bildirim": None}
    assert degerlendir(oyun, steam_f(40), None, [], 20) == []
    assert any("%50" in n for n in degerlendir(oyun, steam_f(20, 40, 50), None, [], 20))
    assert degerlendir(oyun, steam_f(36, 40, 10), None, [], 20) == []          # eşik altı
    oyun["hedef"] = 25
    assert any("hedef" in n for n in degerlendir(oyun, steam_f(24.99, 40, 10), None, [], 20))
    oyun["hedef"] = None
    t = simdi()
    gecmis = [{"zaman": t - timedelta(days=3), "steam_fiyat": 40.0},
              {"zaman": t - timedelta(days=1), "steam_fiyat": 35.0}]
    assert any("Takip" in n for n in degerlendir(oyun, steam_f(30, 40, 5), None, gecmis, 20))
    kisa = [{"zaman": t - timedelta(hours=2), "steam_fiyat": 40.0}, {"zaman": t, "steam_fiyat": 40.0}]
    assert degerlendir(oyun, steam_f(30, 40, 5), None, kisa, 20) == []
    cs = {"en_ucuz": 9.99, "indirim": 75, "dip_fiyat": 9.99, "magaza_id": "7", "link": ""}
    n = degerlendir(oyun, steam_f(30), cs, [], 20, "GOG")
    assert any("Tüm zamanların" in x for x in n) and any("GOG" in x for x in n)
    assert not any("Tüm zamanların" in x for x in degerlendir(oyun, None, {**cs, "indirim": 0}, [], 20))


def test_tekrar_bildirim_yok():
    oyun = {"son_bildirim": None}
    assert bildirim_gerekli_mi(oyun, steam_f(20), None, ["x"]) is True
    assert bildirim_gerekli_mi(oyun, steam_f(20), None, ["x"]) is False   # aynı fiyat: tekrar yok
    assert bildirim_gerekli_mi(oyun, steam_f(15), None, ["x"]) is True    # daha da düştü
    assert bildirim_gerekli_mi(oyun, steam_f(40), None, []) is False      # zam: sıfırlanır
    assert oyun["son_bildirim"] is None
    assert bildirim_gerekli_mi(oyun, steam_f(20), None, ["x"]) is True    # yeni indirim


def test_epic_ayristirma():
    def oyun(ad, grup, yuzde, slug="slug-x"):
        teklif = {"startDate": "2026-12-04T16:00:00.000Z", "endDate": "2026-12-11T16:00:00.000Z",
                  "discountSetting": {"discountPercentage": yuzde}}
        return {"id": ad, "title": ad, "offerMappings": [{"pageSlug": slug}],
                "promotions": {grup: [{"promotionalOffers": [teklif]}]}}
    veri = {"data": {"Catalog": {"searchStore": {"elements": [
        oyun("Bedava", "promotionalOffers", 0), oyun("Sadece indirimli", "promotionalOffers", 50),
        oyun("Haftaya", "upcomingPromotionalOffers", 0), oyun("Mystery Game 3", "upcomingPromotionalOffers", 0),
        {"id": "z", "title": "Promosyonsuz", "promotions": None},
    ]}}}}
    simdi_, yakinda = epic.ucretsiz_oyunlar(veri)
    assert [o["ad"] for o in simdi_] == ["Bedava"] and [o["ad"] for o in yakinda] == ["Haftaya"]
    assert simdi_[0]["link"] == "https://store.epicgames.com/tr/p/slug-x"


def test_sifreleme_ve_gecmis():
    temizle()
    d = Depo()
    k = d.kullanicilar["987654"] = yeni_kullanici("Ayşe")
    d.oyun_ekle(k, 10, "elle", 5.0)
    d.fiyat_kaydet(10, steam_f(20), None)
    d.fiyat_kaydet(10, steam_f(20), None)      # değişmedi: kaydedilmez
    d.fiyat_kaydet(10, steam_f(15, 20, 25), None)
    d.kaydet()
    sifreli = (VERI / "kullanicilar.enc").read_bytes()
    assert b"987654" not in sifreli and "Ayşe".encode() not in sifreli   # açık metin yok
    assert not (VERI / "kullanicilar.json").exists()

    d2 = Depo()
    assert d2.kullanicilar["987654"]["oyunlar"][0]["hedef"] == 5.0
    assert [g["steam_fiyat"] for g in d2.gecmis[10]] == [20, 15]
    d2.kaydet()                                 # değişiklik yok: dosya yeniden yazılmamalı
    assert (VERI / "kullanicilar.enc").read_bytes() == sifreli

    yanlis = os.environ["VERI_ANAHTARI"]
    os.environ["VERI_ANAHTARI"] = Fernet.generate_key().decode()
    try:
        Depo()
        raise AssertionError("yanlış anahtarla veri açıldı")
    except Exception as e:
        assert "InvalidToken" in type(e).__name__
    finally:
        os.environ["VERI_ANAHTARI"] = yanlis
    temizle()


def test_eski_formattan_gecis():
    temizle()
    VERI.mkdir(parents=True)
    (VERI / "takip.json").write_text(json.dumps({
        "ayarlar": {"oran": 35, "steam_id": None}, "sonraki_no": 2,
        "oyunlar": [{"no": 1, "appid": 620, "ad": "Portal 2", "kaynak": "elle", "hedef": 3.0,
                     "cs_id": "36", "son_bildirim": None}]}), encoding="utf-8")
    d = Depo()
    d.kaydet()
    yonetici = Depo().kullanicilar["111"]
    assert yonetici["oran"] == 35 and yonetici["oyunlar"][0]["appid"] == 620
    assert Depo().oyun_bilgi["620"] == {"ad": "Portal 2", "cs_id": "36"}
    assert not (VERI / "takip.json").exists()
    temizle()


# ------------------------------------------------------------------ canlı
def test_canli_cok_kullanici():
    import main

    temizle()
    mesajlar = []
    telegram.yeni_mesajlar = lambda offset: [m for m in mesajlar if m["update_id"] >= offset]

    def yaz(sohbet, *metinler, tur="private"):
        for m in metinler:
            mesajlar.append({"update_id": len(mesajlar) + 1, "message": {
                "chat": {"id": int(sohbet), "type": tur, "first_name": f"Kişi{sohbet}"}, "text": m}})

    yaz(111, "/start", "https://store.steampowered.com/app/1091500/Cyberpunk_2077/")
    yaz(222, "/start", "/ekle portal 2 5", "/liste", "/istatistik", "/sil 99")
    yaz(111, "/liste", "/istatistik")
    yaz(333, *["/liste"] * 12)                     # spam: 10'dan sonrası işlenmemeli
    yaz(111, "/engelle 333")
    yaz(333, "/liste")                             # engellendi: cevap yok
    yaz(444, "/ekle elden ring", tur="group")     # grup mesajı: yok sayılır
    yaz(222, "/verilerimisil", "/verilerimisil evet")
    yaz(111, "/duyuru Yarın Steam kış indirimi başlıyor!")

    GIDEN.clear()
    main.main([])
    kime = lambda s: [m for c, m in GIDEN if c == s]  # noqa: E731

    y, a, z = kime("111"), kime("222"), kime("333")
    print(f"\nYönetici {len(y)} mesaj, Ayşe {len(a)}, spamcı {len(z)}, grup {len(kime('444'))}")
    assert "hoş geldin" in y[0] and "Cyberpunk 2077" in y[1]
    assert "hoş geldin" in a[0] and "Portal 2" in a[1] and "Hedef: $5.00" in a[1]
    assert "Portal 2" in a[2] and "Cyberpunk" not in a[2]          # kendi listesi
    assert "Böyle bir komut yok" in a[3]                            # /istatistik yönetici değil
    assert "99 numaralı oyun yok" in a[4]
    assert "Cyberpunk" in y[2] and "Portal" not in y[2]             # kendi listesi
    assert "2 kullanıcı" in y[3] and "222" in y[3]
    assert sum("Takip listen boş" in m for m in z) == 10 and sum("Çok fazla" in m for m in z) == 1
    assert "Engellendi" in y[4]
    assert "Emin misin" in a[5] and "verilerin silindi" in a[6]
    assert "Duyuru 1 kişiye" in y[6] and "kış indirimi" in y[5]   # 222 silindi, 333 engelli
    assert not kime("444")

    d = Depo()
    assert set(d.kullanicilar) == {"111", "333"} and d.kullanicilar["333"]["engelli"]
    assert d.durum["telegram_offset"] == len(mesajlar) + 1
    html = (GECICI / "docs" / "index.html").read_text(encoding="utf-8")
    assert "Cyberpunk 2077" in html and "Portal 2" not in html     # silinen kullanıcının oyunu gitti
    veri_json = json.loads(html.split("const VERI = ")[1].split(";\n")[0])
    assert set(veri_json) == {"oyunlar", "epic", "kullanici"}, veri_json.keys()
    assert all(set(o) == {"ad", "link", "takipci", "steam_fiyat", "steam_ilk", "steam_indirim", "en_ucuz",
                          "magaza", "dip_fiyat", "dipte", "seri"} for o in veri_json["oyunlar"])
    assert not any(f"Kişi{s}" in html for s in ("111", "222", "333")) and '"111"' not in html

    GIDEN.clear()
    main.main([])
    assert GIDEN == [], GIDEN                                      # yeni mesaj yok: sessiz
    temizle()


if __name__ == "__main__":
    testler = [test_kurallar, test_tekrar_bildirim_yok, test_epic_ayristirma,
               test_sifreleme_ve_gecmis, test_eski_formattan_gecis]
    if "--canli" in sys.argv:
        testler.append(test_canli_cok_kullanici)
    for t in testler:
        t()
        print("✓", t.__name__)
    print("Tüm testler geçti.")
