# Pipeline RAG Multi-Tenant (Grupo 2 Contratos & Grupo 9 QoriTalento)

**Curso:** Sistemas Operativos — Semestre 2026-II  
**Escuela Profesional:** Ingeniería Informática y Sistemas (EPIIS – UNAMBA)  
**ID de Proyecto:** P2  
**Integrantes:**
* Carlos Chipana Ortiz
* Mariafe Lima Estrada
* Ribert Cristhiam Sullca Rivero

## 1. Mecanismos del Kernel Linux Implementados
* **Gestión de Procesos (`systemd`):** Servicio nativo `pipeline-rag.service` con `Restart=always` y `RestartSec=3` frente a caídas críticas (`kill -9`).
* **Control de Recursos (`cgroups v2`):** Límites `MemoryHigh=1536M`, `MemoryMax=2048M`, `CPUQuota=150%` y `TasksMax=128`.
* **Memoria Volátil (`tmpfs`):** Credenciales en `/dev/shm/pipeline-rag/secrets.env` con permisos `chmod 600`.
* **Auditoría Inmutable (`chattr +a`):** Bitácora en `/var/log/pipeline-rag/audit.log` protegida contra borrado/alteración.
* **Firewall (`ufw`) y `/proc`:** Puertos `3002`, `3009`, `8000` habilitados y monitoreo de `VmRSS` en `/proc/<PID>/status`.

## 2. Despliegue y Verificación
```bash
./scripts/deploy.sh
sudo kill -9 $(pgrep -f "uvicorn") && sleep 4 && sudo systemctl status pipeline-rag.service --no-pager
ls -la /dev/shm/pipeline-rag && lsattr /var/log/pipeline-rag/audit.log && grep VmRSS /proc/$(pgrep -f "uvicorn")/status

Interfaz web: http://localhost:8000/demo
