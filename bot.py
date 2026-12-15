import os
import re
import json
import html
import random
import requests
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

DOSYA_ADI = "gecmis_kelimeler.txt"

TEMALAR = [
    "günlük konuşma ve nezaket ifadeleri",
    "duygular, ruh hali ve karakter özellikleri",
    "doğa, hava durumu ve mevsimler",
    "ev eşyaları, mimari ve mekanlar",
    "zaman, yönler ve hareket fiilleri",
    "edebiyat, sanat ve soyut kavramlar",
    "mutfak, yiyecekler ve misafirperverlik",
    "seyahat, şehir hayatı ve ulaşım",
    "düşünce, bilgi ve iletişim"
]

def farsca_normalize(kelime):
    """Arapça/Farsça klavye farklarını (ي/ی, ك/ک) ve harekeleri temizleyerek standart hale getirir."""
    if not kelime:
        return ""
    temiz = kelime.strip()
    temiz = temiz.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه").replace("ؤ", "و").replace("إ", "ا").replace("أ", "ا")
    # Harekeleri (fetha, kesre, zamme, şedde, cezm vb.) kaldır
    temiz = re.sub(r"[\u064B-\u065F\u0670]", "", temiz)
    # Fazla boşlukları teke indir
    temiz = re.sub(r"\s+", " ", temiz).strip()
    return temiz

def saf_farsca_mi(metin):
    if not metin:
        return False
    farsca_var = bool(re.search(r"[\u0600-\u06FF]", metin))
    latin_var = bool(re.search(r"[a-zA-ZçğıöşüÇĞİÖŞÜâîûÂÎÛ]", metin))
    return farsca_var and not latin_var

def gecmisi_oku():
    if not os.path.exists(DOSYA_ADI):
        return []
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        return [
            satir.strip() for satir in f
            if satir.strip() and re.search(r"[\u0600-\u06FF]", satir)
        ]

def gecmise_ekle(yeni_kelime):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        f.write(yeni_kelime + "\n")

KELIME_SEMASI = {
    "type": "OBJECT",
    "properties": {
        "farsca_kelime": {"type": "STRING"},
        "okunusu": {"type": "STRING"},
        "anlami": {"type": "STRING"},
        "kullanimi": {"type": "STRING"},
        "farsca_cumle": {"type": "STRING"},
        "cumle_okunusu": {"type": "STRING"},
        "cumle_cevirisi": {"type": "STRING"}
    },
    "required": [
        "farsca_kelime",
        "okunusu",
        "anlami",
        "kullanimi",
        "farsca_cumle",
        "cumle_okunusu",
        "cumle_cevirisi"
    ]
}

def kelime_uret(client, yasakli_liste, tema, ek_uyari=""):
    sistem_talimati = (
        "Sen Farsça dil eğitmenisin. JSON çıktısındaki 'farsca_kelime' ve 'farsca_cumle' alanlarında "
        "ASLA Latin harfi kullanmazsın; yalnızca Farsça alfabesi (الفبای فارسی) kullanırsın."
    )

    prompt = f"""
    Özellikle '{tema}' alanıyla ilgili, öğretici ve özgün bir Farsça kelime seç.

    KESİN YASAKLI KELİMELER LİSTESİ (Bu kelimeleri veya türevlerini ASLA seçme):
    [{yasakli_liste}]

    Örnek çıktı formatı:
    - farsca_kelime: "پنجره"
    - okunusu: "pencere"
    - anlami: "Pencere"
    - kullanimi: "Günlük konuşmada ev ve oda bölümlerinden bahsederken sıkça kullanılır."
    - farsca_cumle: "لطفاً پنجره را باز کنید تا هوای تازه وارد شود."
    - cumle_okunusu: "Lutfen pencere râ bâz konîd tâ hevâ-yı tâze vârid şeved."
    - cumle_cevirisi: "Lütfen taze hava girmesi için pencereyi açın."
    {ek_uyari}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=sistem_talimati,
            response_mime_type="application/json",
            response_schema=KELIME_SEMASI,
            temperature=0.8
        )
    )
    return json.loads(response.text)

def main():
    gecmis = gecmisi_oku()
    # Tüm geçmiş kelimeleri normalize edilmiş bir kümede (set) tut (hızlı ve kesin kontrol için)
    gecmis_kumesi = {farsca_normalize(k) for k in gecmis}
    
    # Prompt'a son 400 kelimeyi gönder (yeni seçilenler de denemeler sırasında buraya eklenecek)
    yasakli_havuz = list(gecmis[-400:])

    client = genai.Client(api_key=GEMINI_API_KEY)

    secilen_veri = None
    ek_uyari = ""

    # En fazla 5 denemeye kadar tekrar etmeyen ve saf Farsça alfabeli kelime bul
    for deneme in range(1, 6):
        tema = random.choice(TEMALAR)
        yasakli_metin = ", ".join(yasakli_havuz) if yasakli_havuz else "Henüz yok"

        try:
            aday = kelime_uret(client, yasakli_metin, tema, ek_uyari)
            kelime_ham = aday.get("farsca_kelime", "").strip()
            kelime_norm = farsca_normalize(kelime_ham)
            cumle_ham = aday.get("farsca_cumle", "").strip()

            # 1. Kontrol: Kelime daha önce gönderilmiş mi?
            if kelime_norm in gecmis_kumesi:
                print(f"Deneme {deneme}: '{kelime_ham}' daha önce gönderilmiş (TEKRAR)! Yeniden deneniyor...")
                yasakli_havuz.append(kelime_ham)
                ek_uyari = f"\nUYARI: Az önce '{kelime_ham}' kelimesini seçtin ama bu kelime listede ZATEN VAR! Tamamen farklı, nadir veya başka bir kelime seç."
                continue

            # 2. Kontrol: Kelime ve cümle saf Farsça alfabesiyle mi yazılmış?
            if not saf_farsca_mi(kelime_ham) or not saf_farsca_mi(cumle_ham):
                print(f"Deneme {deneme}: Farsça alfabe kuralı ihlal edildi! Yeniden deneniyor...")
                ek_uyari = "\nUYARI: 'farsca_kelime' ve 'farsca_cumle' alanlarında HİÇ Latin harfi kullanma, sadece Farsça harfler yaz!"
                continue

            # Her iki kontrolden de geçti
            secilen_veri = aday
            print(f"Deneme {deneme}: Benzersiz kelime bulundu -> {kelime_ham}")
            break

        except Exception as e:
            print(f"Deneme {deneme} sırasında hata oluştu:", e)

    if not secilen_veri:
        print("5 denemede de benzersiz/geçerli kelime üretilemedi, bu saat pas geçiliyor.")
        return

    farsca_kelime = secilen_veri["farsca_kelime"].strip()
    gecmise_ekle(farsca_kelime)

    mesaj = (
        f"🇮🇷 <b>Kelime:</b> {html.escape(farsca_kelime)} ({html.escape(secilen_veri['okunusu'])})\n"
        f"📖 <b>Anlamı:</b> {html.escape(secilen_veri['anlami'])}\n"
        f"💡 <b>Kullanımı:</b> {html.escape(secilen_veri['kullanimi'])}\n"
        f"🗣️ <b>Örnek Cümle:</b>\n"
        f"• {html.escape(secilen_veri['farsca_cumle'])}\n"
        f"• <i>{html.escape(secilen_veri['cumle_okunusu'])}</i>\n"
        f"• {html.escape(secilen_veri['cumle_cevirisi'])}"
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
        print("Telegram gönderim hatası:", res.text)
    else:
        print("Mesaj başarıyla gönderildi:", farsca_kelime)

if __name__ == "__main__":
    main()
