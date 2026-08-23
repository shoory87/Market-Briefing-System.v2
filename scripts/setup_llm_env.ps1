param(
    [switch]$GitHubOnly,
    [switch]$GeminiOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($GitHubOnly -and $GeminiOnly) {
    Write-Error "Use only one of -GitHubOnly or -GeminiOnly."
}

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$EnvExamplePath = Join-Path $Root ".env.example"
$EnvPath = Join-Path $Root ".env"

function Read-SecretText {
    param([string]$Name)

    $secure = Read-Host -Prompt "$Name (leave empty to keep current value)" -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    }
}

function Set-EnvLine {
    param(
        [string]$Text,
        [string]$Key,
        [string]$Value
    )

    if ([string]::IsNullOrWhiteSpace($Value)) {
        return $Text
    }

    $escapedKey = [Regex]::Escape($Key)
    $line = "$Key=$Value"
    if ($Text -match "(?m)^$escapedKey=") {
        return [Regex]::Replace($Text, "(?m)^$escapedKey=.*$", $line)
    }

    if (-not $Text.EndsWith("`n")) {
        $Text += "`r`n"
    }
    return $Text + $line + "`r`n"
}

if (Test-Path $EnvPath) {
    $envText = Get-Content -Path $EnvPath -Raw -Encoding UTF8
}
elseif (Test-Path $EnvExamplePath) {
    $envText = Get-Content -Path $EnvExamplePath -Raw -Encoding UTF8
}
else {
    $envText = @"
APP_ENV=local
TIMEZONE=Asia/Seoul
OUTPUT_DIR=outputs
LOG_LEVEL=INFO
GITHUB_MODELS_TOKEN=
GEMINI_API_KEY=
MODEL_GPT_STRATEGIST=openai/gpt-4.1
MODEL_GPT_MINI=openai/gpt-4.1-mini
MODEL_GEMINI_FLASH=gemini-3.5-flash
MODEL_GEMINI_LITE=gemini-3.1-flash-lite
LLM_MAX_RETRIES=1
LLM_TIMEOUT_SECONDS=60
LLM_DAILY_BUDGET_LIMIT=0
"@
}

$envText = Set-EnvLine -Text $envText -Key "MODEL_GPT_STRATEGIST" -Value "openai/gpt-4.1"
$envText = Set-EnvLine -Text $envText -Key "MODEL_GPT_MINI" -Value "openai/gpt-4.1-mini"
$envText = Set-EnvLine -Text $envText -Key "MODEL_GEMINI_FLASH" -Value "gemini-3.5-flash"
$envText = Set-EnvLine -Text $envText -Key "MODEL_GEMINI_LITE" -Value "gemini-3.1-flash-lite"

if (-not $GeminiOnly) {
    $githubToken = Read-SecretText "GITHUB_MODELS_TOKEN"
    $envText = Set-EnvLine -Text $envText -Key "GITHUB_MODELS_TOKEN" -Value $githubToken
}

if (-not $GitHubOnly) {
    $geminiKey = Read-SecretText "GEMINI_API_KEY"
    $envText = Set-EnvLine -Text $envText -Key "GEMINI_API_KEY" -Value $geminiKey
}

Set-Content -Path $EnvPath -Value $envText -Encoding UTF8 -NoNewline
Write-Host ".env updated. Secret values were not printed."
Write-Host "Next: python -m market_briefing llm-check --briefing-type morning_briefing --step primary --execute"
