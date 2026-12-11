# 🎮 İndirim Avcısı

Steam istek listemdeki ve takip ettiğim oyunların fiyatlarını izleyen, indirim olunca
Telegram'dan haber veren, tamamen bulutta (GitHub Actions) çalışan kişisel bir karar destek sistemi.

## Ne yapar?
- **Steam** (Türkiye fiyatları): takip listesi ve istek listesi otomatik eşitleme
- **CheapShark**: 20'den fazla PC mağazasında (GOG, Humble, Fanatical…) en ucuz fiyat ve
  tüm zamanların en düşük fiyatı
- **Epic Games Store**: haftalık ücretsiz oyunlar
- **Bildirim kuralları:** hedef fiyat · indirim oranı eşiği · tüm zamanların en düşüğü
  (aynı indirim için tekrar mesaj atmaz)
- **Telegram'dan yönetim:** `/ekle`, `/liste`, `/sil`, `/hedef`, `/oran`, `/grafik`, `/steam`, `/epic`
- **Çok kullanıcılı:** herkes kendi listesini tutar; yönetici `/istatistik`, `/engelle`, `/duyuru`
- **Web sayfası:** GitHub Pages'te grafikli özet (`docs/index.html`), kişisel bilgi içermez

## Gizlilik ve güvenlik (KVKK)
Depo herkese açık olduğu için kişisel veriler (Telegram ID'leri, takip listeleri, Steam profilleri)
`veri/kullanicilar.enc` dosyasında **Fernet (AES-128 + HMAC)** ile şifrelenir. Anahtar GitHub
Secrets'ta durur. Açıkta kalan fiyat geçmişi ve oyun listesi kimin takip ettiği bilgisini içermez.
Kullanıcılar `/verilerimisil` ile tüm verilerini silebilir.

Kötüye kullanıma karşı sınırlar: kişi başı 50 elle eklenen + 200 istek listesi oyunu,
en fazla 200 kullanıcı, tek seferde kişi başı 10 komut. Gruplardan gelen mesajlar yok sayılır.

## Mimari
```
         GitHub Actions (zamanlayıcı / dış tetik)
                     │
                     ▼
 Telegram ──► komutlar.py ──► depo.py ◄── kontrol.py ◄── kaynaklar/ (steam, cheapshark, epic)
 (komutlar)                (veri/*.json,       │
                            fiyatlar.csv)      ▼
                                │         kurallar.py ──► Telegram bildirimi
                                ▼
                       site_olustur.py ──► docs/index.html (GitHub Pages)
```

| Dosya | Görevi |
|---|---|
| `main.py` | Giriş noktası; zamanı gelen görevleri çalıştırır |
| `komutlar.py` | Telegram komutları (sadece sahibin mesajları işlenir) |
| `kontrol.py` | İstek listesi eşitleme, fiyat ve Epic kontrolleri |
| `kurallar.py` | Bildirim kuralları ve tekrar bildirim engeli |
| `depo.py` | Takip listesi, durum ve fiyat geçmişi (Git'te saklanır) |
| `grafik.py` | Telegram'a gönderilen fiyat grafiği |
| `site_olustur.py` | GitHub Pages sayfası |
| `kurulum.py` | Telegram ve GitHub Secrets kurulum yardımcısı |

## Neden sadece resmi API'ler?
İlk planda Trendyol/Hepsiburada ürünleri de vardı. Bu siteler otomatik erişimi engelliyor;
engeli aşmak kullanım koşullarına aykırı olacağı ve sürekli bozulacağı için kapsam dışı bırakıldı.
Tüm veri kaynakları herkese açık, resmi API'lerdir.

## Düzenli çalıştırma
Workflow'daki zamanlayıcı 15 dakikaya ayarlı, ancak GitHub zamanlanmış çalışmaları garanti etmez;
pratikte aralar saatlerce uzayabiliyor. Düzenli çalışması için bir dış zamanlayıcı (ör.
[cron-job.org](https://cron-job.org)) workflow'u tetiklemelidir:

1. GitHub > Settings > Developer settings > **Fine-grained tokens**: yalnızca bu depoya erişen,
   tek izni **Actions: Read and write** olan bir token oluştur.
2. Zamanlayıcıda 15 dakikada bir çalışan bir iş tanımla:
   - URL: `https://api.github.com/repos/<kullanıcı>/indirim-avcisi/actions/workflows/kontrol.yml/dispatches`
   - Yöntem: `POST`, gövde: `{"ref":"main"}`
   - Başlıklar: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`
3. Actions sekmesinde `workflow_dispatch` çalışmalarının geldiğini kontrol et.

Token'ı depoya yazma. Süresi dolunca yenilemen gerekir.

## Yerel test
```
.venv\Scripts\python.exe tests\test_hepsi.py           # çevrimdışı testler
.venv\Scripts\python.exe tests\test_hepsi.py --canli   # gerçek API'lerle uçtan uca test
```
