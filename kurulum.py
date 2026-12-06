"""Kurulum yardımcısı (bilgisayarında bir kere çalıştırılır).

1) .env dosyasına TELEGRAM_TOKEN=... satırını yaz (bu dosya GitHub'a GÖNDERİLMEZ)
2) Telegram'da botuna herhangi bir mesaj at (ör. "merhaba")
3) .venv\\Scripts\\python.exe kurulum.py telegram   -> sohbet ID'ni bulur (yönetici), test mesajı yollar
4) .venv\\Scripts\\python.exe kurulum.py anahtar    -> kullanıcı verisini şifreleyecek anahtarı üretir
5) .venv\\Scripts\\python.exe kurulum.py github     -> hepsini GitHub Secrets'a kaydeder
"""
import os
import subprocess
import sys

import requests

from ayar import KOK

ENV = KOK / ".env"


def env_yaz(anahtar: str, deger: str):
    satirlar = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    satirlar = [s for s in satirlar if not s.startswith(anahtar + "=")] + [f"{anahtar}={deger}"]
    ENV.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    os.environ[anahtar] = deger


def telegram_kur():
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        sys.exit(f"Önce {ENV} dosyasına TELEGRAM_TOKEN=... satırını ekle.")
    api = f"https://api.telegram.org/bot{token}"
    ben = requests.get(f"{api}/getMe", timeout=20).json()
    if not ben.get("ok"):
        sys.exit("Token geçersiz görünüyor. @BotFather'dan aldığın token'ı kontrol et.")
    print(f"Bot bulundu: @{ben['result']['username']}")
    mesajlar = requests.get(f"{api}/getUpdates", timeout=20).json().get("result", [])
    ozel = [m["message"]["chat"] for m in mesajlar
            if m.get("message", {}).get("chat", {}).get("type") == "private"]
    if not ozel:
        sys.exit("Bota henüz mesaj atılmamış. Telegram'da botuna 'merhaba' yaz, sonra tekrar çalıştır.")
    sohbet = ozel[-1]
    env_yaz("TELEGRAM_CHAT_ID", str(sohbet["id"]))
    requests.post(f"{api}/sendMessage", timeout=20, data={
        "chat_id": sohbet["id"],
        "text": "✅ İndirim Avcısı bağlandı! Komutlar için /yardim yazabilirsin."})
    print(f"Sohbet bulundu ({sohbet.get('first_name', '')}). Telegram'a test mesajı gönderildi.")


def anahtar_kur():
    """Kullanıcı verisini şifreleyecek anahtarı üretir. BU ANAHTAR KAYBOLURSA VERİ AÇILAMAZ."""
    if os.environ.get("VERI_ANAHTARI"):
        print("Şifreleme anahtarı zaten var (.env içinde), yenisi üretilmedi.")
        return
    from cryptography.fernet import Fernet
    env_yaz("VERI_ANAHTARI", Fernet.generate_key().decode())
    print(f"Şifreleme anahtarı üretildi ve {ENV} dosyasına kaydedildi. Bu dosyayı yedekle!")


def github_kur():
    for anahtar in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "VERI_ANAHTARI"):
        deger = os.environ.get(anahtar)
        if not deger:
            sys.exit(f"{anahtar} yok. Önce: python kurulum.py telegram / anahtar")
        # Değer komut satırında değil stdin üzerinden verilir (geçmişte görünmesin)
        subprocess.run(["gh", "secret", "set", anahtar], input=deger, text=True, check=True, cwd=KOK)
        print(f"{anahtar} GitHub Secrets'a kaydedildi.")


if __name__ == "__main__":
    adim = sys.argv[1] if len(sys.argv) > 1 else ""
    if adim == "telegram":
        telegram_kur()
    elif adim == "anahtar":
        anahtar_kur()
    elif adim == "github":
        github_kur()
    else:
        print(__doc__)
