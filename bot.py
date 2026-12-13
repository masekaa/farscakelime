import os
import requests
from google import genai

# Çevresel değişkenlerden anahtarları al
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# Gemini istemcisini başlat
client = genai.Client(api_key=GEMINI_API_KEY)

prompt = """
Bana günlük hayatta sık kullanılan veya edebi değeri olan rastgele bir Farsça kelime seç. 
Daha önce çok klasikleşmiş (selam, teşekkür vb.) kelimeler yerine öğretici kelimeler seçmeye çalış.
Yanıtı Telegram'da okunaklı olacak şekilde şu formatta ve Türkçe olarak ver:

🇮🇷 **Kelime:** [Farsça Yazılışı] ([Latin Harfleriyle Okunuşu])
📖 **Anlamı:** [Türkçe karşılığı]
💡 **Kullanımı:** [Hangi durumlarda, nasıl kullanıldığına dair kısa bilgi]
🗣️ **Örnek Cümle:** 
- [Farsça Cümle]
- [Okunuşu]
- [Türkçe Çevirisi]
"""

def main():
    # Gemini'den içerik üret (Hızlı ve güncel model: gemini-2.5-flash)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    mesaj = response.text

    # Telegram'a mesaj gönder
    url = f"https://telegram.org{TELEGRAM_TOKEN}/sendMessage"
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
