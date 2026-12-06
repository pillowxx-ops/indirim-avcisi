"""Telegram'dan gelen komutları işler. Sadece sahibin (TELEGRAM_CHAT_ID) mesajları dikkate alınır."""
import logging
import re
from html import escape

import telegram
from ayar import para
from depo import Depo
from grafik import fiyat_grafigi
from kaynaklar import cheapshark, steam
from kontrol import epic_kontrol, fiyatlari_getir, istek_listesi_esitle, magaza_adi
from mesajlar import YARDIM, oyun_ozeti

log = logging.getLogger(__name__)


class KomutHatasi(Exception):
    """Kullanıcıya gösterilecek hata mesajı."""


def _sayi(s: str) -> float:
    try:
        return float(s.replace(",", ".").replace("$", ""))
    except ValueError:
        raise KomutHatasi(f"'{escape(s)}' bir sayı değil") from None


def _no(depo: Depo, s: str) -> dict:
    if not s.lstrip("#").isdigit():
        raise KomutHatasi("Oyun numarasını yaz. Numaraları /liste ile görebilirsin.")
    oyun = depo.oyun(int(s.lstrip("#")))
    if not oyun:
        raise KomutHatasi(f"{escape(s)} numaralı oyun yok. /liste ile kontrol et.")
    return oyun


# ------------------------------------------------------------------ komutlar
def k_ekle(depo: Depo, arg: str, zorla: set):
    if not arg:
        raise KomutHatasi("Kullanım: <code>/ekle elden ring 25</code> veya Steam linki")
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
    ad = ad or steam.oyun_adi(appid)
    if not ad:
        raise KomutHatasi("Bu Steam oyunu bulunamadı.")

    oyun, yeni = depo.oyun_ekle(appid, ad, "elle", hedef)
    if oyun["kaynak"] == "istek_listesi" and not yeni:
        oyun["kaynak"] = "elle"  # istek listesinden silinse de takipte kalsın
    if oyun.get("cs_id") is None:
        oyun["cs_id"] = cheapshark.oyun_id_bul(appid) or ""
    if not depo.durum["magazalar"]:
        depo.durum["magazalar"] = cheapshark.magazalar()

    s, cs = fiyatlari_getir(depo, [oyun])
    s, c = s.get(appid), cs.get(oyun["cs_id"] or "")
    m_adi = magaza_adi(depo, c["magaza_id"]) if c else ""
    if s or c:
        depo.fiyat_kaydet(appid, s, c, m_adi)
    bas = "✅ Takibe alındı" if yeni else "ℹ️ Zaten takipteydi" + (", hedef güncellendi" if hedef else "")
    satirlar = [bas, ""] + oyun_ozeti(oyun, s, c, m_adi)
    if not s and not c:
        satirlar.append("⚠️ Bu oyunun şu an satılık bir fiyatı yok (ücretsiz ya da henüz çıkmamış olabilir).")
    if ad and sorgu.lower() not in ad.lower() and not steam.appid_bul(sorgu):
        satirlar.append("\nYanlış oyunsa <code>/sil {}</code> yazıp Steam linkiyle tekrar ekle.".format(oyun["no"]))
    telegram.gonder("\n".join(satirlar))


def k_liste(depo: Depo, arg: str, zorla: set):
    if not depo.oyunlar:
        telegram.gonder("Takip listen boş. <code>/ekle oyun adı</code> ile ekleyebilirsin.")
        return
    satirlar = [f"📋 <b>Takip listen</b> ({len(depo.oyunlar)} oyun, indirim eşiği %{depo.ayarlar['oran']})", ""]
    for o in sorted(depo.oyunlar, key=lambda o: o["no"]):
        son = depo.son_kayit(o["appid"])
        s = f"<b>{o['no']}.</b> {escape(o.get('ad') or str(o['appid']))}"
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
    if any(o["kaynak"] == "istek_listesi" for o in depo.oyunlar):
        satirlar.append("\n⭐ = Steam istek listenden")
    telegram.gonder("\n".join(satirlar))


def k_sil(depo: Depo, arg: str, zorla: set):
    oyun = _no(depo, arg.strip())
    depo.oyun_sil(oyun["no"])
    ek = ""
    if oyun["kaynak"] == "istek_listesi":
        ek = "\n⚠️ Bu oyun Steam istek listende; oradan silmezsen bir sonraki kontrolde tekrar eklenir."
    telegram.gonder(f"🗑️ {escape(oyun['ad'] or '')} takipten çıkarıldı.{ek}")


def k_hedef(depo: Depo, arg: str, zorla: set):
    p = arg.split()
    if len(p) != 2:
        raise KomutHatasi("Kullanım: <code>/hedef 3 19.99</code> (kaldırmak için <code>/hedef 3 0</code>)")
    oyun = _no(depo, p[0])
    fiyat = _sayi(p[1])
    oyun["hedef"] = fiyat if fiyat > 0 else None
    oyun["son_bildirim"] = None
    depo.degisti = True
    telegram.gonder(f"🎯 {escape(oyun['ad'])}: " +
                    (f"{para(fiyat)} altına inince haber vereceğim." if fiyat > 0 else "hedef kaldırıldı."))


def k_oran(depo: Depo, arg: str, zorla: set):
    oran = _sayi(arg.strip().lstrip("%")) if arg.strip() else None
    if oran is None or not 1 <= oran <= 99:
        raise KomutHatasi(f"Şu anki eşik: %{depo.ayarlar['oran']}. Değiştirmek için: <code>/oran 30</code>")
    depo.ayarlar["oran"] = int(oran)
    telegram.gonder(f"📉 Artık %{int(oran)} ve üzeri indirimlerde haber vereceğim.")


def k_grafik(depo: Depo, arg: str, zorla: set):
    oyun = _no(depo, arg.strip())
    gecmis = depo.gecmis.get(oyun["appid"], [])
    if not gecmis:
        raise KomutHatasi("Bu oyun için henüz fiyat kaydı yok, bir sonraki kontrolden sonra dene.")
    telegram.resim_gonder(fiyat_grafigi(oyun["ad"], gecmis, oyun.get("hedef")),
                          f"📈 {escape(oyun['ad'])} – {len(gecmis)} kayıt")


def k_steam(depo: Depo, arg: str, zorla: set):
    arg = arg.strip()
    if not arg:
        durum = "açık" if depo.ayarlar.get("steam_id") else "kapalı"
        raise KomutHatasi(f"İstek listesi takibi şu an {durum}.\n"
                          "Açmak için: <code>/steam https://steamcommunity.com/id/kullanici-adin</code>")
    if arg.lower() in ("kapat", "kapa", "iptal"):
        depo.ayarlar["steam_id"] = None
        silinen = [o for o in depo.oyunlar if o["kaynak"] == "istek_listesi"]
        for o in silinen:
            depo.oyun_sil(o["no"])
        telegram.gonder(f"İstek listesi takibi kapatıldı, {len(silinen)} oyun listeden çıkarıldı.")
        return
    try:
        depo.ayarlar["steam_id"] = steam.steam_id_bul(arg)
    except steam.SteamHatasi as e:
        raise KomutHatasi(str(e)) from None
    eklenen, _ = istek_listesi_esitle(depo)
    if eklenen == 0 and not any(o["kaynak"] == "istek_listesi" for o in depo.oyunlar):
        telegram.gonder("⚠️ Profil bulundu ama istek listesi boş görünüyor.\n"
                        "Steam → Profil → Profili Düzenle → <b>Gizlilik Ayarları</b> → "
                        "<b>Oyun ayrıntıları: Herkese açık</b> yapman gerekiyor.")
        return
    zorla.add("fiyat")
    telegram.gonder(f"⭐ İstek listesi bağlandı: {eklenen} oyun takibe alındı. "
                    "Fiyatları birazdan kontrol ediyorum.")


def k_epic(depo: Depo, arg: str, zorla: set):
    epic_kontrol(depo, her_zaman_gonder=True)


def k_kontrol(depo: Depo, arg: str, zorla: set):
    zorla.add("fiyat")
    telegram.gonder("🔄 Fiyatlar kontrol ediliyor… İndirim varsa mesaj gelecek.")


def k_yardim(depo: Depo, arg: str, zorla: set):
    telegram.gonder(YARDIM)


KOMUTLAR = {
    "ekle": k_ekle, "liste": k_liste, "sil": k_sil, "hedef": k_hedef, "oran": k_oran,
    "grafik": k_grafik, "steam": k_steam, "epic": k_epic, "kontrol": k_kontrol,
    "yardim": k_yardim, "yardım": k_yardim, "start": k_yardim, "help": k_yardim,
}


def mesaj_isle(depo: Depo, metin: str, zorla: set):
    metin = metin.strip()
    if metin.startswith("/"):
        komut, _, arg = metin[1:].partition(" ")
        komut = komut.split("@")[0].lower()  # /ekle@BotAdi biçimi
    elif "store.steampowered.com/app/" in metin:
        komut, arg = "ekle", metin  # direkt Steam linki gönderildi
    else:
        telegram.gonder("Anlamadım 🤔 Komutları görmek için /yardim yaz.")
        return
    islev = KOMUTLAR.get(komut)
    if not islev:
        telegram.gonder(f"Böyle bir komut yok: /{escape(komut)}\nKomutlar için /yardim")
        return
    try:
        islev(depo, arg.strip(), zorla)
    except KomutHatasi as e:
        telegram.gonder(f"⚠️ {e}")
    except Exception:
        log.exception("Komut hatası: %s", metin)
        telegram.gonder("❌ Bir hata oluştu, biraz sonra tekrar dene.")


def isle(depo: Depo) -> set:
    """Yeni Telegram mesajlarını işler. Hemen yapılması istenen görevleri döndürür."""
    zorla: set = set()
    sahip = telegram.sohbet_id()
    for guncelleme in telegram.yeni_mesajlar(depo.durum.get("telegram_offset", 0)):
        depo.durum["telegram_offset"] = guncelleme["update_id"] + 1
        mesaj = guncelleme.get("message") or {}
        if str(mesaj.get("chat", {}).get("id")) != sahip:
            continue  # bot herkese açık olabilir; sadece sahibin komutlarını dinle
        if mesaj.get("text"):
            mesaj_isle(depo, mesaj["text"], zorla)
    return zorla
