from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel, Field
import psutil
import os

from app.pdf_processor import extract_and_chunk_pdf
from app.vector_store import QdrantService
from app.rag_engine import RAGEngine
from app.qoritalento_client import sync_qoritalento


app = FastAPI(
    title="Pipeline RAG Contratos y Reclutamiento (P2)",
    description="Servicio multi-proyecto aislado por project_id (grupo_2 y grupo_9)",
    version="1.1.0"
)

vector_store = None
rag_engine = None


def get_services():
    global vector_store, rag_engine
    if vector_store is None:
        vector_store = QdrantService()
        rag_engine = RAGEngine(vector_store)
    return vector_store, rag_engine


class QueryRequest(BaseModel):
    project_id: str = Field(default="grupo_9", description="'grupo_9' o 'grupo_2'")
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    jobId: Optional[str] = None
    applicationId: Optional[str] = None
    source_type: Optional[str] = None


@app.get("/health")
def health_check():
    cpu_usage = psutil.cpu_percent(interval=0.5)
    memory_info = psutil.virtual_memory()
    return {
        "status": "ok",
        "system_resources": {
            "cpu_usage_percent": cpu_usage,
            "memory_used_mb": round(memory_info.used / (1024 * 1024), 2),
            "memory_total_mb": round(memory_info.total / (1024 * 1024), 2),
        },
        "vector_db": "qdrant_local",
        "model": "all-MiniLM-L6-v2",
    }


@app.get("/status")
def get_status():
    return {
        "pid": os.getpid(),
        "service": "Pipeline RAG Contratos y Reclutamiento",
        "active": True,
    }


@app.post("/ingest/grupo9")
def ingest_qoritalento():
    try:
        store, _ = get_services()
        stats = sync_qoritalento(store)
        return {
            "status": "success",
            "project_id": "grupo_9",
            **stats,
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Error sincronizando QoriTalento: {str(error)}")


@app.post("/documents")
async def upload_document(
    file: UploadFile = File(...),
    project_id: str = Form(default="grupo_2"),
):
    if project_id not in {"grupo_2", "grupo_9"}:
        raise HTTPException(status_code=400, detail="project_id debe ser 'grupo_2' o 'grupo_9'.")

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo se permiten archivos PDF.")

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="El archivo PDF esta vacio.")

    try:
        chunks = extract_and_chunk_pdf(pdf_bytes)
        if not chunks:
            raise HTTPException(status_code=422, detail="El PDF no contiene texto extraible.")

        store, _ = get_services()
        indexed = store.upsert_chunks(
            chunks,
            source=file.filename,
            project_id=project_id,
            extra_metadata={"source_type": "contract" if project_id == "grupo_2" else "document"},
        )

        return {
            "status": "success",
            "project_id": project_id,
            "document": file.filename,
            "total_chunks": len(chunks),
            "indexed_chunks": indexed,
            "message": "Documento procesado e indexado correctamente.",
        }
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Error procesando documento: {str(error)}")


@app.post("/query")
def query_documents(request: QueryRequest):
    if request.project_id not in {"grupo_2", "grupo_9"}:
        raise HTTPException(status_code=400, detail="project_id debe ser 'grupo_2' o 'grupo_9'.")

    try:
        _, engine = get_services()
        filters = {
            "jobId": request.jobId,
            "applicationId": request.applicationId,
            "source_type": request.source_type,
        }
        result = engine.query(
            question=request.question,
            top_k=request.top_k,
            project_id=request.project_id,
            filters=filters,
        )
        return {"status": "success", **result}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Error realizando consulta: {str(error)}")
