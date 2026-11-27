#!/bin/bash
# One-time env for csearch research jobs on PACE (run inside a job; idempotent). Separate from other projects.
set -euo pipefail
module load python/3.11.9
ROOT=$HOME/scratch/csearch
if [ ! -x "$ROOT/env/bin/python" ]; then
  python -m venv "$ROOT/env"
  "$ROOT/env/bin/pip" install -q --upgrade pip
  "$ROOT/env/bin/pip" install -q torch==2.5.1 --index-url https://download.pytorch.org/whl/cu121
  "$ROOT/env/bin/pip" install -q "transformers==4.57.6" "sentence-transformers==3.4.1" einops numpy
fi
"$ROOT/env/bin/python" -c "import torch, transformers, sentence_transformers; print('env ok', torch.__version__, torch.cuda.is_available(), transformers.__version__)"
