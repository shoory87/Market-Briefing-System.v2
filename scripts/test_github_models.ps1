param(
    [string]$BriefingType = "morning_briefing",
    [ValidateSet("primary", "fallback", "review")]
    [string]$Step = "primary",
    [string]$Prompt = 'Return a compact JSON object with key ok and value true.'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$EnvPath = Join-Path $Root ".env"

if (-not (Test-Path $EnvPath)) {
    Write-Error ".env is missing. Run scripts/setup_llm_env.ps1 -GitHubOnly first."
}

$envText = Get-Content -Path $EnvPath -Raw -Encoding UTF8
if ($envText -notmatch "(?m)^GITHUB_MODELS_TOKEN=.+") {
    Write-Error "GITHUB_MODELS_TOKEN is missing in .env. Run scripts/setup_llm_env.ps1 -GitHubOnly first."
}

Push-Location $Root
try {
    python -m market_briefing llm-check `
        --briefing-type $BriefingType `
        --step $Step `
        --prompt $Prompt `
        --execute
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
