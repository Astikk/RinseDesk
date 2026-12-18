"""Product-flow regression tests for the public storefront and shop console."""
import json
import re
import tempfile
import uuid
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .admin import ShopAdmin
from .models import Booking, Shop, ShopPhoto, ShopReview, WalkInSale, WashBay, WashService


User = get_user_model()


class ProductTestCase(TestCase):
    """Shared shop fixtures and helpers; all fixture writes use Django's test DB."""

    def setUp(self):
        cache.clear()
        self.owner = self.make_user('owner')
        self.shop = self.make_shop(self.owner, name='Northside Wash', slug='northside-wash')
        self.bay = WashBay.objects.create(shop=self.shop, name='Bay 1')
        self.service = WashService.objects.create(
            shop=self.shop, name='Exterior wash', duration_minutes=30,
            price_minor=49900, is_active=True,
        )

    def make_user(self, prefix='user', *, superuser=False):
        suffix = uuid.uuid4().hex[:10]
        username = f'{prefix}-{suffix}'
        if superuser:
            return User.objects.create_superuser(
                username=username, email=f'{username}@example.test', password='Safe-Test-Password-928!'
            )
        return User.objects.create_user(
            username=username, email=f'{username}@example.test', password='Safe-Test-Password-928!'
        )

    def make_shop(self, owner=None, *, name='Test Wash', slug=None, **overrides):
        owner = owner or self.make_user('shop-owner')
        defaults = {
            'name': name,
            'slug': slug or f'{name.lower().replace(" ", "-")}-{uuid.uuid4().hex[:8]}',
            'address': '10 Test Road',
            'timezone_name': 'Asia/Kolkata',
            'open_days': list(range(7)),
            'opens_at': time(9, 0),
            'closes_at': time(18, 0),
            'interval_minutes': 30,
            'advance_booking_days': 30,
            'currency': 'INR',
            'is_open': True,
            'plan_status': Shop.PlanStatus.ACTIVE,
            'plan_expires_at': timezone.now() + timedelta(days=60),
        }
        defaults.update(overrides)
        return Shop.objects.create(owner=owner, **defaults)

    def future_day(self, shop=None, days_ahead=2):
        shop = shop or self.shop
        shop_tz = ZoneInfo(shop.timezone_name)
        day = timezone.now().astimezone(shop_tz).date() + timedelta(days=days_ahead)
        while day.weekday() not in shop.open_days:
            day += timedelta(days=1)
        return day

    def future_start(self, shop=None, *, hour=10, minute=0, days_ahead=2):
        shop = shop or self.shop
        return datetime.combine(
            self.future_day(shop, days_ahead), time(hour, minute), tzinfo=ZoneInfo(shop.timezone_name)
        )

    def booking_payload(self, *, shop=None, service=None, starts_at=None, **overrides):
        shop = shop or self.shop
        service = service or self.service
        payload = {
            'shop': shop.slug,
            'service_id': service.pk,
            'starts_at': (starts_at or self.future_start(shop)).isoformat(),
            'customer_name': 'Sam Customer',
            'customer_email': 'sam@example.test',
            'customer_phone': '+91 98765 43210',
            'customer_note': '',
        }
        payload.update(overrides)
        return payload

    def create_booking(self, *, shop=None, service=None, bay=None, starts_at=None,
                       status=Booking.Status.BOOKED, **overrides):
        shop = shop or self.shop
        return Booking.objects.create(
            shop=shop,
            service=service or self.service,
            bay=bay or shop.bays.first(),
            service_name_snapshot=(service or self.service).name,
            service_price_minor=(service or self.service).price_minor,
            currency=shop.currency,
            customer_name=overrides.pop('customer_name', 'Sam Customer'),
            customer_email=overrides.pop('customer_email', 'sam@example.test'),
            customer_phone=overrides.pop('customer_phone', '+91 98765 43210'),
            starts_at=starts_at or self.future_start(shop),
            ends_at=(starts_at or self.future_start(shop)) + timedelta(
                minutes=(service or self.service).duration_minutes
            ),
            status=status,
            **overrides,
        )

    def owner_api(self, user=None):
        client = APIClient()
        client.force_authenticate(user=user or self.owner)
        return client

    def csrf_client(self):
        client = Client(enforce_csrf_checks=True)
        response = client.get(reverse('shop_page', kwargs={'slug': self.shop.slug}))
        self.assertEqual(response.status_code, 200)
        token = client.cookies['csrftoken'].value
        return client, token


class RegistrationAndLoginTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_registration_creates_owner_trial_one_bay_and_default_service(self):
        before = timezone.now()
        response = self.client.post(reverse('register_shop'), {
            'username': 'first-shop-owner', 'email': 'owner@example.test',
            'shop_name': 'First Shine', 'phone': '+91 98765 43210',
            'address': '1 Main Road', 'password1': 'Strong-Password-928!Lake',
            'password2': 'Strong-Password-928!Lake',
        })
        self.assertRedirects(response, reverse('owner_dashboard'), fetch_redirect_response=False)
        shop = Shop.objects.get(owner__username='first-shop-owner')
        self.assertEqual(shop.plan_status, Shop.PlanStatus.TRIAL)
        self.assertGreaterEqual(shop.plan_expires_at, before + timedelta(days=13, hours=23))
        self.assertLessEqual(shop.plan_expires_at, before + timedelta(days=14, minutes=1))
        self.assertEqual(list(shop.bays.values_list('name', flat=True)), ['Bay 1'])
        self.assertEqual(shop.services.count(), 1)
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_registration_rejects_password_mismatch_and_weak_password(self):
        mismatch = self.client.post(reverse('register_shop'), {
            'username': 'mismatch-owner', 'email': 'mismatch@example.test', 'shop_name': 'Mismatch',
            'password1': 'Strong-Password-928!Lake', 'password2': 'Different-Password-927!Lake',
        })
        self.assertEqual(mismatch.status_code, 200)
        self.assertFalse(User.objects.filter(username='mismatch-owner').exists())
        weak = self.client.post(reverse('register_shop'), {
            'username': 'weak-owner', 'email': 'weak@example.test', 'shop_name': 'Weak',
            'password1': 'password', 'password2': 'password',
        })
        self.assertEqual(weak.status_code, 200)
        self.assertFalse(User.objects.filter(username='weak-owner').exists())

    def test_registration_rejects_duplicate_username_and_email_case_insensitively(self):
        owner = User.objects.create_user(username='ExistingOwner', email='existing@example.test')
        cases = [
            {'username': owner.username.upper(), 'email': 'other@example.test', 'shop_name': 'Duplicate Name'},
            {'username': 'new-owner', 'email': owner.email.upper(), 'shop_name': 'Duplicate Email'},
        ]
        for case in cases:
            with self.subTest(case=case):
                response = self.client.post(reverse('register_shop'), {
                    **case, 'password1': 'Strong-Password-928!Lake',
                    'password2': 'Strong-Password-928!Lake',
                })
                self.assertEqual(response.status_code, 200)
        self.assertEqual(Shop.objects.count(), 0)

    def test_shop_login_redirects_to_dashboard_and_superuser_to_company_console(self):
        owner = User.objects.create_user(username='login-owner', password='Strong-Password-928!Lake')
        Shop.objects.create(owner=owner, name='Login Shop', slug='login-shop')
        response = self.client.post(reverse('login'), {
            'username': 'login-owner', 'password': 'Strong-Password-928!Lake',
        })
        self.assertRedirects(response, reverse('post_login'), fetch_redirect_response=False)
        response = self.client.get(reverse('post_login'))
        self.assertRedirects(response, reverse('owner_dashboard'), fetch_redirect_response=False)

        superuser = User.objects.create_superuser(
            username='platform-login', email='platform@example.test', password='Strong-Password-928!Lake'
        )
        self.client.force_login(superuser)
        response = self.client.get(reverse('post_login'))
        self.assertRedirects(response, reverse('platform_dashboard'), fetch_redirect_response=False)

    def test_login_attempts_are_limited_and_customer_login_returns_to_storefront(self):
        for _ in range(10):
            response = self.client.post(reverse('login'), {'username':'missing-account', 'password':'wrong'})
            self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.post(reverse('login'), {'username':'missing-account','password':'wrong'}).status_code, 429)
        cache.clear()
        customer = User.objects.create_user(username='ordinary-customer', password='Strong-Password-928!Lake')
        self.client.post(reverse('login'), {'username':customer.username,'password':'Strong-Password-928!Lake'})
        self.assertRedirects(self.client.get(reverse('post_login')), reverse('home'), fetch_redirect_response=False)


class CustomerDiscoveryAndAvailabilityTests(ProductTestCase):
    def test_home_directory_and_shop_page_render(self):
        self.assertEqual(self.client.get(reverse('home')).status_code, 200)
        self.assertEqual(self.client.get(reverse('shop_page', kwargs={'slug': self.shop.slug})).status_code, 200)
        response = self.client.get(reverse('api_shops'))
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.shop.slug, [item['slug'] for item in response.json()['results']])

    def test_public_directory_hides_expired_and_suspended_shops(self):
        expired = self.make_shop(name='Expired', plan_status=Shop.PlanStatus.ACTIVE,
                                 plan_expires_at=timezone.now() - timedelta(seconds=1))
        suspended = self.make_shop(name='Suspended', plan_status=Shop.PlanStatus.SUSPENDED)
        slugs = [item['slug'] for item in self.client.get(reverse('api_shops')).json()['results']]
        self.assertIn(self.shop.slug, slugs)
        self.assertNotIn(expired.slug, slugs)
        self.assertNotIn(suspended.slug, slugs)

    def test_expired_public_shop_link_shows_clear_expiry_page_but_api_is_unavailable(self):
        self.shop.plan_expires_at = timezone.now() - timedelta(seconds=1)
        self.shop.save(update_fields=['plan_expires_at'])
        page = self.client.get(reverse('shop_page', kwargs={'slug': self.shop.slug}))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'online booking access has expired')
        self.assertEqual(self.client.get(reverse('api_shop', kwargs={'slug': self.shop.slug})).status_code, 404)

    def test_directory_is_paginated_and_search_is_server_side(self):
        for index in range(22):
            self.make_shop(name=f'Local Wash {index:02d}')
        first = self.client.get(reverse('api_shops')).json()
        self.assertEqual(len(first['results']), 20)
        self.assertTrue(first['has_more'])
        second = self.client.get(reverse('api_shops'), {'page': 2}).json()
        self.assertEqual(len(second['results']), 3)
        found = self.client.get(reverse('api_shops'), {'q': 'Local Wash 21'}).json()
        self.assertEqual([shop['name'] for shop in found['results']], ['Local Wash 21'])

    def test_availability_lists_interval_slots_and_local_times(self):
        day = self.future_day()
        response = self.client.get(reverse('api_availability', kwargs={'slug': self.shop.slug}), {
            'date': day.isoformat(), 'service': self.service.pk,
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['is_open'])
        self.assertEqual(data['slots'][0]['local_time'], '09:00')
        self.assertEqual(data['slots'][0]['available_bays'], 1)
        self.assertTrue(data['slots'][0]['open'])
        self.assertEqual(len(data['slots']), 18)

    def test_availability_hides_closed_day_full_shop_and_no_active_bay(self):
        day = self.future_day()
        self.shop.open_days = [(day.weekday() + 1) % 7]
        self.shop.save(update_fields=['open_days'])
        closed_day = self.client.get(reverse('api_availability', kwargs={'slug': self.shop.slug}), {
            'date': day.isoformat(), 'service': self.service.pk,
        }).json()
        self.assertEqual(closed_day['slots'], [])
        self.assertFalse(closed_day['is_open'])

        self.shop.open_days = list(range(7))
        self.shop.is_full = True
        self.shop.full_until = None
        self.shop.save(update_fields=['open_days', 'is_full', 'full_until'])
        full = self.client.get(reverse('api_availability', kwargs={'slug': self.shop.slug}), {
            'date': day.isoformat(), 'service': self.service.pk,
        }).json()
        self.assertEqual(full['slots'], [])
        self.assertTrue(full['full_now'])

        self.shop.is_full = False
        self.shop.save(update_fields=['is_full'])
        self.bay.is_active = False
        self.bay.save(update_fields=['is_active'])
        no_bays = self.client.get(reverse('api_availability', kwargs={'slug': self.shop.slug}), {
            'date': day.isoformat(), 'service': self.service.pk,
        }).json()
        self.assertEqual(no_bays['slots'], [])
        self.assertFalse(no_bays['is_open'])

    def test_availability_rejects_bad_or_out_of_window_date_and_foreign_service(self):
        url = reverse('api_availability', kwargs={'slug': self.shop.slug})
        self.assertEqual(self.client.get(url, {'date': 'not-a-date'}).status_code, 400)
        too_late = self.future_day(days_ahead=self.shop.advance_booking_days + 2)
        outside = self.client.get(url, {'date': too_late.isoformat(), 'service': self.service.pk})
        self.assertEqual(outside.status_code, 200)
        self.assertEqual(outside.json()['slots'], [])
        other_shop = self.make_shop(name='Another shop')
        foreign_service = WashService.objects.create(shop=other_shop, name='Foreign wash', duration_minutes=30)
        self.assertEqual(self.client.get(url, {
            'date': self.future_day().isoformat(), 'service': foreign_service.pk,
        }).status_code, 404)


class CustomerBookingTests(ProductTestCase):
    def post_booking(self, payload, *, csrf=True):
        client, token = self.csrf_client() if csrf else (Client(enforce_csrf_checks=True), None)
        headers = {'HTTP_X_CSRFTOKEN': token} if token else {}
        return client.post('/api/bookings/', data=json.dumps(payload), content_type='application/json', **headers)

    def test_valid_guest_booking_returns_reference_and_uses_a_bay(self):
        response = self.post_booking(self.booking_payload())
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertTrue(data['reference'])
        self.assertEqual(data['shop'], self.shop.name)
        booking = Booking.objects.get(reference=data['reference'])
        self.assertEqual(booking.bay, self.bay)
        self.assertEqual(booking.status, Booking.Status.BOOKED)

    def test_signed_in_customer_booking_is_saved_to_account_and_shown_in_history(self):
        customer = self.make_user('history-customer')
        customer.email = 'history@example.test'
        customer.save(update_fields=['email'])
        api = APIClient()
        api.force_authenticate(customer)
        response = api.post('/api/bookings/', self.booking_payload(customer_name='Typed Name', customer_email=customer.email), format='json')
        self.assertEqual(response.status_code, 201, response.content)
        booking = Booking.objects.get(reference=response.json()['reference'])
        self.assertEqual(booking.customer, customer)
        self.assertEqual(booking.customer_name, customer.username)
        self.client.force_login(customer)
        history = self.client.get(reverse('customer_booking_history'))
        self.assertContains(history, str(booking.reference))
        self.assertContains(history, self.shop.name)
        wrong_email = api.post('/api/bookings/', self.booking_payload(starts_at=self.future_start(hour=11), customer_email='someone-else@example.test'), format='json')
        self.assertEqual(wrong_email.status_code, 400)

    def test_booking_post_requires_csrf_token(self):
        response = self.post_booking(self.booking_payload(), csrf=False)
        self.assertEqual(response.status_code, 403)

    def test_booking_rejects_missing_fields_invalid_phone_and_foreign_service(self):
        payload = self.booking_payload()
        missing = dict(payload)
        missing.pop('customer_email')
        self.assertEqual(self.post_booking(missing).status_code, 400)
        bad_phone = {**payload, 'customer_phone': '12'}
        self.assertEqual(self.post_booking(bad_phone).status_code, 400)
        other_shop = self.make_shop(name='Different shop')
        foreign_service = WashService.objects.create(shop=other_shop, name='Foreign', duration_minutes=30)
        self.assertEqual(self.post_booking(self.booking_payload(service=foreign_service)).status_code, 404)

    def test_duplicate_start_and_single_bay_overlap_are_rejected(self):
        start = self.future_start()
        first = self.post_booking(self.booking_payload(starts_at=start))
        duplicate = self.post_booking(self.booking_payload(starts_at=start))
        self.assertEqual(first.status_code, 201)
        self.assertEqual(duplicate.status_code, 409)

        long_service = WashService.objects.create(shop=self.shop, name='Long wash', duration_minutes=60)
        long_start = start + timedelta(hours=1)
        self.assertEqual(self.post_booking(self.booking_payload(service=long_service, starts_at=long_start)).status_code, 201)
        overlap = self.post_booking(self.booking_payload(service=long_service, starts_at=long_start + timedelta(minutes=30)))
        self.assertEqual(overlap.status_code, 409)

    def test_separate_bay_can_take_overlapping_different_start_time(self):
        second_bay = WashBay.objects.create(shop=self.shop, name='Bay 2')
        long_service = WashService.objects.create(shop=self.shop, name='Long wash', duration_minutes=60)
        start = self.future_start()
        first = self.post_booking(self.booking_payload(service=long_service, starts_at=start))
        second = self.post_booking(self.booking_payload(service=long_service, starts_at=start + timedelta(minutes=30)))
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertNotEqual(first.json()['bay'], second.json()['bay'])
        self.assertEqual(second.json()['bay'], second_bay.name)

    def test_closed_full_and_expired_shop_rejects_booking(self):
        payload = self.booking_payload()
        self.shop.is_open = False
        self.shop.save(update_fields=['is_open'])
        self.assertEqual(self.post_booking(payload).status_code, 409)
        self.shop.is_open = True
        self.shop.is_full = True
        self.shop.save(update_fields=['is_open', 'is_full'])
        self.assertEqual(self.post_booking(payload).status_code, 409)
        self.shop.is_full = False
        self.shop.plan_expires_at = timezone.now() - timedelta(seconds=1)
        self.shop.save(update_fields=['is_full', 'plan_expires_at'])
        self.assertEqual(self.post_booking(payload).status_code, 404)

    def test_canceled_booking_releases_its_time(self):
        start = self.future_start()
        booking = self.create_booking(starts_at=start, status=Booking.Status.CANCELED)
        response = self.post_booking(self.booking_payload(starts_at=start))
        self.assertEqual(response.status_code, 201)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELED)


class CustomerReviewTests(ProductTestCase):
    def submit_review(self, user=None, *, name='Sam Reviewer', rating=5, reference='', comment='Clean wash'):
        user = user or self.make_user('reviewer')
        self.client.force_login(user)
        payload = {'customer_name': name, 'rating': rating, 'comment': comment}
        if reference:
            payload['reference'] = reference
        return self.client.post(
            reverse('api_shop_reviews', kwargs={'slug': self.shop.slug}), payload, format='json'
        )

    def test_review_can_be_created_and_updated_once_per_customer_account(self):
        user = self.make_user('reviewer')
        created = self.submit_review(user, name='Initial display name')
        updated = self.submit_review(user, name='Changed Name', rating=4, comment='Updated visit')
        self.assertEqual(created.status_code, 201)
        self.assertFalse(created.json()['updated'])
        self.assertEqual(updated.status_code, 201)
        self.assertTrue(updated.json()['updated'])
        self.assertEqual(ShopReview.objects.filter(shop=self.shop).count(), 1)
        review = ShopReview.objects.get(shop=self.shop)
        self.assertEqual(review.customer_name, user.username)
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.comment, 'Updated visit')

    def test_review_validates_identity_rating_and_completed_booking_reference(self):
        self.assertEqual(self.submit_review(rating=6).status_code, 400)
        pending = self.create_booking(status=Booking.Status.BOOKED)
        self.assertEqual(self.submit_review(reference=str(pending.reference)).status_code, 400)
        pending.status = Booking.Status.COMPLETED
        pending.save(update_fields=['status'])
        user = self.make_user('booking-reviewer')
        self.assertEqual(self.submit_review(user, reference=str(pending.reference)).status_code, 201)
        self.assertEqual(self.submit_review(user, reference=str(pending.reference)).status_code, 201)

    def test_distinct_reviewers_with_the_same_name_are_both_counted(self):
        self.assertEqual(self.submit_review(name='Alex Driver').status_code, 201)
        self.assertEqual(self.submit_review(name='Alex Driver', rating=3).status_code, 201)
        response = self.client.get(reverse('api_shop_reviews', kwargs={'slug': self.shop.slug}))
        self.assertEqual(response.json()['count'], 2)

    def test_review_identity_cannot_be_reset_to_post_a_second_review(self):
        self.assertEqual(self.submit_review(name='Alex Driver').status_code, 201)
        self.assertEqual(self.submit_review(name='Alex Driver').status_code, 201)
        self.assertEqual(ShopReview.objects.filter(shop=self.shop).count(), 2)

    def test_anonymous_review_submission_requires_an_account(self):
        response = self.client.post(reverse('api_shop_reviews', kwargs={'slug': self.shop.slug}), {
            'customer_name': 'Anonymous', 'rating': 5, 'comment': 'Good wash',
        }, format='json')
        self.assertEqual(response.status_code, 401)

    def test_signed_in_customer_sees_account_name_read_only_in_review_form(self):
        user = self.make_user('read-only-reviewer')
        self.client.force_login(user)
        response = self.client.get(reverse('shop_page', kwargs={'slug':self.shop.slug}))
        self.assertContains(response, f'value="{user.username}"')
        self.assertContains(response, 'readonly aria-readonly="true"')
        self.assertNotContains(response, 'placeholder="Your name"')


class OwnerOperationsTests(ProductTestCase):
    def test_owner_api_requires_an_owner_and_does_not_allow_cross_shop_access(self):
        unauthenticated = APIClient().get('/api/owner/shop/')
        self.assertIn(unauthenticated.status_code, (401, 403))
        other_shop = self.make_shop(name='Other owner shop')
        other_bay = WashBay.objects.create(shop=other_shop, name='Other Bay')
        client = self.owner_api()
        self.assertEqual(client.get('/api/owner/shop/').status_code, 200)
        self.assertEqual(client.patch(f'/api/owner/bays/{other_bay.pk}/', {'is_active': False}, format='json').status_code, 404)
        foreign_service = WashService.objects.create(shop=other_shop, name='Other service', duration_minutes=30)
        foreign_booking = self.create_booking(shop=other_shop, service=foreign_service, bay=other_bay)
        self.assertEqual(client.patch(
            f'/api/owner/bookings/{foreign_booking.pk}/', {'status': Booking.Status.CANCELED}, format='json'
        ).status_code, 404)

    def test_owner_cannot_change_plan_fields_through_shop_api(self):
        client = self.owner_api()
        original_status = self.shop.plan_status
        original_expiry = self.shop.plan_expires_at
        response = client.patch('/api/owner/shop/', {
            'plan_status': Shop.PlanStatus.SUSPENDED,
            'plan_expires_at': (timezone.now() - timedelta(days=1)).isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.plan_status, original_status)
        self.assertEqual(self.shop.plan_expires_at, original_expiry)

    def test_owner_hours_validate_and_save(self):
        client = self.owner_api()
        invalid = client.patch('/api/owner/shop/', {'opens_at': '18:00', 'closes_at': '09:00'}, format='json')
        self.assertEqual(invalid.status_code, 400)
        valid = client.patch('/api/owner/shop/', {
            'opens_at': '08:00', 'closes_at': '17:00', 'interval_minutes': 45,
            'advance_booking_days': 15, 'open_days': [0, 1, 2, 3, 4],
        }, format='json')
        self.assertEqual(valid.status_code, 200)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.opens_at, time(8))
        self.assertEqual(self.shop.open_days, [0, 1, 2, 3, 4])

    def test_currency_cannot_change_after_sales_are_recorded(self):
        client = self.owner_api()
        changed_before_sales = client.patch('/api/owner/shop/', {'currency':'USD'}, format='json')
        self.assertEqual(changed_before_sales.status_code, 200)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.currency, 'USD')
        self.create_booking()
        blocked = client.patch('/api/owner/shop/', {'currency':'INR'}, format='json')
        self.assertEqual(blocked.status_code, 400)

    def test_services_can_be_created_updated_and_archived(self):
        client = self.owner_api()
        created = client.post('/api/owner/services/', {
            'name': 'Interior detail', 'duration_minutes': 60, 'price_minor': 75000,
        }, format='json')
        self.assertEqual(created.status_code, 201)
        service_id = created.json()['id']
        changed = client.patch(f'/api/owner/services/{service_id}/', {'price_minor': 80000}, format='json')
        self.assertEqual(changed.status_code, 200)
        archived = client.delete(f'/api/owner/services/{service_id}/')
        self.assertEqual(archived.status_code, 204)
        self.assertFalse(WashService.objects.get(pk=service_id).is_active)

    def test_bays_can_be_added_disabled_and_deleted_with_capacity_protection(self):
        client = self.owner_api()
        last_bay = client.delete(f'/api/owner/bays/{self.bay.pk}/')
        self.assertEqual(last_bay.status_code, 409)
        second = client.post('/api/owner/bays/', {'name': 'Bay 2'}, format='json')
        self.assertEqual(second.status_code, 201)
        bay_id = second.json()['id']
        self.assertEqual(client.patch(f'/api/owner/bays/{bay_id}/', {'is_active': False}, format='json').status_code, 200)
        self.assertEqual(client.delete(f'/api/owner/bays/{bay_id}/').status_code, 204)

    def test_bookings_move_through_allowed_owner_statuses(self):
        booking = self.create_booking()
        client = self.owner_api()
        started = client.patch(f'/api/owner/bookings/{booking.pk}/', {'status': Booking.Status.IN_PROGRESS}, format='json')
        self.assertEqual(started.status_code, 200)
        completed = client.patch(f'/api/owner/bookings/{booking.pk}/', {'status': Booking.Status.COMPLETED}, format='json')
        self.assertEqual(completed.status_code, 200)
        closed_again = client.patch(f'/api/owner/bookings/{booking.pk}/', {'status': Booking.Status.CANCELED}, format='json')
        self.assertEqual(closed_again.status_code, 409)
        invalid = client.patch(f'/api/owner/bookings/{booking.pk}/', {'status': 'unknown'}, format='json')
        self.assertEqual(invalid.status_code, 400)

    def test_walk_in_records_validate_identity_and_amount_and_are_tenant_scoped(self):
        client = self.owner_api()
        invalid = client.post('/api/owner/walk-ins/', {'amount': '12.50'}, format='json')
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(client.post('/api/owner/walk-ins/', {
            'customer_name': 'Cash Customer', 'amount': '0',
        }, format='json').status_code, 400)
        created = client.post('/api/owner/walk-ins/', {
            'vehicle_plate': 'ab12 cde', 'amount': '125.50',
        }, format='json')
        self.assertEqual(created.status_code, 201)
        sale = WalkInSale.objects.get(pk=created.json()['id'])
        self.assertEqual(sale.shop, self.shop)
        self.assertEqual(sale.vehicle_plate, 'AB12 CDE')
        self.assertEqual(sale.amount_minor, 12550)
        other_client = self.owner_api(self.make_user('other-owner'))
        self.assertEqual(other_client.get('/api/owner/walk-ins/').status_code, 403)

    def test_walk_in_records_can_be_edited_and_deleted_only_by_their_shop(self):
        client = self.owner_api()
        created = client.post('/api/owner/walk-ins/', {'customer_name':'Before','amount':'10.00'}, format='json')
        sale_id = created.json()['id']
        self.assertEqual(client.patch(f'/api/owner/walk-ins/{sale_id}/', {'customer_name':'After','amount':'20.50'}, format='json').status_code, 200)
        sale = WalkInSale.objects.get(pk=sale_id)
        self.assertEqual(sale.customer_name, 'After')
        self.assertEqual(sale.amount_minor, 2050)
        other_user = self.make_user('other-owner')
        self.make_shop(other_user, name='Other shop')
        other = self.owner_api(other_user)
        self.assertEqual(other.delete(f'/api/owner/walk-ins/{sale_id}/').status_code, 404)
        self.assertEqual(client.delete(f'/api/owner/walk-ins/{sale_id}/').status_code, 204)

    def test_manage_booking_lookup_and_cancel_requires_reference_and_email(self):
        booking = self.create_booking()
        endpoint = '/api/bookings/manage/'
        wrong = self.client.post(endpoint, {'reference':str(booking.reference), 'email':'wrong@example.test'}, format='json')
        self.assertEqual(wrong.status_code, 404)
        payload = {'reference':str(booking.reference), 'email':booking.customer_email}
        found = self.client.post(endpoint, {**payload, 'action':'lookup'}, format='json')
        self.assertEqual(found.status_code, 200)
        self.assertTrue(found.json()['can_cancel'])
        canceled = self.client.post(endpoint, {**payload, 'action':'cancel'}, format='json')
        self.assertEqual(canceled.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELED)
        self.assertEqual(self.client.post(endpoint, {**payload, 'action':'cancel'}, format='json').status_code, 409)

    def test_diary_separates_completed_from_unfinished_and_totals_walk_ins(self):
        done = self.create_booking(status=Booking.Status.COMPLETED)
        active = self.create_booking(starts_at=self.future_start(hour=11), status=Booking.Status.BOOKED)
        in_progress = self.create_booking(starts_at=self.future_start(hour=12), status=Booking.Status.IN_PROGRESS)
        canceled = self.create_booking(starts_at=self.future_start(hour=13), status=Booking.Status.CANCELED)
        WalkInSale.objects.create(shop=self.shop, vehicle_plate='XY123', amount_minor=20000)
        client = self.owner_api()
        diary = client.get('/api/owner/records/?section=diary').json()
        todo = client.get('/api/owner/records/?section=unfinished').json()
        diary_keys = {item['key'] for item in diary['items']}
        todo_keys = {item['key'] for item in todo['items']}
        self.assertIn(f'online-{done.pk}', diary_keys)
        self.assertIn(f'offline-{WalkInSale.objects.get(shop=self.shop).pk}', diary_keys)
        self.assertNotIn(f'online-{active.pk}', diary_keys)
        self.assertEqual(todo_keys, {f'online-{active.pk}', f'online-{in_progress.pk}'})
        self.assertEqual(diary['total_amount_minor'], self.service.price_minor + 20000)
        self.assertNotIn(f'online-{canceled.pk}', diary_keys | todo_keys)
        canceled_rows = client.get('/api/owner/records/?section=canceled').json()['items']
        self.assertIn(f'online-{canceled.pk}', {item['key'] for item in canceled_rows})

    def test_canceled_appointments_remain_searchable_in_owner_history(self):
        canceled = self.create_booking(status=Booking.Status.CANCELED)
        response = self.owner_api().get('/api/owner/records/?section=canceled').json()
        self.assertIn(f'online-{canceled.pk}', {item['key'] for item in response['items']})

    def test_booking_record_keeps_the_price_shown_when_it_was_made(self):
        self.create_booking(status=Booking.Status.COMPLETED)
        client = self.owner_api()
        original = client.get('/api/owner/records/?section=diary').json()['items'][0]['amount_minor']
        self.service.price_minor += 50000
        self.service.save(update_fields=['price_minor'])
        updated = client.get('/api/owner/records/?section=diary').json()['items'][0]['amount_minor']
        self.assertEqual(updated, original)

    def test_rejected_photo_batch_does_not_save_unrelated_shop_changes(self):
        original_name = self.shop.name
        files = [SimpleUploadedFile(f'photo-{i}.jpg', b'test-image') for i in range(13)]
        client = self.owner_api()
        response = client.patch('/api/owner/shop/', {'name': 'Should Not Save', 'photos': files}, format='multipart')
        self.assertEqual(response.status_code, 400)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.name, original_name)

    def test_server_rejects_oversized_logo_upload(self):
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            logo = SimpleUploadedFile('large-logo.jpg', b'x' * (5 * 1024 * 1024 + 1), content_type='image/jpeg')
            response = self.owner_api().patch('/api/owner/shop/', {'logo': logo}, format='multipart')
            self.assertEqual(response.status_code, 400)


class CompanyConsoleAndAdminTests(ProductTestCase):
    def test_company_console_is_superuser_only(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('platform_dashboard')).status_code, 403)
        superuser = self.make_user('platform-admin', superuser=True)
        self.client.force_login(superuser)
        self.assertEqual(self.client.get(reverse('platform_dashboard')).status_code, 200)

    def test_admin_url_is_hidden_from_anonymous_and_shop_owner(self):
        self.assertEqual(self.client.get('/admin/').status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get('/admin/').status_code, 404)
        superuser = self.make_user('staff-admin', superuser=True)
        self.client.force_login(superuser)
        self.assertEqual(self.client.get('/admin/').status_code, 200)

    def test_platform_suspend_and_restore_preserve_expiry(self):
        superuser = self.make_user('console-admin', superuser=True)
        self.client.force_login(superuser)
        expiry = self.shop.plan_expires_at
        suspended = self.client.post(reverse('platform_dashboard'), {'shop_id': self.shop.pk, 'action': 'suspend'})
        self.assertRedirects(suspended, reverse('platform_dashboard'), fetch_redirect_response=False)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.plan_status, Shop.PlanStatus.SUSPENDED)
        self.assertEqual(self.shop.plan_expires_at, expiry)
        restored = self.client.post(reverse('platform_dashboard'), {'shop_id': self.shop.pk, 'action': 'restore'})
        self.assertRedirects(restored, reverse('platform_dashboard'), fetch_redirect_response=False)
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.plan_status, Shop.PlanStatus.ACTIVE)
        self.assertEqual(self.shop.plan_expires_at, expiry)

    def test_plan_expiry_is_read_only_in_django_admin_before_release(self):
        model_admin = admin.site._registry[Shop]
        self.assertIn('plan_expires_at', model_admin.get_readonly_fields(None))

    def test_customer_registration_uses_regular_customer_account(self):
        response = self.client.post(reverse('register_customer'), {
            'username':'new-customer', 'email':'customer@example.test',
            'password1':'Strong-Password-928!Lake', 'password2':'Strong-Password-928!Lake',
        })
        self.assertRedirects(response, reverse('home'), fetch_redirect_response=False)
        user = User.objects.get(username='new-customer')
        self.assertFalse(hasattr(user, 'wash_shop'))


class FrontEndContractTests(TestCase):
    def test_static_script_id_references_exist_in_their_templates(self):
        mappings = {
            'home.js': 'bookings/home.html',
            'booking.js': 'bookings/shop.html',
            'reviews.js': 'bookings/shop.html',
            'gallery.js': 'bookings/shop.html',
            'owner.js': 'bookings/owner.html',
        }
        for script, template in mappings.items():
            with self.subTest(script=script):
                js = (settings.BASE_DIR / 'static' / 'bookings' / script).read_text(encoding='utf-8')
                html = (settings.BASE_DIR / 'templates' / template).read_text(encoding='utf-8')
                selectors = set(re.findall(r"(?:querySelector(?:All)?|\$)\(['\"]#([A-Za-z0-9_-]+)", js))
                ids = set(re.findall(r'\bid="([A-Za-z0-9_-]+)"', html))
                self.assertFalse(selectors - ids, f'{script} references missing IDs: {sorted(selectors - ids)}')

