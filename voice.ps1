$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @($speaker.GetInstalledVoices().VoiceInfo.Name)
    $speaker.SetOutputToWaveFile((Join-Path (Get-Location) 'episode.wav'))
    $i = 0
    foreach ($line in (Get-Content -Raw lines.json | ConvertFrom-Json)) {
        $speaker.SelectVoice($voices[($i % 2) % $voices.Count])
        $speaker.Rate = $i % 2
        $speaker.Speak([string]$line)
        $i++
    }
} finally {
    $speaker.Dispose()
}
