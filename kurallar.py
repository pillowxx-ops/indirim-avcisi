"""Bildirim kuralları: hedef fiyat, indirim oranı, en düşük fiyat."""
from datetime import timedelta
from html import escape

from ayar import para


def degerlendir(oyun: dict, steam: dict | None, cs: dict | None, gecmis: list[dict],
                oran: float, magaza_adi: str = "") -> list[str]:
    """Tutan kuralların açıklamalarını döndürür (boşsa bildirim yok)."""
    nedenler = []
    hedef = oyun.get("hedef")
    birim = steam["birim"] if steam else "USD"

    if steam:
        if hedef is not None and steam["fiyat"] <= hedef:
            nedenler.append(f"🎯 Steam fiyatı hedefinin ({para(hedef, birim)}) altında")
        if steam["indirim"] >= oran:
            nedenler.append(f"📉 Steam'de %{steam['indirim']} indirim")
        onceki = [g["steam_fiyat"] for g in gecmis if g["steam_fiyat"] is not None]
        # En az 1 günlük geçmiş olmadan "en düşük" demek anlamsız
        if onceki and gecmis[-1]["zaman"] - gecmis[0]["zaman"] >= timedelta(days=1) \
                and steam["fiyat"] < min(onceki) * 0.99:
            nedenler.append("📊 Takip ettiğinden beri en düşük Steam fiyatı")

    if cs:
        ucuz_mu = steam is None or cs["en_ucuz"] < steam["fiyat"]
        if hedef is not None and cs["en_ucuz"] <= hedef and ucuz_mu and not (
                steam and steam["fiyat"] <= hedef):
            nedenler.append(f"🎯 {escape(magaza_adi)} fiyatı hedefinin altında")
        if cs.get("indirim", 0) >= oran and ucuz_mu:
            nedenler.append(f"📉 {escape(magaza_adi)}'da %{cs['indirim']:.0f} indirim")
        if cs.get("dip_fiyat") is not None and cs.get("indirim", 0) > 0 \
                and cs["en_ucuz"] <= cs["dip_fiyat"] + 0.005:
            nedenler.append("🏆 <b>Tüm zamanların en düşük fiyatı!</b>")
    return nedenler


def bildirim_gerekli_mi(oyun: dict, steam: dict | None, cs: dict | None, nedenler: list[str]) -> bool:
    """Aynı indirim için tekrar tekrar mesaj atmamak için son bildirilen fiyatı hatırlar.
    Fiyat tekrar yükselirse kural sıfırlanır, sonraki indirimde yine haber verilir."""
    fiyatlar = [x for x in ((steam or {}).get("fiyat"), (cs or {}).get("en_ucuz")) if x is not None]
    if not fiyatlar:
        return False
    en_dusuk = min(fiyatlar)
    son = oyun.get("son_bildirim")
    if son is not None and en_dusuk > son * 1.01:
        oyun["son_bildirim"] = son = None
    if nedenler and (son is None or en_dusuk < son - 0.005):
        oyun["son_bildirim"] = en_dusuk
        return True
    return False
