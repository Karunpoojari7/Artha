param(
    [Parameter(Mandatory=$true)][string]$BackupDir,
    [string]$ContainerName = "artha-postgres",
    [string]$DbUser = "artha",
    [string]$TargetDbName = "artha_db_restore_test",
    [string]$RestoreEvidenceDir = ".\backend\.artha_evidence_restored"
)

$ErrorActionPreference = "Stop"
$dumpFile = Join-Path $BackupDir "artha_db.dump"
if (-not (Test-Path $dumpFile)) {
    throw "Missing PostgreSQL dump file: $dumpFile"
}

Write-Host "[1/3] Creating disposable target database '$TargetDbName'"
docker exec $ContainerName psql -U $DbUser -d postgres -c "DROP DATABASE IF EXISTS $TargetDbName;"
docker exec $ContainerName psql -U $DbUser -d postgres -c "CREATE DATABASE $TargetDbName OWNER $DbUser;"

Write-Host "[2/3] Restoring dump into '$TargetDbName'"
docker cp $dumpFile "${ContainerName}:/tmp/restore.dump"
docker exec $ContainerName pg_restore -U $DbUser -d $TargetDbName --no-owner --exit-on-error /tmp/restore.dump
docker exec $ContainerName rm -f /tmp/restore.dump

$evidenceArchive = Join-Path $BackupDir "artha_evidence.zip"
if (Test-Path $evidenceArchive) {
    Write-Host "[3/3] Restoring evidence vault -> $RestoreEvidenceDir"
    New-Item -ItemType Directory -Force -Path $RestoreEvidenceDir | Out-Null
    Expand-Archive -Path $evidenceArchive -DestinationPath $RestoreEvidenceDir -Force
} else {
    Write-Host "[3/3] No evidence archive in backup directory."
}

Write-Host "Restore verification complete for '$TargetDbName'."
