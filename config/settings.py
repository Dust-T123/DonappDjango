"""
Configuración de Donapp (Django).

Todos los valores sensibles o dependientes del entorno se leen del archivo .env
(ver .env.example). Nunca escribas contraseñas ni claves directamente aquí.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ['localhost', '127.0.0.1']),
    DB_HOST=(str, 'localhost'),
    DB_PORT=(str, '5432'),
)
environ.Env.read_env(BASE_DIR / '.env')

# ── Seguridad ────────────────────────────────────────────────────────────────
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

# ── Aplicaciones ─────────────────────────────────────────────────────────────
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
    'cuentas',
    'categorias',
    'donaciones',
    'solicitudes',
    'eventos',
    'visitas',
    'paneles',
    'publico',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'cuentas.middleware.SesionSeguraMiddleware',   # va después de sesión, auth y mensajes
    'cuentas.middleware.ClaveTemporalMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# ── Sesiones y cookies ───────────────────────────────────────────────────────
# Inactividad máxima antes de cerrar la sesión (segundos) y duración absoluta de la cookie.
SESION_INACTIVIDAD_SEG = env.int('SESION_INACTIVIDAD_SEG', default=1800)
SESSION_COOKIE_AGE = env.int('SESION_DURACION_SEG', default=60 * 60 * 8)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
# Poner COOKIES_SEGURAS=True en .env cuando el sitio se sirva por HTTPS.
SESSION_COOKIE_SECURE = env.bool('COOKIES_SEGURAS', default=False)
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ── Base de datos (PostgreSQL) ───────────────────────────────────────────────
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST'),
        'PORT': env('DB_PORT'),
    }
}

# ── Autenticación ────────────────────────────────────────────────────────────
AUTH_USER_MODEL = 'cuentas.Usuario'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'index'
LOGOUT_REDIRECT_URL = 'login'

# El primer hasher es el que se usa para contraseñas nuevas. BCrypt va después
# para poder leer los hashes importados desde Laravel. OJO: Laravel guarda "$2y$10$...",
# que Django NO reconoce tal cual; tras importar usuarios hay que correr
#     python manage.py normalizar_hashes_laravel
# que los deja como "bcrypt$$2b$10$...". En el primer login de cada usuario Django los
# vuelve a hashear con PBKDF2 automáticamente. Mantén bcrypt==4.2.1 (ver requirements.txt).
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.BCryptSHA256PasswordHasher',
    'django.contrib.auth.hashers.BCryptPasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 6}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Los enlaces de recuperación de contraseña duran 1 hora (igual que en Laravel).
PASSWORD_RESET_TIMEOUT = 60 * 60

# ── Internacionalización ─────────────────────────────────────────────────────
LANGUAGE_CODE = 'es-co'
TIME_ZONE = 'America/Bogota'
USE_I18N = True
USE_TZ = True

# ── Archivos estáticos y multimedia ──────────────────────────────────────────
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ── Correo (Django 6.1: MAILERS reemplaza a los EMAIL_* obsoletos) ───────────
# Por defecto los correos se imprimen en la consola (útil en desarrollo).
# Para enviar de verdad, en el .env pon:
#   EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
#   EMAIL_HOST=smtp.gmail.com
#   EMAIL_HOST_USER=...   EMAIL_HOST_PASSWORD=...   (EMAIL_PORT y EMAIL_USE_TLS opcionales)
_email_backend = env(
    'EMAIL_BACKEND', default='django.core.mail.backends.console.EmailBackend'
)
MAILERS = {'default': {'BACKEND': _email_backend}}
if _email_backend.endswith('smtp.EmailBackend'):
    MAILERS['default']['OPTIONS'] = {
        'host': env('EMAIL_HOST'),
        'port': env.int('EMAIL_PORT', default=587),
        'use_tls': env.bool('EMAIL_USE_TLS', default=True),
        'username': env('EMAIL_HOST_USER', default=''),
        'password': env('EMAIL_HOST_PASSWORD', default=''),
    }

DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='Donapp <no-reply@donapp.local>')

# Archivos privados (p. ej. documentos de identidad de las solicitudes de corrección).
# Fuera de MEDIA_ROOT para que nunca se sirvan públicamente.
PRIVATE_MEDIA_ROOT = BASE_DIR / 'storage_privado'

# Endurecimiento para producción: se activa con HTTPS=True en el entorno (por defecto, desarrollo sin cambios).
if env.bool('HTTPS', default=False):
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_CONTENT_TYPE_NOSNIFF = True
    CSRF_TRUSTED_ORIGINS = env.list('CSRF_TRUSTED_ORIGINS', default=[])

# Buzón del equipo para los tickets de soporte; si está vacío se avisa a los administradores activos.
SOPORTE_EMAIL = env('SOPORTE_EMAIL', default='')

# Metas mensuales del reporte de rendimiento (ajústalas a la realidad de la Fundación).
# antiguedad_max = días máximos que debería esperar una solicitud pendiente.
METAS_RENDIMIENTO = {
    'tasa_resolucion': 70,       # % de solicitudes resueltas
    'hogares_ayudados': 50,
    'unidades_entregadas': 200,
    'unidades_recibidas': 300,
    'antiguedad_max': 15,
}


# Aprobación sin visita domiciliaria para casos de bajo riesgo (ver paneles/centro/riesgo.py).
APROBACION_SIN_VISITA = {
    'cantidad_max': 3,    # unidades máximas por solicitud
    'holgura_min': 10,    # unidades que deben sobrar después de entregar
    'tope': 2,            # aprobaciones sin visita permitidas por persona...
    'dias': 90,           # ...en este número de días
}
