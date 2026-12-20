"""
Klips Fabrikası · Dijital üretim sistemi (IE4038 proje prototipi)

Çalıştırmak için:  pip install -r requirements.txt   sonra   streamlit run app.py

Dört sayfa:
  1) Kalite kontrol (uzman sistem)  -> operatör 5 tartım girer, K1-K6 kuralları anında çalışır
  2) Vardiya kaydı                  -> kağıt formun yerini alan giriş, OEE anında hesaplanır
  3) Yönetim paneli                 -> OEE, duruş nedenleri, açık uyarılar
  4) CNC arıza riski                -> bakım sorumlusu sensör değerlerini girer, MLP arıza olasılığını verir

Sistem hiçbir kararı kendisi uygulamaz: her öneriyi bir insan Onayla / Gözlemle / Reddet ile karara bağlar.
"""
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

KLASOR = Path(__file__).parent / "veri"

st.set_page_config(page_title="Klips Fabrikası · Dijital üretim", layout="wide")

# ---------------------------------------------------------------------------
# 1) BİLGİ TABANI: kontrol limitleri ve K1-K6 kuralları
#    Limitler her makine için kendi ilk 12 grubundan hesaplanır (Adım 2'deki yöntem, X-bar ve R grafiği).
#    Enjeksiyon-1 için sonuç: CL 12,0034  UCL 12,0829  LCL 11,9239  R-UCL 0,2914 (Adım 2 ile aynı).
# ---------------------------------------------------------------------------
A2, D4, D2 = 0.577, 2.114, 2.326               # n = 5 için kontrol grafiği katsayıları
UTL, LTL = 12.30, 11.70                        # müşteri toleransı (g)
CPK_SINIR = 1.33

# İnceleme maddesi 10: kurallar ve öneriler aynı; kontrol ederken ipucu olsun diye enjeksiyona özgü ek nedenler.
EK_NEDEN = {
    "K1_ust": "Çapak: kalıp tam kapanmıyor, fazla plastik taşıyor (ani yüksek ağırlık)",
    "K1_alt": "Eksik dolum (kısa basma): kalıp tam dolmuyor (ani düşük ağırlık)",
    "K2": "Soğutma suyu az geliyor",
    "K3": "Soğutma suyu az geliyor",
    "K4": "Malzemede nem: kurutma fırını yetersiz",
}

KURALLAR = {
    "K1": dict(ad="Kontrol limiti aşıldı", neden="Ani bir değişiklik: yeni hammadde partisi veya ölçüm hatası",
               oneri="Parçaları yeniden tart, hammadde partisini kontrol et; gerekirse hattı durdur", rol="Kalite sorumlusu"),
    "K2": dict(ad="7 grup aynı tarafta", neden="Kalıcı bir değişiklik: kalıp sıcaklığı değişti",
               oneri="Kalıp sıcaklığını kontrol et ve ayarla", rol="Operatör"),
    "K3": dict(ad="6 grup sürekli artış veya azalış", neden="Yavaş ilerleyen değişiklik: kalıp giderek ısınıyor",
               oneri="Kalıp sıcaklığını izlemeye al", rol="Operatör"),
    "K4": dict(ad="Dağılım arttı", neden="Düzensizlik: malzeme beslemesi düzensiz",
               oneri="Malzeme beslemesini kontrol et", rol="Operatör"),
    "K5": dict(ad="Erken uyarı (2σ)", neden="K1 veya K2'deki sorunun başlangıcı",
               oneri="Sonraki ölçümü beklemeden yap", rol="Operatör"),
    "K6": dict(ad="Süreç yetersiz (Cpk)", neden="Kayma uzun süredir düzeltilmedi",
               oneri="Süreç iyileştirme çalışması başlat", rol="Kalite sorumlusu"),
}


def virgul(x, basamak=2):
    """Ondalık sayıyı Türkçe biçimde (virgülle) yazar: 1.28 -> 1,28"""
    return f"{x:.{basamak}f}".replace(".", ",")


def g3(x):
    """Sayıyı Türkçe biçimde 3 basamakla yazar: 12.062 -> 12,062"""
    return f"{x:.3f}".replace(".", ",")


# ---------------------------------------------------------------------------
# 2) ÇIKARIM MOTORU: ileri zincirleme. Yeni grup gelince kurallar sırayla denenir.
#    Öncelik sırası K1 > K2 > K3 > K4 > K5 (listede ilk çıkan en ciddisidir).
# ---------------------------------------------------------------------------
def limitler(gruplar):
    """İlk 12 gruptan kontrol limitlerini hesaplar."""
    ort = [float(np.mean(g)) for g in gruplar[:12]]
    rbar = float(np.mean([max(g) - min(g) for g in gruplar[:12]]))
    cl = float(np.mean(ort))
    return dict(CL=cl, UCL=cl + A2 * rbar, LCL=cl - A2 * rbar, R_UCL=D4 * rbar,
                U2=cl + 2 / 3 * A2 * rbar, L2=cl - 2 / 3 * A2 * rbar, SIGMA=rbar / D2)


def cikarim(gruplar, L):
    CL, UCL, LCL, R_UCL, U2, L2, SIGMA = (L[k] for k in ("CL", "UCL", "LCL", "R_UCL", "U2", "L2", "SIGMA"))
    ort = [float(np.mean(g)) for g in gruplar]
    acik = [max(g) - min(g) for g in gruplar]
    n, x, sonuc = len(ort), ort[-1], []

    if x > UCL or x < LCL:
        sinir = f"UCL {g3(UCL)}" if x > UCL else f"LCL {g3(LCL)}"
        sonuc.append(("K1", f"Grup {n} ortalaması {g3(x)} g, kontrol limitinin ({sinir} g) dışında."))
    if n >= 7:
        s = ort[-7:]
        if all(v > CL for v in s) or all(v < CL for v in s):
            yon = "üstünde" if s[0] > CL else "altında"
            sonuc.append(("K2", f"Son 7 grubun ({n-6}–{n}) hepsi merkez çizgisinin ({g3(CL)} g) {yon}."))
    if n >= 6:
        s = ort[-6:]
        art = all(s[i] > s[i - 1] for i in range(1, 6))
        aza = all(s[i] < s[i - 1] for i in range(1, 6))
        if art or aza:
            sonuc.append(("K3", f"Son 6 grup sürekli {'artıyor' if art else 'azalıyor'}."))
    if acik[-1] > R_UCL:
        sonuc.append(("K4", f"Grubun açıklığı {g3(acik[-1])} g, R limitini ({g3(R_UCL)} g) aşıyor."))
    if n >= 3:
        s = ort[-3:]
        ust, alt = sum(v > U2 for v in s), sum(v < L2 for v in s)
        if ust >= 2 or alt >= 2:
            sinir = f"üst sınırının ({g3(U2)} g) üstünde" if ust >= 2 else f"alt sınırının ({g3(L2)} g) altında"
            liste = ", ".join(f"grup {n-2+i} = {g3(v)}" for i, v in enumerate(s))
            sonuc.append(("K5", f"Son 3 grubun {max(ust, alt)}{dict([(2, "'si"), (3, "'ü")])[max(ust, alt)]} 2σ {sinir}: {liste}."))

    son8 = ort[-8:]
    mu = float(np.mean(son8))
    cpk = min(UTL - mu, mu - LTL) / (3 * SIGMA)
    return sonuc, cpk, x, acik[-1]


# ---------------------------------------------------------------------------
# 3) VERİ ve OTURUM DURUMU
# ---------------------------------------------------------------------------
MAKINE_DOSYA = {"Enjeksiyon-1": "spc_olcumler.csv",            # Adım 1: kayma (g14) ve sıçrama (g23) içerir
                "Enjeksiyon-2": "spc_olcumler_enjeksiyon2.csv",  # kontrol altında, sorunsuz çalışan makine
                "Enjeksiyon-3": "spc_olcumler_enjeksiyon3.csv"}  # nem (g22, K4) ve yavaş ısınma (g20-25, K3)


@st.cache_data
def spc_verisi(makine):
    df = pd.read_csv(KLASOR / MAKINE_DOSYA[makine])
    return [row[["o1", "o2", "o3", "o4", "o5"]].tolist() for _, row in df.iterrows()], df["saat"].tolist()


@st.cache_data
def vardiya_verisi(dosya="vardiya_kayitlari.csv"):
    """Varsayılan: dönüşüm sonrası (bugün) kayıtlar. Dönüşüm öncesi (kağıt dönemi, Adım 1) ayrı dosyada."""
    v = pd.read_csv(KLASOR / dosya)
    calisma = v.planlanan - v.durus
    v["A"] = calisma / v.planlanan
    v["P"] = v.uretilen / (v.ideal_hiz * calisma)
    v["Q"] = (v.uretilen - v.hatali) / v.uretilen
    v["OEE"] = v.A * v.P * v.Q
    return v


def yolculuk_grafigi(oee_once, oee_bugun):
    """Dönüşüm yolculuğu: Rapor 5'teki yol haritasının aşama sonlarında OEE. Ara değerler hedef senaryodur."""
    ay = [0, 4, 12, 18]
    oee = [oee_once * 100, 66, 74, oee_bugun * 100]
    etiket = ["Başlangıç (ay 0)<br>kağıt formlar", "Aşama 1 bitti (ay 4)<br>dijital veri",
              "Aşama 2 bitti (ay 12)<br>kalite uzman sistemi", "<b>Aşama 3 · BUGÜN (ay 18)</b><br>arıza riski tahmini"]
    fig = go.Figure()
    fig.add_hline(y=85, line_dash="dash", line_color="#e8251a", line_width=1.5,
                  annotation_text="hedef %85", annotation_position="top right", annotation_font_color="#e8251a")
    fig.add_trace(go.Scatter(x=ay, y=oee, mode="lines+markers+text", line=dict(color="#262730", width=2.5),
                             marker=dict(color=["#9aa0a6"] * 3 + ["#1f9d55"], size=[14, 14, 14, 24],
                                         line=dict(color="white", width=2)),
                             text=[f"<b>%{v:.0f}</b>" for v in oee], textposition="top center",
                             textfont=dict(size=15, color=["#262730"] * 3 + ["#1f9d55"]),
                             hovertemplate="Ay %{x}: OEE %{y:.0f}<extra></extra>"))
    fig.update_layout(separators=",.", height=300, margin=dict(l=40, r=30, t=20, b=70), showlegend=False, plot_bgcolor="white",
                      xaxis=dict(tickvals=ay, ticktext=etiket, range=[-1.5, 19.5], showgrid=False),
                      yaxis=dict(range=[55, 90], ticksuffix="", tickprefix="%", gridcolor="#eee"))
    return fig


SAATLER = spc_verisi("Enjeksiyon-1")[1]


def ornek():
    return spc_verisi(st.session_state.get("makine", "Enjeksiyon-1"))[0]


def lim():
    return limitler(ornek())
BASLANGIC = 19          # ilk 19 grup geçmiş veri olarak yüklü; operatör 20. grubu (saat 03:00) girer


def saat_of(g):
    return SAATLER[g - 1] if g <= len(SAATLER) else f"{(7 + g) % 24:02d}:00"


def ornek_olcum(g):
    """Grup g için örnek 5 tartım. İlk 25 grup veri dosyasından gelir. Dosya bitince aynı makinenin
    kontrol altındaki hâline (merkez çizgisi ve kendi dağılımı) uygun yeni tartımlar üretilir."""
    if g <= len(ornek()):
        return ornek()[g - 1]
    L = lim()
    rng = np.random.default_rng(1000 * (1 + list(MAKINE_DOSYA).index(st.session_state.makine)) + g)
    return [round(float(v), 3) for v in rng.normal(L["CL"], L["SIGMA"], 5)]


def ornegi_doldur():
    st.session_state.giris_hatasi = None
    g = len(st.session_state.gruplar) + 1
    for i, v in enumerate(ornek_olcum(g)):
        st.session_state[f"w{i}"] = v


def sifirla():
    for k in list(st.session_state.keys()):
        del st.session_state[k]


def makine_durumu(makine):
    return dict(gruplar=[list(g) for g in spc_verisi(makine)[0][:BASLANGIC]], kayit=[], son=None)


def makine_degisti():
    """Her makinenin ölçümleri, karar kaydı ve son sonucu ayrı saklanır."""
    st.session_state.makineler[st.session_state.aktif] = {k: st.session_state[k] for k in ("gruplar", "kayit", "son")}
    st.session_state.aktif = st.session_state.makine
    for k, v in st.session_state.makineler[st.session_state.makine].items():
        st.session_state[k] = v
    ornegi_doldur()


if "gruplar" not in st.session_state:
    st.session_state.makine = "Enjeksiyon-1"
    st.session_state.aktif = "Enjeksiyon-1"
    st.session_state.makineler = {m: makine_durumu(m) for m in MAKINE_DOSYA}
    for k, v in st.session_state.makineler["Enjeksiyon-1"].items():
        st.session_state[k] = v          # gruplar, kayit (karar kaydı), son (son grubun sonucu)
    st.session_state.vardiyalar = []
    st.session_state.risk = None
    st.session_state.risk_kayit = []
    ornegi_doldur()


# ---------------------------------------------------------------------------
# 4) KENAR ÇUBUĞU: rol seçimi ve dönüşüm durumu
# ---------------------------------------------------------------------------
def kenar():
    with st.sidebar:
        st.selectbox("Giriş yapan rol", ["Operatör", "Kalite sorumlusu", "Bakım sorumlusu", "Yönetici"], key="rol")
        st.selectbox("Makine", list(MAKINE_DOSYA), key="makine", on_change=makine_degisti,
                     help="Kontrol grafiği ve limitler bu makinenin verisinden hesaplanır.")
        st.success("**Dijital dönüşüm tamamlandı**")
        st.markdown("Aşama 1: kağıttan dijital veriye  \nAşama 2: kalite uzman sistemi  \nAşama 3: arıza riski tahmini")
        st.divider()
        st.button("Sıfırla", on_click=sifirla, width="stretch")
        st.caption("Veriler sentetiktir (Adım 1). Arıza modeli AI4I 2020 verisiyle eğitildi (Adım 3).")


# ---------------------------------------------------------------------------
# SAYFA 1: KALİTE KONTROL (UZMAN SİSTEM)
# ---------------------------------------------------------------------------
MANTIKLI = (11.0, 13.0)   # bir klipsin olabileceği ağırlık aralığı (g); dışındaki değer yazım hatasıdır


def kural_calistir():
    ham = [st.session_state[f"w{i}"] for i in range(5)]
    bos = [i + 1 for i, v in enumerate(ham) if v is None]
    if bos:
        st.session_state.giris_hatasi = ("bos", bos)
        return                # kurallar çalışmaz, grup kaydedilmez
    w = [float(v) for v in ham]
    hatali = [i + 1 for i, v in enumerate(w) if not MANTIKLI[0] <= v <= MANTIKLI[1]]
    if hatali:
        st.session_state.giris_hatasi = ("hatali", hatali)
        return
    st.session_state.gruplar.append(w)
    g = len(st.session_state.gruplar)
    sonuc, cpk, x, r = cikarim(st.session_state.gruplar, lim())
    k6 = cpk < CPK_SINIR and g >= 8       # K6 öncelik sırasının dışında: son 8 saate bakar, ayrı gösterilir
    st.session_state.son = dict(g=g, sonuc=sonuc, cpk=cpk, x=x, r=r, olcum=w, k6=k6)
    for eski in st.session_state.kayit:      # karar verilmeden geçilen saatler kapanır, sonsuza kadar beklemez
        if eski["Karar"] == "Bekliyor":
            eski["Karar"] = "Karar verilmedi"
    if sonuc or not k6:
        st.session_state.kayit.insert(0, {
            "Saat": saat_of(g), "Grup": g, "Kural": " ".join(k for k, _ in sonuc) or "–",
            "Öneri": KURALLAR[sonuc[0][0]]["oneri"] if sonuc else "Devam",
            "Karar": "Bekliyor" if sonuc else "–", "Kim": "", "Gerekçe": "",
        })
    if k6:                                   # K6 kendi satırında, kendi kararıyla (kalite sorumlusu)
        st.session_state.kayit.insert(0, {
            "Saat": saat_of(g), "Grup": g, "Kural": "K6", "Öneri": KURALLAR["K6"]["oneri"],
            "Karar": "Bekliyor", "Kim": "", "Gerekçe": "",
        })
    ornegi_doldur()   # bir sonraki saatin örnek ölçümü kutulara gelir (istenirse değiştirilir)


def kayit_satiri(g, k6):
    """Grup g'nin karar satırı: K6 satırı ya da K1-K5 satırı."""
    for satir in st.session_state.kayit:
        if satir["Grup"] == g and (satir["Kural"] == "K6") == k6:
            return satir


def karar_ver(karar, gerekce="", k6=False):
    kayit_satiri(st.session_state.son["g"], k6).update({"Karar": karar, "Kim": st.session_state.rol, "Gerekçe": gerekce})


def karar_bolumu(rol, k6):
    """Onayla / Gözlemle / Reddet. Sadece yetkili rol kullanabilir; Reddet gerekçe ister."""
    son = st.session_state.son
    satir = kayit_satiri(son["g"], k6)
    if satir["Karar"] != "Bekliyor":
        st.success(f"Kaydedildi: **{satir['Karar']}** ({satir['Kim']}).")
        return
    yetkili = st.session_state.rol == rol
    if not yetkili:
        st.info(f"Bu kararı **{rol}** verir. Butonları açmak için soldaki menüden rolü değiştir.")
    ek = "_k6" if k6 else ""
    gerekce = st.text_area("Gerekçe (Reddet için zorunlu)", key=f"gerekce_{son['g']}{ek}", disabled=not yetkili,
                           placeholder="Örneğin: tartı kalibrasyonu yapılmamıştı")
    b1, b2, b3 = st.columns(3)
    b1.button("Onayla", key=f"onay{ek}", on_click=karar_ver, args=("Onayla", "", k6), width="stretch",
              type="primary", disabled=not yetkili)
    b2.button("Gözlemle", key=f"gozlem{ek}", on_click=karar_ver, args=("Gözlemle", "", k6), width="stretch",
              disabled=not yetkili)
    b3.button("Reddet", key=f"red{ek}", on_click=karar_ver, args=("Reddet", gerekce.strip(), k6), width="stretch",
              disabled=not yetkili or len(gerekce.strip()) < 3,
              help="Önce gerekçe yaz. Gerekçeler kuralları iyileştirmek (bilgi arıtma) için kullanılır.")


def grafik(gruplar, L):
    CL, UCL, LCL, U2, L2 = L["CL"], L["UCL"], L["LCL"], L["U2"], L["L2"]
    ort = [float(np.mean(g)) for g in gruplar]
    x = list(range(1, len(ort) + 1))
    renk = ["#e8251a" if (v > UCL or v < LCL) else "#f2a900" if (v > U2 or v < L2) else "#262730" for v in ort]
    boy = [9 if i == len(ort) - 1 else 6 for i in range(len(ort))]
    fig = go.Figure()
    for y, ad, stil, c in [(UCL, "UCL", "dash", "#e8251a"), (LCL, "LCL", "dash", "#e8251a"),
                           (U2, "2σ", "dot", "#9aa0a6"), (L2, "2σ", "dot", "#9aa0a6"), (CL, "CL", "solid", "#9aa0a6")]:
        fig.add_hline(y=y, line_dash=stil, line_color=c, line_width=1.5,
                      annotation_text=ad, annotation_position="right", annotation_font_color="#6b6f7b")
    fig.add_trace(go.Scatter(x=x, y=ort, mode="lines+markers", line=dict(color="#262730", width=2),
                             marker=dict(color=renk, size=boy, line=dict(color="white", width=1.5)),
                             hovertemplate="Grup %{x}<br>Ortalama %{y:.3f} g<extra></extra>"))
    fig.update_layout(separators=",.", height=360, margin=dict(l=50, r=40, t=10, b=40), showlegend=False,
                      xaxis=dict(title="Grup (saatlik)", dtick=5, range=[0.5, max(25.5, len(ort) + 0.5)]),
                      yaxis=dict(title="Ortalama ağırlık (g)", range=[min(11.88, min(ort) - 0.02), max(12.12, max(ort) + 0.02)], tickformat=".2f"),
                      plot_bgcolor="white")
    return fig


def sayfa_kalite():
    gruplar = st.session_state.gruplar
    g_sonraki = len(gruplar) + 1
    st.title(f"Kalite kontrol · {st.session_state.makine}")
    st.caption("Her saat 5 klips tart, değerleri gir. Uzman sistem K1–K6 kurallarını anında çalıştırır; son kararı insan verir.")

    c1, c2 = st.columns([1, 2], gap="large")

    with c1, st.container(border=True):
        st.markdown("#### 1. Ölçüm gir")
        st.caption(f"Saat {saat_of(g_sonraki)} · grup {g_sonraki}")
        with st.form("olcum"):
            a, b = st.columns(2)
            for i in range(5):
                (a if i % 2 == 0 else b).number_input(f"Klips {i+1} (g)", key=f"w{i}", value=None, min_value=0.0,
                                                      max_value=1000.0, step=0.001, format="%.3f",
                                                      placeholder="örn. 12,000")
            st.form_submit_button("Kuralları çalıştır", type="primary", on_click=kural_calistir,
                                  width="stretch")
        hata = st.session_state.get("giris_hatasi")
        if hata:
            tur, liste = hata
            kutular = ", ".join(f"Klips {i}" for i in liste)
            if tur == "bos":
                st.warning(f"**{kutular} boş.** 5 tartımın hepsini girin. Kurallar çalıştırılmadı.")
            else:
                st.error(f"**{kutular}:** Bu değer bir klips ağırlığı olamaz. Büyük ihtimalle yazım hatası: "
                         f"klipsi tekrar tartıp doğru değeri girin. Kurallar çalıştırılmadı.")
        st.button("Örnek ölçümü doldur", on_click=ornegi_doldur, width="stretch")
        son = st.session_state.son
        if son:
            st.markdown(f"Son girilen grup **{son['g']}**  \nOrtalama **{g3(son['x'])} g** · Açıklık (R) **{g3(son['r'])} g**")

    with c2, st.container(border=True):
        st.markdown("#### 2. Kontrol grafiği")
        st.plotly_chart(grafik(gruplar, lim()), width="stretch", config={"displayModeBar": False})
        if son and not son["k6"] and len(gruplar) >= 8:
            st.caption(f"Süreç yeterliliği (K6): son 8 saatin Cpk değeri {virgul(son['cpk'])}, sınır 1,33. Süreç yeterli.")

    with st.container(border=True):
        st.markdown("#### 3. Uzman sistemin önerisi")
        if not son:
            st.info("Ölçümü girip **Kuralları çalıştır**'a bas. Öneri burada çıkacak.")
        elif not son["sonuc"] and not son["k6"]:
            st.success(f"**Grup {son['g']}: Normal.** Hiçbir kural tetiklenmedi. Öneri: üretime devam.")
        else:
            if not son["sonuc"]:
                st.caption(f"Grup {son['g']}: K1–K5 kuralları tetiklenmedi.")
            else:
                ana = son["sonuc"][0][0]
                K = KURALLAR[ana]
                kutu = st.error if ana == "K1" else st.warning
                kutu(f"**{' · '.join(k for k, _ in son['sonuc'])} · {K['ad']}**  \n"
                     f"**Öneri:** {K['oneri']}.  \n**Kararı veren:** {K['rol']}")
                with st.expander("Neden bu öneri?", expanded=True):
                    for kod, aciklama in son["sonuc"]:
                        st.markdown(f"- **{kod}:** {aciklama}")
                    st.markdown(f"- **Olası neden:** {K['neden']}.")
                    ek = EK_NEDEN.get(ana)
                    if ana == "K1":
                        ek = EK_NEDEN["K1_ust"] if "UCL" in dict(son["sonuc"])["K1"] else EK_NEDEN["K1_alt"]
                    if ek:
                        st.markdown(f"- **Başka olası neden (enjeksiyona özgü):** {ek}.")
                    st.markdown(f"- 5 ölçüm: {' · '.join(g3(v) for v in son['olcum'])} g")
                    if len(son["sonuc"]) > 1 or son["k6"]:
                        st.caption("Birden fazla kural tetiklendi; en ciddi olanın önerisi gösteriliyor (K1 > K2 > K3 > K4 > K5). "
                                   "K6 son 8 saate baktığı için ayrıca gösterilir.")
                st.markdown("**4. Karar**")
                karar_bolumu(K["rol"], k6=False)

            if son["k6"]:
                K6 = KURALLAR["K6"]
                st.error(f"**K6 · {K6['ad']}:** son 8 saatin Cpk değeri {virgul(son['cpk'])} (sınır 1,33).  \n"
                         f"**Öneri:** {K6['oneri']}.  \n**Kararı veren:** {K6['rol']}  \n"
                         f"Olası neden: {K6['neden']}.")
                st.markdown("**K6 kararı**")
                karar_bolumu(K6["rol"], k6=True)

    st.subheader("Karar kaydı")
    if st.session_state.kayit:
        st.dataframe(pd.DataFrame(st.session_state.kayit), hide_index=True, width="stretch")
    else:
        st.caption("Henüz ölçüm girilmedi. İlk 19 saat geçmiş veri olarak grafikte görünüyor.")


# ---------------------------------------------------------------------------
# SAYFA 2: VARDİYA KAYDI
# ---------------------------------------------------------------------------
def sayfa_vardiya():
    st.title("Vardiya kaydı")
    st.caption("Kağıt formun yerini alan ekran. Değerleri değiştirince OEE anında hesaplanır.")
    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1, st.container(border=True):
        a, b = st.columns(2)
        vardiya = a.selectbox("Vardiya", ["Sabah", "Akşam", "Gece"])
        makine = b.selectbox("Makine", ["Enjeksiyon-1", "Enjeksiyon-2"])
        plan = a.number_input("Planlanan süre (dk)", 0, 600, 480)
        durus = b.number_input("Duruş süresi (dk)", 0, 600, 45)
        neden = st.selectbox("Duruş nedeni", ["Arıza", "Kalıp değişimi", "Kalıp tamiri bekleme", "Malzeme bekleme", "Ayar"],
                             help="Kalıp tamiri bekleme: kalıp bozuldu, kalıphanedeki CNC tezgâhında onarılmasını bekliyoruz.")
        uretilen = a.number_input("Üretilen adet", 0, 10000, 4090)
        hatali = b.number_input("Hatalı adet", 0, 10000, 160)
    calisma = max(plan - durus, 0)
    GOZ, CEVRIM = 4, 24                                       # kalıp göz sayısı, ideal çevrim süresi (sn)
    ideal_hiz = GOZ * 60 // CEVRIM                            # 4 × 60 / 24 = dakikada 10 klips
    kapasite = ideal_hiz * calisma
    hatalar = []
    if durus > plan:
        hatalar.append("Duruş süresi planlanan süreden uzun olamaz.")
    if uretilen > kapasite:
        hatalar.append(f"{calisma} dakika çalışmada en fazla {kapasite} klips üretilebilir (dakikada 10 klips). "
                       f"Duruş arttıysa üretilen adet de azalmalı: üretilen adedi düzelt.")
    if hatali > uretilen:
        hatalar.append("Hatalı adet üretilen adetten fazla olamaz.")
    A = calisma / plan if plan else 0
    P = uretilen / kapasite if kapasite else 0
    Q = (uretilen - hatali) / uretilen if uretilen else 0
    with c2, st.container(border=True):
        st.subheader("Vardiya OEE")
        if hatalar:
            for h in hatalar:
                st.error(h)
            st.caption("Değerler tutarlı olunca OEE hesaplanır ve kayıt açılır.")
        else:
            st.metric("OEE", f"%{A*P*Q*100:.1f}".replace(".", ","))
            m1, m2, m3 = st.columns(3)
            m1.metric("Kullanılabilirlik", f"%{A*100:.1f}".replace(".", ","))
            m2.metric("Performans", f"%{P*100:.1f}".replace(".", ","))
            m3.metric("Kalite", f"%{Q*100:.1f}".replace(".", ","))
            st.caption(f"OEE = Kullanılabilirlik × Performans × Kalite. "
                       f"İdeal hız = {GOZ} göz × (60 sn / {CEVRIM} sn çevrim) = dakikada {ideal_hiz} klips. "
                       f"Bu vardiyanın kapasitesi: {calisma} dk × {ideal_hiz} = {kapasite} klips.")
        if st.button("Vardiyayı kaydet", type="primary", width="stretch", disabled=bool(hatalar)):
            st.session_state.vardiyalar.insert(0, dict(Zaman=datetime.now().strftime("%d.%m %H:%M"), Vardiya=vardiya,
                                                       Makine=makine, Duruş=durus, Neden=neden, Üretilen=uretilen,
                                                       Hatalı=hatali, OEE=round(A * P * Q * 100, 1)))
            st.success("Kaydedildi.")
    if st.session_state.vardiyalar:
        st.subheader("Bu oturumda girilen vardiyalar")
        st.dataframe(pd.DataFrame(st.session_state.vardiyalar), hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# SAYFA 3: YÖNETİM PANELİ
# ---------------------------------------------------------------------------
def sayfa_panel():
    v = vardiya_verisi().copy()
    oee = v.OEE.mean()
    oee_once = vardiya_verisi("vardiya_kayitlari_donusum_oncesi.csv").OEE.mean()

    st.title(f"Fabrika OEE %{oee*100:.0f} (hedef %85)")
    st.caption(f"Son {v.tarih.nunique()} gün, dönüşüm sonrası {len(v)} vardiya kaydı.")
    m = st.columns(4)
    m[0].metric("OEE", f"%{oee*100:.1f}".replace(".", ","), f"{(oee-0.85)*100:.1f} puan (hedef %85)".replace(".", ","),
                delta_color="inverse" if oee > 0.85 else "normal")
    m[1].metric("Kullanılabilirlik", f"%{v.A.mean()*100:.1f}".replace(".", ","))
    m[2].metric("Performans", f"%{v.P.mean()*100:.1f}".replace(".", ","))
    m[3].metric("Kalite", f"%{v.Q.mean()*100:.1f}".replace(".", ","))

    with st.container(border=True):
        st.subheader("Dönüşüm yolculuğu: OEE nasıl yükseldi?")
        st.plotly_chart(yolculuk_grafigi(oee_once, oee), width="stretch", config={"displayModeBar": False})
        st.caption(f"Ara değerler ve %{oee*100:.0f} hedef senaryodur, ölçülmüş sonuç değildir. "
                   f"Başlangıç %{oee_once*100:.0f}, Adım 1'deki kağıt dönemi verisinden.")

    c1, c2 = st.columns(2, gap="large")
    with c1, st.container(border=True):
        st.subheader("Duruş nedenleri")
        d = v.groupby("neden").durus.sum().sort_values()
        fig = go.Figure(go.Bar(x=d.values, y=d.index, orientation="h",
                               marker_color=["#e8251a" if n == d.idxmax() else "#9aa0a6" for n in d.index],
                               text=[f"%{x/d.sum()*100:.0f}" for x in d.values], textposition="outside",
                               hovertemplate="%{y}: %{x} dk<extra></extra>"))
        fig.update_layout(separators=",.", height=280, margin=dict(l=10, r=40, t=10, b=30), xaxis_title="Toplam süre (dk)", xaxis_range=[0, d.max() * 1.18],
                          plot_bgcolor="white")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.caption("Kalıp tamiri bekleme: kalıp bozulunca kalıphanedeki CNC tezgâhında onarılır. "
                   "CNC de arızalıysa onarım gecikir ve enjeksiyon makinesi durur. "
                   "CNC arıza riski modeli (4. sayfa) bu bekleme süresini azaltmak için kuruldu.")
    with c2, st.container(border=True):
        st.subheader("Açık uyarılar")
        st.session_state.makineler[st.session_state.aktif] = {k: st.session_state[k] for k in ("gruplar", "kayit", "son")}
        bekleyen = 0
        for mak, d in st.session_state.makineler.items():
            acik = [k for k in d["kayit"] if k["Karar"] == "Bekliyor"]   # karar verilen uyarı artık açık sayılmaz
            bekleyen += len(acik)
            for k in acik:
                (st.error if k["Kural"] == "K6" or k["Kural"].startswith("K1") else st.warning)(
                    f"{mak} (grup {k['Grup']}): {k['Kural']} · {k['Öneri']}")
            if not acik:
                st.success(f"{mak}: açık kalite uyarısı yok.")
        st.caption(f"Karar bekleyen öneri sayısı: {bekleyen}")
        r = st.session_state.risk
        if r:
            st.info(f"CNC: arıza olasılığı %{str(round(r['p'], 1)).replace('.', ',')} ({r['renk']}).")
        st.markdown("**Makineye göre OEE**")
        tablo = (v.groupby("makine").OEE.mean() * 100).reset_index()
        tablo = pd.DataFrame({"Makine": tablo.makine, "OEE": ["%" + virgul(x, 1) for x in tablo.OEE]})
        st.dataframe(tablo, hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# SAYFA 4: CNC ARIZA RİSKİ (MLP, Adım 3 ile aynı ayarlar)
# ---------------------------------------------------------------------------
SENSOR = ["Air temperature [K]", "Process temperature [K]", "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]"]


@st.cache_resource(show_spinner="Arıza modeli eğitiliyor (ilk açılışta yaklaşık 15 saniye)...")
def model_egit():
    from sklearn.model_selection import train_test_split
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import MinMaxScaler
    veri = pd.read_csv(KLASOR / "ai4i2020.csv")
    X = pd.concat([veri[SENSOR], pd.get_dummies(veri["Type"], prefix="Tip").astype(int)], axis=1)
    y = veri["Machine failure"]
    X_e, X_t, y_e, y_t = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)
    olcek = MinMaxScaler().fit(X_e)
    A_e, A_t = olcek.transform(X_e), olcek.transform(X_t)
    rng = np.random.RandomState(42)
    ariza, normal = np.where(y_e.values == 1)[0], np.where(y_e.values == 0)[0]
    sira = np.concatenate([normal, ariza, rng.choice(ariza, len(normal) - len(ariza), replace=True)])
    model = MLPClassifier(hidden_layer_sizes=(16, 8), activation="logistic", max_iter=1000,
                          random_state=42).fit(A_e[sira], y_e.values[sira])
    p = model.predict_proba(A_t)[:, 1]
    yakalama = float((p[y_t.values == 1] >= 0.30).mean())
    return model, olcek, list(X.columns), yakalama


# Hepsi modelin eğitimde görmediği test verisinden (AI4I 2020). Parantezdeki not: o satırda gerçekte arıza olmuş mu.
K_C = 273.15   # Kelvin ile °C arasındaki fark: modele Kelvin gider, ekranda °C görünür
# Etikette ipucu yok: gerçekte arıza olup olmadığı (GERCEK) ancak tahminden sonra gösterilir.
ORNEK_DURUM = {
    "Örnek 1": (297.5, 308.1, 1907, 23.5, 125, "M"),
    "Örnek 2": (301.6, 310.6, 1621, 33.7, 137, "L"),
    "Örnek 3": (297.8, 308.9, 1871, 25.6, 200, "L"),
    "Örnek 4": (301.4, 310.0, 1689, 32.1, 207, "M"),
    "Örnek 5": (297.4, 308.8, 1359, 48.7, 220, "M"),
    "Örnek 6": (302.2, 311.3, 1530, 37.3, 207, "L"),
    "Örnek 7": (302.1, 310.7, 1376, 46.3, 210, "M"),
    "Örnek 8": (302.8, 312.4, 1411, 53.8, 246, "H"),
    "Örnek 9": (301.7, 309.8, 1284, 68.2, 111, "M"),
    "Örnek 10": (303.5, 312.9, 1275, 64.4, 113, "L"),
}
# Test verisindeki gerçek sonuç (True = gerçekte arıza oldu). Tahmin anında BİLİNMEZ; sadece
# "Tahmin kaydı" tablosunda, sonradan öğrenilmiş gibi gösterilir.
GERCEK = {"Örnek 1": False, "Örnek 2": False, "Örnek 3": True, "Örnek 4": False, "Örnek 5": False,
          "Örnek 6": True, "Örnek 7": True, "Örnek 8": True, "Örnek 9": True, "Örnek 10": False}


def gercek_sonuc(ornek, renk):
    if not ornek:
        return "Bilinmiyor (değerler elle girildi)"
    alarm = renk != "Yeşil"                       # sarı veya kırmızı = alarm
    if GERCEK[ornek]:
        return "Arıza oldu · model yakaladı" if alarm else "Arıza oldu · MODEL KAÇIRDI"
    return "Arıza olmadı · YANLIŞ ALARM" if alarm else "Arıza olmadı · model doğru"


def ornek_risk():
    d = ORNEK_DURUM[st.session_state.ornek_sec]
    st.session_state.risk = None   # yeni örnek seçilince eski sonuç (ve gerçek sonucu) gizlenir
    for k, val in zip(["hava", "islem", "hiz", "tork", "asinma", "tip"], d):
        st.session_state[k] = round(val - K_C, 2) if k in ("hava", "islem") else val   # ekranda °C


def risk_karar(karar, gerekce=""):
    r = st.session_state.risk
    st.session_state.risk_kayit.insert(0, {
        "Örnek": r.get("ornek") or "Elle girilen değerler",
        "Model riski": f"%{str(round(r['p'], 1)).replace('.', ',')} ({r['renk']})",
        "Verilen karar": karar, "Kim": st.session_state.rol, "Gerekçe": gerekce,
        "Gerçek sonuç (sonradan öğrenildi)": gercek_sonuc(r.get("ornek"), r["renk"])})
    r["karar"] = karar


def sayfa_risk():
    st.title("Kalıphane CNC tezgâhı · arıza riski")
    st.caption("Sinir ağı (MLP) arıza olasılığını verir; arıza türünü tahmin etmez. Son kararı bakım sorumlusu verir.")
    model, olcek, kolonlar, yakalama = model_egit()

    if "hava" not in st.session_state:
        st.session_state.ornek_sec = list(ORNEK_DURUM)[7]
        ornek_risk()

    c1, c2 = st.columns([1, 1.2], gap="large")
    with c1, st.container(border=True):
        st.subheader("Sensör değerleri")
        st.info("Bu değerleri kimse elle girmez: CNC tezgâhının sensörleri sıcaklık, hız, tork ve takım aşınmasını "
                "makineden doğrudan sisteme gönderir. Sunumda göstermek için hazır örnek seçilebilir.")
        st.selectbox("Hazır örnek getir", list(ORNEK_DURUM), key="ornek_sec", on_change=ornek_risk)
        a, b = st.columns(2)
        a.number_input("Hava sıcaklığı (°C)", 16.0, 37.0, key="hava", step=0.1, format="%.2f")
        b.number_input("İşlem sıcaklığı (°C)", 26.0, 47.0, key="islem", step=0.1, format="%.2f",
                       help="Ekranda °C gösterilir; model Kelvin ile eğitildiği için arka planda K = °C + 273,15 yapılır.")
        a.number_input("Dönüş hızı (rpm)", 1000, 3000, key="hiz", step=10)
        b.number_input("Tork (Nm)", 0.0, 80.0, key="tork", step=0.1)
        a.number_input("Takım aşınması (dk)", 0, 260, key="asinma", step=1)
        b.selectbox("Kalıp çeliği sertliği", ["L", "M", "H"], key="tip",
                    format_func={"L": "L (yumuşak)", "M": "M (orta)", "H": "H (sert)"}.get,
                    help="İşlenen kalıp çeliğinin sertlik sınıfı. AI4I verisinde bu sütun ürün kalite sınıfıdır; kalıphane yorumu grubumuzundur.")
        hesapla = st.button("Riski hesapla", type="primary", width="stretch")

    if hesapla:
        satir = pd.DataFrame([[st.session_state.hava + K_C, st.session_state.islem + K_C, st.session_state.hiz,
                               st.session_state.tork, st.session_state.asinma,
                               int(st.session_state.tip == "H"), int(st.session_state.tip == "L"),
                               int(st.session_state.tip == "M")]], columns=kolonlar)
        p = float(model.predict_proba(olcek.transform(satir))[0, 1]) * 100
        renk = "Kırmızı" if p >= 70 else "Sarı" if p >= 30 else "Yeşil"
        # Değerler seçilen örnekle aynı kaldıysa, gerçekte ne olduğunu sonradan göstermek için örneği hatırla
        d = ORNEK_DURUM[st.session_state.ornek_sec]
        ayni = [round(d[0] - K_C, 2), round(d[1] - K_C, 2), d[2], d[3], d[4], d[5]] == [
            st.session_state[k] for k in ("hava", "islem", "hiz", "tork", "asinma", "tip")]
        st.session_state.risk = dict(p=p, renk=renk, karar=None, ornek=st.session_state.ornek_sec if ayni else None)

    with c2, st.container(border=True):
        st.subheader("Sonuç ve karar")
        r = st.session_state.risk
        if not r:
            st.info("Değerleri girip **Riski hesapla**'ya bas.")
        else:
            oneri = {"Kırmızı": "Bakım planla", "Sarı": "İzlemeye al", "Yeşil": "Normal çalışmaya devam"}[r["renk"]]
            renk_kodu = {"Kırmızı": "#e8251a", "Sarı": "#f2a900", "Yeşil": "#1f9d55"}[r["renk"]]
            yazi = "#111" if r["renk"] == "Sarı" else "#fff"
            st.markdown(f"""<div style="background:{renk_kodu};color:{yazi};border-radius:12px;padding:18px 20px">
                <div>Arıza olasılığı</div><div style="font-size:52px;font-weight:700;line-height:1.1">%{str(round(r['p'], 1)).replace('.', ',')}</div>
                <div style="font-weight:600">{r['renk']} · Sistemin önerisi: {oneri}</div></div>""", unsafe_allow_html=True)
            st.caption("Eşikler: %30 altı yeşil, %30–70 sarı, %70 üstü kırmızı. "
                       f"Model, hiç görmediği test verisinde arızaların %{yakalama*100:.0f}'ünü sarı veya kırmızı işaretledi.")
            if r.get("karar"):
                st.success(f"Kaydedildi: **{r['karar']}**.")
            else:
                yetkili = st.session_state.rol == "Bakım sorumlusu"
                if not yetkili:
                    st.info("Bu kararı **Bakım sorumlusu** verir. Butonları açmak için soldaki menüden rolü değiştir.")
                g = st.text_area("Gerekçe (Reddet için zorunlu)", key="risk_gerekce", disabled=not yetkili,
                                 placeholder="Örneğin: takım dün değişti, aşınma değeri eski")
                b1, b2, b3 = st.columns(3)
                b1.button("Bakım planla", on_click=risk_karar, args=("Bakım planla",), width="stretch", type="primary",
                          disabled=not yetkili)
                b2.button("Ertele", on_click=risk_karar, args=("Ertele",), width="stretch", disabled=not yetkili)
                b3.button("Reddet", on_click=risk_karar, args=("Reddet", g.strip()), width="stretch",
                          disabled=not yetkili or len(g.strip()) < 3, help="Önce gerekçe yaz.")
    if st.session_state.risk_kayit:
        st.subheader("Tahmin kaydı")
        st.caption("Tahmin anında arızanın olup olmayacağını kimse bilmez; ekranda sadece risk ve bakım sorumlusunun kararı vardır. "
                   "Son sütun sonradan öğrenilen gerçek sonuçtur (burada AI4I test verisinden gelir). "
                   "Bu kayıtlar modelin ne zaman kaçırdığını ve ne zaman yanlış alarm verdiğini gösterir; ileride modeli yeniden eğitmek için kullanılır.")
        st.dataframe(pd.DataFrame(st.session_state.risk_kayit), hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# GEZİNME
# ---------------------------------------------------------------------------
kenar()
sayfa = st.navigation([
    st.Page(sayfa_kalite, title="Kalite kontrol (uzman sistem)", default=True),
    st.Page(sayfa_vardiya, title="Vardiya kaydı", url_path="vardiya"),
    st.Page(sayfa_panel, title="Yönetim paneli", url_path="panel"),
    st.Page(sayfa_risk, title="CNC arıza riski", url_path="risk"),
])
sayfa.run()
