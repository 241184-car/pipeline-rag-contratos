
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel, Field
import psutil
import os

from app.pdf_processor import extract_and_chunk_pdf
from app.vector_store import QdrantService
from app.rag_engine import RAGEngine


app = FastAPI(
    title="Pipeline RAG Contratos",
    description="Servicio de procesamiento y consulta de contratos para G2",
    version="1.0.0"
)

# Servicios compartidos
vector_store = None
rag_engine = None


def get_services():
    global vector_store, rag_engine

    if vector_store is None:
        vector_store = QdrantService()
        rag_engine = RAGEngine(vector_store)

    return vector_store, rag_engine


class QueryRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


@app.get("/health")
def health_check():

    cpu_usage = psutil.cpu_percent(interval=1)
    memory_info = psutil.virtual_memory()

    return {
        "status": "ok",
        "system_resources": {
            "cpu_usage_percent": cpu_usage,
            "memory_used_mb": round(
                memory_info.used / (1024 * 1024), 2
            ),
            "memory_total_mb": round(
                memory_info.total / (1024 * 1024), 2
            )
        },
        "vector_db": "qdrant_connected",
        "model": "SentenceTransformer"
    }


@app.get("/status")
def get_status():

    return {
        "pid": os.getpid(),
        "service": "Pipeline RAG Contratos",
        "active": True
    }


@app.post("/documents")
async def upload_document(file: UploadFile = File(...)):

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Solo se permiten archivos PDF."
        )

    pdf_bytes = await file.read()

    if not pdf_bytes:
        raise HTTPException(
            status_code=400,
            detail="El archivo PDF esta vacio."
        )

    try:
        chunks = extract_and_chunk_pdf(pdf_bytes)

        if not chunks:
            raise HTTPException(
                status_code=422,
                detail="El PDF no contiene texto extraible."
            )

        store, _ = get_services()

        indexed = store.upsert_chunks(
            chunks,
            source=file.filename
        )

        return {
            "status": "success",
            "document": file.filename,
            "total_chunks": len(chunks),
            "indexed_chunks": indexed,
            "message": "Documento procesado e indexado correctamente."
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Error procesando documento: {str(error)}"
        )


@app.post("/query")
def query_documents(request: QueryRequest):

    try:
        _, engine = get_services()

        result = engine.query(
            question=request.question,
            top_k=request.top_k
        )

        return {
            "status": "success",
            **result
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Error realizando consulta: {str(error)}"
        )
