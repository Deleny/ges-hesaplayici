# Çatı GES Hesaplayıcı

Bir çatıya kurulacak güneş enerjisi sisteminin (GES) ön fizibilitesini çıkaran web uygulaması.
Haritadan konumu seçip aylık elektrik faturasını ve çatı alanını giriyorsunuz; uygulama
kaç panel gerektiğini, kurulum maliyetini, yıllık tasarrufu ve geri ödeme süresini hesaplıyor.
Sonucu PDF rapor olarak da indirebiliyorsunuz.

## Nasıl hesaplıyor

1. **Tüketim:** Faturayı EPDK mesken kademeli tarifesine göre tersine çevirip aylık tüketimi (kWh) bulur.
2. **Güneş verisi:** Seçilen konum için PVGIS'ten 1 kW'lık sistemin aylık üretimini alır.
   Panel eğimi ve yönü en verimli değerlere göre PVGIS tarafından seçilir.
3. **Sistem boyutu:** Yıllık tüketimi karşılayacak panel sayısını bulur, çatıya sığan panel
   sayısıyla sınırlar (çatının %70'i kullanılabilir kabul edilir).
4. **Tasarruf:** Meskenlerde mahsuplaşma aylık yapıldığı için her ay "panelsiz fatura - panelli
   fatura" farkını hesaplar. Üretildiği anda evde tüketilen elektriğin bütün bedeli silinir.
   Şebekeye verilip aynı ay geri alınan elektriğin enerji bedeli silinir, dağıtım bedelinin yarısı
   ödenir. Tüketimi aşan üretim tasarrufa sayılmaz.
5. **Geri ödeme:** Kurulum maliyetini yıllık tasarrufa böler.

## Veri kaynakları

| Veri | Kaynak |
|---|---|
| Aylık güneş üretimi | [PVGIS](https://re.jrc.ec.europa.eu/pvg_tools/) (Avrupa Komisyonu Ortak Araştırma Merkezi), ücretsiz API |
| Elektrik tarifesi | EPDK mesken kademeli tarifesi, 4 Nisan 2026'dan beri geçerli |
| Mahsuplaşmada %50 dağıtım indirimi | [Enerji Bakanlığı'nın 7/45003 sayılı önergeye cevabı](https://cdn.tbmm.gov.tr/KKBSPublicFile/D28/Y4/T7/WebOnergeMetni/f6f9dbdd-bb00-48b5-a939-df2da81b4d1a.pdf), 21 Eylül 2026 |
| Üretildiği anda kullanılan pay | [Fraunhofer ISE](https://www.ise.fraunhofer.de/de/publikationen/studien/aktuelle-fakten-zur-photovoltaik-in-deutschland.html): evlerde %20-40; ortası alındı |
| Harita | OpenStreetMap |

## Varsayımlar

Değerler `hesap.py` dosyasının en üstünde durur, güncellemek için oradan değiştirilir.

| Değer | Varsayılan |
|---|---|
| Kademe eşiği | Aylık 240 kWh |
| Enerji bedeli, kademe 1 / kademe 2 | 0,4941 / 1,8958 TL/kWh (vergisiz) |
| Dağıtım bedeli | 2,4249 TL/kWh (vergisiz) |
| Vergiler | BTV %5 (yalnızca enerji bedeline), KDV %10 (toplama) |
| Mahsuplaşan elektrikte ödenen dağıtım bedeli | %50 (üretim ve tüketim aynı sayaçtaysa) |
| Destekli tarife sınırı | 2026'da 4.000, 2027'de 3.000 kWh/yıl (aşılırsa sonuç yaklaşıktır, uyarı gösterilir) |
| Üretildiği anda evde kullanılan pay | Üretimin %30'u (arayüzden değiştirilebilir) |
| Kurulum fiyatı | 40.000 TL/kW (arayüzden değiştirilebilir) |
| Panel | 550 W, 2,6 m² |
| Sistem kayıpları | %14 |

Sonuçlar ön fizibilite içindir; kesin teklif için yerinde keşif gerekir.

## Çalıştırma

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\streamlit.exe run app.py
```

Uygulama tarayıcıda `http://localhost:8501` adresinde açılır.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `pvgis.py` | PVGIS'e istek atıp aylık üretimi çeker |
| `hesap.py` | Tarife, sistem boyutu, tasarruf ve geri ödeme hesabı |
| `rapor.py` | Sonucu PDF rapora çevirir |
| `app.py` | Streamlit arayüzü: harita, form, sonuç kartları, grafik |
| `.streamlit/config.toml` | Renk ve yazı tipi ayarları |
| `fonts/` | PDF'te Türkçe karakterler için Barlow yazı tipi (SIL Open Font License) |
