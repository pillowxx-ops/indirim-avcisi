"""Periyodik görevler: istek listesi eşitleme, fiyat kontrolü, Epic ücretsiz oyunlar."""
import logging

import telegram
from ayar import simdi
from depo import Depo
from kaynaklar import cheapshark, epic, steam
from kurallar import bildirim_gerekli_mi, degerlendir
from mesajlar import epic_mesaji, indirim_mesaji

log = logging.getLogger(__name__)
TOPLU_SINIR = 40      # her çalışmada en fazla bu kadar yeni oyunun adı/ID'si sorgulanır
ISTEK_SINIRI = 200    # kişi başı istek listesinden alınacak en fazla oyun


def ilet(depo: Depo, sohbet: str, metin: str):
    """Mesaj gönderir; kullanıcı botu engellediyse onu pasif yapar (tekrar yazınca açılır)."""
    try:
        telegram.gonder(sohbet, metin)
    except telegram.Ulasilamiyor:
        log.info("Kullanıcıya ulaşılamıyor, pasif yapıldı")
        if sohbet in depo.kullanicilar:
            depo.kullanicilar[sohbet]["pasif"] = True


def magaza_adi(depo: Depo, magaza_id: str) -> str:
    return depo.durum["magazalar"].get(magaza_id, f"Mağaza {magaza_id}")


def istek_listesi_esitle(depo: Depo, k: dict) -> tuple[int, int]:
    if not k.get("steam_id"):
        return 0, 0
    liste = steam.istek_listesi(k["steam_id"])[:ISTEK_SINIRI]
    liste_k = set(liste)
    eski = {o["appid"] for o in k["oyunlar"] if o["kaynak"] == "istek_listesi"}
    if not liste_k and eski:
        # Liste birden boş geldiyse muhtemelen profil gizlendi; takibi silmeyelim
        log.warning("İstek listesi boş geldi, değişiklik yapılmadı")
        return 0, 0
    eklenen = 0
    for appid in liste:
        if appid not in eski:
            eklenen += depo.oyun_ekle(k, appid, "istek_listesi")[1]
    silinen = 0
    for oyun in [o for o in k["oyunlar"] if o["kaynak"] == "istek_listesi" and o["appid"] not in liste_k]:
        depo.oyun_sil(k, oyun["no"])
        silinen += 1
    return eklenen, silinen


def eksikleri_tamamla(depo: Depo, sinir: int = TOPLU_SINIR):
    """Adı veya CheapShark ID'si bilinmeyen oyunları tamamlar (her çalışmada biraz)."""
    # Tek bir oyundaki hata diğerlerinin kontrolünü durdurmasın: sorunlu olan sonraki çalışmada tekrar denenir
    takipte = [str(a) for a in depo.tum_appidler()]
    for a in [a for a in takipte if not depo.oyun_bilgi[a].get("ad")][:sinir]:
        try:
            depo.oyun_bilgi[a]["ad"] = steam.oyun_adi(int(a))
        except Exception:
            log.warning("Oyun adı alınamadı: %s", a)
    for a in [a for a in takipte if depo.oyun_bilgi[a].get("cs_id") is None][:sinir]:
        try:
            depo.oyun_bilgi[a]["cs_id"] = cheapshark.oyun_id_bul(int(a)) or ""  # "" = CheapShark'ta yok
        except Exception as e:
            log.warning("CheapShark ID alınamadı: %s (%s)", a, e)
    if not depo.durum["magazalar"]:
        try:
            depo.durum["magazalar"] = cheapshark.magazalar()
        except Exception:
            log.warning("CheapShark mağaza listesi alınamadı")


def fiyatlari_getir(depo: Depo, appidler: list[int]) -> tuple[dict, dict]:
    """Dönüş: ({appid: steam fiyatı}, {appid: cheapshark bilgisi})"""
    steam_fiyat = steam.fiyatlar(appidler) if appidler else {}
    cs_eslesme = {depo.bilgi(a).get("cs_id"): a for a in appidler if depo.bilgi(a).get("cs_id")}
    try:
        cs_ham = cheapshark.oyun_bilgileri(list(cs_eslesme)) if cs_eslesme else {}
    except Exception:
        log.exception("CheapShark hatası, sadece Steam fiyatlarıyla devam ediliyor")
        cs_ham = {}
    return steam_fiyat, {cs_eslesme[cid]: v for cid, v in cs_ham.items() if cid in cs_eslesme}


def fiyat_kontrol(depo: Depo):
    for _, k in depo.aktif_kullanicilar():
        try:
            istek_listesi_esitle(depo, k)
        except Exception:
            log.exception("İstek listesi eşitlenemedi")
    eksikleri_tamamla(depo)
    appidler = depo.tum_appidler()
    if not appidler:
        return
    steam_fiyat, cs = fiyatlari_getir(depo, appidler)

    # Önce her kullanıcı için kuralları değerlendir (geçmiş, bu çalışmanın fiyatını içermeden)
    for sohbet, k in depo.aktif_kullanicilar():
        bildirimler = []
        for oyun in k["oyunlar"]:
            s, c = steam_fiyat.get(oyun["appid"]), cs.get(oyun["appid"])
            if not s and not c:
                continue
            m_adi = magaza_adi(depo, c["magaza_id"]) if c else ""
            nedenler = degerlendir(oyun, s, c, depo.gecmis.get(oyun["appid"], []), k["oran"], m_adi)
            if bildirim_gerekli_mi(oyun, s, c, nedenler):
                bildirimler.append(indirim_mesaji(depo.gorunum(oyun), s, c, m_adi, nedenler))
        # Aynı anda çok indirim varsa (ör. Steam yaz indirimi) tek tek değil toplu gönder
        if len(bildirimler) > 3:
            ilet(depo, sohbet, f"🔥 <b>{len(bildirimler)} oyunda indirim var!</b>\n\n" +
                 "\n\n".join(bildirimler))
        else:
            for b in bildirimler:
                ilet(depo, sohbet, b)

    for appid in appidler:
        s, c = steam_fiyat.get(appid), cs.get(appid)
        if s or c:
            depo.fiyat_kaydet(appid, s, c, magaza_adi(depo, c["magaza_id"]) if c else "")


def _kaydedilebilir(liste):
    return [{**o, "baslangic": o["baslangic"].isoformat(), "bitis": o["bitis"].isoformat()} for o in liste]


def epic_kontrol(depo: Depo):
    simdi_ucretsiz, yakinda = epic.ucretsiz_oyunlar()
    bildirilen = depo.durum["epic_bildirilen"]
    yeni = [o for o in simdi_ucretsiz if f"{o['id']}|{o['bitis'].isoformat()}" not in bildirilen]
    if yeni:
        mesaj = epic_mesaji(yeni, yakinda)
        for sohbet, k in depo.aktif_kullanicilar():
            if k.get("epic", True):
                ilet(depo, sohbet, mesaj)
    for o in yeni:
        bildirilen.append(f"{o['id']}|{o['bitis'].isoformat()}")
    depo.durum["epic_bildirilen"] = bildirilen[-100:]

    eski = (depo.durum.get("epic_simdi"), depo.durum.get("epic_yakinda"))
    depo.durum["epic_simdi"] = _kaydedilebilir(simdi_ucretsiz)
    depo.durum["epic_yakinda"] = _kaydedilebilir(yakinda)
    if eski != (depo.durum["epic_simdi"], depo.durum["epic_yakinda"]):
        depo.degisti = True
    depo.durum["epic_son"] = simdi().isoformat(timespec="seconds")
