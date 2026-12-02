"""
SSS sayfası boş açılmasın diye başlangıç soruları. Panelden (Sıkça Sorulan
Sorular) düzenlenebilir, silinebilir. Mevcut kayıt varsa hiçbir şey eklemez.
"""
from django.db import migrations

SORULAR = [
    ("22 ayar ile 24 ayar altın arasındaki fark nedir?",
     "Ayar, altının saflığını gösterir. 24 ayar (has altın) neredeyse saf altındır ve binde 995 ve üzeri altın içerir. "
     "22 ayarın binde 916'sı altındır; kalan kısım altını sertleştiren diğer metallerdir. Bu yüzden bilezik gibi "
     "günlük takılan ürünlerde 22 ayar, takı ve mücevherde ise 14 ayar daha çok tercih edilir."),
    ("İşçilik ücreti nedir, fiyata nasıl yansır?",
     "Takının fiyatı, içindeki altının gram değeri ile ustalık, tasarım ve üretim emeğini karşılayan işçilik ücretinden "
     "oluşur. Sitemizdeki ürün fiyatları güncel has altın kuru, ürünün gramı, ayarı ve işçiliği üzerinden anlık "
     "hesaplanır."),
    ("Sitedeki fiyatlar kesin mi?",
     "Fiyatlar Kapalı Çarşı piyasa verilerine göre otomatik güncellenir ve bilgilendirme amaçlıdır. Altın fiyatı gün "
     "içinde sürekli değiştiği için kesin fiyat, mağazamızda işlem anındaki kura göre belirlenir."),
    ("Aldığım ürünün faturası ve garantisi var mı?",
     "Evet. Mağazamızdan aldığınız tüm ürünler faturalı satılır. Ürünlerimiz ayar ve işçilik yönünden garantilidir; "
     "ürününüzle ilgili her konuda mağazamıza başvurabilirsiniz."),
    ("Elimdeki altını bozdurabilir miyim?",
     "Evet. Bilezik, takı, çeyrek, yarım, tam, cumhuriyet altını ve hurda altınlarınızı güncel alış fiyatından alıyoruz. "
     "Altınınızın ayarı mağazada sizin gözünüzün önünde test edilir, tartılır ve ödemeniz hemen yapılır. "
     "Ayrıntılar için Hurda Altın / Bozdurma sayfamıza bakabilirsiniz."),
    ("Bozdururken altınımın ayarı nasıl belirleniyor?",
     "Altınınız mağazamızda mihenk taşı ve ayar testiyle, sizin önünüzde kontrol edilir; ardından hassas terazide "
     "tartılır. Ödeme, belirlenen ayar ve gram üzerinden günün alış fiyatıyla hesaplanır."),
    ("Ürünü mağazada görmek için ayırtabilir miyim?",
     "Evet. Ürün sayfasındaki \"Mağazada Ayırt\" düğmesiyle bize WhatsApp'tan yazabilirsiniz. Ürünü sizin için "
     "ayırır, uygun olduğunuz gün ve saatte mağazamızda göstermek üzere hazırlarız."),
    ("Yüzük ölçümü nasıl öğrenebilirim?",
     "En doğru ölçüm mağazamızda ölçü halkalarıyla yapılır. Ürün sayfasında ölçü seçeneği varsa seçip WhatsApp'tan "
     "bize iletebilirsiniz; ölçü değişikliği gereken ürünlerde yardımcı oluruz."),
]


def ekle(apps, schema_editor):
    SSS = apps.get_model('store', 'SSS')
    if SSS.objects.exists():
        return
    for sira, (soru, cevap) in enumerate(SORULAR, start=1):
        SSS.objects.create(soru=soru, cevap=cevap, sira=sira * 10, yayinda=True)


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0014_site_ayarlari_sss_yorum_alarm'),
    ]

    operations = [
        migrations.RunPython(ekle, migrations.RunPython.noop),
    ]
