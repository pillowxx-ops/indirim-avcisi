"""Telegram Bot API. Token/sohbet ID yoksa mesajları konsola yazar (yerel test için)."""
import os

import requests

API = "https://api.telegram.org/bot{token}/{metod}"


def _token():
    return os.environ.get("TELEGRAM_TOKEN", "")


def sohbet_id() -> str:
    return os.environ.get("TELEGRAM_CHAT_ID", "")


def aktif() -> bool:
    return bool(_token() and sohbet_id())


def _cagir(metod: str, **kwargs):
    r = requests.post(API.format(token=_token(), metod=metod), timeout=30, **kwargs)
    veri = r.json()
    if not veri.get("ok"):
        raise RuntimeError(f"Telegram {metod} hatası: {veri.get('description')}")
    return veri["result"]


def gonder(metin: str):
    if not aktif():
        print("[TELEGRAM]", metin, sep="\n")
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
        _cagir("sendMessage", data={"chat_id": sohbet_id(), "text": p, "parse_mode": "HTML",
                                    "disable_web_page_preview": True})


def resim_gonder(png: bytes, aciklama: str = ""):
    if not aktif():
        print(f"[TELEGRAM RESİM] {aciklama} ({len(png)} bayt)")
        return
    _cagir("sendPhoto", data={"chat_id": sohbet_id(), "caption": aciklama, "parse_mode": "HTML"},
           files={"photo": ("grafik.png", png, "image/png")})


def yeni_mesajlar(offset: int) -> list[dict]:
    if not _token():
        return []
    return _cagir("getUpdates", data={"offset": offset, "timeout": 0,
                                      "allowed_updates": '["message"]'})
