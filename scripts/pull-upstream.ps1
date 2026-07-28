<#
.SYNOPSIS
  Pull the latest upstream changes for the third-party skills (subtree).

.DESCRIPTION
  Two third-party skills are vendored into this monorepo with `git subtree`,
  tracking YOUR forks on GitHub:

      paper-fetch-skill  ->  pf-fork/main      (https://github.com/ArmourPiercer1/paper-fetch-skill)
      scansci-pdf        ->  scansci-fork/master (https://github.com/ArmourPiercer1/scansci-pdf)

  BEFORE running this, sync each fork with its upstream original author on
  GitHub: open the fork page and click "Sync fork" (or run `gh repo sync`).
  This script then merges the fork's latest content into the subdirectories.

  Usage (from the repo root):
      pwsh scripts/pull-upstream.ps1            # pull both
      pwsh scripts/pull-upstream.ps1 -Only pf   # only paper-fetch-skill
      pwsh scripts/pull-upstream.ps1 -Only scansci
#>
[CmdletBinding()]
param(
    [ValidateSet('all', 'pf', 'scansci')]
    [string]$Only = 'all',

    # Also run `gh repo sync <fork>` first to pull the upstream author's
    # changes into your fork automatically (requires gh CLI).
    [switch]$SyncFork
)

$ErrorActionPreference = 'Stop'

# Always operate from the repo root (parent of scripts/).
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function Sync-Fork([string]$Fork) {
    Write-Host ">> Syncing fork '$Fork' with its upstream..." -ForegroundColor Cyan
    gh repo sync $Fork
}

function Pull-Subtree([string]$Prefix, [string]$Remote, [string]$Branch) {
    Write-Host ">> git subtree pull --prefix=$Prefix $Remote $Branch --squash" -ForegroundColor Cyan
    git fetch $Remote $Branch
    git subtree pull --prefix=$Prefix $Remote $Branch --squash
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "subtree pull for '$Prefix' reported a non-zero exit. If you hit a merge conflict, resolve it, then 'git add' + 'git commit'."
    }
}

if ($SyncFork) {
    if ($Only -in 'all', 'pf')      { Sync-Fork 'ArmourPiercer1/paper-fetch-skill' }
    if ($Only -in 'all', 'scansci') { Sync-Fork 'ArmourPiercer1/scansci-pdf' }
}
else {
    Write-Host "NOTE: not syncing forks. Click 'Sync fork' on GitHub first, or re-run with -SyncFork." -ForegroundColor Yellow
}

if ($Only -in 'all', 'pf')      { Pull-Subtree 'paper-fetch-skill' 'pf-fork'      'main'   }
if ($Only -in 'all', 'scansci') { Pull-Subtree 'scansci-pdf'        'scansci-fork' 'master' }

Write-Host "`nDone. Review with 'git log --oneline -5', then 'git push'." -ForegroundColor Green
