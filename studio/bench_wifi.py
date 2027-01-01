"""Windows only. Submit one temporary PB-Bench connection without writing a saved profile."""
import ctypes as c
import os
import re
import threading

_guard=threading.Lock()


def profile(key):
    if not isinstance(key,str) or not re.fullmatch('[0-9a-fA-F]{12}',key):
        raise ValueError('Expected the current PB-Bench key')
    return f"""<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
<name>PB-Bench</name><SSIDConfig><SSID><name>PB-Bench</name></SSID></SSIDConfig>
<connectionType>ESS</connectionType><connectionMode>manual</connectionMode>
<MSM><security><authEncryption><authentication>WPA2PSK</authentication>
<encryption>AES</encryption><useOneX>false</useOneX></authEncryption>
<sharedKey><keyType>passPhrase</keyType><protected>false</protected>
<keyMaterial>{key.upper()}</keyMaterial></sharedKey></security></MSM></WLANProfile>"""


Ptr=c.c_void_p
DWord=c.c_uint32


class Adapter(c.Structure):
    _fields_=[('guid',DWord*4),('description',c.c_wchar*256),('state',DWord)]


class Parameters(c.Structure):
    _fields_=[('mode',DWord),('profile',c.c_wchar_p),('ssid',Ptr),
              ('bssids',Ptr),('bss_type',DWord),('flags',DWord)]


def join(key):
    xml=profile(key)
    if os.name!='nt':raise OSError('Requires Windows')
    with _guard:
        wlan=c.WinDLL('wlanapi.dll',winmode=0x800)
        handle=Ptr()
        version=DWord()
        adapters=Ptr()
        if wlan.WlanOpenHandle(2,None,c.byref(version),c.byref(handle)):
            raise OSError('WLAN unavailable')
        try:
            if wlan.WlanEnumInterfaces(handle,None,c.byref(adapters)):
                raise OSError('Adapter access unavailable')
            # Avoid selecting the wrong adapter when multiple radios are installed.
            if not adapters.value or DWord.from_address(adapters.value).value!=1:
                raise OSError('Select the adapter manually')
            interface=Adapter.from_address(adapters.value+8)
            # wlan_connection_mode_temporary_profile, dot11_BSS_type_infrastructure
            params=Parameters(1,xml,None,None,1,0)
            if wlan.WlanConnect(handle,c.byref(interface.guid),c.byref(params),None):
                raise OSError('Windows declined the request')
        finally:
            if adapters.value:wlan.WlanFreeMemory(adapters)
            wlan.WlanCloseHandle(handle,None)
