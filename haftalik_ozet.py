import os
import requests
from google import genai

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

DOSYA_ADI = "gecmis_kelimeler.txt"

def son_kelimeleri_oku(adet=168):
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        kelimeler = [satir.strip() for satir in f if satir.strip()]
    return kelimeler[-adet:]

def main():
    kelimeler = son_kelimeleri_oku(168)
    if not kelimeler:
        print("Özetlenecek kelime bulunamadı.")
        return

    kelime_listesi = ", ".join(kelimeler)
    client = genai.Client(api_key=GEMINI_API_KEY)

    prompt = f"""
    Bu hafta boyunca paylaşılan Farsça kelimeler şunlardır:
    [{kelime_listesi}]

    Bu kelimeleri kullanarak Telegram'da okunaklı, motive edici ve öğretici bir **Haftalık Tekrar Özeti** hazırla.
    Yanıtı Türkçe olarak şu bölümlerle oluştur:

    📅 **Haftalık Farsça Kelime Özeti**
    
    📌 **Kelime Listesi ve Kısa Anlamları:**
    (Listedeki kelimeleri gruplayarak veya madde madde kısa Türkçe karşılıklarıyla yaz)

    ✍️ **Haftanın Mini Hikayesi / Diyaloğu:**
    (Bu kelimelerden en az 10-15 tanesini içeren kısa bir Farsça paragraf, okunuşu ve Türkçe çevirisi)

    🧠 **Hızlı Test (3 Soru):**
    (Bu haftaki kelimelerden 3 kısa boşluk doldurma veya anlam eşleştirme sorusu; cevapları en altta spoiler veya ters/gizli şekilde ver)
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    mesaj = response.text

    # Telegram tek mesaj sınırı (4096 karakter) aşılırsa parçala
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for i in range(0, len(mesaj), 4000):
        parca = mesaj[i:i + 4000]
        payload = {
            "chat_id": CHAT_ID,
            "text": parca,
            "parse_mode": "Markdown"
        }
        res = requests.post(url, json=payload)
        if res.status_code != 200:
            # Markdown parse hatası olursa düz metin olarak tekrar dene
            payload.pop("parse_mode")
            requests.post(url, json=payload)

    print("Haftalık özet başarıyla gönderildi!")

if __name__ == "__main__":
    main()
