"""Periyodik görevler: istek listesi eşitleme, fiyat kontrolü, Epic ücretsiz oyunlar."""
import logging

from ayar import simdi
from depo import Depo
from kaynaklar import cheapshark, epic, steam
from kurallar import bildirim_gerekli_mi, degerlendir
from mesajlar import epic_mesaji, indirim_mesaji
import telegram

log = logging.getLogger(__name__)
TOPLU_SINIR = 15  # her çalışmada en fazla bu kadar yeni oyunun adı/ID'si sorgulanır


def magaza_adi(depo: Depo, magaza_id: str) -> str:
    return depo.durum["magazalar"].get(magaza_id, f"Mağaza {magaza_id}")


def istek_listesi_esitle(depo: Depo) -> tuple[int, int]:
    steam_id = depo.ayarlar.get("steam_id")
    if not steam_id:
        return 0, 0
    liste = set(steam.istek_listesi(steam_id))
    eski = {o["appid"] for o in depo.oyunlar if o["kaynak"] == "istek_listesi"}
    if not liste and eski:
        # Liste birden boş geldiyse muhtemelen profil gizlendi; takibi silmeyelim
        log.warning("İstek listesi boş geldi, değişiklik yapılmadı")
        return 0, 0
    eklenen = 0
    for appid in liste - eski:
        _, yeni = depo.oyun_ekle(appid, None, "istek_listesi")
        eklenen += yeni
    silinen = 0
    for oyun in [o for o in depo.oyunlar if o["kaynak"] == "istek_listesi" and o["appid"] not in liste]:
        depo.oyun_sil(oyun["no"])
        silinen += 1
    return eklenen, silinen


def eksikleri_tamamla(depo: Depo, sinir: int = TOPLU_SINIR):
    """Adı veya CheapShark ID'si bilinmeyen oyunları tamamlar (her çalışmada biraz)."""
    for oyun in [o for o in depo.oyunlar if not o.get("ad")][:sinir]:
        oyun["ad"] = steam.oyun_adi(oyun["appid"]) or f"Steam #{oyun['appid']}"
    for oyun in [o for o in depo.oyunlar if o.get("cs_id") is None][:sinir]:
        oyun["cs_id"] = cheapshark.oyun_id_bul(oyun["appid"]) or ""  # "" = CheapShark'ta yok
    if not depo.durum["magazalar"]:
        depo.durum["magazalar"] = cheapshark.magazalar()


def fiyatlari_getir(depo: Depo, oyunlar: list[dict]) -> tuple[dict, dict]:
    steam_fiyat = steam.fiyatlar([o["appid"] for o in oyunlar])
    cs_idler = [o["cs_id"] for o in oyunlar if o.get("cs_id")]
    try:
        cs = cheapshark.oyun_bilgileri(cs_idler) if cs_idler else {}
    except Exception:
        log.exception("CheapShark hatası, sadece Steam fiyatlarıyla devam ediliyor")
        cs = {}
    return steam_fiyat, cs


def fiyat_kontrol(depo: Depo):
    try:
        istek_listesi_esitle(depo)
    except Exception:
        log.exception("İstek listesi eşitlenemedi")
    eksikleri_tamamla(depo)
    if not depo.oyunlar:
        return
    steam_fiyat, cs = fiyatlari_getir(depo, depo.oyunlar)
    oran = depo.ayarlar.get("oran", 20)
    bildirimler = []
    for oyun in depo.oyunlar:
        s = steam_fiyat.get(oyun["appid"])
        c = cs.get(oyun.get("cs_id") or "")
        if not s and not c:
            continue
        m_adi = magaza_adi(depo, c["magaza_id"]) if c else ""
        gecmis = depo.gecmis.get(oyun["appid"], [])
        nedenler = degerlendir(oyun, s, c, gecmis, oran, m_adi)
        if bildirim_gerekli_mi(oyun, s, c, nedenler):
            bildirimler.append(indirim_mesaji(oyun, s, c, m_adi, nedenler))
        depo.fiyat_kaydet(oyun["appid"], s, c, m_adi)

    # Aynı anda çok indirim varsa (ör. Steam yaz indirimi) tek tek değil toplu gönder
    if len(bildirimler) > 3:
        telegram.gonder(f"🔥 <b>{len(bildirimler)} oyunda indirim var!</b>\n\n" +
                        "\n\n".join(bildirimler))
    else:
        for b in bildirimler:
            telegram.gonder(b)


def epic_kontrol(depo: Depo, her_zaman_gonder: bool = False):
    simdi_ucretsiz, yakinda = epic.ucretsiz_oyunlar()
    bildirilen = depo.durum["epic_bildirilen"]
    yeni = [o for o in simdi_ucretsiz if f"{o['id']}|{o['bitis'].isoformat()}" not in bildirilen]
    if her_zaman_gonder:
        telegram.gonder(epic_mesaji(simdi_ucretsiz, yakinda, "🎁 <b>Epic'te şu an ücretsiz</b>"))
    elif yeni:
        telegram.gonder(epic_mesaji(yeni, yakinda))
    for o in yeni:
        bildirilen.append(f"{o['id']}|{o['bitis'].isoformat()}")
    depo.durum["epic_bildirilen"] = bildirilen[-100:]

    def kaydedilebilir(liste):
        return [{**o, "baslangic": o["baslangic"].isoformat(), "bitis": o["bitis"].isoformat()}
                for o in liste]

    eski = (depo.durum.get("epic_simdi"), depo.durum.get("epic_yakinda"))
    depo.durum["epic_simdi"] = kaydedilebilir(simdi_ucretsiz)
    depo.durum["epic_yakinda"] = kaydedilebilir(yakinda)
    if eski != (depo.durum["epic_simdi"], depo.durum["epic_yakinda"]):
        depo.degisti = True
    depo.durum["epic_son"] = simdi().isoformat(timespec="seconds")
