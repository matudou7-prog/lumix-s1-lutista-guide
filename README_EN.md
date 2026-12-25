# Panasonic Lumix DC-S1 (V2.40) Custom Firmware Guide: Real-Time 3D-LUT SOOC, Unlimited Recording, 3K Open Gate & Tools

![Panasonic Lumix DC-S1 Real-Time LUT & Unlimited Video 1-Click Windows Guide](assets/cover_en_16x9.png)

> **Language / 语言切换**: **[Dedicated All-English Repo & 1080p English Video (lumix-s1-lutista-guide-en)](https://github.com/matudou7-prog/lumix-s1-lutista-guide-en)** ｜ **[简体中文版仓库 (Chinese Guide)](https://github.com/matudou7-prog/lumix-s1-lutista-guide)**

---

> [!IMPORTANT]
> ### Non-Original Packaging Statement & Full Credits
> **I am NOT the original developer of the firmware bootloader or plugins.** This repository simply packages the upstream open-source tools into beginner-friendly 1-click Windows `.bat` scripts, accompanied by a 1080p English tutorial video and a zero-omission written guide.
>
> **100% of the reverse engineering, Stage-1 card bootloader, Safe-Gate v2 flash protection, and Lutista+ in-camera plugin ecosystem are created by [`@qh7574`](https://github.com/qh7574)**:
> - Upstream Bootloader & Safe-Gate Repo: **[qh7574/lumix-s1-devkit](https://github.com/qh7574/lumix-s1-devkit)**
> - Upstream Real-Time 3D-LUT & Unlock Plugin Repo: **[qh7574/s1-mod-lutista-plus](https://github.com/qh7574/s1-mod-lutista-plus)**
>
> *(Tip: If you have a ChatGPT, Claude, or Gemini AI coding agent subscription, you can also feed `@qh7574`'s two upstream repositories directly to your AI agent in plain English and let it build and run the workflow for you!)*

---

> [!CAUTION]
> ### Mandatory Risk Warning & Disclaimer (Read Before Proceeding)
> 1. **Unofficial Community Project**: Not affiliated with, authorized, or endorsed by Panasonic Corporation or Lumix.
> 2. **Strictly DC-S1 Firmware V2.40 Only**: Works **exclusively on the full-frame Panasonic Lumix DC-S1 already running official Firmware `V2.40` (displays `2.4` in camera)**. **NEVER** use on S1R, S1H, S5, S5 II, or older DC-S1 firmware versions (update to official V2.40 first if lower).
> 3. **Use at Your Own Risk**: During the 2–3 minute in-camera firmware update in Step 2, **NEVER turn off power, pull the battery, or remove the memory card**, or you risk bricking the camera. You assume 100% of all risks (including hardware damage, data loss, or voided warranty).
> 4. **Protect Your Photo Card**: Before starting, **physically remove your primary photo card from Slot 1**! Use a fully charged OEM battery and a blank formatted SD card in **Slot 2** *(single Slot 1 XQD/CFexpress card users are also supported — see note below)*.
> 5. **100% Legal Zero-Firmware / Zero-Key Repository**: This repository distributes **zero bytes** of Panasonic proprietary firmware and **zero cryptographic keys**. The hardened Stage-1 updater is synthesized and 52-partition strict-audited (`SAFE TO FLASH`) locally in volatile RAM when connected to your own camera.

---

## Tutorial Navigation (1:1 Synced Video + Full Written Guide)

- **1080p All-English Narrated & Subtitled Video Tutorial**: [`tutorial_video.mp4`](tutorial_video.mp4) (Storyboard & transcript: [`VIDEO_SCRIPT.md`](VIDEO_SCRIPT.md))
- **Complete Zero-Omission Step-by-Step Written Guide (incl. Zadig WinUSB Driver Setup & Troubleshooting)**: **[`GUIDE.md`](GUIDE.md)**

---

## All Unlocked Features Overview

| Plugin Module | What It Unlocks on Your Lumix DC-S1 (V2.40) |
| :--- | :--- |
| **`LUT.S1P`**<br/>Real-Time 3D-LUT | • **Live EVF & LCD 3D-LUT Preview** (`60fps` / `120fps` adaptive) + **Straight-Out-of-Camera (SOOC) JPEG & Video Baking** while **RAW files remain 100% pure and untouched**.<br/>• **Dual-LUT Stacking** (`LUT 1` base conversion + `LUT 2` creative look, `0%–100%` strength each) + automatic **Photo Style linkage** (`V-Log`, `Cine-D`, `Natural`, `Standard`, etc.).<br/>• **Live-View Floating Quick Bar**: Hold front **`Fn1`** (~0.5s) while shooting to pop up a sleek 2-row overlay — Front Dial picks function, Rear Dial switches up to **128 `.cube` / `.S1L` LUTs** with zero lag. |
| **`UNLOCK.S1P`**<br/>Video & SD Fixes | • **Unlimited Video Recording Time**: Removes the factory **15-minute limit** (4K 60p / 10-bit / 6K) and **29m59s regional limit** while **100% retaining factory thermal/overheating, low-battery, and full-card shutdown protection**.<br/>• **Video Spec Unlocks**: Unlocks full-sensor 3:2 **`3K Open Gate` (`2880×1920` 59.94p / 50.00p 10-bit HEVC, mapped to MOV C4K 60p/50p with 3:2 live-view aspect)**, **`ALL-I 10-bit` across modes**, and **`250M / 265M` HEVC high bitrate caps**.<br/>• **Slot 2 SD Playback Lag Fix** *(enabled by default)*: Fixes the ~600ms live-view-to-playback remount stutter on UHS-I v4+ SD cards. |
| **`TOOLS.S1P`**<br/>Shutter Shield & Trap Focus | • **Power-Off Mechanical Shutter Curtain Protection**: Configurable to `Off` / `Next Power-Off Only` / `Every Power-Off`. Automatically closes the mechanical shutter curtain when turning OFF to protect the exposed CMOS sensor from dust during lens swaps.<br/>• **MF Trap Focus**: In Manual Focus + Single/Burst mode, half-press shutter to arm — automatically fires the shutter the instant your subject enters sharp focus (Peak & Intrusion modes + 5 built-in & 16 custom presets)! |
| **`REMOTE.S1P` + `S1_WEB.ELF`**<br/>App-Free Wi-Fi Web App | • **Pure-RAM In-Camera Wi-Fi Web Companion (`:8080`)**: Launch a **2.4G Camera Hotspot** (`SSID: Lumix-S1-Mod`, `Pass: 12345678` → `http://192.168.54.1:8080`, ~3.4 MB/s) or connect to your **5GHz Phone/Router Hotspot** (**`7.7 MB/s`** max hardware speed!).<br/>• **Browser PWA Features**: Wirelessly upload `.cube` LUTs without pulling the SD card, browse dual-slot JPG & `.RW2` RAW thumbnails, stream video, batch-download `.zip` archives, write lossless `★1–★5` XMP star ratings (Lightroom-compatible), and control all plugins remotely! |
| **`BACKUP.S1P`**<br/>EEPROM Backup | • **Automatic 512KB Factory Calibration Backup**: Automatically exports a read-only, CRC32/SHA-256 verified snapshot of your camera's unique factory EEPROM calibration (`S1_BAK.BIN`, `524,352` bytes) on first boot, and backs it up to your PC automatically. |
| **1-Second Factory Revert** | • **Zero Permanent Hooks**: All plugins live on your memory card (`S1_DK.BIN` + `*.S1P`). Remove the card (or delete `S1_DK.BIN`) and power on to run **100% pure factory V2.40 firmware** instantly. Your paid `DMW-SFU2` V-Log license, Dual Native ISO, and 400M ALL-I are never touched. |

---

## Part 1: Software Downloads & One-Time WinUSB Driver Setup

This wizard uses Windows' built-in native `winusb.dll` directly — **no Linux VM, no compiler, and no `pip install pyusb/libusb` packages required**. Simply prepare these 4 items:

1. **Download & Extract This Toolkit**: Click green **`<> Code` → `Download ZIP`** at the top right of this page, then **Right-click → Extract All** to your Desktop (never run `.bat` files from inside an unextracted ZIP preview!).
2. **Install Python 3.10+ (Windows 64-bit)**:
   - Official URL: https://www.python.org/downloads/windows/
   - Run the installer and **check `"Add python.exe to PATH"` at the bottom** before clicking **`Install Now`**.
3. **Download Official Panasonic DC-S1 V2.40 Firmware (`S1___V24.bin`)**:
   - Official Panasonic Download Page: https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/s1.html
   - Click `Accept` at the bottom, download `S1___V24.zip`, extract **`S1___V24.bin`** (exact size `90,226,176` bytes), and place it inside **`01_Put_Official_S1_V24_Firmware_Here`**.
4. **Install `WinUSB` Driver Once via Zadig**:
   - Official Zadig URL: https://zadig.akeo.ie/ (download portable `Zadig 2.x`).
   - **Boot Camera into Service Mode**: Turn camera **OFF** → Set left drive dial to **Single Shot (`□`)** and right mode dial to **`P`** → **Hold down both `PLAY (▶)` + `AF-ON` on the back** while flipping power **ON** → Release once live view appears, then connect a **data-capable USB-C cable** to your PC *(half-press shutter every 30s to prevent 1-minute sleep disconnect)*.
   - Right-click **Zadig → Run as Administrator** → Click **`Options` → `List All Devices`** → Select **`DC-S1`** and verify **`USB ID`** reads **`04DA` : `2370`** → Select **`WinUSB`** to the right of the green arrow → Click **`Install Driver`** (done once per PC!).

---

## Part 2: Foolproof 3-Step Flashing Workflow

*(Hardware pre-check: Camera already on FW `2.4`, OEM battery **100% charged**, **Slot 1 card removed**, blank SD card formatted inside Camera **Slot 2**.)*

### Step 1: Build & Verify Base Flash SD Card
1. Confirm `S1___V24.bin` is inside `01_Put_Official_S1_V24_Firmware_Here`, and plug your blank SD card into your PC card reader.
2. Connect your camera in **Service Mode** (`Single Shot □` + `P` + hold `PLAY + AF-ON` on power-up) via USB-C.
3. Double-click **`Step1_Build_Flash_SD_Card.bat`**. Once `[AUDIT PASSED] SAFE TO FLASH!` appears, press **`Enter`** to write and SHA-256 verify the SD card, then safely eject the card and turn the camera OFF.

### Step 2: Unlock Update Menu & Flash Base Firmware (One-Time Only!)
1. Insert the Step 1 SD card into Camera **Slot 2** (Slot 1 empty, battery full).
2. Boot into **Service Mode** (`PLAY + AF-ON` while powering ON) and plug in USB-C.
3. Double-click **`Step2_USB_Unlock_Update_Menu.bat`**.
4. When **`[UNLOCK SUCCEEDED!]`** appears, follow this exact order:
   - **DO NOT turn the camera OFF or reboot!** (Powering off clears the volatile RAM unlock.)
   - Keep the camera powered ON and **directly unplug the USB cable**;
   - Immediately on the camera, tap: **`MENU` → Setup (Wrench) → Others → Version Disp. → Firmware Update → Yes**;
   - Place the camera flat and wait **2–3 minutes** until it automatically reboots to live view (**never touch power, battery, or card during the progress bar!** Firmware version will still read `2.4` afterward — completely normal).

### Step 3: Install Lutista+ Plugins (& Optional Step 4 `.cube` LUT Baker)
1. After rebooting into live view: **Turn camera OFF → Remove battery for 5 seconds → Plug the Slot 2 SD card back into your PC**.
2. Double-click **`Step3_Install_Lutista_Plugins.bat`** and press **`Enter`** (deletes `S1___V24.bin` and installs `S1_DK.BIN`, `LUT.S1P`, `UNLOCK.S1P`, `TOOLS.S1P`, `REMOTE.S1P`, `BACKUP.S1P`, `S1_WEB.ELF` + sample LUTs with SHA-256 verification).
3. **(Optional) Step 4 — Import Your Own `.cube` LUTs**: Drop any `.cube` files into `02_Put_Your_Cube_LUTs_Here` and double-click **`Step4_Optional_Import_Cube_LUTs.bat`** to pre-bake instant-loading `33³` `.S1L` LUTs onto your card!

> [!TIP]
> - **Already flashed the base earlier? Upgrading plugins takes 10 seconds**: Never re-run Steps 1 or 2! Simply download the latest ZIP, plug your SD card into your PC, and double-click **`Step3_Install_Lutista_Plugins.bat`** — all your custom LUTs and saved settings are 100% preserved.
> - **Only own a single Slot 1 XQD / CFexpress card?** Both the Stage-1 base and Lutista+ natively support Slot 1 (`A:`) as well! Back up your photos, use an XQD/CFexpress card reader, substitute "Slot 1" wherever "Slot 2" is mentioned, and clear photos by deleting files inside `DCIM` on PC rather than formatting the card in-camera.

---

## Part 3: In-Camera Menus, Quick Float & Daily Maintenance

![Lutista+ Cine Rail Main Menu](assets/qemu_menu_lcd.png)
![Lutista+ Live-View Floating LUT Bar](assets/qemu_float_lcd.png)

- **Open Lutista+ Main Menu**: Insert card into Slot 2, power ON, press any D-pad key once to trigger loading → **`MENU` → Setup (Wrench) → Others → Online Manual** (switches cleanly across **`LUT` / `UNLOCK` / `TOOLS` / `REMOTE` / `BACKUP`** tabs; automatically follows your camera's English/Chinese system language!). Remember to toggle **`Enable LUT` → `ON`** on first use!
- **Open Live-View Quick Float**: In Live View, **long-press the front `Fn1` button (~0.5s)** (customizable at the bottom of the `LUT` tab). Front Dial selects parameter, Rear Dial switches LUTs/strength, half-pressing shutter closes instantly to shoot.
- **Daily Card Rule & 1-Second Stock Revert**: Shoot photos/video to Slot 1 and leave this plugin SD card in Slot 2 (do not format Slot 2 in-camera; if formatted by accident, re-run Step 3 on PC in 10s). Removing the Slot 2 SD card boots **100% pure factory V2.40 firmware** immediately.

---

## Open-Source License

Distributed under the **GNU General Public License v2.0 or later (`GPL-2.0-or-later`)**, matching upstream repositories [`qh7574/lumix-s1-devkit`](https://github.com/qh7574/lumix-s1-devkit) and [`qh7574/s1-mod-lutista-plus`](https://github.com/qh7574/s1-mod-lutista-plus). See [LICENSE](LICENSE).
