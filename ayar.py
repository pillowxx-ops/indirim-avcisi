"""Ortak ayarlar, dosya okuma/yazma ve biçimlendirme yardımcıları."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERI = Path(os.environ.get("INDIRIM_VERI", KOK / "veri"))
DOCS = Path(os.environ.get("INDIRIM_DOCS", KOK / "docs"))
TR_SAAT = timezone(timedelta(hours=3))
HTTP_BASLIK = {"User-Agent": "indirim-avcisi/1.0 (kisisel hobi projesi)"}
VARSAYILAN_ORAN = 20


def _env_dosyasi_yukle():
    """Yerelde test ederken .env dosyasındaki değerleri ortam değişkenine aktarır.
    GitHub'da bu değerler Secrets'tan gelir, .env dosyası oraya gönderilmez."""
    env = KOK / ".env"
    if env.exists():
        for satir in env.read_text(encoding="utf-8").splitlines():
            if "=" in satir and not satir.lstrip().startswith("#"):
                k, v = satir.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


_env_dosyasi_yukle()


def simdi() -> datetime:
    return datetime.now(timezone.utc)


def json_oku(ad: str, varsayilan):
    yol = VERI / ad
    if not yol.exists():
        return varsayilan
    return json.loads(yol.read_text(encoding="utf-8"))


def json_yaz(ad: str, veri):
    VERI.mkdir(parents=True, exist_ok=True)
    (VERI / ad).write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def para(tutar, birim: str = "USD") -> str:
    if tutar is None:
        return "?"
    if birim == "USD":
        return f"${tutar:,.2f}"
    metin = f"{tutar:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{metin} {'TL' if birim == 'TRY' else birim}"


def tr_tarih(zaman: datetime) -> str:
    return zaman.astimezone(TR_SAAT).strftime("%d.%m.%Y %H:%M")
