from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('bookings', '0006_shopreview')]
    operations = [
        migrations.AddField(model_name='shop', name='is_full', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='shop', name='full_until', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='shop', name='full_message', field=models.CharField(blank=True, default='We are currently full. Please check back soon.', max_length=180)),
    ]
