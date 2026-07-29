# -*- coding: utf-8 -*-
"""
3. ASAMA (OPSIYONEL) - ELSEVIER RESMI TDM API'si
Listedeki 312 makale Elsevier (ScienceDirect) yayini. Bunlari ScienceDirect
sitesini kazyarak indirmek YASAKTIR ve tespit edilirse YTU'nun TUM IP blogu
erisime kapatilir.

Elsevier bu is icin RESMI ve UCRETSIZ bir yol sunuyor: Text & Data Mining API.

KURULUM (tek seferlik, ~3 dakika):
  1. https://dev.elsevier.com/apikey/manage adresine kurumsal e-posta ile giris yap
  2. "Create API Key" -> bir isim ver (or. "YTU literature review")
  3. Olusan anahtari asagiya yapistir veya ortam degiskeni olarak ver:
         setx ELSEVIER_API_KEY "anahtariniz"
  4. Betigi KAMPUS AGINDAN veya YTU VPN'i acikken calistir
     (yetkilendirme kurumun aboneligine gore IP uzerinden yapilir)

Bu yol yayinevinin kendi onayladigi kanaldir; hesap/kurum engellenmez.
"""
import csv, json, os, sys, time
from pathlib import Path
import requests

BURADA  = Path(__file__).resolve().parent
COZUM   = BURADA / "cozum.jsonl"
PDF_DIZ = BURADA / "PDF"
KAYIT   = BURADA / "elsevier_kaydi.csv"

API_ANAHTAR = os.environ.get("ELSEVIER_API_KEY", "").strip()
BEKLEME     = 1.0        # Elsevier kotasi: ~10 istek/sn izinli; biz 1/sn ile cok naziz
ZAMAN_ASIMI = 90

sys.path.insert(0, str(BURADA))
from importlib import import_module
_indir_mod = import_module("02_indir") if (BURADA / "02_indir.py").exists() else None
dosya_adi = _indir_mod.dosya_adi
pdf_mi    = _indir_mod.pdf_mi

PDF_DIZ.mkdir(exist_ok=True)


def main():
    if not API_ANAHTAR:
        sys.exit(__doc__ + "\n\nHATA: ELSEVIER_API_KEY tanimli degil.")

    oturum = requests.Session()
    oturum.headers.update({
        "X-ELS-APIKey": API_ANAHTAR,
        "Accept": "application/pdf",
    })

    kayitlar = [json.loads(s) for s in COZUM.open(encoding="utf-8") if s.strip()]
    # sadece Elsevier DOI'si olan VE acik erisimden inmemis olanlar
    hedefler = [k for k in kayitlar
                if (k.get("doi") or "").startswith("10.1016")
                and not (PDF_DIZ / dosya_adi(k)).exists()]

    print(f"Elsevier API ile denenecek: {len(hedefler)} makale")
    print(f"Hiz: saniyede 1 istek (nazik mod)\n")

    yeni = not KAYIT.exists()
    kutuk = KAYIT.open("a", newline="", encoding="utf-8-sig")
    yaz = csv.writer(kutuk)
    if yeni:
        yaz.writerow(["Key", "Yil", "Baslik", "DOI", "Dosya", "Boyut_KB", "Sonuc"])

    ok = yetkisiz = yok = 0
    for i, k in enumerate(hedefler, 1):
        doi = k["doi"]
        url = f"https://api.elsevier.com/content/article/doi/{doi}"
        try:
            c = oturum.get(url, params={"httpAccept": "application/pdf"},
                           timeout=ZAMAN_ASIMI)
            if c.status_code == 401:
                sys.exit("\nHATA: API anahtari gecersiz (401). Anahtari kontrol edin.")
            if c.status_code == 429:
                print("  Kota doldu (429). 60 sn bekleniyor...")
                time.sleep(60)
                continue
            if c.status_code in (403, 404) or not pdf_mi(c.content):
                # kurumun bu makaleye aboneligi yok ya da API kapsaminda degil
                sonuc = f"yetki-yok({c.status_code})"
                yetkisiz += 1
                print(f"[{i}/{len(hedefler)}] --   {sonuc}  {(k.get('baslik') or '')[:50]}")
                yaz.writerow([k["key"], k.get("yil"), k.get("baslik"), doi, "", 0, sonuc])
            else:
                ad = dosya_adi(k)
                (PDF_DIZ / ad).write_bytes(c.content)
                kb = len(c.content) // 1024
                ok += 1
                print(f"[{i}/{len(hedefler)}] OK   {kb:6d} KB  {ad[:60]}")
                yaz.writerow([k["key"], k.get("yil"), k.get("baslik"), doi, ad, kb, "ok"])
        except requests.exceptions.RequestException as e:
            yok += 1
            print(f"[{i}/{len(hedefler)}] HATA {type(e).__name__}")
            yaz.writerow([k["key"], k.get("yil"), k.get("baslik"), doi, "", 0,
                          f"hata:{type(e).__name__}"])
        kutuk.flush()
        time.sleep(BEKLEME)

    kutuk.close()
    print(f"\n{'='*60}\nIndirilen: {ok}   Yetki yok: {yetkisiz}   Hata: {yok}")


if __name__ == "__main__":
    main()
