# Makale İndirici

Excel/CSV listenizdeki akademik yayınların PDF'lerini, **kendi kurumsal erişiminizle**
(YTÜ / Duke aboneliği) toplu olarak indirir.

Tek tek tıklayıp indirmek yerine listeyi verip bırakıyorsunuz.

---

## Kurulum (bir kez, ~3 dakika)

Python 3.9+ kurulu olmalı. Sonra terminalde:

```bash
pip install -r requirements.txt
playwright install chromium
```

## Kullanım

1. Yayın listenizi (Scopus/Zotero'dan aldığınız `.xlsx` veya `.csv`) bu klasöre koyun.
2. Çalıştırın:

```bash
python indir.py
```

3. Açılan Chrome penceresinde **kurumsal girişinizi yapın** (YTÜ / Duke).
   Bittiğinde terminale dönüp **ENTER**'a basın.
4. Program listeyi baştan sona indirir. PDF'ler `PDF/` klasörüne düşer.

Giriş bir kez yapılır; sonraki çalıştırmalarda hatırlanır.
Yeniden giriş yapmak isterseniz: `python indir.py --giris`

---

## Önemli: neden yavaş indiriyor?

Program iki makale arasında **15–25 saniye bekler**. Bu kasıtlıdır.

Yayınevleri (özellikle Elsevier/ScienceDirect) toplu indirmeyi tespit ederse
**tek bir hesabı değil, üniversitenin tüm IP bloğunu** erişime kapatır.
Bekleme süresi hem sizi hem kurumu korur. **Düşürmeyin.**

650 yayın için ~3 saat sürer. Arka planda çalışmaya bırakabilirsiniz.

---

## Özellikler

| | |
|---|---|
| **Kaldığı yerden devam** | Yarıda keserseniz tekrar çalıştırın, inenleri atlar |
| **CAPTCHA'yı atlar** | "İnsan olduğunuzu doğrulayın" ekranında sizi bekletmez, geçer |
| **Şifre saklamaz** | Giriş sizin tarayıcınızda kalır, program şifre görmez |
| **Kayıt tutar** | `indirme_kaydi.csv` — neyin indiği, neyin inmediği ve nedeni |
| **İki formatı da okur** | Zotero CSV ve ham Scopus Excel |

## Dosya adlandırma

```
2019_Bejan_Constructal_law_of_design_and_evolution_ABC12345.pdf
 yıl  yazar  başlık                                    kayıt no
```

---

## İnmeyenler ne olacak?

`indirme_kaydi.csv` dosyasında her satırın **Sonuc** sütununa bakın:

| Sonuç | Anlamı | Ne yapmalı |
|---|---|---|
| `ok` | İndi | — |
| `pdf-baglantisi-yok` | Sayfada PDF linki yok | Aboneliğiniz kapsamıyor olabilir |
| `CAPTCHA-atlandi` | Site bot doğrulaması istedi | Elle açıp indirin |
| `pdf-degil(403)` | Erişim reddedildi | Kurumsal girişi kontrol edin |
| `adres-yok` | Kayıtta DOI/link yok | Kütüphane talebi |

---

## Açık erişim ön taraması (isteğe bağlı)

`acik_erisim_indir.py`, kurumsal erişim gerektirmeden, yayıncının/yazarın
serbest bıraktığı kopyaları bulur (OpenAlex + Unpaywall + Semantic Scholar).
Önce bunu çalıştırırsanız, ana programın indireceği liste kısalır:

```bash
python acik_erisim_indir.py
```

Bu betik paywall'lı yayınevi sitelerine **hiç istek atmaz** — sadece
açık erişim depolarına gider.

---

## Lisans

MIT
