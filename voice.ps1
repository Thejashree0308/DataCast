$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @{ Host = 'Microsoft David Desktop'; Analyst = 'Microsoft Zira Desktop' }
    $speaker.SetOutputToWaveFile((Join-Path (Get-Location) 'episode.wav'))
    foreach ($line in (Get-Content -Raw -Encoding UTF8 lines.json | ConvertFrom-Json)) {
        $speaker.SelectVoice($voices[$line.role])
        $speaker.Rate = [int]($line.role -eq 'Analyst')
        $speaker.Speak([string]$line.text)
    }
} finally {
    $speaker.Dispose()
}
