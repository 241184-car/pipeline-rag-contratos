import os
import uuid
from typing import Any, Dict, List, Optional

from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)


class QdrantService:

    def __init__(self):
        self.collection = os.getenv("QDRANT_COLLECTION", "contratos_rag")
        qdrant_path = os.getenv("QDRANT_PATH", "./data/qdrant_storage")
        qdrant_host = os.getenv("QDRANT_HOST")

        if qdrant_host:
            qdrant_port = int(os.getenv("QDRANT_PORT", "6333"))
            self.client = QdrantClient(host=qdrant_host, port=qdrant_port, timeout=60)
        else:
            os.makedirs(qdrant_path, exist_ok=True)
            self.client = QdrantClient(path=qdrant_path)

        self.model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
        self.vector_size = 384
        self._create_collection()

    def _create_collection(self):
        existing = [c.name for c in self.client.get_collections().collections]
        if self.collection not in existing:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=self.vector_size,
                    distance=Distance.COSINE
                )
            )
            print(f"Coleccion creada: {self.collection}")
        else:
            print(f"Coleccion existente: {self.collection}")

    def upsert_chunks(
        self,
        chunks: List[Dict[str, Any]],
        source: str = "unknown",
        project_id: str = "grupo_2",
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        if not chunks:
            return 0

        extra_metadata = extra_metadata or {}
        texts = [chunk["text"] for chunk in chunks]
        embeddings = self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False
        )

        points = []
        for chunk, embedding in zip(chunks, embeddings):
            chunk_id = str(chunk.get("chunk_id", uuid.uuid4()))
            document_id = str(chunk.get("document_id") or extra_metadata.get("documentId") or source)

            point_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{project_id}:{source}:{document_id}:{chunk_id}"
                )
            )

            payload = {
                "project_id": project_id,
                "chunk_id": chunk_id,
                "document_id": document_id,
                "source": source,
                "page": chunk.get("page"),
                "text": chunk["text"],
                **extra_metadata,
            }

            points.append(
                PointStruct(
                    id=point_id,
                    vector=embedding.tolist(),
                    payload=payload
                )
            )

        self.client.upsert(
            collection_name=self.collection,
            points=points,
            wait=True
        )
        return len(points)

    def search(
        self,
        query: str,
        limit: int = 5,
        project_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        if not query or not query.strip():
            return []

        query_vector = self.model.encode(
            query,
            normalize_embeddings=True
        ).tolist()

        must_conditions = []
        if project_id:
            must_conditions.append(
                FieldCondition(key="project_id", match=MatchValue(value=project_id))
            )
        if filters:
            for key, val in filters.items():
                if val is not None:
                    must_conditions.append(
                        FieldCondition(key=key, match=MatchValue(value=str(val)))
                    )

        q_filter = Filter(must=must_conditions) if must_conditions else None

        results = self.client.query_points(
            collection_name=self.collection,
            query=query_vector,
            query_filter=q_filter,
            limit=limit,
            with_payload=True
        ).points

        return [
            {
                "text": result.payload.get("text", ""),
                "source": result.payload.get("source", ""),
                "project_id": result.payload.get("project_id", ""),
                "source_type": result.payload.get("source_type", ""),
                "jobId": result.payload.get("jobId"),
                "applicationId": result.payload.get("applicationId"),
                "document_id": result.payload.get("document_id", ""),
                "candidateName": result.payload.get("candidateName"),
                "page": result.payload.get("page"),
                "chunk_id": result.payload.get("chunk_id"),
                "score": float(result.score)
            }
            for result in results
        ]

    def collection_info(self):
        return self.client.get_collection(collection_name=self.collection)
