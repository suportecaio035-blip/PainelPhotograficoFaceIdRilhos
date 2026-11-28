"""
GhostWire Photo - Recognition Provider Interface
================================================
Interface base para provedores de reconhecimento facial.
Permite trocar Amazon Rekognition por outro no futuro.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)


@dataclass
class FaceDetection:
    """Resultado de detecção de rosto em uma imagem."""
    face_id: str
    bounding_box: Dict[str, float]  # left, top, width, height (normalized 0-1)
    confidence: float
    image_id: Optional[str] = None  # ID da imagem no provedor


@dataclass
class FaceMatch:
    """Resultado de correspondência facial."""
    face_id: str
    similarity: float  # 0-100
    confidence: float  # 0-100
    external_image_id: Optional[str] = None  # Nosso ID da foto


@dataclass
class IndexFacesResult:
    """Resultado de indexação de faces."""
    success: bool
    face_detections: List[FaceDetection]
    error: Optional[str] = None


@dataclass
class SearchFacesResult:
    """Resultado de busca de faces."""
    success: bool
    matches: List[FaceMatch]
    error: Optional[str] = None


class BaseFaceProvider(ABC):
    """Interface base para provedores de reconhecimento facial."""
    
    @abstractmethod
    def create_collection(self, collection_id: str) -> bool:
        """Cria uma collection para um evento."""
        pass
    
    @abstractmethod
    def delete_collection(self, collection_id: str) -> bool:
        """Deleta uma collection."""
        pass
    
    @abstractmethod
    def index_faces(
        self,
        collection_id: str,
        image_bytes: bytes,
        external_image_id: str,
        detection_attributes: List[str] = None
    ) -> IndexFacesResult:
        """
        Indexa faces de uma imagem na collection.
        external_image_id = nosso photo_id para referência.
        """
        pass
    
    @abstractmethod
    def search_faces_by_image(
        self,
        collection_id: str,
        image_bytes: bytes,
        max_faces: int = 50,
        face_match_threshold: float = 90.0
    ) -> SearchFacesResult:
        """Busca faces semelhantes na collection."""
        pass
    
    @abstractmethod
    def delete_faces(self, collection_id: str, face_ids: List[str]) -> bool:
        """Deleta faces específicas da collection."""
        pass
    
    @abstractmethod
    def list_faces(self, collection_id: str, max_results: int = 100) -> List[FaceDetection]:
        """Lista faces indexadas na collection."""
        pass
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Nome do provedor (ex: 'aws_rekognition')."""
        pass


class FaceProviderError(Exception):
    """Exceção base para erros do provedor facial."""
    pass


class FaceProviderAuthError(FaceProviderError):
    """Erro de autenticação/credenciais."""
    pass


class FaceProviderQuotaError(FaceProviderError):
    """Erro de cota/limite excedido."""
    pass


class FaceProviderNotFoundError(FaceProviderError):
    """Collection ou face não encontrada."""
    pass
