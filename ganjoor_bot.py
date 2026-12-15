import os
import re
import json
import html
import requests
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
SIIR_TELEGRAM_TOKEN = os.environ["SIIR_TELEGRAM_TOKEN"]
SIIR_CHAT_ID = os.environ["SIIR_CHAT_ID"]

# Odaklanılacak Ganjoor şairi (moulavi, hafez, saadi, khayyam, attar, ferdousi vb.)
SAIR_URL_SLUG = "moulavi"
DOSYA_ADI = "gecmis_ganjoor_siirler.txt"

def gecmis_idleri_oku():
    if not os.path.exists(DOSYA_ADI):
        return set()
    with open(DOSYA_ADI, "r", encoding="utf-8") as f:
        return {satir.strip() for satir in f if satir.strip()}

def gecmise_id_ekle(siir_id):
    with open(DOSYA_ADI, "a", encoding="utf-8") as f:
        f.write(str(siir_id) + "\n")

def ganjoor_siir_cek(gecmis_idler):
    """Ganjoor API'sinden seçilen şaire ait daha önce paylaşılmamış gerçek bir şiir ve ilk 2 beytini çeker."""
    api_kok = "https://" + "api.ganjoor.net" + "/api/ganjoor"

    # 1. Tüm şairlerin listesinden hedef şairin (örneğin /moulavi) sayısal ID'sini bul
    poets_res = requests.get(f"{api_kok}/poets", timeout=20)
    poets_res.raise_for_status()
    poets_list = poets_res.json()

    hedef_poet = next(
        (p for p in poets_list if p.get("fullUrl", "").strip("/") == SAIR_URL_SLUG.strip("/")),
        None
    )

    if not hedef_poet:
        print(f"Hata: '{SAIR_URL_SLUG}' şairi Ganjoor listesinde bulunamadı.")
        return None

    poet_id = hedef_poet["id"]
    sair_adi_fa = hedef_poet["name"]

    # 2. Daha önce paylaşılmamış ve en az 2 beyti (4 mısrası) olan şiir bulana kadar dene
    for _ in range(15):
        rand_res = requests.get(f"{api_kok}/poem/random?poetId={poet_id}", timeout=20)
        rand_res.raise_for_status()
        poem = rand_res.json()

        siir_id = str(poem.get("id", ""))
        if not siir_id or siir_id in gecmis_idler:
            continue

        verses = poem.get("verses", [])
        misralar = [v.get("text", "").strip() for v in verses if v.get("text", "").strip()]
        if len(misralar) < 4:
            continue

        ilk_iki_beyit = misralar[:4]
        baslik = poem.get("fullTitle", poem.get("title", ""))
        return {
            "id": siir_id,
            "sair_fa": sair_adi_fa,
            "baslik": baslik,
            "beyit_1": (ilk_iki_beyit[0], ilk_iki_beyit[1]),
            "beyit_2": (ilk_iki_beyit[2], ilk_iki_beyit[3])
        }

    return None

ANALIZ_SEMASI = {
    "type": "OBJECT",
    "properties": {
        "eser_ve_sair_tr": {"type": "STRING"},
        "beyit_1_okunus_1": {"type": "STRING"},
        "beyit_1_okunus_2": {"type": "STRING"},
        "beyit_1_ceviri": {"type": "STRING"},
        "beyit_2_okunus_1": {"type": "STRING"},
        "beyit_2_okunus_2": {"type": "STRING"},
        "beyit_2_ceviri": {"type": "STRING"},
        "kelime_analizi": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "farsca_kelime": {"type": "STRING"},
                    "okunusu": {"type": "STRING"},
                    "ceviri": {"type": "STRING"},
                    "kullanim_sekli": {"type": "STRING"},
                    "kullanim_amaci": {"type": "STRING"}
                },
                "required": ["farsca_kelime", "okunusu", "ceviri", "kullanim_sekli", "kullanim_amaci"]
            }
        }
    },
    "required": [
        "eser_ve_sair_tr",
        "beyit_1_okunus_1",
        "beyit_1_okunus_2",
        "beyit_1_ceviri",
        "beyit_2_okunus_1",
        "beyit_2_okunus_2",
        "beyit_2_ceviri",
        "kelime_analizi"
    ]
}

def siiri_analiz_et(client, siir_verisi):
    b1_m1, b1_m2 = siir_verisi["beyit_1"]
    b2_m1, b2_m2 = siir_verisi["beyit_2"]

    sistem_talimati = (
        "Sen klasik Fars edebiyatı ve dilbilim uzmanısın. Sana verilen iki beyti Türkçeye "
        "doğru ve akıcı biçimde çevirir, okunuşlarını Türkçe ses kurallarına (â, î, û) göre yazar "
        "ve bu iki beyitte geçen HER BİR KELİMEYİ (bağlaç ve edatlar dahil anlam taşıyan tüm sözcükleri) "
        "tek tek ayırıp çevirisini, dilbilgisel kullanım şeklini ve beyitteki anlamsal/edebî amacını açıklarsın."
    )

    prompt = f"""
    Ganjoor arşivinden alınan aşağıdaki şiirin başlığını ve ilk iki beytini incele:

    Şair / Eser Bilgisi (Farsça): {siir_verisi['baslik']}
    
    1. Beyit:
    Mısra 1: {b1_m1}
    Mısra 2: {b1_m2}

    2. Beyit:
    Mısra 1: {b2_m1}
    Mısra 2: {b2_m2}

    GÖREVLERİN:
    1. 'eser_ve_sair_tr': Şairin ve eserin Türkçe adını yaz (örn: Mevlânâ Celâleddîn-i Rûmî - Dîvân-ı Şems).
    2. Her iki beytin her bir mısrası için Türkçe harflerle okunuşunu ve beyit bazında Türkçe çevirisini yaz.
    3. 'kelime_analizi': Bu 4 mısrada geçen HER KELİMEYİ sırayla listele:
       - 'farsca_kelime': Kelimenin beyitte geçen özgün Farsça yazılışı (sadece Farsça harfler).
       - 'okunusu': Türkçe harflerle okunuşu.
       - 'ceviri': Türkçe karşılığı.
       - 'kullanim_sekli': Dilbilgisel yapısı (isim, fiil kökü/çekimi, tamlama, edat, zamir eki vb. nasıl kullanıldığı).
       - 'kullanim_amaci': Bu kelime şair tarafından beyitte hangi anlamı pekiştirmek, mecaz kurmak veya cümleyi bağlamak amacıyla kullanılmış?
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=sistem_talimati,
            response_mime_type="application/json",
            response_schema=ANALIZ_SEMASI,
            temperature=0.3
        )
    )
    return json.loads(response.text)

def mesaj_gonder(metin):
    alan_adi = "https://" + "api." + "telegram.org"
    url = f"{alan_adi}/bot{SIIR_TELEGRAM_TOKEN}/sendMessage"

    # Satır bütünlüğünü koruyarak 3800 karakterlik parçalara böl
    parcalar = []
    su_anki = ""
    for satir in metin.split("\n"):
        if len(su_anki) + len(satir) + 1 > 3800:
            parcalar.append(su_anki)
            su_anki = satir
        else:
            su_anki += ("\n" + satir) if su_anki else satir
    if su_anki:
        parcalar.append(su_anki)

    for parca in parcalar:
        payload = {
            "chat_id": SIIR_CHAT_ID,
            "text": parca,
            "parse_mode": "HTML"
        }
        res = requests.post(url, json=payload)
        if res.status_code != 200:
            print("Telegram gönderim hatası:", res.text)
            return False
    return True

def main():
    gecmis_idler = gecmis_idleri_oku()
    siir = ganjoor_siir_cek(gecmis_idler)

    if not siir:
        print("Ganjoor'dan yeni şiir çekilemedi.")
        return

    client = genai.Client(api_key=GEMINI_API_KEY)
    try:
        analiz = siiri_analiz_et(client, siir)
    except Exception as e:
        print("Gemini analiz hatası:", e)
        return

    b1_m1, b1_m2 = siir["beyit_1"]
    b2_m1, b2_m2 = siir["beyit_2"]

    kelime_bloklari = []
    for k in analiz.get("kelime_analizi", []):
        blok = (
            f"🔹 <b>{html.escape(k['farsca_kelime'])}</b> (<i>{html.escape(k['okunusu'])}</i>) — <b>{html.escape(k['ceviri'])}</b>\n"
            f"   • <i>Kullanım Şekli:</i> {html.escape(k['kullanim_sekli'])}\n"
            f"   • <i>Kullanım Amacı:</i> {html.escape(k['kullanim_amaci'])}"
        )
        kelime_bloklari.append(blok)

    kelimeler_metni = "\n\n".join(kelime_bloklari)

    mesaj = (
        f"📜 <b>Ganjoor Klasik Şiir Okuması</b>\n"
        f"✍️ <i>{html.escape(analiz['eser_ve_sair_tr'])}</i>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"<b>1. Beyit (Farsça):</b>\n"
        f"{html.escape(b1_m1)}\n"
        f"{html.escape(b1_m2)}\n\n"
        f"🗣️ <b>Okunuşu:</b>\n"
        f"<i>{html.escape(analiz['beyit_1_okunus_1'])}\n"
        f"{html.escape(analiz['beyit_1_okunus_2'])}</i>\n\n"
        f"📖 <b>Türkçe Çevirisi:</b>\n"
        f"{html.escape(analiz['beyit_1_ceviri'])}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"<b>2. Beyit (Farsça):</b>\n"
        f"{html.escape(b2_m1)}\n"
        f"{html.escape(b2_m2)}\n\n"
        f"🗣️ <b>Okunuşu:</b>\n"
        f"<i>{html.escape(analiz['beyit_2_okunus_1'])}\n"
        f"{html.escape(analiz['beyit_2_okunus_2'])}</i>\n\n"
        f"📖 <b>Türkçe Çevirisi:</b>\n"
        f"{html.escape(analiz['beyit_2_ceviri'])}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔍 <b>Kelime Kelime Çözümleme:</b>\n\n"
        f"{kelimeler_metni}"
    )

    if mesaj_gonder(mesaj):
        gecmise_id_ekle(siir["id"])
        print(f"Şiir ID {siir['id']} başarıyla gönderildi ve kaydedildi.")

if __name__ == "__main__":
    main()
