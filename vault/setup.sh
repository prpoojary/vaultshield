#!/bin/bash
# VaultShield Setup Script
# Configures Vault with auth methods, secrets engines, and policies

set -e

export VAULT_ADDR="http://127.0.0.1:8200"
export VAULT_TOKEN="root"

echo ""
echo "================================================"
echo "  VaultShield — Vault Setup"
echo "================================================"
echo ""

# ── Wait for Vault to be ready ───────────────────────
echo "[1/6] Waiting for Vault to start..."
until vault status > /dev/null 2>&1; do
  sleep 2
done
echo "      Vault is up."

# ── Enable Secrets Engines ───────────────────────────
echo ""
echo "[2/6] Enabling secrets engines..."

vault secrets enable -path=secret kv-v2 2>/dev/null || echo "      KV-v2 already enabled"
vault secrets enable database 2>/dev/null          || echo "      Database engine already enabled"

echo "      KV-v2 secrets engine enabled  (like a CyberArk Safe)"
echo "      Database secrets engine enabled (like CyberArk CPM)"

# ── Configure Dynamic PostgreSQL Credentials ─────────
echo ""
echo "[3/6] Configuring dynamic PostgreSQL credentials..."

vault write database/config/appdb \
  plugin_name=postgresql-database-plugin \
  allowed_roles="app-role" \
  connection_url="postgresql://{{username}}:{{password}}@postgres:5432/appdb?sslmode=disable" \
  username="vault_admin" \
  password="admin_pass"

vault write database/roles/app-role \
  db_name=appdb \
  creation_statements="CREATE ROLE \"{{name}}\" WITH LOGIN PASSWORD '{{password}}' \
VALID UNTIL '{{expiration}}'; \
GRANT SELECT ON ALL TABLES IN SCHEMA public TO \"{{name}}\";" \
  default_ttl="1h" \
  max_ttl="24h"

echo "      Dynamic DB credentials configured. TTL: 1h, Max TTL: 24h"

# ── Write Policies ────────────────────────────────────
echo ""
echo "[4/6] Writing least-privilege policies..."

vault policy write app-readonly vault/policies/app-readonly.hcl
vault policy write admin-policy vault/policies/admin.hcl

echo "      app-readonly policy written"
echo "      admin-policy policy written"

# ── Enable AppRole Auth ───────────────────────────────
echo ""
echo "[5/6] Configuring AppRole auth method..."

vault auth enable approle 2>/dev/null || echo "      AppRole already enabled"

vault write auth/approle/role/myapp \
  token_policies="app-readonly" \
  token_ttl=1h \
  token_max_ttl=4h \
  secret_id_ttl=30m \
  secret_id_num_uses=1

ROLE_ID=$(vault read -field=role_id auth/approle/role/myapp/role-id)
SECRET_ID=$(vault write -f -field=secret_id auth/approle/role/myapp/secret-id)

echo "      AppRole configured."
echo "      RoleID:   $ROLE_ID"
echo "      SecretID: $SECRET_ID  (single-use, expires in 30m)"

# ── Enable JWT Auth ───────────────────────────────────
echo ""
echo "[6/6] Configuring JWT auth method..."

vault auth enable jwt 2>/dev/null || echo "      JWT already enabled"

vault write auth/jwt/config \
  jwt_supported_algs="RS256" \
  jwt_validation_pubkeys="$(cat vault/jwt-public-key.pem 2>/dev/null || echo 'placeholder')"

echo "      JWT auth enabled. Update vault/jwt-public-key.pem with your IdP public key."

# ── Enable Audit Logging ──────────────────────────────
echo ""
echo "Enabling audit logging (like CyberArk PSM)..."
vault audit enable file file_path=stdout 2>/dev/null || echo "Audit already enabled"

echo ""
echo "================================================"
echo "  Setup Complete"
echo "================================================"
echo ""
echo "  Vault UI:   http://localhost:8200"
echo "  Token:      root  (dev mode only)"
echo ""
echo "  Export these before running the app:"
echo "  export VAULT_ADDR=http://127.0.0.1:8200"
echo "  export VAULT_ROLE_ID=$ROLE_ID"
echo "  export VAULT_SECRET_ID=$SECRET_ID"
echo ""
