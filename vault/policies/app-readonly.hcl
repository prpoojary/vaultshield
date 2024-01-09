# App Policy — Least Privilege
# The application can only read its own credentials.
# It cannot write, delete, or access any other path.

# Read dynamic DB credentials (Vault creates a real DB user on demand)
path "database/creds/app-role" {
  capabilities = ["read"]
}

# Read static secrets stored in KV (e.g. payment API keys, SMTP credentials)
path "secret/data/app/*" {
  capabilities = ["read", "list"]
}

# Allow the app to renew its own token
path "auth/token/renew-self" {
  capabilities = ["update"]
}

# Allow the app to look up its own token info
path "auth/token/lookup-self" {
  capabilities = ["read"]
}

# Explicitly deny everything else
path "sys/*" {
  capabilities = ["deny"]
}

path "auth/*" {
  capabilities = ["deny"]
}
