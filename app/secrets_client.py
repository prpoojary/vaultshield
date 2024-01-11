import hvac
import os
import psycopg2
import logging
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("vaultshield")

VAULT_ADDR = os.getenv("VAULT_ADDR", "http://localhost:8200")
ROLE_ID    = os.getenv("VAULT_ROLE_ID")
SECRET_ID  = os.getenv("VAULT_SECRET_ID")


def authenticate() -> hvac.Client:
    """
    Authenticate to Vault using AppRole.

    AppRole is designed for non-human identities (machines, pipelines, services).
    RoleID  — non-sensitive identifier, safe to store in app config.
    SecretID — sensitive, injected at runtime, single-use to prevent replay attacks.

    CyberArk equivalent: Conjur / AppID authentication for non-human accounts.
    """
    if not ROLE_ID or not SECRET_ID:
        raise ValueError(
            "VAULT_ROLE_ID and VAULT_SECRET_ID must be set. "
            "Run vault/setup.sh to generate them."
        )

    client = hvac.Client(url=VAULT_ADDR)

    response = client.auth.approle.login(
        role_id=ROLE_ID,
        secret_id=SECRET_ID,
    )

    client.token = response["auth"]["client_token"]
    token_ttl    = response["auth"]["lease_duration"]

    log.info(f"Authenticated to Vault via AppRole. Token TTL: {token_ttl}s")
    return client


def get_db_credentials(client: hvac.Client) -> dict:
    """
    Fetch dynamic, short-lived PostgreSQL credentials from Vault.

    Vault creates a real DB user on demand with a TTL.
    When the TTL expires, Vault automatically drops the user.
    No shared credentials. No manual rotation needed.

    CyberArk equivalent: CPM (Central Policy Manager) generating
    one-time-use credentials for a privileged account.
    """
    creds = client.secrets.database.generate_credentials(name="app-role")

    username = creds["data"]["username"]
    password = creds["data"]["password"]
    lease_id = creds["lease_id"]
    ttl      = creds["lease_duration"]

    log.info(f"Got ephemeral DB user: {username} | TTL: {ttl}s | Lease: {lease_id}")
    return {
        "username": username,
        "password": password,
        "lease_id": lease_id,
        "ttl":      ttl,
    }


def get_static_secret(client: hvac.Client, path: str) -> dict:
    """
    Read a static secret from Vault KV store.

    CyberArk equivalent: retrieving a password from a Safe via PVWA API.
    """
    response = client.secrets.kv.v2.read_secret_version(
        path=path,
        mount_point="secret",
    )
    log.info(f"Read static secret from: secret/{path}")
    return response["data"]["data"]


def connect_db(creds: dict):
    """Connect to PostgreSQL using Vault-issued ephemeral credentials."""
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "appdb"),
        user=creds["username"],
        password=creds["password"],
    )
    return conn


def inspect_token(client: hvac.Client):
    """
    Print current token metadata.

    Useful for auditing — shows policies attached, TTL, and accessor ID.
    CyberArk equivalent: reviewing which Safe permissions an account has via PVWA.
    """
    info = client.auth.token.lookup_self()
    data = info["data"]
    log.info("Token info:")
    log.info(f"  Accessor:  {data['accessor']}")
    log.info(f"  Policies:  {data['policies']}")
    log.info(f"  TTL:       {data['ttl']}s")
    log.info(f"  Renewable: {data['renewable']}")


if __name__ == "__main__":
    log.info("Starting VaultShield demo...")

    # Step 1: Authenticate using AppRole (non-human identity)
    vault = authenticate()

    # Step 2: Inspect token to confirm least-privilege policy is applied
    inspect_token(vault)

    # Step 3: Fetch dynamic DB credentials (auto-expiring, never hardcoded)
    db_creds = get_db_credentials(vault)

    # Step 4: Connect to DB using ephemeral credentials
    conn = connect_db(db_creds)
    cur  = conn.cursor()
    cur.execute("SELECT current_user, now();")
    row = cur.fetchone()
    log.info(f"DB connected as: {row[0]} at {row[1]}")
    conn.close()

    log.info("Done. DB user will be auto-dropped by Vault after TTL expires.")
