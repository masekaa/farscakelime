import os
import re
import json
import html
import requests
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

DOSYA_ADI = "gecmis_kelimeler.txt"

def gecmisi_oku():
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        # Sadece gerçek Farsça harf içeren kayıtları oku
        return [
            satir.strip() for satir in f 
            if satir.strip() and re.search(r"[\u0600-\u06FF]", satir)
        ]

def gecmise_ekle(yeni_kelime):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        f.write(yeni_kelime + "\n")

def kelime_uret(client, yasakli_liste, ek_uyari=""):
    prompt = f"""
    Günlük hayatta sık kullanılan veya edebi değeri olan rastgele bir Farsça kelime seç.
    
    KURAL 1: Aşağıdaki listede yer alan kelimeleri KESİNLİKLE seçme, tamamen farklı bir kelime bul:
    [{yasakli_liste}]

    KURAL 2 (ALFABE KURALI):
    - "farsca_kelime" ve "farsca_cumle" alanları KESİNLİKLE SADECE Farsça alfabesi (الفبای فارسی) ile yazılmalıdır. Asla Latin harfleri (Finglish) kullanma!
    - "okunusu" ve "cumle_okunusu" alanlarında ise Türk alfabesiyle Türkçe ses kurallarına uygun okunuşu yaz.

    SADECE aşağıdaki örnekteki gibi geçerli bir JSON nesnesi döndür:
    {{
        "farsca_kelime": "پنجره",
        "okunusu": "pencere",
        "anlami": "Pencere",
        "kullanimi": "Günlük konuşmada ev ve oda bölümlerinden bahsederken sıkça kullanılır.",
        "farsca_cumle": "لطفاً پنجره را باز کنید تا هوای تازه وارد شود.",
        "cumle_okunusu": "Lutfen pencere râ bâz konîd tâ hevâ-yı tâze vârid şeved.",
        "cumle_cevirisi": "Lütfen taze hava girmesi için pencereyi açın."
    }}
    {ek_uyari}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.3
        )
    )
    return json.loads(response.text)

def main():
    gecmis = gecmisi_oku()
    yasakli_liste = ", ".join(gecmis[-300:]) if gecmis else "Henüz yok"

    client = genai.Client(api_key=GEMINI_API_KEY)

    try:
        veri = kelime_uret(client, yasakli_liste)
        # Hem kelimenin hem de örnek cümlenin Farsça harf içerdiğini doğrula
        if not re.search(r"[\u0600-\u06FF]", veri.get("farsca_kelime", "")) or \
           not re.search(r"[\u0600-\u06FF]", veri.get("farsca_cumle", "")):
            print("Uyarı: Farsça alfabe eksik, tekrar üretiliyor...")
            veri = kelime_uret(
                client, 
                yasakli_liste, 
                "DİKKAT: farsca_kelime ve farsca_cumle alanlarında HİÇ Latin harfi olmasın, sadece Farsça harfler kullan!"
            )
    except Exception as e:
        print("Üretim/JSON hatası:", e)
        return

    farsca_kelime = veri["farsca_kelime"].strip()
    gecmise_ekle(farsca_kelime)

    # HTML formatında güvenli mesaj oluştur
    mesaj = (
        f"🇮🇷 <b>Kelime:</b> {html.escape(farsca_kelime)} ({html.escape(veri['okunusu'])})\n"
        f"📖 <b>Anlamı:</b> {html.escape(veri['anlami'])}\n"
        f"💡 <b>Kullanımı:</b> {html.escape(veri['kullanimi'])}\n"
        f"🗣️ <b>Örnek Cümle:</b>\n"
        f"• {html.escape(veri['farsca_cumle'])}\n"
        f"• <i>{html.escape(veri['cumle_okunusu'])}</i>\n"
        f"• {html.escape(veri['cumle_cevirisi'])}"
    )

    alan_adi = "https://" + "api." + "telegram.org"
    url = f"{alan_adi}/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": mesaj,
        "parse_mode": "HTML"
    }
    res = requests.post(url, json=payload)
    if res.status_code != 200:
        print("Hata:", res.text)
    else:
        print("Mesaj başarıyla gönderildi:", farsca_kelime)

if __name__ == "__main__":
    main()
