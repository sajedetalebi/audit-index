# Headless benchmark agents need the installed CLI on PATH.
export PATH="$HOME/.local/bin:$PATH"
# When PATH is uncertain, agents may call the absolute binary instead:
#   ~/.local/bin/audit-index  /  ~/.local/bin/audit-trace
