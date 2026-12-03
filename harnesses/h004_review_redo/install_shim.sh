#!/usr/bin/env bash
# install_shim.sh REALPY CAP: put python3/python wrappers that cap each run at CAP seconds into
# /tmp/mha_bin (prepended to PATH by agent.sh) and, in case pi's bash tool uses a login shell
# that resets PATH, also into /usr/local/sbin when no python lives there already.
REALPY="$1"; CAP="$2"
mkdir -p /tmp/mha_bin
cat > /tmp/mha_bin/python3 <<EOF
#!/usr/bin/env bash
t0=\$(date +%s)
timeout -k 5 $CAP "$REALPY" "\$@"
rc=\$?
if [ \$rc -eq 124 ] || { [ \$rc -eq 137 ] && [ \$(( \$(date +%s) - t0 )) -ge $CAP ]; }; then
  echo "[sandbox] python3 was stopped after ${CAP}s. The machine has 1 CPU and the whole task has a 10-minute limit. Use a faster approach: fewer features or rows, fewer iterations, solver='liblinear', smaller n_estimators, and avoid printing huge outputs." >&2
fi
exit \$rc
EOF
chmod +x /tmp/mha_bin/python3
ln -sf /tmp/mha_bin/python3 /tmp/mha_bin/python
for d in /usr/local/sbin; do
  if [ -d "$d" ] && [ ! -e "$d/python3" ] && [ "$(dirname "$REALPY")" != "$d" ]; then
    cp /tmp/mha_bin/python3 "$d/python3" 2>/dev/null || true
    [ -e "$d/python" ] || ln -sf "$d/python3" "$d/python" 2>/dev/null || true
  fi
done
