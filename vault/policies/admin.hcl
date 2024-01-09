# Admin Policy — Full Access
# Only for administrators. Never assigned to application roles.

path "*" {
  capabilities = ["create", "read", "update", "delete", "list", "sudo"]
}
