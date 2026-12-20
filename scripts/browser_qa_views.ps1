# Only on 127.0.0.1 with scripts.browser_qa_server.
param([string]$BrowseExe = (Join-Path $env:USERPROFILE '.agents/skills/gstack/browse/dist/browse.exe'))
$ErrorActionPreference = 'Stop'
$env:BROWSE_PARENT_PID = '0'
$PSNativeCommandArgumentPassing = 'Standard'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
$fixture = (Resolve-Path -LiteralPath '.verify_tmp_scripts').Path
function Invoke-ViewCheck {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $result = & $BrowseExe @args 2>&1 } finally { $ErrorActionPreference = $previous }
    if ($LASTEXITCODE -ne 0) { throw ($result -join [Environment]::NewLine) }
    $result
}
$report = Join-Path $fixture 'viewports.json'
$rows = @()
Invoke-ViewCheck goto http://127.0.0.1:8018/health
Invoke-ViewCheck eval (Join-Path $fixture 'browser_auth.js')
Invoke-ViewCheck goto http://127.0.0.1:8018/workspace
Invoke-ViewCheck wait 'textarea[aria-label="数据问题"]'
$measure = @'
const results = [];
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
for (const key of ["query","workbench","metrics","connect","schema","domain","documents","workflow","mcp","learning","settings","user"]) {
  const started = performance.now();
  location.hash = key;
  const expected = document.querySelector("a[href=\"#"+key+"\"]")?.getAttribute("aria-label");
  for (let i=0; i<30; i++) {
    await pause(16);
    if (document.querySelector("main")?.getAttribute("aria-label") === expected) break;
  }
  const ms=Math.round(performance.now()-started);
  await pause(170);
  const main=document.querySelector("main");
  if (!main || !main.innerText.trim() || (expected && expected!==main.getAttribute("aria-label"))) throw Error("Missing "+key);
  const visible = el=>el.getClientRects().length>0;
  const fields=[...main.querySelectorAll("input,select,textarea")].filter(visible);
  const unlabeled=fields.filter(f=>!f.labels?.length&&!f.ariaLabel&&!f.hasAttribute("aria-labelledby")).map(f=>f.placeholder||f.type);
  const buttons=[...main.querySelectorAll("button")].filter(visible);
  const unnamed=buttons.filter(f=>!f.innerText.trim()&&!f.ariaLabel&&!f.title).length;
  const box=main.querySelector(".panel-enter")||main;
  const overflow=Math.max(0,document.documentElement.scrollWidth-innerWidth,box.scrollWidth-box.clientWidth);
  const send=key==="query" ? main.querySelector("button[aria-label=发送查询]")?.getBoundingClientRect() : null;
  if (key==="query" && (!send || send.bottom>innerHeight+1 || send.right>innerWidth+1)) throw Error("Composer clipped");
  results.push({width:innerWidth,height:innerHeight,panel:key,ms,overflow,unlabeled,unnamed,buttons:buttons.length});
}
location.hash="query";
return JSON.stringify(results);
'@
foreach ($size in '1920x1080','1440x900','1366x768','1280x720','1024x768','768x1024','390x844') {
    Invoke-ViewCheck viewport $size
    $raw = (Invoke-ViewCheck js $measure) -join ''
    $start = $raw.IndexOf('[{')
    $end = $raw.LastIndexOf('}]')
    if ($start -lt 0 -or $end -le $start) { throw "Missing viewport report for $size ($($raw.Substring(0,[Math]::Min(150,$raw.Length))))" }
    $sample = $raw.Substring($start, $end + 2 - $start) | ConvertFrom-Json
    if ($sample.Count -ne 12 -or "$($sample[0].width)x$($sample[0].height)" -ne $size) { throw "Wrong viewport $size" }
    $rows += $sample
    $rows | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $report -Encoding utf8
    if ($size -in @('390x844','1440x900','768x1024')) {
        Start-Sleep -Milliseconds 400
        Invoke-ViewCheck screenshot --viewport (Join-Path $fixture "workspace-$size.png")
    }
}
$bad = @($rows | Where-Object { $_.overflow -gt 1 -or $_.unlabeled.Count -or $_.unnamed })
if ($bad.Count) { $bad | Format-Table; throw "Check $report for layout and labelling issues" }
Write-Output "PASS $($rows.Count) workspace layouts across seven viewports"
Invoke-ViewCheck click 'button[aria-label="打开导航"]'
Invoke-ViewCheck click 'a[href="#metrics"]'
Invoke-ViewCheck select 'label:has-text("领域") select' 'ecommerce'
Invoke-ViewCheck select 'label:has-text("数据源") select' 'qa-fixture'
Invoke-ViewCheck wait 'button:text-is("生成指标 SQL")'
Invoke-ViewCheck click 'fieldset label:has-text("只读执行") input'
Invoke-ViewCheck click 'button:text-is("执行指标查询")'
Invoke-ViewCheck wait 'table[aria-label="查询结果"] td'
Invoke-ViewCheck js 'const row=document.querySelector("table[aria-label=查询结果] tbody tr"); if(row?.innerText.trim()!=="3") throw Error("Unexpected metric"); "PASS SQLite order_count=3"'
Invoke-ViewCheck screenshot --viewport (Join-Path $fixture 'metric-mobile.png')
Invoke-ViewCheck viewport 1280x800
