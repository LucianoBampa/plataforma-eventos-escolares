
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateHealthStorage(FileSystemStorage):
    """
    Armazenamento privado para documentos de saúde.

    Os arquivos não possuem URL pública.
    O acesso deverá ocorrer futuramente por uma operação
    autenticada e autorizada.
    """

    def __init__(self):
        super().__init__(
            location=settings.PRIVATE_HEALTH_ROOT,
            file_permissions_mode=0o600,
            directory_permissions_mode=0o700,
        )

    def url(self, name):
        raise ValueError(
            "Documentos de saúde não possuem acesso por URL pública."
        )
