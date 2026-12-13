<#
.SYNOPSIS
  Stops the Mrunal Printers Portal servers started by start-windows.ps1.
#>
$ErrorActionPreference = 'SilentlyContinue'
foreach ($port in @(8000, 5173)) {
  $owners = Get-NetTCPConnection -LocalPort $port -State Listen | Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($processId in $owners) {
    if ($processId -gt 4) {
      Stop-Process -Id $processId -Force
      Write-Host "Stopped the process listening on port $port (pid $processId)."
    }
  }
}
Write-Host 'Done. (PostgreSQL is left running.)'
