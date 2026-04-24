# Run this script after placing your logo as:
# genai-direct/app/src/main/res/mipmap-xxxhdpi/ic_launcher_source.png
#
# Usage: .\save_logo.ps1

Add-Type -AssemblyName System.Drawing

$base = "app/src/main/res"
$src  = "$base/mipmap-xxxhdpi/ic_launcher_source.png"

if (-not (Test-Path $src)) {
    Write-Error "Place your logo PNG at: $src"
    exit 1
}

$sizes = @{
    "mipmap-mdpi"    = 48
    "mipmap-hdpi"    = 72
    "mipmap-xhdpi"   = 96
    "mipmap-xxhdpi"  = 144
    "mipmap-xxxhdpi" = 192
}

$srcImg = [System.Drawing.Image]::FromFile((Resolve-Path $src))

foreach ($entry in $sizes.GetEnumerator()) {
    $size = $entry.Value
    $dir  = "$base/$($entry.Key)"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null

    $bmp = New-Object System.Drawing.Bitmap($size, $size)
    $g   = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.SmoothingMode     = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
    $g.DrawImage($srcImg, 0, 0, $size, $size)
    $g.Dispose()

    $out = "$dir/ic_launcher.png"
    $bmp.Save((Resolve-Path ".").Path + "/$out", [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Host "✓ $out ($size x $size)"
}

$srcImg.Dispose()
Write-Host "Done! All icon sizes generated."
