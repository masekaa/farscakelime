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

    Bu kelimeleri kullanarak iki bölümden oluşan bir içerik hazırla ve SADECE geçerli bir JSON formatında yanıt ver.

    KESİN YAZIM KURALLARI:
    1. Tüm Farsça kelimeler, metinler ve testlerdeki Farsça ifadeler YALNIZCA özgün Farsça alfabesi (الفبای فارسی) ile yazılmalıdır. Asla Latin alfabesi (Finglish) kullanma.
    2. Okunuş bilgisi verdiğin yerlerde yalnızca Türkçe ses kurallarına uygun harfler kullan.
    3. Anket soruları en fazla 250 karakter, her bir şık ise en fazla 90 karakter uzunluğunda olmalıdır (Telegram sınırı).

    JSON yapısı birebir şu anahtarlara sahip olmalıdır:
    {{
        "ozet_mesaji": "📅 **Haftalık Farsça Kelime Özeti**\\n\\n📌 **Kelime Listesi ve Kısa Anlamları:**\\n(Kelimeleri Farsça yazılışı, Türkçe okunuşu ve anlamıyla listele)\\n\\n✍️ **Haftanın Mini Hikayesi / Diyaloğu:**\\n- **Farsça Metin:** (En az 10-15 kelime içeren tamamen Farsça harflerle kısa hikaye/diyalog)\\n- **Okunuşu:** (Türkçe harflerle okunuşu)\\n- **Türkçe Çevirisi:** (Türkçe anlamı)",
        "sorular": [
            {{
                "soru": "Soru metni (Farsça kelimeleri Farsça harflerle yaz)",
                "secenekler": ["A şıkkı", "B şıkkı", "C şıkkı", "D şıkkı"],
                "dogru_index": 0,
                "aciklama": "Doğru cevabın kısa Türkçe açıklaması (en fazla 180 karakter)"
            }}
        ]
    }}
    "sorular" listesinde bu haftaki kelimelerden oluşan tam 3 adet çoktan seçmeli soru bulunmalıdır.
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )

    try:
        veri = json.loads(response.text)
    except json.JSONDecodeError as e:
        print("JSON ayrıştırma hatası:", e)
        print("Gelen yanıt:", response.text)
        return

    alan_adi = "https://" + "api." + "telegram.org"
    mesaj_url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendMessage"
    anket_url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendPoll"

    # 1. Haftalık özet metnini gönder
    ozet_metni = veri.get("ozet_mesaji", "")
    for i in range(0, len(ozet_metni), 4000):
        parca = ozet_metni[i:i + 4000]
        payload = {
            "chat_id": CHAT_ID,
            "text": parca,
            "parse_mode": "Markdown"
        }
        res = requests.post(mesaj_url, json=payload)
        if res.status_code != 200:
            payload.pop("parse_mode")
            requests.post(mesaj_url, json=payload)

    time.sleep(1)

    # 2. Test sorularını Telegram Quiz Anketi olarak gönder
    for idx, s in enumerate(veri.get("sorular", []), start=1):
        anket_payload = {
            "chat_id": CHAT_ID,
            "question": f"🧠 Soru {idx}: {s['soru']}"[:300],
            "options": [str(sec)[:100] for sec in s["secenekler"]],
            "is_anonymous": False, # Grupta kimin ne işaretlediği görünsün (anonim olsun isterseniz True yapın)
            "type": "quiz",
            "correct_option_id": int(s["dogru_index"]),
            "explanation": str(s.get("aciklama", ""))[:200]
        }
        poll_res = requests.post(anket_url, json=anket_payload)
        if poll_res.status_code != 200:
            print(f"Anket {idx} gönderilemedi:", poll_res.text)
        else:
            print(f"Anket {idx} başarıyla gönderildi!")
        time.sleep(1)

if __name__ == "__main__":
    main()
