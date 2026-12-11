from django.urls import path

from cuentas.decorators import rol_requerido
from . import views

# Las vistas de gestión compartidas admiten ambos roles; cada panel exige el suyo en su URL.
solo_asistente = rol_requerido('asistente')
solo_administrador = rol_requerido('administrador')

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('soporte/', views.soporte_view, name='soporte'),
    path('soporte/nuevo/', views.soporte_crear, name='soporte_crear'),
    path('soporte/bandeja/', views.soporte_bandeja, name='soporte_bandeja'),
    path('soporte/bandeja/<int:pk>/responder/', views.soporte_responder, name='soporte_responder'),
    path('login/exito/', views.login_exitoso, name='login_exitoso'),
    path('logout/', views.logout_view, name='logout'),
    path('cuenta/cambiar-clave/', views.cambiar_clave_inicial, name='cambiar_clave_inicial'),
    path('registro/', views.registro_view, name='registro'),
    path('recuperar/', views.DonappRecuperarView.as_view(), name='recuperar'),
    path('restablecer/<uidb64>/<token>/', views.DonappRestablecerView.as_view(), name='restablecer'),
    path('administrador/usuarios/crear/', views.usuario_crear, name='adm_usuario_crear'),
    path('administrador/usuarios/<int:pk>/editar/', views.usuario_editar, name='adm_usuario_editar'),
    path('administrador/usuarios/<int:pk>/estado/', views.usuario_toggle_estado, name='adm_usuario_estado'),
    path('administrador/usuarios/<int:pk>/solicitar-correccion/', views.usuario_solicitar_correccion,
         name='adm_usuario_correccion'),
    path('administrador/correcciones/<int:pk>/aprobar/', views.correccion_aprobar, name='adm_correccion_aprobar'),
    path('administrador/correcciones/<int:pk>/rechazar/', views.correccion_rechazar, name='adm_correccion_rechazar'),
    path('administrador/correcciones/<int:pk>/soporte/', views.correccion_soporte, name='adm_correccion_soporte'),
    path('administrador/perfil/', solo_administrador(views.perfil_personal_actualizar), name='adm_perfil'),
    path('administrador/perfil/solicitar-correccion/', solo_administrador(views.perfil_personal_solicitar_correccion),
         name='adm_perfil_correccion'),
    path('administrador/perfil/password/enviar-codigo/', solo_administrador(views.perfil_enviar_codigo), name='adm_password_enviar'),
    path('administrador/perfil/password/confirmar/', solo_administrador(views.perfil_confirmar_password),
         name='adm_password_confirmar'),
    path('asistente/donantes/crear/', views.donante_crear, name='asis_donante_crear'),
    path('asistente/donantes/<int:pk>/editar/', views.donante_editar, name='asis_donante_editar'),
    path('asistente/donantes/<int:pk>/estado/', views.donante_toggle_estado, name='asis_donante_estado'),
    path('asistente/donantes/<int:pk>/solicitar-correccion/', views.donante_solicitar_correccion,
         name='asis_donante_correccion'),
    path('asistente/perfil/', solo_asistente(views.perfil_personal_actualizar), name='asis_perfil'),
    path('asistente/perfil/solicitar-correccion/', solo_asistente(views.perfil_personal_solicitar_correccion),
         name='asis_perfil_correccion'),
    path('asistente/perfil/password/enviar-codigo/', solo_asistente(views.perfil_enviar_codigo), name='asis_password_enviar'),
    path('asistente/perfil/password/confirmar/', solo_asistente(views.perfil_confirmar_password), name='asis_password_confirmar'),
    path('usuario/perfil/', views.perfil_donante_actualizar, name='usuario_perfil'),
    path('usuario/perfil/solicitar-correccion/', views.perfil_donante_solicitar_correccion,
         name='usuario_perfil_correccion'),
]
