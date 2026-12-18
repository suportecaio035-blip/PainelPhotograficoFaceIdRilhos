"""
Recognition Providers Package
=============================
Factory para obter provedor facial configurado.
Usa apenas provedor local (rilhos_local).
"""
from django.conf import settings

from .base import BaseFaceProvider, FaceProviderError
from .local_engine import LocalEngineProvider, LocalEngineConfig


def get_face_provider() -> BaseFaceProvider:
    """Retorna instância do provedor facial local."""
    return LocalEngineProvider()


def get_local_engine_config() -> LocalEngineConfig:
    """Get local engine configuration from settings."""
    return LocalEngineConfig(
        detector_path=getattr(settings, 'RILIOS_DETECTOR_PATH', ''),
        embedder_path=getattr(settings, 'RILIOS_EMBEDDER_PATH', ''),
        db_url=getattr(settings, 'RILIOS_DB_URL', ''),
        providers=getattr(settings, 'RILIOS_PROVIDERS', None),
        similarity_threshold=getattr(settings, 'RILIOS_SIMILARITY_THRESHOLD', 0.4),
        max_faces=getattr(settings, 'FACE_MAX_FACES', 50),
        min_face_size=getattr(settings, 'RILIOS_MIN_FACE_SIZE', 64),
        quality_threshold=getattr(settings, 'RILIOS_QUALITY_THRESHOLD', 0.5),
    )


__all__ = [
    'BaseFaceProvider',
    'FaceProviderError',
    'get_face_provider',
    'LocalEngineProvider',
    'LocalEngineConfig',
    'get_local_engine_config',
]