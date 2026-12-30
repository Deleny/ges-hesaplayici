# GES fizibilite hesaplayıcının web arayüzü.
# Çalıştırmak için: .\venv\Scripts\streamlit.exe run app.py
import altair as alt
import folium
import pandas as pd
import requests
import streamlit as st
from streamlit_folium import st_folium

from hesap import (DAGITIM_BEDELI, KW_BASI_MALIYET_TL, MAHSUP_DAGITIM_ORANI, OZ_TUKETIM_ORANI,
                   PANEL_GUCU_W, hesapla)
from iller import IL_MERKEZLERI
from rapor import pdf_olustur, tarife_metni, tarife_notu, tl, virgul

# Grafikte kısa ay adları (telefonda uzun adlar kesiliyor)
KISA_AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz",
              "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]

# Renkler .streamlit/config.toml'daki temayla aynı
GUNES_SARISI = "#E3A008"
HUCRE_MAVISI = "#1E3F66"
GRI = "#A3ADB8"

# Formdaki tarife seçenekleri
DESTEKLI = "Destekli tarife (kademeli)"
SON_KAYNAK = "Son kaynak tarifesi (SKTT)"

# Aynı girdilerle tekrar hesaplanırsa PVGIS'e yeniden istek atılmasın
hesapla_onbellekli = st.cache_data(hesapla)


def il_secildi():
    """Listeden il seçilince konum il merkezi olur, seçim silinince konum da silinir."""
    st.session_state.konum = IL_MERKEZLERI.get(st.session_state.il)


def haritaya_tiklandi():
    """Haritaya tıklanınca konum o nokta olur, il listesindeki seçim kalkar."""
    tiklanan = st.session_state.harita.get("last_clicked")
    if tiklanan:
        st.session_state.konum = (round(tiklanan["lat"], 4), round(tiklanan["lng"], 4))
        st.session_state.il = None


st.set_page_config(page_title="Çatı GES Hesaplayıcı")
# Streamlit'in sayfa üstündeki büyük boşluğunu küçült, soluk yazılarını okunur koyuluğa getir
st.html("""<style>
[data-testid='stMainBlockContainer'] { padding-top: 2.5rem; }
[data-testid='stCaptionContainer'] { color: #4A5561; opacity: 1; }
</style>""")
st.title("Çatı GES hesaplayıcı")
st.write("Listeden ilinizi seçin ya da haritada çatınızın yerine tıklayın, sonra aylık "
         "faturanızı girin. Kaç panel gerektiğini, kurulum maliyetini ve sistemin kendini kaç "
         "yılda ödeyeceğini görün.")

# --- Konum: il listesinden ya da haritaya tıklanarak seçilir ---
if "konum" not in st.session_state:
    st.session_state.konum = None

st.selectbox("İl", list(IL_MERKEZLERI), index=None, placeholder="İl seçin", key="il",
             on_change=il_secildi)

# Fare tekerleği haritayı değil sayfayı kaydırsın; yakınlaştırma +/- tuşlarıyla
harita = folium.Map(location=[39.0, 35.0], zoom_start=6, tiles="OpenStreetMap",
                    scroll_wheel_zoom=False)

# İşaretçi ayrı bir katmanda: böylece tıklayınca harita baştan yüklenmez, yakınlaştırma korunur
isaret_katmani = folium.FeatureGroup(name="Seçilen konum")
if st.session_state.konum:
    folium.CircleMarker(
        location=st.session_state.konum,
        radius=9,
        color=HUCRE_MAVISI,
        weight=3,
        fill=True,
        fill_color=GUNES_SARISI,
        fill_opacity=1,
    ).add_to(isaret_katmani)

# Listeden il seçildiyse harita o ile kaysın
il_secili = st.session_state.il is not None

st_folium(
    harita,
    key="harita",
    center=st.session_state.konum if il_secili else None,
    zoom=8 if il_secili else None,
    height=320,
    use_container_width=True,
    feature_group_to_add=isaret_katmani,
    returned_objects=["last_clicked"],  # sadece tıklamada sayfa yenilensin
    on_change=haritaya_tiklandi,
)

# --- Girdiler ---
with st.form("girdiler"):
    tarife = st.radio(
        "Faturanızdaki tarife", [DESTEKLI, SON_KAYNAK], horizontal=True,
        help="Yıllık tüketimi yüksek evler son kaynak tarifesine geçer; faturada genelde "
             "\"SKTT\" ya da \"yüksek tüketimli\" yazar. Bunlar yoksa destekli tarifeyi seçin.",
    )
    # İki satır: telefonda alanlar bu sırayla alt alta gelir
    sol, sag = st.columns(2)
    alt_sol, alt_sag = st.columns(2)
    fatura = sol.number_input("Aylık elektrik faturası (TL)", min_value=100, value=1500, step=100)
    cati = sag.number_input("Çatı alanı (m²)", min_value=5, value=40, step=5)
    kw_fiyat = alt_sol.number_input(
        "Kurulum fiyatı (TL/kW)", min_value=1000, value=KW_BASI_MALIYET_TL, step=1000,
        help="Varsayılan değer yaklaşık piyasa fiyatıdır. Elinizde teklif varsa onun kW başı "
             "fiyatını girin.",
    )
    oz_tuketim_yuzde = alt_sag.number_input(
        "Üretildiği anda kullanılan (%)", min_value=0, max_value=100,
        value=round(OZ_TUKETIM_ORANI * 100), step=5,
        help="Panellerin ürettiği elektriğin ne kadarı o anda evde harcanıyor? Gündüz evde "
             "olunan evlerde yüksek, boş evlerde düşüktür. Kalanı şebekeye verilip geri alınır "
             "ve o kısım için dağıtım bedelinin yarısı ödenir.",
    )

    # Tuş pasifken nedeni hemen üstünde yazsın
    if st.session_state.konum:
        enlem, boylam = st.session_state.konum
        konum_metni = virgul(f"{enlem}° K, {boylam}° D")
        if il_secili:
            konum_metni = f"{st.session_state.il} il merkezi ({konum_metni})"
        st.caption(f"Seçilen konum: {konum_metni}")
    else:
        st.caption("Hesaplamak için listeden ilinizi seçin ya da haritaya tıklayın.")

    hesapla_tusu = st.form_submit_button(
        "Hesapla", type="primary", disabled=st.session_state.konum is None
    )

if hesapla_tusu:
    try:
        with st.spinner("PVGIS'ten güneş verisi alınıyor..."):
            s = hesapla_onbellekli(enlem, boylam, fatura, cati, kw_fiyat,
                                   oz_tuketim_yuzde / 100, tarife == SON_KAYNAK)
    except (requests.ConnectionError, requests.Timeout):
        st.error("Güneş verisini veren PVGIS servisine bağlanılamadı. İnternet bağlantınızı "
                 "kontrol edip tekrar deneyin.")
        st.stop()
    except requests.RequestException as hata:
        # PVGIS, verisi olmayan noktalara (deniz gibi) 400 koduyla cevap verir. Bunun dışındaki
        # her cevap (hata kodu ya da veri yerine gelen bakım sayfası) servisin çalışmadığını gösterir
        if hata.response is not None and hata.response.status_code == 400:
            st.error("Bu nokta için güneş verisi yok. Nokta denizin üstünde kalmış olabilir; "
                     "karada bir yer seçin.")
        else:
            st.error("Güneş verisini veren PVGIS servisi şu anda çalışmıyor. Sorun girdiğiniz "
                     "bilgilerde değil; daha sonra tekrar deneyin.")
        st.stop()

    if s["panel_sayisi"] == 0:
        st.error("Bu çatıya hiç panel sığmıyor. Çatı alanını büyütüp tekrar deneyin.")
        st.stop()

    st.subheader("Sonuç")
    # 2x2 düzen: dört sütunda büyük TL rakamları sığmıyor
    k1, k2 = st.columns(2)
    k3, k4 = st.columns(2)
    k1.metric("Geri ödeme süresi", f"{s['geri_odeme_yil']} yıl".replace(".", ","))
    k2.metric("Kurulum maliyeti", tl(s["maliyet"]))
    k3.metric("Yıllık tasarruf", tl(s["yillik_tasarruf"]))
    k4.metric(f"Sistem gücü ({s['panel_sayisi']} panel)", f"{s['kurulu_guc']} kW".replace(".", ","))

    if s["cati_yetersiz"]:
        st.warning("Çatı alanı tüketiminizin tamamını karşılamaya yetmiyor. "
                   "Hesap, çatıya sığan en fazla panel sayısıyla yapıldı.")
    if tarife_notu(s):
        st.info(tarife_notu(s))

    # on_click="ignore": indirince sayfa yenilenmesin, sonuçlar ekranda kalsın
    st.download_button(
        "PDF rapor indir",
        data=pdf_olustur(konum_metni, tarife, fatura, cati, kw_fiyat, oz_tuketim_yuzde, s),
        file_name="ges-fizibilite-raporu.pdf",
        mime="application/pdf",
        on_click="ignore",
    )

    st.subheader("Aylık üretim ve tüketim (kWh)")
    # Grafik için her satır bir ay + seri (Tüketim / Üretim) olacak şekilde düzenle
    tablo = pd.DataFrame({
        "Ay": KISA_AYLAR * 2,
        "Seri": ["Tüketim"] * 12 + ["Üretim"] * 12,
        "kWh": [s["aylik_tuketim"]] * 12 + s["aylik_uretim"],
    })
    grafik = alt.Chart(tablo).mark_bar().encode(
        x=alt.X("Ay:N", sort=KISA_AYLAR, title=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("Seri:N", sort=["Tüketim", "Üretim"]),
        y=alt.Y("kWh:Q", title=None, scale=alt.Scale(domainMin=0)),  # eksen sıfırdan başlasın
        color=alt.Color("Seri:N", title=None, legend=alt.Legend(orient="bottom"),
                        scale=alt.Scale(domain=["Tüketim", "Üretim"], range=[GRI, GUNES_SARISI])),
        tooltip=["Ay", "Seri", "kWh"],
    )
    st.altair_chart(grafik, use_container_width=True)

    st.caption(
        f"Kullanılan tarife: {tarife_metni(s)}, dağıtım bedeli {virgul(DAGITIM_BEDELI)} TL (kWh "
        "başına, vergisiz; BTV enerji bedeline, KDV toplama eklendi). Üretimin "
        f"%{oz_tuketim_yuzde} kadarının üretildiği anda evde tüketildiğini kabul ettik; şebekeye "
        f"verilip geri alınan kısmın dağıtım bedelini %{(1 - MAHSUP_DAGITIM_ORANI) * 100:.0f} "
        "indirimli saydık. Kurulumu "
        f"{tl(kw_fiyat)}/kW, paneli {PANEL_GUCU_W} W aldık. Mahsuplaşma her ay ayrı "
        "yapıldığı için tüketiminizi aşan üretimi tasarrufa saymadık. Güneş verisi PVGIS'ten."
    )
