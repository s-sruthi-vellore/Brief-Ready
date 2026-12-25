param([string]$OutputPath = (Join-Path $PSScriptRoot 'architecture.png'))

Add-Type -AssemblyName System.Drawing
$bitmap = [System.Drawing.Bitmap]::new(1600, 720)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
$graphics.Clear([System.Drawing.ColorTranslator]::FromHtml('#F3F6F2'))

function New-ArchitectureBrush([string]$Color) {
    return [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml($Color))
}
function Add-ArchitectureText([string]$Text, [float]$X, [float]$Y, [float]$Size, [string]$Color, [bool]$Bold = $false) {
    $style = if ($Bold) { [System.Drawing.FontStyle]::Bold } else { [System.Drawing.FontStyle]::Regular }
    $font = [System.Drawing.Font]::new('Segoe UI', $Size, $style, [System.Drawing.GraphicsUnit]::Pixel)
    $brush = New-ArchitectureBrush $Color
    $graphics.DrawString($Text, $font, $brush, $X, $Y)
    $brush.Dispose()
    $font.Dispose()
}
function Add-ArchitectureBox([float]$X, [float]$Y, [float]$Width, [float]$Height, [string]$Title, [string[]]$Lines, [string]$Fill) {
    $brush = New-ArchitectureBrush $Fill
    $pen = [System.Drawing.Pen]::new([System.Drawing.ColorTranslator]::FromHtml('#B9D1BF'), 2)
    $graphics.FillRectangle($brush, $X, $Y, $Width, $Height)
    $graphics.DrawRectangle($pen, $X, $Y, $Width, $Height)
    Add-ArchitectureText $Title ($X + 16) ($Y + 14) 22 '#164C3A' $true
    $offset = 52
    foreach ($line in $Lines) {
        Add-ArchitectureText $line ($X + 16) ($Y + $offset) 17 '#496257'
        $offset += 24
    }
    $brush.Dispose()
    $pen.Dispose()
}
function Add-ArchitectureArrow([float]$X1, [float]$Y1, [float]$X2, [float]$Y2) {
    $pen = [System.Drawing.Pen]::new([System.Drawing.ColorTranslator]::FromHtml('#408261'), 3)
    $pen.EndCap = [System.Drawing.Drawing2D.LineCap]::ArrowAnchor
    $graphics.DrawLine($pen, $X1, $Y1, $X2, $Y2)
    $pen.Dispose()
}

Add-ArchitectureText 'BRIEFREADY  /  SYSTEM ARCHITECTURE' 48 32 17 '#17684F' $true
Add-ArchitectureText 'From client message to reviewed brief' 46 61 40 '#20362F' $true
Add-ArchitectureText 'Stateless processing with source-linked requirements and a human review loop' 48 119 21 '#61726B'

Add-ArchitectureBox 48 213 260 159 'Browser UI' @('Raw message', 'Review and edit', 'Questions and replies') '#E4F2E7'
Add-ArchitectureBox 346 213 250 159 'FastAPI' @('POST /analyse', 'Pydantic validation', 'Project type selection') '#FFFFFF'
Add-ArchitectureBox 634 213 264 159 'Candidate extraction' @('Local or Claude', 'Field, value and quote', 'per source message') '#FFFFFF'
Add-ArchitectureBox 936 213 266 159 'Evidence checks' @('Literal quote match', 'Field support checks', 'Unclear on failure') '#FFFFFF'
Add-ArchitectureBox 1240 213 312 159 'Template audit' @('Resolve latest replies', 'Find missing fields', 'Rank questions') '#E4F2E7'
Add-ArchitectureArrow 310 290 339 290
Add-ArchitectureArrow 598 290 627 290
Add-ArchitectureArrow 900 290 929 290
Add-ArchitectureArrow 1204 290 1233 290

Add-ArchitectureBox 634 453 264 125 'Claude API' @('Optional provider', 'Configured model') '#F0ECF9'
Add-ArchitectureArrow 766 451 766 380
Add-ArchitectureText 'Optional provider output' 914 470 18 '#61726B'
Add-ArchitectureText 'The local mode runs without a provider call.' 914 498 18 '#61726B'
Add-ArchitectureArrow 1396 374 1396 627
Add-ArchitectureArrow 1396 628 179 628
Add-ArchitectureArrow 178 627 178 380
Add-ArchitectureText 'Structured brief returned to the browser for review' 534 640 20 '#17684F' $true

$bitmap.Save($OutputPath, [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bitmap.Dispose()
