# Deploy d:\EBook to GitHub (for GitHub Pages or Cloudflare Pages)
param(
    [Parameter(Mandatory = $false)]
    [string]$RepoUrl = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".git")) {
    git init
    git branch -M main
}

if (-not (Test-Path ".gitignore")) {
    "*.log`n*.tmp`n" | Out-File -FilePath ".gitignore" -Encoding utf8
}

git add .
git commit -m "chore: update ebook bookshelf and content" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "No new changes to commit." -ForegroundColor Yellow
}

if ($RepoUrl) {
    $existing = git remote get-url origin 2>$null
    if ($existing) {
        git remote set-url origin $RepoUrl
    } else {
        git remote add origin $RepoUrl
    }
    git push -u origin main
    Write-Host "Pushed successfully to $RepoUrl" -ForegroundColor Green
} else {
    Write-Host "Local git repo is ready in $PSScriptRoot." -ForegroundColor Green
    Write-Host "Next step: create an empty GitHub repo, then run:" -ForegroundColor Cyan
    Write-Host "  .\deploy_github_pages.ps1 -RepoUrl 'https://github.com/USER/REPO.git'" -ForegroundColor White
}
