param(
  [Parameter(Mandatory = $true)][string[]] $Files,
  [string] $Out = "SHA256SUMS.txt"
)

# Release artifact'lari uchun SHA256 manifest yaratadi.
# Faqat berilgan fayllar o'qiladi; hech qanday tarmoq so'rovi yo'q.
$lines = @()
foreach ($f in $Files) {
  if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "File not found: $f" }
  $hash = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLowerInvariant()
  $name = Split-Path -Leaf $f
  $lines += "$hash  $name"
}
$lines | Set-Content -LiteralPath $Out -Encoding ascii
Write-Host "Wrote $Out with $($lines.Count) checksum(s)."
