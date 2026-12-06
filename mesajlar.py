"""Telegram mesaj metinleri."""
from datetime import datetime, timezone
from html import escape

from ayar import TR_SAAT, para
from kaynaklar.steam import magaza_linki


def oyun_ozeti(oyun: dict, steam: dict | None, cs: dict | None, magaza_adi: str = "") -> list[str]:
    satirlar = [f"🎮 <b>{escape(oyun.get('ad') or str(oyun['appid']))}</b>  <i>#{oyun['no']}</i>"]
    if steam:
        s = f"Steam (TR): <b>{para(steam['fiyat'], steam['birim'])}</b>"
        if steam["indirim"]:
            s += f"  <s>{para(steam['ilk_fiyat'], steam['birim'])}</s>  (-%{steam['indirim']})"
        satirlar.append(s)
    if cs and (steam is None or cs["en_ucuz"] < steam["fiyat"]):
        s = f"En ucuz: {escape(magaza_adi)} <b>{para(cs['en_ucuz'])}</b> (ABD fiyatı)"
        if cs.get("indirim"):
            s += f" (-%{cs['indirim']:.0f})"
        satirlar.append(s)
    if cs and cs.get("dip_fiyat") is not None:
        tarih = ""
        if cs.get("dip_tarih"):
            tarih = " (" + datetime.fromtimestamp(cs["dip_tarih"], timezone.utc) \
                .astimezone(TR_SAAT).strftime("%m.%Y") + ")"
        satirlar.append(f"Tüm zamanların en düşüğü (ABD mağazaları): {para(cs['dip_fiyat'])}{tarih}")
    if oyun.get("hedef") is not None:
        satirlar.append(f"Hedef: {para(oyun['hedef'], (steam or {}).get('birim', 'USD'))}")
    linkler = [f'<a href="{magaza_linki(oyun["appid"])}">Steam</a>']
    if cs and (steam is None or cs["en_ucuz"] < steam["fiyat"]):
        linkler.append(f'<a href="{cs["link"]}">{escape(magaza_adi)} teklifi</a>')
    satirlar.append("🔗 " + " · ".join(linkler))
    return satirlar


def indirim_mesaji(oyun, steam, cs, magaza_adi, nedenler) -> str:
    return "\n".join(oyun_ozeti(oyun, steam, cs, magaza_adi) + [""] + [f"• {n}" for n in nedenler])


YARDIM = """🎮 <b>İndirim Avcısı komutları</b>

<b>/ekle</b> oyun adı veya Steam linki [hedef]
   örn: <code>/ekle elden ring 25</code> → 25$ altına inerse haber verir
   (Steam linkini direkt göndermen de yeterli)
<b>/liste</b> – takip ettiklerin
<b>/sil</b> 3 – 3 numarayı takipten çıkar
<b>/hedef</b> 3 19.99 – hedef fiyat koy (<code>/hedef 3 0</code> kaldırır)
<b>/oran</b> 30 – "%30 ve üzeri indirimde haber ver"
<b>/grafik</b> 3 – fiyat geçmişi grafiği
<b>/steam</b> profil-linkin – istek listeni otomatik takip et
   (<code>/steam kapat</code> ile kapatılır)
<b>/epic</b> – şu an Epic'te ücretsiz olan oyunlar
   (<code>/epic kapat</code> / <code>/epic ac</code> ile bildirimleri yönet)
<b>/kontrol</b> – fiyatları hemen kontrol et
<b>/verilerimisil</b> – tüm verilerini kalıcı olarak sil

ℹ️ Komutlar en geç ~15 dakika içinde işlenir (bulut sürekli açık değil)."""

YONETICI_YARDIM = """

👑 <b>Yönetici</b>
<b>/istatistik</b> – kullanıcılar ve ID'leri
<b>/engelle</b> ID · <b>/engelkaldir</b> ID
<b>/duyuru</b> mesaj – herkese mesaj gönder"""

HOSGELDIN = """👋 <b>İndirim Avcısı'na hoş geldin!</b>

Takip ettiğin oyunlar indirime girince, tüm zamanların en düşük fiyatına inince ya da
Epic'te ücretsiz oyun çıkınca sana haber veririm.

🔒 <b>Gizlilik:</b> Takip listen ve Steam bağlantın şifrelenerek saklanır. Fiyat geçmişi
(kimin takip ettiği bilgisi olmadan) herkese açıktır. İstediğin an /verilerimisil
ile tüm verini silebilirsin.

""" + YARDIM


def epic_mesaji(simdi: list[dict], yakinda: list[dict], baslik="🎁 <b>Epic'te ücretsiz oyun!</b>") -> str:
    satirlar = [baslik]
    for o in simdi:
        satirlar.append(f'• <a href="{o["link"]}">{escape(o["ad"])}</a> – '
                        f'{o["bitis"].astimezone(TR_SAAT):%d.%m %H:%M}\'e kadar')
    if not simdi:
        satirlar.append("Şu an ücretsiz oyun yok.")
    if yakinda:
        satirlar.append("\n🔜 <b>Yakında:</b>")
        for o in yakinda:
            satirlar.append(f"• {escape(o['ad'])} – {o['baslangic'].astimezone(TR_SAAT):%d.%m}'de")
    return "\n".join(satirlar)
