param([string]$File,[string]$Out)
$js = [IO.File]::ReadAllText($File,[Text.Encoding]::UTF8)
$b = @{code=$js} | ConvertTo-Json
try { $r=(Invoke-WebRequest http://127.0.0.1:49620/execute -Method Post -Body $b -ContentType 'application/json; charset=utf-8' -UseBasicParsing -TimeoutSec 55).Content }
catch { if ($_.ErrorDetails) { $r=$_.ErrorDetails.Message } else { $r=$_.Exception.Message } }
[IO.File]::WriteAllText($Out,$r,(New-Object Text.UTF8Encoding($false)))
