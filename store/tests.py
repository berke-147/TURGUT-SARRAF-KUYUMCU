import datetime
import decimal
from unittest import mock

from django.core.cache import cache as _cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import FinancialData
from .views import BAYAT_ESIGI, veri_bayat_mi

D = decimal.Decimal

# canlidoviz.com/altin-fiyatlari/kapali-carsi sayfasından (Aralık 2026)
# alınmış gerçek satırların sadeleştirilmiş hali (class/img kaldırıldı).
ORNEK_HTML = """
<table><tr class="currency-list-head"><th>ALTIN ADI</th><th>ALIŞ FİYATI</th><th>SATIŞ FİYATI</th></tr>
<tr data-code="GAU" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/gram-altin" title="Gram Altın"> <span><span><span>Gram Altın</span></span> </span> </a></span></td><td><span cid="1115" dp="2" dt="bA" data-colorbg="false">6.024,98</span></td><td><span cid="1115" dp="2" dt="amount" data-colorbg="true">6.094,42</span></td><td data-fark="0.00400"><span cid="1115" cp="6.070,13" dt="change" data-incr="true" data-decr="false">%0,40</span></td><td><span>6.009,61</span></td><td><span>6.096,75</span></td><td><span>6.070,13</span></td><td><span cid="1115" dt="lastUpdate">15:23:11</span></td></tr>
<tr data-code="C" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/ceyrek-altin" title="Çeyrek Altın"> <span><span><span>Çeyrek Altın</span></span> </span> </a></span></td><td><span cid="1182" dp="2" dt="bA" data-colorbg="false">9.870,00</span></td><td><span cid="1182" dp="2" dt="amount" data-colorbg="true">9.960,00</span></td><td data-fark="-0.00210"><span cid="1182" cp="9.981,00" dt="change" data-incr="false" data-decr="true">%-0,21</span></td><td><span>9.881,00</span></td><td><span>10.013,00</span></td><td><span>9.981,00</span></td><td><span cid="1182" dt="lastUpdate">15:23:11</span></td></tr>
<tr data-code="XHGLD" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/has-altin" title="Has Altın"> <span><span><span>Has Altın</span></span> </span> </a></span></td><td><span cid="1186" dp="2" dt="bA" data-colorbg="false">6.055,26</span></td><td><span cid="1186" dp="2" dt="amount" data-colorbg="true">6.070,14</span></td><td data-fark="0.00397"><span cid="1186" cp="6.046,11" dt="change" data-incr="true" data-decr="false">%0,40</span></td><td><span>5.985,67</span></td><td><span>6.072,46</span></td><td><span>6.046,11</span></td><td><span cid="1186" dt="lastUpdate">15:23:11</span></td></tr>
<tr data-code="22" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/22-ayar-altin" title="22 Ayar Altın"> <span><span><span>22 Ayar Altın</span></span> </span> </a></span></td><td><span cid="1188" dt="bA" data-colorbg="false">5.508,29</span></td><td><span cid="1188" dt="amount" data-colorbg="true">5.685,93</span></td><td data-fark="0.00399"><span cid="1188" cp="5.663,35" dt="change" data-incr="true" data-decr="false">%0,40</span></td><td><span>5.606,53</span></td><td><span>5.688,11</span></td><td><span>5.663,35</span></td><td><span cid="1188" dt="lastUpdate">15:23:11</span></td></tr>
<tr data-code="ATA" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/ata-altin" title="Ata Altın"> <span><span><span>Ata Altın</span></span> </span> </a></span></td><td><span cid="1191" dt="bA" data-colorbg="false">40.389,00</span></td><td><span cid="1191" dt="amount" data-colorbg="true">40.690,00</span></td><td data-fark="0.00400"><span cid="1191" cp="40.528,00" dt="change" data-incr="true" data-decr="false">%0,40</span></td><td><span>40.124,00</span></td><td><span>40.705,00</span></td><td><span>40.528,00</span></td><td><span cid="1191" dt="lastUpdate">15:23:11</span></td></tr>
<tr data-code="ATAE" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/ata-altin-eski" title="Ata Altın Eski"> <span><span aria-hidden="true">A</span><span><span>Ata Altın Eski</span></span> </span> </a></span></td><td><span cid="1523" dt="bA" data-colorbg="false">40.328,00</span></td><td><span cid="1523" dt="amount" data-colorbg="true">40.569,00</span></td><td data-fark="0.00252"><span cid="1523" cp="40.467,00" dt="change" data-incr="true" data-decr="false">%0,25</span></td><td><span>40.064,00</span></td><td><span>40.600,00</span></td><td><span>40.467,00</span></td><td><span cid="1523" dt="lastUpdate">15:23:11</span></td></tr>
<tr data-code="GAG" class="currency-list-row"><td><span><a href="/altin-fiyatlari/kapali-carsi/gumus-gram" title="Gümüş Gram"> <span><span><span>Gümüş Gram</span></span> </span> </a></span></td><td><span cid="1181" dt="bA" data-colorbg="false">68,5200</span></td><td><span cid="1181" dt="amount" data-colorbg="true">78,1200</span></td><td data-fark="0.01536"><span cid="1181" cp="76,9380" dt="change" data-incr="true" data-decr="false">%1,54</span></td><td><span>75,3890</span></td><td><span>78,1520</span></td><td><span>76,9380</span></td><td><span cid="1181" dt="lastUpdate">15:23:07</span></td></tr>
</table>
<a href="/altin-fiyatlari/ons-altin">ONS menü linki (tablo dışında)</a>
<table><tr > <td ><a href="/altin-fiyatlari/ons-altin" ><span >ONS Altın</span> </a></td> <td ><div > <span ><span aria-hidden="true">$</span><span cid="12" dp="2" dt="amount" data-incr="true" data-decr="false" >3.637,10</span></span> </div></td> <td > <div > <span cid="12" cp="3.610,39" dt="change" data-incr="true" data-decr="false" >%0,74</span> </div> </td> </tr></table>
"""


def yerel(*args):
    return timezone.make_aware(datetime.datetime(*args), timezone.get_current_timezone())


# Çarşamba 2 Aralık 2026, 15:24 (Türkiye) - piyasa açık
SIMDI = yerel(2026, 12, 2, 15, 24, 0)


class CanlidovizParserTests(TestCase):
    def test_tum_kalemler_dogru_okunur(self):
        sonuc = services.parse_source_html(ORNEK_HTML, simdi=SIMDI)
        self.assertEqual(sonuc["HAS"][:2], (D("6055.26"), D("6070.14")))
        self.assertEqual(sonuc["GRAMKC"][:2], (D("6024.98"), D("6094.42")))
        self.assertEqual(sonuc["CEYREK"][:2], (D("9870.00"), D("9960.00")))
        self.assertEqual(sonuc["GRAM22"][:2], (D("5508.29"), D("5685.93")))
        self.assertEqual(sonuc["ESKIATA"][:2], (D("40328.00"), D("40569.00")))
        self.assertEqual(sonuc["GUMUS"][:2], (D("68.5200"), D("78.1200")))
        # Ata ve Cumhuriyet aynı satırdan
        self.assertEqual(sonuc["ATA"], sonuc["CUMHURIYET"])
        # ONS $ tek fiyat: alış = satış
        self.assertEqual(sonuc["ONSUSD"][:2], (D("3637.10"), D("3637.10")))

    def test_kaynak_saati_okunur(self):
        sonuc = services.parse_source_html(ORNEK_HTML, simdi=SIMDI)
        self.assertEqual(sonuc["HAS"][2], yerel(2026, 12, 2, 15, 23, 11))
        self.assertEqual(sonuc["GUMUS"][2], yerel(2026, 12, 2, 15, 23, 7))
        self.assertEqual(sonuc["ONSUSD"][2], sonuc["HAS"][2])

    def test_kaynagin_onceki_kapanisi_okunur(self):
        sonuc = services.parse_source_html(ORNEK_HTML, simdi=SIMDI)
        self.assertEqual(sonuc["HAS"][3], D("6046.11"))
        self.assertEqual(sonuc["ATA"][3], D("40528.00"))
        self.assertEqual(sonuc["GUMUS"][3], D("76.9380"))
        self.assertEqual(sonuc["ONSUSD"][3], D("3610.39"))

    def test_degisim_kaynaktaki_yuzdeyle_ayni(self):
        # Eski kaynaktan kalmış yanlış "dünkü fiyat" (ekran görüntüsündeki
        # gümüş +%10, cumhuriyet +%7 sorunu) kaynağın kapanışıyla ezilmeli.
        FinancialData.objects.create(code="GUMUS", name="Gram Gümüş", sell_price=D("71.9"),
                                     previous_sell_price=D("71.9"))
        FinancialData.objects.create(code="CUMHURIYET", name="Cumhuriyet Altını",
                                     sell_price=D("39755"), previous_sell_price=D("39755"))
        FinancialData.objects.create(code="CEYREK", name="Çeyrek Altın")
        with mock.patch.object(services, "fetch_source_prices",
                               return_value=services.parse_source_html(ORNEK_HTML, simdi=SIMDI)), \
                mock.patch.object(services, "fetch_fx_rates", return_value={"USD": D("50")}):
            services.update_all_rates(log=lambda *_: None)
        # canlidoviz'de: gümüş %1,54 ; ata %0,40 ; çeyrek %-0,21 ; has %0,40
        self.assertEqual(FinancialData.objects.get(code="GUMUS").change_percent, D("1.54"))
        self.assertEqual(FinancialData.objects.get(code="CUMHURIYET").change_percent, D("0.40"))
        self.assertEqual(FinancialData.objects.get(code="CEYREK").change_percent, D("-0.21"))
        self.assertEqual(FinancialData.objects.get(code="HAS").change_percent, D("0.40"))

    def test_gece_yarisi_sonrasi_dunku_saat(self):
        gece = yerel(2026, 12, 3, 0, 1, 0)
        self.assertEqual(services._parse_source_time("23:59:50", gece), yerel(2026, 12, 2, 23, 59, 50))

    def test_bozuk_sayfa_bos_doner(self):
        self.assertEqual(services.parse_source_html("<html>bakım</html>"), {})

    def test_update_all_rates_kaynak_saatini_yazar(self):
        FinancialData.objects.create(code="CEYREK", name="Çeyrek Altın")
        FinancialData.objects.create(code="GRAMKC", name="Gram Altın (KÇ)")
        with mock.patch.object(services, "fetch_source_prices",
                               return_value=services.parse_source_html(ORNEK_HTML, simdi=SIMDI)), \
                mock.patch.object(services, "fetch_fx_rates", return_value={"USD": D("50")}):
            services.update_all_rates(log=lambda *_: None)
        has = FinancialData.objects.get(code="HAS")
        self.assertEqual((has.buy_price, has.sell_price), (D("6055.26"), D("6070.14")))
        self.assertEqual(has.source_updated_at, yerel(2026, 12, 2, 15, 23, 11))
        self.assertEqual(FinancialData.objects.get(code="CEYREK").sell_price, D("9960.00"))
        self.assertEqual(FinancialData.objects.get(code="GRAMKC").sell_price, D("6094.42"))

    def test_kaynak_cokerse_yedek_hesap_saati_yazmaz(self):
        with mock.patch.object(services, "fetch_source_prices", side_effect=Exception("503")), \
                mock.patch.object(services, "fetch_fx_rates", return_value={"USD": D("50")}), \
                mock.patch.object(services, "fetch_metal_ounce_usd", return_value=D("3600")):
            services.update_all_rates(log=lambda *_: None)
        self.assertIsNone(FinancialData.objects.get(code="HAS").source_updated_at)


class BayatVeriTests(TestCase):
    def setUp(self):
        self.has = FinancialData.objects.create(
            code="HAS", name="Has Altın", buy_price=D("6000"), sell_price=D("6010"),
        )

    def test_taze_veri_bayat_degil(self):
        self.has.source_updated_at = SIMDI - datetime.timedelta(minutes=1)
        self.assertFalse(veri_bayat_mi(self.has, SIMDI))

    def test_eski_veri_bayat(self):
        self.has.source_updated_at = SIMDI - BAYAT_ESIGI - datetime.timedelta(seconds=1)
        self.assertTrue(veri_bayat_mi(self.has, SIMDI))

    def test_kaynak_saati_yoksa_bayat(self):
        self.assertTrue(veri_bayat_mi(self.has, SIMDI))

    def test_hafta_sonu_uyari_yok(self):
        cumartesi = yerel(2026, 12, 5, 12, 0, 0)
        self.assertFalse(veri_bayat_mi(self.has, cumartesi))

    def test_api_ve_sayfa_uyarisi(self):
        self.has.source_updated_at = timezone.now() - datetime.timedelta(hours=3)
        self.has.save()
        veri = self.client.get(reverse("rates_api")).json()
        has = next(k for k in veri if k["code"] == "HAS")
        self.assertIn("source_updated_at", has)
        bayat_mi = timezone.localtime().weekday() < 5
        self.assertEqual(has["stale"], bayat_mi)

        html = self.client.get(reverse("market")).content.decode()
        self.assertIn("data-stale-warning", html)

    def test_taze_veride_uyari_gizli(self):
        self.has.source_updated_at = timezone.now()
        self.has.save()
        html = self.client.get(reverse("home")).content.decode()
        self.assertRegex(html, r"data-stale-warning[^>]*hidden")


class FiyatBicimiTests(TestCase):
    def test_tl_filtresi(self):
        from .templatetags.fiyat import tl
        self.assertEqual(tl(D("112798.58")), "112.798,58")
        self.assertEqual(tl(D("6075.2500")), "6.075,25")
        self.assertEqual(tl(D("6075.6"), 0), "6.076")
        self.assertEqual(tl(D("78.1200")), "78,12")
        self.assertEqual(tl(None), "-")

    def test_sayfalarda_turkce_fiyat_ve_google_fiyati_noktali(self):
        from .models import Product
        FinancialData.objects.create(code="HAS", name="Has Altın", buy_price=D("6050.1"),
                                     sell_price=D("6075.25"), previous_sell_price=D("6000"))
        urun = Product.objects.create(name="Test Bilezik", weight_gram=D("20"), purity=22,
                                      labor_cost=D("1500"))
        ana = self.client.get(reverse("home")).content.decode()
        self.assertIn("6.075,25 TL", ana)
        self.assertNotIn("6075,2500", ana)
        detay = self.client.get(reverse("product_detail", args=[urun.slug])).content.decode()
        self.assertIn("112.798,58 TL", detay)
        self.assertIn('"price": "112798.58"', detay)
        self.assertIn("bilgilendirme amaçlıdır", detay)


class YasalSayfaTests(TestCase):
    def test_yasal_sayfalar_acilir_ve_footerda_link_var(self):
        for ad in ("kvkk", "gizlilik", "cerez"):
            yanit = self.client.get(reverse(ad))
            self.assertEqual(yanit.status_code, 200, ad)
        ana = self.client.get(reverse("home")).content.decode()
        for ad in ("kvkk", "gizlilik", "cerez"):
            self.assertIn(reverse(ad), ana)

    def test_iletisim_formu_kvkk_onayi_zorunlu(self):
        from .models import ContactMessage
        from django.core import signing
        _cache.clear()
        with mock.patch("django.core.signing.time.time",
                        return_value=timezone.now().timestamp() - 10):
            imza = signing.TimestampSigner(salt="iletisim").sign("form")
        veri = {"name": "Ali", "phone": "05550000000", "email": "", "message": "Merhaba",
                "form_zamani": imza}
        yanit = self.client.post(reverse("contact"), veri)
        self.assertEqual(yanit.status_code, 200)
        self.assertContains(yanit, "KVKK Aydınlatma Metni&#x27;ni onaylamalısınız")
        self.assertEqual(ContactMessage.objects.count(), 0)

        yanit = self.client.post(reverse("contact"), {**veri, "kvkk_onayi": "on"})
        self.assertEqual(yanit.status_code, 302)
        self.assertTrue(ContactMessage.objects.get().kvkk_onayi)

    def test_analytics_onaysiz_yuklenmez(self):
        with override_settings(GA4_MEASUREMENT_ID="G-TEST123"):
            html = self.client.get(reverse("home")).content.decode()
        # gtag scripti sayfaya doğrudan konmaz, sadece onay sonrası JS ile eklenir
        self.assertNotIn('<script async src="https://www.googletagmanager.com', html)
        self.assertIn('id="cerez-banner"', html)
        self.assertIn("turgutGaYukle", html)

    def test_analytics_yoksa_banner_yok(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertNotIn('id="cerez-banner"', html)



class GuvenlikTests(TestCase):
    def setUp(self):
        _cache.clear()

    def tearDown(self):
        _cache.clear()

    def test_panel_girisi_5_hatali_denemeden_sonra_kilitlenir(self):
        from django.contrib.auth.models import User
        User.objects.create_user("patron", password="DogruSifre.123", is_staff=True)
        url = reverse("panel_login")
        for _ in range(5):
            self.client.post(url, {"username": "patron", "password": "yanlis"})
        # Doğru şifre bile artık kabul edilmez
        yanit = self.client.post(url, {"username": "patron", "password": "DogruSifre.123"})
        self.assertEqual(yanit.status_code, 429)
        self.assertContains(yanit, "giriş 15 dakika kilitlendi", status_code=429)

    def test_basarili_giris_sayaci_sifirlar(self):
        from django.contrib.auth.models import User
        User.objects.create_user("patron", password="DogruSifre.123", is_staff=True)
        url = reverse("panel_login")
        for _ in range(3):
            self.client.post(url, {"username": "patron", "password": "yanlis"})
        yanit = self.client.post(url, {"username": "patron", "password": "DogruSifre.123"})
        self.assertRedirects(yanit, reverse("panel_dashboard"))

    def _form_verisi(self, saniye_once=10):
        from django.core import signing
        with mock.patch("django.core.signing.time.time",
                        return_value=timezone.now().timestamp() - saniye_once):
            imza = signing.TimestampSigner(salt="iletisim").sign("form")
        return {"name": "Ayşe", "phone": "05551112233", "email": "", "message": "Bilezik soracaktım",
                "kvkk_onayi": "on", "form_zamani": imza, "website": ""}

    def test_normal_mesaj_kaydedilir(self):
        from .models import ContactMessage
        yanit = self.client.post(reverse("contact"), self._form_verisi())
        self.assertEqual(yanit.status_code, 302)
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_bal_kupu_dolu_bot_mesaji_kaydedilmez(self):
        from .models import ContactMessage
        veri = {**self._form_verisi(), "website": "http://spam.example"}
        yanit = self.client.post(reverse("contact"), veri)
        self.assertEqual(yanit.status_code, 302)  # bota başarı gibi görünür
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_cok_hizli_ya_da_imzasiz_form_kaydedilmez(self):
        from .models import ContactMessage
        self.client.post(reverse("contact"), self._form_verisi(saniye_once=0))
        self.client.post(reverse("contact"), {**self._form_verisi(), "form_zamani": "sahte"})
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_saatte_5_mesaj_siniri(self):
        from .models import ContactMessage
        for _ in range(6):
            yanit = self.client.post(reverse("contact"), self._form_verisi())
        self.assertEqual(ContactMessage.objects.count(), 5)
        self.assertContains(yanit, "çok fazla mesaj")

    @override_settings(ILETISIM_BILDIRIM_EPOSTA="patron@example.com", EMAIL_HOST="smtp.example.com",
                       EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_mesaj_gelince_eposta_bildirimi(self):
        from django.core import mail
        self.client.post(reverse("contact"), self._form_verisi())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Ayşe", mail.outbox[0].subject)


class SayfaTests(TestCase):
    def setUp(self):
        _cache.clear()

    def test_haberler_listesi_ve_sayfalama(self):
        from .models import News
        for i in range(15):
            News.objects.create(title=f"Haber {i}", content="içerik")
        ilk = self.client.get(reverse("news_list"))
        self.assertEqual(ilk.status_code, 200)
        self.assertEqual(len(ilk.context["haberler"]), 12)
        self.assertContains(ilk, "sayfa=2")
        ikinci = self.client.get(reverse("news_list") + "?sayfa=2")
        self.assertEqual(len(ikinci.context["haberler"]), 3)
        # geçersiz sayfa hata vermez
        self.assertEqual(self.client.get(reverse("news_list") + "?sayfa=abc").status_code, 200)

    def test_urun_sayfalama_filtreyi_korur(self):
        from .models import Product
        FinancialData.objects.create(code="HAS", name="Has", sell_price=D("6000"))
        for i in range(30):
            Product.objects.create(name=f"Yüzük {i}", weight_gram=D("2"), purity=22)
        yanit = self.client.get(reverse("product_list") + "?ayar=22")
        self.assertEqual(len(yanit.context["urunler"]), 24)
        self.assertContains(yanit, "30 ürün bulundu")
        self.assertContains(yanit, "?ayar=22&amp;sayfa=2")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_ozel_404(self):
        yanit = self.client.get("/olmayan-bir-sayfa/")
        self.assertEqual(yanit.status_code, 404)
        self.assertContains(yanit, "Aradığınız sayfa bulunamadı", status_code=404)

    def test_500_sablonu_bagimsiz_render_olur(self):
        from django.template.loader import render_to_string
        html = render_to_string("500.html")
        self.assertIn("Geçici bir sorun oluştu", html)

    def test_kur_apisi_onbellekli(self):
        FinancialData.objects.create(code="HAS", name="Has", sell_price=D("6000"))
        self.client.get(reverse("rates_api"))
        with self.assertNumQueries(0):
            self.client.get(reverse("rates_api"))

    def test_robots_api_ve_whatsapp_engelli(self):
        metin = self.client.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /api/", metin)
        self.assertIn("Disallow: /whatsapp/", metin)
