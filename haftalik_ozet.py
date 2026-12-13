import os
import re
import json
import time
import html
import requests
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

DOSYA_ADI = "gecmis_kelimeler.txt"

def son_kelimeleri_oku(adet=60):
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        # Sadece gerçek Farsça harf içeren satırları al (eski Latin kayıtları ele)
        kelimeler = [
            satir.strip() for satir in f 
            if satir.strip() and re.search(r"[\u0600-\u06FF]", satir)
        ]
    return kelimeler[-adet:]

def guvenli_mesaj_gonder(mesaj_url, metin):
    # Metni satır bütünlüğünü bozmadan 3800 karakterlik parçalara böl
    parcalar = []
    su_anki_parca = ""
    for satir in metin.split("\n"):
        if len(su_anki_parca) + len(satir) + 1 > 3800:
            parcalar.append(su_anki_parca)
            su_anki_parca = satir
        else:
            su_anki_parca += ("\n" + satir) if su_anki_parca else satir
    if su_anki_parca:
        parcalar.append(su_anki_parca)

    for parca in parcalar:
        # HTML formatına çevir (Markdown yarım kalma hatasını önler)
        guvenli_html = html.escape(parca)
        guvenli_html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", guvenli_html)

        payload = {
            "chat_id": CHAT_ID,
            "text": guvenli_html,
            "parse_mode": "HTML"
        }
        res = requests.post(mesaj_url, json=payload)
        if res.status_code != 200:
            print("HTML gönderim hatası, düz metin deneniyor:", res.text)
            requests.post(mesaj_url, json={"chat_id": CHAT_ID, "text": parca})
        time.sleep(1)

def main():
    kelimeler = son_kelimeleri_oku(60)
    if not kelimeler:
        print("Özetlenecek Farsça harfli kelime bulunamadı.")
        return

    kelime_listesi = ", ".join(kelimeler)
    client = genai.Client(api_key=GEMINI_API_KEY)

    alan_adi = "https://" + "api." + "telegram.org"
    mesaj_url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendMessage"
    anket_url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendPoll"

    # 1. ADIM: Özet Metni (Somut Farsça Örnekli Prompt)
    ozet_prompt = f"""
    Aşağıdaki Farsça kelimeleri kullanarak eksiksiz bir **Haftalık Tekrar Özeti** hazırla:
    [{kelime_listesi}]

    KRİTİK YAZIM KURALLARI:
    - Bütün Farsça kelimeleri ve hikayenin Farsça metnini YALNIZCA özgün Farsça alfabesi (الفبای فارسی) ile yaz.
    - Kesinlikle "Finglish" (Farsçayı Latin harfleriyle yazma) kullanma! Sadece parantez içindeki Türkçe okunuşlarda Türk alfabesi kullan.
    - Tüm bölümleri eksiksiz tamamla, yarıda bırakma.

    BİREBİR BU ÖRNEK FORMATI UYGULA:

    📅 **Haftalık Farsça Kelime Özeti**

    📌 **Kelime Listesi ve Anlamları:**
    • کتاب (kitâb): Kitap
    • دوستی (dûstî): Dostluk
    (Listedeki tüm kelimeleri bu formatta yaz)

    ✍️ **Haftanın Mini Hikayesi:**
    • **Farsça Metin:** امروز در کتابخانه با دوستم نشستم و یک کتاب قدیمی خواندیم.
    • **Okunuşu:** İmrûz der kitâbhâne bâ dûstem nişestem ve yek kitâb-i kadîmî hândîm.
    • **Türkçe Çevirisi:** Bugün kütüphanede arkadaşımla oturdum ve eski bir kitap okuduk.
    """

    ozet_yanit = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=ozet_prompt,
        config=types.GenerateContentConfig(temperature=0.3)
    )
    
    guvenli_mesaj_gonder(mesaj_url, ozet_yanit.text)

    # 2. ADIM: Quiz Anketleri (Saf Farsça Alfabeli)
    test_prompt = f"""
    Aşağıdaki kelimelerden seçerek 3 adet çoktan seçmeli Farsça kelime sorusu oluştur:
    [{kelime_listesi}]

    KURALLAR:
    - Sorulardaki ve şıklardaki Farsça kelimeleri KESİNLİKLE SADECE Farsça alfabesi (الفبای فارسی) ile yaz. Asla Latin harfleriyle Farsça kelime yazma!
    - Örnek soru: "'پنجره' kelimesinin Türkçe anlamı nedir?" veya "Aşağıdakilerden hangisi 'Güneş' anlamına gelir? -> خورشید"
    - Tam 4 şık olsun. Şıklar max 80 karakter, soru max 200 karakter olsun.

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
            response_mime_type="application/json",
            temperature=0.3
        )
    )

    try:
        sorular = json.loads(test_yanit.text)
    except Exception as e:
        print("Test JSON hatası:", e)
        return

    for idx, s in enumerate(sorular, start=1):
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
        requests.post(anket_url, json=anket_payload)
        time.sleep(1)

if __name__ == "__main__":
    main()
