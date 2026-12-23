param(
    [string]$ContainerName = "artha-postgres",
    [string]$DbUser = "artha",
    [string]$DbName = "artha_db",
    [string]$EvidenceDir = ".\backend\.artha_evidence",
    [string]$BackupRoot = ".\backups"
)

$ErrorActionPreference = "Stop"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$targetDir = Join-Path $BackupRoot "artha_backup_$stamp"
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null

$dumpFile = Join-Path $targetDir "artha_db.dump"
Write-Host "[1/3] Creating PostgreSQL custom-format dump -> $dumpFile"
docker exec $ContainerName pg_dump -U $DbUser -d $DbName -Fc -f /tmp/artha_db.dump
docker cp "${ContainerName}:/tmp/artha_db.dump" $dumpFile
docker exec $ContainerName rm -f /tmp/artha_db.dump

$evidenceArchive = Join-Path $targetDir "artha_evidence.zip"
if (Test-Path $EvidenceDir) {
    Write-Host "[2/3] Archiving evidence vault -> $evidenceArchive"
    Compress-Archive -Path "$EvidenceDir\*" -DestinationPath $evidenceArchive -Force
} else {
    Write-Host "[2/3] Evidence directory '$EvidenceDir' not present; creating empty marker."
    New-Item -ItemType File -Path (Join-Path $targetDir "NO_EVIDENCE_FILES.txt") | Out-Null
}

Write-Host "[3/3] Generating SHA-256 manifest"
Get-ChildItem -File $targetDir | Get-FileHash -Algorithm SHA256 |
    Select-Object Hash, @{Name="File";Expression={$_.Path | Split-Path -Leaf}} |
    Format-Table -AutoSize | Out-String | Set-Content (Join-Path $targetDir "SHA256SUMS.txt")

Write-Host "Backup complete: $targetDir"
