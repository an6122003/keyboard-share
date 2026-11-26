"""Physical key names shared by both computers.

The sending side turns its native key code into a name like "a" or "shift_l",
and the receiving side turns that name back into its own native key code. We
send physical keys (not characters), so the receiving computer applies its own
keyboard layout, modifiers and input method (e.g. Vietnamese Telex) exactly as
if the keyboard were plugged straight into it.
"""

import string

# --- macOS virtual key codes (kVK_* in HIToolbox/Events.h) -------------------
MAC = {
    "a": 0x00, "s": 0x01, "d": 0x02, "f": 0x03, "h": 0x04, "g": 0x05,
    "z": 0x06, "x": 0x07, "c": 0x08, "v": 0x09, "b": 0x0B, "q": 0x0C,
    "w": 0x0D, "e": 0x0E, "r": 0x0F, "y": 0x10, "t": 0x11, "o": 0x1F,
    "u": 0x20, "i": 0x22, "p": 0x23, "l": 0x25, "j": 0x26, "k": 0x28,
    "n": 0x2D, "m": 0x2E,
    "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "5": 0x17, "6": 0x16,
    "7": 0x1A, "8": 0x1C, "9": 0x19, "0": 0x1D,
    "minus": 0x1B, "equal": 0x18, "bracket_left": 0x21, "bracket_right": 0x1E,
    "backslash": 0x2A, "semicolon": 0x29, "quote": 0x27, "grave": 0x32,
    "comma": 0x2B, "period": 0x2F, "slash": 0x2C, "iso_extra": 0x0A,
    "enter": 0x24, "tab": 0x30, "space": 0x31, "backspace": 0x33,
    "escape": 0x35, "delete": 0x75, "insert": 0x72,  # Mac "Help" key
    "home": 0x73, "end": 0x77, "page_up": 0x74, "page_down": 0x79,
    "left": 0x7B, "right": 0x7C, "down": 0x7D, "up": 0x7E,
    "shift_l": 0x38, "shift_r": 0x3C, "ctrl_l": 0x3B, "ctrl_r": 0x3E,
    "alt_l": 0x3A, "alt_r": 0x3D,              # Option
    "meta_l": 0x37, "meta_r": 0x36,            # Command
    "caps_lock": 0x39, "fn": 0x3F, "menu": 0x6E,
    "f1": 0x7A, "f2": 0x78, "f3": 0x63, "f4": 0x76, "f5": 0x60, "f6": 0x61,
    "f7": 0x62, "f8": 0x64, "f9": 0x65, "f10": 0x6D, "f11": 0x67, "f12": 0x6F,
    "f13": 0x69, "f14": 0x6B, "f15": 0x71, "f16": 0x6A, "f17": 0x40,
    "f18": 0x4F, "f19": 0x50, "f20": 0x5A,
    "kp_0": 0x52, "kp_1": 0x53, "kp_2": 0x54, "kp_3": 0x55, "kp_4": 0x56,
    "kp_5": 0x57, "kp_6": 0x58, "kp_7": 0x59, "kp_8": 0x5B, "kp_9": 0x5C,
    "kp_decimal": 0x41, "kp_multiply": 0x43, "kp_plus": 0x45,
    "kp_minus": 0x4E, "kp_divide": 0x4B, "kp_enter": 0x4C, "kp_equal": 0x51,
    "num_lock": 0x47,                          # Mac keypad "Clear"
    "volume_up": 0x48, "volume_down": 0x49, "volume_mute": 0x4A,
}

# --- Windows virtual key codes (VK_*) ------------------------------------------
WIN = {c: ord(c.upper()) for c in string.ascii_lowercase}
WIN.update({d: ord(d) for d in string.digits})
WIN.update({
    "minus": 0xBD, "equal": 0xBB, "bracket_left": 0xDB, "bracket_right": 0xDD,
    "backslash": 0xDC, "semicolon": 0xBA, "quote": 0xDE, "grave": 0xC0,
    "comma": 0xBC, "period": 0xBE, "slash": 0xBF, "iso_extra": 0xE2,
    "enter": 0x0D, "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "escape": 0x1B, "delete": 0x2E, "insert": 0x2D,
    "home": 0x24, "end": 0x23, "page_up": 0x21, "page_down": 0x22,
    "left": 0x25, "right": 0x27, "down": 0x28, "up": 0x26,
    "shift_l": 0xA0, "shift_r": 0xA1, "ctrl_l": 0xA2, "ctrl_r": 0xA3,
    "alt_l": 0xA4, "alt_r": 0xA5, "meta_l": 0x5B, "meta_r": 0x5C,
    "caps_lock": 0x14, "menu": 0x5D,
    "print_screen": 0x2C, "scroll_lock": 0x91, "pause": 0x13,
    "kp_0": 0x60, "kp_1": 0x61, "kp_2": 0x62, "kp_3": 0x63, "kp_4": 0x64,
    "kp_5": 0x65, "kp_6": 0x66, "kp_7": 0x67, "kp_8": 0x68, "kp_9": 0x69,
    "kp_decimal": 0x6E, "kp_multiply": 0x6A, "kp_plus": 0x6B,
    "kp_minus": 0x6D, "kp_divide": 0x6F, "kp_enter": 0x0D,  # Enter + extended flag
    "num_lock": 0x90,
    "volume_up": 0xAF, "volume_down": 0xAE, "volume_mute": 0xAD,
    "media_next": 0xB0, "media_previous": 0xB1, "media_play_pause": 0xB3,
})
WIN.update({f"f{i}": 0x6F + i for i in range(1, 21)})  # F1=0x70 ... F20=0x83

# Windows keys that must be sent with KEYEVENTF_EXTENDEDKEY.
WIN_EXTENDED = {
    "ctrl_r", "alt_r", "meta_l", "meta_r", "menu", "insert", "delete", "home",
    "end", "page_up", "page_down", "left", "right", "up", "down", "num_lock",
    "kp_divide", "kp_enter", "print_screen", "volume_up", "volume_down",
    "volume_mute", "media_next", "media_previous", "media_play_pause",
}

MAC_TO_NAME = {code: name for name, code in MAC.items()}
WIN_TO_NAME = {code: name for name, code in WIN.items() if name != "kp_enter"}
WIN_TO_NAME[0x10] = "shift_l"   # generic VK_SHIFT / VK_CONTROL / VK_MENU,
WIN_TO_NAME[0x11] = "ctrl_l"    # in case a driver reports these instead of
WIN_TO_NAME[0x12] = "alt_l"     # the left/right specific codes


def win_name(vk, extended):
    """Name for a Windows key event, or None if we don't know the key."""
    if vk == 0x0D and extended:
        return "kp_enter"
    return WIN_TO_NAME.get(vk)


# Mac Command sits where Windows Ctrl is used (Cmd+C <-> Ctrl+C). When the two
# computers run different systems we swap them so shortcuts feel native.
CMD_CTRL_SWAP = {
    "ctrl_l": "meta_l", "meta_l": "ctrl_l",
    "ctrl_r": "meta_r", "meta_r": "ctrl_r",
}
