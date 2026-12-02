from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0011_pricealert'),
    ]

    operations = [
        migrations.AddField(
            model_name='financialdata',
            name='source_updated_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='Kaynak Güncelleme Saati'),
        ),
    ]
