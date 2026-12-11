import os
import requests

BASE_URL = "https://qoritalento-production.up.railway.app/api/v1"
EMAIL = os.getenv("QT_EMAIL")
PASSWORD = os.getenv("QT_PASSWORD")

if not EMAIL or not PASSWORD:
    raise RuntimeError("Faltan variables de entorno QT_EMAIL y QT_PASSWORD.")

session = requests.Session()
session.headers.update({"X-Qori-Client": "web"})

resp = session.post(f"{BASE_URL}/auth/login", json={"email": EMAIL, "password": PASSWORD}, timeout=15)
resp.raise_for_status()
print("Login exitoso. Cookie qt_session:", "qt_session" in session.cookies.get_dict())

jobs = session.get(f"{BASE_URL}/recruiter/jobs", params={"page": 1, "page_size": 50}, timeout=15).json().get("items", [])
print(f"Ofertas encontradas: {len(jobs)}")

for job in jobs:
    job_id = job["id"]
    apps = session.get(f"{BASE_URL}/recruiter/jobs/{job_id}/applications", params={"page": 1}, timeout=15).json().get("items", [])
    for app in apps:
        app_id = app["id"]
        ext = session.get(f"{BASE_URL}/recruiter/applications/{app_id}/cv-extraction", timeout=15)
        if ext.status_code != 200:
            continue
        doc_id = (ext.json().get("document") or {}).get("id")
        if not doc_id:
            continue

        pdf_resp = session.get(f"{BASE_URL}/recruiter/applications/{app_id}/cv/{doc_id}", timeout=30)
        pdf_resp.raise_for_status()

        out_file = f"data/downloads/cv_{app_id}_{doc_id}.pdf"
        with open(out_file, "wb") as f:
            f.write(pdf_resp.content)
        print(f"Descargado: {out_file} ({len(pdf_resp.content)} bytes)")
        raise SystemExit(0)

print("No se encontraron postulaciones con CV.")
