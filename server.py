import socket
import argparse

# Fixed constants from the ICD
TC_APID = 0x10
TC_CMD_SET_LOAD = 0x01
LOAD_ID_FIXED = 0x02

TM_APID = 0x20
TM_ID_LOAD_STATUS = 0x81


def build_tm(state_on, ocp_flag, current_ma, bus_mv):
    # Byte 0: APID
    b0 = TM_APID
    # Byte 1: TM ID
    b1 = TM_ID_LOAD_STATUS
    # Byte 2: Load ID
    b2 = LOAD_ID_FIXED

    # Byte 3: bit7=state, bit6=ocp, rest 0
    state_bit = 1 if state_on else 0
    ocp_bit = 1 if ocp_flag else 0
    b3 = (state_bit << 7) | (ocp_bit << 6)

    # Bytes 4-5: current (u16 big-endian)
    b4 = (current_ma >> 8) & 0xFF
    b5 = current_ma & 0xFF

    # Bytes 6-7: bus voltage (u16 big-endian)
    b6 = (bus_mv >> 8) & 0xFF
    b7 = bus_mv & 0xFF

    return bytes([b0, b1, b2, b3, b4, b5, b6, b7])


def parse_tc(data):
    # Expect 4 bytes
    if len(data) != 4:
        return None, "TC wrong length"

    apid = data[0]
    cmd = data[1]
    load_id = data[2]
    flags = data[3]

    # Quick checks (simple, not fancy)
    if apid != TC_APID:
        return None, "TC bad APID"
    if cmd != TC_CMD_SET_LOAD:
        return None, "TC bad CMD"
    if load_id != LOAD_ID_FIXED:
        return None, "TC bad LOAD_ID"

    # state is bit7
    state = (flags >> 7) & 1
    state_on = True if state == 1 else False

    return state_on, None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=5005)
    p.add_argument("--current-ma", type=int, default=2000)
    p.add_argument("--bus-mv", type=int, default=28000)
    p.add_argument("--ocp", action="store_true")
    args = p.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((args.host, args.port))

    print("[server] UDP listening on", args.host, args.port)

    while True:
        data, addr = sock.recvfrom(4096)
        print("[server] got:", data.hex(), "from", addr)

        state_on, err = parse_tc(data)
        if err:
            print("[server] TC error:", err)
            continue

        tm = build_tm(
            state_on=state_on,
            ocp_flag=args.ocp,
            current_ma=args.current_ma,
            bus_mv=args.bus_mv,
        )

        sock.sendto(tm, addr)
        print("[server] sent TM:", tm.hex())


if __name__ == "__main__":
    main()
