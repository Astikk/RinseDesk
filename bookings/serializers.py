from decimal import Decimal

from rest_framework import serializers
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import Booking, Shop, WalkInSale, WashBay, WashService


class PublicServiceSerializer(serializers.ModelSerializer):
    price = serializers.SerializerMethodField()

    class Meta:
        model = WashService
        fields = ('id', 'name', 'description', 'duration_minutes', 'price', 'is_active')

    def get_price(self, obj):
        return {'amount_minor': obj.price_minor, 'currency': obj.shop.currency}


class PublicShopSerializer(serializers.ModelSerializer):
    services = serializers.SerializerMethodField()
    accepting_bookings = serializers.BooleanField(read_only=True)
    full_now = serializers.BooleanField(read_only=True)
    photos = serializers.SerializerMethodField()

    class Meta:
        model = Shop
        fields = ('id', 'name', 'slug', 'address', 'phone', 'logo', 'photos', 'timezone_name', 'opens_at', 'closes_at',
                  'open_days', 'interval_minutes', 'advance_booking_days', 'currency', 'is_open', 'closed_message', 'full_now', 'full_until', 'full_message',
                  'accepting_bookings', 'services')

    def get_photos(self, obj):
        return [photo.image.url for photo in obj.photos.all()]

    def get_services(self, obj):
        return PublicServiceSerializer(obj.services.filter(is_active=True), many=True).data


class OwnerShopSerializer(serializers.ModelSerializer):
    license_active = serializers.BooleanField(read_only=True)
    plan_status = serializers.CharField(read_only=True)
    plan_expires_at = serializers.DateTimeField(read_only=True)
    full_now = serializers.BooleanField(read_only=True)
    slug = serializers.SlugField(read_only=True)
    logo = serializers.FileField(required=False, allow_null=True)
    photos = serializers.SerializerMethodField()

    class Meta:
        model = Shop
        fields = ('name', 'slug', 'address', 'phone', 'logo', 'photos', 'timezone_name', 'opens_at', 'closes_at',
                  'open_days', 'interval_minutes', 'advance_booking_days', 'currency', 'is_open', 'closed_message',
                  'is_full', 'full_until', 'full_message', 'full_now', 'license_active', 'plan_status', 'plan_expires_at')

    def get_photos(self, obj):
        return [{'id': photo.id, 'url': photo.image.url} for photo in obj.photos.all()]

    def validate(self, attrs):
        opens = attrs.get('opens_at', getattr(self.instance, 'opens_at', None))
        closes = attrs.get('closes_at', getattr(self.instance, 'closes_at', None))
        if opens and closes and closes <= opens:
            raise serializers.ValidationError({'closes_at': 'Closing time must be later than opening time.'})
        if 'interval_minutes' in attrs and not 10 <= attrs['interval_minutes'] <= 180:
            raise serializers.ValidationError({'interval_minutes': 'Choose an interval from 10 to 180 minutes.'})
        if 'advance_booking_days' in attrs and not 1 <= attrs['advance_booking_days'] <= 90:
            raise serializers.ValidationError({'advance_booking_days': 'Advance booking must be between 1 and 90 days.'})
        return attrs

    def validate_timezone_name(self, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise serializers.ValidationError('Choose a valid IANA time zone, such as Asia/Kolkata.')
        return value

    def validate_currency(self, value):
        value = value.upper()
        if len(value) != 3 or not value.isalpha():
            raise serializers.ValidationError('Use a three-letter currency code, such as INR or USD.')
        if self.instance and value != self.instance.currency and (
            self.instance.bookings.exists() or self.instance.walk_in_sales.exists()
        ):
            raise serializers.ValidationError('Currency cannot be changed after sales or bookings have been recorded.')
        return value

    def validate_open_days(self, value):
        if not isinstance(value, list) or any(type(day) is not int or day < 0 or day > 6 for day in value):
            raise serializers.ValidationError('Choose one or more weekdays from Monday (0) to Sunday (6).')
        if not value:
            raise serializers.ValidationError('Select at least one open day. Use the shop status control to close bookings temporarily.')
        if len(set(value)) != len(value):
            raise serializers.ValidationError('Each weekday can only be selected once.')
        return sorted(value)


class WashServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = WashService
        fields = ('id', 'name', 'description', 'duration_minutes', 'price_minor', 'is_active')
        read_only_fields = ('id',)

    def validate_duration_minutes(self, value):
        if not 10 <= value <= 360:
            raise serializers.ValidationError('Service duration must be between 10 and 360 minutes.')
        return value


class WashBaySerializer(serializers.ModelSerializer):
    booking_count = serializers.SerializerMethodField()

    class Meta:
        model = WashBay
        fields = ('id', 'name', 'is_active', 'booking_count')
        read_only_fields = ('id', 'booking_count')

    def get_booking_count(self, obj):
        return obj.bookings.count()


class BookingCreateSerializer(serializers.Serializer):
    shop = serializers.SlugField(max_length=140)
    service_id = serializers.IntegerField(min_value=1)
    starts_at = serializers.DateTimeField()
    customer_name = serializers.CharField(max_length=120, trim_whitespace=True)
    customer_email = serializers.EmailField(max_length=254)
    customer_phone = serializers.CharField(max_length=32, trim_whitespace=True)
    customer_note = serializers.CharField(max_length=300, required=False, allow_blank=True, trim_whitespace=True)

    def validate_customer_phone(self, value):
        digits = ''.join(c for c in value if c.isdigit())
        if len(digits) < 7:
            raise serializers.ValidationError('Enter a valid phone number.')
        return value


class OwnerBookingSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source='service_name_snapshot', read_only=True)
    service_price_minor = serializers.IntegerField(read_only=True)
    bay_name = serializers.CharField(source='bay.name', read_only=True)

    class Meta:
        model = Booking
        fields = ('id', 'reference', 'customer_name', 'customer_email', 'customer_phone', 'customer_note',
                  'service_name', 'service_price_minor', 'bay_name', 'starts_at', 'ends_at', 'status')


class WalkInSaleSerializer(serializers.ModelSerializer):
    amount = serializers.SerializerMethodField()

    class Meta:
        model = WalkInSale
        fields = ('id', 'customer_name', 'vehicle_plate', 'amount_minor', 'amount', 'currency', 'created_at')

    def get_amount(self, obj):
        return str(Decimal(obj.amount_minor) / Decimal(100))


class WalkInSaleCreateSerializer(serializers.Serializer):
    customer_name = serializers.CharField(max_length=120, required=False, allow_blank=True, trim_whitespace=True)
    vehicle_plate = serializers.CharField(max_length=20, required=False, allow_blank=True, trim_whitespace=True)
    amount = serializers.DecimalField(max_digits=9, decimal_places=2, min_value=Decimal('0.01'))

    def validate(self, attrs):
        attrs['vehicle_plate'] = attrs.get('vehicle_plate', getattr(self.instance, 'vehicle_plate', '')).upper()
        if not attrs.get('customer_name', getattr(self.instance, 'customer_name', '')) and not attrs['vehicle_plate']:
            raise serializers.ValidationError('Enter a customer name or vehicle plate number.')
        return attrs

    def create(self, validated_data):
        amount_minor = int(validated_data.pop('amount') * 100)
        return WalkInSale.objects.create(amount_minor=amount_minor, **validated_data)

    def update(self, instance, validated_data):
        amount = validated_data.pop('amount', None)
        if amount is not None:
            validated_data['amount_minor'] = int(amount * 100)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        return instance
