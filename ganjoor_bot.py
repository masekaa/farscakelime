import os
import json
import html
import time
import random
import requests
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
SIIR_TELEGRAM_TOKEN = os.environ["SIIR_TELEGRAM_TOKEN"]
SIIR_CHAT_ID = os.environ["SIIR_CHAT_ID"]

# Her çalıştırmada bu şairlerin HER BİRİNDEN 1 beyit çekilir
SAIR_LISTESI = [
    "moulavi",   # Mevlânâ Celâleddîn-i Rûmî
    "hafez",     # Hâfız-ı Şîrâzî
    "saadi",     # Sâdî-i Şîrâzî
    "khayyam",   # Ömer Hayyâm
    "attar",     # Ferîdüddîn-i Attâr
    "ferdousi",  # Firdevsî
    "nezami",    # Nizâmî-i Gencevî
    "sanaei",    # Senâî-i Gaznevî
    "jami",      # Abdurrahmân-ı Câmî
    "roodaki",   # Rûdekî
    "saeb"       # Sâib-i Tebrîzî
]

DOSYA_ADI = "gecmis_ganjoor_beyitler.txt"

def gecmis_beyitleri_oku():
    """Daha önce paylaşılan beyit anahtarlarını (örn: 12345_0) okur."""
    kayitlar = set()
    # Eski dosyadan kalan kayıtlar varsa onları da uyumluluk için oku
    for dosya in [DOSYA_ADI, "gecmis_ganjoor_siirler.txt"]:
        if os.path.exists(dosya):
            with open(dosya, "r", encoding="utf-8") as f:
                for satir in f:
                    if satir.strip():
                        kayitlar.add(satir.strip())
    return kayitlar

def gecmise_toplu_beyit_ekle(beyit_anahtarlari):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        for anahtar in beyit_anahtarlari:
            f.write(str(anahtar) + "\n")

def tum_sairlerden_beyit_cek(gecmis_anahtarlar):
    """Listedeki her şairden daha önce paylaşılmamış 1 rastgele beyit çeker."""
    api_kok = "https://" + "api.ganjoor.net" + "/api/ganjoor"

    poets_res = requests.get(f"{api_kok}/poets", timeout=20)
    poets_res.raise_for_status()
    poets_list = poets_res.json()

    secilen_beyitler = []

    for slug in SAIR_LISTESI:
        hedef_poet = next(
            (p for p in poets_list if p.get("fullUrl", "").strip("/") == slug),
            None
        )
        if not hedef_poet:
            print(f"Uyarı: '{slug}' şairi bulunamadı, atlanıyor.")
            continue

        poet_id = hedef_poet["id"]

        for _ in range(12):
            try:
                rand_res = requests.get(f"{api_kok}/poem/random?poetId={poet_id}", timeout=15)
                rand_res.raise_for_status()
                poem = rand_res.json()

                siir_id = str(poem.get("id", ""))
                if not siir_id:
                    continue

                verses = poem.get("verses", [])
                misralar = [v.get("text", "").strip() for v in verses if v.get("text", "").strip()]
                if len(misralar) < 2:
                    continue

                # Şiirdeki tüm beyitleri (2'şerli mısra çiftleri) çıkar
                uygun_beyitler = []
                toplam_beyit = len(misralar) // 2
                for beyit_idx in range(toplam_beyit):
                    beyit_anahtari = f"{siir_id}_{beyit_idx}"
                    # Hem yeni beyit anahtarını hem de eski şiir-bazlı kaydı kontrol et
                    if beyit_anahtari not in gecmis_anahtarlar and siir_id not in gecmis_anahtarlar:
                        m1 = misralar[beyit_idx * 2]
                        m2 = misralar[beyit_idx * 2 + 1]
                        uygun_beyitler.append((beyit_anahtari, beyit_idx + 1, m1, m2))

                if not uygun_beyitler:
                    continue

                # Paylaşılmamış beyitler arasından rastgele birini seç
                secilen_anahtar, beyit_no, m1, m2 = random.choice(uygun_beyitler)

                secilen_beyitler.append({
                    "slug": slug,
                    "anahtar": secilen_anahtar,
                    "beyit_no": beyit_no,
                    "baslik": poem.get("fullTitle", poem.get("title", "")),
                    "misra_1": m1,
                    "misra_2": m2
                })
                gecmis_anahtarlar.add(secilen_anahtar)
                break
            except Exception as e:
                print(f"{slug} için şiir çekme hatası:", e)

    return secilen_beyitler

TOPLU_CEVIRI_SEMASI = {
    "type": "OBJECT",
    "properties": {
        "beyitler": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "slug": {"type": "STRING"},
                    "sair_ve_eser_tr": {"type": "STRING"},
                    "okunus_1": {"type": "STRING"},
                    "okunus_2": {"type": "STRING"},
                    "turkce_ceviri": {"type": "STRING"}
                },
                "required": ["slug", "sair_ve_eser_tr", "okunus_1", "okunus_2", "turkce_ceviri"]
            }
        }
    },
    "required": ["beyitler"]
}

def toplu_cevir(client, beyit_listesi):
    """Tüm şairlerin beyitlerini tek bir Gemini API isteğinde okunuş ve çevirileriyle hazırlar."""
    girdi_metni = ""
    for b in beyit_listesi:
        girdi_metni += (
            f"Slug: {b['slug']}\n"
            f"Farsça Başlık: {b['baslik']}\n"
            f"Mısra 1: {b['misra_1']}\n"
            f"Mısra 2: {b['misra_2']}\n"
            f"---\n"
        )

    sistem_talimati = (
        "Sen klasik Fars edebiyatı uzmanısın. Sana verilen her bir şaire ait beytin "
        "Türkçe okunuşunu (â, î, û kullanarak) ve edebi Türkçe çevirisini eksiksiz hazırlarsın."
    )

    prompt = f"""
    Aşağıda {len(beyit_listesi)} farklı Fars şairine ait 1'er beyit verilmiştir.
    Her biri için 'slug' değerini koruyarak şair ve eser adını Türkçe yaz, iki mısranın Türkçe okunuşunu ve beytin akıcı Türkçe çevirisini üret:

    {girdi_metni}
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=sistem_talimati,
            response_mime_type="application/json",
            response_schema=TOPLU_CEVIRI_SEMASI,
            temperature=0.3
        )
    )
    return json.loads(response.text).get("beyitler", [])

def mesaj_gonder(metin):
    alan_adi = "https://" + "api." + "telegram.org"
    url = f"{alan_adi}/bot{SIIR_TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": SIIR_CHAT_ID,
        "text": metin,
        "parse_mode": "HTML"
    }
    res = requests.post(url, json=payload)
    if res.status_code != 200:
        print("Telegram gönderim hatası:", res.text)
        return False
    return True

def main():
    gecmis_anahtarlar = gecmis_beyitleri_oku()
    beyitler = tum_sairlerden_beyit_cek(gecmis_anahtarlar)

    if not beyitler:
        print("Ganjoor'dan yeni beyit çekilemedi.")
        return

    client = genai.Client(api_key=GEMINI_API_KEY)
    try:
        ceviriler_listesi = toplu_cevir(client, beyitler)
    except Exception as e:
        print("Gemini toplu çeviri hatası:", e)
        return

    ceviri_sozlugu = {c["slug"]: c for c in ceviriler_listesi}

    kartlar = []
    basarili_anahtarlar = []

    for b in beyitler:
        c = ceviri_sozlugu.get(b["slug"])
        if not c:
            continue

        kart = (
            f"✍️ <b>{html.escape(c['sair_ve_eser_tr'])}</b> <i>({b['beyit_no']}. Beyit)</i>\n"
            f"🕌 {html.escape(b['misra_1'])}\n"
            f"🕌 {html.escape(b['misra_2'])}\n"
            f"🗣️ <i>{html.escape(c['okunus_1'])}\n"
            f"{html.escape(c['okunus_2'])}</i>\n"
            f"📖 {html.escape(c['turkce_ceviri'])}"
        )
        kartlar.append(kart)
        basarili_anahtarlar.append(b["anahtar"])

    if not kartlar:
        print("Gönderilecek çeviri oluşturulamadı.")
        return

    baslik_satiri = "📜 <b>Klasik Fars Şairlerinden Seçki</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
    su_anki_mesaj = baslik_satiri
    tum_basarili = True

    for kart in kartlar:
        eklenecek = kart + "\n\n━━━━━━━━━━━━━━━━━━━━\n\n"
        if len(su_anki_mesaj) + len(eklenecek) > 3800:
            if not mesaj_gonder(su_anki_mesaj.strip()):
                tum_basarili = False
            time.sleep(1)
            su_anki_mesaj = eklenecek
        else:
            su_anki_mesaj += eklenecek

    if su_anki_mesaj.strip():
        if not mesaj_gonder(su_anki_mesaj.strip()):
            tum_basarili = False

    if tum_basarili and basarili_anahtarlar:
        gecmise_toplu_beyit_ekle(basarili_anahtarlar)
        print(f"Toplam {len(basarili_anahtarlar)} şairin benzersiz beyti gönderildi ve kaydedildi.")

if __name__ == "__main__":
    main()
