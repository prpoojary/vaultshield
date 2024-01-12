import hvac
import secrets
import logging
import os
import schedule
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("vaultshield.rotator")

VAULT_ADDR  = os.getenv("VAULT_ADDR",  "http://localhost:8200")
VAULT_TOKEN = os.getenv("VAULT_TOKEN", "root")


def get_admin_client() -> hvac.Client:
    """Admin client used only by the rotation service — not the app."""
    client = hvac.Client(url=VAULT_ADDR, token=VAULT_TOKEN)
    if not client.is_authenticated():
        raise RuntimeError("Admin Vault token is invalid or expired.")
    return client


def rotate_static_secret(client: hvac.Client, path: str):
    """
    Rotate a static secret stored in Vault KV.

    Generates a new random value and writes it to Vault.
    The app always reads from Vault — so it gets the new value automatically
    on next read without any restart or config change.

    CyberArk equivalent: CPM rotating a password in a Safe.
    The account holder (app) fetches the new password transparently.
    """
    new_value = secrets.token_urlsafe(32)

    client.secrets.kv.v2.create_or_update_secret(
        path=path,
        secret={"value": new_value},
        mount_point="secret",
    )
    log.info(f"Rotated static secret at: secret/{path}")


def revoke_all_db_leases(client: hvac.Client):
    """
    Force-revoke all active dynamic DB credential leases.

    Useful when you want to invalidate all active sessions immediately,
    for example after a suspected compromise.

    CyberArk equivalent: immediate password change via PVWA or CPM
    to invalidate all active sessions using the old credential.
    """
    try:
        leases = client.sys.list_leases(prefix="database/creds/app-role/")
        keys   = leases.get("data", {}).get("keys", [])

        if not keys:
            log.info("No active DB leases to revoke.")
            return

        for key in keys:
            lease_id = f"database/creds/app-role/{key}"
            client.sys.revoke_lease(lease_id=lease_id)
            log.info(f"Revoked lease: {lease_id}")

    except Exception as e:
        log.warning(f"Could not list/revoke leases: {e}")


def rotation_job():
    """Scheduled rotation job — runs every hour."""
    log.info("Running scheduled secret rotation...")
    client = get_admin_client()
    rotate_static_secret(client, "app/payment-key")
    rotate_static_secret(client, "app/smtp-password")
    log.info("Rotation complete.")


if __name__ == "__main__":
    log.info("VaultShield rotation service started.")
    log.info("Schedule: static secrets rotate every 1 hour.")

    # Seed initial secrets if they don't exist
    client = get_admin_client()
    rotate_static_secret(client, "app/payment-key")
    rotate_static_secret(client, "app/smtp-password")
    log.info("Initial secrets seeded.")

    schedule.every(1).hours.do(rotation_job)

    while True:
        schedule.run_pending()
        time.sleep(30)
