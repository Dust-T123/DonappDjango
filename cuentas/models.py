"""Cuentas: usuario (con roles) y solicitudes de corrección de datos personales."""

from datetime import date

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models

from core.utils import calcular_edad, opciones


TIPOS_DOCUMENTO = opciones('CC', 'TI', 'CE', 'TE', 'PPT', 'Pasaporte')

PRIORIDADES = opciones('urgente', 'alta', 'media', 'baja')

ESTADOS_USUARIO = opciones('activo', 'inactivo')

ROLES = opciones('donante', 'asistente', 'administrador')

ESTADOS_CORRECCION = opciones('pendiente', 'aprobada', 'rechazada')

# Mismos valores que el enum campo_correccion de la base de datos original.
CAMPOS_CORRECCION = opciones('nombre', 'apellido', 'tipoDocumento', 'numDocumento', 'fechaNacimiento')


def validar_edad_minima(fecha_nacimiento):
    if calcular_edad(fecha_nacimiento) < 14:
        raise ValidationError('El usuario debe tener al menos 14 años.')


class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, **campos):
        if not email:
            raise ValueError('El correo es obligatorio')
        usuario = self.model(email=self.normalize_email(email), **campos)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, email, password=None, **campos):
        campos.setdefault('rol', 'administrador')
        campos.setdefault('is_superuser', True)
        return self.create_user(email, password, **campos)


class Usuario(AbstractBaseUser, PermissionsMixin):
    id = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100, blank=True, default='')
    tipo_documento = models.CharField(max_length=10, choices=TIPOS_DOCUMENTO)
    num_documento = models.CharField(max_length=20, unique=True)
    fecha_nacimiento = models.DateField(validators=[validar_edad_minima])
    direccion = models.CharField(max_length=255)
    email = models.EmailField(max_length=150, unique=True)
    password = models.CharField(max_length=255)
    telefono = models.CharField(max_length=15)
    necesidad = models.CharField(max_length=255, null=True, blank=True)
    prioridad = models.CharField(max_length=10, choices=PRIORIDADES, null=True, blank=True)
    prioridad_verificada_en = models.DateTimeField(null=True, blank=True)
    # Clave temporal (carga masiva o registro por el equipo): se obliga a cambiarla en el primer ingreso.
    debe_cambiar_clave = models.BooleanField(default=False)
    observacion_visita = models.CharField(max_length=500, null=True, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS_USUARIO, default='activo')
    rol = models.CharField(max_length=15, choices=ROLES, default='donante')

    objects = UsuarioManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['nombre', 'tipo_documento', 'num_documento', 'fecha_nacimiento', 'direccion', 'telefono']

    class Meta:
        # Se conserva el nombre original de la tabla (la app se llamaba "core") para no tocar los datos existentes.
        db_table = 'core_usuario'
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(rol='donante')
                           | (models.Q(necesidad__isnull=True) & models.Q(prioridad__isnull=True))),
                name='chk_solo_donante_necesidad',
            )
        ]


    def clean(self):
        super().clean()
        if isinstance(self.fecha_nacimiento, date):
            validar_edad_minima(self.fecha_nacimiento)
        if self.rol != 'donante' and (self.necesidad or self.prioridad):
            raise ValidationError('Esta cuenta no puede tener necesidad ni prioridad.')

    # Campos que intervienen en las reglas de clean(): solo si se tocan hay que validar.
    CAMPOS_VALIDADOS = frozenset({'fecha_nacimiento', 'rol', 'necesidad', 'prioridad'})

    def save(self, *args, **kwargs):
        # El trigger de PostgreSQL ya no existe: la regla de los 14 años y la de
        # necesidad/prioridad se validan aquí al guardar.
        # Un guardado parcial que no toca esos campos (re-hash de la contraseña al iniciar
        # sesión, activar/desactivar...) no debe fallar por un dato antiguo que ya no cumple.
        campos = kwargs.get('update_fields')
        if campos is None or self.CAMPOS_VALIDADOS & set(campos):
            self.clean()
        super().save(*args, **kwargs)

    @property
    def is_active(self):
        return self.estado == 'activo'

    @property
    def is_staff(self):
        return self.rol in ('administrador', 'asistente')

    @property
    def edad(self):
        return calcular_edad(self.fecha_nacimiento)

    def __str__(self):
        return f'{self.nombre} {self.apellido}'.strip()


class CorreccionDatos(models.Model):
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='correcciones')
    solicitante = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='correcciones_solicitadas'
    )
    campo = models.CharField(max_length=20, choices=CAMPOS_CORRECCION)
    valor_anterior = models.CharField(max_length=255)
    valor_nuevo = models.CharField(max_length=255)
    justificacion = models.CharField(max_length=300)
    estado = models.CharField(max_length=15, choices=ESTADOS_CORRECCION, default='pendiente')
    aprobador = models.ForeignKey(
        Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='correcciones_aprobadas'
    )
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    observacion_resolucion = models.CharField(max_length=300, null=True, blank=True)
    soporte_ruta = models.CharField(max_length=255, null=True, blank=True)
    soporte_mime = models.CharField(max_length=100, null=True, blank=True)
    soporte_hash = models.CharField(max_length=64, null=True, blank=True)
    consentimiento = models.BooleanField(default=False)

    class Meta:
        db_table = 'core_correcciondatos'
        verbose_name_plural = 'correcciones de datos'


NIVELES_NOTIFICACION = opciones('info', 'exito', 'aviso', 'alerta')


class Notificacion(models.Model):
    """Aviso dentro del sistema (no depende del correo)."""
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='notificaciones')
    nivel = models.CharField(max_length=10, choices=NIVELES_NOTIFICACION, default='info')
    titulo = models.CharField(max_length=120)
    mensaje = models.CharField(max_length=400)
    enlace = models.CharField(max_length=40, blank=True, default='')
    clave = models.CharField(max_length=80, blank=True, default='', db_index=True)
    leida = models.BooleanField(default=False)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_notificacion'
        ordering = ['-id']
        indexes = [models.Index(fields=['usuario', 'leida'])]
        verbose_name_plural = 'notificaciones'


class Bitacora(models.Model):
    """Constancia de las decisiones tomadas sobre un donante (aprobaciones, excepciones, prioridad)."""
    donante = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='bitacora')
    autor = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL, related_name='bitacora_escrita')
    tipo = models.CharField(max_length=20)
    texto = models.CharField(max_length=500)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'core_bitacora'
        ordering = ['-id']
        verbose_name_plural = 'bitácora'


TIPOS_TICKET = [('duda', 'Duda'), ('error', 'Algo no funciona'), ('sugerencia', 'Sugerencia'), ('otro', 'Otro')]
ESTADOS_TICKET = [('abierto', 'Abierto'), ('en_revision', 'En revisión'), ('resuelto', 'Resuelto')]


class Ticket(models.Model):
    """Mensaje de soporte de una persona con cuenta; el equipo lo responde por correo y por avisos."""
    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='tickets')
    tipo = models.CharField(max_length=12, choices=TIPOS_TICKET, default='duda')
    asunto = models.CharField(max_length=120)
    mensaje = models.CharField(max_length=2000)
    estado = models.CharField(max_length=12, choices=ESTADOS_TICKET, default='abierto')
    respuesta = models.CharField(max_length=2000, blank=True, default='')
    respondido_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name='tickets_respondidos')
    creado = models.DateTimeField(auto_now_add=True)
    respondido_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'core_ticket'
        ordering = ['-id']

    @property
    def numero(self):
        return f'TCK-{self.pk:06d}'

    def __str__(self):
        return f'{self.numero} {self.asunto}'
