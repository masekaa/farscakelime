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
            if satir.strip() and re.search(r"[\u0600-\u06FF]", satir) and not re.search(r"[a-zA-Z]", satir)
        ]

def gecmise_ekle(ilk_misra):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        f.write(ilk_misra + "\n")

def saf_farsca_mi(metin):
    if not metin:
        return False
    farsca_var = bool(re.search(r"[\u0600-\u06FF]", metin))
    latin_var = bool(re.search(r"[a-zA-ZçğıöşüÇĞİÖŞÜâîûÂÎÛ]", metin))
    return farsca_var and not latin_var

# JSON yapısını kesin olarak zorlayan şema tanımı
BEYIT_SEMASI = {
    "type": "OBJECT",
    "properties": {
        "sair_ve_eser": {"type": "STRING"},
        "farsca_misra_1": {"type": "STRING"},
        "farsca_misra_2": {"type": "STRING"},
        "turkce_okunusu_1": {"type": "STRING"},
        "turkce_okunusu_2": {"type": "STRING"},
        "turkce_ceviri": {"type": "STRING"},
        "kelimeler": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "farsca_yazilis": {"type": "STRING"},
                    "okunusu": {"type": "STRING"},
                    "anlami": {"type": "STRING"}
                },
                "required": ["farsca_yazilis", "okunusu", "anlami"]
            }
        },
        "kisa_yorum": {"type": "STRING"}
    },
    "required": [
        "sair_ve_eser",
        "farsca_misra_1",
        "farsca_misra_2",
        "turkce_okunusu_1",
        "turkce_okunusu_2",
        "turkce_ceviri",
        "kelimeler",
        "kisa_yorum"
    ]
}

def beyit_uret(client, yasakli_liste, ek_uyari=""):
    sistem_talimati = (
        "Sen klasik Fars edebiyatı uzmanısın. JSON çıktısındaki 'farsca_misra_1', 'farsca_misra_2' ve "
        "kelimeler listesindeki 'farsca_yazilis' alanlarına ASLA Latin harfi yazmazsın. "
        "Bu alanlarda yalnızca ve sadece Farsça alfabesi (الفبای فارسی) kullanırsın."
    )

    prompt = f"""
    Mevlânâ, Hâfız-ı Şîrâzî, Sâdî-i Şîrâzî veya Ömer Hayyâm'dan gerçek, sahih bir Farsça beyit seç.

    YASAKLI İLK MISRALAR (Bunları seçme):
    [{yasakli_liste}]

    Örnek çıktı formatı:
    - sair_ve_eser: "Mevlânâ Celâleddîn-i Rûmî - Dîvân-ı Kebîr"
    - farsca_misra_1: "بیا تا قدر یکدیگر بدانیم"
    - farsca_misra_2: "که تا ناگه ز یکدیگر نمانیم"
    - turkce_okunusu_1: "Biyâ tâ kadr-i yekdîger bedânîm"
    - turkce_okunusu_2: "Ki tâ nâgeh zi yekdîger nemânîm"
    - turkce_ceviri: "Gel birbirimizin kıymetini bilelim; çünkü ansızın birbirimizden ayrı düşebiliriz."
    - kelimeler: [{{"farsca_yazilis": "یکدیگر", "okunusu": "yekdîger", "anlami": "birbirimiz"}}, {{"farsca_yazilis": "ناگه", "okunusu": "nâgeh", "anlami": "ansızın"}}]
    - kisa_yorum: "İnsanların hayattayken birbirine değer vermesi gerektiğini hatırlatan hikmetli bir beyittir."
    {ek_uyari}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=sistem_talimati,
            response_mime_type="application/json",
            response_schema=BEYIT_SEMASI,
            temperature=0.3
        )
    )
    return json.loads(response.text)

def main():
    gecmis = gecmisi_oku()
    yasakli_liste = " | ".join(gecmis[-150:]) if gecmis else "Henüz yok"

    client = genai.Client(api_key=GEMINI_API_KEY)

    veri = None
    for deneme in range(3):
        try:
            aday = beyit_uret(
                client,
                yasakli_liste,
                "HATA UYARISI: Önceki denemede Farsça mısrada Latin harfi kullandın. SADECE Farsça harfler yaz!" if deneme > 0 else ""
            )
            m1 = aday.get("farsca_misra_1", "")
            m2 = aday.get("farsca_misra_2", "")
            kelimeler_gecerli = all(saf_farsca_mi(k.get("farsca_yazilis", "")) for k in aday.get("kelimeler", []))

            if saf_farsca_mi(m1) and saf_farsca_mi(m2) and kelimeler_gecerli:
                veri = aday
                break
            else:
                print(f"Deneme {deneme + 1}: Farsça alanda Latin harfi tespit edildi, tekrar üretiliyor...")
        except Exception as e:
            print(f"Deneme {deneme + 1} hatası:", e)

    if not veri:
        print("Saf Farsça beyit üretilemedi.")
        return

    ilk_misra = veri.get("farsca_misra_1", "").strip()
    gecmise_ekle(ilk_misra)

    kelime_satirlari = "\n".join([
        f"• <b>{html.escape(k.get('farsca_yazilis', ''))}</b> (<i>{html.escape(k.get('okunusu', ''))}</i>): {html.escape(k.get('anlami', ''))}"
        for k in veri.get("kelimeler", [])
    ])

    mesaj = (
        f"📜 <b>Günün Farsça Beyti</b>\n"
        f"✍️ <i>{html.escape(veri.get('sair_ve_eser', ''))}</i>\n\n"
        f"🕌 <b>Farsça:</b>\n"
        f"{html.escape(veri.get('farsca_misra_1', ''))}\n"
        f"{html.escape(veri.get('farsca_misra_2', ''))}\n\n"
        f"🗣️ <b>Okunuşu:</b>\n"
        f"<i>{html.escape(veri.get('turkce_okunusu_1', ''))}\n"
        f"{html.escape(veri.get('turkce_okunusu_2', ''))}</i>\n\n"
        f"📖 <b>Anlamı:</b>\n"
        f"{html.escape(veri.get('turkce_ceviri', ''))}\n\n"
        f"🔑 <b>Beyitteki Kilit Kelimeler:</b>\n"
        f"{kelime_satirlari}\n\n"
        f"💡 <b>Kısa Açıklama:</b> {html.escape(veri.get('kisa_yorum', ''))}"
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
