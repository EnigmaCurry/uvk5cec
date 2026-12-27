#!/usr/bin/env python3
"""Have a UV-K5 with the serial CW patch send text: cwsend.py PORT [--wpm N] TEXT

The radio keys the text itself, in the mode it is in. CW and CWF TRANSMIT; CWN
sounds in the radio's speaker only. Ctrl-C, or any key on the radio, stops it (a cable can hold PTT up).
Use --tx to confirm that it may go on the air. Standard library only."""
import argparse, binascii, os, select, struct, sys, termios, time, tty

KEY = bytes.fromhex('166c14e62e910d402135d5401303e980')
TEXT, STOP, REPLY = 0x0610, 0x0611, 0x0612
STATUS = {0: 'sending', 1: 'sent', 2: 'stopped',
          3: 'refused: not in CW, CWF or CWN, or the radio will not transmit here'}
CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,?"!/()&:;=+-_\'@#~[]^$')

def xor(b): return bytes(c ^ KEY[i % 16] for i, c in enumerate(b))

def frame(cmd, data=b''):
    p = struct.pack('<HH', cmd, len(data)) + data
    crc = struct.pack('<H', binascii.crc_hqx(p, 0))
    return b'\xab\xcd' + struct.pack('<H', len(p)) + xor(p + crc) + b'\xdc\xba'

def unframe(buf):
    """(payload or None, the rest of buf)"""
    i = buf.find(b'\xab\xcd')
    if i < 0: return None, buf[-1:]
    buf = buf[i:]
    if len(buf) < 4: return None, buf
    n = struct.unpack('<H', buf[2:4])[0]
    if n > 256: return unframe(buf[2:])
    if len(buf) < n + 8: return None, buf
    if buf[n + 6:n + 8] != b'\xdc\xba': return unframe(buf[2:])
    return xor(buf[4:n + 4]), buf[n + 8:]

def wait_status(fd, seconds):
    buf, end = b'', time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        if select.select([fd], [], [], left)[0]:
            buf += os.read(fd, 256)
            p, buf = unframe(buf)
            if p and len(p) >= 5 and p[:2] == struct.pack('<H', REPLY): return p[4]
    return None

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('port'); a.add_argument('text'); a.add_argument('--wpm', type=int, default=0)
    a.add_argument('--tx', action='store_true', help='this may transmit')
    o = a.parse_args(); text = ' '.join(o.text.upper().split())
    if not o.tx: sys.exit('This transmits if the radio is in CW or CWF. Add --tx to confirm.')
    if not 1 <= len(text) <= 64: sys.exit('The text must have 1 to 64 characters.')
    if bad := set(text) - CHARS: sys.exit('No Morse for: ' + ' '.join(sorted(bad)))
    if o.wpm and not 5 <= o.wpm <= 50: sys.exit('--wpm must be 5 to 50.')
    fd = os.open(o.port, os.O_RDWR | os.O_NOCTTY)
    tty.setraw(fd); t = termios.tcgetattr(fd); t[4] = t[5] = termios.B38400
    termios.tcsetattr(fd, termios.TCSANOW, t); termios.tcflush(fd, termios.TCIOFLUSH)
    os.write(fd, frame(TEXT, bytes([o.wpm]) + text.encode()))
    s = wait_status(fd, 2)
    if s is None: sys.exit('No answer: is the plug fully in, and the radio on its main screen?')
    print(STATUS.get(s, s), flush=True)
    if s == 0:
        try: s = wait_status(fd, 75)
        except KeyboardInterrupt:
            os.write(fd, frame(STOP)); s = wait_status(fd, 3)
        print(STATUS.get(s, 'NO ANSWER: check that the radio is not transmitting'))
    sys.exit(0 if s == 1 else 1)

if __name__ == '__main__': main()
