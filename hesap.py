# Faturadan sistem boyutu, maliyet ve geri ödeme süresini hesaplar.
import math
from datetime import date

from pvgis import AY_ADLARI, uretim_getir

# --- Varsayılan değerler (güncellendikçe buradan değiştirilir) ---
# Mesken kademeli tarifesi, 4 Nisan 2026'dan beri geçerli (vergisiz, TL/kWh)
KADEME_ESIGI_KWH = 240      # aylık ilk 240 kWh düşük fiyattan
KADEME1_ENERJI = 0.4941     # eşiğe kadar olan kısmın enerji bedeli
KADEME2_ENERJI = 1.8958     # eşiği aşan kısmın enerji bedeli
DAGITIM_BEDELI = 2.4249     # dağıtım bedeli, iki kademede de aynı
BTV = 0.05                  # belediye tüketim vergisi, yalnızca enerji bedelinden alınır
KDV = 0.10                  # enerji, dağıtım ve BTV toplamına eklenir

# Şebekeye verilip aynı ay geri alınan (mahsuplaşan) elektrikte enerji bedeli silinir,
# dağıtım bedelinin yarısı ödenir (üretim ve tüketim aynı sayaçtaysa)
MAHSUP_DAGITIM_ORANI = 0.50
# Üretimin ne kadarı üretildiği anda evde tüketiliyor? Bu kısım sayaçtan geçmediği için
# dağıtım bedeli de ödenmez. Eve göre değişir, arayüzden değiştirilebilir (kabul).
OZ_TUKETIM_ORANI = 0.30

# Yıllık tüketimi bu sınıra ulaşan evler yukarıdaki destekli tarifeden çıkar, son kaynak
# tarifesine geçer. Dağıtım bedeli ve vergiler aynı kalır, yalnızca enerji bedeli değişir.
DESTEKLI_TARIFE_SINIRI_KWH = {2026: 4000, 2027: 3000}  # yıl: kWh/yıl

# Son kaynak tarifesinde kademe yok, enerji bedeli her ay piyasaya göre değişir:
# (PTF + YEKDEM) x 1,05; ama 2. kademe fiyatının altına inemez.
# Ay ay 2026 değerleri (TL/MWh): PTF = piyasa takas fiyatı, YEKDEM = yenilenebilir enerji payı
SON_KAYNAK_KATSAYISI = 1.05
PIYASA_FIYATLARI = [
    (2929.40, 274.89),  # Ocak
    (2141.92, 201.41),  # Şubat
    (1726.85, 460.88),  # Mart
    (1068.43, 574.54),  # Nisan
    (781.08, 602.51),   # Mayıs
    (1341.78, 580.99),  # Haziran
    (2762.11, 423.99),  # Temmuz
    (2979.77, 450.45),  # Ağustos
    (2821.80, 581.14),  # Eylül
    (3020.25, 526.39),  # Ekim
    (2952.10, 488.86),  # Kasım
]
aylik_fiyatlar = [max((ptf + yekdem) / 1000 * SON_KAYNAK_KATSAYISI, KADEME2_ENERJI)
                  for ptf, yekdem in PIYASA_FIYATLARI]
SON_KAYNAK_ENERJI = round(sum(aylik_fiyatlar) / len(aylik_fiyatlar), 4)  # ortalama, TL/kWh

KW_BASI_MALIYET_TL = 40000  # çatı GES kurulumu, KDV dahil yaklaşık TL/kW
PANEL_GUCU_W = 550          # tek panelin gücü
PANEL_ALANI_M2 = 2.6        # tek panelin kapladığı alan
KULLANILABILIR_ORAN = 0.7   # çatının ne kadarına panel konabilir (baca, gölge, kenar boşlukları)


def tarife_siniri(yil=None):
    """O yılın destekli tarife sınırı (kWh/yıl). Yeni yıl eklenmemişse son bilinen sınır."""
    yil = yil or date.today().year
    bilinen = [y for y in DESTEKLI_TARIFE_SINIRI_KWH if y <= yil]
    return DESTEKLI_TARIFE_SINIRI_KWH[max(bilinen, default=min(DESTEKLI_TARIFE_SINIRI_KWH))]


def fatura_hesapla(kwh, mahsup_kwh=0, son_kaynak=False):
    """Aylık vergiler dahil faturayı (TL) hesaplar.

    kwh: bedelinin tamamı ödenen tüketim
    mahsup_kwh: şebekeye verilip aynı ay geri alınan, yalnızca indirimli dağıtım bedeli ödenen kısım
    son_kaynak: True ise son kaynak tarifesi, False ise destekli kademeli tarife
    """
    if son_kaynak:
        enerji = SON_KAYNAK_ENERJI * kwh
    else:
        enerji = (KADEME1_ENERJI * min(kwh, KADEME_ESIGI_KWH)
                  + KADEME2_ENERJI * max(kwh - KADEME_ESIGI_KWH, 0))
    dagitim = DAGITIM_BEDELI * (kwh + MAHSUP_DAGITIM_ORANI * mahsup_kwh)
    return (enerji * (1 + BTV) + dagitim) * (1 + KDV)


def tuketim_bul(fatura_tl, son_kaynak=False):
    """fatura_hesapla'nın tersi (panelsiz ev): faturadan aylık tüketimi (kWh) bulur."""
    esik_faturasi = fatura_hesapla(KADEME_ESIGI_KWH)  # ilk 240 kWh'nin faturası
    if son_kaynak or fatura_tl <= esik_faturasi:  # tek fiyat var, bölmek yeterli
        return fatura_tl / fatura_hesapla(1, son_kaynak=son_kaynak)
    # Eşiğin üstündeki 1 kWh'nin vergiler dahil fiyatı
    kademe2_vergili = (KADEME2_ENERJI * (1 + BTV) + DAGITIM_BEDELI) * (1 + KDV)
    return KADEME_ESIGI_KWH + (fatura_tl - esik_faturasi) / kademe2_vergili


def panelli_fatura(tuketim, uretim, oz_tuketim_orani, son_kaynak=False):
    """Bir ayın panel kurulduktan sonraki faturası (TL)."""
    evde_tuketilen = min(uretim * oz_tuketim_orani, tuketim)  # sayaca uğramaz, bedeli yok
    sebekeden_cekilen = tuketim - evde_tuketilen
    sebekeye_verilen = uretim - evde_tuketilen
    mahsuplasan = min(sebekeden_cekilen, sebekeye_verilen)
    return fatura_hesapla(sebekeden_cekilen - mahsuplasan, mahsuplasan, son_kaynak)


def hesapla(enlem, boylam, aylik_fatura_tl, cati_alani_m2, kw_basi_maliyet=KW_BASI_MALIYET_TL,
            oz_tuketim_orani=OZ_TUKETIM_ORANI, son_kaynak=False):
    # 1) Faturadan tüketimi bul
    aylik_tuketim = tuketim_bul(aylik_fatura_tl, son_kaynak)
    yillik_tuketim = aylik_tuketim * 12

    # 2) Bu konumda 1 kW'lık sistem ne kadar üretiyor?
    uretim_1kw = uretim_getir(enlem, boylam)

    # 3) Tüketimi karşılamak için kaç panel gerekir, çatıya kaç panel sığar?
    gereken_kw = yillik_tuketim / uretim_1kw["yillik"]
    gereken_panel = math.ceil(gereken_kw * 1000 / PANEL_GUCU_W)
    sigan_panel = math.floor(cati_alani_m2 * KULLANILABILIR_ORAN / PANEL_ALANI_M2)
    panel_sayisi = min(gereken_panel, sigan_panel)
    kurulu_guc = panel_sayisi * PANEL_GUCU_W / 1000

    # 4) Sistemin aylık üretimi (1 kW değerini kurulu güçle çarp)
    aylik_uretim = [round(kwh * kurulu_guc) for kwh in uretim_1kw["aylik"]]

    # 5) Tasarruf: meskenlerde mahsuplaşma aylık yapılır. Tüketimden üretim düşülür, kalan
    #    kısmın bedeli tam ödenir; şebekeye verilip geri alınan kısmın dağıtım bedelinin
    #    yarısı ödenir. Fazla üretim hesaba katılmaz (temkinli hesap). Destekli tarifede
    #    üretim önce pahalı 2. kademeden düşer, faturası yüksek olan daha çok tasarruf eder.
    panelsiz = fatura_hesapla(aylik_tuketim, son_kaynak=son_kaynak)
    aylik_tasarruf = [
        panelsiz - panelli_fatura(aylik_tuketim, uretim, oz_tuketim_orani, son_kaynak)
        for uretim in aylik_uretim
    ]
    yillik_tasarruf = sum(aylik_tasarruf)

    # 6) Maliyet ve geri ödeme
    maliyet = kurulu_guc * kw_basi_maliyet
    geri_odeme_yil = maliyet / yillik_tasarruf if yillik_tasarruf > 0 else None

    return {
        "son_kaynak": son_kaynak,
        "aylik_tuketim": round(aylik_tuketim),
        "yillik_tuketim": round(yillik_tuketim),
        "panel_sayisi": panel_sayisi,
        "cati_yetersiz": sigan_panel < gereken_panel,
        "kurulu_guc": kurulu_guc,
        "aylik_uretim": aylik_uretim,
        "yillik_uretim": sum(aylik_uretim),
        "maliyet": round(maliyet),
        "yillik_tasarruf": round(yillik_tasarruf),
        "geri_odeme_yil": round(geri_odeme_yil, 1) if geri_odeme_yil else None,
    }


if __name__ == "__main__":
    # Deneme: Ankara, aylık 1500 TL fatura, 40 m² çatı
    s = hesapla(39.93, 32.85, aylik_fatura_tl=1500, cati_alani_m2=40)

    print(f"Aylık tüketim:   {s['aylik_tuketim']} kWh  (yıllık {s['yillik_tuketim']} kWh)")
    print(f"Sistem:          {s['panel_sayisi']} panel x {PANEL_GUCU_W} W = {s['kurulu_guc']} kW")
    if s["cati_yetersiz"]:
        print("                 (çatı tüketimin tamamını karşılamaya yetmiyor)")
    print(f"Yıllık üretim:   {s['yillik_uretim']} kWh")
    print(f"Kurulum maliyeti: {s['maliyet']:,} TL")
    print(f"Yıllık tasarruf: {s['yillik_tasarruf']:,} TL")
    print(f"Geri ödeme:      {s['geri_odeme_yil']} yıl")
    print("\nAy        Üretim  Tüketim")
    for ad, uretim in zip(AY_ADLARI, s["aylik_uretim"]):
        print(f"  {ad:<8} {uretim:>5}  {s['aylik_tuketim']:>5}")
