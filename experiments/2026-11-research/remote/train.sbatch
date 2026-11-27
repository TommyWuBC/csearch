#!/bin/bash
#SBATCH -J cs-train
#SBATCH -p gpu-a100,gpu-l40s,gpu-rtx6000,gpu-v100
#SBATCH -A <your-account>
#SBATCH -q embers
#SBATCH --gres=gpu:1
#SBATCH --mem=48G
#SBATCH -c 8
#SBATCH -t 06:00:00
#SBATCH -o <your-scratch-dir>/csearch/logs/%x-%j.out
# Fine-tunes a reranker: ARGS are ce_train.py arguments (name first). Model is saved under code/.work/ce/<name>.
set -euo pipefail
ROOT=$HOME/scratch/csearch
export HF_HOME=$ROOT/hf
bash $ROOT/code/remote/setup_env.sh
cd $ROOT/code
$ROOT/env/bin/python ce_train.py $ARGS
