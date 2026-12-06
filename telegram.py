"""Telegram Bot API. Token yoksa mesajları konsola yazar (yerel test için)."""
import os
import time

import requests

API = "https://api.telegram.org/bot{token}/{metod}"


class Ulasilamiyor(Exception):
    """Kullanıcı botu engellemiş ya da hesabını silmiş."""


def _token():
    return os.environ.get("TELEGRAM_TOKEN", "")


def yonetici_id() -> str:
    return os.environ.get("TELEGRAM_CHAT_ID", "")


def _cagir(metod: str, **kwargs):
    for deneme in range(3):
        r = requests.post(API.format(token=_token(), metod=metod), timeout=30, **kwargs)
        veri = r.json()
        if veri.get("ok"):
            return veri["result"]
        if r.status_code == 429:  # çok hızlı gönderim: Telegram'ın söylediği kadar bekle
            time.sleep(veri.get("parameters", {}).get("retry_after", 1) + 0.5)
            continue
        aciklama = veri.get("description", "")
        if r.status_code == 403 or "chat not found" in aciklama:
            raise Ulasilamiyor(aciklama)
        raise RuntimeError(f"Telegram {metod} hatası: {aciklama}")
    raise RuntimeError(f"Telegram {metod}: çok fazla deneme")


def gonder(sohbet: str, metin: str):
    if not _token():
        print(f"[TELEGRAM → {sohbet}]", metin, sep="\n")
        return
    # Telegram mesaj sınırı 4096 karakter
    parcalar, parca = [], ""
    for satir in metin.split("\n"):
        if len(parca) + len(satir) + 1 > 3900:
            parcalar.append(parca)
            parca = ""
        parca += satir + "\n"
    parcalar.append(parca)
    for p in filter(str.strip, parcalar):
        _cagir("sendMessage", data={"chat_id": sohbet, "text": p, "parse_mode": "HTML",
                                    "disable_web_page_preview": True})
        time.sleep(0.05)  # Telegram saniyede ~30 mesaj sınırı


def resim_gonder(sohbet: str, png: bytes, aciklama: str = ""):
    if not _token():
        print(f"[TELEGRAM RESİM → {sohbet}] {aciklama} ({len(png)} bayt)")
        return
    _cagir("sendPhoto", data={"chat_id": sohbet, "caption": aciklama, "parse_mode": "HTML"},
           files={"photo": ("grafik.png", png, "image/png")})


def yeni_mesajlar(offset: int) -> list[dict]:
    if not _token():
        return []
    return _cagir("getUpdates", data={"offset": offset, "timeout": 0,
                                      "allowed_updates": '["message"]'})
