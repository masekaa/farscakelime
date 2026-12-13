import os
import json
import time
import requests
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

DOSYA_ADI = "gecmis_kelimeler.txt"

def son_kelimeleri_oku(adet=70):
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        kelimeler = [satir.strip() for satir in f if satir.strip()]
    return kelimeler[-adet:]

def main():
    # Çok uzun metin kesilmelerini önlemek için son 70 kelimeyi alıyoruz (isterseniz 168 yapabilirsiniz)
    kelimeler = son_kelimeleri_oku(70)
    if not kelimeler:
        print("Özetlenecek kelime bulunamadı.")
        return

    kelime_listesi = ", ".join(kelimeler)
    client = genai.Client(api_key=GEMINI_API_KEY)

    alan_adi = "https://" + "api." + "telegram.org"
    mesaj_url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendMessage"
    anket_url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendPoll"

    # 1. ADIM: Özet Metnini Düz Metin Olarak Üret (JSON sınırına takılmaması için)
    ozet_prompt = f"""
    Bu hafta boyunca paylaşılan Farsça kelimeler şunlardır:
    [{kelime_listesi}]

    Bu kelimeleri kullanarak Telegram'da okunaklı, eksiksiz ve öğretici bir **Haftalık Tekrar Özeti** hazırla.

    KESİN YAZIM KURALLARI:
    1. Tüm Farsça kelimeler ve hikaye metni YALNIZCA özgün Farsça alfabesi (الفبای فارسی) ile yazılmalıdır. Asla Latin alfabesi (Finglish) kullanma.
    2. Okunuş bilgisi verdiğin yerlerde yalnızca Türkçe ses kurallarına uygun harfler kullan.
    3. Listeyi yarıda kesme, verilen kelimeleri kompakt bir şekilde tamamla.

    Şu formatta yanıt ver:

    📅 **Haftalık Farsça Kelime Özeti**

    📌 **Kelime Listesi ve Kısa Anlamları:**
    - [Farsça Kelime] ([Türkçe Okunuşu]): [Kısa Türkçe Anlamı]

    ✍️ **Haftanın Mini Hikayesi:**
    - **Farsça Metin:** [Bu kelimelerden en az 10-15 tanesini içeren tamamen Farsça harflerle kısa hikaye]
    - **Okunuşu:** [Türkçe harflerle okunuşu]
    - **Türkçe Çevirisi:** [Türkçe anlamı]
    """

    ozet_yanit = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=ozet_prompt
    )
    ozet_metni = ozet_yanit.text

    # Özet metnini Telegram'a gönder (4000 karakterlik parçalara bölerek)
    for i in range(0, len(ozet_metni), 4000):
        parca = ozet_metni[i:i + 4000]
        payload = {
            "chat_id": CHAT_ID,
            "text": parca,
            "parse_mode": "Markdown"
        }
        res = requests.post(mesaj_url, json=payload)
        if res.status_code != 200:
            print("Markdown hatası, düz metin deneniyor:", res.text)
            payload.pop("parse_mode")
            requests.post(mesaj_url, json=payload)
        time.sleep(1)

    # 2. ADIM: Test Sorularını Ayrı Bir İstekle Saf JSON Olarak Üret
    test_prompt = f"""
    Aşağıdaki Farsça kelimelerden seçerek tam 3 adet çoktan seçmeli kelime testi sorusu hazırla:
    [{kelime_listesi}]

    KURALLAR:
    - Farsça ifadeleri SADECE Farsça alfabesi (الفبای فارسی) ile yaz.
    - Her sorunun tam 4 şıkkı olsun.
    - Şıklar en fazla 80 karakter, soru en fazla 200 karakter olsun.

    Sadece şu JSON formatında yanıt ver:
    [
        {{
            "soru": "Soru metni",
            "secenekler": ["Şık 1", "Şık 2", "Şık 3", "Şık 4"],
            "dogru_index": 0,
            "aciklama": "Kısa Türkçe açıklama"
        }}
    ]
    """

    test_yanit = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=test_prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )

    try:
        sorular = json.loads(test_yanit.text)
    except Exception as e:
        print("Test JSON hatası:", e, test_yanit.text)
        return

    # 3. ADIM: Soruları Telegram Quiz Anketi (InputPollOption formatında) Olarak Gönder
    for idx, s in enumerate(sorular, start=1):
        # Telegram güncel API formatı: [{"text": "Seçenek 1"}, ...]
        secenek_nesneleri = [{"text": str(sec)[:100]} for sec in s["secenekler"]]

        anket_payload = {
            "chat_id": CHAT_ID,
            "question": f"🧠 Soru {idx}: {s['soru']}"[:300],
            "options": secenek_nesneleri,
            "is_anonymous": True,
            "type": "quiz",
            "correct_option_id": int(s["dogru_index"]),
            "explanation": str(s.get("aciklama", ""))[:200]
        }
        poll_res = requests.post(anket_url, json=anket_payload)
        if poll_res.status_code != 200:
            print(f"Anket {idx} gönderilemedi. Hata:", poll_res.text)
        else:
            print(f"Anket {idx} başarıyla gönderildi!")
        time.sleep(1)

if __name__ == "__main__":
    main()
