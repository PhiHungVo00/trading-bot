# Explicit read-only cohort. Invoke as an in-memory scriptblock; no local files.
param([switch]$PublicPaperOnly)
if (-not $PublicPaperOnly) { throw 'Explicit paper-only approval is required' }
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Invariant = [Globalization.CultureInfo]::InvariantCulture
function EpochMs { [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() }
function Emit($record) { $record | ConvertTo-Json -Depth 10 -Compress | Write-Output }
function Number([object]$n) {
    $value = [double]0
    if ($n -isnot [string] -or -not [double]::TryParse($n,[Globalization.NumberStyles]::Float,$Invariant,[ref]$value) -or [double]::IsNaN($value) -or [double]::IsInfinity($value)) {
        throw 'Non-finite numeric field'
    }
    return $value
}
function Row([object]$raw) {
    if ($raw.Count -ne 8 -or ($raw[0] -isnot [int] -and $raw[0] -isnot [long])) { throw 'Unexpected candle shape' }
    $ts = [long]$raw[0]
    if ($ts % 60 -ne 0) { throw 'Off-cadence timestamp' }
    $o = Number $raw[1]; $h = Number $raw[2]; $l = Number $raw[3]; $c = Number $raw[4]; $v = Number $raw[6]
    if ($l -le 0 -or $h -lt [Math]::Max($o,$c) -or $l -gt [Math]::Min($o,$c) -or $v -lt 0) { throw 'Invalid OHLCV values' }
    return ,@($ts,$o,$h,$l,$c,$v)
}
function Same($a,$b) {
    if ($a.Count -ne $b.Count) { return $false }
    for ($k=0; $k -lt $a.Count; $k++) { if ($a[$k] -ne $b[$k]) { return $false } }
    return $true
}
$client = $null; $handler = $null; $accepted = 0; $attempts = 0; $prev = $null
$seen = @{}
try {
    Add-Type -AssemblyName System.Net.Http
    $handler = New-Object System.Net.Http.HttpClientHandler
    $handler.AllowAutoRedirect = $false
    $handler.UseCookies = $false
    $handler.UseDefaultCredentials = $false
    $handler.Credentials = $null
    # Ordinary, default network/TLS setup. No proxy/routing/cert overrides.
    $client = [System.Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(8)
    for ($i=0; $i -lt 16; $i++) {
        $stage = 'clock'
        if ($i -eq 0) {
            $t = EpochMs
            # A first fetch just before a minute boundary may be ambiguous.
            if (($t % 60000) -gt 45000) {
                Start-Sleep -Milliseconds ([int](63000 - ($t % 60000)))
            }
        } else {
            $delay = ($prev+123)*1000 - (EpochMs)
            if ($delay -le 0) { throw 'Missed poll deadline' }
            Start-Sleep -Milliseconds ([int]$delay)
        }
        $start = EpochMs
        $minute = [long]([Math]::Floor($start/60000))*60
        $cutoff = $minute - 63*60
        $uri = 'https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1&since=' + $cutoff.ToString($Invariant)
        $cts = $null; $response = $null; $request = $null; $stream = $null; $memory = $null
        try {
            $stage = 'transport'
            $ct = New-Object Threading.CancellationTokenSource
            $cts = $ct
            $ct.CancelAfter(8000)
            $watch = [Diagnostics.Stopwatch]::StartNew()
            $request = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::Get, [Uri]$uri)
            $request.Headers.Accept.ParseAdd('application/json')
            $request.Headers.UserAgent.ParseAdd('tradebot-paper/1')
            $attempts++
            $response = $client.SendAsync($request,[System.Net.Http.HttpCompletionOption]::ResponseHeadersRead,$ct.Token).GetAwaiter().GetResult()
            $stage = 'http'
            if ([int]$response.StatusCode -ne 200) { throw 'Unexpected HTTP status' }
            $stage = 'payload'
            if ($response.Content.Headers.ContentLength -gt 262144) { throw 'Payload too large' }
            $stream = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
            $memory = New-Object IO.MemoryStream
            $buf = New-Object byte[] 8192
            do {
                $n = $stream.ReadAsync($buf,0,$buf.Length,$ct.Token).GetAwaiter().GetResult()
                if ($memory.Length+$n -gt 262144) { throw 'Payload too large' }
                if ($n -gt 0) { $memory.Write($buf,0,$n) }
            } while ($n -gt 0)
            $watch.Stop()
            $finish = EpochMs
            $rtt = [long]$watch.ElapsedMilliseconds
            if ($rtt -gt 8000 -or [Math]::Abs(($finish-$start)-$rtt) -gt 250 -or [Math]::Floor($finish/60000) -ne [Math]::Floor($start/60000)) { throw 'Clock or latency anomaly' }
            $stage = 'market_validation'
            $json = [Text.Encoding]::UTF8.GetString($memory.ToArray()) | ConvertFrom-Json
            if ($null -eq $json.error -or @($json.error).Count -ne 0) { throw 'Exchange error' }
            $keys = @($json.result.PSObject.Properties.Name)
            if ($keys.Count -ne 2 -or 'XXBTZUSD' -cnotin $keys -or 'last' -cnotin $keys) { throw 'Unexpected instrument' }
            $data = $json.result.XXBTZUSD
            if ($data.Count -lt 61 -or $data.Count -gt 66) { throw 'Unexpected window size' }
            $bars = New-Object 'System.Collections.Generic.List[object]'
            $ts = $null
            for ($j=0; $j -lt $data.Count; $j++) {
                $bar = Row $data[$j]
                if ($null -ne $ts -and $bar[0] -ne $ts+60) { throw 'Gap or duplicate' }
                $ts = $bar[0]
                if ($j -lt $data.Count-1) { $bars.Add($bar) }
            }
            if ($ts -ne $minute -or $bars[$bars.Count-1][0] -ne $minute-60) { throw 'Stale/uncommitted close' }
            $latest = $bars[$bars.Count-1][0]
            if ($null -ne $prev -and $latest -ne $prev+60) { throw 'Missed or repeated closed minute' }
            foreach ($bar in $bars) {
                $key = [long]$bar[0]
                if ($seen.ContainsKey($key) -and -not (Same $seen[$key] $bar)) { throw 'Revision to accepted closed candle' }
                if ($null -ne $prev -and $key -le $prev -and -not $seen.ContainsKey($key)) { throw 'Changed warmup overlap' }
            }
            foreach ($bar in $bars) { $seen[[long]$bar[0]] = $bar }
            $emitRows = New-Object 'System.Collections.Generic.List[object]'
            if ($i -eq 0) { foreach ($bar in $bars) { $emitRows.Add($bar) } }
            else { $emitRows.Add($bars[$bars.Count-1]) }
            $accepted++; $prev = $latest
            Emit ([ordered]@{status='accepted';index=$i;start_ms=$start;receipt_ms=$finish;rtt_ms=$rtt;rows=$emitRows.ToArray()})
        } finally {
            if ($memory) { $memory.Dispose() }; if ($stream) { $stream.Dispose() }
            if ($response) { $response.Dispose() }; if ($request) { $request.Dispose() }; if ($cts) { $cts.Dispose() }
        }
    }
    Emit ([ordered]@{status='complete';attempts=$attempts;accepted=$accepted;observed_ms=(EpochMs)})
} catch {
    # Never export exception messages, environment/device details, or headers.
    Emit ([ordered]@{status='stopped';reason=$stage;attempts=$attempts;accepted=$accepted;observed_ms=(EpochMs)})
} finally {
    if ($client) { $client.Dispose() }; if ($handler) { $handler.Dispose() }
}
