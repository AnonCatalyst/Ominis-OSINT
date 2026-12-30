param(
    [Parameter(Mandatory = $true)][string]$AppDir
)

$ErrorActionPreference = "SilentlyContinue"
$target = $AppDir.TrimEnd('\')
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath) {
    $parts = @($userPath.Split(';') | Where-Object {
        $_ -and $_.Trim() -ne "" -and ($_.Trim().Trim('"').TrimEnd('\') -ine $target)
    })
    [Environment]::SetEnvironmentVariable("Path", ($parts -join ';'), "User")
}
Write-Host ("Removed {0} from the user PATH." -f $target)
exit 0
