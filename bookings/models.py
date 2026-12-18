import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.core.validators import FileExtensionValidator
from django.utils import timezone


def trial_expiry():
    return timezone.now() + timedelta(days=14)


def default_open_days():
    return list(range(7))


class Shop(models.Model):
    class PlanStatus(models.TextChoices):
        TRIAL = 'trial', 'Trial'
        ACTIVE = 'active', 'Active'
        PAST_DUE = 'past_due', 'Past due'
        SUSPENDED = 'suspended', 'Suspended'
        CANCELED = 'canceled', 'Canceled'

    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='wash_shop')
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    address = models.CharField(max_length=240, blank=True)
    phone = models.CharField(max_length=32, blank=True)
    logo = models.FileField(upload_to='shops/logos/', blank=True, validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])])
    photo = models.FileField(upload_to='shops/photos/', blank=True, validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])])
    timezone_name = models.CharField(max_length=64, default=settings.TIME_ZONE)
    open_days = models.JSONField(default=default_open_days)
    opens_at = models.TimeField(default='09:00')
    closes_at = models.TimeField(default='18:00')
    interval_minutes = models.PositiveSmallIntegerField(default=30)
    advance_booking_days = models.PositiveSmallIntegerField(default=30)
    currency = models.CharField(max_length=3, default='INR')
    is_open = models.BooleanField(default=True)
    closed_message = models.CharField(max_length=180, blank=True, default='We are temporarily closed. Please check again soon.')
    is_full = models.BooleanField(default=False)
    full_until = models.DateTimeField(null=True, blank=True)
    full_message = models.CharField(max_length=180, blank=True, default='We are currently full. Please check back soon.')
    plan_status = models.CharField(max_length=12, choices=PlanStatus.choices, default=PlanStatus.TRIAL)
    plan_expires_at = models.DateTimeField(default=trial_expiry)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def license_active(self):
        return self.plan_status in {self.PlanStatus.TRIAL, self.PlanStatus.ACTIVE} and self.plan_expires_at > timezone.now()

    @property
    def full_now(self):
        return self.is_full and (self.full_until is None or self.full_until > timezone.now())

    @property
    def accepting_bookings(self):
        return self.is_open and not self.full_now and self.license_active and self.bays.filter(is_active=True).exists()


class ShopPhoto(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='photos')
    image = models.FileField(upload_to='shops/photos/', validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']


class WashBay(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='bays')
    name = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        constraints = [models.UniqueConstraint(fields=['shop', 'name'], name='unique_bay_name_per_shop')]

    def __str__(self):
        return f'{self.shop.name} · {self.name}'


class WashService(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='services')
    name = models.CharField(max_length=90)
    description = models.CharField(max_length=240, blank=True)
    duration_minutes = models.PositiveSmallIntegerField(default=30)
    price_minor = models.PositiveIntegerField(default=0, help_text='Price in the smallest currency unit (paise for INR).')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['price_minor', 'name']
        constraints = [models.UniqueConstraint(fields=['shop', 'name'], name='unique_service_name_per_shop')]

    def __str__(self):
        return f'{self.name} ({self.shop.name})'


class Booking(models.Model):
    class Status(models.TextChoices):
        BOOKED = 'booked', 'Booked'
        IN_PROGRESS = 'in_progress', 'In progress'
        COMPLETED = 'completed', 'Completed'
        CANCELED = 'canceled', 'Canceled'

    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='bookings')
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name='customer_bookings', null=True, blank=True)
    bay = models.ForeignKey(WashBay, on_delete=models.PROTECT, related_name='bookings')
    service = models.ForeignKey(WashService, on_delete=models.PROTECT, related_name='bookings')
    service_name_snapshot = models.CharField(max_length=90, blank=True, default='')
    service_price_minor = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=3, default='INR')
    customer_name = models.CharField(max_length=120)
    customer_email = models.EmailField()
    customer_phone = models.CharField(max_length=32)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.BOOKED)
    customer_note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['starts_at']
        indexes = [models.Index(fields=['shop', 'starts_at', 'status']), models.Index(fields=['bay', 'starts_at', 'ends_at'])]

    def __str__(self):
        return f'{self.customer_name} · {self.starts_at:%Y-%m-%d %H:%M} · {self.shop.name}'


class WalkInSale(models.Model):
    """A shop owner's record of a wash handled in person, outside online booking."""
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='walk_in_sales')
    customer_name = models.CharField(max_length=120, blank=True)
    vehicle_plate = models.CharField(max_length=20, blank=True)
    amount_minor = models.PositiveIntegerField(help_text='Amount in the smallest currency unit.')
    currency = models.CharField(max_length=3, default='INR')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['shop', '-created_at'], name='walkin_shop_created_idx')]

    def __str__(self):
        return f'{self.customer_name or self.vehicle_plate} · {self.shop.name}'


class ShopReview(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name='reviews', null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name='shop_reviews', null=True, blank=True)
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name='review', null=True, blank=True)
    customer_name = models.CharField(max_length=120)
    reviewer_key = models.CharField(max_length=64, null=True, blank=True)
    rating = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=800, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        constraints = [
            models.UniqueConstraint(fields=['shop', 'reviewer_key'], name='unique_shop_browser_review'),
            models.UniqueConstraint(fields=['shop', 'reviewer'], name='unique_shop_account_review'),
        ]

    def __str__(self):
        return f'{self.rating}/5 review for {self.shop.name if self.shop_id else 'unassigned shop'} by {self.customer_name}'
