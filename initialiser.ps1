# initialiser.ps1
# À lancer UNE fois sur ton PC Windows. Ce script :
#   1. crée tes clés de signature (elles restent sur ton PC) ;
#   2. crée le dépôt public GitHub et y envoie le projet ;
#   3. confie à GitHub la clé qui signe les mises à jour ;
#   4. lance la première compilation.
param([string]$Depot = 'souterrain')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Stopper($texte) { Write-Host "`nERREUR : $texte" -ForegroundColor Red; exit 1 }
function Etape($texte) { Write-Host "`n== $texte" -ForegroundColor Cyan }
function Lancer($programme) {
    # PowerShell ne s'arrête pas tout seul quand un programme externe échoue.
    & $programme @args
    if ($LASTEXITCODE -ne 0) { Stopper "$programme $($args[0]) $($args[1]) a échoué (code $LASTEXITCODE)." }
}

foreach ($outil in @{ git = 'Git.Git'; gh = 'GitHub.cli' }.GetEnumerator()) {
    if (-not (Get-Command $outil.Key -ErrorAction SilentlyContinue)) {
        Stopper "$($outil.Key) est absent. Lance : winget install $($outil.Value)  puis rouvre PowerShell et recommence."
    }
}
if ($Depot -notmatch '^[A-Za-z0-9._-]+$') { Stopper 'Nom de dépôt invalide.' }

$ErrorActionPreference = 'Continue'
gh auth status *> $null
$connecte = $LASTEXITCODE -eq 0
$ErrorActionPreference = 'Stop'
if (-not $connecte) {
    Etape 'Connexion à GitHub (une page va s''ouvrir)'
    Lancer gh auth login --hostname github.com --git-protocol https --web --scopes 'repo,workflow'
}
Lancer gh auth setup-git
$compte = (gh api user --jq .login)
if (-not $compte) { Stopper 'Compte GitHub introuvable.' }

Etape 'Clés de signature'
$coffre = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Souterrain-cles'
$racine = Join-Path $coffre 'racine-privee.pem'
$signature = Join-Path $coffre 'signature-privee.pem'
$signer = Join-Path $PSScriptRoot 'outils\signer.exe'
if ((Test-Path $racine) -and (Test-Path $signature)) {
    if (-not (Test-Path 'cles\root-pub.pem')) {
        Stopper "Des clés existent dans $coffre, mais ce dossier n'a pas les clés publiques correspondantes. Repars du dossier d'origine."
    }
    Write-Host "Clés déjà présentes dans $coffre : je les garde."
} else {
    if (Test-Path $racine) { Stopper "Clés incomplètes dans $coffre : supprime ce dossier et recommence." }
    if (-not (Test-Path $signer)) { Stopper 'outils\signer.exe est absent du dossier.' }
    New-Item -ItemType Directory -Force $coffre, 'cles', 'signatures\keys' | Out-Null
    $publique = Join-Path $coffre 'signature-publique.pem'
    # 10 ans pour la clé racine, 5 ans pour celle qui signe.
    Lancer $signer create-root-key --priv-key-file $racine --pub-key-file 'cles\root-pub.pem' --expiration 87000h
    Lancer $signer create-artifact-key --root-private-key-file $racine --artifact-priv-key-file $signature --artifact-pub-key-file $publique --expiration 43800h
    Lancer $signer bundle-pub-keys --root-private-key-file $racine --artifact-pub-key-file $publique --bundle-pub-key-file 'signatures\keys\artifact-key-pub.pem'
    Lancer $signer create-revocation-list --revocation-list-file 'signatures\keys\revocation-list.json' --private-root-key $racine --expiration 87000h
}

Etape "Dépôt public $compte/$Depot"
if (-not (Test-Path '.git')) { Lancer git init --quiet -b main }
if (-not (git config user.name)) { Lancer git config user.name $compte }
if (-not (git config user.email)) { Lancer git config user.email "$compte@users.noreply.github.com" }
Lancer git add --all
if (git ls-files | Select-String -Pattern '-privee\.pem$|\.p8$') { Stopper 'Une clé privée allait être publiée : arrêt.' }
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { Lancer git commit --quiet -m 'Souterrain : mise en place' }

$ErrorActionPreference = 'Continue'
gh repo view "$compte/$Depot" *> $null
$existe = $LASTEXITCODE -eq 0
$ErrorActionPreference = 'Stop'
if (-not $existe) {
    Lancer gh repo create "$compte/$Depot" --public --description 'Réseau privé personnel, version modifiée de NetBird'
}
if (-not (git remote)) { Lancer git remote add origin "https://github.com/$compte/$Depot.git" }

# Le secret avant l'envoi : la première compilation en a besoin.
$ErrorActionPreference = 'Continue'
Get-Content -Raw $signature | gh secret set CLE_SIGNATURE --repo "$compte/$Depot"
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) { Stopper 'GitHub a refusé la clé de signature.' }
if ($existe -and (git ls-remote --heads origin main)) { Lancer git pull --quiet --rebase origin main }
Lancer git push --set-upstream origin main

Etape 'Première compilation'
Start-Sleep -Seconds 5
Lancer gh workflow run mise-a-jour.yml --repo "$compte/$Depot"

Write-Host "`nC'est lancé." -ForegroundColor Green
Write-Host "Suivi          : https://github.com/$compte/$Depot/actions"
Write-Host "Téléchargement : https://github.com/$compte/$Depot/releases/latest (une fois la compilation finie)"
Write-Host "`nIMPORTANT : copie le dossier $coffre sur une clé USB." -ForegroundColor Yellow
Write-Host "Sans lui, tu ne pourras plus renouveler la signature des mises à jour."
