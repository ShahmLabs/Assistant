#Requires -RunAsAdministrator
# One-time reconciliation of the reviewed FlareSolverr removal, while AWAC is offline.
$ErrorActionPreference='Stop'
$state='C:\Program Files\HomeLab\AWAC\Controller\state'
$stage='D:\Docker\Maintenance\AWAC-Docker-20261129-022252-666'
$wud='D:\Docker\Maintenance\WUD-Custom-Updates'
$v19="$wud\V19-Automatic"
$policy="$wud\update-policy.json"
$old='04F67D5B3816554257E254FB779B58C4C1BF88E3299283FB02EA81CC2F7453C4'
$new='7DADB08165D61E1AAFD62988941A15BFB1292BCEDB69F3DD89C4EFE7CFF4A57A'
$plan='85E19C84E97C6DBC15EA869330E120E4F19C62AB6269116DFCACA086CDBC6BA2'
$manifest='2AA81610D32FEAE18CFDC036CB0E20E3B4054BD01AAC7B6059E8E84BEC7FD1C5'
$guard='AC7483E50AE5FA5CD0C0E3C11D955D26EB5AC4644998BF6200F6840A6B33E2BC'
$tasks='\HomeLab\Applications\AWAC\'
$changes=[ordered]@{}
function Read-PinnedFile($path,$expected) {
    $bytes=[IO.File]::ReadAllBytes($path)
    if([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)) -cne $expected){throw "Unexpected revision of $path"}
    [Text.Encoding]::UTF8.GetString($bytes)
}
function New-PinnedFile($path,$expected,$replacements) {
    $s=Read-PinnedFile $path $expected
    foreach($key in $replacements.Keys){
        if([regex]::Matches($s,$key).Count -ne 1){throw "Unexpected fingerprint count in $path"}
        $s=$s.Replace($key,$replacements[$key])
    }
    $bytes=[Text.Encoding]::UTF8.GetBytes($s)
    $changes[$path]=@{bytes=$bytes;original=$expected}
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes))
}
$locks=@()
$written=@()
try {
    foreach($name in 'v19-install.lock','v19-automatic-runner.lock'){
        $locks+=[IO.File]::Open("$wud\$name",'Open','ReadWrite','None')
    }
    $before=Read-PinnedFile "$policy.before-flare-removal-20261221" $old
    $after=Read-PinnedFile $policy $new
    $expected=$before|ConvertFrom-Json|Where-Object Container -ne 'flaresolverr'|ConvertTo-Json -Compress -Depth 15
    if($expected -cne ($after|ConvertFrom-Json|ConvertTo-Json -Depth 15 -Compress)){throw 'Unrelated WUD changes'}
    if((Get-ScheduledTask -TaskPath $tasks -TaskName StartController).State -ne 'Ready'){throw 'Controller not stopped'}
    $null=Read-PinnedFile "$stage\candidate\update-policy.json" $old
    $changes["$stage\candidate\update-policy.json"]=@{bytes=[Text.Encoding]::UTF8.GetBytes($after);original=$old}
    $nextManifest=New-PinnedFile "$stage\manifest.json" $manifest @{$old=$new}
    $nextPlan=New-PinnedFile "$state\activation-plan.json" $plan @{$old=$new;$manifest=$nextManifest}
    $nextGuard=New-PinnedFile "$v19\Assert-AwacIdle.py" $guard @{$plan=$nextPlan}
    $null=New-PinnedFile "$v19\PackageHashes.json" 'A66DA128974644BD070B7008A382F1B7075E60CD0FEBDE429018C1351C791402' @{$guard=$nextGuard}
    $null=New-PinnedFile "$state\activation.json" '637A37299D2C5BAB80DAD8FCA40A7D9C25398B19315EB17580CC70CB89BE70A1' @{$plan=$nextPlan}
    $suffix='.before-flare-removal-'+[guid]::NewGuid().ToString('N')
    foreach($path in $changes.Keys){
        $item=$changes[$path]
        $null=Read-PinnedFile $path $item.original
        [IO.File]::WriteAllBytes("$path$suffix.tmp",$item.bytes)
        [IO.File]::Replace("$path$suffix.tmp",$path,"$path$suffix")
        $written+=$path
        $null=Read-PinnedFile $path ([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($item.bytes)))
    }
    $null=Read-PinnedFile $policy $new
    Write-Output "Updated exact pins. Backup suffix $suffix"
} catch {
    [array]::Reverse($written)
    foreach($path in $written){[IO.File]::Replace("$path$suffix",$path,"$path$suffix.failed")}
    throw
} finally {
    foreach($lock in $locks){$lock.Dispose()}
}
Start-ScheduledTask -TaskPath $tasks -TaskName StartController
