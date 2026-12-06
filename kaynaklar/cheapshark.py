"""CheapShark API: 20+ PC oyun mağazasındaki en ucuz fiyat ve tüm zamanların en düşüğü.
Fiyatlar ABD mağaza fiyatlarıdır (USD)."""
import requests

from ayar import HTTP_BASLIK

API = "https://www.cheapshark.com/api/1.0"


def _get(yol, **params):
    r = requests.get(f"{API}/{yol}", params=params, headers=HTTP_BASLIK, timeout=25)
    r.raise_for_status()
    return r.json()


def oyun_id_bul(appid: int) -> str | None:
    try:
        sonuc = _get("games", steamAppID=appid)
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return None  # CheapShark bu oyunu tanımıyor (boş liste yerine 404 dönüyor)
        raise
    return sonuc[0]["gameID"] if sonuc else None


def magazalar() -> dict[str, str]:
    return {m["storeID"]: m["storeName"] for m in _get("stores")}


def oyun_bilgileri(oyun_idler: list[str]) -> dict[str, dict]:
    """Dönüş: {oyun_id: {"en_ucuz", "magaza_id", "link", "dip_fiyat", "dip_tarih"}}"""
    sonuc = {}
    for i in range(0, len(oyun_idler), 25):
        veri = _get("games", ids=",".join(oyun_idler[i:i + 25]))
        for oid, oyun in (veri or {}).items():
            if not isinstance(oyun, dict) or not oyun.get("deals"):
                continue
            en_iyi = min(oyun["deals"], key=lambda d: float(d["price"]))
            dip = oyun.get("cheapestPriceEver") or {}
            sonuc[oid] = {
                "en_ucuz": float(en_iyi["price"]),
                "indirim": round(float(en_iyi.get("savings") or 0)),
                "magaza_id": en_iyi["storeID"],
                "link": f"https://www.cheapshark.com/redirect?dealID={en_iyi['dealID']}",
                "dip_fiyat": float(dip["price"]) if dip.get("price") else None,
                "dip_tarih": dip.get("date"),
            }
    return sonuc
