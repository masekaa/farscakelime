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

DOSYA_ADI = "gecmis_beyitler.txt"

def gecmisi_oku():
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        return [
            satir.strip() for satir in f
            if satir.strip() and re.search(r"[\u0600-\u06FF]", satir)
        ]

def gecmise_ekle(ilk_misra):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        f.write(ilk_misra + "\n")

def beyit_uret(client, yasakli_liste, ek_uyari=""):
    prompt = f"""
    Mevlânâ Celâleddîn-i Rûmî, Hâfız-ı Şîrâzî, Sâdî-i Şîrâzî, Ömer Hayyâm veya Ferîdüddîn-i Attâr gibi klasik Fars edebiyatı şairlerinden anlam derinliği yüksek, özgün ve sahih bir Farsça beyit (2 mısra) seç.

    KURAL 1: Aşağıdaki ilk mısralara sahip beyitleri KESİNLİKLE seçme, tamamen farklı bir beyit seç:
    [{yasakli_liste}]

    KURAL 2 (ALFABE VE DOĞRULUK KURALI):
    - "misra_1", "misra_2" ve "kelimeler" içindeki Farsça kelimeler KESİNLİKLE SADECE özgün Farsça alfabesi (الفبای فارسی) ile yazılmalıdır. Asla Latin harfleri (Finglish) kullanma!
    - "okunusu_1" ve "okunusu_2" alanlarında Türk alfabesiyle (uzun ünlüler için â, î, û kullanarak) okunuşu yaz.
    - Beyit uydurma olmamalı, ilgili şairin gerçek bir eserinden (Mesnevî, Dîvân-ı Kebîr, Bostân, Gülistân vb.) alınmalıdır.

    SADECE aşağıdaki örnekteki gibi geçerli bir JSON nesnesi döndür:
    {{
        "sair": "Mevlânâ Celâleddîn-i Rûmî (Mesnevî)",
        "misra_1": "بشنو از نی چون حکایت می‌کند",
        "misra_2": "از جدایی‌ها شکایت می‌کند",
        "okunusu_1": "Bişnev ez ney çûn hikâyet mîkuned",
        "okunusu_2": "Ez cüdâyîhâ şikâyet mîkuned",
        "ceviri": "Dinle bu neyi, nasıl hikâyet ediyor; ayrılıklardan nasıl şikâyet ediyor.",
        "kelimeler": [
            {{"farsca": "بشنو", "okunusu": "bişnev", "anlami": "dinle, işit"}},
            {{"farsca": "جدایی", "okunusu": "cüdâyî", "anlami": "ayrılık"}}
        ],
        "kisa_yorum": "Neyi kâmil insana benzeten Mevlânâ, asıl vatanından (hakikatten) ayrı düşen ruhun özlemini anlatır."
    }}
    {ek_uyari}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.4
        )
    )
    return json.loads(response.text)

def main():
    gecmis = gecmisi_oku()
    yasakli_liste = " | ".join(gecmis[-150:]) if gecmis else "Henüz yok"

    client = genai.Client(api_key=GEMINI_API_KEY)

    try:
        veri = beyit_uret(client, yasakli_liste)
        if not re.search(r"[\u0600-\u06FF]", veri.get("misra_1", "")) or \
           not re.search(r"[\u0600-\u06FF]", veri.get("misra_2", "")):
            print("Uyarı: Farsça alfabe eksik, tekrar üretiliyor...")
            veri = beyit_uret(
                client,
                yasakli_liste,
                "DİKKAT: misra_1 ve misra_2 alanlarında SADECE Farsça alfabe kullan!"
            )
    except Exception as e:
        print("Üretim/JSON hatası:", e)
        return

    ilk_misra = veri["misra_1"].strip()
    gecmise_ekle(ilk_misra)

    kelime_satirlari = "\n".join([
        f"• <b>{html.escape(k['farsca'])}</b> (<i>{html.escape(k['okunusu'])}</i>): {html.escape(k['anlami'])}"
        for k in veri.get("kelimeler", [])
    ])

    mesaj = (
        f"📜 <b>Günün Farsça Beyti</b>\n"
        f"✍️ <i>{html.escape(veri['sair'])}</i>\n\n"
        f"🕌 <b>Farsça:</b>\n"
        f"{html.escape(veri['misra_1'])}\n"
        f"{html.escape(veri['misra_2'])}\n\n"
        f"🗣️ <b>Okunuşu:</b>\n"
        f"<i>{html.escape(veri['okunusu_1'])}\n"
        f"{html.escape(veri['okunusu_2'])}</i>\n\n"
        f"📖 <b>Anlamı:</b>\n"
        f"{html.escape(veri['ceviri'])}\n\n"
        f"🔑 <b>Beyitteki Kilit Kelimeler:</b>\n"
        f"{kelime_satirlari}\n\n"
        f"💡 <b>Kısa Açıklama:</b> {html.escape(veri['kisa_yorum'])}"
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
        print("Günün beyti başarıyla gönderildi!")

if __name__ == "__main__":
    main()
