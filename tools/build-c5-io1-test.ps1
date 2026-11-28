param(
    [Parameter(Mandatory=$true)][string]$WorkRoot,
    [string]$IdfPath = 'C:\idf\v6.0\esp-idf',
    [string]$IdfToolsPath = 'C:\Espressif'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$WorkRoot = [IO.Path]::GetFullPath($WorkRoot)
if ([IO.Path]::GetPathRoot($WorkRoot) -ne 'D:\') { throw 'Choose a work directory on D:.' }
$source = Join-Path $WorkRoot 'source'
New-Item -ItemType Directory -Force $WorkRoot, $source, "$WorkRoot\tmp", "$source\tools", "$source\components" | Out-Null
# Build a separate source snapshot; never change standard pins/defaults or the SDK.
foreach ($name in @('main','firmware')) {
    Copy-Item -LiteralPath "$repo\$name" -Destination $source -Recurse -Force
}
foreach ($name in @('CMakeLists.txt','sdkconfig.defaults','partitions.csv','dependencies.lock')) {
    Copy-Item -LiteralPath "$repo\$name" -Destination $source -Force
}
Copy-Item -LiteralPath "$repo\tools\embed_ms51_firmware.py" -Destination "$source\tools" -Force

# ESP32-C5 rev <= 1.0 USB ROM reset requires the UART0 clock to remain enabled.
# Apply the same backport used in the standard recovery build, locally only.
Copy-Item -LiteralPath "$IdfPath\components\esp_system" -Destination "$source\components" -Recurse -Force
$clockFile = "$source\components\esp_system\port\soc\esp32c5\clk.c"
$clockText = [IO.File]::ReadAllText($clockFile)
$anchor = '    periph_ll_clk_gate_set_default(rst_reason, &clk_gate_config);'
if (!$clockText.Contains($anchor)) { throw 'Inspect the ESP-IDF clock source before applying the USB reset backport.' }
$clockFix = @'
#if defined(CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG) && CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG
    /* ESP32-C5 rev <= 1.0: keep UART0 clock for ROM USB reset (IDFGH-17050). */
    if (efuse_hal_chip_revision() <= 100) {
        clk_gate_config.disable_uart0_clk = false;
    }
#endif

'@
if (!$clockText.Contains('clk_gate_config.disable_uart0_clk = false;')) {
    [IO.File]::WriteAllText($clockFile, $clockText.Replace($anchor, $clockFix + $anchor), [Text.UTF8Encoding]::new($false))
}

$seed = [IO.File]::ReadAllText("$repo\sdkconfig.defaults")
$values = @{
    MS51_RST_GPIO='4'; MS51_CLK_GPIO='3'; MS51_DAT_GPIO='2';
    MS51_ANALOG_IO1='y'; MS51_ANALOG_IO5='n'; MS51_ANALOG_IO6='n';
    MS51_NTC_50K_IO4='n'; MS51_NTC_20K_IO5='n'; MS51_NTC_20K_IO6='n';
    MS51_AUTO_PROGRAM='n'; ESPTOOLPY_FLASHSIZE_16MB='n'; ESPTOOLPY_FLASHSIZE_4MB='y'
}
foreach ($key in $values.Keys) {
    $seed = [regex]::Replace($seed, "(?m)^(?:CONFIG_${key}=.*|# CONFIG_${key} is not set)\r?\n?", '')
    $seed += "`nCONFIG_$key=$($values[$key])`n"
}
$seed = $seed.Replace('# Connected ESP32-C5 board has 16 MiB external flash.', '# IO1 test: physical flash must be at least 4 MiB.')
[IO.File]::WriteAllText("$WorkRoot\sdkconfig.defaults.io1", $seed, [Text.UTF8Encoding]::new($false))
# Always seed this isolated variant explicitly; do not inherit a previous board config.
[IO.File]::WriteAllText("$WorkRoot\sdkconfig", $seed, [Text.UTF8Encoding]::new($false))
$env:TEMP = "$WorkRoot\tmp"; $env:TMP = $env:TEMP
$env:IDF_PATH = $IdfPath; $env:IDF_TOOLS_PATH = $IdfToolsPath
$env:IDF_PYTHON_ENV_PATH = "$IdfToolsPath\tools\python\v6.0\venv"
$env:IDF_PYTHON_CHECK_CONSTRAINTS = 'no'
$env:IDF_COMPONENT_CACHE_PATH = "$WorkRoot\component-cache"
$env:CCACHE_DIR = "$WorkRoot\ccache"
$env:PATH = "$env:IDF_PYTHON_ENV_PATH\Scripts;$env:PATH"
. "$IdfPath\export.ps1"
idf.py -C $source -B "$WorkRoot\build" -D "SDKCONFIG=$WorkRoot\sdkconfig" -D "SDKCONFIG_DEFAULTS=$WorkRoot\sdkconfig.defaults.io1" -D 'MS51_CLOUD_CONFIG_HEADER=' -D 'PROJECT_VER=C5-IO1-TEST-R6' build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$config = [IO.File]::ReadAllText("$WorkRoot\sdkconfig")
foreach ($key in $values.Keys) {
    if ($values[$key] -eq 'n') {
        # Kconfig omits invisible options entirely when the dependency is false.
        if ($config -match "(?m)^CONFIG_${key}=y\r?$") { throw "Unsafe IO1 build config: $key is enabled" }
        continue
    }
    $line = "CONFIG_$key=$($values[$key])"
    if ($config -notmatch ('(?m)^' + [regex]::Escape($line) + '\r?$')) { throw "Unsafe IO1 build config: expected $line" }
}
foreach ($line in @('CONFIG_BT_NIMBLE_ENABLED=y','CONFIG_BT_NIMBLE_MAX_CONNECTIONS=1','CONFIG_MBEDTLS_DYNAMIC_BUFFER=y',
    'CONFIG_ESPTOOLPY_FLASHMODE_DIO=y','CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM=6','CONFIG_ESP_WIFI_DYNAMIC_RX_BUFFER_NUM=16',
    'CONFIG_ESP_WIFI_DYNAMIC_TX_BUFFER_NUM=16','# CONFIG_ESP_WIFI_IRAM_OPT is not set','# CONFIG_ESP_WIFI_EXTRA_IRAM_OPT is not set','# CONFIG_ESP_WIFI_RX_IRAM_OPT is not set')) {
    if (!$config.Contains($line)) { throw "Missing memory/BLE setting: $line" }
}
