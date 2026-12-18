"""Project paths and settings. Every other module imports them from here."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Data
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ISSUES_PATH = PROCESSED_DIR / "issues.jsonl"  # the issues we grade on
CORPUS_PATH = PROCESSED_DIR / "corpus.jsonl"  # every issue, for search_issues
RELEASES_PATH = PROCESSED_DIR / "releases.jsonl"
DOCS_DIR = PROCESSED_DIR / "docs"
GOLD_PATH = DATA_DIR / "gold.jsonl"
GOLD_FIXES_PATH = DATA_DIR / "gold_fixes.jsonl"  # your hand-checked corrections
DEV_SUBSET_PATH = DATA_DIR / "dev_subset.json"  # 300 dev issues for quick experiments

# Outputs
CACHE_DIR = ROOT / "cache"
RESULTS_DIR = ROOT / "results"
RUNS_DIR = RESULTS_DIR / "runs"
RESULTS_CSV = RESULTS_DIR / "results.csv"

# Settings from .env
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
TRIAGE_REPO = os.getenv("TRIAGE_REPO", "")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")  # e.g. http://localhost:11434/v1 for Ollama
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
