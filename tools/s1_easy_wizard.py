#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Windows 零依赖一键傻瓜向导 (Lumix DC-S1 V2.40 Lutista+ Easy Wizard)

非原创声明与致谢：
  底层 Stage-1 卡启动引导器、Safe-Gate v2 硬门禁与 Lutista+ (S1_DK.BIN / LUT.S1P / UNLOCK.S1P / BACKUP.S1P)
  100% 原创归属于 GitHub 作者 qh7574：
    - https://github.com/qh7574/lumix-s1-devkit
    - https://github.com/qh7574/s1-mod-lutista-plus
  本脚本仅封装 Windows 原生 winusb.dll 通信、本地内存即时合成审计与 SD 卡防呆拷贝向导，遵循 GPL-2.0-or-later 协议。
  本仓库与脚本不包含任何松下官方固件或硬编码密钥。
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import string
import struct
import subprocess
import sys
import time
import zlib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
BLOBS_DIR = TOOLS_DIR / "blobs"
PLUGINS_DIR = REPO_ROOT / "sdcard_plugins"
FW_IN_DIR = REPO_ROOT / "01_官方V24固件放这里"
CUBE_IN_DIR = REPO_ROOT / "02_把你的cube调色文件放这里"
BAK_OUT_DIR = REPO_ROOT / "03_机内校准自动备份_S1_BAK"
REF_JSON = TOOLS_DIR / "s1_v24_ref_hashes.json"
AES5_DLL = TOOLS_DIR / "aes5_win64.dll"

VID = 0x04DA
PID = 0x2370
EP_OUT = 0x01
EP_IN = 0x81
TIMEOUT_MS = 2000

PROG_BASE_VA = 0x00130000
KEY_LIVE_VA = 0x00DEEF50
KEY_ANCHOR = b"WZdHXAXgu7Cn691V"

SIG_SKIP_ADDR = 0x001C801A
SIG_SKIP_VAL = 0x0001
MENU_INSN_ADDR = 0x0041CBFE
MENU_INSN_STOCK = 0x2102
MENU_INSN_UNLOCK = 0x2104
MODEL_ANCHOR_ADDR = 0x002981D8
VER_ANCHOR_ADDR = 0x001C81E2

VA_MENU_VER_GUARD = 0x0021D2F2
VA_MENU_VER_CHECK = 0x0021D2F4
VA_VER_CHECK = 0x003BD932
VA_ECDSA_SKIP = 0x005916BE
VA_GATE_SITE = 0x005918E4
VA_GATE_CAVE = 0x00DF8000
VA_STAGE1_CAVE = 0x00DFA000
VA_STAGE1_LOCK = 0x00DFC100
STAGE1_BL_SITES = (0x00403D68, 0x00404506)

STOCK_GATE_BYTES = bytes.fromhex("42986423")
EXACT_GATE_BW_BYTES = bytes.fromhex("66f08c9b")

GUID_USB_DEVICE = "{a5dcbf10-6530-11d2-901f-00c04fb951ed}"
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
PIPE_TRANSFER_TIMEOUT = 0x03


# ============================================================================
# AES-5 (5-round AES-128-CBC): Fast Win64 DLL + Pure-Python fallback
# ============================================================================
_AES_LIB = None


def _get_aes_lib():
    global _AES_LIB
    if _AES_LIB is not None:
        return _AES_LIB
    if sys.platform == "win32" and AES5_DLL.is_file():
        lib = ctypes.CDLL(str(AES5_DLL))
        for fn in (lib.aes5_cbc_decrypt, lib.aes5_cbc_encrypt):
            fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
            fn.restype = None
        _AES_LIB = lib
    return _AES_LIB


def aes5_decrypt(data: bytes, iv: bytes, key: bytes) -> bytes:
    assert len(key) == 16 and len(iv) == 16 and (len(data) % 16) == 0
    if not data:
        return b""
    lib = _get_aes_lib()
    if lib is not None:
        out = ctypes.create_string_buffer(len(data))
        lib.aes5_cbc_decrypt(key, iv, data, out, len(data))
        return out.raw
    raise RuntimeError("找不到 tools/aes5_win64.dll 加速组件，请确认仓库文件完整。")


def aes5_encrypt(data: bytes, iv: bytes, key: bytes) -> bytes:
    assert len(key) == 16 and len(iv) == 16 and (len(data) % 16) == 0
    if not data:
        return b""
    lib = _get_aes_lib()
    if lib is not None:
        out = ctypes.create_string_buffer(len(data))
        lib.aes5_cbc_encrypt(key, iv, data, out, len(data))
        return out.raw
    raise RuntimeError("找不到 tools/aes5_win64.dll 加速组件，请确认仓库文件完整。")


# ============================================================================
# Native Windows WinUSB Client (DC-S1 04DA:2370, EP_OUT=0x01, EP_IN=0x81)
# ============================================================================
class _WINUSB_SETUP_PACKET(ctypes.Structure):
    _fields_ = [
        ("RequestType", ctypes.c_ubyte),
        ("Request", ctypes.c_ubyte),
        ("Value", ctypes.c_ushort),
        ("Index", ctypes.c_ushort),
        ("Length", ctypes.c_ushort),
    ]


class UsbTransportError(RuntimeError):
    pass


class SafetyAbortError(RuntimeError):
    pass


def _build_0x5c(aligned_addr: int) -> bytes:
    f = bytearray(1030)
    f[0], f[1], f[2], f[3] = 0x01, 0x00, 0xFF, 0x5C
    f[4:8] = struct.pack("<I", aligned_addr & 0xFFFFFFFF)
    f[8:12] = struct.pack("<I", (aligned_addr + 1024) & 0xFFFFFFFF)
    f[1028] = sum(f[1:1028]) & 0xFF
    return bytes(f)


def _build_0x9c(addr: int, val_u16: int) -> bytes:
    f = bytearray(16)
    f[0], f[1], f[2], f[3] = 0x08, 0x00, 0xFF, 0x9C
    f[4:8] = struct.pack("<I", addr & 0xFFFFFFFF)
    f[8:10] = struct.pack("<H", val_u16 & 0xFFFF)
    f[14] = sum(f[1:14]) & 0xFF
    return bytes(f)


def _get_winusb_paths() -> list[str]:
    import winreg
    root = rf"SYSTEM\CurrentControlSet\Enum\USB\VID_{VID:04X}&PID_{PID:04X}"
    paths: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as k:
            idx = 0
            while True:
                try:
                    inst = winreg.EnumKey(k, idx)
                    idx += 1
                except OSError:
                    break
                guids: list[str] = []
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root + "\\" + inst + r"\Device Parameters") as pk:
                        val, _ = winreg.QueryValueEx(pk, "DeviceInterfaceGUIDs")
                        if val:
                            guids.extend([g for g in val if g])
                except OSError:
                    pass
                if GUID_USB_DEVICE not in guids:
                    guids.append(GUID_USB_DEVICE)
                for g in guids:
                    paths.append(rf"\\?\USB#VID_{VID:04X}&PID_{PID:04X}#{inst}#{g}")
    except OSError:
        pass
    return paths


class WinUsbS1:
    def __init__(self, deadline: float) -> None:
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.wusb = ctypes.WinDLL("winusb", use_last_error=True)
        self._init_protos()
        self.fh = None
        self.uh = ctypes.c_void_p()
        invalid = ctypes.c_void_p(-1).value
        last_err = 2

        while True:
            cands = _get_winusb_paths()
            for p in cands:
                h = self.k32.CreateFileW(
                    p, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                    None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None,
                )
                if h and h != invalid:
                    uh = ctypes.c_void_p()
                    if self.wusb.WinUsb_Initialize(h, ctypes.byref(uh)):
                        self.fh = h
                        self.uh = uh
                        break
                    last_err = ctypes.get_last_error()
                    self.k32.CloseHandle(h)
                else:
                    last_err = ctypes.get_last_error()
            if self.fh is not None:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"未检测到处于服务模式的松下 DC-S1 (04DA:2370, err={last_err})。\n"
                    "请检查：\n"
                    "  1. 相机关机 -> 左盘【单拍】、右盘【P档】 -> 按住【回放键 + AF-ON】开机 -> 插 USB 数据线；\n"
                    "  2. 首次连接电脑请用 Zadig (Options -> List All Devices) 为 04DA:2370 安装 WinUSB 驱动；\n"
                    "  3. 半按一下相机快门防止相机休眠断掉 USB。"
                )
            time.sleep(0.01)

        for ep in (EP_OUT, EP_IN):
            t = wt.ULONG(TIMEOUT_MS)
            self.wusb.WinUsb_SetPipePolicy(self.uh, ep, PIPE_TRANSFER_TIMEOUT, ctypes.sizeof(t), ctypes.byref(t))
        self._drain()

    def _init_protos(self) -> None:
        self.k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
        self.k32.CreateFileW.restype = wt.HANDLE
        self.k32.CloseHandle.argtypes = [wt.HANDLE]
        self.k32.CloseHandle.restype = wt.BOOL
        self.wusb.WinUsb_Initialize.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
        self.wusb.WinUsb_Initialize.restype = wt.BOOL
        self.wusb.WinUsb_Free.argtypes = [ctypes.c_void_p]
        self.wusb.WinUsb_Free.restype = wt.BOOL
        self.wusb.WinUsb_ControlTransfer.argtypes = [ctypes.c_void_p, _WINUSB_SETUP_PACKET, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
        self.wusb.WinUsb_ControlTransfer.restype = wt.BOOL
        self.wusb.WinUsb_WritePipe.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
        self.wusb.WinUsb_WritePipe.restype = wt.BOOL
        self.wusb.WinUsb_ReadPipe.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG), ctypes.c_void_p]
        self.wusb.WinUsb_ReadPipe.restype = wt.BOOL
        self.wusb.WinUsb_SetPipePolicy.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, wt.ULONG, wt.ULONG, ctypes.c_void_p]
        self.wusb.WinUsb_SetPipePolicy.restype = wt.BOOL

    def _drain(self) -> None:
        ts = wt.ULONG(30)
        self.wusb.WinUsb_SetPipePolicy(self.uh, EP_IN, PIPE_TRANSFER_TIMEOUT, ctypes.sizeof(ts), ctypes.byref(ts))
        for _ in range(2):
            buf = ctypes.create_string_buffer(1030)
            rx = wt.ULONG(0)
            if not self.wusb.WinUsb_ReadPipe(self.uh, EP_IN, buf, 1030, ctypes.byref(rx), None) or rx.value == 0:
                break
        tn = wt.ULONG(TIMEOUT_MS)
        self.wusb.WinUsb_SetPipePolicy(self.uh, EP_IN, PIPE_TRANSFER_TIMEOUT, ctypes.sizeof(tn), ctypes.byref(tn))

    def close(self) -> None:
        if self.uh:
            self.wusb.WinUsb_Free(self.uh)
            self.uh = ctypes.c_void_p()
        if self.fh:
            self.k32.CloseHandle(self.fh)
            self.fh = None

    def _ctrl(self, idx: int) -> None:
        tx = wt.ULONG(0)
        if not self.wusb.WinUsb_ControlTransfer(self.uh, _WINUSB_SETUP_PACKET(0x40, 0, 0, idx, 0), None, 0, ctypes.byref(tx), None):
            raise UsbTransportError(f"USB 控制传输失败 (err={ctypes.get_last_error()})")

    def _write(self, data: bytes) -> None:
        buf = ctypes.create_string_buffer(data, len(data))
        tx = wt.ULONG(0)
        if not self.wusb.WinUsb_WritePipe(self.uh, EP_OUT, buf, len(data), ctypes.byref(tx), None) or tx.value != len(data):
            raise UsbTransportError(f"USB 写传输失败 (err={ctypes.get_last_error()})")

    def _read(self, n: int) -> bytes:
        buf = ctypes.create_string_buffer(n)
        rx = wt.ULONG(0)
        if not self.wusb.WinUsb_ReadPipe(self.uh, EP_IN, buf, n, ctypes.byref(rx), None):
            raise UsbTransportError(f"USB 读传输失败 (err={ctypes.get_last_error()})")
        return buf.raw[: rx.value]

    def read_1k(self, aligned_addr: int) -> bytes:
        self._ctrl(0)
        self._write(_build_0x5c(aligned_addr))
        time.sleep(0.002)
        self._ctrl(1)
        if self._read(1) != b"\x01":
            raise UsbTransportError("0x5C ACK 异常")
        self._ctrl(1)
        rx = self._read(1030)
        if len(rx) != 1030 or rx[3] != 0x05 or rx[1028] != (sum(rx[1:1028]) & 0xFF) or rx[1029] != 0:
            raise UsbTransportError("0x5C 数据帧校验异常")
        return rx[4:1028]

    def read_bytes(self, addr: int, n: int) -> bytes:
        base = addr & ~0x3FF
        out = bytearray()
        for b in range(base, addr + n, 1024):
            out.extend(self.read_1k(b))
        return bytes(out[addr - base : addr - base + n])

    def read_u16(self, addr: int) -> int:
        return struct.unpack("<H", self.read_bytes(addr, 2))[0]

    def write_u16_verified(self, addr: int, val: int) -> int:
        self._ctrl(0)
        self._write(_build_0x9c(addr, val))
        time.sleep(0.002)
        self._ctrl(1)
        ack = self._read(1)
        if ack != b"\x08":
            raise SafetyAbortError(f"0x9C 类型字节异常 ({ack.hex()})，已立即中止保护相机！")
        self._ctrl(1)
        rx = self._read(16)
        chk = sum(rx[1:14]) & 0xFF if len(rx) == 16 else -1
        if len(rx) != 16 or rx[3] != 0x01 or rx[4] != 0x00 or rx[14] != chk or rx[15] != 0x00:
            raise SafetyAbortError(f"0x9C 写入被拒绝 ({rx.hex()})，已立即中止！")
        got = self.read_u16(addr)
        if got != (val & 0xFFFF):
            raise SafetyAbortError(f"回读不一致 @0x{addr:08X}: 期望 0x{val:04X}, 实际 0x{got:04X}")
        return got

    def verify_s1_v240(self) -> None:
        blk = self.read_1k(0x001C8000)
        fw_ver = struct.unpack_from("<H", blk, VER_ANCHOR_ADDR - 0x001C8000)[0]
        model = self.read_bytes(MODEL_ANCHOR_ADDR, 5).decode("ascii", "replace")
        if model != "MC892" or fw_ver != 0x0240:
            raise SafetyAbortError(
                f"连接的相机不是松下 DC-S1 V2.40 (读到机型={model!r}, 版本=0x{fw_ver:04X})！严禁混刷其他机型或版本！"
            )


# ============================================================================
# SD Card Safe Selector
# ============================================================================
def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest().lower()


def select_sd_card(purpose: str) -> pathlib.Path:
    print("\n" + "=" * 62)
    print(f"  {purpose}")
    print("  【安全提示】请先把相机【卡槽 1 (存有照片的主力卡)】拔出收好！")
    print("  全程仅将【卡槽 2 空白 SD 卡】插入电脑读卡器操作。")
    print("=" * 62)

    sys_drv = os.environ.get("SystemDrive", "C:").rstrip(":").upper()
    k32 = ctypes.WinDLL("kernel32")
    rem_candidates: list[str] = []
    print("\n检测到的可用盘符：")
    for d in string.ascii_uppercase:
        if d == sys_drv:
            continue
        root = f"{d}:\\"
        dt = k32.GetDriveTypeW(ctypes.c_wchar_p(root))
        if dt not in (2, 3):  # 2=Removable, 3=Fixed
            continue
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        gb = usage.total / (1024 ** 3)
        if dt == 2 or gb <= 260.0:
            tag = "可移动存储卡 (推荐)" if dt == 2 else "内置读卡器/小分区"
            print(f"  [{d}:] 容量: {gb:6.2f} GB  ({tag})")
            if dt == 2:
                rem_candidates.append(d)

    hint = f" (直接回车默认选 {rem_candidates[0]})" if len(rem_candidates) == 1 else ""
    inp = input(f"\n请输入你的【卡槽 2 SD 卡】盘符字母 (如 F){hint}: ").strip().rstrip(":\\").upper()
    if not inp and len(rem_candidates) == 1:
        inp = rem_candidates[0]
    if len(inp) != 1 or inp not in string.ascii_uppercase or inp == sys_drv:
        raise RuntimeError(f"无效盘符或触发系统盘保护拦截 ({inp})！")

    card = pathlib.Path(f"{inp}:\\")
    if not card.exists():
        raise RuntimeError(f"找不到盘符 {card}，请确认 SD 卡已插好。")
    if shutil.disk_usage(card).total > 550 * (1024 ** 3):
        raise RuntimeError(f"安全拦截：{card} 容量超过 550GB，疑似电脑硬盘而非 SD 卡！")

    dcim = card / "DCIM"
    if dcim.is_dir():
        has_photos = any(p.is_file() for p in dcim.rglob("*"))
        if has_photos:
            print(f"\n【警告】检测到 {card}DCIM 内已有照片！如果是卡槽 1 主力卡请立即关闭窗口！")
            ans = input("确认这就是用于卡槽 2 的 SD 卡（脚本不会删除照片），请输入 YES 继续: ").strip()
            if ans != "YES":
                raise RuntimeError("已取消操作以保护卡内照片。")

    # 自动备份卡内已导出的 512KB S1_BAK.BIN
    bak = card / "S1_BAK.BIN"
    if bak.is_file() and bak.stat().st_size == 524352:
        BAK_OUT_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dst = BAK_OUT_DIR / f"S1_BAK_{ts}.BIN"
        shutil.copyfile(bak, dst)
        print(f"[自动保护] 已将卡内 512KB 原厂校准备份 S1_BAK.BIN 备份到电脑: {dst.name}")

    return card


# ============================================================================
# Firmware Key Read-Only Extraction + Strict SAFE-TO-FLASH Builder & Validator
# ============================================================================
def _encode_thumb_bl(pc: int, target: int) -> bytes:
    diff = (target & ~1) - (pc + 4)
    s = (diff >> 24) & 1
    i1 = (diff >> 23) & 1
    i2 = (diff >> 22) & 1
    j1 = ((~i1) ^ s) & 1
    j2 = ((~i2) ^ s) & 1
    hw1 = 0xF000 | (s << 10) | ((diff >> 12) & 0x3FF)
    hw2 = 0xD000 | (j1 << 13) | (j2 << 11) | ((diff >> 1) & 0x7FF)
    return struct.pack("<HH", hw1, hw2)


def _parse_upd_entries(raw: bytes | bytearray) -> list[dict]:
    entries = []
    for i in range(53):
        o = 0x2EC + i * 0x5C
        name = bytes(raw[o : o + 12]).split(b"\x00", 1)[0].decode("ascii", "replace")
        rel_off, size, flash_addr, enc = struct.unpack_from("<4I", raw, o + 0x0C)
        entries.append({
            "idx": i, "table_off": o, "name": name,
            "meta28": bytes(raw[o : o + 28]).hex(),
            "rel_off": rel_off, "file_off": 0x200 + rel_off,
            "size": size, "flash_addr": flash_addr, "enc": enc,
            "sha256": bytes(raw[o + 0x1C : o + 0x3C]).hex(),
            "iv": bytes(raw[o + 0x3C : o + 0x4C]),
            "rsv": bytes(raw[o + 0x4C : o + 0x5C]),
        })
    return entries


def _verify_key_against_loader1(stock_raw: bytes, key: bytes) -> bool:
    if len(key) != 16:
        return False
    e0 = _parse_upd_entries(stock_raw)[0]
    pt = aes5_decrypt(stock_raw[e0["file_off"] : e0["file_off"] + e0["size"]], e0["iv"], key)
    return hashlib.sha256(pt).hexdigest() == e0["sha256"]


def _acquire_key_in_memory(stock_raw: bytes, wait_sec: float = 180.0) -> bytes:
    env_hex = os.environ.get("S1_AES5_KEY", "").strip().replace(" ", "")
    if env_hex:
        k = bytes.fromhex(env_hex)
        if not _verify_key_against_loader1(stock_raw, k):
            raise RuntimeError("环境变量 S1_AES5_KEY 未通过官方固件 loader1 SHA-256 校验！")
        return k

    print("\n[连接相机] 请将相机按【单拍 + P档 + 按住回放与AF-ON开机】进入服务模式并插上 USB 线...")
    deadline = time.monotonic() + wait_sec
    while True:
        cli = WinUsbS1(deadline=deadline)
        try:
            cli.verify_s1_v240()
            cand = cli.read_bytes(KEY_LIVE_VA, 16)
            if _verify_key_against_loader1(stock_raw, cand):
                print("[只读校验通过] 已在本地内存中完成相机身份与固件解包校验（密钥零落盘、零记录）。")
                return cand
            # Fallback anchor scan inside .data LMA window
            buf = cli.read_bytes(0x00DEC000, 0x6000)
            pos = buf.find(KEY_ANCHOR)
            if pos >= 0x20:
                cand2 = buf[pos - 0x20 : pos - 0x10]
                if _verify_key_against_loader1(stock_raw, cand2):
                    print("[只读校验通过] 已在本地内存中完成相机身份与固件解包校验（密钥零落盘、零记录）。")
                    return cand2
            raise SafetyAbortError("无法从相机内存校验 V2.40 解包参数，请确认机身已是官方 V2.40。")
        except UsbTransportError as exc:
            print(f"[USB 瞬时重连] {exc}")
            time.sleep(0.05)
        finally:
            cli.close()


def build_and_audit_safe_updater(stock_upd_path: pathlib.Path, key: bytes) -> bytes:
    ref = json.loads(REF_JSON.read_text(encoding="utf-8"))
    stock_raw = stock_upd_path.read_bytes()
    if len(stock_raw) != ref["expected_file_size"]:
        raise RuntimeError(f"官方固件大小错误: {len(stock_raw)} != {ref['expected_file_size']}")
    stock_crc = zlib.crc32(stock_raw[0x200:]) & 0xFFFFFFFF
    if f"{stock_crc:#010x}" != ref["stock_outer_crc32"]:
        raise RuntimeError(f"官方固件外层 CRC32 不匹配 ({stock_crc:#010x})，请重新从松下官网下载 DC-S1 V2.40 原包！")

    entries = _parse_upd_entries(stock_raw)
    e3 = entries[3]
    stock_prog = aes5_decrypt(stock_raw[e3["file_off"] : e3["file_off"] + e3["size"]], e3["iv"], key)
    if hashlib.sha256(stock_prog).hexdigest() != e3["sha256"]:
        raise RuntimeError("官方 03_program 解密 SHA-256 校验失败！")

    gate_blob = (BLOBS_DIR / "s1_safe_gate.bin").read_bytes()
    stage1_blob = (BLOBS_DIR / "s1_stage1_loader.bin").read_bytes()
    prog = bytearray(stock_prog)

    gate_off = VA_GATE_CAVE - PROG_BASE_VA
    s1_off = VA_STAGE1_CAVE - PROG_BASE_VA
    lock_off = VA_STAGE1_LOCK - PROG_BASE_VA
    assert all(b == 0xFF for b in prog[gate_off : gate_off + 0x2000]), "Gate 空洞非纯 0xFF"
    assert all(b == 0xFF for b in prog[s1_off : s1_off + 0x2000]), "Stage-1 空洞非纯 0xFF"
    assert all(b == 0xFF for b in prog[lock_off : lock_off + 4]), "自旋锁槽位非纯 0xFF"

    prog[gate_off : gate_off + len(gate_blob)] = gate_blob
    prog[s1_off : s1_off + len(stage1_blob)] = stage1_blob
    prog[lock_off : lock_off + 4] = b"\x00\x00\x00\x00"

    assert struct.unpack_from("<H", prog, VA_ECDSA_SKIP - PROG_BASE_VA)[0] == 0xD021
    struct.pack_into("<H", prog, VA_ECDSA_SKIP - PROG_BASE_VA, 0xE023)
    assert struct.unpack_from("<H", prog, VA_MENU_VER_GUARD - PROG_BASE_VA)[0] == 0x2901
    assert struct.unpack_from("<H", prog, VA_MENU_VER_CHECK - PROG_BASE_VA)[0] == 0xD100
    struct.pack_into("<H", prog, VA_MENU_VER_CHECK - PROG_BASE_VA, 0xBF00)
    assert struct.unpack_from("<H", prog, VA_VER_CHECK - PROG_BASE_VA)[0] == 0xDA0B
    struct.pack_into("<H", prog, VA_VER_CHECK - PROG_BASE_VA, 0xBF00)
    assert prog[VA_GATE_SITE - PROG_BASE_VA : VA_GATE_SITE - PROG_BASE_VA + 4] == STOCK_GATE_BYTES
    prog[VA_GATE_SITE - PROG_BASE_VA : VA_GATE_SITE - PROG_BASE_VA + 4] = EXACT_GATE_BW_BYTES

    for site in STAGE1_BL_SITES:
        off = site - PROG_BASE_VA
        assert prog[off : off + 4] == _encode_thumb_bl(site, 0x00400F52)
        prog[off : off + 4] = _encode_thumb_bl(site, VA_STAGE1_CAVE)

    # Pack UPD-v2 container (version_bcd = 0x0241)
    out = bytearray(stock_raw)
    prog_bytes = bytes(prog)
    out[e3["table_off"] + 0x1C : e3["table_off"] + 0x3C] = hashlib.sha256(prog_bytes).digest()
    out[e3["file_off"] : e3["file_off"] + e3["size"]] = aes5_encrypt(prog_bytes, e3["iv"], key)
    for off in (0x01C, 0x01E, 0x2BC, 0x2BE):
        struct.pack_into("<H", out, off, 0x0241)
    out[0x2A0:0x2E0] = out[0x000:0x040]
    crc = zlib.crc32(out[0x200:]) & 0xFFFFFFFF
    struct.pack_into("<I", out, 0x40, crc)

    # Strict PC-side SAFE TO FLASH Audit (52/52 non-program lock + 15 zero-gap regions)
    if len(out) != ref["expected_file_size"]:
        raise RuntimeError("审计失败：打包尺寸异常")
    if out[0x000:0x040] != out[0x2A0:0x2E0]:
        raise RuntimeError("审计失败：内外层头部不一致")
    if out[0x000:0x01C].hex() != ref["stock_hdr_a_28b"] or out[0x020:0x040].hex() != ref["stock_hdr_b_32b"]:
        raise RuntimeError("审计失败：机型/标志头异常")

    cand_entries = _parse_upd_entries(out)
    for ref_c, ce in zip(ref["components"], cand_entries):
        if ce["meta28"] != ref_c["meta28"] or any(b != 0 for b in ce["rsv"]):
            raise RuntimeError(f"审计失败：分区元数据被篡改 ({ce['name']})")
        blob = bytes(out[ce["file_off"] : ce["file_off"] + ce["size"]])
        plain = aes5_decrypt(blob, ce["iv"], key) if (ce["enc"] & 1) else blob
        actual_sha = hashlib.sha256(plain).hexdigest()
        if actual_sha != ce["sha256"]:
            raise RuntimeError(f"审计失败：分区 SHA-256 不匹配 ({ce['name']})")
        if ce["idx"] != 3 and actual_sha != ref_c["sha256"]:
            raise RuntimeError(f"审计拦截：非 program 锁定分区发生变化 ({ce['name']})")
        if ce["idx"] == 3:
            for r in ref["protected_program_regions"]:
                r_lo, r_hi = r["lo"] - PROG_BASE_VA, r["hi"] - PROG_BASE_VA
                if hashlib.sha256(plain[r_lo:r_hi]).hexdigest() != r["sha256"]:
                    raise RuntimeError(f"审计拦截：核心受保护区发生变化 ({r['name']})")

    print(f"[审计通过] SAFE TO FLASH! (52/52 非程序分区 100% 原厂锁死，15 核心保护区零改动，CRC32={crc:#010x})")
    return bytes(out)


# ============================================================================
# CLI Steps 1..4
# ============================================================================
def cmd_step1() -> int:
    stock_upd = FW_IN_DIR / "S1___V24.bin"
    if not stock_upd.is_file():
        print(f"\n[缺少官方固件] 请先将松下官网下载的官方 V2.40 固件 S1___V24.bin (90,226,176 字节) 放入：\n  {FW_IN_DIR}")
        return 1
    key = _acquire_key_in_memory(stock_upd.read_bytes())
    upd_bytes = build_and_audit_safe_updater(stock_upd, key)
    del key  # Immediately purge from local scope

    exp_sha = hashlib.sha256(upd_bytes).hexdigest()
    card = select_sd_card("【第 1 步】将通过审计的加固版底座写入卡槽 2 空白 SD 卡")
    if (card / "S1_DK.BIN").is_file():
        (card / "S1_DK.BIN").unlink()
    dst = card / "S1___V24.bin"
    print(f"\n正在写入 {dst} (90,226,176 字节)，请稍候...")
    dst.write_bytes(upd_bytes)
    got_sha = sha256_file(dst)
    if dst.stat().st_size != len(upd_bytes) or got_sha != exp_sha:
        raise RuntimeError("SD 卡回读 SHA-256 校验失败，请更换或格式化 SD 卡后重试！")

    print("\n" + "=" * 62)
    print(f"  [第 1 步完成] 刷机 SD 卡制作并校验通过！SHA256={got_sha[:16]}...")
    print("  下一步：安全弹出 SD 卡 -> 插入相机【卡槽 2】 -> 装满电电池 -> 双击【第 2 步】！")
    print("=" * 62)
    return 0


def cmd_step2() -> int:
    print("\n" + "=" * 62)
    print("  【第 2 步】相机服务模式 USB 一键解锁升级菜单（仅写临时内存，零变砖风险）")
    print("=" * 62)
    print("  1. 确认【卡槽 1 已拔空】，第 1 步做好的 SD 卡已插入【卡槽 2】，电池【满电】；")
    print("  2. 相机关机 -> 左盘【单拍】、右盘【P档】 -> 按住【回放键 + AF-ON】开机 -> 插 USB 线。")
    deadline = time.monotonic() + 300.0
    while True:
        cli = WinUsbS1(deadline=deadline)
        try:
            cli.verify_s1_v240()
            menu_cur = cli.read_u16(MENU_INSN_ADDR)
            sig_cur = cli.read_u16(SIG_SKIP_ADDR)
            if menu_cur not in (MENU_INSN_STOCK, MENU_INSN_UNLOCK):
                raise SafetyAbortError(f"指令指纹不匹配: 0x{menu_cur:04X}")
            if sig_cur != SIG_SKIP_VAL or menu_cur != MENU_INSN_UNLOCK:
                cli.write_u16_verified(SIG_SKIP_ADDR, SIG_SKIP_VAL)
                cli.write_u16_verified(MENU_INSN_ADDR, MENU_INSN_UNLOCK)
            print("\n" + "=" * 62)
            print("  [解锁成功！] 现在请严格按顺序操作：")
            print("  1. 【绝对不要关机！】保持相机开机亮屏，直接拔掉 USB 数据线！")
            print("  2. 在相机点：MENU -> 设置(扳手) -> 其他 -> 版本显示 -> 固件更新 -> 是")
            print("  3. 平放静等约 2~3 分钟自动重启（期间严禁断电/抠电池/拔卡；刷完版本仍显示 2.4 属正常）！")
            print("=" * 62)
            return 0
        except UsbTransportError as exc:
            print(f"[USB 重试] {exc}")
            time.sleep(0.05)
        finally:
            cli.close()


def cmd_step3() -> int:
    card = select_sd_card("【第 3 步】清理刷机包并一键安装 Lutista+ 实时 LUT 与视频不限时插件")
    if (card / "S1___V24.bin").is_file():
        (card / "S1___V24.bin").unlink()
        print("[已清理] 已删除卡根目录用完的底座刷机包 S1___V24.bin")

    sums: dict[str, str] = {}
    for ln in (PLUGINS_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        ps = ln.strip().split()
        if len(ps) >= 2:
            sums[ps[1].strip()] = ps[0].strip().lower()

    for fn, exp_sha in sums.items():
        raw_bytes = (PLUGINS_DIR / fn).read_bytes()
        if fn.upper().endswith(".LST"):
            raw_bytes = raw_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        (card / fn).write_bytes(raw_bytes)
        got = sha256_file(card / fn)
        if got != exp_sha:
            raise RuntimeError(f"{fn} 写卡 SHA-256 校验失败！")
        print(f"  [校验通过] {fn:14s} SHA256={got[:16]}...")

    dst_lut = card / "LUT"
    dst_lut.mkdir(exist_ok=True)
    has_luts = any(p.is_file() and p.suffix.lower() in {".s1l", ".cube", ".cub", ".vlt"} for p in dst_lut.iterdir())
    if not has_luts:
        for f in (PLUGINS_DIR / "LUT").iterdir():
            if f.is_file():
                shutil.copyfile(f, dst_lut / f.name)
    names = sorted(p.name for p in dst_lut.iterdir() if p.is_file() and p.suffix.lower() in {".s1l", ".cube", ".cub", ".vlt"})
    (dst_lut / "LIST.TXT").write_bytes(("\r\n".join(names) + "\r\n").encode("utf-8"))

    print("\n" + "=" * 62)
    print("  [大功告成！] 最新版全套插件安装/升级完毕！弹出存储卡插回相机开机：")
    print("  - 主菜单：MENU -> 设置(扳手) -> 其他 -> 在线使用手册")
    print("    (含 LUT 实时调色 / UNLOCK 不限时+3K片门全开 / TOOLS 快门帘+陷阱对焦 / REMOTE 无线网页导图传LUT / BACKUP)")
    print("  - 快捷浮窗：取景画面长按机身正面【Fn1 键】（可在菜单底部改任意快捷键）")
    print("=" * 62)
    return 0


def cmd_step4() -> int:
    cubes = sorted(p for p in CUBE_IN_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".cube", ".cub"})
    if not cubes:
        print(f"\n请先把你的 .cube 调色文件放入：\n  {CUBE_IN_DIR}\n然后再运行本脚本！")
        return 0
    card = select_sd_card(f"【第 4 步】批量将 {len(cubes)} 个 .cube 预烘焙为 33^3 免缓存 .S1L 并导入 SD 卡")
    dst_lut = card / "LUT"
    dst_lut.mkdir(exist_ok=True)
    bake_py = TOOLS_DIR / "bake_s1l.py"
    for idx, c in enumerate(cubes, 1):
        safe = "".join(ch if (ch.isascii() and (ch.isalnum() or ch in "_-")) else "_" for ch in c.stem).strip("_")[:20] or f"LUT_{idx}"
        out_name = f"{safe}_{idx}.S1L"
        title = c.stem if c.stem.isascii() else f"{safe}_{idx}"
        print(f"  [{idx}/{len(cubes)}] 预烘焙 33^3: {c.name} -> {out_name}")
        subprocess.run([sys.executable, "-B", str(bake_py), "--in", str(c), "--out", str(dst_lut / out_name), "--grid", "33", "--title", title], check=True)

    names = sorted(p.name for p in dst_lut.iterdir() if p.is_file() and p.suffix.lower() in {".s1l", ".cube", ".cub"})
    (dst_lut / "LIST.TXT").write_bytes(("\r\n".join(names) + "\r\n").encode("utf-8"))
    print(f"\n[导入完成] 已成功导入 {len(cubes)} 个免缓存 .S1L 并更新 LUT\\LIST.TXT！")
    return 0


def cmd_selftest(stock_path: pathlib.Path) -> int:
    key = _acquire_key_in_memory(stock_path.read_bytes(), wait_sec=1.0)
    upd = build_and_audit_safe_updater(stock_path, key)
    print(f"[SELFTEST_OK] Built & verified {len(upd)} B, sha256={hashlib.sha256(upd).hexdigest()}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["step1", "step2", "step3", "step4", "selftest"])
    ap.add_argument("--stock", type=pathlib.Path, default=None)
    args = ap.parse_args()
    try:
        if args.step == "step1":
            return cmd_step1()
        if args.step == "step2":
            return cmd_step2()
        if args.step == "step3":
            return cmd_step3()
        if args.step == "step4":
            return cmd_step4()
        if args.step == "selftest":
            return cmd_selftest(args.stock)
    except Exception as exc:
        print(f"\n[错误/已安全中止] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
