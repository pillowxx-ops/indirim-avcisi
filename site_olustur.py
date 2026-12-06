"""docs/index.html: GitHub Pages'te yayınlanan grafikli özet sayfası."""
import json
from datetime import datetime

from ayar import DOCS, simdi, tr_tarih
from depo import Depo
from kaynaklar.steam import magaza_linki

SABLON = r"""<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>İndirim Avcısı</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.js"></script>
<style>
  :root { --bg:#f6f7f9; --kart:#fff; --yazi:#1d2330; --soluk:#677085; --cizgi:#e3e6ec;
          --mavi:#1b6fd8; --turuncu:#e0730b; --yesil:#1f8a4c; --kirmizi:#c0392b; }
  @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
          --bg:#10131a; --kart:#191d27; --yazi:#e8ebf2; --soluk:#9aa3b5; --cizgi:#2a3040;
          --mavi:#5b9cf0; --turuncu:#f39a4a; --yesil:#4cc282; --kirmizi:#ef6b5c; } }
  :root[data-theme="dark"] { --bg:#10131a; --kart:#191d27; --yazi:#e8ebf2; --soluk:#9aa3b5;
          --cizgi:#2a3040; --mavi:#5b9cf0; --turuncu:#f39a4a; --yesil:#4cc282; --kirmizi:#ef6b5c; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--yazi);
         font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
  main { max-width:1100px; margin:0 auto; padding:24px 16px 48px; }
  h1 { margin:0 0 4px; font-size:26px; }
  h2 { font-size:18px; margin:32px 0 12px; }
  .alt { color:var(--soluk); font-size:13px; }
  .ozet { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-top:20px; }
  .kutu { background:var(--kart); border:1px solid var(--cizgi); border-radius:12px; padding:14px 16px; }
  .kutu b { display:block; font-size:24px; font-variant-numeric:tabular-nums; }
  .izgara { display:grid; grid-template-columns:repeat(auto-fill,minmax(320px,1fr)); gap:14px; }
  .oyun { background:var(--kart); border:1px solid var(--cizgi); border-radius:12px; padding:14px 16px;
          display:flex; flex-direction:column; gap:6px; min-width:0; }
  .oyun h3 { margin:0; font-size:16px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .oyun h3 a { color:inherit; text-decoration:none; }
  .fiyat { font-size:22px; font-weight:700; font-variant-numeric:tabular-nums; }
  .eski { text-decoration:line-through; color:var(--soluk); font-size:14px; margin-left:6px; }
  .rozet { display:inline-block; font-size:12px; font-weight:600; border-radius:999px; padding:1px 8px;
           margin-right:4px; }
  .indirim { background:color-mix(in srgb,var(--yesil) 18%,transparent); color:var(--yesil); }
  .dip { background:color-mix(in srgb,var(--turuncu) 20%,transparent); color:var(--turuncu); }
  .hedef { background:color-mix(in srgb,var(--kirmizi) 15%,transparent); color:var(--kirmizi); }
  .satir { font-size:13px; color:var(--soluk); }
  .grafik { position:relative; height:120px; }
  .epic { display:grid; grid-template-columns:repeat(auto-fill,minmax(240px,1fr)); gap:12px; }
  .epic a { color:var(--mavi); font-weight:600; text-decoration:none; }
  .bos { color:var(--soluk); }
  footer { margin-top:40px; font-size:12px; color:var(--soluk); }
</style>
</head>
<body>
<main>
  <h1>🎮 İndirim Avcısı</h1>
  <div class="alt">Son güncelleme: __GUNCELLEME__ · Fiyatlar USD · Steam fiyatları Türkiye bölgesi</div>
  <div class="ozet" id="ozet"></div>
  <h2>🎁 Epic'te ücretsiz</h2>
  <div class="epic" id="epic"></div>
  <h2>📋 Topluluğun takip ettiği oyunlar</h2>
  <div class="izgara" id="oyunlar"></div>
  <footer>Veriler: Steam, CheapShark, Epic Games Store. Kişisel hobi projesi.</footer>
</main>
<script>
const VERI = __VERI__;
const $ = (id) => document.getElementById(id);
const usd = (x) => x == null ? "–" : "$" + x.toFixed(2);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const kacis = (s) => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

const indirimde = VERI.oyunlar.filter(o => (o.steam_indirim || 0) > 0 || (o.cs_indirim || 0) > 0).length;
$("ozet").innerHTML = [
  ["Kullanıcı", VERI.kullanici],
  ["Takip edilen oyun", VERI.oyunlar.length],
  ["Şu an indirimde", indirimde],
  ["En düşük fiyatında", VERI.oyunlar.filter(o => o.dipte).length],
  ["Epic'te ücretsiz", VERI.epic.length],
].map(([e, d]) => `<div class="kutu"><span class="alt">${e}</span><b>${d}</b></div>`).join("");

$("epic").innerHTML = VERI.epic.length ? VERI.epic.map(o =>
  `<div class="kutu"><a href="${kacis(o.link)}" target="_blank" rel="noopener">${kacis(o.ad)}</a>
   <div class="satir">${kacis(o.bitis)} tarihine kadar</div></div>`).join("")
  : `<div class="bos">Şu an ücretsiz oyun yok.</div>`;

const sirali = [...VERI.oyunlar].sort((a, b) => (b.steam_indirim || 0) - (a.steam_indirim || 0));
$("oyunlar").innerHTML = sirali.length ? sirali.map((o, i) => `
  <div class="oyun">
    <h3><a href="${kacis(o.link)}" target="_blank" rel="noopener" title="${kacis(o.ad)}">${kacis(o.ad)}</a></h3>
    <div><span class="fiyat">${usd(o.steam_fiyat)}</span>${o.steam_indirim ? `<span class="eski">${usd(o.steam_ilk)}</span>` : ""}</div>
    <div>${o.steam_indirim ? `<span class="rozet indirim">-%${o.steam_indirim}</span>` : ""}${o.dipte ? `<span class="rozet dip">En düşük fiyat</span>` : ""}<span class="rozet hedef">👥 ${o.takipci}</span></div>
    ${o.en_ucuz != null && (o.steam_fiyat == null || o.en_ucuz < o.steam_fiyat) ? `<div class="satir">En ucuz: ${kacis(o.magaza)} ${usd(o.en_ucuz)} (ABD)</div>` : ""}
    ${o.dip_fiyat != null ? `<div class="satir">Tüm zamanların en düşüğü (ABD): ${usd(o.dip_fiyat)}</div>` : ""}
    <div class="grafik"><canvas id="g${i}"></canvas></div>
  </div>`).join("") : `<div class="bos">Henüz takip edilen oyun yok.</div>`;

sirali.forEach((o, i) => {
  if (o.seri.length < 2) return;
  new Chart($("g" + i), {
    type: "line",
    data: { labels: o.seri.map(s => s[0]), datasets: [
      { label: "Steam", data: o.seri.map(s => s[1]), borderColor: css("--mavi"), stepped: true, pointRadius: 0, borderWidth: 2 },
      { label: "En ucuz", data: o.seri.map(s => s[2]), borderColor: css("--turuncu"), stepped: true, pointRadius: 0, borderWidth: 2, borderDash: [4, 3] },
    ]},
    options: { responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { mode: "index", intersect: false,
                 callbacks: { label: c => `${c.dataset.label}: ${usd(c.parsed.y)}` } } },
      scales: { x: { ticks: { color: css("--soluk"), maxTicksLimit: 4 }, grid: { display: false } },
                y: { beginAtZero: true, ticks: { color: css("--soluk"), callback: v => "$" + v, maxTicksLimit: 4 },
                     grid: { color: css("--cizgi") } } } }
  });
});
</script>
</body>
</html>
"""


def olustur(depo: Depo):
    """Kişisel bilgi içermez: sadece takip edilen oyunlar ve kaç kişinin takip ettiği."""
    takipci: dict[int, int] = {}
    for _, k in depo.aktif_kullanicilar():
        for o in k["oyunlar"]:
            takipci[o["appid"]] = takipci.get(o["appid"], 0) + 1
    oyunlar = []
    for appid in sorted(takipci):
        gecmis = depo.gecmis.get(appid, [])
        son = gecmis[-1] if gecmis else {}
        oyunlar.append({
            "ad": depo.oyun_adi(appid),
            "link": magaza_linki(appid),
            "takipci": takipci[appid],
            "steam_fiyat": son.get("steam_fiyat"),
            "steam_ilk": son.get("steam_ilk"),
            "steam_indirim": int(son["steam_indirim"]) if son.get("steam_indirim") else 0,
            "en_ucuz": son.get("en_ucuz"),
            "magaza": son.get("en_ucuz_magaza") or "",
            "dip_fiyat": son.get("dip_fiyat"),
            "dipte": bool(son.get("dip_fiyat") is not None and son.get("en_ucuz") is not None
                          and son["en_ucuz"] <= son["dip_fiyat"] + 0.005),
            "seri": [[g["zaman"].strftime("%d.%m"), g["steam_fiyat"], g["en_ucuz"]] for g in gecmis[-120:]],
        })
    epic = [{"ad": e["ad"], "link": e["link"],
             "bitis": tr_tarih(datetime.fromisoformat(e["bitis"]))}
            for e in depo.durum.get("epic_simdi", [])]
    veri = json.dumps({"oyunlar": oyunlar, "epic": epic, "kullanici": len(depo.aktif_kullanicilar())},
                      ensure_ascii=False).replace("</", "<\\/")
    html = SABLON.replace("__VERI__", veri).replace("__GUNCELLEME__", tr_tarih(simdi()))
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "index.html").write_text(html, encoding="utf-8")
    (DOCS / ".nojekyll").touch()
