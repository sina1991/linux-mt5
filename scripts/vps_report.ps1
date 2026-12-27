# Dot-source once in local Windows PowerShell or PowerShell 7.
function Copy-Mt5VpsReport {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory, Position=0)]
        [ValidateSet('1','2.1','2.2','2.3','2.4','2.5','3.1','3.2','4','5.1','5.2','5.3','6.1','6.2','6.3','7.1','7.2','7','8','9','10','last')]
        [string]$Step,
        [ValidatePattern('^[0-9a-f]{16}$')][string]$Before,
        [switch]$Evidence,
        [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.@-]*$')][string]$Destination = 'mt5-vps'
    )
    Clear-Host
    $remote = "bash /root/mt5-report.sh $Step"
    if ($Before) { $remote += " --before $Before" }
    if ($Evidence) { $remote += ' --evidence' }
    $lines = @(ssh.exe -T $Destination $remote)
    if ($LASTEXITCODE -ne 0 -or $lines.Count -lt 2) { throw 'SSH or report failed. Clipboard unchanged.' }
    $first = 0
    if ($Step -eq 'last') {
        if ($lines[0] -cne 'REPLAY=YES HISTORICAL_ONLY') { throw 'Missing historical label.' }
        $first = 1
    }
    if ($lines[$first] -cnotmatch '^UTC=\S+ step=([0-9.]+) target=c46dd87fcfdf0699dd61b5c4df9cf742bd16417c$') {
        throw 'Unexpected report header. Clipboard unchanged.'
    }
    if ($Step -ne 'last' -and $Matches[1] -ne $Step) { throw 'Unexpected step.' }
    if ($lines[-1] -cnotmatch '^RESULT=(PASS|REVIEW|BLOCKED) authorization=NONE$') {
        throw 'Incomplete report. Clipboard unchanged.'
    }
    $report = $lines -join "`r`n"
    if ($report.Length -gt 17000 -or $report -match '[^\x20-\x7e\r\n]') { throw 'Invalid report.' }
    Set-Clipboard -Value $report -ErrorAction Stop
    if ((Get-Clipboard -Raw -ErrorAction Stop).TrimEnd() -cne $report) { throw 'Clipboard verification failed.' }
    Write-Output $report
    Write-Host 'Copied. Paste with Ctrl+V.'
}
