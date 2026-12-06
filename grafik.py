"""Fiyat geçmişi grafiği (Telegram'a resim olarak gönderilir)."""
import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from ayar import TR_SAAT  # noqa: E402


def fiyat_grafigi(ad: str, gecmis: list[dict], hedef: float | None = None) -> bytes:
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=130)
    zamanlar = [g["zaman"].astimezone(TR_SAAT) for g in gecmis]

    def ciz(alan, etiket, renk):
        noktalar = [(z, g[alan]) for z, g in zip(zamanlar, gecmis) if g[alan] is not None]
        if noktalar:
            x, y = zip(*noktalar)
            ax.step(x, y, where="post", label=etiket, color=renk, linewidth=2)
            ax.plot(x[-1], y[-1], "o", color=renk)

    ciz("steam_fiyat", "Steam (TR)", "#1b6fd8")
    ciz("en_ucuz", "En ucuz mağaza (ABD)", "#e0730b")
    dipler = [g["dip_fiyat"] for g in gecmis if g["dip_fiyat"] is not None]
    if dipler:
        ax.axhline(dipler[-1], color="#2a9d5c", linestyle=":",
                   label=f"Tüm zamanların en düşüğü, ABD (${dipler[-1]:.2f})")
    if hedef is not None:
        ax.axhline(hedef, color="#c0392b", linestyle="--", label=f"Hedefin (${hedef:.2f})")

    ax.set_title(ad, fontsize=13, loc="left", fontweight="bold")
    ax.set_ylabel("Fiyat ($)")
    ax.set_ylim(bottom=0)
    ax.grid(alpha=0.25)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m", tz=TR_SAAT))
    for kenar in ("top", "right"):
        ax.spines[kenar].set_visible(False)
    ax.legend(loc="lower left", fontsize=8, frameon=False)
    fig.tight_layout()
    tampon = io.BytesIO()
    fig.savefig(tampon, format="png")
    plt.close(fig)
    return tampon.getvalue()
