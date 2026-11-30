#!/usr/bin/env bash
#SBATCH --job-name=antares-wrf
#SBATCH --nodes=1
#SBATCH --ntasks=24
#SBATCH --cpus-per-task=1
#SBATCH --mem=48G
#SBATCH --time=04:00:00
set -euo pipefail
# Carregue os módulos de compilador/MPI/NetCDF compatíveis com seus binários.
# Ajuste maximum_workers no JSON para 24. A malha permanece a do namelist revisado.
.venv/bin/python main.py --configuration configuration.hpc.json \
  --latitude -22.82 --longitude -47.07 --datetime 2026-11-10T15:00:00Z \
  --min-altitude 1000 --max-altitude 11000 --vertical-step 50 \
  --num-workers 24 --cache-dir cache --output results/campinas_hpc
