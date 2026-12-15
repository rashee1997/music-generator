Get-CimInstance Win32_Process | Where-Object { $_.Name -like '*python*' } | Select-Object ProcessId, ParentProcessId, CreationDate, CommandLine | Format-List
