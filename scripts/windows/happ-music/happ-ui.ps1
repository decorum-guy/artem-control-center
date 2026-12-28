# Windows 10, Happ 4.8.3. Never send global mouse/keyboard input or save the bitmap.
param(
    [ValidateSet('Inspect','Refresh','Ping','Select')] [string]$Action='Inspect',
    [ValidatePattern('^(best|[a-f0-9]{24}|none)$')] [string]$Target='none',
    [ValidatePattern('^(?:[a-f0-9]{64}|none)$')] [string]$Expected='none'
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
Add-Type -AssemblyName System.Drawing,UIAutomationClient,UIAutomationTypes
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class HappWindow {
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc,uint f);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr wp, IntPtr lp);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint id);
}
"@
$null=[HappWindow]::SetProcessDPIAware()
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$async=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object {$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -like 'IAsyncOperation?1'}|Select-Object -First 1
function Wait-Result($op,$type) {
 $t=$async.MakeGenericMethod($type).Invoke($null,@($op))
 if(!$t.Wait(6000)){throw 'timeout'}
 return $t.Result
}
function Read-Words($image,[string]$lang){
 $engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($lang))
 $m=[IO.MemoryStream]::new()
 $image.Save($m,[Drawing.Imaging.ImageFormat]::Png)
 $m.Position=0
 $ra=[IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($m)
 try{
 $dec=Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ra)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $soft=Wait-Result ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 try{
  $res=Wait-Result ($engine.RecognizeAsync($soft)) ([Windows.Media.Ocr.OcrResult])
  foreach($line in $res.Lines){foreach($wd in $line.Words){[pscustomobject]@{x=[int]$wd.BoundingRect.X;y=[int]$wd.BoundingRect.Y;w=[int]$wd.BoundingRect.Width;h=[int]$wd.BoundingRect.Height;text=$wd.Text}}}
 }finally{$soft.Dispose()}
 }finally{$ra.Dispose();$m.Dispose()}
}

function Get-Digest([string]$text) {
    $sha=[Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

# The five buttons have no accessible names. Match the refresh arrows and the
# speedometer against the subscription toolbar, never the global search toolbar.
function Test-Glyph($bmp,$bounds,$window,[string]$which) {
    $x=[int]($bounds.Left-$window.Left)
    $y=[int]($bounds.Top-$window.Top)
    $background=$bmp.GetPixel($x,$y).GetBrightness()
    $rows=if($which -eq 'ping'){
        @('...........+######+...........','.......+####+....+####+.......','.....+##+............+##+.....',
          '....###............##..###....','...##+...........###+...+##...','...##..........###+......##...',
          '..+##.........##+........##+..','...##....................##...','...+##..................##+...',
          '....+##................##+....','......##..............##......')
    }else{
        @('...........+######+...........','....##..####+....+####........','....#####............###......',
          '....#######...........+##.....','.....+++++.............+##....','........................##....',
          '....##........................','....+##............#######....','.....+##..............####....',
          '.......###+........+###.##....','.........+##########+...##....')
    }
    $correct=0
    $ink=0
    for($i=0;$i -lt $rows.Count;$i++){
        for($j=0;$j -lt 30;$j++){
            $c=$bmp.GetPixel($x+$j,$y+4+2*$i)
            $on=[math]::Abs($c.GetBrightness()-$background) -gt .15
            if($on){$ink++}
            if(($rows[$i][$j] -eq '#' -and $on) -or ($rows[$i][$j] -eq '.' -and !$on) -or $rows[$i][$j] -eq '+'){$correct++}
        }
    }
    return $correct -ge 303 -and $ink -gt 40
}

$pref='HKCU:\Software\Happ\OrganizationDefaults\Preferences'
$client=@(Get-Process -Name Happ)
if($client.Count -ne 1 -or $client[0].Path -ine 'C:\Program Files\FlyFrogLLC\Happ\Happ.exe' -or
   $client[0].SessionId -ne (Get-Process -Id $PID).SessionId -or $client[0].FileVersion -ne '4.8.3.640'){throw 'client'}
$client=$client[0]
$ui=[System.Windows.Automation.AutomationElement]
$wins=$ui::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.PropertyCondition]::new($ui::ProcessIdProperty,$client.Id))
if($wins.Count -ne 1 -or $wins[0].Current.ClassName -notmatch '^Main_QMLTYPE_\d+$'){throw 'dialog'}
$win=$wins[0]
$hw=[IntPtr]$win.Current.NativeWindowHandle
$rect=$win.Current.BoundingRectangle

function Assert-Window {
    [uint32]$owner=0
    $null=[HappWindow]::GetWindowThreadProcessId($hw,[ref]$owner)
    if($owner -ne $client.Id -or $client.HasExited -or !$win.Current.IsEnabled -or [HappWindow]::IsIconic($hw) -or
       $rect -ne $win.Current.BoundingRectangle -or $rect.Width -lt 1050 -or $rect.Width -gt 3000 -or
       $rect.Height -lt 620 -or $rect.Height -gt 2200){throw 'layout'}
    if($Action -ne 'Inspect' -or $Expected -ne 'none'){
        $p=Get-ItemProperty $pref
        $m=Get-ItemProperty "$pref\AdvancedSettings"
        $sub=[string]([int64]$p.lastSubscription -band 4294967295L)
        if(($Action -ne 'Inspect' -and [HappWindow]::GetForegroundWindow() -eq $hw) -or
           [string]$m.tun -ne 'false' -or [string]$m.systemProxy -ne 'true' -or
           (Get-Digest ($sub+'|'+$p.lastServerGuid)) -ne $Expected){throw 'manual change'}
    }
}
function Read-Frame {
    Assert-Window
    $els=$win.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
    $buttons=@($els|Where-Object {$_.Current.ClassName -match '^ImageButton_' -and $_.Current.BoundingRectangle.Height -eq 30 -and $_.Current.BoundingRectangle.Width -eq 30})
    $items=@($els|Where-Object {$_.Current.ClassName -match '^ServerItem_' -and $_.Current.BoundingRectangle.Height -eq 72}|Sort-Object {$_.Current.BoundingRectangle.Top})
    $header=@($els|Where-Object {$_.Current.ClassName -match '^ServerItem_' -and $_.Current.BoundingRectangle.Height -gt 72})
    if($buttons.Count -ne 5 -or $items.Count -lt 2 -or $header.Count -ne 1){throw 'subscription layout'}
    $bar=@($buttons|Sort-Object {$_.Current.BoundingRectangle.Top} -Descending|Select-Object -First 3|Sort-Object {$_.Current.BoundingRectangle.Left})
    $b=$bar[0].Current.BoundingRectangle
    if($bar[2].Current.BoundingRectangle.Top -ne $b.Top -or $b.Top -le $rect.Top+160 -or
       $bar[1].Current.BoundingRectangle.Left-$b.Left -ne 42 -or $bar[2].Current.BoundingRectangle.Left-$b.Left -ne 84){throw 'toolbar'}
    $bmp=[Drawing.Bitmap]::new([int]$rect.Width,[int]$rect.Height)
    try{
        $g=[Drawing.Graphics]::FromImage($bmp); $dc=$g.GetHdc()
        try{$ok=[HappWindow]::PrintWindow($hw,$dc,3)}finally{$g.ReleaseHdc($dc);$g.Dispose()}
        if(!$ok -or !(Test-Glyph $bmp $b $rect 'refresh') -or !(Test-Glyph $bmp $bar[1].Current.BoundingRectangle $rect 'ping')){throw 'icons'}
        $words=@(Read-Words $bmp 'ru')
        $rows=@()
        $bestPattern='(?i)\u043b\u0443\u0447\u0448\u0430\u044f|^best$'
        $visibleBest=@($words|Where-Object {$_.x -gt ($rect.Width / 2 + 60) -and $_.text -match $bestPattern}).Count -eq 1
        foreach($item in $items){
            $r=$item.Current.BoundingRectangle
            $x=[int]($r.Left-$rect.Left); $y=[int]($r.Top-$rect.Top); $right=$x+$r.Width
            if($y -lt ($header[0].Current.BoundingRectangle.Bottom-$rect.Top) -or $y+72 -gt $rect.Height -or !$item.Current.IsEnabled){continue}
            $tokens=@($words|Where-Object {$_.x -ge $x+45 -and $_.x -lt $right-111 -and $_.y -ge $y+6 -and $_.y -lt $y+36})
            if(!$tokens.Count){continue}
            $name=($tokens.text -join '').ToLowerInvariant() -replace '[^\p{L}\d]',''
            if($name.Length -lt 3){continue}
            $key=if($tokens[0].text -match $bestPattern){'best'}else{(Get-Digest $name).Substring(0,24)}
            $metric=(@($words|Where-Object {$_.x -ge $right-111 -and $_.x -lt $right -and $_.y -ge $y -and $_.y -lt $y+65}).text -join '')
            $ms=if($metric -match '^(?i)([1-9]\d{0,3})(?:ms|\u043c\u0441)$'){[int]$Matches[1]}else{0}
            # An OCR miss alone is not evidence that the old ping was cleared.
            $pixels=[Text.StringBuilder]::new()
            for($dy=8;$dy -le 62;$dy+=3){
                for($dx=12;$dx -le 105;$dx+=3){
                    $null=$pixels.Append([char](65+[int]($bmp.GetPixel($right-$dx,$y+$dy).GetBrightness()*16)))
                }
            }
            $rows+=[pscustomobject]@{key=$key;ms=$ms;area=(Get-Digest $pixels.ToString());item=$item;bounds=$r}
        }
        $rows=@($rows|Group-Object key|Where-Object Count -eq 1|ForEach-Object {$_.Group[0]})
        if(@($rows|Where-Object key -eq 'best').Count -ne 1){throw 'ambiguous best location'}
        return [pscustomobject]@{rows=$rows;bar=$bar;visibleBest=$visibleBest}
    }finally{$bmp.Dispose()}
}

function Invoke-VerifiedItem($element,$bounds) {
    Assert-Window
    if(!$element.Current.IsEnabled -or $element.Current.BoundingRectangle -ne $bounds -or
       $element.Current.ProcessId -ne $client.Id){throw 'target moved'}
    # Qt Quick delegates do not all implement the UIA Invoke action. Dispatch
    # a single click to the verified Happ client area, never to the desktop.
    $x=[int]($bounds.Left-$rect.Left+$bounds.Width*0.5)
    $y=[int]($bounds.Top-$rect.Top+$bounds.Height*0.5)
    $point=[IntPtr](($y -shl 16) -bor $x)
    if(![HappWindow]::PostMessage($hw,0x201,[IntPtr]1,$point)){throw 'press'}
    if(![HappWindow]::PostMessage($hw,0x202,[IntPtr]0,$point)){throw 'release'}
}

$frame=Read-Frame
$keys=@($frame.rows.key)
if($Action -eq 'Inspect'){
    [ordered]@{count=$keys.Count;best=$frame.visibleBest;keys=$keys}|ConvertTo-Json -Compress
    exit 0
}
if($Action -eq 'Select'){
    $row=@($frame.rows|Where-Object key -eq $Target)
    if($row.Count -ne 1){throw 'candidate missing'}
    Invoke-VerifiedItem $row[0].item $row[0].bounds
    exit 0
}
if($Action -eq 'Refresh'){
    $button=$frame.bar[0]
    Invoke-VerifiedItem $button $button.Current.BoundingRectangle
    exit 0
}
if(!$frame.visibleBest){throw 'not best'}
$prior=@{}
foreach($row in $frame.rows){$prior[$row.key]=$row}
$button=$frame.bar[1]
Invoke-VerifiedItem $button $button.Current.BoundingRectangle
$fresh=@{}
for($i=0;$i -lt 6;$i++){
    Start-Sleep -Seconds 2
    $current=Read-Frame
    foreach($row in $current.rows){
        if($prior.ContainsKey($row.key) -and $row.key -ne 'best'){
            $initial=$prior[$row.key]
            if($row.ms -and $row.ms -ne $initial.ms -and $row.area -ne $initial.area){
                $fresh[$row.key]=$row.ms
            }else{$fresh.Remove($row.key)}
        }
    }
}
@{fresh=$fresh}|ConvertTo-Json -Compress
