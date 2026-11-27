#!/bin/bash
#SBATCH -J cs-embed
#SBATCH -p gpu-a100,gpu-l40s,gpu-rtx6000,gpu-v100
#SBATCH -A <your-account>
#SBATCH -q embers
#SBATCH --gres=gpu:1
#SBATCH --mem=48G
#SBATCH -c 8
#SBATCH -t 06:00:00
#SBATCH -o <your-scratch-dir>/csearch/logs/%x-%j.out
# Embeds the exported public-repo texts with each model in $MODELS (default: SweRank-small, CodeRank).
set -euo pipefail
ROOT=$HOME/scratch/csearch
export HF_HOME=$ROOT/hf
bash $ROOT/code/remote/setup_env.sh
nvidia-smi --query-gpu=name,memory.total --format=csv
for m in ${MODELS:-swerank-small coderank}; do
  $ROOT/env/bin/python $ROOT/code/remote/embed_remote.py $m $ROOT/export $ROOT/vec maxlen=${MAXLEN:-512} batch=${BATCH:-128}
done
echo done
