from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, authenticate, logout
from .models import Announcement, TelegramChannel
from django.contrib import messages
from .announcement_sender import send_messages, start_announcement_thread
from django.http import JsonResponse
import threading
from django.db import connection
from django.db.utils import OperationalError
from django.db.transaction import atomic
from django.core.cache import cache
from django.conf import settings
from django.contrib.sessions.models import Session
from django.utils import timezone

def home(request):
    announcements = Announcement.objects.all().order_by('-id')[:10]
    return render(request, 'announcement/home.html', {'announcements': announcements})

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            # Ko'p qurilmadan kirish imkoniyatini berish
            # Eski sessiyalarni o'chirmaymiz
            
            # Yangi session yaratish
            login(request, user)
            session_key = request.session.session_key
            
            # Yangi session kalitini cache'ga saqlash
            if session_key:
                cache.set(f'user_session_{user.id}_{session_key}', True, timeout=settings.SESSION_COOKIE_AGE)
            
            return redirect('announcement:list')
        else:
            # login.html va auth/login.html ikkala holat ham mavjud, shu sababli ikkala ko'rinishda ham qaytaramiz
            try:
                return render(request, 'auth/login.html', {
                    'error': 'Username yoki password xato!'
                })
            except:
                return render(request, 'login.html', {
                    'error': 'Username yoki password xato!'
                })
    
    try:
        return render(request, 'auth/login.html')
    except:
        return render(request, 'login.html')

def logout_view(request):
    logout(request)
    return redirect('announcement:list')

@login_required
def announcement_list(request):
    # Faqat birinchi e'lonni olish
    announcement = Announcement.objects.first()
    return render(request, 'announcement/list.html', {'announcement': announcement})

@login_required
def create_announcement(request):
    # Agar birorta e'lon mavjud bo'lsa, yaratishga ruxsat bermaymiz
    if Announcement.objects.exists():
        messages.error(request, "Faqat bitta e'lon mavjud bo'lishi mumkin!")
        return redirect('announcement:list')
    
    if request.method == 'POST':
        message = request.POST.get('message')
        interval = request.POST.get('interval', 60)
        
        if message:
            announcement = Announcement.objects.create(
                user=request.user,
                message=message,
                interval=interval,
                is_active=False
            )
            messages.success(request, 'Xabar muvaffaqiyatli yaratildi!')
            return redirect('announcement:list')
        else:
            messages.error(request, 'Xabar matni kiritilmagan!')
            
    return render(request, 'announcement/create.html')

@login_required
def edit_announcement(request, announcement_id):
    announcement = get_object_or_404(Announcement, id=announcement_id)
    
    if request.method == 'POST':
        print("POST data:", request.POST)  # Debug
        
        message = request.POST.get('message')
        interval = request.POST.get('interval')
        
        print(f"Yangi qiymatlar: message={message}, interval={interval}")  # Debug
        
        try:
            # E'lonni to'xtatish
            was_active = announcement.is_active
            if was_active:
                announcement.is_active = False
                announcement.save()
                
            # Ma'lumotlarni yangilash    
            announcement.message = message
            announcement.interval = int(interval)
            announcement.save()
            
            messages.success(request, "E'lon muvaffaqiyatli yangilandi va to'xtatildi!")
            
        except Exception as e:
            print(f"Xato: {e}")  # Debug
            messages.error(request, f"Xatolik yuz berdi: {e}")
            
        return redirect('announcement:list')
        
    return render(request, 'announcement/edit.html', {
        'announcement': announcement
    })

@login_required
def start_announcement(request, announcement_id):
    try:
        announcement = Announcement.objects.get(id=announcement_id)
        announcement.is_active = True
        announcement.save()
        
        start_announcement_thread(announcement_id)
        
        return redirect('announcement:list')
        
    except Announcement.DoesNotExist:
        return redirect('announcement:list')

@login_required
def stop_announcement(request, announcement_id):
    announcement = get_object_or_404(Announcement, id=announcement_id)
    announcement.is_active = False
    announcement.save()
    
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'status': 'success'})
    return redirect('announcement:list')

@login_required
def delete_announcement(request, announcement_id):
    # O'chirish funksiyasini o'chirib qo'yamiz
    messages.error(request, "E'lonni o'chirib bo'lmaydi!")
    return redirect('announcement:list')

@login_required
def channel_list(request):
    channels = TelegramChannel.objects.all()
    return render(request, 'announcement/channel_list.html', {'channels': channels})

@login_required
def add_channel(request):
    context = {}
    
    if request.method == 'POST':
        channel = request.POST.get('channel_id')
        name = request.POST.get('name')
        type = request.POST.get('type', 'channel')
        
        if not channel:
            messages.error(request, "Manzil kiritilmagan!")
            return render(request, 'announcement/add_channel.html', context)
        
        try:
            channel = channel.strip()
            name = name.strip() if name else channel
            
            # Kanal formatini tekshirish va tozalash
            if channel.startswith('https://t.me/'):
                channel = '@' + channel[13:]
            elif channel.startswith('t.me/'):
                channel = '@' + channel[5:]
            elif not channel.startswith('@') and not channel.startswith('-100'):
                channel = '@' + channel
            
            # Mavjud kanallarni tekshirish
            if TelegramChannel.objects.filter(channel_id=channel).exists():
                messages.error(request, "Bu kanal/guruh allaqachon qo'shilgan!")
                context.update({'channel': channel, 'name': name, 'type': type})
                return render(request, 'announcement/add_channel.html', context)
            
            # Yangi kanal yaratish
            telegram_channel = TelegramChannel(
                channel_id=channel,
                name=name,
                type=type
            )
            telegram_channel.clean()
            telegram_channel.save()
            
            messages.success(request, "Muvaffaqiyatli qo'shildi!")
            return redirect('announcement:channel_list')
            
        except ValueError as e:
            messages.error(request, str(e))
            context.update({'channel': channel, 'name': name, 'type': type})
        except Exception as e:
            messages.error(request, f"Xatolik yuz berdi: {str(e)}")
            context.update({'channel': channel, 'name': name, 'type': type})
    
    return render(request, 'announcement/add_channel.html', context)

@login_required
def edit_channel(request, channel_id):
    channel = get_object_or_404(TelegramChannel, id=channel_id)
    
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if name:
            channel.name = name
            channel.save()
            messages.success(request, 'Kanal nomi muvaffaqiyatli o\'zgartirildi')
        return redirect('announcement:channel_list')
        
    return render(request, 'announcement/edit_channel.html', {'channel': channel})

@login_required
def toggle_channel(request, channel_id):
    channel = get_object_or_404(TelegramChannel, id=channel_id)
    channel.is_active = not channel.is_active
    channel.save()
    status = "yoqildi" if channel.is_active else "o'chirildi"
    messages.success(request, f'Kanal {status}')
    return redirect('announcement:channel_list')

@login_required
def delete_channel(request, channel_id):
    channel = get_object_or_404(TelegramChannel, id=channel_id)
    channel.delete()
    return redirect('announcement:channel_list')

@login_required
def delete_selected_channels(request):
    if request.method == 'POST':
        selected_channels = request.POST.getlist('selected_channels')
        if selected_channels:
            # O'chirilgan kanallar sonini hisoblash
            deleted_count = TelegramChannel.objects.filter(id__in=selected_channels).count()
            
            # Kanallarni o'chirish
            TelegramChannel.objects.filter(id__in=selected_channels).delete()
            
            # Muvaffaqiyatli xabar
            messages.success(request, f"{deleted_count} ta kanal muvaffaqiyatli o'chirildi!")
        else:
            messages.warning(request, "Hech qanday kanal tanlanmagan")
    
    return redirect('announcement:channel_list')

@login_required
def profile_view(request):
    # Faqat bitta sahifa yaratamiz, menyu sahifasi emas
    return render(request, 'announcement/profile.html')

@login_required
def settings_view(request):
    if request.method == 'POST':
        # Profil ma'lumotlarini yangilash
        user = request.user
        user.first_name = request.POST.get('first_name', '')
        user.last_name = request.POST.get('last_name', '')
        user.email = request.POST.get('email', '')
        user.save()

        # Avatar yuklash
        if 'avatar' in request.FILES:
            try:
                avatar_file = request.FILES['avatar']
                print(f"Avatar fayli olindi: {avatar_file.name}, size: {avatar_file.size}")
                
                if user.profile.avatar:
                    print(f"Eski rasm o'chirilmoqda: {user.profile.avatar.name}")
                    # Eski rasmni o'chirish
                    user.profile.avatar.delete(save=False)
                
                user.profile.avatar = avatar_file
                user.profile.save()
                print(f"Yangi rasm saqlandi: {user.profile.avatar.name}")
                messages.success(request, "Profil muvaffaqiyatli yangilandi!")
            except Exception as e:
                print(f"Xatolik yuz berdi: {str(e)}")
                messages.error(request, f"Rasm yuklashda xatolik: {str(e)}")
        else:
            messages.success(request, "Profil muvaffaqiyatli yangilandi!")
        
        return redirect('announcement:profile')

    return render(request, 'announcement/settings.html', {
        'user': request.user
    })

@login_required
def change_password(request):
    if request.method == 'POST':
        old_password = request.POST.get('old_password')
        new_password1 = request.POST.get('new_password1')
        new_password2 = request.POST.get('new_password2')
        
        if not request.user.check_password(old_password):
            messages.error(request, 'Joriy parol noto\'g\'ri')
            return redirect('announcement:change_password')
            
        if new_password1 != new_password2:
            messages.error(request, 'Yangi parollar mos kelmadi')
            return redirect('announcement:change_password')
            
        request.user.set_password(new_password1)
        request.user.save()
        messages.success(request, 'Parol muvaffaqiyatli o\'zgartirildi')
        return redirect('announcement:login')
        
    return render(request, 'announcement/change_password.html')

def some_view(request):
    try:
        # View logikasi
        with atomic():
            # Database operatsiyalari
            pass
            
    except OperationalError:
        # Database connection qayta tiklanadi
        connection.close()
        return redirect(request.path)
        
    except Exception as e:
        logger.error(f"Xato yuz berdi: {str(e)}")
        messages.error(request, "Xatolik yuz berdi. Iltimos qaytadan urinib ko'ring.")
        return redirect('announcement:list')

def handler404(request, exception):
    return render(request, '404.html', status=404)
