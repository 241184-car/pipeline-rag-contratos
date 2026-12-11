import os
import re
from typing import Any, Dict, List, Optional
import requests

from app.pdf_processor import extract_and_chunk_pdf
from app.vector_store import QdrantService

G2_BASE_URL = os.getenv("G2_BASE_URL", "https://dumpbackend.innovationunamba.tech/api").rstrip("/")


class DocumentaAIClient:
    def __init__(self, correo: Optional[str] = None, password: Optional[str] = None):
        self.correo = correo or os.getenv("G2_EMAIL")
        self.password = password or os.getenv("G2_PASSWORD")
        if not self.correo or not self.password:
            raise ValueError("Credenciales G2_EMAIL y G2_PASSWORD no configuradas.")

        self.session = requests.Session()
        self.token: Optional[str] = None

    def login(self) -> None:
        resp = self.session.post(
            f"{G2_BASE_URL}/auth/login",
            json={"correo": self.correo, "password": self.password},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        self.token = data.get("token")
        if not self.token:
            raise RuntimeError("No se recibio token Bearer desde /auth/login de DocumentaAI.")
        self.session.headers.update({"Authorization": f"Bearer {self.token}"})

    def _get(self, endpoint: str, **params) -> requests.Response:
        url = f"{G2_BASE_URL}{endpoint}"
        resp = self.session.get(url, params=params, timeout=20)
        if resp.status_code == 401:
            self.login()
            resp = self.session.get(url, params=params, timeout=20)
        resp.raise_for_status()
        return resp

    def list_documentos(self, estado: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"estado": estado} if estado else {}
        data = self._get("/documentos", **params).json()
        if isinstance(data, list):
            return data
        return data.get("documentos") or data.get("items") or []

    def get_documento_detalle(self, doc_id: str) -> Dict[str, Any]:
        return self._get(f"/documentos/{doc_id}").json()

    def export_documento_pdf(self, doc_id: str) -> bytes:
        resp = self._get(f"/documentos/{doc_id}/exportar", formato="pdf")
        content_type = resp.headers.get("Content-Type", "")
        if "application/pdf" not in content_type and not resp.content.startswith(b"%PDF"):
            raise ValueError(f"Exportacion PDF invalida para documento {doc_id}: Content-Type={content_type}")
        return resp.content


def _extract_text_from_json_content(doc_detail: Dict[str, Any]) -> str:
    nombre = doc_detail.get("nombre") or "Contrato sin titulo"
    descripcion = doc_detail.get("descripcion") or ""
    raw_content = doc_detail.get("contenido")

    parts = [f"Contrato: {nombre}"]
    if descripcion:
        parts.append(f"Descripcion: {descripcion}")

    if isinstance(raw_content, dict):
        cuerpo = raw_content.get("contenido") or raw_content.get("contenidoBaseAplicado") or ""
        form_data = raw_content.get("formData")
        if isinstance(cuerpo, str) and cuerpo.strip():
            clean_html = re.sub(r"<[^>]+>", " ", cuerpo)
            clean_html = re.sub(r"\s+", " ", clean_html).strip()
            parts.append(clean_html)
        if isinstance(form_data, dict) and form_data:
            campos = "; ".join(f"{k}: {v}" for k, v in form_data.items() if v is not None)
            if campos:
                parts.append(f"Datos del formulario: {campos}")
    elif isinstance(raw_content, str) and raw_content.strip():
        clean_html = re.sub(r"<[^>]+>", " ", raw_content)
        parts.append(re.sub(r"\s+", " ", clean_html).strip())

    return "\n".join(parts)


def _chunk_plain_text(text: str, chunk_size: int = 400, overlap: int = 40) -> List[Dict[str, Any]]:
    words = text.split()
    if not words:
        return []
    step = chunk_size - overlap
    chunks = []
    for idx, i in enumerate(range(0, len(words), step)):
        fragment = " ".join(words[i:i + chunk_size]).strip()
        if fragment:
            chunks.append({"chunk_id": f"g2_c_{idx}", "page": 1, "text": fragment})
    return chunks


def sync_grupo2(vector_store: QdrantService) -> Dict[str, int]:
    client = DocumentaAIClient()
    client.login()

    docs = client.list_documentos()
    docs_indexed = 0
    total_chunks = 0

    for item in docs:
        doc_id = str(item.get("id_documento") or item.get("id"))
        nombre = item.get("nombre") or f"contrato_{doc_id}"
        estado = item.get("estado") or "desconocido"

        chunks: List[Dict[str, Any]] = []
        source_filename = f"{nombre}.pdf"

        if estado == "guardado":
            try:
                pdf_bytes = client.export_documento_pdf(doc_id)
                chunks = extract_and_chunk_pdf(pdf_bytes)
            except Exception as err:
                print(f"[G2] Aviso exportando PDF doc {doc_id}, usando JSON detalle: {err}", flush=True)

        if not chunks:
            detalle = client.get_documento_detalle(doc_id)
            texto = _extract_text_from_json_content(detalle)
            chunks = _chunk_plain_text(texto)
            source_filename = f"{nombre}.json"

        if not chunks:
            continue

        total_chunks += vector_store.upsert_chunks(
            chunks=chunks,
            source=source_filename,
            project_id="grupo_2",
            extra_metadata={
                "source_type": "contract",
                "documentId": doc_id,
                "contractTitle": nombre,
                "estado": estado,
            },
        )
        print(f"[G2] Documento {doc_id} ({nombre} [{estado}]) indexado ({len(chunks)} chunks)", flush=True)
        docs_indexed += 1

    return {
        "contracts_indexed": docs_indexed,
        "total_chunks_indexed": total_chunks,
    }
