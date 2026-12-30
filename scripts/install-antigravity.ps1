# Install humanity-plugin into Antigravity's global plugin directory (%USERPROFILE%\.gemini\config\plugins\humanity)
param(
    [switch]$DisableMemory
)
$ErrorActionPreference = 'Stop'
$src = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$dst = Join-Path $env:USERPROFILE '.gemini\config\plugins\humanity'

Write-Host "Syncing uv environment in $src ..."
Push-Location $src
try {
    & uv sync --all-packages
} finally {
    Pop-Location
}

New-Item -ItemType Directory -Force -Path $dst | Out-Null

# Copy manifest, rules, skills, agents
Copy-Item -LiteralPath (Join-Path $src 'plugin.json') -Destination $dst -Force
Copy-Item -LiteralPath (Join-Path $src 'README.md') -Destination $dst -Force
foreach ($dir in @('rules', 'skills', 'agents')) {
    $targetDir = Join-Path $dst $dir
    if (Test-Path $targetDir) { Remove-Item -Recurse -Force $targetDir }
    Copy-Item -Recurse -Force -LiteralPath (Join-Path $src $dir) -Destination $targetDir
}

# Write absolute-directory mcp_config.json and hooks.json pointing at $src so uv uses the synced venv directly
$memFlag = if ($DisableMemory) { 'false' } else { 'true' }
$srcFwd = $src -replace '\\', '/'

$mcpCfg = @{
    mcpServers = @{
        humanity = @{
            command = 'uv'
            args    = @('run', '--directory', $srcFwd, '--package', 'humanity-mcp', '--no-sync', 'humanity-mcp')
            env     = @{
                HUMANITY_ENABLE_MEMORY = $memFlag
            }
        }
    }
}
$mcpCfg | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $dst 'mcp_config.json') -Encoding UTF8

$hooksCfg = @{
    'humanity-social-and-refutation' = @{
        PreInvocation = @(
            @{
                type    = 'command'
                command = "uv run --directory `"$srcFwd`" --package humanity-hooks --no-sync humanity-hook agy pre-invocation"
                timeout = 5
            }
        )
        Stop = @(
            @{
                type    = 'command'
                command = "uv run --directory `"$srcFwd`" --package humanity-hooks --no-sync humanity-hook agy stop"
                timeout = 5
            }
        )
    }
}
$hooksCfg | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $dst 'hooks.json') -Encoding UTF8

Write-Host "Installed Antigravity plugin to: $dst"
Write-Host "Memory enabled: $memFlag"
