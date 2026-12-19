# Uygulamayı internette yayınlama rehberi

Sonunda herkesin açabileceği bir link olacak, örneğin `https://klips-fabrikasi.streamlit.app`.
Toplam süre yaklaşık 15 dakika. Hiç kod yazmayacaksın, sadece dosya yükleyip butonlara basacaksın.

## Hazırlık

`streamlit_app.zip` dosyasını bilgisayarına indir ve çift tıklayarak aç. İçinde şunlar var:

- `app.py`: uygulamanın kodu
- `requirements.txt`: uygulamanın ihtiyaç duyduğu Python kütüphanelerinin listesi
- `veri` klasörü: 3 veri dosyası (tartım ölçümleri, vardiya kayıtları, AI4I verisi)

## Adım 1: GitHub hesabı aç (5 dk)

GitHub, kod dosyalarının internette saklandığı ücretsiz bir site.

1. https://github.com adresine git ve **Sign up**'a bas.
2. E-posta, şifre ve bir kullanıcı adı gir, e-postana gelen kodu yaz.

## Adım 2: Dosyaları GitHub'a yükle (5 dk)

1. GitHub'da sağ üstteki **+** işaretine, sonra **New repository**'ye bas. Repository, bir proje klasörü demek.
2. **Repository name** kutusuna `klips-fabrikasi` yaz.
3. **Public** seçili kalsın. Streamlit'in ücretsiz sürümü herkese açık klasörle çalışıyor.
4. En alttaki **Create repository**'ye bas.
5. Açılan sayfada **uploading an existing file** bağlantısına tıkla.
6. Zip'ten çıkan klasörün **içindeki** şeyleri (`app.py`, `requirements.txt` ve `veri` klasörü) sayfaya sürükleyip bırak.
7. Yükleme bitince en alttaki yeşil **Commit changes** butonuna bas.

Kontrol: Klasör sayfasında `app.py`, `requirements.txt` ve `veri` görünmeli. `veri` klasörünün içinde de 3 dosya olmalı.

## Adım 3: Streamlit'te yayınla (5 dk)

1. https://share.streamlit.io adresine git ve **Continue with GitHub**'a bas. GitHub erişim izni sorarsa onay ver.
2. Sağ üstteki **Create app**'e, ardından **Deploy a public app from GitHub**'a bas.
3. Kutuları şöyle doldur:
   - **Repository:** `kullanıcı-adın/klips-fabrikasi`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL:** istediğin bir ad, örneğin `klips-fabrikasi`
4. **Deploy**'a bas. İlk kurulum 2–5 dakika sürer. Sağ altta akan yazılar normaldir.
5. Uygulama açılınca adres çubuğundaki link senin linkin. Grup arkadaşlarına ve hocaya bunu gönderebilirsin.

## Bilmen gerekenler

- **İlk açılış yavaş olabilir.** "CNC arıza riski" sayfası ilk açılışta modeli eğitir, bu yaklaşık 15 saniye sürer.
- **Uygulama uyuyabilir.** Birkaç gün kimse açmazsa Streamlit uygulamayı uyutur. Linki açınca çıkan "Yes, get this app back up" butonuna bas, 1 dakikada uyanır. Sunumdan 10 dakika önce linki bir kez açman yeterli.
- **Girilen veriler kalıcı değil.** Her ziyaretçi kendi gösterimini görür, sayfa yenilenince baştan başlar. Prototip için bu yeterli. Gerçek sistemde bir veritabanı olurdu.
- **Bir şeyi değiştirmek istersen** GitHub'da dosyayı aç, kalem simgesine bas, değiştir ve **Commit changes**'e bas. Streamlit uygulamayı kendiliğinden günceller.

## Kendi bilgisayarında çalıştırmak (isteğe bağlı)

Bilgisayarında Python kuruluysa, zip'ten çıkan klasörde bir terminal aç ve şunları yaz:

```
pip install -r requirements.txt
streamlit run app.py
```

Tarayıcıda `http://localhost:8501` kendiliğinden açılır.

## Sorun çıkarsa

- **"ModuleNotFoundError"**: `requirements.txt` dosyası yüklenmemiş. Adım 2'yi tekrar kontrol et.
- **"FileNotFoundError: veri/..."**: `veri` klasörü ya eksik ya da içindeki dosyalar yanlış yere yüklenmiş. Dosyalar `veri` klasörünün içinde olmalı.
- **Başka bir hata**: Ekranın görüntüsünü al ve gönder, birlikte çözeriz.
