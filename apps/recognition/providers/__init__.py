"""
GhostWire Photo - Recognition Providers Package
================================================
Factory para obter provedor facial configurado.
Suporta AWS Rekognition e Rilios Local Engine.
"""
from django.conf import settings

from .base import BaseFaceProvider, FaceProviderError
from .aws_rekognition import AWSRekognitionProvider
from .local_engine import LocalEngineProvider, LocalEngineConfig


def get_face_provider() -> BaseFaceProvider:
    """
    Retorna instância do provedor facial configurado.
    Suporta 'aws_rekognition' e 'rilios_local'.
    """
    provider_type = getattr(settings, 'FACE_PROVIDER', 'aws_rekognition')

    if provider_type == 'aws_rekognition':
        return AWSRekognitionProvider()
    elif provider_type == 'rilios_local':
        return LocalEngineProvider()
    else:
        raise FaceProviderError(f'Provedor facial não suportado: {provider_type}')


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
    'AWSRekognitionProvider',
    'LocalEngineProvider',
    'LocalEngineConfig',
    'get_local_engine_config',
]