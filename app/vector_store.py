import os
import uuid

from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct
)


class QdrantService:

    def __init__(self):
        self.host = os.getenv("QDRANT_HOST", "qdrant")
        self.port = int(os.getenv("QDRANT_PORT", "6333"))

        self.collection = os.getenv(
            "QDRANT_COLLECTION",
            "contratos_rag"
        )

        self.client = QdrantClient(
            host=self.host,
            port=self.port,
            timeout=60
        )

        self.model = SentenceTransformer(
            "sentence-transformers/all-MiniLM-L6-v2"
        )

        self.vector_size = 384

        self._create_collection()

    def _create_collection(self):

        collections = self.client.get_collections()

        existing = [
            collection.name
            for collection in collections.collections
        ]

        if self.collection not in existing:

            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=self.vector_size,
                    distance=Distance.COSINE
                )
            )

            print(
                f"Coleccion creada: {self.collection}"
            )

        else:
            print(
                f"Coleccion existente: {self.collection}"
            )

    def upsert_chunks(self, chunks, source="unknown"):

        if not chunks:
            return 0

        texts = [
            chunk["text"]
            for chunk in chunks
        ]

        embeddings = self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False
        )

        points = []

        for chunk, embedding in zip(
            chunks,
            embeddings
        ):

            chunk_id = str(
                chunk.get("chunk_id", uuid.uuid4())
            )

            document_id = str(
                chunk.get("document_id", source)
            )

            point_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{source}:{chunk_id}"
                )
            )

            payload = {
                "chunk_id": chunk_id,
                "document_id": document_id,
                "source": source,
                "page": chunk.get("page"),
                "text": chunk["text"]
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

    def search(self, query, limit=5):

        if not query or not query.strip():
            return []

        query_vector = self.model.encode(
            query,
            normalize_embeddings=True
        ).tolist()

        results = self.client.search(
            collection_name=self.collection,
            query_vector=query_vector,
            limit=limit,
            with_payload=True
        )

        return [
            {
                "text": result.payload.get("text", ""),
                "source": result.payload.get("source", ""),
                "document_id": result.payload.get(
                    "document_id", ""
                ),
                "page": result.payload.get("page"),
                "chunk_id": result.payload.get("chunk_id"),
                "score": float(result.score)
            }
            for result in results
        ]

    def collection_info(self):

        return self.client.get_collection(
            collection_name=self.collection
        )
