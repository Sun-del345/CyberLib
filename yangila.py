"""Recognize supported commands in local Bash and Zsh history."""
import re

groups = {
    "Fayl va papkalar": "cd ls l pwd rm mv mkdir cp find locate touch chmod chown file unzip zip tar mount umount df du",
    "Matn va terminal": "cat nano echo grep clear man sort bash source stty export which where exit head tail watch tty seq sed awk less history",
    "Linux boshqaruvi": "apt apt-get dpkg flatpak systemctl ps pkill pgrep pstree top shutdown reboot poweroff modprobe userdel su id whoami hostname who getent date ntpdate gdbus",
    "Tarmoq va VPN": "ping ip dig openvpn nc ss dhclient netstat ifconfig traceroute nslookup tor-browser",
    "Masofaviy ulanish": "ssh scp ssh-keygen xfreerdp ftp rclone",
    "HTTP va yuklash": "curl wget curl2py",
    "Dasturlash va Git": "python3 python git npm pip pip3 php java make code codex gemini-cli node openjdk",
    "Konteyner va virtualizatsiya": "docker docker-compose vboxconfig qemu-system-xtensa",
    "Android": "adb fastboot scrcpy",
    "Tarmoq tahlili va OSINT": "nmap spiderfoot wireshark tcpdump",
    "Veb xavfsizligi": "ffuf gobuster sqlmap dirsearch wpscan feroxbuster git-dumper nuclei nikto arjun whatweb zaproxy burpsuitepro katana juice-shop-start dvwa-start juice-shop",
    "Windows va Active Directory": "nxc bloodhound-python smbclient evil-winrm ldapsearch net rpcclient impacket-smbclient impacket-ticketer impacket-smbexec impacket-psexec impacket-wmiexec impacket-atexec impacket-mssql bloodhound pypykatz kerbrute secretsdump.py klist krb5-config",
    "Parol va kriptografiya": "hashcat john zip2john openssl",
    "Fayl va binar tahlil": "exiftool strings ilspycmd binwalk base64 xxd zsteg objdump stegcracker",
    "Ma’lumotlar bazasi va NFS": "mysql neo4j showmount",
    "Xavfsizlik laboratoriyasi": "msfconsole msfvenom searchsploit linpeas sliver",
}
categories = {name: group for group, names in groups.items() for name in names.split()}
subcommands = {
    "git": "clone status log add commit checkout branch pull push init diff remote switch",
    "apt": "install update upgrade remove purge search autoremove show",
    "docker": "ps images run exec compose start stop build pull logs rm",
    "npm": "install i run start init update",
    "systemctl": "status start stop restart enable disable",
    "ip": "a addr link route",
    "pip": "install list show uninstall",
    "pip3": "install list show uninstall",
}

def identify(line):
    words = re.sub(r"^: \d+:\d+;", "", line.strip()).split()
    if words and words[0] == "sudo":
        words.pop(0)
    if not words:
        return
    name = words[0].rsplit("/", 1)[-1]
    if name not in categories:
        return
    label = name
    if len(words) > 1 and words[1] in subcommands.get(name, "").split():
        label += " " + words[1]
    return label, categories[name]
