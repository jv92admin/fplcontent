# Fantasy Football League PDF Report Generator
# Generates a beautifully formatted magazine-style PDF from the Fantasy Analyst Master Prompt

param(
    [Parameter(Mandatory=$false)]
    [string]$InputFile = "data/raw/NIT_Parithabangal_FanTrax_Analyst_GW1_Report_Clean.md",
    
    [Parameter(Mandatory=$false)]
    [string]$OutputFile = "data/processed/Fantasy_League_Report_GW1.pdf",
    
    [Parameter(Mandatory=$false)]
    [switch]$Test = $false
)

Write-Host "🏈 Fantasy Football League PDF Report Generator" -ForegroundColor Cyan
Write-Host "=" * 60 -ForegroundColor Gray

# Check if virtual environment exists
$venvPath = "fantrax-env"
if (-not (Test-Path $venvPath)) {
    Write-Host "❌ Virtual environment not found. Please run setup first." -ForegroundColor Red
    exit 1
}

# Activate virtual environment
Write-Host "🔧 Activating virtual environment..." -ForegroundColor Yellow
& "$venvPath\Scripts\Activate.ps1"

# Install dependencies if needed
Write-Host "📦 Checking dependencies..." -ForegroundColor Yellow
python -m pip install reportlab>=4.0.0 markdown>=3.5.0 --quiet

if ($Test) {
    Write-Host "🧪 Running test mode..." -ForegroundColor Green
    python "scripts/test_pdf_generator.py"
} else {
    # Check if input file exists
    if (-not (Test-Path $InputFile)) {
        Write-Host "❌ Input file not found: $InputFile" -ForegroundColor Red
        exit 1
    }
    
    Write-Host "📄 Generating PDF report..." -ForegroundColor Green
    Write-Host "   Input:  $InputFile" -ForegroundColor Gray
    Write-Host "   Output: $OutputFile" -ForegroundColor Gray
    
    # Generate PDF
    python "scripts/pdf_generator.py" "$InputFile" -o "$OutputFile"
    
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✅ PDF report generated successfully!" -ForegroundColor Green
        
        # Show file size
        if (Test-Path $OutputFile) {
            $fileSize = (Get-Item $OutputFile).Length
            $fileSizeKB = [math]::Round($fileSize / 1KB, 2)
            Write-Host "   File size: $fileSizeKB KB" -ForegroundColor Gray
        }
        
        # Ask if user wants to open the PDF
        $response = Read-Host "📖 Would you like to open the PDF now? (y/n)"
        if ($response -eq "y" -or $response -eq "Y") {
            Start-Process $OutputFile
        }
    } else {
        Write-Host "❌ Error generating PDF report." -ForegroundColor Red
        exit 1
    }
}

Write-Host "`n🎉 Process complete!" -ForegroundColor Green
