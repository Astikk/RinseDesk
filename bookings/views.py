from datetime import date, datetime, timedelta
import hashlib
from io import BytesIO
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django import forms
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.text import slugify
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .models import Booking, Shop, ShopPhoto, ShopReview, WashBay, WashService
from .permissions import IsShopOwner
from .serializers import (BookingCreateSerializer, OwnerBookingSerializer, OwnerShopSerializer,
                          PublicShopSerializer, WalkInSaleCreateSerializer, WalkInSaleSerializer,
                          WashBaySerializer, WashServiceSerializer)


def full_notice(shop):
    if not shop.full_now:
        return ''
    if shop.full_until is None:
        return 'Online bookings are paused. Please check back soon.'
    seconds = max(0, (shop.full_until - timezone.now()).total_seconds())
    minutes = max(1, int((seconds + 59) // 60))
    wait = f'{minutes} minute' + ('s' if minutes != 1 else '') if minutes < 60 else f'{(minutes + 59) // 60} hour' + ('s' if (minutes + 59) // 60 != 1 else '')
    return f'Online bookings resume in about {wait}.'


def licensed_shops():
    return Shop.objects.filter(plan_status__in=[Shop.PlanStatus.TRIAL, Shop.PlanStatus.ACTIVE],
                               plan_expires_at__gt=timezone.now())


def public_shop_or_404(slug):
    return get_object_or_404(licensed_shops().prefetch_related('services', 'bays'), slug=slug)


@ensure_csrf_cookie
def home(request):
    return render(request, 'bookings/home.html')


@ensure_csrf_cookie
def manage_booking_page(request):
    return render(request, 'bookings/manage_booking.html')


@login_required
def customer_booking_history(request):
    if request.user.is_superuser or hasattr(request.user, 'wash_shop'):
        raise PermissionDenied
    bookings = request.user.customer_bookings.select_related('shop').order_by('-starts_at', '-id')
    page_obj = Paginator(bookings, 20).get_page(request.GET.get('page'))
    return render(request, 'bookings/customer_bookings.html', {'page_obj':page_obj})


@ensure_csrf_cookie
def shop_page(request, slug):
    shop = get_object_or_404(Shop.objects.prefetch_related('services', 'bays'), slug=slug)
    if not shop.license_active:
        return render(request, 'bookings/shop_expired.html', {'shop': shop}, status=200)
    return render(request, 'bookings/shop.html', {'shop': shop})


@login_required
def shop_qr_code(request):
    shop = get_object_or_404(Shop, owner=request.user)
    import segno
    public_url = request.build_absolute_uri(reverse('shop_page', kwargs={'slug': shop.slug}))
    image = BytesIO()
    segno.make(public_url, error='m').save(image, kind='svg', scale=5, border=2)
    return HttpResponse(image.getvalue(), content_type='image/svg+xml')


@login_required
def owner_dashboard(request):
    if not hasattr(request.user, 'wash_shop'):
        messages.info(request, 'Create a shop profile to open your dashboard.')
        return redirect('home')
    shop = request.user.wash_shop
    expired = not shop.license_active and shop.plan_status in {Shop.PlanStatus.TRIAL, Shop.PlanStatus.ACTIVE}
    return render(request, 'bookings/owner.html', {'shop': shop, 'plan_expired': expired})


@login_required
def post_login(request):
    if request.user.is_superuser:
        return redirect('platform_dashboard')
    if hasattr(request.user, 'wash_shop'):
        return redirect('owner_dashboard')
    return redirect('home')


@login_required
def platform_dashboard(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    if request.method == 'POST':
        shop_id = request.POST.get('shop_id')
        action = request.POST.get('action')
        with transaction.atomic():
            shop = get_object_or_404(Shop.objects.select_for_update(), pk=shop_id)
            if action == 'renew':
                shop.plan_status = Shop.PlanStatus.ACTIVE
                shop.plan_expires_at = max(shop.plan_expires_at, timezone.now()) + timedelta(days=365)
                notice = f'{shop.name} annual access renewed for one year.'
            elif action == 'suspend':
                shop.plan_status = Shop.PlanStatus.SUSPENDED
                notice = f'{shop.name} access suspended.'
            elif action == 'restore':
                if shop.plan_status != Shop.PlanStatus.SUSPENDED:
                    raise Http404
                shop.plan_status = Shop.PlanStatus.ACTIVE
                notice = f'{shop.name} restored with its existing expiry date.'
            else:
                raise Http404
            shop.save(update_fields=['plan_status', 'plan_expires_at'])
        messages.success(request, notice)
        return redirect('platform_dashboard')

    now = timezone.now()
    shops = Shop.objects.select_related('owner').annotate(
        booking_count=Count('bookings', distinct=True),
        active_bay_count=Count('bays', filter=Q(bays__is_active=True), distinct=True),
    ).order_by('plan_expires_at', 'name')
    term = request.GET.get('q', '').strip()[:100]
    plan_filter = request.GET.get('plan', '')
    if term:
        shops = shops.filter(Q(name__icontains=term) | Q(slug__icontains=term) |
                             Q(owner__username__icontains=term) | Q(owner__email__icontains=term))
    valid_plans = {choice[0] for choice in Shop.PlanStatus.choices}
    if plan_filter in valid_plans:
        shops = shops.filter(plan_status=plan_filter)
    page_obj = Paginator(shops, 50).get_page(request.GET.get('page'))
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    context = {
        'page_obj': page_obj,
        'search_term': term,
        'plan_filter': plan_filter,
        'plan_choices': Shop.PlanStatus.choices,
        'total_shops': Shop.objects.count(),
        'active_licenses': Shop.objects.filter(plan_status=Shop.PlanStatus.ACTIVE, plan_expires_at__gt=now).count(),
        'trial_shops': Shop.objects.filter(plan_status=Shop.PlanStatus.TRIAL, plan_expires_at__gt=now).count(),
        'suspended_shops': Shop.objects.filter(plan_status=Shop.PlanStatus.SUSPENDED).count(),
        'open_shops': licensed_shops().filter(is_open=True, bays__is_active=True).distinct().count(),
        'bookings_this_month': Booking.objects.filter(created_at__gte=month_start).count(),
        'expiring_soon': Shop.objects.filter(plan_status__in=[Shop.PlanStatus.ACTIVE, Shop.PlanStatus.TRIAL],
                                             plan_expires_at__gt=now,
                                             plan_expires_at__lte=now + timedelta(days=30)).count(),
    }
    return render(request, 'bookings/platform.html', context)


class ShopRegistrationForm(forms.Form):
    username = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=254, required=True)
    shop_name = forms.CharField(max_length=120, required=True)
    phone = forms.CharField(max_length=32, required=False)
    address = forms.CharField(max_length=240, required=False)
    password1 = forms.CharField(label='Password', strip=False, widget=forms.PasswordInput(attrs={'autocomplete':'new-password'}))
    password2 = forms.CharField(label='Confirm password', strip=False, widget=forms.PasswordInput(attrs={'autocomplete':'new-password'}))

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('That username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account already uses this email.')
        return email

    def clean(self):
        cleaned = super().clean()
        password1, password2 = cleaned.get('password1'), cleaned.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'The two passwords did not match.')
        if password1:
            candidate = User(username=cleaned.get('username', ''), email=cleaned.get('email', ''))
            try:
                validate_password(password1, user=candidate)
            except ValidationError as error:
                self.add_error('password1', error)
        return cleaned

    def save(self):
        user = User(username=self.cleaned_data['username'], email=self.cleaned_data['email'])
        user.set_password(self.cleaned_data['password1'])
        user.save()
        return user


def register_shop(request):
    if request.user.is_authenticated:
        return redirect('owner_dashboard') if hasattr(request.user, 'wash_shop') else redirect('home')
    form = ShopRegistrationForm(request.POST or None)
    if request.method == 'POST' and not rate_limit(request, 'shop-signup', 5, 3600):
        return HttpResponse('Too many account setup attempts. Please try again later.', status=429)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            base = slugify(form.cleaned_data['shop_name'])[:110] or f'shop-{user.pk}'
            slug = base
            suffix = 2
            while Shop.objects.filter(slug=slug).exists():
                slug = f'{base}-{suffix}'
                suffix += 1
            shop = Shop.objects.create(owner=user, name=form.cleaned_data['shop_name'].strip(), slug=slug,
                                       phone=form.cleaned_data['phone'].strip(), address=form.cleaned_data['address'].strip())
            WashBay.objects.create(shop=shop, name='Bay 1')
            WashService.objects.create(shop=shop, name='Exterior wash', description='A quick exterior clean.',
                                       duration_minutes=30, price_minor=49900)
        login(request, user)
        messages.success(request, 'Your shop is ready. Add your services and opening hours in the dashboard.')
        return redirect('owner_dashboard')
    return render(request, 'bookings/register.html', {'form': form})


class CustomerRegistrationForm(ShopRegistrationForm):
    shop_name = None
    phone = None
    address = None


def register_customer(request):
    if request.user.is_authenticated:
        return redirect('home')
    form = CustomerRegistrationForm(request.POST or None)
    if request.method == 'POST' and not rate_limit(request, 'customer-signup', 5, 3600):
        return HttpResponse('Too many account setup attempts. Please try again later.', status=429)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            Booking.objects.filter(customer__isnull=True, customer_email__iexact=user.email).update(customer=user)
        login(request, user)
        messages.success(request, 'Your customer account is ready. You can now leave and update reviews.')
        next_url = request.GET.get('next', '')
        if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(next_url)
        return redirect('home')
    return render(request, 'bookings/register_customer.html', {'form': form})


def rate_limit(request, scope, limit, seconds):
    identity = f'{scope}:{request.META.get("REMOTE_ADDR", "unknown")}'
    key = 'rate:' + hashlib.sha256(identity.encode()).hexdigest()
    if not cache.add(key, 1, timeout=seconds):
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=seconds)
    return cache.get(key, 0) <= limit


class ProtectedLoginView(LoginView):
    template_name = 'bookings/login.html'

    def dispatch(self, request, *args, **kwargs):
        raw = f'{request.META.get("REMOTE_ADDR", "unknown")}:{request.POST.get("username", "").strip().casefold()}'
        self.attempt_key = 'login:' + hashlib.sha256(raw.encode()).hexdigest()
        if cache.get(self.attempt_key, 0) >= 10:
            return HttpResponse('Too many sign-in attempts. Please wait 15 minutes and try again.', status=429)
        return super().dispatch(request, *args, **kwargs)

    def form_invalid(self, form):
        try:
            cache.incr(self.attempt_key)
        except ValueError:
            cache.set(self.attempt_key, 1, timeout=900)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self.attempt_key)
        return super().form_valid(form)


class BookingThrottle(AnonRateThrottle):
    scope = 'bookings'

    def get_cache_key(self, request, view):
        email = str(request.data.get('customer_email', '')).strip().casefold()
        identity = f'{self.get_ident(request)}:{email}'
        return self.cache_format % {'scope': self.scope, 'ident': hashlib.sha256(identity.encode()).hexdigest()}


class BookingIPThrottle(AnonRateThrottle):
    scope = 'booking_ip'


class BookingManageThrottle(AnonRateThrottle):
    scope = 'booking_manage'


class ManageBookingAPI(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [BookingManageThrottle]

    @method_decorator(csrf_protect)
    def post(self, request):
        reference = str(request.data.get('reference', '')).strip()
        email = str(request.data.get('email', '')).strip().lower()
        action = str(request.data.get('action', 'lookup'))
        with transaction.atomic():
            booking = Booking.objects.select_for_update().filter(reference=reference, customer_email__iexact=email).select_related('shop').first()
            if not booking:
                return Response({'detail': 'We could not find a booking with those details.'}, status=404)
            if action == 'cancel':
                if booking.status != Booking.Status.BOOKED or booking.starts_at <= timezone.now():
                    return Response({'detail': 'This booking can no longer be canceled online. Please contact the shop.'}, status=409)
                booking.status = Booking.Status.CANCELED
                booking.save(update_fields=['status'])
            elif action != 'lookup':
                return Response({'action': ['Choose lookup or cancel.']}, status=400)
        return Response({'reference': str(booking.reference), 'shop': booking.shop.name,
                         'service': booking.service_name_snapshot, 'starts_at': booking.starts_at.isoformat(),
                         'status': booking.status, 'can_cancel': booking.status == Booking.Status.BOOKED and booking.starts_at > timezone.now()})


class PublicShopListAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        shops = licensed_shops().prefetch_related('services').order_by('name')
        search = request.query_params.get('q', '').strip()[:100]
        if search:
            shops = shops.filter(Q(name__icontains=search) | Q(address__icontains=search))
        paginator = Paginator(shops, 20)
        try:
            page = paginator.page(max(1, int(request.query_params.get('page', '1'))))
        except (TypeError, ValueError):
            page = paginator.page(1)
        return Response({'results': PublicShopSerializer(page.object_list, many=True).data,
                         'page': page.number, 'has_more': page.has_next()})


class PublicShopAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        shop = public_shop_or_404(slug)
        return Response(PublicShopSerializer(shop).data)


class AvailabilityAPI(APIView):
    permission_classes = [AllowAny]

    def get(self, request, slug):
        shop = public_shop_or_404(slug)
        raw_day = request.query_params.get('date', '')
        try:
            day = date.fromisoformat(raw_day) if raw_day else timezone.localdate()
            tz = ZoneInfo(shop.timezone_name)
        except (ValueError, ZoneInfoNotFoundError):
            return Response({'date': ['Use YYYY-MM-DD and a valid shop time zone.']}, status=400)
        today = timezone.localdate(timezone=tz)
        if day < today or day > today + timedelta(days=shop.advance_booking_days):
            return Response({'date': day.isoformat(), 'slots': [], 'message': 'Choose a date within the booking window.'})
        if day.weekday() not in shop.open_days:
            return Response({'date': day.isoformat(), 'is_open': False, 'message': 'This shop is closed on that day.', 'slots': []})
        service_id = request.query_params.get('service')
        if service_id:
            try:
                service_id = int(service_id)
            except (TypeError, ValueError):
                return Response({'service': ['Choose a valid service.']}, status=400)
        service = get_object_or_404(shop.services.filter(is_active=True), pk=service_id) if service_id else shop.services.filter(is_active=True).first()
        if not service:
            return Response({'date': day.isoformat(), 'slots': [], 'message': 'This shop has no active wash services.'})
        if not shop.accepting_bookings:
            message = full_notice(shop) if shop.full_now else shop.closed_message
            return Response({'date': day.isoformat(), 'is_open': False, 'full_now': shop.full_now, 'message': message, 'slots': []})
        opening = datetime.combine(day, shop.opens_at, tzinfo=tz)
        closing = datetime.combine(day, shop.closes_at, tzinfo=tz)
        duration = timedelta(minutes=service.duration_minutes)
        slots = []
        start = opening
        now = timezone.now().astimezone(tz)
        active_bays = list(shop.bays.filter(is_active=True))
        booked_starts = set(Booking.objects.filter(
            shop=shop,
            status__in=[Booking.Status.BOOKED, Booking.Status.IN_PROGRESS],
            starts_at__gte=opening,
            starts_at__lt=closing,
        ).values_list('starts_at', flat=True))
        while start + duration <= closing:
            end = start + duration
            available = 0
            already_booked = start in booked_starts
            if start > now and not already_booked:
                for bay in active_bays:
                    conflict = Booking.objects.filter(bay=bay, status__in=[Booking.Status.BOOKED, Booking.Status.IN_PROGRESS],
                                                      starts_at__lt=end, ends_at__gt=start).exists()
                    if not conflict:
                        available += 1
            slots.append({'starts_at': start.isoformat(), 'local_time': start.strftime('%H:%M'),
                          'available_bays': available, 'open': available > 0, 'booked': already_booked})
            start += timedelta(minutes=shop.interval_minutes)
        return Response({'date': day.isoformat(), 'is_open': shop.is_open and shop.license_active and not shop.full_now,
                         'full_now': shop.full_now, 'message': full_notice(shop) if shop.full_now else ('' if shop.is_open else shop.closed_message),
                         'service': {'id': service.id, 'name': service.name, 'duration_minutes': service.duration_minutes,
                                     'price_minor': service.price_minor, 'currency': shop.currency}, 'slots': slots})


@method_decorator(csrf_protect, name='dispatch')
class CreateBookingAPI(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [BookingThrottle, BookingIPThrottle]

    def post(self, request):
        serializer = BookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        customer_user = request.user if request.user.is_authenticated and not request.user.is_superuser and not hasattr(request.user, 'wash_shop') else None
        if customer_user:
            account_email = customer_user.email.strip().lower()
            if not account_email or data['customer_email'].strip().lower() != account_email:
                return Response({'customer_email': ['Use the email address on your signed-in customer account.']}, status=400)
            data['customer_name'] = customer_user.get_full_name().strip() or customer_user.get_username()
        shop = get_object_or_404(licensed_shops(), slug=data['shop'])
        with transaction.atomic():
            # Serialize booking and shop-close changes on the tenant row in PostgreSQL.
            shop = Shop.objects.select_for_update().get(pk=shop.pk)
            if not shop.license_active or not shop.is_open or shop.full_now or not shop.bays.filter(is_active=True).exists():
                message = full_notice(shop) if shop.full_now else shop.closed_message
                return Response({'detail': message}, status=status.HTTP_409_CONFLICT)
            try:
                tz = ZoneInfo(shop.timezone_name)
            except ZoneInfoNotFoundError:
                return Response({'detail': 'This shop has an invalid time zone. Please contact the shop.'}, status=400)
            service = get_object_or_404(shop.services.select_for_update().filter(is_active=True), pk=data['service_id'])
            start = data['starts_at'].astimezone(tz)
            today = timezone.localdate(timezone=tz)
            if start.date() < today or start.date() > today + timedelta(days=shop.advance_booking_days):
                return Response({'detail': 'That date is outside the advance-booking window.'}, status=400)
            if start.weekday() not in shop.open_days:
                return Response({'detail': 'This shop is closed on that day.'}, status=400)
            if start.second or start.microsecond:
                return Response({'detail': 'Choose one of the listed start times.'}, status=400)
            opening = datetime.combine(start.date(), shop.opens_at, tzinfo=tz)
            closing = datetime.combine(start.date(), shop.closes_at, tzinfo=tz)
            minutes_since_open = int((start - opening).total_seconds() // 60)
            end = start + timedelta(minutes=service.duration_minutes)
            if start < opening or end > closing or minutes_since_open < 0 or minutes_since_open % shop.interval_minutes:
                return Response({'detail': 'Choose one of the currently listed start times.'}, status=400)
            if start <= timezone.now().astimezone(tz):
                return Response({'detail': 'Choose a future start time.'}, status=400)
            if Booking.objects.filter(shop=shop, starts_at=start,
                                      status__in=[Booking.Status.BOOKED, Booking.Status.IN_PROGRESS]).exists():
                return Response({'detail': 'That start time is already booked. Please choose another time.'},
                                status=status.HTTP_409_CONFLICT)
            chosen = None
            bays = shop.bays.filter(is_active=True).order_by('id')
            for bay in bays.select_for_update():
                overlaps = Booking.objects.filter(bay=bay, status__in=[Booking.Status.BOOKED, Booking.Status.IN_PROGRESS],
                                                  starts_at__lt=end, ends_at__gt=start).exists()
                if not overlaps:
                    chosen = bay
                    break
            if chosen is None:
                return Response({'detail': 'That slot was just taken. Please pick another time.'}, status=status.HTTP_409_CONFLICT)
            booking = Booking.objects.create(shop=shop, bay=chosen, service=service,
                customer=customer_user,
                service_name_snapshot=service.name, service_price_minor=service.price_minor, currency=shop.currency,
                customer_name=data['customer_name'], customer_email=data['customer_email'],
                customer_phone=data['customer_phone'], customer_note=data.get('customer_note', ''),
                starts_at=start, ends_at=end)
        return Response({'reference': str(booking.reference), 'shop': shop.name, 'service': service.name,
                         'starts_at': booking.starts_at.isoformat(), 'bay': chosen.name,
                         'message': 'Booking confirmed.'}, status=status.HTTP_201_CREATED)


class ReviewThrottle(AnonRateThrottle):
    scope = 'reviews'

    def get_cache_key(self, request, view):
        identity = f'{self.get_ident(request)}:{request.user.pk if request.user.is_authenticated else "anonymous"}'
        return self.cache_format % {'scope': self.scope, 'ident': hashlib.sha256(identity.encode()).hexdigest()}


class ShopReviewsAPI(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ReviewThrottle]

    def get(self, request, slug):
        shop = get_object_or_404(licensed_shops(), slug=slug)
        reviews = list(ShopReview.objects.filter(shop=shop).select_related('booking', 'reviewer').order_by('-updated_at', '-id')[:200])
        items = []
        for review in reviews:
            customer = review.customer_name or (review.booking.customer_name if review.booking_id else 'Customer')
            items.append({'rating': review.rating, 'comment': review.comment, 'created_at': review.created_at.isoformat(),
                          'updated_at': review.updated_at.isoformat(), 'customer': customer})
        count = len(items)
        average = round(sum(item['rating'] for item in items) / count, 1) if count else None
        mine = ShopReview.objects.filter(shop=shop, reviewer=request.user).first() if request.user.is_authenticated else None
        return Response({'count': count, 'average': average, 'reviews': items, 'my_review': ({'rating': mine.rating, 'comment': mine.comment, 'customer': mine.customer_name, 'updated_at': mine.updated_at.isoformat()} if mine else None)})

    def post(self, request, slug):
        if not request.user.is_authenticated or hasattr(request.user, 'wash_shop') or request.user.is_superuser:
            return Response({'detail': 'Create a customer account or sign in to leave a review.'}, status=401)
        shop = get_object_or_404(licensed_shops(), slug=slug)
        reference = str(request.data.get('reference', '')).strip()
        customer_name = (request.user.get_full_name().strip() or request.user.get_username())[:120]
        comment = str(request.data.get('comment', '')).strip()
        try:
            rating = int(request.data.get('rating', 0))
        except (TypeError, ValueError):
            rating = 0
        existing_review = ShopReview.objects.filter(shop=shop, reviewer=request.user).first()
        if existing_review:
            customer_name = existing_review.customer_name
        if not 1 <= rating <= 5:
            return Response({'rating': ['Choose a rating from 1 to 5.']}, status=400)
        if len(comment) > 800:
            return Response({'comment': ['Keep your review under 800 characters.']}, status=400)
        booking = None
        if reference:
            booking = get_object_or_404(Booking, reference=reference, shop=shop)
            if booking.status != Booking.Status.COMPLETED:
                return Response({'detail': 'You can leave a verified review after the shop marks your wash complete.'}, status=400)
            if ShopReview.objects.filter(booking=booking).exclude(pk=existing_review.pk if existing_review else None).exists():
                return Response({'detail': 'A review has already been submitted for this booking.'}, status=409)
        if existing_review:
            review = existing_review
            if booking is not None:
                review.booking = booking
            review.rating = rating
            review.comment = comment
            review.save(update_fields=('booking', 'rating', 'comment', 'updated_at'))
            created = False
        else:
            review = ShopReview.objects.create(shop=shop, reviewer=request.user, booking=booking,
                                              customer_name=customer_name, rating=rating, comment=comment)
            created = True
        return Response({'rating': review.rating, 'comment': review.comment, 'created_at': review.created_at.isoformat(),
                         'customer': review.customer_name, 'updated_at': review.updated_at.isoformat(), 'updated': not created}, status=201)


class OwnerShopAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def get(self, request):
        return Response(OwnerShopSerializer(request.user.wash_shop).data)

    def patch(self, request):
        shop = request.user.wash_shop
        uploads = request.FILES.getlist('photos')
        logo = request.FILES.get('logo')
        if len(uploads) > 12:
            return Response({'photos': ['Upload no more than 12 photos at a time.']}, status=400)
        for field, upload in ([('logo', logo)] if logo else []) + [('photos', file) for file in uploads]:
            if upload.size > 5 * 1024 * 1024:
                return Response({field: ['Each image must be 5 MB or smaller.']}, status=400)
            content = upload.read(16)
            upload.seek(0)
            valid = (content.startswith(b'\xff\xd8\xff') or content.startswith(b'\x89PNG\r\n\x1a\n') or
                     (content[:4] == b'RIFF' and content[8:12] == b'WEBP') or
                     content.startswith(b'GIF87a') or content.startswith(b'GIF89a'))
            if not valid:
                return Response({field: ['Use a valid JPEG, PNG, or WebP image.']}, status=400)
        with transaction.atomic():
            shop = Shop.objects.select_for_update().get(pk=shop.pk)
            serializer = OwnerShopSerializer(shop, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            for upload in uploads:
                ShopPhoto.objects.create(shop=shop, image=upload)
        return Response(OwnerShopSerializer(shop).data)


class OwnerShopPhotoDetailAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def delete(self, request, photo_id):
        photo = get_object_or_404(request.user.wash_shop.photos, pk=photo_id)
        photo.image.delete(save=False)
        photo.delete()
        return Response(status=204)


class OwnerBookingsAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def get(self, request):
        shop = request.user.wash_shop
        bookings = shop.bookings.filter(starts_at__gte=timezone.now() - timedelta(days=7)).select_related('service', 'bay').order_by('starts_at')[:100]
        shop_zone = ZoneInfo(shop.timezone_name)
        local_today = timezone.now().astimezone(shop_zone).date()
        start = datetime.combine(local_today, datetime.min.time(), tzinfo=shop_zone)
        end = start + timedelta(days=1)
        completed_today = shop.bookings.filter(starts_at__gte=start, starts_at__lt=end,
                                               status=Booking.Status.COMPLETED)
        totals = completed_today.aggregate(count=Count('id'), value=Sum('service_price_minor'))
        return Response({'items': OwnerBookingSerializer(bookings, many=True).data,
                         'completed_today_count': totals['count'] or 0,
                         'completed_today_value_minor': totals['value'] or 0,
                         'currency': shop.currency})


class OwnerRecordsAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def get(self, request):
        shop = request.user.wash_shop
        shop_zone = ZoneInfo(shop.timezone_name)
        now = timezone.now()
        period = request.query_params.get('period', 'all')
        if period == 'today':
            local_today = now.astimezone(shop_zone).date()
            start = datetime.combine(local_today, datetime.min.time(), tzinfo=shop_zone)
            end = start + timedelta(days=1)
        elif period in {'7days', '30days'}:
            start = now - timedelta(days=7 if period == '7days' else 30)
            end = now
        elif period == 'all':
            start = end = None
        else:
            return Response({'period': ['Choose today, 7days, 30days, or all.']}, status=400)

        kind = request.query_params.get('type', 'all')
        if kind not in {'all', 'online', 'offline'}:
            return Response({'type': ['Choose all, online, or offline.']}, status=400)
        search = request.query_params.get('q', '').strip()[:100]
        section = request.query_params.get('section', 'diary')
        if section not in {'diary', 'unfinished', 'canceled'}:
            return Response({'section': ['Choose diary, unfinished, or canceled.']}, status=400)
        try:
            page = max(1, min(int(request.query_params.get('page', '1')), 1000))
        except (TypeError, ValueError):
            page = 1
        page_size = 50
        end_index = page * page_size

        online_base = shop.bookings.select_related('service', 'bay')
        offline_base = shop.walk_in_sales.all()
        if start is not None:
            online_base = online_base.filter(starts_at__gte=start, starts_at__lt=end)
            offline_base = offline_base.filter(created_at__gte=start, created_at__lt=end)
        if search:
            online_base = online_base.filter(Q(customer_name__icontains=search) | Q(customer_email__icontains=search) |
                                             Q(customer_phone__icontains=search) | Q(service__name__icontains=search) |
                                             Q(bay__name__icontains=search))
            offline_base = offline_base.filter(Q(customer_name__icontains=search) | Q(vehicle_plate__icontains=search))

        if section in {'unfinished', 'canceled'}:
            unfinished = online_base.filter(status=(Booking.Status.CANCELED if section == 'canceled' else None)) if section == 'canceled' else online_base.filter(status__in=[Booking.Status.BOOKED, Booking.Status.IN_PROGRESS])
            if kind == 'offline':
                unfinished = unfinished.none()
            total_count = unfinished.count()
            entries = [{
                'key': f'online-{booking.id}', 'type': 'online', 'customer_name': booking.customer_name,
                'vehicle_plate': '', 'contact': booking.customer_phone or booking.customer_email,
                'service': booking.service_name_snapshot, 'bay': booking.bay.name, 'status': booking.status,
                'amount_minor': booking.service_price_minor, 'date': booking.starts_at.isoformat(),
            } for booking in unfinished.order_by('starts_at', 'id')[(page - 1) * page_size:end_index]]
            return Response({'items': entries, 'has_more': page < 1000 and total_count > page * page_size,
                             'total_count': total_count, 'currency': shop.currency})

        online = online_base.filter(status=Booking.Status.COMPLETED)
        offline = offline_base
        if kind == 'offline':
            online = online.none()
        elif kind == 'online':
            offline = offline.none()
        total_count = online.count() + offline.count()

        entries = []
        if kind in {'all', 'online'}:
            for booking in online.order_by('-starts_at', '-id')[:end_index]:
                entries.append({
                    'key': f'online-{booking.id}', 'type': 'online', 'customer_name': booking.customer_name,
                    'vehicle_plate': '', 'contact': booking.customer_phone or booking.customer_email,
                    'service': booking.service_name_snapshot, 'bay': booking.bay.name, 'status': booking.status,
                    'amount_minor': booking.service_price_minor, 'date': booking.starts_at.isoformat(),
                    '_sort': booking.starts_at.timestamp(),
                })
        if kind in {'all', 'offline'}:
            for sale in offline.order_by('-created_at', '-id')[:end_index]:
                entries.append({
                    'key': f'offline-{sale.id}', 'type': 'offline', 'customer_name': sale.customer_name,
                    'vehicle_plate': sale.vehicle_plate, 'contact': '', 'service': '', 'bay': '',
                    'status': 'walk-in', 'amount_minor': sale.amount_minor,
                    'date': sale.created_at.isoformat(), '_sort': sale.created_at.timestamp(),
                })
        entries.sort(key=lambda row: (row['_sort'], row['key']), reverse=True)
        page_entries = entries[(page - 1) * page_size:page * page_size]
        for entry in page_entries:
            entry.pop('_sort', None)

        total_amount = (offline.aggregate(value=Sum('amount_minor'))['value'] or 0) + (
            online.aggregate(value=Sum('service_price_minor'))['value'] or 0)
        return Response({'items': page_entries, 'page': page, 'has_more': page < 1000 and total_count > page * page_size,
                         'total_count': total_count, 'total_amount_minor': total_amount,
                         'currency': shop.currency})


class OwnerWalkInSalesAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def get(self, request):
        shop = request.user.wash_shop
        sales = shop.walk_in_sales.all()[:100]
        shop_zone = ZoneInfo(shop.timezone_name)
        local_today = timezone.now().astimezone(shop_zone).date()
        start = datetime.combine(local_today, datetime.min.time(), tzinfo=shop_zone)
        end = start + timedelta(days=1)
        today_total = shop.walk_in_sales.filter(created_at__gte=start, created_at__lt=end).aggregate(
            total=Sum('amount_minor'), count=Count('id'))
        return Response({'items': WalkInSaleSerializer(sales, many=True).data,
                         'today_total_minor': today_total['total'] or 0,
                         'today_count': today_total['count'] or 0, 'currency': shop.currency})

    def post(self, request):
        serializer = WalkInSaleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sale = serializer.save(shop=request.user.wash_shop, currency=request.user.wash_shop.currency)
        return Response(WalkInSaleSerializer(sale).data, status=status.HTTP_201_CREATED)


class OwnerWalkInSaleDetailAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def patch(self, request, sale_id):
        sale = get_object_or_404(request.user.wash_shop.walk_in_sales, pk=sale_id)
        serializer = WalkInSaleCreateSerializer(sale, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(WalkInSaleSerializer(sale).data)

    def delete(self, request, sale_id):
        sale = get_object_or_404(request.user.wash_shop.walk_in_sales, pk=sale_id)
        sale.delete()
        return Response(status=204)


class OwnerBookingStatusAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def patch(self, request, booking_id):
        shop = request.user.wash_shop
        booking = get_object_or_404(shop.bookings, pk=booking_id)
        new_status = request.data.get('status')
        allowed = {Booking.Status.IN_PROGRESS, Booking.Status.COMPLETED, Booking.Status.CANCELED}
        if new_status not in allowed:
            return Response({'status': ['Choose in_progress, completed, or canceled.']}, status=400)
        if booking.status in {Booking.Status.COMPLETED, Booking.Status.CANCELED}:
            return Response({'detail': 'This booking is already closed.'}, status=409)
        booking.status = new_status
        booking.save(update_fields=['status'])
        return Response(OwnerBookingSerializer(booking).data)


class OwnerServicesAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def get(self, request):
        return Response(WashServiceSerializer(request.user.wash_shop.services.all(), many=True).data)

    def post(self, request):
        serializer = WashServiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        service = serializer.save(shop=request.user.wash_shop)
        return Response(WashServiceSerializer(service).data, status=201)


class OwnerServiceDetailAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def patch(self, request, service_id):
        service = get_object_or_404(request.user.wash_shop.services, pk=service_id)
        serializer = WashServiceSerializer(service, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, service_id):
        service = get_object_or_404(request.user.wash_shop.services, pk=service_id)
        service.is_active = False
        service.save(update_fields=['is_active'])
        return Response(status=204)


class OwnerBaysAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def get(self, request):
        return Response(WashBaySerializer(request.user.wash_shop.bays.all(), many=True).data)

    def post(self, request):
        serializer = WashBaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        bay = serializer.save(shop=request.user.wash_shop)
        return Response(WashBaySerializer(bay).data, status=201)


class OwnerBayDetailAPI(APIView):
    permission_classes = [IsAuthenticated, IsShopOwner]

    def patch(self, request, bay_id):
        bay = get_object_or_404(request.user.wash_shop.bays, pk=bay_id)
        serializer = WashBaySerializer(bay, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, bay_id):
        shop = request.user.wash_shop
        with transaction.atomic():
            shop = Shop.objects.select_for_update().get(pk=shop.pk)
            bay = get_object_or_404(shop.bays.select_for_update(), pk=bay_id)
            scheduled = bay.bookings.filter(status__in=[Booking.Status.BOOKED, Booking.Status.IN_PROGRESS]).exists()
            if scheduled:
                return Response({'detail': 'This bay has scheduled or in-progress washes. Cancel or finish them before removing the bay.'}, status=409)
            active_bays = shop.bays.filter(is_active=True).count()
            if bay.is_active and shop.is_open and active_bays <= 1:
                return Response({'detail': 'Keep at least one active wash bay while online bookings are open.'}, status=409)
            if bay.bookings.exists():
                bay.is_active = False
                bay.save(update_fields=['is_active'])
                return Response({'archived': True, 'detail': 'Bay archived. Past appointment records were kept.'})
            bay.delete()
            return Response(status=204)
