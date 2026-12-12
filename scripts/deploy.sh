#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/home/carlos/pipeline-rag-contratos"
RAM_DIR="/dev/shm/pipeline-rag"
LOG_DIR="/var/log/pipeline-rag"
SERVICE_FILE="pipeline-rag.service"

echo "[1/5] Configurando almacenamiento volatil en RAM (tmpfs)..."
sudo mkdir -p "$RAM_DIR"
sudo chown carlos:carlos "$RAM_DIR"
sudo chmod 700 "$RAM_DIR"

if [ ! -f "$RAM_DIR/secrets.env" ]; then
  cat <<'SECRETS' > "$RAM_DIR/secrets.env"
QORITALENTO_BASE_URL="https://qoritalento-production.up.railway.app/api/v1"
G2_BASE_URL="http://10.0.2.2:3000/api"
G2_EMAIL="usuario@ejemplo.com"
G2_PASSWORD="CAMBIAR_PASSWORD"
SECRETS
  chmod 600 "$RAM_DIR/secrets.env"
  echo "  -> Creado $RAM_DIR/secrets.env (actualiza las credenciales reales antes de ingestar)."
fi

echo "[2/5] Configurando bitacora de auditoria inmutable (chattr +a)..."
sudo mkdir -p "$LOG_DIR"
sudo touch "$LOG_DIR/audit.log"
sudo chown carlos:carlos "$LOG_DIR/audit.log"
sudo chmod 640 "$LOG_DIR/audit.log"
sudo chattr +a "$LOG_DIR/audit.log"

echo "[3/5] Aplicando reglas de Firewall UFW..."
sudo ufw allow 3002/tcp
sudo ufw allow 3009/tcp
sudo ufw allow 8000/tcp

echo "[4/5] Instalando unidad nativa systemd con cgroups v2..."
sudo cp "$APP_DIR/systemd/$SERVICE_FILE" "/etc/systemd/system/$SERVICE_FILE"
sudo systemctl daemon-reload
sudo systemctl enable --now "$SERVICE_FILE"

echo "[5/5] Verificando estado del demonio..."
sudo systemctl status "$SERVICE_FILE" --no-pager
