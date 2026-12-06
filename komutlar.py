"""Telegram komutları. Herkes kullanabilir; her kullanıcının kendi listesi vardır.
Yönetici (TELEGRAM_CHAT_ID) ek olarak kullanıcıları görebilir, engelleyebilir, duyuru yapabilir."""
import logging
import re
from html import escape

import telegram
from ayar import para
from depo import Depo, yeni_kullanici
from grafik import fiyat_grafigi
from kaynaklar import cheapshark, epic, steam
from kontrol import fiyatlari_getir, ilet, istek_listesi_esitle, magaza_adi
from mesajlar import HOSGELDIN, YARDIM, YONETICI_YARDIM, epic_mesaji, oyun_ozeti

log = logging.getLogger(__name__)

MAX_KULLANICI = 200
MAX_ELLE_OYUN = 50
MAX_KOMUT_CALISMA_BASI = 10  # bir kişinin tek seferde işlenecek en fazla mesajı


class KomutHatasi(Exception):
    """Kullanıcıya gösterilecek hata mesajı."""


class Baglam:
    def __init__(self, depo: Depo, sohbet: str, k: dict, zorla: set):
        self.depo, self.sohbet, self.k, self.zorla = depo, sohbet, k, zorla

    def yaz(self, metin: str):
        ilet(self.depo, self.sohbet, metin)

    @property
    def yonetici(self) -> bool:
        return self.sohbet == telegram.yonetici_id()


def _sayi(s: str) -> float:
    try:
        return float(s.replace(",", ".").replace("$", ""))
    except ValueError:
        raise KomutHatasi(f"'{escape(s)}' bir sayı değil") from None


def _no(b: Baglam, s: str) -> dict:
    if not s.lstrip("#").isdigit():
        raise KomutHatasi("Oyun numarasını yaz. Numaraları /liste ile görebilirsin.")
    oyun = b.depo.oyun(b.k, int(s.lstrip("#")))
    if not oyun:
        raise KomutHatasi(f"{escape(s)} numaralı oyun yok. /liste ile kontrol et.")
    return oyun


# ------------------------------------------------------------------ kullanıcı komutları
def k_ekle(b: Baglam, arg: str):
    if not arg:
        raise KomutHatasi("Kullanım: <code>/ekle elden ring 25</code> veya Steam linki")
    if sum(o["kaynak"] == "elle" for o in b.k["oyunlar"]) >= MAX_ELLE_OYUN:
        raise KomutHatasi(f"En fazla {MAX_ELLE_OYUN} oyun ekleyebilirsin. /sil ile yer aç.")
    parcalar = arg.split()
    hedef = None
    if len(parcalar) > 1 and re.fullmatch(r"\$?\d+([.,]\d+)?", parcalar[-1]):
        hedef = _sayi(parcalar.pop())
    sorgu = " ".join(parcalar)

    appid = steam.appid_bul(sorgu)
    ad = None
    if appid is None:
        sonuclar = steam.oyun_ara(sorgu)
        if not sonuclar:
            raise KomutHatasi(f"Steam'de \"{escape(sorgu)}\" bulunamadı.")
        appid, ad = sonuclar[0]["appid"], sonuclar[0]["ad"]
    bilgi = b.depo.bilgi(appid)
    bilgi["ad"] = ad or bilgi.get("ad") or steam.oyun_adi(appid)
    if not bilgi["ad"]:
        raise KomutHatasi("Bu Steam oyunu bulunamadı.")

    oyun, yeni = b.depo.oyun_ekle(b.k, appid, "elle", hedef)
    if oyun["kaynak"] == "istek_listesi":
        oyun["kaynak"] = "elle"  # istek listesinden silinse de takipte kalsın
    if bilgi.get("cs_id") is None:
        bilgi["cs_id"] = cheapshark.oyun_id_bul(appid) or ""
    if not b.depo.durum["magazalar"]:
        b.depo.durum["magazalar"] = cheapshark.magazalar()

    s, cs = fiyatlari_getir(b.depo, [appid])
    s, c = s.get(appid), cs.get(appid)
    m_adi = magaza_adi(b.depo, c["magaza_id"]) if c else ""
    if s or c:
        b.depo.fiyat_kaydet(appid, s, c, m_adi)
    bas = "✅ Takibe alındı" if yeni else "ℹ️ Zaten takipteydi" + (", hedef güncellendi" if hedef else "")
    satirlar = [bas, ""] + oyun_ozeti(b.depo.gorunum(oyun), s, c, m_adi)
    if not s and not c:
        satirlar.append("⚠️ Bu oyunun şu an satılık bir fiyatı yok (ücretsiz ya da henüz çıkmamış olabilir).")
    if sorgu.lower() not in bilgi["ad"].lower() and not steam.appid_bul(sorgu):
        satirlar.append(f"\nYanlış oyunsa <code>/sil {oyun['no']}</code> yazıp Steam linkiyle tekrar ekle.")
    b.yaz("\n".join(satirlar))


def k_liste(b: Baglam, arg: str):
    oyunlar = sorted(b.k["oyunlar"], key=lambda o: o["no"])
    if not oyunlar:
        b.yaz("Takip listen boş. <code>/ekle oyun adı</code> ile ekleyebilirsin.")
        return
    satirlar = [f"📋 <b>Takip listen</b> ({len(oyunlar)} oyun, indirim eşiği %{b.k['oran']})", ""]
    for o in oyunlar:
        son = b.depo.son_kayit(o["appid"])
        s = f"<b>{o['no']}.</b> {escape(b.depo.oyun_adi(o['appid']))}"
        if son and son["steam_fiyat"] is not None:
            s += f" – {para(son['steam_fiyat'])}"
            if son["steam_indirim"]:
                s += f" (-%{son['steam_indirim']:.0f})"
        if son and son["en_ucuz"] is not None and (son["steam_fiyat"] is None or son["en_ucuz"] < son["steam_fiyat"]):
            s += f" · {escape(son['en_ucuz_magaza'])} {para(son['en_ucuz'])}"
        if o.get("hedef") is not None:
            s += f" 🎯{para(o['hedef'])}"
        if o["kaynak"] == "istek_listesi":
            s += " ⭐"
        satirlar.append(s)
    if any(o["kaynak"] == "istek_listesi" for o in oyunlar):
        satirlar.append("\n⭐ = Steam istek listenden")
    b.yaz("\n".join(satirlar))


def k_sil(b: Baglam, arg: str):
    oyun = _no(b, arg.strip())
    b.depo.oyun_sil(b.k, oyun["no"])
    ek = ""
    if oyun["kaynak"] == "istek_listesi":
        ek = "\n⚠️ Bu oyun Steam istek listende; oradan silmezsen bir sonraki kontrolde tekrar eklenir."
    b.yaz(f"🗑️ {escape(b.depo.oyun_adi(oyun['appid']))} takipten çıkarıldı.{ek}")


def k_hedef(b: Baglam, arg: str):
    p = arg.split()
    if len(p) != 2:
        raise KomutHatasi("Kullanım: <code>/hedef 3 19.99</code> (kaldırmak için <code>/hedef 3 0</code>)")
    oyun = _no(b, p[0])
    fiyat = _sayi(p[1])
    oyun["hedef"] = fiyat if fiyat > 0 else None
    oyun["son_bildirim"] = None
    ad = escape(b.depo.oyun_adi(oyun["appid"]))
    b.yaz(f"🎯 {ad}: " + (f"{para(fiyat)} altına inince haber vereceğim." if fiyat > 0 else "hedef kaldırıldı."))


def k_oran(b: Baglam, arg: str):
    oran = _sayi(arg.strip().lstrip("%")) if arg.strip() else None
    if oran is None or not 1 <= oran <= 99:
        raise KomutHatasi(f"Şu anki eşik: %{b.k['oran']}. Değiştirmek için: <code>/oran 30</code>")
    b.k["oran"] = int(oran)
    b.yaz(f"📉 Artık %{int(oran)} ve üzeri indirimlerde haber vereceğim.")


def k_grafik(b: Baglam, arg: str):
    oyun = _no(b, arg.strip())
    gecmis = b.depo.gecmis.get(oyun["appid"], [])
    if not gecmis:
        raise KomutHatasi("Bu oyun için henüz fiyat kaydı yok, bir sonraki kontrolden sonra dene.")
    ad = b.depo.oyun_adi(oyun["appid"])
    try:
        telegram.resim_gonder(b.sohbet, fiyat_grafigi(ad, gecmis, oyun.get("hedef")),
                              f"📈 {escape(ad)} – {len(gecmis)} kayıt")
    except telegram.Ulasilamiyor:
        b.k["pasif"] = True


def k_steam(b: Baglam, arg: str):
    arg = arg.strip()
    if not arg:
        durum = "açık" if b.k.get("steam_id") else "kapalı"
        raise KomutHatasi(f"İstek listesi takibi şu an {durum}.\n"
                          "Açmak için: <code>/steam https://steamcommunity.com/id/kullanici-adin</code>")
    if arg.lower() in ("kapat", "kapa", "iptal"):
        b.k["steam_id"] = None
        silinen = [o for o in b.k["oyunlar"] if o["kaynak"] == "istek_listesi"]
        for o in silinen:
            b.depo.oyun_sil(b.k, o["no"])
        b.yaz(f"İstek listesi takibi kapatıldı, {len(silinen)} oyun listeden çıkarıldı.")
        return
    try:
        b.k["steam_id"] = steam.steam_id_bul(arg)
    except steam.SteamHatasi as e:
        raise KomutHatasi(str(e)) from None
    eklenen, _ = istek_listesi_esitle(b.depo, b.k)
    if not any(o["kaynak"] == "istek_listesi" for o in b.k["oyunlar"]):
        b.yaz("⚠️ Profil bulundu ama istek listesi boş görünüyor.\n"
              "Steam → Profil → Profili Düzenle → <b>Gizlilik Ayarları</b> → "
              "<b>Oyun ayrıntıları: Herkese açık</b> yapman gerekiyor.")
        return
    b.zorla.add("fiyat")
    b.yaz(f"⭐ İstek listesi bağlandı: {eklenen} oyun takibe alındı. Fiyatları birazdan kontrol ediyorum.")


def k_epic(b: Baglam, arg: str):
    arg = arg.strip().lower()
    if arg in ("kapat", "kapa"):
        b.k["epic"] = False
        b.yaz("🔕 Epic ücretsiz oyun bildirimleri kapatıldı. Açmak için <code>/epic ac</code>")
        return
    if arg in ("ac", "aç"):
        b.k["epic"] = True
        b.yaz("🔔 Epic ücretsiz oyun bildirimleri açıldı.")
        return
    simdi, yakinda = epic.ucretsiz_oyunlar()
    b.yaz(epic_mesaji(simdi, yakinda, "🎁 <b>Epic'te şu an ücretsiz</b>"))


def k_kontrol(b: Baglam, arg: str):
    b.zorla.add("fiyat")
    b.yaz("🔄 Fiyatlar kontrol ediliyor… İndirim varsa mesaj gelecek.")


def k_verilerimisil(b: Baglam, arg: str):
    if arg.strip().lower() != "evet":
        raise KomutHatasi("Takip listen, ayarların ve Steam bağlantın kalıcı olarak silinecek.\n"
                          "Emin misin? Onaylamak için: <code>/verilerimisil evet</code>")
    del b.depo.kullanicilar[b.sohbet]
    b.depo.degisti = True
    ilet(b.depo, b.sohbet, "🗑️ Tüm verilerin silindi. Tekrar kullanmak istersen /start yazman yeterli.")


def k_yardim(b: Baglam, arg: str):
    b.yaz(YARDIM + (YONETICI_YARDIM if b.yonetici else ""))


# ------------------------------------------------------------------ yönetici komutları
def _yonetici(b: Baglam):
    if not b.yonetici:
        raise KomutHatasi("Böyle bir komut yok. Komutlar için /yardim")


def k_istatistik(b: Baglam, arg: str):
    _yonetici(b)
    satirlar = [f"👥 <b>{len(b.depo.kullanicilar)} kullanıcı</b> · "
                f"{len(b.depo.tum_appidler())} farklı oyun takipte", ""]
    for cid, k in sorted(b.depo.kullanicilar.items(), key=lambda x: x[1]["katildi"]):
        durum = " 🚫engelli" if k["engelli"] else " 💤pasif" if k["pasif"] else ""
        satirlar.append(f"<code>{cid}</code> {escape(k['ad'])} – {len(k['oyunlar'])} oyun{durum}")
    b.yaz("\n".join(satirlar))


def k_engelle(b: Baglam, arg: str, deger: bool = True):
    _yonetici(b)
    hedef = arg.strip()
    if hedef not in b.depo.kullanicilar:
        raise KomutHatasi("Kullanıcı bulunamadı. ID'leri /istatistik ile görebilirsin.")
    if hedef == b.sohbet:
        raise KomutHatasi("Kendini engelleyemezsin 🙂")
    b.depo.kullanicilar[hedef]["engelli"] = deger
    b.depo.degisti = True
    b.yaz(f"{'🚫 Engellendi' if deger else '✅ Engel kaldırıldı'}: {escape(b.depo.kullanicilar[hedef]['ad'])}")


def k_engelkaldir(b: Baglam, arg: str):
    k_engelle(b, arg, deger=False)


def k_duyuru(b: Baglam, arg: str):
    _yonetici(b)
    if not arg.strip():
        raise KomutHatasi("Kullanım: <code>/duyuru mesajın</code>")
    alicilar = b.depo.aktif_kullanicilar()
    for cid, _ in alicilar:
        ilet(b.depo, cid, f"📢 {escape(arg.strip())}")
    b.yaz(f"Duyuru {len(alicilar)} kişiye gönderildi.")


KOMUTLAR = {
    "ekle": k_ekle, "liste": k_liste, "sil": k_sil, "hedef": k_hedef, "oran": k_oran,
    "grafik": k_grafik, "steam": k_steam, "epic": k_epic, "kontrol": k_kontrol,
    "verilerimisil": k_verilerimisil,
    "yardim": k_yardim, "yardım": k_yardim, "start": k_yardim, "help": k_yardim,
    "istatistik": k_istatistik, "engelle": k_engelle, "engelkaldir": k_engelkaldir, "duyuru": k_duyuru,
}


def mesaj_isle(b: Baglam, metin: str):
    metin = metin.strip()
    if metin.startswith("/"):
        komut, _, arg = metin[1:].partition(" ")
        komut = komut.split("@")[0].lower()  # /ekle@BotAdi biçimi
    elif "store.steampowered.com/app/" in metin:
        komut, arg = "ekle", metin  # direkt Steam linki gönderildi
    else:
        b.yaz("Anlamadım 🤔 Komutları görmek için /yardim yaz.")
        return
    islev = KOMUTLAR.get(komut)
    if not islev:
        b.yaz(f"Böyle bir komut yok: /{escape(komut)}\nKomutlar için /yardim")
        return
    try:
        islev(b, arg.strip())
    except KomutHatasi as e:
        b.yaz(f"⚠️ {e}")
    except Exception:
        log.exception("Komut hatası: /%s", komut)
        b.yaz("❌ Bir hata oluştu, biraz sonra tekrar dene.")


def isle(depo: Depo) -> set:
    """Yeni Telegram mesajlarını işler. Hemen yapılması istenen görevleri döndürür."""
    zorla: set = set()
    sayac: dict[str, int] = {}
    for guncelleme in telegram.yeni_mesajlar(depo.durum.get("telegram_offset", 0)):
        depo.durum["telegram_offset"] = guncelleme["update_id"] + 1
        mesaj = guncelleme.get("message") or {}
        sohbet_bilgi = mesaj.get("chat", {})
        if sohbet_bilgi.get("type") != "private" or not mesaj.get("text"):
            continue  # gruplar ve metin olmayan mesajlar yok sayılır
        sohbet = str(sohbet_bilgi["id"])

        k = depo.kullanicilar.get(sohbet)
        if k and k["engelli"]:
            continue
        sayac[sohbet] = sayac.get(sohbet, 0) + 1
        if sayac[sohbet] > MAX_KOMUT_CALISMA_BASI:
            if sayac[sohbet] == MAX_KOMUT_CALISMA_BASI + 1:
                ilet(depo, sohbet, "⏳ Çok fazla mesaj gönderdin, kalanları işlemedim. Biraz sonra tekrar dene.")
            continue
        if k is None:
            if len(depo.kullanicilar) >= MAX_KULLANICI and sohbet != telegram.yonetici_id():
                ilet(depo, sohbet, "😔 Bot şu an kapasitesine ulaştı, yeni kullanıcı alamıyor.")
                continue
            k = depo.kullanicilar[sohbet] = yeni_kullanici(sohbet_bilgi.get("first_name", "")[:40])
            ilet(depo, sohbet, HOSGELDIN)
            if mesaj["text"].strip().split("@")[0] in ("/start", "/yardim", "/help"):
                continue  # hoş geldin mesajı yardımı zaten içeriyor
        k["pasif"] = False  # botu engelleyip tekrar yazan kullanıcı
        mesaj_isle(Baglam(depo, sohbet, k, zorla), mesaj["text"])
    return zorla
