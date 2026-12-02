from django import forms
from django.core import signing
from django.contrib.auth.forms import AuthenticationForm

from .models import (
    Product, News, FinancialData, Category,
    ProductColorOption, ContactMessage, Blog,
    SiteAyarlari, SSS, MusteriYorumu, FiyatAlarmi,
)


class PanelLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({'class': 'panel-input', 'autofocus': True})
        self.fields['password'].widget.attrs.update({'class': 'panel-input'})


class ProductForm(forms.ModelForm):
    """
    Ana ürün formu. Görsel galerisi (ProductImage), renk seçenekleri ve ölçü
    seçenekleri BU formda YOK - onlar panel_views.py içinde product_create/
    product_edit view'ında ayrıca, request.POST/request.FILES üzerinden elle
    işlenir (bkz. o view'lardaki yorumlar). Renk/ölçü ürün bazlı OPSİYONELDİR:
    hiç işaretlenmezse/girilmezse o varyasyon sitede hiç görünmez.
    """
    renkler = forms.MultipleChoiceField(
        choices=ProductColorOption.RENK_SECENEKLERI,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Renk Seçenekleri (opsiyonel)",
    )
    olculer = forms.CharField(
        required=False,
        label="Ölçü Seçenekleri (opsiyonel)",
        help_text="Virgülle ayırarak yaz, ör: 12,13,14,15,16",
        widget=forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'ör. 12,13,14,15,16'}),
    )

    class Meta:
        model = Product
        fields = [
            'name', 'description', 'category', 'sku', 'stone_type',
            'product_type',
            'weight_gram', 'purity', 'labor_cost', 'price_multiplier',
            'fixed_price',
            'is_active', 'in_stock',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'panel-input'}),
            'description': forms.Textarea(attrs={'class': 'panel-input', 'rows': 4}),
            'category': forms.Select(attrs={'class': 'panel-input'}),
            'sku': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'ör. YZK-001'}),
            'stone_type': forms.Select(attrs={'class': 'panel-input'}),
            'product_type': forms.Select(attrs={'class': 'panel-input', 'id': 'id_product_type'}),
            'weight_gram': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.01'}),
            'purity': forms.Select(attrs={'class': 'panel-input'}),
            'labor_cost': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.01'}),
            'price_multiplier': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.0001'}),
            'fixed_price': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.01'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
            'in_stock': forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Düzenleme ekranında mevcut renk seçimlerini işaretli göster.
        if self.instance and self.instance.pk:
            self.fields['renkler'].initial = list(
                self.instance.renk_secenekleri.values_list('renk', flat=True)
            )
            self.fields['olculer'].initial = ', '.join(
                self.instance.olcu_secenekleri.values_list('olcu', flat=True)
            )

    def clean(self):
        cleaned = super().clean()
        urun_tipi = cleaned.get('product_type')

        if urun_tipi == 'iscilikli':
            if cleaned.get('weight_gram') in (None, ''):
                self.add_error('weight_gram', 'İşçilikli ürünlerde gramaj zorunludur.')
            if cleaned.get('purity') in (None, ''):
                self.add_error('purity', 'İşçilikli ürünlerde ayar zorunludur.')
        elif urun_tipi == 'sabit':
            if cleaned.get('fixed_price') in (None, ''):
                self.add_error('fixed_price', 'Sabit fiyatlı ürünlerde satış fiyatı zorunludur.')

        return cleaned

    def clean_olculer(self):
        ham = self.cleaned_data.get('olculer', '')
        parcalar = [p.strip() for p in ham.split(',') if p.strip()]
        # Tekrarları kaldır, sırayı koru.
        gorulmus = []
        for p in parcalar:
            if p not in gorulmus:
                gorulmus.append(p)
        return gorulmus


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'display_order']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'ör. Yüzük, Kolye, Bilezik'}),
            'display_order': forms.NumberInput(attrs={'class': 'panel-input'}),
        }


class BotKorumasi(forms.Form):
    """
    Ziyaretçi formlarına eklenen görünmez spam koruması:
    - Bal küpü: gerçek kullanıcı "website" alanını görmez, botlar doldurur.
    - Formun ne zaman açıldığı (imzalı). Çok hızlı gönderilen form bottur.
    """
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={
        'autocomplete': 'off', 'tabindex': '-1',
    }))
    form_zamani = forms.CharField(required=False, widget=forms.HiddenInput)

    MIN_DOLDURMA_SURESI = 3        # saniye
    MAX_FORM_OMRU = 24 * 60 * 60   # saniye
    IMZA_TUZU = 'iletisim'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields['form_zamani'].initial = signing.TimestampSigner(salt=self.IMZA_TUZU).sign('form')

    def bot_mu(self):
        """
        Bal küpü doluysa ya da form 3 saniyeden kısa sürede / imzasız
        gönderildiyse True. Botlara hata gösterilmez, mesaj sessizce atılır.
        """
        if self.data.get('website'):
            return True
        imza = self.data.get('form_zamani', '')
        signer = signing.TimestampSigner(salt=self.IMZA_TUZU)
        try:
            signer.unsign(imza, max_age=self.MAX_FORM_OMRU)
        except signing.BadSignature:
            return True
        try:
            signer.unsign(imza, max_age=self.MIN_DOLDURMA_SURESI)
            return True  # hâlâ 3 sn'den genç: çok hızlı dolduruldu
        except signing.SignatureExpired:
            return False


class ContactMessageForm(BotKorumasi, forms.ModelForm):
    """
    Site içindeki İletişim & Mağaza sayfasındaki genel iletişim formu.
    KVKK onay kutusu zorunludur; işaretlenmeden mesaj kaydedilmez.
    """

    kvkk_onayi = forms.BooleanField(
        required=True,
        label="KVKK Aydınlatma Metni'ni okudum, kişisel verilerimin talebime yanıt verilmesi amacıyla işlenmesini kabul ediyorum.",
        error_messages={'required': "Mesaj gönderebilmek için KVKK Aydınlatma Metni'ni onaylamalısınız."},
        widget=forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
    )

    class Meta:
        model = ContactMessage
        fields = ['name', 'phone', 'email', 'message', 'kvkk_onayi']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'Ad Soyad'}),
            'phone': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'Telefon (opsiyonel)'}),
            'email': forms.EmailInput(attrs={'class': 'panel-input', 'placeholder': 'E-posta (opsiyonel)'}),
            'message': forms.Textarea(attrs={'class': 'panel-input', 'rows': 5, 'placeholder': 'Mesajınız'}),
        }


_FINANCIAL_WIDGETS = {
    'code': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'ör. GRAM24, USD (boşluksuz, büyük harf)'}),
    'name': forms.TextInput(attrs={'class': 'panel-input'}),
    'buy_price': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.0001'}),
    'sell_price': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.0001'}),
    'buy_multiplier': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.0001'}),
    'sell_multiplier': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.0001'}),
    'display_order': forms.NumberInput(attrs={'class': 'panel-input'}),
    'is_visible': forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
}


class FinancialCreateForm(forms.ModelForm):
    """
    Panelden yeni bir piyasa kalemi (altın/döviz/özel) eklemek için kullanılır.
    Kod, robotun otomatik tanıdığı kodlardan biri DEĞİLSE (ör. HAS, CEYREK, USD
    gibi services.py'de tanımlı olanlar dışında bir şeyse), fiyatı robot ASLA
    güncellemez - burada girdiğin alış/satış fiyatı sabit kalır, elle
    güncellemen gerekir.
    """
    class Meta:
        model = FinancialData
        fields = [
            'code', 'name', 'buy_price', 'sell_price',
            'buy_multiplier', 'sell_multiplier', 'is_visible', 'display_order',
        ]
        widgets = _FINANCIAL_WIDGETS

    def clean_code(self):
        code = self.cleaned_data['code'].strip().upper().replace(' ', '')
        if FinancialData.objects.filter(code=code).exists():
            raise forms.ValidationError('Bu kod zaten kullanılıyor, başka bir kod seç.')
        return code


class FinancialEditForm(forms.ModelForm):
    """
    Panelden mevcut bir kalemi düzenlemek için kullanılır. Kod alanı burada
    YOK - kod, robotun kaydı eşleştirdiği anahtardır, sonradan değiştirilmez.
    Robotun tanıdığı bir kodsa (ör. HAS, CEYREK...) buradan girilen alış/satış
    fiyatı bir sonraki otomatik güncellemede robot tarafından üzerine yazılır;
    çarpanlar, görünürlük ve sıra alanları HER ZAMAN korunur.
    """
    class Meta:
        model = FinancialData
        fields = [
            'name', 'buy_price', 'sell_price',
            'buy_multiplier', 'sell_multiplier', 'is_visible', 'display_order',
        ]
        widgets = _FINANCIAL_WIDGETS


class BlogForm(forms.ModelForm):
    class Meta:
        model = Blog
        fields = ['title', 'excerpt', 'content', 'cover_image', 'display_order', 'is_published']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'panel-input'}),
            'excerpt': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'Boş bırakırsan içerikten otomatik kısaltılır'}),
            'content': forms.Textarea(attrs={'class': 'panel-input', 'rows': 10}),
            'cover_image': forms.ClearableFileInput(attrs={'class': 'panel-input'}),
            'display_order': forms.NumberInput(attrs={'class': 'panel-input'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
        }


class NewsForm(forms.ModelForm):
    class Meta:
        model = News
        fields = ['title', 'content', 'image', 'category', 'is_published']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'panel-input'}),
            'content': forms.Textarea(attrs={'class': 'panel-input', 'rows': 8}),
            'image': forms.ClearableFileInput(attrs={'class': 'panel-input'}),
            'category': forms.Select(attrs={'class': 'panel-input'}),
            'is_published': forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
        }


class _PanelFormu(forms.ModelForm):
    """Tüm alanlara panel-input sınıfını ekler (checkbox'lar hariç)."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for alan in self.fields.values():
            if isinstance(alan.widget, forms.CheckboxInput):
                alan.widget.attrs.setdefault('class', 'panel-checkbox')
            else:
                alan.widget.attrs.setdefault('class', 'panel-input')


class SiteAyarlariForm(_PanelFormu):
    class Meta:
        model = SiteAyarlari
        exclude = ['guncellendi']
        widgets = {
            'calisma_saatleri': forms.Textarea(attrs={'rows': 4}),
            'hakkimizda_metni': forms.Textarea(attrs={'rows': 10}),
            'tatil_baslangic': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'tatil_bitis': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'google_puan': forms.NumberInput(attrs={'step': '0.1', 'min': '1', 'max': '5'}),
        }


class SSSForm(_PanelFormu):
    class Meta:
        model = SSS
        fields = ['soru', 'cevap', 'sira', 'yayinda']
        widgets = {'cevap': forms.Textarea(attrs={'rows': 6})}


class MusteriYorumuForm(_PanelFormu):
    class Meta:
        model = MusteriYorumu
        fields = ['ad', 'puan', 'metin', 'tarih', 'sira', 'yayinda']
        widgets = {
            'metin': forms.Textarea(attrs={'rows': 5}),
            'tarih': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'puan': forms.NumberInput(attrs={'min': '1', 'max': '5'}),
        }

    def clean_puan(self):
        puan = self.cleaned_data['puan']
        if not 1 <= puan <= 5:
            raise forms.ValidationError('Puan 1 ile 5 arasında olmalı.')
        return puan


class FiyatAlarmiForm(BotKorumasi, forms.ModelForm):
    """Ziyaretçinin fiyat alarmı kurduğu form (e-posta veya telefon zorunlu)."""
    IMZA_TUZU = 'fiyat-alarmi'

    code = forms.ChoiceField(label="Altın Türü")
    kvkk_onayi = forms.BooleanField(
        required=True,
        label="KVKK Aydınlatma Metni'ni okudum, alarm bildirimi için iletişim bilgilerimin işlenmesini kabul ediyorum.",
        error_messages={'required': "Alarm kurabilmek için KVKK Aydınlatma Metni'ni onaylamalısınız."},
        widget=forms.CheckboxInput(attrs={'class': 'panel-checkbox'}),
    )

    class Meta:
        model = FiyatAlarmi
        fields = ['code', 'yon', 'hedef_fiyat', 'ad', 'email', 'telefon', 'kvkk_onayi']
        widgets = {
            'yon': forms.Select(attrs={'class': 'panel-input'}),
            'hedef_fiyat': forms.NumberInput(attrs={'class': 'panel-input', 'step': '0.01', 'min': '1',
                                                    'placeholder': 'ör. 3000'}),
            'ad': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': 'Adınız (opsiyonel)'}),
            'email': forms.EmailInput(attrs={'class': 'panel-input', 'placeholder': 'E-posta'}),
            'telefon': forms.TextInput(attrs={'class': 'panel-input', 'placeholder': '05xx xxx xx xx'}),
        }
        labels = {'yon': 'Ne zaman haber verelim?', 'hedef_fiyat': 'Hedef Fiyat (TL)'}

    def __init__(self, *args, kalemler=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.kalem_adlari = {k.code: k.name for k in kalemler}
        self.fields['code'].choices = [(k.code, k.name) for k in kalemler]
        self.fields['code'].widget.attrs['class'] = 'panel-input'

    def clean_hedef_fiyat(self):
        fiyat = self.cleaned_data['hedef_fiyat']
        if fiyat is None or fiyat <= 0:
            raise forms.ValidationError('Geçerli bir fiyat girin.')
        return fiyat

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('email') and not cleaned.get('telefon'):
            raise forms.ValidationError('Size haber verebilmemiz için e-posta veya telefon numarası yazın.')
        return cleaned

    def save(self, commit=True):
        alarm = super().save(commit=False)
        alarm.name = self.kalem_adlari.get(alarm.code, alarm.code)
        if commit:
            alarm.save()
        return alarm
