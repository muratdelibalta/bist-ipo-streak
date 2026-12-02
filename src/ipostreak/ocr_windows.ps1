# Render the pages of a PDF with the Windows PDF engine and recognise them with the built-in Windows OCR
# (Windows.Media.Ocr, language pack "tr"). No third-party installation is needed on Windows 10/11.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File ocr_windows.ps1 -Pdf <file> -Out <txt> [-First 1] [-Last 999] [-Width 2200] [-Lang tr]
param(
    [Parameter(Mandatory = $true)][string]$Pdf,
    [Parameter(Mandatory = $true)][string]$Out,
    [int]$First = 1, [int]$Last = 999, [int]$Width = 2200, [string]$Lang = "tr"
)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$asTaskA = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait() | Out-Null; $task.Result }

# note: PowerShell variable names are case-insensitive, so the object must not reuse the [string] parameter name
$langObj = New-Object Windows.Globalization.Language $Lang
$engine = if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($langObj)) { [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langObj) } else { [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if ($null -eq $engine) { Write-Error "No OCR engine available"; exit 2 }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync((Resolve-Path $Pdf).Path)) ([Windows.Storage.StorageFile])
$doc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
$last = [Math]::Min($Last, $doc.PageCount)
$sb = New-Object System.Text.StringBuilder
for ($i = $First; $i -le $last; $i++) {
    $page = $doc.GetPage($i - 1)
    $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $opt = New-Object Windows.Data.Pdf.PdfPageRenderOptions; $opt.DestinationWidth = $Width
    $asTaskA.Invoke($null, @($page.RenderToStreamAsync($stream, $opt))).Wait()
    $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    [void]$sb.AppendLine("===== PAGE $i =====")
    foreach ($line in $res.Lines) { [void]$sb.AppendLine($line.Text) }
    $bmp.Dispose(); $stream.Dispose(); $page.Dispose()
}
[System.IO.File]::WriteAllText($Out, $sb.ToString(), (New-Object System.Text.UTF8Encoding $false))
"lang=$($engine.RecognizerLanguage.LanguageTag) pages=$First-$last/$($doc.PageCount) chars=$($sb.Length)"
