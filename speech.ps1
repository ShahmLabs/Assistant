param(
    [Parameter(Mandatory)][ValidateSet('Speak','Transcribe')][string]$Mode,
    [Parameter(Mandatory)][string]$Path
)
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech

if ($Mode -eq 'Speak') {
    $text = [Console]::In.ReadToEnd().Trim()
    if (!$text) { throw 'Speech input is empty.' }
    $voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
    try {
        $voice.SetOutputToWaveFile($Path)
        $voice.Speak($text)
    } finally {
        $voice.Dispose()
    }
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
    $recognizer = [System.Speech.Recognition.SpeechRecognitionEngine]::new([cultureinfo]'en-US')
    try {
        $recognizer.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
        $recognizer.SetInputToWaveFile($wav)
        Register-ObjectEvent $recognizer SpeechRecognized -SourceIdentifier speech.phrase
        Register-ObjectEvent $recognizer RecognizeCompleted -SourceIdentifier speech.done
        $recognizer.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
        $done = Wait-Event -SourceIdentifier speech.done -Timeout 50
        if (!$done -or $done.SourceEventArgs.Error) { throw 'Voice transcription failed or timed out.' }
        $phrases = Get-Event -SourceIdentifier speech.phrase -ErrorAction SilentlyContinue
        if (!$phrases) { throw 'No speech recognized.' }
        ($phrases | ForEach-Object { $_.SourceEventArgs.Result.Text }) -join ' '
    } finally {
        Unregister-Event -SourceIdentifier speech.phrase -ErrorAction SilentlyContinue
        Unregister-Event -SourceIdentifier speech.done -ErrorAction SilentlyContinue
        $recognizer.Dispose()
    }
} finally {
    [IO.File]::Delete($wav)
}
