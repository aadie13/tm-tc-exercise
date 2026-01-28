import socket
import argparse
from datetime import datetime, timezone
import csv
import os

# Fixed constants from the ICD
TC_APID = 0x10
TC_CMD_SET_LOAD = 0x01
LOAD_ID_FIXED = 0x02

TM_APID = 0x20
TM_ID_LOAD_STATUS = 0x81


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_tc(state_on):
    # Byte 0: APID
    b0 = TC_APID
    # Byte 1: Command ID
    b1 = TC_CMD_SET_LOAD
    # Byte 2: Load ID
    b2 = LOAD_ID_FIXED
    # Byte 3: bit7=state
    state_bit = 1 if state_on else 0
    b3 = (state_bit << 7)
    return bytes([b0, b1, b2, b3])


def parse_tm(data):
    if len(data) != 8:
        return None, "TM wrong length"

    apid = data[0]
    tm_id = data[1]
    load_id = data[2]
    flags = data[3]

    if apid != TM_APID:
        return None, "TM bad APID"
    if tm_id != TM_ID_LOAD_STATUS:
        return None, "TM bad TM_ID"
    if load_id != LOAD_ID_FIXED:
        return None, "TM bad LOAD_ID"

    state = (flags >> 7) & 1
    ocp = (flags >> 6) & 1

    # u16 big-endian unpack:
    current_ma = (data[4] << 8) | data[5]
    bus_mv = (data[6] << 8) | data[7]

    # engineering
    current_a = current_ma / 1000.0
    bus_v = bus_mv / 1000.0

    return {
        "state_on": True if state == 1 else False,
        "ocp": ocp,
        "current_ma": current_ma,
        "bus_mv": bus_mv,
        "current_a": current_a,
        "bus_v": bus_v,
    }, None


def decide(bus_v, current_a, ocp):
    # Nominal if: V >= 26.5, I in [1.8,2.2], OCP=0
    reasons = []

    if bus_v < 26.5:
        reasons.append("voltage low")
    if current_a < 1.8 or current_a > 2.2:
        reasons.append("current out of range")
    if ocp != 0:
        reasons.append("ocp set")

    if len(reasons) == 0:
        return "KEEP_ON", "all nominal", False
    else:
        return "SHUTDOWN", "; ".join(reasons), True


def append_log(path, row):
    exists = os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if not exists:
            w.writerow(["timestamp", "bus_voltage_v", "current_a", "ocp", "decision", "reason"])
        w.writerow(row)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5005)
    p.add_argument("--log", default="telemetry_log.csv")
    p.add_argument("--timeout", type=float, default=2.0)
    args = p.parse_args()

    addr = (args.host, args.port)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(args.timeout)

    # 1) Send ON
    tc_on = build_tc(True)
    sock.sendto(tc_on, addr)
    print("[client] sent TC ON:", tc_on.hex())

    # 2) Receive TM
    tm_bytes, _ = sock.recvfrom(4096)
    print("[client] got TM:", tm_bytes.hex())

    tm, err = parse_tm(tm_bytes)
    if err:
        print("[client] TM error:", err)
        return

    bus_v = tm["bus_v"]
    current_a = tm["current_a"]
    ocp = tm["ocp"]

    decision, reason, shutdown = decide(bus_v, current_a, ocp)

    # 3) If violated, send OFF command
    if shutdown:
        tc_off = build_tc(False)
        sock.sendto(tc_off, addr)
        print("[client] sent TC OFF:", tc_off.hex())

        # Optional: try to read back one more TM after OFF
        try:
            tm2_bytes, _ = sock.recvfrom(4096)
            tm2, err2 = parse_tm(tm2_bytes)
            if not err2:
                bus_v = tm2["bus_v"]
                current_a = tm2["current_a"]
                ocp = tm2["ocp"]
                decision = "SHUTDOWN_SENT"
        except socket.timeout:
            decision = "SHUTDOWN_SENT_NO_TM"

    # 4) Log
    append_log(
        args.log,
        [now_utc(), f"{bus_v:.3f}", f"{current_a:.3f}", str(ocp), decision, reason],
    )

    print("[client] bus_v=", bus_v, "current_a=", current_a, "ocp=", ocp)
    print("[client] decision=", decision, "reason=", reason)
    print("[client] logged to", args.log)


if __name__ == "__main__":
    main()
