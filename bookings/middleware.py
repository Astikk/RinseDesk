class SecurityHeadersMiddleware:
    """Add a restrictive same-origin policy for the bundled storefront assets."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # Django admin ships framework-managed inline script/style blocks; keep the
        # strict storefront policy scoped to the customer and shop-owner pages.
        if not request.path.startswith('/admin/'):
            response.setdefault(
                'Content-Security-Policy',
                "default-src 'self'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; "
                "img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'",
            )
        response.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        response.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
        return response


class RestrictDjangoAdminMiddleware:
    """Keep the built-in model admin private to signed-in platform superusers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/admin' or request.path.startswith('/admin/'):
            user = request.user
            if not user.is_authenticated or not user.is_active or not user.is_superuser:
                from django.http import Http404
                raise Http404
        return self.get_response(request)
