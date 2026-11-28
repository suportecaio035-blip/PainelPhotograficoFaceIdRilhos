"""
GhostWire Photo - AWS Rekognition Provider
==========================================
Implementação do provedor facial usando Amazon Rekognition.
"""
import boto3
import logging
from botocore.exceptions import ClientError, BotoCoreError
from typing import List, Dict, Any, Optional

from django.conf import settings

from .base import (
    BaseFaceProvider,
    FaceDetection,
    FaceMatch,
    IndexFacesResult,
    SearchFacesResult,
    FaceProviderError,
    FaceProviderAuthError,
    FaceProviderQuotaError,
    FaceProviderNotFoundError,
)

logger = logging.getLogger(__name__)


class AWSRekognitionProvider(BaseFaceProvider):
    """Provedor facial usando Amazon Rekognition."""
    
    def __init__(self):
        self.region = getattr(settings, 'AWS_REKOGNITION_REGION', 'us-east-1')
        self.collection_prefix = getattr(settings, 'AWS_REKOGNITION_COLLECTION_PREFIX', 'ghostwire-event-')
        
        # Cliente Rekognition
        self.client = boto3.client(
            'rekognition',
            region_name=self.region,
            aws_access_key_id=getattr(settings, 'AWS_ACCESS_KEY_ID', None) or None,
            aws_secret_access_key=getattr(settings, 'AWS_SECRET_ACCESS_KEY', None) or None,
        )
    
    @property
    def provider_name(self) -> str:
        return 'aws_rekognition'
    
    def _get_collection_id(self, event_id: int) -> str:
        """Gera ID da collection para o evento."""
        return f'{self.collection_prefix}{event_id}'
    
    def _handle_client_error(self, e: ClientError, operation: str) -> None:
        """Converte erros do boto3 em exceções customizadas."""
        error_code = e.response['Error']['Code']
        error_msg = e.response['Error']['Message']
        
        logger.error(f'Rekognition {operation} error: {error_code} - {error_msg}')
        
        if error_code in ('InvalidParameterException', 'ResourceNotFoundException'):
            raise FaceProviderNotFoundError(error_msg)
        elif error_code in ('AccessDeniedException', 'UnauthorizedOperation'):
            raise FaceProviderAuthError(error_msg)
        elif error_code in ('LimitExceededException', 'ProvisionedThroughputExceededException'):
            raise FaceProviderQuotaError(error_msg)
        else:
            raise FaceProviderError(f'{operation} failed: {error_msg}')
    
    def create_collection(self, collection_id: str) -> bool:
        """Cria collection no Rekognition."""
        try:
            self.client.create_collection(CollectionId=collection_id)
            logger.info(f'Collection criada: {collection_id}')
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceAlreadyExistsException':
                logger.info(f'Collection já existe: {collection_id}')
                return True
            self._handle_client_error(e, 'create_collection')
            return False
        except BotoCoreError as e:
            logger.exception(f'Erro de conexão ao criar collection {collection_id}')
            raise FaceProviderError(f'Connection error: {str(e)}')
    
    def delete_collection(self, collection_id: str) -> bool:
        """Deleta collection no Rekognition."""
        try:
            self.client.delete_collection(CollectionId=collection_id)
            logger.info(f'Collection deletada: {collection_id}')
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == 'ResourceNotFoundException':
                logger.info(f'Collection não encontrada para deletar: {collection_id}')
                return True
            self._handle_client_error(e, 'delete_collection')
            return False
        except BotoCoreError as e:
            logger.exception(f'Erro de conexão ao deletar collection {collection_id}')
            raise FaceProviderError(f'Connection error: {str(e)}')
    
    def index_faces(
        self,
        collection_id: str,
        image_bytes: bytes,
        external_image_id: str,
        detection_attributes: List[str] = None
    ) -> IndexFacesResult:
        """Indexa faces na collection."""
        try:
            params = {
                'CollectionId': collection_id,
                'Image': {'Bytes': image_bytes},
                'ExternalImageId': external_image_id,
                'MaxFaces': 10,  # Máximo de faces por imagem
                'QualityFilter': 'AUTO',
            }
            
            if detection_attributes:
                params['DetectionAttributes'] = detection_attributes
            else:
                params['DetectionAttributes'] = ['DEFAULT']
            
            response = self.client.index_faces(**params)
            
            detections = []
            for face_record in response.get('FaceRecords', []):
                face = face_record['Face']
                detail = face_record.get('FaceDetail', {})
                
                detections.append(FaceDetection(
                    face_id=face['FaceId'],
                    bounding_box=detail.get('BoundingBox', {}),
                    confidence=detail.get('Confidence', face.get('Confidence', 0)),
                    image_id=external_image_id,
                ))
            
            return IndexFacesResult(
                success=True,
                face_detections=detections,
            )
            
        except ClientError as e:
            self._handle_client_error(e, 'index_faces')
            return IndexFacesResult(success=False, face_detections=[], error=str(e))
        except BotoCoreError as e:
            logger.exception('Erro de conexão no index_faces')
            raise FaceProviderError(f'Connection error: {str(e)}')
    
    def search_faces_by_image(
        self,
        collection_id: str,
        image_bytes: bytes,
        max_faces: int = 50,
        face_match_threshold: float = 90.0
    ) -> SearchFacesResult:
        """Busca faces semelhantes na collection."""
        try:
            response = self.client.search_faces_by_image(
                CollectionId=collection_id,
                Image={'Bytes': image_bytes},
                MaxFaces=max_faces,
                FaceMatchThreshold=face_match_threshold,
            )
            
            matches = []
            for match in response.get('FaceMatches', []):
                face = match['Face']
                matches.append(FaceMatch(
                    face_id=face['FaceId'],
                    similarity=match['Similarity'],
                    confidence=face.get('Confidence', 0),
                    external_image_id=face.get('ExternalImageId'),
                ))
            
            return SearchFacesResult(
                success=True,
                matches=matches,
            )
            
        except ClientError as e:
            self._handle_client_error(e, 'search_faces_by_image')
            return SearchFacesResult(success=False, matches=[], error=str(e))
        except BotoCoreError as e:
            logger.exception('Erro de conexão no search_faces_by_image')
            raise FaceProviderError(f'Connection error: {str(e)}')
    
    def delete_faces(self, collection_id: str, face_ids: List[str]) -> bool:
        """Deleta faces da collection."""
        if not face_ids:
            return True
        
        try:
            self.client.delete_faces(
                CollectionId=collection_id,
                FaceIds=face_ids,
            )
            logger.info(f'Faces deletadas da collection {collection_id}: {face_ids}')
            return True
        except ClientError as e:
            self._handle_client_error(e, 'delete_faces')
            return False
        except BotoCoreError as e:
            logger.exception('Erro de conexão no delete_faces')
            raise FaceProviderError(f'Connection error: {str(e)}')
    
    def list_faces(self, collection_id: str, max_results: int = 100) -> List[FaceDetection]:
        """Lista faces na collection."""
        try:
            faces = []
            paginator = self.client.get_paginator('list_faces')
            
            for page in paginator.paginate(CollectionId=collection_id, PaginationConfig={'MaxItems': max_results}):
                for face in page.get('Faces', []):
                    faces.append(FaceDetection(
                        face_id=face['FaceId'],
                        bounding_box={},  # Não vem no list_faces
                        confidence=face.get('Confidence', 0),
                        image_id=face.get('ExternalImageId'),
                    ))
            
            return faces
            
        except ClientError as e:
            self._handle_client_error(e, 'list_faces')
            return []
        except BotoCoreError as e:
            logger.exception('Erro de conexão no list_faces')
            raise FaceProviderError(f'Connection error: {str(e)}')
