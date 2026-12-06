"""Epic Games Store haftalık ücretsiz oyunlar."""
from datetime import datetime

import requests

from ayar import HTTP_BASLIK

API = ("https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions"
       "?locale=tr&country=TR&allowCountries=TR")


def _link(oyun: dict) -> str:
    for kaynak in (oyun.get("offerMappings"), (oyun.get("catalogNs") or {}).get("mappings")):
        for m in kaynak or []:
            if m.get("pageSlug"):
                return f"https://store.epicgames.com/tr/p/{m['pageSlug']}"
    slug = (oyun.get("productSlug") or "").removesuffix("/home")
    if slug:
        return f"https://store.epicgames.com/tr/p/{slug}"
    return "https://store.epicgames.com/tr/free-games"


def _tarih(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def ucretsiz_oyunlar(veri: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Dönüş: (şu an ücretsiz olanlar, yakında ücretsiz olacaklar)"""
    if veri is None:
        r = requests.get(API, headers=HTTP_BASLIK, timeout=25)
        r.raise_for_status()
        veri = r.json()
    simdi, yakinda = [], []
    for oyun in veri["data"]["Catalog"]["searchStore"]["elements"]:
        if oyun.get("title", "").lower().startswith("mystery game"):
            continue  # Epic'in henüz açıklanmamış "gizemli oyun" yer tutucuları
        promosyonlar = oyun.get("promotions") or {}
        for grup, hedef in (("promotionalOffers", simdi), ("upcomingPromotionalOffers", yakinda)):
            for paket in promosyonlar.get(grup) or []:
                for teklif in paket.get("promotionalOffers") or []:
                    # discountPercentage == 0 -> fiyatın %0'ı, yani ücretsiz (diğerleri normal indirim)
                    if (teklif.get("discountSetting") or {}).get("discountPercentage") == 0:
                        hedef.append({
                            "id": oyun["id"],
                            "ad": oyun["title"],
                            "link": _link(oyun),
                            "baslangic": _tarih(teklif["startDate"]),
                            "bitis": _tarih(teklif["endDate"]),
                        })
    return simdi, yakinda
