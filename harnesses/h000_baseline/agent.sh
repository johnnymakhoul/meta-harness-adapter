#!/usr/bin/env bash
# h000_baseline: stock pi, the setup the adapter was trained in.
# The task instruction is the whole prompt; pi's default system prompt and tools.
set -u
mha-pi -p "$(cat /task/instruction.md)"
