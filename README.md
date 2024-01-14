# VaultShield

A self-study project to understand secrets management and PAM (Privileged Access Management) concepts using HashiCorp Vault.

Built while working on a college e-commerce project — noticed hardcoded database passwords and API keys sitting in config files and got curious about how companies actually manage credentials at scale. This is what came out of that rabbit hole.

---

## What This Project Covers

- Configuring HashiCorp Vault with multiple auth methods (AppRole, JWT)
- Writing least-privilege ACL policies
- Dynamic PostgreSQL credentials with TTL-based auto-expiry
- Static secret rotation
- Audit logging
- CI/CD pipeline with built-in secrets scanning (Bandit, TruffleHog)
- Mapping Vault concepts to CyberArk architecture

---

## Project Structure

```
vaultshield/
├── docker-compose.yml          # Vault + PostgreSQL
├── vault/
│   ├── config.hcl              # Vault server config
│   ├── setup.sh                # Configures auth methods, engines, policies
│   └── policies/
│       ├── app-readonly.hcl    # Least-privilege policy for the app
│       └── admin.hcl           # Admin policy
├── app/
│   ├── secrets_client.py       # AppRole auth + dynamic DB credentials demo
│   ├── rotate.py               # Static secret rotation service
│   └── requirements.txt
├── .github/
│   └── workflows/
│       └── pipeline.yml        # CI pipeline with SAST + secrets scan
└── notes/
    └── cyberark-vs-vault.md    # Study notes mapping Vault to CyberArk
```

---

## Quick Start

### Prerequisites

- [Docker](https://www.docker.com/) and Docker Compose
- Python 3.11+
- [Vault CLI](https://developer.hashicorp.com/vault/install)

### 1. Start Vault and PostgreSQL

```bash
docker-compose up -d
```

### 2. Configure Vault

```bash
export VAULT_ADDR=http://127.0.0.1:8200
export VAULT_TOKEN=root

bash vault/setup.sh
```

The setup script will print a `VAULT_ROLE_ID` and `VAULT_SECRET_ID` at the end.

### 3. Set environment variables

```bash
cp .env.example .env
# Open .env and fill in VAULT_ROLE_ID and VAULT_SECRET_ID from the previous step
```

### 4. Install Python dependencies

```bash
pip install -r app/requirements.txt
```

### 5. Run the demo

```bash
python app/secrets_client.py
```

Expected output:
```
[INFO] Authenticated to Vault via AppRole. Token TTL: 3600s
[INFO] Token info:
[INFO]   Policies:  ['app-readonly', 'default']
[INFO]   TTL:       3600s
[INFO] Got ephemeral DB user: v-approle-myapp-AbCd1234 | TTL: 3600s
[INFO] DB connected as: v-approle-myapp-AbCd1234 at 2022-09-14 10:23:11
[INFO] Done. DB user will be auto-dropped by Vault after TTL expires.
```

---

## Auth Methods Configured

### AppRole (for applications and services)

Two-factor authentication for non-human identities:
- **RoleID** — non-sensitive, embedded in app config
- **SecretID** — sensitive, injected at runtime, single-use

```bash
# Get RoleID (safe to store in config)
vault read auth/approle/role/myapp/role-id

# Get a single-use SecretID (inject at runtime only)
vault write -f auth/approle/role/myapp/secret-id
```

### JWT (for CI/CD pipelines)

Authenticate using a JWT signed by an external identity provider.
No Vault-managed secret stored anywhere.

```bash
# Example login
vault write auth/jwt/login role=github-actions jwt=<JWT_TOKEN>
```

---

## Dynamic Secrets

The database secrets engine creates a real PostgreSQL user on demand:

```bash
vault read database/creds/app-role
```

```
Key                Value
---                -----
lease_id           database/creds/app-role/AbCd1234
lease_duration     1h
username           v-approle-myapp-AbCd1234
password           A1b2C3d4E5f6...
```

The user is automatically dropped by Vault after 1 hour.

---

## Vault UI

Access the Vault UI at [http://localhost:8200](http://localhost:8200)

Token: `root` (dev mode only — never use root token in production)

---

## CI Pipeline

The GitHub Actions pipeline runs on every push:

1. **SAST scan** — Bandit scans Python code for security issues
2. **Secrets scan** — TruffleHog scans git history for leaked credentials
3. **Integration test** — Spins up Vault + PostgreSQL, runs setup, tests AppRole auth

---

## Notes

See [notes/cyberark-vs-vault.md](notes/cyberark-vs-vault.md) for detailed study notes
mapping each Vault concept to its CyberArk equivalent.

---

## Tech Stack

- HashiCorp Vault 1.16
- PostgreSQL 15
- Python 3.11 (hvac, psycopg2)
- Docker Compose
- GitHub Actions
