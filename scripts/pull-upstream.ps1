<#
.SYNOPSIS
  Pull the latest upstream changes for the third-party skills (subtree), then
  re-assert this repo's layout so upstream junk never creeps back in.

.DESCRIPTION
  Two third-party skills are vendored into this monorepo with `git subtree`,
  tracking YOUR forks on GitHub:

      paper-fetch-skill  ->  pf-fork/main        (https://github.com/ArmourPiercer1/paper-fetch-skill)
      scansci-pdf        ->  scansci-fork/master (https://github.com/ArmourPiercer1/scansci-pdf)

  BEFORE running this, sync each fork with its upstream original author on
  GitHub: open the fork page and click "Sync fork" (or run `gh repo sync`).
  This script then merges the fork's latest content into the subdirectories.

  WHY THE NORMALIZATION STEP (the "subtree recurrence" fix):
  `git subtree pull` faithfully brings in EVERYTHING the upstream fork commits,
  and it does so via a git merge -- which bypasses .gitignore. The upstream
  scansci-pdf fork commits runtime junk (browser caches: GrShaderCache/,
  GraphiteDawnCache/, Local State, BrowserMetrics*, downloaded *.txt papers,
  .codex/, ...), so every pull re-adds ~20 tracked files this repo does not
  want. Separately, upstream ships its Claude skill as `scansci-pdf/skill/SKILL.md`;
  cc-switch names a deployed skill after the folder that directly contains
  SKILL.md, so that path would deploy as a skill literally called "skill". This
  repo instead keeps the skill at `scansci-pdf/skills/scansci-pdf/SKILL.md`
  (deploys as "scansci-pdf").

  After each pull this script therefore:
    (a) untracks every file under the prefix that matches an ignore rule
        (root .gitignore AND the subtree's own nested .gitignore) -- files are
        left on disk (they're ignored; caches may be locked), just untracked;
    (b) removes extra unwanted paths that .gitignore does not cover
        (scansci-pdf/skill/);
    (c) completes the merge (resolving delete/modify conflicts on those paths)
        or records the cleanup as a small follow-up commit.
  It NEVER untracks a SKILL.md, so canonical skills are always safe. If upstream
  meaningfully changes its own skill/SKILL.md and you want those edits, recover
  it from git history and port them into scansci-pdf/skills/scansci-pdf/ by hand.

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

# git uses stderr for normal progress ("From https://...") and legitimately
# returns non-zero here (e.g. a subtree merge conflict). Under 'Stop', PowerShell
# 5.1 turns that stderr into a terminating error and aborts mid-run. So keep the
# default 'Continue' and check state explicitly (merge markers, LASTEXITCODE);
# guard the few must-succeed cmdlets with -ErrorAction Stop individually.
$ErrorActionPreference = 'Continue'

# Always operate from the repo root (parent of scripts/).
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot -ErrorAction Stop

function Sync-Fork([string]$Fork) {
    Write-Host ">> Syncing fork '$Fork' with its upstream..." -ForegroundColor Cyan
    gh repo sync $Fork
}

# Untrack files under $Prefix that match an ignore rule but were dragged in by
# the subtree merge. Never touches a SKILL.md. Returns $true if it changed the index.
function Remove-TrackedIgnored([string]$Prefix) {
    $ignored = @(git ls-files -c -i --exclude-standard -- $Prefix) |
        Where-Object { $_ -and ($_ -notmatch '(^|/)SKILL\.md$') }
    if ($ignored.Count -eq 0) { return $false }

    Write-Host (">> normalize[$Prefix]: untracking {0} ignored file(s) dragged in by upstream" -f $ignored.Count) -ForegroundColor Yellow
    $listFile = Join-Path ([System.IO.Path]::GetTempPath()) ("subtree-ign-{0}.txt" -f ([guid]::NewGuid().ToString('N')))
    # BOM-less UTF8, one pathspec per line (handles spaces like "Local State").
    [System.IO.File]::WriteAllLines($listFile, [string[]]$ignored)
    git rm -r --cached --quiet --pathspec-from-file=$listFile
    Remove-Item -LiteralPath $listFile -Force
    return $true
}

function Pull-Subtree {
    param(
        [string]$Prefix,
        [string]$Remote,
        [string]$Branch,
        # Extra unwanted paths not covered by .gitignore (removed from index AND disk).
        [string[]]$AlsoRemove = @()
    )

    Write-Host ">> git subtree pull --prefix=$Prefix $Remote $Branch --squash" -ForegroundColor Cyan
    git fetch $Remote $Branch
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "[$Prefix] git fetch $Remote $Branch failed (network / auth?). Skipping."
        return
    }
    git subtree pull --prefix=$Prefix $Remote $Branch --squash -m "Merge $Remote/$Branch into $Prefix (subtree)"
    $pullExit = $LASTEXITCODE

    $gitDir   = (git rev-parse --git-dir).Trim()
    $midMerge = Test-Path (Join-Path $gitDir 'MERGE_HEAD')

    # A non-zero exit with no merge left behind means the pull never applied
    # (dirty working tree, network, bad ref) -- don't normalize/commit on top of that.
    if ($pullExit -ne 0 -and -not $midMerge) {
        Write-Warning "[$Prefix] subtree pull failed (exit $pullExit) with no merge to resolve -- commit/stash local changes and retry. Nothing changed."
        return
    }

    # --- normalize: undo what upstream drags in that this repo doesn't want ---
    $changed = $false
    if (Remove-TrackedIgnored $Prefix) { $changed = $true }

    foreach ($p in $AlsoRemove) {
        if (Test-Path $p) {
            Write-Host ">> normalize[$Prefix]: removing '$p'" -ForegroundColor Yellow
            git rm -r -f --quiet --ignore-unmatch -- $p | Out-Null
            $changed = $true
        }
    }

    # --- finalize: complete the merge (conflict) or add a follow-up commit ---
    if ($midMerge) {
        $unresolved = @(git diff --name-only --diff-filter=U)
        if ($unresolved.Count -gt 0) {
            Write-Warning "[$Prefix] subtree pull has conflicts OUTSIDE the normalized paths. Resolve them, then run: git commit"
            $unresolved | ForEach-Object { Write-Host "    conflict: $_" -ForegroundColor Red }
            return
        }
        git commit --no-edit --quiet
        Write-Host ">> [$Prefix] resolved delete/modify conflicts on the normalized paths and completed the merge." -ForegroundColor Green
    }
    elseif ($changed) {
        git commit --quiet -m "chore($Prefix): normalize layout after subtree pull (drop upstream junk)"
        Write-Host ">> [$Prefix] normalized layout in a follow-up commit." -ForegroundColor Green
    }
    else {
        Write-Host ">> [$Prefix] layout already clean, nothing to normalize." -ForegroundColor Green
    }
}

if ($SyncFork) {
    if ($Only -in 'all', 'pf')      { Sync-Fork 'ArmourPiercer1/paper-fetch-skill' }
    if ($Only -in 'all', 'scansci') { Sync-Fork 'ArmourPiercer1/scansci-pdf' }
}
else {
    Write-Host "NOTE: not syncing forks. Click 'Sync fork' on GitHub first, or re-run with -SyncFork." -ForegroundColor Yellow
}

if ($Only -in 'all', 'pf')      { Pull-Subtree -Prefix 'paper-fetch-skill' -Remote 'pf-fork'      -Branch 'main'   }
if ($Only -in 'all', 'scansci') { Pull-Subtree -Prefix 'scansci-pdf'        -Remote 'scansci-fork' -Branch 'master' -AlsoRemove @('scansci-pdf/skill') }

Write-Host "`nDone. Review with 'git log --oneline -5' and 'git status', then 'git push'." -ForegroundColor Green
