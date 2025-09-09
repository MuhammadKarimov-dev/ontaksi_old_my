from django.db import connection
from django.db.utils import OperationalError
from django.contrib.auth import logout
from django.contrib import messages
from django.shortcuts import redirect
from django.core.cache import cache
from django.conf import settings
from django.contrib.sessions.models import Session
from django.utils import timezone
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.http import Http404

class DBConnectionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            connection.ensure_connection()
        except OperationalError:
            connection.close()
            connection.ensure_connection()
            
        response = self.get_response(request)
        return response 

class SessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.channel_layer = get_channel_layer()

    def __call__(self, request):
        if request.user.is_authenticated:
            user_id = request.user.id
            session_key = request.session.session_key
            
            # Yangi session kalitini cache'ga saqlash
            if session_key:
                # Ko'p qurilmadan kirish mumkin, shuning uchun session o'chirilmaydi
                # Avvalgi sessiyalar o'chirilmaydi va foydalanuvchilar chiqarilmaydi
                
                # Sessiya kalitini saqlash - bu qurilmaning sessiya ma'lumotlari uchun
                cache.set(f'user_session_{user_id}_{session_key}', True, timeout=settings.SESSION_COOKIE_AGE)

        response = self.get_response(request)
        return response 

class Custom404Middleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code == 404:
            from announcement.views import handler404
            return handler404(request, Http404())
        return response 