# Hesap sonucunu indirilebilir bir PDF rapora çevirir.
from datetime import date
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from hesap import (DAGITIM_BEDELI, KADEME1_ENERJI, KADEME2_ENERJI, KADEME_ESIGI_KWH,
                   MAHSUP_DAGITIM_ORANI, PANEL_GUCU_W, SON_KAYNAK_ENERJI, fatura_hesapla,
                   tarife_siniri)
from pvgis import AY_ADLARI

# Türkçe harfler (ş, ğ, ı, İ) için yazı tipini dosyadan yüklüyoruz
YAZI_TIPLERI = Path(__file__).parent / "fonts"
HUCRE_MAVISI = (30, 63, 102)
SOLUK = (100, 110, 120)


def virgul(sayi):
    """3.8 -> '3,8'"""
    return str(sayi).replace(".", ",")


def binlik(sayi):
    """12345 -> '12.345'"""
    return f"{sayi:,}".replace(",", ".")


def tl(sayi):
    """12345 -> '12.345 TL'"""
    return f"{binlik(sayi)} TL"


def tarife_metni(s):
    """Hesapta kullanılan tarifenin adı ve enerji bedeli (varsayım metinleri için)."""
    if s["son_kaynak"]:
        return (f"son kaynak tarifesi; enerji bedeli {virgul(SON_KAYNAK_ENERJI)} TL (her ay "
                "değiştiği için 2026 Ocak-Kasım ortalaması)")
    return (f"EPDK mesken kademeli tarifesi; enerji bedeli ayda ilk {KADEME_ESIGI_KWH} kWh için "
            f"{virgul(KADEME1_ENERJI)} TL, fazlası için {virgul(KADEME2_ENERJI)} TL")


def tarife_notu(s):
    """Yıllık tüketim seçilen tarifeye uymuyorsa uyarı metni, uyuyorsa None."""
    sinir = tarife_siniri()
    sinir_ustunde = s["yillik_tuketim"] >= sinir
    tuketim = f"Yıllık {binlik(s['yillik_tuketim'])} kWh tüketim"

    if sinir_ustunde and not s["son_kaynak"]:
        yeni_fatura = tl(round(fatura_hesapla(s["aylik_tuketim"], son_kaynak=True)))
        return (f"{tuketim}, destekli tarifenin {binlik(sinir)} kWh sınırının üstünde. Son kaynak "
                f"tarifesine geçerseniz aynı tüketimin aylık faturası yaklaşık {yeni_fatura} olur. "
                "O durumu görmek için bu tutarı girin ve son kaynak tarifesini seçin.")
    if s["son_kaynak"] and not sinir_ustunde:
        return (f"{tuketim}, {binlik(sinir)} kWh sınırının altında. Tüketiminiz böyle kalırsa "
                "destekli tarifeye dönebilirsiniz; o zaman yıllık tasarruf azalır, geri ödeme "
                "süresi uzar.")
    return None


def pdf_olustur(konum, tarife, fatura, cati, kw_fiyat, oz_tuketim_yuzde, s):
    """Girdileri ve hesapla() sonucunu (s) alıp PDF dosyasını bayt olarak döndürür."""
    pdf = FPDF(format="A4")
    pdf.set_margins(20, 15, 20)
    pdf.set_auto_page_break(True, margin=15)  # uyarılar çıktığında da tek sayfada kalsın
    pdf.add_page()
    pdf.add_font("Barlow", "", YAZI_TIPLERI / "Barlow-Regular.ttf")
    pdf.add_font("Barlow", "B", YAZI_TIPLERI / "Barlow-SemiBold.ttf")
    pdf.set_draw_color(190, 198, 205)  # tablo çizgileri soluk gri

    def baslik(metin, boyut=13):
        pdf.set_font("Barlow", "B", boyut)
        pdf.set_text_color(*HUCRE_MAVISI)
        pdf.cell(0, 9, metin, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Barlow", "", 11)

    def iki_sutunlu_tablo(satirlar):
        with pdf.table(col_widths=(60, 110), text_align=("LEFT", "LEFT"),
                       first_row_as_headings=False, line_height=7) as tablo:
            for etiket, deger in satirlar:
                satir = tablo.row()
                satir.cell(etiket)
                satir.cell(deger)
        pdf.ln(3)

    # Başlık
    baslik("Çatı GES fizibilite raporu", boyut=20)
    pdf.set_text_color(*SOLUK)
    pdf.cell(0, 6, f"Hazırlanma tarihi: {date.today():%d.%m.%Y}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)

    # Girdiler
    baslik("Girdiler")
    iki_sutunlu_tablo([
        ("Konum", konum),
        ("Aylık elektrik faturası", f"{tl(fatura)} - {tarife}"),
        ("Çatı alanı", f"{cati} m²"),
        ("Kurulum fiyatı", f"{tl(kw_fiyat)}/kW"),
        ("Üretildiği anda kullanılan", f"%{oz_tuketim_yuzde}"),
    ])

    # Sonuç
    baslik("Sonuç")
    iki_sutunlu_tablo([
        ("Geri ödeme süresi", f"{virgul(s['geri_odeme_yil'])} yıl"),
        ("Kurulum maliyeti", tl(s["maliyet"])),
        ("Yıllık tasarruf", tl(s["yillik_tasarruf"])),
        ("Sistem gücü", f"{virgul(s['kurulu_guc'])} kW ({s['panel_sayisi']} panel x {PANEL_GUCU_W} W)"),
        ("Yıllık üretim", f"{binlik(s['yillik_uretim'])} kWh"),
        ("Yıllık tüketim", f"{binlik(s['yillik_tuketim'])} kWh"),
    ])
    notlar = []
    if s["cati_yetersiz"]:
        notlar.append("Çatı alanı tüketimin tamamını karşılamaya yetmiyor. Hesap, çatıya sığan en "
                      "fazla panel sayısıyla yapıldı.")
    if tarife_notu(s):
        notlar.append(tarife_notu(s))
    pdf.set_font("Barlow", "", 10)
    for metin in notlar:
        pdf.multi_cell(0, 5, f"Not: {metin}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(1.5)

    # Aylık tablo
    baslik("Aylık üretim ve tüketim (kWh)")
    with pdf.table(col_widths=(60, 55, 55), text_align=("LEFT", "RIGHT", "RIGHT"),
                   line_height=6) as tablo:
        tablo.row(["Ay", "Üretim", "Tüketim"])
        for ad, uretim in zip(AY_ADLARI, s["aylik_uretim"]):
            tablo.row([ad, binlik(uretim), binlik(s["aylik_tuketim"])])
    pdf.ln(3)

    # Varsayımlar
    pdf.set_font("Barlow", "", 9)
    pdf.set_text_color(*SOLUK)
    pdf.multi_cell(0, 5, (
        f"Kullanılan tarife: {tarife_metni(s)}, dağıtım bedeli {virgul(DAGITIM_BEDELI)} TL (kWh "
        "başına, vergisiz; BTV enerji bedeline, KDV toplama eklendi). Üretimin "
        f"%{oz_tuketim_yuzde} kadarının üretildiği anda evde tüketildiği kabul edildi; şebekeye "
        f"verilip geri alınan kısmın dağıtım bedeli %{(1 - MAHSUP_DAGITIM_ORANI) * 100:.0f} "
        "indirimli sayıldı. Mahsuplaşma her ay ayrı yapıldığı için tüketimi aşan üretim tasarrufa "
        "sayılmadı. Güneş verisi PVGIS'ten (Avrupa Komisyonu Ortak Araştırma Merkezi) alındı. "
        "Sonuçlar ön fizibilite içindir; kesin teklif için yerinde keşif gerekir."
    ))

    return bytes(pdf.output())
