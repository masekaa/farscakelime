import os
import re
import requests
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

DOSYA_ADI = "gecmis_kelimeler.txt"

def gecmisi_oku():
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        return [satir.strip() for satir in f if satir.strip()]

def gecmise_ekle(yeni_kelime):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        f.write(yeni_kelime + "\n")

def main():
    gecmis = gecmisi_oku()
    # Prompt şişmesini önlemek için son 300 kelimeyi kontrol et
    yasakli_liste = ", ".join(gecmis[-300:]) if gecmis else "Henüz yok"

    client = genai.Client(api_key=GEMINI_API_KEY)

        prompt = f"""
    Bana günlük hayatta sık kullanılan veya edebi değeri olan rastgele bir Farsça kelime seç.
    
    ÖNEMLİ KURAL 1: Aşağıdaki listede yer alan kelimeleri KESİNLİKLE seçme, tamamen farklı bir kelime bul:
    [{yasakli_liste}]

    ÖNEMLİ KURAL 2 (ALFABE VE YAZIM KURALI):
    - Farsça kelime ve Farsça örnek cümle alanlarını KESİNLİKLE yalnızca özgün Farsça alfabesi (الفبای فارسی) ile yaz. Asla Latin harfleri (Finglish) kullanma.
    - Okunuş kısımlarını ise Türk alfabesiyle (Türkçe ses değerlerine göre: örn. "ş", "ç", "h", "â", "î", "û" kullanarak) parantez içinde yaz.

    Yanıtı Telegram'da okunaklı olacak şekilde, biçimi hiç bozmadan şu formatta ver:

    🇮🇷 **Kelime:** [Sadece Farsça Harflerle Kelime] ([Türkçe Harflerle Okunuşu])
    📖 **Anlamı:** [Türkçe karşılığı]
    💡 **Kullanımı:** [Hangi durumlarda, nasıl kullanıldığına dair kısa bilgi]
    🗣️ **Örnek Cümle:** 
    - [Sadece Farsça Harflerle Cümle]
    - [Türkçe Harflerle Okunuşu]
    - [Türkçe Çevirisi]
    """


    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    mesaj = response.text

    # Üretilen mesajdan Farsça kelimeyi ayıkla ve dosyaya kaydet
    eslesme = re.search(r"\*\*Kelime:\*\*\s*([^\n(]+)", mesaj)
    if eslesme:
        secilen_kelime = eslesme.group(1).strip()
        gecmise_ekle(secilen_kelime)

    # Telegram'a mesaj gönder (Not: URL'yi önceki adımdaki gerçek api.telegram.org/bot... formatıyla kullanın)
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": mesaj,
        "parse_mode": "Markdown"
    }
    res = requests.post(url, json=payload)
    if res.status_code != 200:
        print("Hata:", res.text)
    else:
        print("Mesaj başarıyla gönderildi!")

if __name__ == "__main__":
    main()
