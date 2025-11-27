#!/bin/bash
# CMPSuite Pipeline Runner
# Runs all stages of the pipeline in sequence

echo "========================================"
echo "CMPSuite - Consent Management Pipeline"
echo "========================================"
echo ""

# Check if sites.txt exists
if [ ! -f sites.txt ]; then
    echo "ERROR: sites.txt not found!"
    echo "Please create sites.txt with target URLs."
    exit 1
fi

echo "[1/3] Scraping sites..."
python3 scrape.py
if [ $? -ne 0 ]; then
    echo "ERROR: Scraping failed!"
    exit 1
fi
echo ""

echo "[2/3] Detecting banners..."
python3 detect.py
if [ $? -ne 0 ]; then
    echo "ERROR: Detection failed!"
    exit 1
fi
echo ""

echo "[3/3] Clustering and validating rules..."
python3 cluster.py
if [ $? -ne 0 ]; then
    echo "ERROR: Clustering failed!"
    exit 1
fi
echo ""

echo "========================================"
echo "Pipeline completed successfully!"
echo "Check families/ directory for generated rules."
echo "========================================"

