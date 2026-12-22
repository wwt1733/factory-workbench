$ErrorActionPreference='Stop'
$root='http://127.0.0.1:8081/api/stock/RESIN'
$body=@{ticket='D-71';quantity=9;day='2027-01-01'} | ConvertTo-Json
Invoke-RestMethod -Uri $root
Invoke-RestMethod -Uri "$root/reservations" -Method Post -Body $body -ContentType 'application/json' | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri "$root/reservations/D-71/release" -Method Post | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri $root
