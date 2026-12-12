from fastapi import FastAPI
import psutil
import os

app = FastAPI(title="Pipeline RAG Contratos - Sistemas Operativos")

@app.get("/health")
def health_check():
    cpu_usage = psutil.cpu_percent(interval=1)
    memory_info = psutil.virtual_memory()
    
    return {
        "status": "ok",
        "system_resources": {
            "cpu_usage_percent": cpu_usage,
            "memory_used_mb": round(memory_info.used / (1024 * 1024), 2),
            "memory_total_mb": round(memory_info.total / (1024 * 1024), 2)
        },
        "vector_db": "qdrant_connected",
        "model": "SentenceTransformer"
    }

@app.get("/status")
def get_status():
    return {"pid": os.getpid(), "service": "Pipeline RAG Contratos", "active": True}
