# -*- coding: utf-8 -*-
"""
4. ASAMA - RAPOR
Neyin indigini, neyin inmedigini ve inmeyenlere nasil ulasilacagini
tek bir Excel dosyasinda toplar:  RAPOR.xlsx

Sayfalar:
  Ozet            - sayilar ve yayinevi kirilimi
  Indirilenler    - dosya adi ile birlikte
  Eksikler        - DOI linki + neden inmedigi + onerilen yol
"""
import csv, json
from collections import Counter
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter

BURADA  = Path(__file__).resolve().parent
COZUM   = BURADA / "cozum.jsonl"
PDF_DIZ = BURADA / "PDF"
CIKTI   = BURADA / "RAPOR.xlsx"

YAYINEVI = {
    "10.1016": "Elsevier (ScienceDirect)", "10.1115": "ASME",
    "10.3390": "MDPI (acik erisim)",       "10.4028": "Trans Tech",
    "10.1002": "Wiley",                    "10.1063": "AIP",
    "10.1615": "Begell House",             "10.1504": "Inderscience",
    "10.1007": "Springer",                 "10.1360": "Science China",
    "10.2298": "Thermal Science (acik)",   "10.4271": "SAE",
    "10.2514": "AIAA",
}

BASLIK_STIL = Font(bold=True, color="FFFFFF")
BASLIK_DOLGU = PatternFill("solid", fgColor="2F5496")


def sayfa_yaz(wb, ad, basliklar, satirlar, genislikler):
    ws = wb.create_sheet(ad)
    ws.append(basliklar)
    for h in ws[1]:
        h.font, h.fill = BASLIK_STIL, BASLIK_DOLGU
        h.alignment = Alignment(vertical="center")
    for s in satirlar:
        ws.append(s)
    for i, g in enumerate(genislikler, 1):
        ws.column_dimensions[get_column_letter(i)].width = g
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def main():
    kayitlar = [json.loads(s) for s in COZUM.open(encoding="utf-8") if s.strip()]
    inen = {p.name for p in PDF_DIZ.glob("*.pdf")}

    # indirme kaydindaki sonuclari eslestir
    sonuclar = {}
    for kd in ("indirme_kaydi.csv", "elsevier_kaydi.csv"):
        p = BURADA / kd
        if p.exists():
            for r in csv.DictReader(p.open(encoding="utf-8-sig")):
                if r.get("Sonuc") and (r["Key"] not in sonuclar or r["Sonuc"] == "ok"):
                    sonuclar[r["Key"]] = (r["Sonuc"], r.get("Dosya", ""))

    import importlib.util
    spec = importlib.util.spec_from_file_location("d", BURADA / "02_indir.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

    indirilen, eksik = [], []
    for k in kayitlar:
        ad = m.dosya_adi(k)
        yayinevi = YAYINEVI.get((k.get("doi") or "")[:7], "Diger / bilinmiyor")
        if ad in inen:
            indirilen.append([k.get("yil"), (k.get("yazar") or "").split(";")[0],
                              k.get("baslik"), k.get("dergi"), k.get("doi"),
                              yayinevi, k.get("kaynak"), ad])
        else:
            neden = sonuclar.get(k["key"], ("acik-erisim-kopyasi-yok", ""))[0]
            oneri = ("Kutuphane / ILL talebi" if not k.get("acik_erisim")
                     else "Baglanti calismadi - elle denenebilir")
            if yayinevi.startswith("Elsevier"):
                oneri = "Elsevier TDM API (03_elsevier_api.py) veya kutuphane"
            eksik.append([k.get("yil"), (k.get("yazar") or "").split(";")[0],
                          k.get("baslik"), k.get("dergi"), k.get("doi"),
                          yayinevi, neden, oneri,
                          f"https://doi.org/{k['doi']}" if k.get("doi") else k.get("url")])

    wb = Workbook(); wb.remove(wb.active)

    # --- Ozet ---
    ws = wb.create_sheet("Ozet")
    ozet = [
        ("Toplam kayit", len(kayitlar)),
        ("Indirilen PDF", len(indirilen)),
        ("Eksik", len(eksik)),
        ("Basari orani", f"%{100*len(indirilen)/max(len(kayitlar),1):.1f}"),
        ("", ""),
        ("YAYINEVINE GORE EKSIKLER", ""),
    ]
    for k, v in Counter(e[5] for e in eksik).most_common():
        ozet.append((k, v))
    for satir in ozet:
        ws.append(list(satir))
    ws["A1"].font = Font(bold=True, size=12)
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 18
    for h in ("A6",):
        ws[h].font = Font(bold=True)

    sayfa_yaz(wb, "Indirilenler",
              ["Yil", "Yazar", "Baslik", "Dergi", "DOI", "Yayinevi", "Kaynak", "Dosya"],
              indirilen, [7, 22, 65, 35, 30, 26, 16, 60])
    sayfa_yaz(wb, "Eksikler",
              ["Yil", "Yazar", "Baslik", "Dergi", "DOI", "Yayinevi", "Neden",
               "Onerilen yol", "Link"],
              eksik, [7, 22, 65, 35, 30, 26, 26, 38, 42])

    wb.save(CIKTI)
    print(f"Toplam {len(kayitlar)} | Indirilen {len(indirilen)} | Eksik {len(eksik)}")
    print(f"Rapor: {CIKTI}")


if __name__ == "__main__":
    main()
