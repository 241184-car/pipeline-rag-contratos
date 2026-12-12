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


from fastapi.responses import HTMLResponse

@app.get("/demo", response_class=HTMLResponse)
def demo_ui():
    return """
    <!DOCTYPE html>
    <html lang="es">
    <head>
      <meta charset="UTF-8" />
      <title>Pipeline RAG - Demostración Multi-Proyecto</title>
      <style>
        body { font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; max-width: 860px; margin: 40px auto; padding: 0 20px; }
        h1 { color: #38bdf8; font-size: 1.6rem; }
        .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 20px; margin-bottom: 20px; }
        label { display: block; font-size: 0.85rem; color: #94a3b8; margin-bottom: 6px; }
        input, select { width: 100%; padding: 10px; border-radius: 6px; border: 1px solid #475569; background: #0f172a; color: #fff; margin-bottom: 14px; box-sizing: border-box; }
        .row { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
        button { background: #0284c7; color: white; border: none; padding: 12px 20px; border-radius: 6px; font-weight: 600; cursor: pointer; width: 100%; }
        button:hover { background: #0369a1; }
        .answer { white-space: pre-wrap; line-height: 1.5; background: #0f172a; padding: 15px; border-radius: 8px; border-left: 4px solid #38bdf8; }
        .source { background: #0f172a; border: 1px solid #334155; padding: 10px 14px; border-radius: 6px; margin-top: 8px; font-size: 0.88rem; }
        .badge { display: inline-block; background: #0369a1; color: #e0f2fe; padding: 2px 8px; border-radius: 999px; font-size: 0.75rem; margin-right: 6px; }
      </style>
    </head>
    <body>
      <h1>Motor RAG Multi-Proyecto (Contratos &amp; Talento)</h1>
      <div class="card">
        <div class="row">
          <div>
            <label>Proyecto (Aislamiento)</label>
            <select id="project_id">
              <option value="grupo_9">grupo_9 (QoriTalento)</option>
              <option value="grupo_2">grupo_2 (Contratos)</option>
            </select>
          </div>
          <div>
            <label>Tipo de Fuente</label>
            <select id="source_type">
              <option value="">Todos</option>
              <option value="candidate_cv">candidate_cv (CVs)</option>
              <option value="job_offer">job_offer (Ofertas)</option>
                        <option value="contract">contract (Contratos)</option>
            </select>
          </div>
          <div>
            <label>ID Postulación (opcional)</label>
            <input id="applicationId" placeholder="Ej. 605" />
          </div>
        </div>
        <label>Consulta en lenguaje natural</label>
        <input id="question" value="Resume la experiencia laboral, formacion academica y habilidades del candidato" />
        <button onclick="consultar()">Consultar Pipeline RAG</button>
      </div>
      <div id="resultado" class="card" style="display:none;">
        <h3>Respuesta Generada</h3>
        <div id="answer" class="answer"></div>
        <h3 style="margin-top:18px;">Evidencia y Citas Documentales (<span id="count">0</span>)</h3>
        <div id="sources"></div>
      </div>
      <script>
        async function consultar() {
          const payload = {
            project_id: document.getElementById('project_id').value,
            question: document.getElementById('question').value,
            top_k: 3
          };
          const st = document.getElementById('source_type').value;
          const app = document.getElementById('applicationId').value.trim();
          if (st) payload.source_type = st;
          if (app) payload.applicationId = app;

          const res = await fetch('/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
          });
          const data = await res.json();
          document.getElementById('resultado').style.display = 'block';
          document.getElementById('answer').textContent = data.answer;
          document.getElementById('count').textContent = data.retrieved_chunks;
          const box = document.getElementById('sources');
          box.innerHTML = '';
          (data.sources || []).forEach(s => {
            box.innerHTML += `<div class="source">
              <span class="badge">${s.project_id}</span>
              <span class="badge">${s.source_type}</span>
              <strong>${s.document}</strong> (Pág. ${s.page} | DocID: ${s.documentId} | AppID: ${s.applicationId ?? 'N/A'} | Similitud: ${s.similarity})
            </div>`;
          });
        }
      </script>
    </body>
    </html>
    """


from app.grupo2_client import sync_grupo2

@app.post("/ingest/grupo2")
def ingest_grupo2():
    try:
        store, _ = get_services()
        stats = sync_grupo2(store)
        return {
            "status": "success",
            "project_id": "grupo_2",
            **stats,
        }
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error sincronizando DocumentaAI (Grupo 2): {str(e)}")
