# CyberArk vs HashiCorp Vault — Study Notes

Personal notes while learning secrets management and PAM concepts.
CyberArk is enterprise-only so I used Vault to understand the underlying design.

---

## Component Mapping

| CyberArk Component | HashiCorp Vault Equivalent | What It Does                                    |
|--------------------|----------------------------|-------------------------------------------------|
| Vault (product)    | Vault server               | Encrypted secrets store                         |
| Safe               | KV mount / namespace       | Logical grouping of secrets with access control |
| CPM                | Dynamic secrets engine     | Auto-generates and rotates credentials          |
| PSM                | Audit device               | Logs every secret access with full context      |
| PVWA               | Vault UI + HTTP API        | Human interface to manage and retrieve secrets  |
| Conjur / AppID     | AppRole auth method        | Non-human / machine identity authentication     |
| Master Policy      | Vault policy (HCL)         | Defines what each identity can access           |

---

## Auth Methods

### AppRole (Non-Human Identity)

Designed for machines, pipelines, and services — not humans.

Two components:
- **RoleID** — like a username. Non-sensitive. Can be embedded in app config or image.
- **SecretID** — like a password. Sensitive. Injected at runtime. Can be configured as single-use.

Why two factors for a machine?
- A leaked RoleID alone is useless without the SecretID.
- Single-use SecretID prevents replay attacks — once used, it is invalid.
- Short TTL on SecretID limits the window of exposure.

Flow:
```
App starts
  └── Reads RoleID from config
  └── Receives SecretID from orchestrator at runtime
  └── Calls /auth/approle/login with both
  └── Vault returns a short-lived token
  └── App uses token to read secrets
  └── Token expires → App re-authenticates
```

CyberArk equivalent: Conjur / CyberArk Secrets Manager for non-human identities.

---

### JWT Auth

App presents a JWT (JSON Web Token) signed by an external identity provider.
Vault verifies the JWT signature using the IdP's public key.
No Vault-managed secret is stored anywhere.

Use cases:
- GitHub Actions pipelines (GitHub signs the JWT)
- AWS EC2 / Lambda (AWS signs the JWT)
- Kubernetes service accounts (K8s signs the JWT)

Why this is better than AppRole for cloud-native:
- Zero secrets to manage. The JWT is issued and signed automatically.
- If a build runner is compromised, the JWT is short-lived and already expired.

---

## Secrets Engines

### KV v2 (Static Secrets)

Stores key-value pairs with full version history.
Every write creates a new version — old values are recoverable.

```
vault kv put secret/app/payment-key value=sk_live_abc123
vault kv get secret/app/payment-key
vault kv metadata get secret/app/payment-key  # shows all versions
```

CyberArk equivalent: A Safe storing a privileged account password.

---

### Database Secrets Engine (Dynamic Secrets)

Vault creates a real database user on demand with a TTL.
When TTL expires, Vault drops the user automatically.

Why this matters:
- No shared credentials across services.
- Leaked credential expires on its own within the TTL window.
- Full audit trail: every credential issued is tied to a specific Vault token.
- No rotation scripts needed — Vault manages the lifecycle entirely.

Traditional approach vs dynamic secrets:
```
Traditional:
  DB has one user "app_user" with password rotated every 90 days.
  Multiple services share the same credential.
  Rotation requires coordinating all consumers.

Dynamic:
  Each request gets a unique user: v-approle-myapp-AbCd1234
  That user expires in 1 hour and is automatically dropped.
  Nothing to rotate. Nothing to share.
```

CyberArk equivalent: CPM generating a unique password per checkout,
with automatic check-in and rotation after use.

---

## Policies (Least Privilege)

Vault policies are HCL files that map secret paths to allowed operations.

Capabilities:
- `create`  — write a new secret
- `read`    — read an existing secret
- `update`  — modify an existing secret
- `delete`  — delete a secret
- `list`    — list secrets at a path
- `sudo`    — perform root-protected operations
- `deny`    — explicitly block access (overrides all other rules)

Least privilege in practice:
```hcl
# App only reads its own DB credentials
path "database/creds/app-role" {
  capabilities = ["read"]
}

# Deny everything else
path "sys/*" {
  capabilities = ["deny"]
}
```

CyberArk equivalent: Safe permissions — defining which accounts can
retrieve, change, or manage passwords in a given Safe.

---

## Audit Logging (PSM Equivalent)

Every Vault operation is logged to the audit device:
- Who authenticated (token accessor)
- What path they accessed
- When it happened
- What the result was (success / denied)

Vault never logs secret values — only metadata.

CyberArk PSM goes further:
- Records full privileged sessions (keystrokes, screen capture)
- Useful for post-incident forensics

---

## Key Insight — Auth vs Authorization

The thing that took me a while to understand:

**Authentication** (auth methods) answers: who are you?
**Authorization** (policies) answers: what can you do?

They are completely decoupled in Vault.

You can swap AppRole for JWT without touching a single policy.
You can add a new policy without changing how the app authenticates.

Same design philosophy in CyberArk:
- How an application authenticates to retrieve a password (Conjur, SDK, PVWA)
  is separate from which Safes it has access to.
