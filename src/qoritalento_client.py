import os
import time
from typing import Any, Dict, Generator, List, Optional
import requests

from app.pdf_processor import extract_and_chunk_pdf
from app.vector_store import QdrantService

BASE_URL = os.getenv("QORITALENTO_BASE_URL", "https://qoritalento-production.up.railway.app/api/v1")


class QoriTalentoClient:
    def __init__(self, email: Optional[str] = None, password: Optional[str] = None):
        self.email = email or os.getenv("QT_EMAIL")
        self.password = password or os.getenv("QT_PASSWORD")
        if not self.email or not self.password:
            raise ValueError("Credenciales QT_EMAIL y QT_PASSWORD no configuradas.")

        self.session = requests.Session()
        self.session.headers.update({"X-Qori-Client": "web"})
        self._login_attempts = 0

    def login(self) -> None:
        if self._login_attempts >= 3:
            raise RuntimeError("Se alcanzo el limite de intentos de autenticacion (evitando HTTP 429).")
        self._login_attempts += 1

        resp = self.session.post(
            f"{BASE_URL}/auth/login",
            json={"email": self.email, "password": self.password},
            timeout=30,
        )
        if resp.status_code == 429:
            raise RuntimeError("Rate limit (HTTP 429) alcanzado en /auth/login. Espere antes de reintentar.")
        resp.raise_for_status()
        self._login_attempts = 0

    def _get(self, endpoint: str, **params) -> requests.Response:
        url = f"{BASE_URL}{endpoint}"
        resp = self.session.get(url, params=params, timeout=15)

        if resp.status_code == 401:
            # Intentar renovar sesion vigente con body {} segun spec; si falla, re-login una vez
            refresh = self.session.post(f"{BASE_URL}/auth/session/refresh", json={}, timeout=30)
            if refresh.status_code != 200:
                self.login()
            resp = self.session.get(url, params=params, timeout=15)

        resp.raise_for_status()
        return resp

    def _paginate(self, endpoint: str, **params) -> Generator[Dict[str, Any], None, None]:
        page = 1
        while True:
            data = self._get(endpoint, page=page, **params).json()
            items = data.get("items", [])
            yield from items
            page_size = data.get("page_size") or len(items) or 1
            total = data.get("total", 0)
            if not items or page * page_size >= total:
                break
            page += 1

    def iter_jobs(self) -> Generator[Dict[str, Any], None, None]:
        return self._paginate("/recruiter/jobs", page_size=50)

    def get_job_detail(self, job_id: str) -> Dict[str, Any]:
        return self._get(f"/recruiter/jobs/{job_id}").json()

    def iter_applications(self, job_id: str) -> Generator[Dict[str, Any], None, None]:
        return self._paginate(f"/recruiter/jobs/{job_id}/applications")

    def get_cv_extraction(self, application_id: str) -> Dict[str, Any]:
        return self._get(f"/recruiter/applications/{application_id}/cv-extraction").json()

    def download_cv_pdf(self, application_id: str, document_id: str) -> bytes:
        resp = self._get(f"/recruiter/applications/{application_id}/cv/{document_id}")
        content_type = resp.headers.get("Content-Type", "")
        if "application/pdf" not in content_type:
            raise ValueError(f"Respuesta inesperada para CV {document_id}: Content-Type={content_type}")
        return resp.content


def _format_field(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n- " + "\n- ".join(str(v) for v in value)
    if isinstance(value, dict):
        return "\n".join(f"{k}: {v}" for k, v in value.items())
    return str(value)


def _chunk_plain_text(text: str, chunk_size: int = 400, overlap: int = 40) -> List[Dict[str, Any]]:
    words = text.split()
    if not words:
        return []
    step = chunk_size - overlap
    chunks = []
    for idx, i in enumerate(range(0, len(words), step)):
        fragment = " ".join(words[i:i + chunk_size]).strip()
        if fragment:
            chunks.append({"chunk_id": f"job_c_{idx}", "page": 1, "text": fragment})
    return chunks


def sync_qoritalento(vector_store: QdrantService) -> Dict[str, int]:
    client = QoriTalentoClient()
    client.login()

    jobs_count = 0
    cvs_count = 0
    total_chunks = 0

    for job_item in client.iter_jobs():
        job_id = str(job_item["id"])
        detail = client.get_job_detail(job_id)

        title = detail.get("title") or job_item.get("title") or "Oferta sin titulo"
        description = _format_field(detail.get("description"))
        requirements = _format_field(detail.get("requirements"))
        job_text = f"Oferta Laboral: {title}\nDescripcion: {description}\nRequisitos: {requirements}"

        job_chunks = _chunk_plain_text(job_text)
        total_chunks += vector_store.upsert_chunks(
            chunks=job_chunks,
            source=f"oferta_{job_id}.json",
            project_id="grupo_9",
            extra_metadata={
                "source_type": "job_offer",
                "jobId": job_id,
                "jobTitle": title,
                "documentId": f"job_{job_id}",
            },
        )
        print(f"[G9] Oferta {job_id} ({title}) indexada", flush=True); jobs_count += 1

        for app in client.iter_applications(job_id):
            app_id = str(app["id"])
            try:
                extraction = client.get_cv_extraction(app_id)
            except requests.HTTPError as err:
                if err.response is not None and err.response.status_code in (403, 404):
                    continue
                raise

            doc_info = extraction.get("document")
            if not doc_info or not doc_info.get("id"):
                continue

            doc_id = str(doc_info["id"])
            doc_filename = doc_info.get("filename") or f"cv_{app_id}_{doc_id}.pdf"

            confirmed = extraction.get("confirmed") or {}
            profile = confirmed.get("profile") or {}
            candidate_name = (
                profile.get("full_name")
                or profile.get("name")
                or app.get("name")
                or "Candidato"
            )

            pdf_bytes = client.download_cv_pdf(app_id, doc_id)
            cv_chunks = extract_and_chunk_pdf(pdf_bytes)

            total_chunks += vector_store.upsert_chunks(
                chunks=cv_chunks,
                source=doc_filename,
                project_id="grupo_9",
                extra_metadata={
                    "source_type": "candidate_cv",
                    "jobId": job_id,
                    "jobTitle": title,
                    "applicationId": app_id,
                    "documentId": doc_id,
                    "candidateName": candidate_name,
                },
            )
            print(f"[G9]   -> CV {doc_id} (app {app_id}, {candidate_name}) indexado", flush=True); cvs_count += 1
            time.sleep(0.05)

    return {
        "jobs_indexed": jobs_count,
        "cvs_indexed": cvs_count,
        "total_chunks_indexed": total_chunks,
    }
