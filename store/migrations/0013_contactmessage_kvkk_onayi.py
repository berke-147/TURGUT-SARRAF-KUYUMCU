from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("store", "0012_financialdata_source_updated_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="contactmessage",
            name="kvkk_onayi",
            field=models.BooleanField(default=False, verbose_name="KVKK metnini onayladı"),
        ),
    ]
