#!/bin/bash
# ============================================
# PriceTracker - Cron Job Setup Script
# ============================================
#
# This script automates PriceTracker execution using cron (Unix task scheduler).
# Cron runs commands at specified intervals without user interaction.
#
# What it installs:
#   - Price tracking every 6 hours (00:00, 06:00, 12:00, 18:00)
#   - Daily summary notification at 20:00
#
# Usage:
#   chmod +x setup_cron.sh        # Make executable (first time only)
#   ./setup_cron.sh               # Install cron jobs
#   ./setup_cron.sh --status      # Check installed jobs
#   ./setup_cron.sh --remove      # Uninstall cron jobs
#

# Exit immediately on error (-e), undefined variable (-u), or pipe failure (-o pipefail)
set -euo pipefail

# Resolve the absolute path to this script's directory,
# so cron can find the project files regardless of working directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${SCRIPT_DIR}/venv/bin/python"

# Tag appended to cron entries for easy identification and cleanup
CRON_TAG="# pricetracker"

# ---- Cron schedules ----
# Format: minute hour day-of-month month day-of-week
# */6 means "every 6 hours"
TRACK_SCHEDULE="0 */6 * * *"
SUMMARY_SCHEDULE="0 20 * * *"

usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --install     Install cron jobs (default)"
    echo "  --remove      Remove PriceTracker cron jobs"
    echo "  --status      Show current PriceTracker cron jobs"
    echo "  --help        Show this help message"
}

install_cron() {
    echo "Installing PriceTracker cron jobs..."

    # Verify the virtual environment exists before installing
    if [ ! -f "$PYTHON_BIN" ]; then
        echo "Error: Virtual environment not found at ${SCRIPT_DIR}/venv"
        echo "Run: python -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
        exit 1
    fi

    # Step 1: Remove any existing PriceTracker entries (idempotent reinstall)
    crontab -l 2>/dev/null | grep -v "$CRON_TAG" | crontab - 2>/dev/null || true

    # Step 2: Append new cron entries to the existing crontab.
    # Each entry: cd to project dir, run the CLI command, log output to cron.log
    (
        crontab -l 2>/dev/null || true
        echo "${TRACK_SCHEDULE} cd ${SCRIPT_DIR} && ${PYTHON_BIN} -m src.cli track >> ${SCRIPT_DIR}/logs/cron.log 2>&1 ${CRON_TAG}"
        echo "${SUMMARY_SCHEDULE} cd ${SCRIPT_DIR} && ${PYTHON_BIN} -m src.cli summary >> ${SCRIPT_DIR}/logs/cron.log 2>&1 ${CRON_TAG}"
    ) | crontab -

    echo ""
    echo "Cron jobs installed successfully:"
    echo "  - Price tracking: every 6 hours (00:00, 06:00, 12:00, 18:00)"
    echo "  - Daily summary:  every day at 20:00"
    echo ""
    echo "Logs: ${SCRIPT_DIR}/logs/cron.log"
    echo "Verify: ./setup_cron.sh --status"
}

remove_cron() {
    echo "Removing PriceTracker cron jobs..."
    # Filter out all lines containing the CRON_TAG from the crontab
    crontab -l 2>/dev/null | grep -v "$CRON_TAG" | crontab - 2>/dev/null || true
    echo "Done. All PriceTracker cron jobs removed."
}

show_status() {
    echo "Current PriceTracker cron jobs:"
    echo ""
    crontab -l 2>/dev/null | grep "$CRON_TAG" || echo "  (none installed)"
}

# ---- Parse command-line arguments ----
case "${1:-}" in
    --remove)
        remove_cron
        ;;
    --status)
        show_status
        ;;
    --help|-h)
        usage
        ;;
    --install|"")
        install_cron
        ;;
    *)
        echo "Unknown option: $1"
        usage
        exit 1
        ;;
esac
