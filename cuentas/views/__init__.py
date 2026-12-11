"""Vistas expuestas por el paquete (las rutas usan `views.<nombre>`)."""

from .auth import (  # noqa: F401
    login_view,
    login_exitoso,
    logout_view,
    registro_view,
    DonappRecuperarView,
    DonappRestablecerView,
)
from .clave import cambiar_clave_inicial  # noqa: F401
from .perfil import (  # noqa: F401
    perfil_donante_actualizar,
    perfil_donante_solicitar_correccion,
    perfil_personal_actualizar,
    perfil_personal_solicitar_correccion,
    perfil_enviar_codigo,
    perfil_confirmar_password,
)
from .usuarios import (  # noqa: F401
    usuario_crear,
    usuario_editar,
    usuario_toggle_estado,
    usuario_solicitar_correccion,
    donante_crear,
    donante_editar,
    donante_toggle_estado,
    donante_solicitar_correccion,
)
from .correcciones import (  # noqa: F401
    correccion_aprobar,
    correccion_rechazar,
    correccion_soporte,
)

from .soporte import (  # noqa: F401
    soporte_view,
    soporte_crear,
    soporte_bandeja,
    soporte_responder,
)
