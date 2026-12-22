$ErrorActionPreference = "Stop"

Push-Location $PSScriptRoot

$sbUrl = "https://tomyicsqzedaxgxkogui.supabase.co"
$sbKey = "sb_publishable_TB_MafgMifNAqjFKbLbM1A_tfOsRczb"

$headers = @{
    apikey = $sbKey
    "Content-Type" = "application/json"
}

function Get-Token($email, $password) {
    $body = @{
        email = $email
        password = $password
    } | ConvertTo-Json -Compress

    try {
        $response = Invoke-RestMethod `
            -Method POST `
            -Uri "$sbUrl/auth/v1/token?grant_type=password" `
            -Headers $headers `
            -Body $body
        return $response.access_token
    }
    catch {
        $detail = if ($_.ErrorDetails.Message) { $_.ErrorDetails.Message } else { $_.Exception.Message }
        throw "Login failed for '$email': $detail"
    }
}

function Read-PasswordOrDefault($prompt, $defaultPassword) {
    $sec = Read-Host $prompt -AsSecureString
    $pw = [System.Net.NetworkCredential]::new("", $sec).Password
    if ([string]::IsNullOrEmpty($pw) -and $defaultPassword) {
        return $defaultPassword
    }
    return $pw
}

try {
    $s1Password = Read-PasswordOrDefault "Enter password for student.test@gmail.com" $null
    $env:STUDENT_TOKEN = Get-Token "student.test@gmail.com" $s1Password
    Write-Host "Student 1 authenticated." -ForegroundColor Green

    $adminPassword = Read-PasswordOrDefault "Enter password for admin.test@gmail.com (Enter to reuse)" $s1Password
    $env:ADMIN_TOKEN = Get-Token "admin.test@gmail.com" $adminPassword
    Write-Host "Admin authenticated." -ForegroundColor Green

    $driverPassword = Read-PasswordOrDefault "Enter password for driver.test@gmail.com (Enter to reuse)" $s1Password
    $env:DRIVER_TOKEN = Get-Token "driver.test@gmail.com" $driverPassword
    Write-Host "Driver authenticated." -ForegroundColor Green

    # Student 2: sign in if already registered, otherwise sign up
    $student2Email = "student2.test@gmail.com"
    $student2Password = Read-PasswordOrDefault "Enter password for $student2Email (Enter to reuse)" $s1Password

    try {
        $env:STUDENT2_TOKEN = Get-Token $student2Email $student2Password
        Write-Host "Student 2 signed in." -ForegroundColor Green
    }
    catch {
        $signupBody = @{
            email = $student2Email
            password = $student2Password
        } | ConvertTo-Json -Compress

        try {
            $signup = Invoke-RestMethod `
                -Method POST `
                -Uri "$sbUrl/auth/v1/signup" `
                -Headers $headers `
                -Body $signupBody

            if ($signup.access_token) {
                $env:STUDENT2_TOKEN = $signup.access_token
                Write-Host "Student 2 signed up successfully!" -ForegroundColor Green
            }
            else {
                Write-Host "Student 2 signup returned no token (email confirmation may be enabled). Continuing with 1-student multi-item simulation." -ForegroundColor Yellow
                $env:STUDENT2_TOKEN = $null
            }
        }
        catch {
            $signupDetail = if ($_.ErrorDetails.Message) { $_.ErrorDetails.Message } else { $_.Exception.Message }
            Write-Host "Student 2 signup failed ($signupDetail). Continuing with 1-student multi-item simulation." -ForegroundColor Yellow
            $env:STUDENT2_TOKEN = $null
        }
    }

    Write-Host "`nRunning multi-order simulation..." -ForegroundColor Cyan

    & ".venv\Scripts\python.exe" "simulate_multi_order.py"

    if ($LASTEXITCODE -ne 0) {
        throw "Simulation failed with exit code $LASTEXITCODE"
    }

    Write-Host "`nSimulation completed!" -ForegroundColor Green
}
catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red

    if ($_.ErrorDetails.Message) {
        Write-Host $_.ErrorDetails.Message
    }
}
finally {
    $s1Password = $null
    $adminPassword = $null
    $driverPassword = $null
    $student2Password = $null

    Remove-Item Env:STUDENT_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:STUDENT2_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:ADMIN_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:DRIVER_TOKEN -ErrorAction SilentlyContinue

    Pop-Location
    Write-Host "`nTokens cleared." -ForegroundColor DarkGray
}
