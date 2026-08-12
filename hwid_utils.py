"""
Hardware ID Extraction Utilities
Cross-platform HWID generation for device binding
Updated for Windows 11 compatibility
"""

import hashlib
import subprocess
import sys
import platform
import re
import uuid
import os

def get_hwid():
    """
    Generate a unique hardware ID for the current machine.
    Uses multiple system identifiers for robustness.
    """
    system = platform.system()
    
    if system == "Windows":
        return get_windows_hwid()
    elif system == "Linux":
        return get_linux_hwid()
    elif system == "Darwin":  # macOS
        return get_mac_hwid()
    else:
        return get_fallback_hwid()

def get_windows_hwid():
    """Get HWID for Windows - Updated for Windows 11"""
    identifiers = []
    
    # Method 1: Try using PowerShell (more reliable in Windows 10/11)
    try:
        # Get Motherboard Serial
        cmd = 'powershell -Command "Get-WmiObject Win32_BaseBoard | Select-Object SerialNumber"'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        mb_sn = result.split('\n')[-1].strip() if result else ''
        if mb_sn and mb_sn != 'SerialNumber':
            identifiers.append(mb_sn)
        
        # Get CPU ID
        cmd = 'powershell -Command "Get-WmiObject Win32_Processor | Select-Object ProcessorId"'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        cpu_id = result.split('\n')[-1].strip() if result else ''
        if cpu_id and cpu_id != 'ProcessorId':
            identifiers.append(cpu_id)
        
        # Get Disk Serial
        cmd = 'powershell -Command "Get-WmiObject Win32_DiskDrive | Select-Object SerialNumber"'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        disk_sn = result.split('\n')[-1].strip() if result else ''
        if disk_sn and disk_sn != 'SerialNumber':
            identifiers.append(disk_sn)
        
        # Get BIOS Serial
        cmd = 'powershell -Command "Get-WmiObject Win32_BIOS | Select-Object SerialNumber"'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        bios_sn = result.split('\n')[-1].strip() if result else ''
        if bios_sn and bios_sn != 'SerialNumber':
            identifiers.append(bios_sn)
            
    except Exception:
        pass
    
    # Method 2: Try WMIC as fallback (for older Windows)
    if not identifiers:
        try:
            # Motherboard serial
            cmd = 'wmic baseboard get serialnumber'
            result = subprocess.check_output(cmd, shell=True).decode().strip()
            mb_sn = result.split('\n')[-1].strip()
            if mb_sn and mb_sn != 'SerialNumber':
                identifiers.append(mb_sn)
            
            # CPU ID
            cmd = 'wmic cpu get processorid'
            result = subprocess.check_output(cmd, shell=True).decode().strip()
            cpu_id = result.split('\n')[-1].strip()
            if cpu_id and cpu_id != 'ProcessorId':
                identifiers.append(cpu_id)
            
            # Disk serial
            cmd = 'wmic diskdrive get serialnumber'
            result = subprocess.check_output(cmd, shell=True).decode().strip()
            disk_sn = result.split('\n')[-1].strip()
            if disk_sn and disk_sn != 'SerialNumber':
                identifiers.append(disk_sn)
                
        except Exception:
            pass
    
    # Method 3: Use Windows Registry for Machine GUID
    if not identifiers:
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 
                r"SOFTWARE\Microsoft\Cryptography")
            guid = winreg.QueryValueEx(key, "MachineGuid")[0]
            identifiers.append(guid)
        except:
            pass
    
    # Combine all identifiers
    if identifiers:
        combined = "|".join(identifiers)
        return hashlib.sha256(combined.encode()).hexdigest()
    else:
        return get_fallback_hwid()

def get_linux_hwid():
    """Get HWID for Linux"""
    try:
        # Get machine ID
        with open('/etc/machine-id', 'r') as f:
            machine_id = f.read().strip()
        
        # Get CPU info
        cmd = 'cat /proc/cpuinfo | grep Serial | tail -n1'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        cpu_serial = result.split(':')[-1].strip() if result else ''
        
        # Get MAC address
        cmd = 'cat /sys/class/net/eth0/address 2>/dev/null || cat /sys/class/net/wlan0/address 2>/dev/null'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        mac = result.replace(':', '').strip() if result else ''
        
        combined = f"{machine_id}|{cpu_serial}|{mac}"
        return hashlib.sha256(combined.encode()).hexdigest()
        
    except Exception:
        return get_fallback_hwid()

def get_mac_hwid():
    """Get HWID for macOS"""
    try:
        # Get hardware UUID
        cmd = 'ioreg -rd1 -c IOPlatformExpertDevice | grep IOPlatformUUID'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        uuid_match = re.search(r'"IOPlatformUUID" = "([^"]+)"', result)
        hw_uuid = uuid_match.group(1) if uuid_match else ''
        
        # Get serial number
        cmd = 'system_profiler SPHardwareDataType | grep Serial'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        serial = result.split(':')[-1].strip()
        
        # Get MAC address
        cmd = 'ifconfig en0 | grep ether'
        result = subprocess.check_output(cmd, shell=True).decode().strip()
        mac_match = re.search(r'ether\s+([0-9a-f:]+)', result)
        mac = mac_match.group(1).replace(':', '') if mac_match else ''
        
        combined = f"{hw_uuid}|{serial}|{mac}"
        return hashlib.sha256(combined.encode()).hexdigest()
        
    except Exception:
        return get_fallback_hwid()

def get_fallback_hwid():
    """Fallback HWID method using Python's uuid"""
    try:
        mac = uuid.getnode()
        hostname = platform.node()
        combined = f"{mac}|{hostname}"
        return hashlib.sha256(combined.encode()).hexdigest()
    except:
        # Last resort - use random generated ID stored in file
        hwid_file = os.path.join(os.path.expanduser('~'), '.app_hwid')
        if os.path.exists(hwid_file):
            with open(hwid_file, 'r') as f:
                return f.read().strip()
        else:
            import random
            import string
            random_id = ''.join(random.choices(string.ascii_letters + string.digits, k=32))
            with open(hwid_file, 'w') as f:
                f.write(random_id)
            return random_id

def test_hwid():
    """Test function to verify HWID generation"""
    hwid = get_hwid()
    print(f"System: {platform.system()}")
    print(f"Platform: {platform.platform()}")
    print(f"HWID: {hwid}")
    print(f"HWID Length: {len(hwid)}")
    return hwid

if __name__ == "__main__":
    test_hwid()