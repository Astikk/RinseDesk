from django.db import migrations, models

def populate_updated_at(apps, schema_editor):
    from django.utils import timezone
    Review = apps.get_model('bookings', 'ShopReview')
    Review.objects.filter(updated_at__isnull=True).update(updated_at=timezone.now())


class Migration(migrations.Migration):
    dependencies = [('bookings', '0009_shopreview_shop')]
    operations = [
        migrations.AddField(model_name='shopreview', name='reviewer_key', field=models.CharField(blank=True, max_length=64, null=True)),
        migrations.AddField(model_name='shopreview', name='updated_at', field=models.DateTimeField(auto_now=True, null=True)),
        migrations.RunPython(populate_updated_at, migrations.RunPython.noop),
        migrations.AlterField(model_name='shopreview', name='updated_at', field=models.DateTimeField(auto_now=True)),
        migrations.AddConstraint(model_name='shopreview', constraint=models.UniqueConstraint(fields=('shop', 'reviewer_key'), name='unique_shop_browser_review')),
    ]
