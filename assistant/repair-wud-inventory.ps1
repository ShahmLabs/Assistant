$ErrorActionPreference = 'Stop'
$wud = 'D:\Docker\Maintenance\WUD-Custom-Updates'
$v19 = "$wud\V19-Automatic"
$old = '04F67D5B3816554257E254FB779B58C4C1BF88E3299283FB02EA81CC2F7453C4'
$new = '7DADB08165D61E1AAFD62988941A15BFB1292BCEDB69F3DD89C4EFE7CFF4A57A'
$package = '117384DA3B63EC5B2ADECB8F3ACF18115B8CAB7A942DAA2C651EF117CA1BC129'
$changes = [ordered]@{}
$locks = @()
$written = @()
function Assert-Package {
    $hashes = Get-Content "$v19\PackageHashes.json" -Raw | ConvertFrom-Json -AsHashtable
    foreach ($name in $hashes.Keys) {
        if ((Get-FileHash "$v19\$name").Hash -cne $hashes[$name]) { throw "Changed WUD file $name" }
    }
}
try {
    foreach ($name in 'v19-install.lock','v19-automatic-runner.lock','coordinator.lock','managed-update.lock') {
        $locks += [IO.File]::Open("$wud\$name",'Open','ReadWrite','None')
    }
    if ((Get-FileHash "$v19\PackageHashes.json").Hash -cne $package -or
        (Get-FileHash "$wud\update-policy.json").Hash -cne $new -or
        (Get-FileHash "$wud\update-policy.json.before-flare-removal-20261221").Hash -cne $old) { throw 'Unreviewed revision' }
    Assert-Package
    $policy = Get-Content "$wud\update-policy.json" -Raw | ConvertFrom-Json
    $expected = Get-Content "$wud\update-policy.json.before-flare-removal-20261221" -Raw | ConvertFrom-Json |
        Where-Object Container -ne 'flaresolverr'
    if (($policy | ConvertTo-Json -Depth 20) -cne ($expected | ConvertTo-Json -Depth 20)) { throw 'Unrelated policy edits' }
    $pins = [IO.File]::ReadAllText("$v19\PackageHashes.json")
    foreach ($name in 'ExpectedPolicyNames.json','Manual.json','Services.json','V19Baseline.json') {
        $source = [IO.File]::ReadAllText("$v19\$name")
        $value = $source | ConvertFrom-Json -AsHashtable -DateKind String -NoEnumerate
        if ($name -eq 'V19Baseline.json') {
            if ($value.PolicySHA256 -cne $old) { throw 'Unexpected baseline' }
            $value.PolicySHA256 = $new
        } elseif ($name -eq 'ExpectedPolicyNames.json') {
            $value = @($value | Where-Object { $_ -cne 'flaresolverr' })
            if (Compare-Object $value $policy.Container -CaseSensitive) { throw 'Unexpected service list' }
        } else {
            if (!$value.Contains('flaresolverr')) { throw "Unexpected inventory $name" }
            $value.Remove('flaresolverr')
        }
        $text = ConvertTo-Json -InputObject $value -Depth 60
        if ($source.EndsWith([char]10)) { $text += [Environment]::NewLine }
        if (!$source.Contains([char]13)) { $text = $text.Replace([string][char]13,'') }
        $bytes = [Text.Encoding]::UTF8.GetBytes($text)
        $changes[$name] = $bytes
        $pins = $pins.Replace((Get-FileHash "$v19\$name").Hash,[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)))
    }
    $changes['PackageHashes.json'] = [Text.Encoding]::UTF8.GetBytes($pins)
    $backup = "$wud\Backups\BeforeFlareInventory-$(Get-Date -Format yyyyMMddHHmmss)"
    New-Item -ItemType Directory -Path $backup -ErrorAction Stop | Out-Null
    foreach ($name in $changes.Keys) {
        $temp = "$backup\$name.new"
        [IO.File]::WriteAllBytes($temp,$changes[$name])
        [IO.File]::Replace($temp,"$v19\$name","$backup\$name")
        $written += $name
    }
    Assert-Package
    "WUD verified. Backup $backup"
} catch {
    [array]::Reverse($written)
    foreach ($name in $written) { [IO.File]::Replace("$backup\$name","$v19\$name","$backup\$name.failed") }
    throw
} finally { foreach ($lock in $locks) { $lock.Dispose() } }
