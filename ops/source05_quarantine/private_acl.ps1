param([ValidateSet('initialize','verify')][string]$Mode, [string]$Target)
$ErrorActionPreference = 'Stop'
try {
    $quarantineRoot = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'PAM-Private-Quarantine')).TrimEnd('\')
    $quarantineTarget = [IO.Path]::GetFullPath($Target).TrimEnd('\')
    if ($quarantineTarget -ne $quarantineRoot -and -not $quarantineTarget.StartsWith($quarantineRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'scope' }
    $currentOwnerSid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    foreach ($accountKey in @(Get-ChildItem 'HKCU:\Software\Microsoft\OneDrive\Accounts' -ErrorAction SilentlyContinue)) {
        $syncFolder = (Get-ItemProperty $accountKey.PSPath -Name UserFolder -ErrorAction SilentlyContinue).UserFolder
        if ($syncFolder) {
            $syncRoot = [IO.Path]::GetFullPath($syncFolder).TrimEnd('\')
            if ($quarantineTarget -eq $syncRoot -or $quarantineTarget.StartsWith($syncRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'sync' }
        }
    }
    $historyConfiguration = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\FileHistory\Configuration'
    if (Test-Path -LiteralPath $historyConfiguration) {
        if (@(Get-ChildItem -LiteralPath $historyConfiguration -File -ErrorAction Stop).Count -gt 0) { throw 'backup-needs-review' }
    }
    $backupSchedule = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsBackup\ScheduleParams' -ErrorAction SilentlyContinue
    if ($backupSchedule -and $backupSchedule.ScheduleEnabled) { throw 'backup-needs-review' }
    if ($Mode -eq 'initialize') {
        $newPrivateDirectory = -not (Test-Path -LiteralPath $quarantineTarget)
        if ($newPrivateDirectory) { [IO.Directory]::CreateDirectory($quarantineTarget) | Out-Null }
        $targetItem = Get-Item -LiteralPath $quarantineTarget -Force
        if (-not $targetItem.PSIsContainer -or ($targetItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'directory' }
        if ($newPrivateDirectory) {
            $directorySecurity = New-Object Security.AccessControl.DirectorySecurity
            $directorySecurity.SetOwner($currentOwnerSid)
            $directorySecurity.SetAccessRuleProtection($true, $false)
            $inheritance = [Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [Security.AccessControl.InheritanceFlags]::ObjectInherit
            $ownerAccess = New-Object Security.AccessControl.FileSystemAccessRule($currentOwnerSid, [Security.AccessControl.FileSystemRights]::FullControl, $inheritance, [Security.AccessControl.PropagationFlags]::None, [Security.AccessControl.AccessControlType]::Allow)
            $directorySecurity.AddAccessRule($ownerAccess)
            Set-Acl -LiteralPath $quarantineTarget -AclObject $directorySecurity
        }
        $targetItem.Attributes = $targetItem.Attributes -bor [IO.FileAttributes]::NotContentIndexed
    }
    $targetItem = Get-Item -LiteralPath $quarantineTarget -Force
    if ($targetItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'link' }
    $aclResult = Get-Acl -LiteralPath $quarantineTarget
    if ($aclResult.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $currentOwnerSid.Value) { throw 'owner' }
    if ($targetItem.PSIsContainer -and -not $aclResult.AreAccessRulesProtected) { throw 'inheritance' }
    $rules = @($aclResult.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    if ($rules.Count -lt 1) { throw 'empty-acl' }
    foreach ($rule in $rules) {
        if ($rule.IdentityReference.Value -ne $currentOwnerSid.Value -or $rule.AccessControlType -ne [Security.AccessControl.AccessControlType]::Allow -or (($rule.FileSystemRights -band [Security.AccessControl.FileSystemRights]::FullControl) -ne [Security.AccessControl.FileSystemRights]::FullControl)) { throw 'principal' }
    }
    Write-Output 'PRIVATE_ACL_OK'
    exit 0
} catch {
    Write-Output 'PRIVATE_ACL_REJECTED'
    exit 1
}
