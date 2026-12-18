from django.db import migrations, models
import django.db.models.deletion


def associate_reviews(apps, schema_editor):
    Shop = apps.get_model('bookings', 'Shop')
    ShopReview = apps.get_model('bookings', 'ShopReview')
    only_shop_id = Shop.objects.values_list('id', flat=True).first() if Shop.objects.count() == 1 else None
    for review in ShopReview.objects.filter(shop__isnull=True).select_related('booking'):
        if review.booking_id:
            review.shop_id = review.booking.shop_id
        elif only_shop_id:
            review.shop_id = only_shop_id
        if review.shop_id:
            review.save(update_fields=['shop'])


class Migration(migrations.Migration):
    dependencies = [('bookings', '0008_optional_review_booking')]
    operations = [
        migrations.AddField(
            model_name='shopreview', name='shop',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='reviews', to='bookings.shop'),
        ),
        migrations.RunPython(associate_reviews, migrations.RunPython.noop),
    ]
