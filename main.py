"""İndirim Avcısı ana programı. GitHub Actions bunu 15 dakikada bir çalıştırır.

    python main.py          -> komutları işle, zamanı gelen kontrolleri yap
    python main.py --hepsi  -> tüm kontrolleri hemen yap (yerel test için)
"""
import logging
import sys
from datetime import datetime, timedelta

import komutlar
import kontrol
import telegram
from ayar import simdi
from depo import Depo
from site_olustur import olustur as site_olustur

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")

ARALIKLAR = {
    "fiyat": timedelta(hours=1),
    "epic": timedelta(hours=3),
}
TOLERANS = timedelta(minutes=10)  # GitHub zamanlayıcısı birkaç dakika gecikebilir
HATA_ESIGI = 3                    # üst üste bu kadar hata olursa Telegram'dan haber ver


def zamani_geldi(depo: Depo, gorev: str) -> bool:
    son = depo.durum["son_calisma"].get(gorev)
    return son is None or simdi() - datetime.fromisoformat(son) >= ARALIKLAR[gorev] - TOLERANS


def gorev_calistir(depo: Depo, gorev: str, islev):
    try:
        islev(depo)
        depo.durum["hatalar"][gorev] = 0
    except Exception:
        log.exception("%s görevi başarısız", gorev)
        sayi = depo.durum["hatalar"].get(gorev, 0) + 1
        depo.durum["hatalar"][gorev] = sayi
        if sayi == HATA_ESIGI and telegram.yonetici_id():
            kontrol.ilet(depo, telegram.yonetici_id(),
                         f"⚠️ '{gorev}' kontrolü üst üste {sayi} kez başarısız oldu. "
                         "Kaynak geçici olarak erişilemez olabilir; düzelince sessizce devam edeceğim.")
    finally:
        depo.durum["son_calisma"][gorev] = simdi().isoformat(timespec="seconds")


def main(argv: list[str]) -> int:
    hepsi = "--hepsi" in argv
    depo = Depo()
    try:
        try:
            zorla = komutlar.isle(depo)
        except Exception:
            log.exception("Telegram mesajları alınamadı")
            zorla = set()
        if hepsi or "fiyat" in zorla or zamani_geldi(depo, "fiyat"):
            gorev_calistir(depo, "fiyat", kontrol.fiyat_kontrol)
        if hepsi or zamani_geldi(depo, "epic"):
            gorev_calistir(depo, "epic", kontrol.epic_kontrol)
        if hepsi or depo.degisti:
            site_olustur(depo)
    finally:
        depo.kaydet()  # hata olsa bile Telegram mesaj sırası vb. kaybolmasın
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
