@echo off
REM CMPSuite Pipeline Runner
REM Runs all stages of the pipeline in sequence

echo ========================================
echo CMPSuite - Consent Management Pipeline
echo ========================================
echo.

REM Check if sites.txt exists
if not exist sites.txt (
    echo ERROR: sites.txt not found!
    echo Please create sites.txt with target URLs.
    pause
    exit /b 1
)

echo [1/3] Scraping sites...
python scrape.py
if errorlevel 1 (
    echo ERROR: Scraping failed!
    pause
    exit /b 1
)
echo.

echo [2/3] Detecting banners...
python detect.py
if errorlevel 1 (
    echo ERROR: Detection failed!
    pause
    exit /b 1
)
echo.

echo [3/3] Clustering and validating rules...
python cluster.py
if errorlevel 1 (
    echo ERROR: Clustering failed!
    pause
    exit /b 1
)
echo.

echo ========================================
echo Pipeline completed successfully!
echo Check families/ directory for generated rules.
echo ========================================
pause

