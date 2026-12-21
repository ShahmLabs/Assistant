param(
    [Parameter(Mandatory)][ValidateSet('Speak','Transcribe')][string]$Mode,
    [Parameter(Mandatory)][string]$Path
)
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$headers = @{Authorization = "Bearer $((Get-Content 'D:\AI\Assistant\state\assistant.key' -Raw).Trim())"}
$speech = 'http://127.0.0.1:18791/v1/speech'

if ($Mode -eq 'Speak') {
    $text = [Console]::In.ReadToEnd().Trim()
    if (!$text) { throw 'Speech input is empty.' }
    Invoke-WebRequest "$speech/speak" -Headers $headers -NoProxy -Method Post -ContentType 'text/plain; charset=utf-8' -Body $text -OutFile $Path -TimeoutSec 60
    return
}

# Decode only a local audio attachment. Never record from the microphone.
if (![IO.Path]::IsPathFullyQualified($Path) -or $Path.StartsWith('\\') -or ![IO.File]::Exists($Path)) {
    throw 'A local audio file is required.'
}
$wav = Join-Path 'D:\AI\Assistant\state\tmp' ([guid]::NewGuid().ToString() + '.wav')
try {
    & "$env:LOCALAPPDATA\Microsoft\WinGet\Links\ffmpeg.exe" -nostdin -v error -protocol_whitelist file -format_whitelist wav,mp3,flac,ogg,aac,mov,matroska,webm -i $Path -t 121 -vn -ac 1 -ar 16000 -c:a pcm_s16le $wav
    if ($LASTEXITCODE) { throw 'Audio conversion failed.' }
    if ((Get-Item -LiteralPath $wav).Length -gt 3841024) { throw 'Voice messages are limited to two minutes.' }
    $reply = Invoke-WebRequest "$speech/transcribe" -Headers $headers -NoProxy -Method Post -ContentType 'audio/wav' -InFile $wav -TimeoutSec 60
    $reply.Content.Trim()
} finally {
    [IO.File]::Delete($wav)
}
