"""Steam resmi mağaza API'leri: fiyat, oyun adı, arama, istek listesi."""
import re

import requests

from ayar import HTTP_BASLIK

MAGAZA = "https://store.steampowered.com"
BOLGE = "tr"  # Türkiye fiyatları (2023'ten beri USD)


class SteamHatasi(Exception):
    pass


def _get(url, **params):
    r = requests.get(url, params=params, headers=HTTP_BASLIK, timeout=25)
    r.raise_for_status()
    return r


def appid_bul(metin: str):
    """'https://store.steampowered.com/app/620/Portal_2/' veya '620' -> 620"""
    m = re.search(r"store\.steampowered\.com/app/(\d+)", metin)
    if m:
        return int(m.group(1))
    return int(metin) if metin.strip().isdigit() else None


def oyun_ara(terim: str, adet: int = 5) -> list[dict]:
    r = _get(f"{MAGAZA}/api/storesearch/", term=terim, cc=BOLGE, l="turkish").json()
    return [{"appid": i["id"], "ad": i["name"]} for i in r.get("items", [])[:adet]]


def oyun_adi(appid: int) -> str | None:
    veri = _get(f"{MAGAZA}/api/appdetails", appids=appid, cc=BOLGE, filters="basic").json()
    oge = veri.get(str(appid), {})
    return oge.get("data", {}).get("name") if oge.get("success") else None


def fiyatlar(appidler: list[int]) -> dict[int, dict]:
    """Toplu fiyat sorgusu. Ücretsiz/satışta olmayan oyunlar sonuçta yer almaz.
    Dönüş: {appid: {"fiyat", "ilk_fiyat", "indirim", "birim"}}"""
    sonuc = {}
    for i in range(0, len(appidler), 25):
        parca = appidler[i:i + 25]
        veri = _get(f"{MAGAZA}/api/appdetails", appids=",".join(map(str, parca)),
                    cc=BOLGE, filters="price_overview").json()
        for appid, oge in (veri or {}).items():
            po = oge.get("data") if oge.get("success") else None
            if isinstance(po, dict) and "price_overview" in po:
                po = po["price_overview"]
                sonuc[int(appid)] = {
                    "fiyat": po["final"] / 100,
                    "ilk_fiyat": po["initial"] / 100,
                    "indirim": po.get("discount_percent", 0),
                    "birim": po.get("currency", "USD"),
                }
    return sonuc


def steam_id_bul(profil: str) -> str:
    """Profil linki, özel ad veya 17 haneli ID -> 17 haneli SteamID64"""
    profil = profil.strip().rstrip("/")
    if re.fullmatch(r"\d{17}", profil):
        return profil
    m = re.search(r"/profiles/(\d{17})", profil)
    if m:
        return m.group(1)
    m = re.search(r"/id/([^/?#]+)", profil)
    ozel_ad = m.group(1) if m else profil
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,64}", ozel_ad):
        raise SteamHatasi("Steam profil linki anlaşılamadı")
    xml = _get(f"https://steamcommunity.com/id/{ozel_ad}/", xml=1).text
    m = re.search(r"<steamID64>(\d{17})</steamID64>", xml)
    if not m:
        raise SteamHatasi("Bu adla bir Steam profili bulunamadı")
    return m.group(1)


def istek_listesi(steam_id: str) -> list[int]:
    """Profil ve istek listesi herkese açık değilse boş liste döner."""
    veri = _get("https://api.steampowered.com/IWishlistService/GetWishlist/v1/",
                steamid=steam_id).json()
    return [int(o["appid"]) for o in veri.get("response", {}).get("items", [])]


def magaza_linki(appid: int) -> str:
    return f"{MAGAZA}/app/{appid}/"
