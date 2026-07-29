# -*- coding: utf-8 -*-
"""
0. ASAMA - KAYIT BIRLESTIRME
Iki kaynagi tek bir listede toplar:
  * Son.csv               (Zotero export, 659 kayit)
  * fark-148-yayin.xlsx   (ham Scopus export, 148 kayit)

DOI ve baslik uzerinden mukerrer kayitlari ayiklar.
Cikti: tum_kayitlar.csv   -> diger tum betikler bunu kullanabilir.
"""
import csv, re, sys, unicodedata
from pathlib import Path

import openpyxl

BURADA = Path(__file__).resolve().parent
MASA   = BURADA.parent
CIKTI  = BURADA / "tum_kayitlar.csv"

csv.field_size_limit(10**9)

ALANLAR = ["Key", "Item Type", "Publication Year", "Author", "Title",
           "Publication Title", "DOI", "Url", "Kaynak_Dosya", "Scopus_OA"]


def temiz_doi(d):
    d = str(d or "").strip()
    d = re.sub(r"^(https?://)?(dx\.)?doi\.org/", "", d, flags=re.I)
    return d.rstrip(".").lower()


def normalize(s):
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def zotero_oku(yol):
    out = []
    for r in csv.DictReader(open(yol, encoding="utf-8-sig")):
        out.append({
            "Key": r["Key"], "Item Type": r["Item Type"],
            "Publication Year": r["Publication Year"], "Author": r["Author"],
            "Title": r["Title"], "Publication Title": r["Publication Title"],
            "DOI": temiz_doi(r["DOI"]), "Url": r["Url"],
            "Kaynak_Dosya": "Son.csv", "Scopus_OA": "",
        })
    return out


def scopus_oku(yol):
    w = openpyxl.load_workbook(yol, read_only=True)
    s = w[w.sheetnames[0]]
    satirlar = list(s.iter_rows(values_only=True))
    hdr = satirlar[0]
    ix = {h: i for i, h in enumerate(hdr) if h}

    def al(r, ad):
        i = ix.get(ad)
        return "" if i is None or r[i] is None else str(r[i]).strip()

    tip = {"Article": "journalArticle", "Review": "journalArticle",
           "Short survey": "journalArticle", "Conference paper": "conferencePaper",
           "Conference review": "conferencePaper", "Book chapter": "bookSection",
           "Book": "book"}
    out = []
    for n, r in enumerate(satirlar[1:], 1):
        if not any(r):
            continue
        eid = al(r, "EID") or f"fark{n:03d}"
        out.append({
            "Key": re.sub(r"\W+", "", eid)[-12:] or f"fark{n:03d}",
            "Item Type": tip.get(al(r, "Document Type"), "journalArticle"),
            "Publication Year": al(r, "Year"), "Author": al(r, "Authors"),
            "Title": al(r, "Title"), "Publication Title": al(r, "Source title"),
            "DOI": temiz_doi(al(r, "DOI")), "Url": al(r, "Link"),
            "Kaynak_Dosya": "fark-148-yayin.xlsx",
            "Scopus_OA": al(r, "Open Access"),
        })
    return out


def main():
    kaynaklar = []
    s1 = MASA / "Son.csv"
    s2 = MASA / "fark-148-yayin.xlsx"
    if s1.exists():
        a = zotero_oku(s1); kaynaklar += a
        print(f"Son.csv              : {len(a):4d} kayit")
    if s2.exists():
        b = scopus_oku(s2); kaynaklar += b
        print(f"fark-148-yayin.xlsx  : {len(b):4d} kayit")
    else:
        print("UYARI: fark-148-yayin.xlsx bulunamadi, atlaniyor.")

    # --- mukerrer ayiklama: once DOI, sonra normalize baslik ---
    goruldu_doi, goruldu_bas, benzersiz, tekrar = set(), set(), [], 0
    for k in kaynaklar:
        d, b = k["DOI"], normalize(k["Title"])
        if d and d in goruldu_doi:
            tekrar += 1; continue
        if not d and b and b in goruldu_bas:
            tekrar += 1; continue
        if d:
            goruldu_doi.add(d)
        if b:
            goruldu_bas.add(b)
        benzersiz.append(k)

    with CIKTI.open("w", newline="", encoding="utf-8-sig") as f:
        y = csv.DictWriter(f, fieldnames=ALANLAR)
        y.writeheader()
        y.writerows(benzersiz)

    doili = sum(1 for k in benzersiz if k["DOI"])
    print(f"\nToplam        : {len(kaynaklar)}")
    print(f"Mukerrer      : {tekrar}")
    print(f"BENZERSIZ     : {len(benzersiz)}   (DOI'li: {doili})")
    print(f"\nCikti: {CIKTI}")


if __name__ == "__main__":
    main()
